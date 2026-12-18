import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { assertEffort, buildCodexArgs, describeCommand, runCodex } from "../src/codex.js";
import { DEFAULTS, loadConfig, saveConfig } from "../src/config.js";
import { pythonVersionOk } from "../src/doctor.js";
import { parseArgs } from "../src/index.js";
import { parseFrontmatter, validatePlugin } from "../src/skills.js";

const base = { model: "gpt-6.3-astra", effort: "low", sandbox: "workspace-write" } as const;

describe("buildCodexArgs", () => {
  it("builds an exec call that reads the prompt from stdin", () => {
    expect(buildCodexArgs(base)).toEqual(["exec", "-m", "gpt-6.3-astra", "--sandbox", "workspace-write", "-c", 'model_reasoning_effort="low"', "-"]);
  });
  it("adds optional flags before the stdin sentinel", () => {
    const args = buildCodexArgs({ ...base, cwd: "/repo", skipGitRepoCheck: true, json: true });
    expect(args.slice(-5)).toEqual(["--cd", "/repo", "--skip-git-repo-check", "--json", "-"]);
    expect(args.at(-1)).toBe("-");
    expect(args).toContain("--skip-git-repo-check");
    expect(args.indexOf("--cd")).toBeLessThan(args.indexOf("-"));
  });
  it("rejects unknown effort and sandbox values", () => {
    expect(() => assertEffort("ultra")).toThrow(/invalid effort/);
    expect(() => buildCodexArgs({ ...base, sandbox: "yolo" as never })).toThrow(/invalid sandbox/);
  });
  it("describes the command with shell quoting", () => {
    expect(describeCommand("codex", buildCodexArgs(base))).toBe("codex exec -m gpt-6.3-astra --sandbox workspace-write -c 'model_reasoning_effort=\"low\"' -");
  });
});

describe("runCodex", () => {
  it("pipes the spec through stdin and passes the exec arguments", async () => {
    // node stands in for the codex binary: it echoes argv and stdin as JSON
    const echo = "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>console.log(JSON.stringify({argv:process.argv.slice(1),stdin:s})))";
    const res = await runCodex("$fix\nGoal: Fix it.", base, { bin: process.execPath, binArgs: ["-e", echo], capture: true });
    expect(res.code).toBe(0);
    const seen = JSON.parse(res.stdout!.trim());
    expect(seen.stdin).toBe("$fix\nGoal: Fix it.\n");
    expect(seen.argv).toEqual(buildCodexArgs(base));
  });
  it("reports the exit code of the child", async () => {
    const res = await runCodex("x", base, { bin: process.execPath, binArgs: ["-e", "process.stdin.resume();process.stdin.on('end',()=>process.exit(3))"], capture: true });
    expect(res.code).toBe(3);
  });
});

describe("config", () => {
  let dir = "";
  afterEach(() => {
    if (dir) rmSync(dir, { recursive: true, force: true });
    delete process.env.FCK_PROMPT_HOME;
  });
  it("defaults, saves and reloads", () => {
    dir = mkdtempSync(join(tmpdir(), "fckp-"));
    process.env.FCK_PROMPT_HOME = dir;
    expect(loadConfig()).toEqual(DEFAULTS);
    saveConfig({ effort: "high", python: "/opt/py" });
    expect(loadConfig()).toMatchObject({ effort: "high", python: "/opt/py", model: "gpt-6.3-astra" });
    expect(() => saveConfig({ effort: "max" as never })).toThrow(/invalid effort/);
  });
});

describe("cli helpers", () => {
  it("parses commands, values and boolean flags", () => {
    expect(parseArgs(["run", "fix", "the", "bug", "--effort", "low", "--dry-run"])).toEqual({ cmd: "run", pos: ["fix", "the", "bug"], flags: { effort: "low", "dry-run": true } });
    expect(parseArgs(["voice", "--seconds=6"]).flags).toEqual({ seconds: "6" });
  });
  it("checks python versions", () => {
    expect(pythonVersionOk("Python 3.10.12")).toBe(true);
    expect(pythonVersionOk("Python 3.9.18")).toBe(false);
    expect(pythonVersionOk("Python 3.14.3")).toBe(true);
  });
  it("parses SKILL.md frontmatter", () => {
    const { data, body } = parseFrontmatter("---\nname: fix\ndescription: \"Root-cause a bug\"\n---\n# Fix\nbody");
    expect(data).toEqual({ name: "fix", description: "Root-cause a bug" });
    expect(body).toBe("# Fix\nbody");
  });
});

describe("plugin", () => {
  it("manifest, marketplace, hooks and all six skills validate", () => {
    expect(validatePlugin()).toEqual([]);
  });
});
