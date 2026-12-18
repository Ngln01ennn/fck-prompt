#!/usr/bin/env node
import { spawn, spawnSync } from "node:child_process";
import { copyFileSync, existsSync } from "node:fs";
import { join } from "node:path";
import { createInterface } from "node:readline/promises";
import { assertEffort, assertSandbox, buildCodexArgs, describeCommand, runCodex, type CodexOptions } from "./codex.js";
import { configPath, loadConfig, saveConfig, type Config } from "./config.js";
import { printDoctor, runDoctor } from "./doctor.js";
import { loadSkills, packageRoot, validatePlugin } from "./skills.js";

const VERSION = "1.0.0";
const HELP = `fck-prompt ${VERSION} - stop typing prompts for GPT-6.3 Astra

Usage
  fck-prompt init [--python <path>] [--agents]   write ~/.fck-prompt/config.json, optionally copy templates/AGENTS.md
  fck-prompt run "<rough thought>"                clean the thought into a $skill spec and pipe it to codex exec
  fck-prompt voice [--once] [--seconds N]         push-to-talk (hold F9), transcribe, run
  fck-prompt skills                               list the six skills
  fck-prompt doctor                               check codex, python, audio and speech-to-text
  fck-prompt validate                             check plugin.json, marketplace.json and every SKILL.md

Options for run / voice
  --skill <name>     force ship|fix|ui|review|voice|autoprompt
  --effort <level>   minimal|low|medium|high|xhigh        (default from config: medium)
  --sandbox <mode>   read-only|workspace-write|danger-full-access
  --model <id>       default gpt-6.3-astra
  --dry-run          print the codex command and the spec, run nothing
  --yes              skip the confirmation prompt
`;

type Flags = Record<string, string | boolean>;

export function parseArgs(argv: string[]): { cmd: string; pos: string[]; flags: Flags } {
  const flags: Flags = {};
  const pos: string[] = [];
  const bool = new Set(["dry-run", "yes", "once", "agents", "json", "help", "version"]);
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]!;
    if (a.startsWith("--")) {
      const [k, v] = a.slice(2).split("=", 2) as [string, string | undefined];
      if (v !== undefined) flags[k] = v;
      else if (bool.has(k)) flags[k] = true;
      else flags[k] = argv[++i] ?? "";
    } else pos.push(a);
  }
  return { cmd: pos.shift() ?? "help", pos, flags };
}

function codexOptions(cfg: Config, f: Flags): CodexOptions {
  return {
    model: String(f.model ?? cfg.model),
    effort: assertEffort(String(f.effort ?? cfg.effort)),
    sandbox: assertSandbox(String(f.sandbox ?? cfg.sandbox)),
    skipGitRepoCheck: !!f["skip-git-repo-check"],
  };
}

function pythonEnv() {
  return { ...process.env, PYTHONPATH: [join(packageRoot(), "voice"), process.env.PYTHONPATH].filter(Boolean).join(process.platform === "win32" ? ";" : ":") };
}

/** Clean a rough thought with the Python intent module; fall back to the raw text with a skill header. */
export function toSpec(cfg: Config, text: string, skill?: string): string {
  const args = ["-m", "fck_prompt_voice.intent", ...(skill ? ["--default-skill", skill] : []), text];
  const r = spawnSync(cfg.python, args, { encoding: "utf8", env: pythonEnv(), timeout: 20000 });
  let spec = r.status === 0 && r.stdout.trim() ? r.stdout.trim() : `$${skill ?? "voice"}\nGoal: ${text.trim()}`;
  if (skill && !spec.startsWith(`$${skill}`)) spec = spec.replace(/^\$\w+/, `$${skill}`);
  return spec;
}

