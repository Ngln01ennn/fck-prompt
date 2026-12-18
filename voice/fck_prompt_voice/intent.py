"""Speech-to-spec cleaner.

Turns a rough spoken or typed sentence into a short task spec that starts with a Codex skill
invocation (``$ship``, ``$fix``, ``$ui``, ``$review``, ``$voice`` or ``$autoprompt``). It is
deterministic and dependency-free on purpose: the model does the thinking, this module only
removes noise and puts the pieces where the skill expects them.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field

SKILLS = ("ship", "fix", "ui", "review", "voice", "autoprompt")

# Multi-word fillers first, so "you know" goes before "you".
FILLER_PHRASES = (
    "i want you to", "i need you to", "i'd like you to", "i would like you to",
    "can you please", "could you please", "would you please", "can you", "could you", "would you",
    "if you can", "if possible", "you know", "i mean", "kind of", "sort of", "or something",
    "or whatever", "so yeah", "okay so", "ok so", "and stuff",
)
FILLER_WORDS = ("um", "umm", "uh", "uhh", "erm", "er", "ah", "hmm", "mm", "please", "basically", "literally", "yeah")
LEADING_WORDS = ("so", "okay", "ok", "alright", "right", "well", "and", "hey", "just")

# Earliest trigger in the sentence wins; explicit "$skill" always wins.
TRIGGERS: dict[str, tuple[str, ...]] = {
    "fix": ("fix", "debug", "bug", "broken", "crash", "crashes", "error", "failing", "regression"),
    "review": ("review", "audit", "look over", "code review", "sanity check"),
    "ui": ("ui", "page", "screen", "landing", "layout", "component", "design", "styling", "css", "responsive"),
    "ship": ("ship", "build", "implement", "add", "create", "feature", "wire up", "integrate"),
    "autoprompt": ("autoprompt", "spec", "plan out", "write a prompt"),
}

EXTENSIONS = (
    "py", "ts", "tsx", "js", "jsx", "mjs", "cjs", "go", "rs", "java", "kt", "swift", "rb", "php", "cs",
    "cpp", "c", "h", "hpp", "css", "scss", "html", "vue", "svelte", "md", "json", "yaml", "yml", "toml",
    "sql", "sh", "ps1",
)
_EXT = "|".join(sorted(EXTENSIONS, key=len, reverse=True))
FILE_RE = re.compile(rf"(?<![\w/.-])((?:[\w.-]+/)*[\w-]+(?:\.[\w-]+)*\.(?:{_EXT}))(?![\w])")
SPOKEN_EXT_RE = re.compile(rf"\b([\w-]+)\s+dot\s+({_EXT})\b", re.IGNORECASE)
SPOKEN_SLASH_RE = re.compile(r"\b([\w.-]+)\s+slash\s+(?=[\w.-])", re.IGNORECASE)
EXPLICIT_RE = re.compile(r"(?:\$|\bdollar(?:\s+sign)?\s+|\bskill\s+)(" + "|".join(SKILLS) + r")\b", re.IGNORECASE)
CONSTRAINT_RE = re.compile(
    r"\b(don't|do not|dont|never|without|keep|only|must|no new|avoid|leave)\b", re.IGNORECASE
)

DONE_WHEN = {
    "ship": "the feature works end to end, tests cover it and pass, and you show the diff summary.",
    "fix": "a regression test fails before the patch and passes after it, and the full suite is green.",
    "ui": "the screen renders at 375px and 1280px without overflow, and you list what you checked.",
    "review": "findings are ranked by severity with file:line and a concrete patch for each.",
    "voice": "you restate the goal in one line, do the work, and report what changed.",
    "autoprompt": "the spec is written, AGENTS.md is updated if the rule is durable, and nothing else changed.",
}


@dataclass
class Intent:
    skill: str
    goal: str
    files: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    raw: str = ""
    cleaned: str = ""
    explicit: bool = False
    source: str = "text"

    def to_prompt(self) -> str:
        lines = [f"${self.skill}", f"Goal: {self.goal}"]
        lines.append("Files: " + (", ".join(self.files) if self.files else "find the relevant files yourself"))
        if self.constraints:
            lines.append("Constraints:")
            lines.extend(f"- {c}" for c in self.constraints)
        lines.append(f"Done when: {DONE_WHEN[self.skill]}")
        if self.source == "voice":
            lines.append("(Transcribed from speech and cleaned by fck-prompt; ask only if something is blocking.)")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["prompt"] = self.to_prompt()
        return data


def _normalize_spoken(text: str) -> str:
    text = SPOKEN_SLASH_RE.sub(lambda m: m.group(1) + "/", text)
    return SPOKEN_EXT_RE.sub(lambda m: f"{m.group(1)}.{m.group(2).lower()}", text)


def clean(text: str) -> str:
    """Remove fillers, stutters and leading discourse words; keep the meaning."""
    t = " ".join(text.replace("\n", " ").split())
    t = _normalize_spoken(t)
    for phrase in FILLER_PHRASES:
        t = re.sub(rf"\b{re.escape(phrase)}\b[,]?\s*", "", t, flags=re.IGNORECASE)
    for word in FILLER_WORDS:
        t = re.sub(rf"(?:^|(?<=\s)|(?<=,)){re.escape(word)}\b[,.]?\s*", "", t, flags=re.IGNORECASE)
    # filler "like" in front of a verb ("like fix the bug"), not the comparison ("look like the docs")
    t = re.sub(r"\blike\s+(?=(?:fix|add|build|make|review|ship|update|remove|change|create|write|debug|refactor|test)\b)", "", t, flags=re.IGNORECASE)
    # stutters: "the the", "fix fix"
    t = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r",\s*,", ",", t)
    t = t.strip(" ,;")
    # leading discourse words, repeatedly ("so okay just fix ...")
    while True:
        m = re.match(rf"^(?:{'|'.join(LEADING_WORDS)})\b[,]?\s+", t, flags=re.IGNORECASE)
        if not m:
            break
        t = t[m.end():]
    return " ".join(t.split())


def detect_skill(text: str, default: str = "voice") -> tuple[str, bool]:
    m = EXPLICIT_RE.search(text)
    if m:
        return m.group(1).lower(), True
    lowered = text.lower()
    best: tuple[int, str] | None = None
    for skill, words in TRIGGERS.items():
        for w in words:
            hit = re.search(rf"\b{re.escape(w)}\b", lowered)
            if hit and (best is None or hit.start() < best[0]):
                best = (hit.start(), skill)
    return (best[1], False) if best else (default, False)


def extract_files(text: str) -> list[str]:
    seen: list[str] = []
    for m in FILE_RE.finditer(text):
        f = m.group(1).strip(".")
        if f not in seen:
            seen.append(f)
    return seen


def _sentence(s: str) -> str:
    s = s.strip(" ,;")
    if not s:
        return s
    s = s[0].upper() + s[1:]
    return s if s[-1] in ".!?" else s + "."


def split_constraints(text: str) -> tuple[str, list[str]]:
    """Separate 'don't touch X' style clauses from the goal."""
    parts = re.split(r"(?:[.;]\s+|,\s*but\s+|\s+but\s+|,\s+(?:and\s+)?(?=(?:don't|do not|dont|never|keep|only|avoid|without|leave)\b))", text)
    goal_parts, constraints = [], []
    for i, p in enumerate(p.strip() for p in parts):
        if not p:
            continue
        if i > 0 and CONSTRAINT_RE.search(p):
            constraints.append(_sentence(p))
        else:
            goal_parts.append(p)
    return _sentence(". ".join(goal_parts)), constraints


