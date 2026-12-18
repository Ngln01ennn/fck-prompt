import { spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { loadConfig } from "./config.js";
import { packageRoot } from "./skills.js";

export interface Check {
  name: string;
  ok: boolean;
  detail: string;
  required: boolean;
}

function run(cmd: string, args: string[]): { ok: boolean; out: string } {
  const r = spawnSync(cmd, args, { encoding: "utf8", timeout: 15000, shell: process.platform === "win32" });
  return { ok: r.status === 0, out: `${r.stdout ?? ""}${r.stderr ?? ""}`.trim() };
}

export function pythonVersionOk(text: string): boolean {
  const m = /Python (\d+)\.(\d+)/.exec(text);
  return !!m && (Number(m[1]) > 3 || (Number(m[1]) === 3 && Number(m[2]) >= 10));
}

export function runDoctor(): Check[] {
  const cfg = loadConfig();
  const checks: Check[] = [];
  const codex = run("codex", ["--version"]);
  checks.push({ name: "codex CLI", ok: codex.ok, required: true, detail: codex.ok ? codex.out.split("\n")[0]! : "not found: npm i -g @openai/codex && codex login" });

  const py = run(cfg.python, ["--version"]);
  const pyOk = py.ok && pythonVersionOk(py.out);
  checks.push({ name: "python ≥ 3.10", ok: pyOk, required: true, detail: py.ok ? `${cfg.python}: ${py.out}` : `"${cfg.python}" not found (set "python" in ${join("~", ".fck-prompt", "config.json")})` });

  let report: any = null;
  if (pyOk) {
    const env = { ...process.env, PYTHONPATH: join(packageRoot(), "voice") };
    const r = spawnSync(cfg.python, ["-m", "fck_prompt_voice", "--device-report"], { encoding: "utf8", timeout: 30000, env });
    if (r.status === 0) {
      try {
        report = JSON.parse(r.stdout);
      } catch {
        /* reported below */
      }
    }
    checks.push({ name: "voice engine", ok: !!report, required: false, detail: report ? "fck_prompt_voice importable" : "run scripts/install.sh or scripts/install.ps1" });
  }
  if (report) {
    const audio = report.sounddevice ? "sounddevice" : report.ffmpeg ? "ffmpeg" : null;
    checks.push({ name: "audio capture", ok: !!audio, required: false, detail: audio ? `${audio}${report.devices?.length ? ` · ${report.devices.length} input device(s): ${report.devices.slice(0, 2).join(", ")}` : ""}` : 'install ffmpeg or pip install "fck-prompt-voice[mic]"' });
    const stt: string[] = report.stt ?? [];
    checks.push({ name: "speech-to-text", ok: stt.length > 0, required: false, detail: stt.length ? stt.join(", ") : 'pip install "fck-prompt-voice[local]", whisper-cli + FCK_PROMPT_WHISPER_MODEL, or OPENAI_API_KEY' });
  }

  const codexConfig = join(process.env.CODEX_HOME ?? join(homedir(), ".codex"), "config.toml");
  const installed = existsSync(codexConfig) && /fck-prompt/.test(readFileSync(codexConfig, "utf8"));
  checks.push({ name: "codex plugin", ok: installed, required: false, detail: installed ? `listed in ${codexConfig}` : "codex plugin marketplace add Ngln01ennn/fck-prompt" });
  checks.push({ name: "model", ok: true, required: false, detail: `${cfg.model} · effort ${cfg.effort} · sandbox ${cfg.sandbox}` });
  return checks;
}

export function printDoctor(checks: Check[]): number {
  for (const c of checks) {
    const mark = c.ok ? "ok  " : c.required ? "FAIL" : "warn";
    console.log(`${mark}  ${c.name.padEnd(16)} ${c.detail}`);
  }
  return checks.some((c) => c.required && !c.ok) ? 1 : 0;
}