async function confirmAndRun(spec: string, cfg: Config, f: Flags): Promise<number> {
  const opts = codexOptions(cfg, f);
  console.error(`\n${spec}\n`);
  if (f["dry-run"]) {
    console.log(`echo <spec above> | ${describeCommand("codex", buildCodexArgs(opts))}`);
    return 0;
  }
  if (cfg.confirm && !f.yes && process.stdin.isTTY) {
    const rl = createInterface({ input: process.stdin, output: process.stderr });
    const answer = (await rl.question("Send to codex exec? [Y/n] ")).trim().toLowerCase();
    rl.close();
    if (answer === "n" || answer === "no") return 1;
  }
  return (await runCodex(spec, opts)).code;
}

async function cmdVoice(cfg: Config, f: Flags): Promise<number> {
  const args = ["-m", "fck_prompt_voice", "--json", "--stt", cfg.stt, "--key", cfg.hotkey];
  if (f.once || f.seconds) args.push("--once");
  if (f.seconds) args.push("--seconds", String(f.seconds));
  else if (!f.once) args.push("--count", "1");
  if (f.skill) args.push("--default-skill", String(f.skill));
  const child = spawn(cfg.python, args, { stdio: ["inherit", "pipe", "inherit"], env: pythonEnv() });
  let out = "";
  child.stdout.on("data", (d: Buffer) => (out += d.toString()));
  const code: number = await new Promise((res) => child.on("close", (c) => res(c ?? 1)));
  const line = out.trim().split("\n").filter(Boolean).pop();
  if (code !== 0 || !line) return code || 1;
  const data = JSON.parse(line) as { prompt: string; transcript: string; backend: string };
  console.error(`heard (${data.backend}): "${data.transcript}"`);
  return confirmAndRun(data.prompt, cfg, f);
}

export async function main(argv = process.argv.slice(2)): Promise<number> {
  const { cmd, pos, flags } = parseArgs(argv);
  if (flags.version) return console.log(VERSION), 0;
  if (flags.help || cmd === "help") return console.log(HELP), 0;
  const cfg = loadConfig();
  switch (cmd) {
    case "init": {
      const saved = saveConfig(flags.python ? { python: String(flags.python) } : {});
      console.log(`config: ${configPath()}\n  model ${saved.model} · effort ${saved.effort} · sandbox ${saved.sandbox} · python ${saved.python}`);
      if (flags.agents) {
        const target = join(process.cwd(), "AGENTS.md");
        if (existsSync(target)) console.log("AGENTS.md already exists, left untouched");
        else copyFileSync(join(packageRoot(), "templates", "AGENTS.md"), target), console.log(`wrote ${target}`);
      }
      console.log("\nInstall the skills in Codex:\n  codex plugin marketplace add Ngln01ennn/fck-prompt\nThen check everything:\n  npx --yes github:Ngln01ennn/fck-prompt doctor");
      return 0;
    }
    case "run": {
      const text = pos.join(" ").trim();
      if (!text) return console.error('usage: fck-prompt run "<rough thought>"'), 2;
      return confirmAndRun(toSpec(cfg, text, flags.skill ? String(flags.skill) : undefined), cfg, flags);
    }
    case "voice":
      return cmdVoice(cfg, flags);
    case "skills":
      for (const s of loadSkills()) console.log(`$${s.name.padEnd(11)} ${s.description}`);
      return 0;
    case "doctor":
      return printDoctor(runDoctor());
    case "validate": {
      const errors = validatePlugin();
      for (const e of errors) console.error(`✗ ${e}`);
      if (!errors.length) console.log("✓ plugin.json, marketplace.json, hooks.json and 6 skills are valid");
      return errors.length ? 1 : 0;
    }
    default:
      console.error(`unknown command "${cmd}"\n\n${HELP}`);
      return 2;
  }
}

const invokedDirectly = process.argv[1] && /index\.(js|ts)$/.test(process.argv[1]);
if (invokedDirectly) {
  main().then(
    (code) => process.exit(code),
    (e: Error) => {
      console.error(`fck-prompt: ${e.message}`);
      process.exit(1);
    },
  );
}
