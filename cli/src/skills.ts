import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

export const SKILL_NAMES = ["ship", "fix", "ui", "review", "voice", "autoprompt"] as const;

/** Repo / package root (cli/dist/*.js or cli/src/*.ts → two levels up). */
export function packageRoot(): string {
  return resolve(dirname(fileURLToPath(import.meta.url)), "..", "..");
}

export interface Skill {
  name: string;
  description: string;
  path: string;
  body: string;
}

export function parseFrontmatter(text: string): { data: Record<string, string>; body: string } {
  const m = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$/.exec(text);
  if (!m) return { data: {}, body: text };
  const data: Record<string, string> = {};
  for (const line of (m[1] ?? "").split(/\r?\n/)) {
    const kv = /^([A-Za-z_][\w-]*):\s*(.*)$/.exec(line);
    if (kv) data[kv[1]!] = (kv[2] ?? "").replace(/^["']|["']$/g, "").trim();
  }
  return { data, body: m[2] ?? "" };
}

export function loadSkills(root = packageRoot()): Skill[] {
  const dir = join(root, "skills");
  if (!existsSync(dir)) return [];
  return readdirSync(dir, { withFileTypes: true })
    .filter((d) => d.isDirectory() && existsSync(join(dir, d.name, "SKILL.md")))
    .map((d) => {
      const path = join(dir, d.name, "SKILL.md");
      const { data, body } = parseFrontmatter(readFileSync(path, "utf8"));
      return { name: data.name ?? "", description: data.description ?? "", path, body };
    });
}

const PLACEHOLDER = /\b(TODO|TBD|FIXME|lorem ipsum|XXX)\b|<(?:insert|your|placeholder)[^>]*>/i;

/** Structural checks for the plugin manifest, marketplace file and skills (run in CI). */
export function validatePlugin(root = packageRoot()): string[] {
  const errors: string[] = [];
  const read = (rel: string): any => {
    const p = join(root, rel);
    if (!existsSync(p)) {
      errors.push(`${rel}: missing`);
      return undefined;
    }
    try {
      return JSON.parse(readFileSync(p, "utf8"));
    } catch (e) {
      errors.push(`${rel}: invalid JSON (${(e as Error).message})`);
      return undefined;
    }
  };
  const m = read(".codex-plugin/plugin.json");
  if (m) {
    if (!/^[a-z0-9][a-z0-9-]*$/.test(m.name ?? "")) errors.push("plugin.json: name must be kebab-case");
    if (!/^\d+\.\d+\.\d+$/.test(m.version ?? "")) errors.push("plugin.json: version must be semver x.y.z");
    if (typeof m.description !== "string" || m.description.length < 10) errors.push("plugin.json: description is required");
    if (m.skills && m.skills !== "./skills/") errors.push('plugin.json: skills must point at "./skills/"');
    if (m.hooks && !String(m.hooks).startsWith("./")) errors.push('plugin.json: hooks path must start with "./"');
  }
  const mk = read(".agents/plugins/marketplace.json");
  if (mk) {
    const entry = (mk.plugins ?? []).find((p: any) => p.name === m?.name);
    if (!entry) errors.push("marketplace.json: no entry for the plugin");
    else {
      if (!String(entry.source?.path ?? "").startsWith("./")) errors.push('marketplace.json: source.path must start with "./"');
      if (!entry.policy?.installation || !entry.policy?.authentication) errors.push("marketplace.json: policy.installation/authentication required");
      if (!entry.category) errors.push("marketplace.json: category required");
    }
  }
  const hooks = read("hooks/hooks.json");
  if (hooks && !Array.isArray(hooks.hooks?.UserPromptSubmit)) errors.push("hooks/hooks.json: UserPromptSubmit hook missing");
  const skills = loadSkills(root);
  for (const want of SKILL_NAMES) {
    const s = skills.find((k) => k.path.includes(`${want}`) && k.name === want);
    if (!s) {
      errors.push(`skills/${want}/SKILL.md: missing or frontmatter name mismatch`);
      continue;
    }
    if (s.description.length < 40) errors.push(`skills/${want}: description too short to trigger reliably`);
    if (s.body.trim().length < 400) errors.push(`skills/${want}: body is too thin`);
    if (PLACEHOLDER.test(s.body) || PLACEHOLDER.test(s.description)) errors.push(`skills/${want}: contains a placeholder`);
  }
  return errors;
}
