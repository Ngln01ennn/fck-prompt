import json

import pytest

from fck_prompt_voice import intent
from fck_prompt_voice.intent import clean, detect_skill, extract_files, parse


def test_clean_strips_fillers_stutters_and_lead_words():
    raw = "Um so, uh, can you please like basically fix the the login bug, you know"
    assert clean(raw) == "fix the login bug"


def test_clean_keeps_meaningful_like():
    assert clean("make the header look like the docs site") == "make the header look like the docs site"


def test_spoken_file_names_are_normalized():
    assert clean("fix the bug in src slash auth dot ts") == "fix the bug in src/auth.ts"
    assert extract_files("update api/users.py and README.md, not users.pyc") == ["api/users.py", "README.md"]


@pytest.mark.parametrize(
    "text,skill,explicit",
    [
        ("$review the payment module", "review", True),
        ("dollar sign ship dark mode toggle", "ship", True),
        ("skill autoprompt add rate limiting", "autoprompt", True),
        ("the checkout page crashes on submit", "ui", False),  # earliest trigger wins: "page" before "crashes"
        ("checkout crashes when the cart is empty", "fix", False),
        ("build a CSV export for invoices", "ship", False),
        ("tell me what this repo does", "voice", False),
    ],
)
def test_detect_skill(text, skill, explicit):
    assert detect_skill(clean(text)) == (skill, explicit)


def test_parse_builds_spec_with_files_and_constraints():
    it = parse("uh fix the login bug in auth.ts but don't touch the session cookie logic", source="voice")
    assert it.skill == "fix"
    assert it.files == ["auth.ts"]
    assert it.goal == "Fix the login bug in auth.ts."
    assert it.constraints == ["Don't touch the session cookie logic."]
    prompt = it.to_prompt()
    assert prompt.splitlines()[0] == "$fix"
    assert "Files: auth.ts" in prompt
    assert "- Don't touch the session cookie logic." in prompt
    assert prompt.rstrip().endswith("ask only if something is blocking.)")


def test_parse_drops_bare_command_word_for_ship():
    it = parse("ship dark mode toggle in settings.tsx, keep the existing theme tokens")
    assert it.skill == "ship"
    assert it.goal == "Dark mode toggle in settings.tsx."
    assert it.constraints == ["Keep the existing theme tokens."]


def test_parse_without_files_asks_codex_to_find_them():
    it = parse("review the auth flow for security holes")
    assert "Files: find the relevant files yourself" in it.to_prompt()


def test_every_skill_has_a_done_when_line():
    assert set(intent.DONE_WHEN) == set(intent.SKILLS)


def test_cli_json_output(capsys):
    assert intent.main(["--json", "uh", "fix", "flaky", "test", "in", "tests/test_api.py"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["skill"] == "fix"
    assert data["files"] == ["tests/test_api.py"]
    assert data["prompt"].startswith("$fix\nGoal: ")