def parse(text: str, source: str = "text", default_skill: str = "voice") -> Intent:
    raw = text
    cleaned = clean(text)
    skill, explicit = detect_skill(cleaned, default=default_skill)
    body = EXPLICIT_RE.sub("", cleaned).strip(" ,:")
    # a bare command word at the start ("ship dark mode toggle") is not part of the goal
    body = re.sub(rf"^(?:{skill})\b[,:]?\s+", "", body, flags=re.IGNORECASE) if skill in ("ship", "autoprompt") else body
    goal, constraints = split_constraints(body or cleaned)
    return Intent(skill=skill, goal=goal or _sentence(cleaned), files=extract_files(cleaned),
                  constraints=constraints, raw=raw, cleaned=cleaned, explicit=explicit, source=source)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m fck_prompt_voice.intent", description="Clean a rough sentence into a Codex task spec.")
    ap.add_argument("text", nargs="*", help="the rough sentence (reads stdin when omitted)")
    ap.add_argument("--json", action="store_true", help="print the full intent as JSON")
    ap.add_argument("--source", choices=("text", "voice"), default="text")
    ap.add_argument("--default-skill", choices=SKILLS, default="voice")
    a = ap.parse_args(argv)
    text = " ".join(a.text) if a.text else sys.stdin.read()
    if not text.strip():
        ap.error("nothing to clean")
    intent = parse(text, source=a.source, default_skill=a.default_skill)
    print(json.dumps(intent.to_dict(), ensure_ascii=False) if a.json else intent.to_prompt())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
