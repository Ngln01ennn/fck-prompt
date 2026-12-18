import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { assertEffort, assertSandbox, type Effort, type Sandbox } from "./codex.js";

export interface Config {
  model: string;
  effort: Effort;
  sandbox: Sandbox;
  python: string;
  stt: "auto" | "faster-whisper" | "whisper.cpp" | "openai";
  hotkey: string;
  confirm: boolean;
}

export const DEFAULTS: Config = {
  model: "gpt-6.3-astra",
  effort: "medium",
  sandbox: "workspace-write",
  python: process.platform === "win32" ? "python" : "python3",
  stt: "auto",
  hotkey: "f9",
  confirm: true,
};

export function configDir(): string {
  return process.env.FCK_PROMPT_HOME ?? join(homedir(), ".fck-prompt");
}

export function configPath(): string {
  return join(configDir(), "config.json");
}

export function loadConfig(): Config {
  const p = configPath();
  if (!existsSync(p)) return { ...DEFAULTS };
  let raw: Partial<Config>;
  try {
    raw = JSON.parse(readFileSync(p, "utf8")) as Partial<Config>;
  } catch (e) {
    throw new Error(`could not parse ${p}: ${(e as Error).message}`);
  }
  const cfg = { ...DEFAULTS, ...raw };
  assertEffort(cfg.effort);
  assertSandbox(cfg.sandbox);
  return cfg;
}

export function saveConfig(patch: Partial<Config>): Config {
  const cfg = { ...loadConfig(), ...patch };
  assertEffort(cfg.effort);
  assertSandbox(cfg.sandbox);
  mkdirSync(dirname(configPath()), { recursive: true });
  writeFileSync(configPath(), JSON.stringify(cfg, null, 2) + "\n");
  return cfg;
}
