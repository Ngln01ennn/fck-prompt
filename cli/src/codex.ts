import { spawn } from "node:child_process";

export const EFFORTS = ["minimal", "low", "medium", "high", "xhigh"] as const;
export const SANDBOXES = ["read-only", "workspace-write", "danger-full-access"] as const;
export type Effort = (typeof EFFORTS)[number];
export type Sandbox = (typeof SANDBOXES)[number];

export interface CodexOptions {
  model: string;
  effort: Effort;
  sandbox: Sandbox;
  cwd?: string;
  skipGitRepoCheck?: boolean;
  json?: boolean;
  extraArgs?: string[];
}

export function assertEffort(v: string): Effort {
  if (!(EFFORTS as readonly string[]).includes(v)) throw new Error(`invalid effort "${v}" (use ${EFFORTS.join(", ")})`);
  return v as Effort;
}

export function assertSandbox(v: string): Sandbox {
  if (!(SANDBOXES as readonly string[]).includes(v)) throw new Error(`invalid sandbox "${v}" (use ${SANDBOXES.join(", ")})`);
  return v as Sandbox;
}

/** Arguments for `codex exec`; the prompt itself always goes through stdin ("-"), never argv. */
export function buildCodexArgs(o: CodexOptions): string[] {
  const args = ["exec", "-m", o.model, "--sandbox", assertSandbox(o.sandbox), "-c", `model_reasoning_effort="${assertEffort(o.effort)}"`];
  if (o.cwd) args.push("--cd", o.cwd);
  if (o.skipGitRepoCheck) args.push("--skip-git-repo-check");
  if (o.json) args.push("--json");
  if (o.extraArgs?.length) args.push(...o.extraArgs);
  args.push("-");
  return args;
}

const quote = (a: string) => (/^[\w@%+=:,./-]+$/.test(a) ? a : `'${a.replace(/'/g, `'\\''`)}'`);

/** The equivalent shell line, for --dry-run and logs. */
export function describeCommand(bin: string, args: string[]): string {
  return [bin, ...args].map(quote).join(" ");
}

export interface RunResult {
  code: number;
  stdout?: string;
}

/**
 * Pipe `prompt` into `codex exec`. Output streams to the terminal unless `capture` is set.
 * `bin`/`binArgs` exist so tests (and wrappers) can stand in for the real binary.
 */
export function runCodex(
  prompt: string,
  o: CodexOptions,
  run: { bin?: string; binArgs?: string[]; capture?: boolean } = {},
): Promise<RunResult> {
  const bin = run.bin ?? "codex";
  const args = [...(run.binArgs ?? []), ...buildCodexArgs(o)];
  return new Promise((resolve, reject) => {
    const child = spawn(bin, args, {
      stdio: ["pipe", run.capture ? "pipe" : "inherit", "inherit"],
      shell: process.platform === "win32" && !run.bin, // the npm `codex` shim is a .cmd on Windows
    });
    let out = "";
    child.stdout?.on("data", (d: Buffer) => (out += d.toString()));
    child.on("error", (e: NodeJS.ErrnoException) =>
      reject(e.code === "ENOENT" ? new Error("codex CLI not found: npm i -g @openai/codex, then `codex login`") : e),
    );
    child.on("close", (code) => resolve({ code: code ?? 1, stdout: run.capture ? out : undefined }));
    child.stdin?.end(prompt.endsWith("\n") ? prompt : prompt + "\n");
  });
}
