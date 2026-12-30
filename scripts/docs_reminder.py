"""Reminds when the code of a module is committed without its description in docs/dev/modules/.

Runs before every commit (.githooks/pre-commit) and never stops it: whether something lasting has
changed is for people to decide. For an older commit:  python scripts/docs_reminder.py <commit>
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = "docs/dev/modules"
CODE = re.compile(r"(?:backend/apps|frontend/src/modules)/([^/]+)/(.+)")
# They follow the rules, but are not rules themselves.
NOT_RULES = re.compile(r"(^|/)(tests|migrations|__pycache__)/|\.test\.tsx?$|(^|/)__init__\.py$")


def descriptions(root: Path = ROOT) -> dict[str, str]:
    """``{module: name of its description}``. A description names the screens that belong to it."""
    found: dict[str, str] = {}
    files = sorted(path for path in (root / DOCS).glob("*.md") if path.stem != "README")
    for path in files:
        for screens in re.findall(r"src/modules/([\w-]+)", path.read_text(encoding="utf-8")):
            found.setdefault(screens, path.stem)
    return found | {path.stem: path.stem for path in files}


def reminders(changed: list[str], known: dict[str, str]) -> tuple[list[str], list[str]]:
    """Descriptions that were not touched together with their code, and modules that have none."""
    modules = {
        match[1] for path in changed if (match := CODE.fullmatch(path)) and not NOT_RULES.search(match[2])
    }
    touched = {Path(path).stem for path in changed if path.startswith(f"{DOCS}/")}
    forgotten = {known[module] for module in modules if module in known} - touched
    return sorted(forgotten), sorted(modules - set(known))


def changed_files(commit: str | None) -> list[str]:
    command = ["show", "--format=", commit] if commit else ["diff", "--cached"]
    result = subprocess.run(
        ["git", *command, "--name-only", "-z"], cwd=ROOT, capture_output=True, check=True, encoding="utf-8"
    )
    return [path for path in result.stdout.split("\0") if path]


def main() -> None:
    forgotten, missing = reminders(changed_files(sys.argv[1] if len(sys.argv) > 1 else None), descriptions())
    if forgotten:
        print("REMINDER: this code is committed without a change in its description:")
        print(*(f"  {DOCS}/{name}.md" for name in forgotten), sep="\n")
        print("If a rule, a reason or a trap has changed, describe it. Otherwise there is nothing to do.")
    if missing:
        print(f"REMINDER: modules without a description in {DOCS}/: {', '.join(missing)}")


if __name__ == "__main__":
    main()
