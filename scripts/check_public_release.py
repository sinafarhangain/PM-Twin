"""Check whether the current project tree is safe to publish.

Local-only files may remain on the developer's machine. They are acceptable
when excluded by .gitignore and, if a Git repository exists, are not tracked.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GITIGNORE = ROOT / ".gitignore"

EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "env", "ENV", "__pycache__",
    ".idea", ".vscode", ".pytest_cache", ".mypy_cache", ".ruff_cache",
}

LOCAL_ONLY_NAMES = {
    "plant.db", "train.csv", "test.csv", "live_log.txt",
}
LOCAL_ONLY_SUFFIXES = {
    ".pyc", ".pyo", ".rar", ".zip", ".bak", ".backup",
    ".sqlite", ".sqlite3", ".db", ".db-wal", ".db-shm",
}

REQUIRED_IGNORE_RULES = {
    "data/*.db",
    "data/*.db-*",
    "data/train.csv",
    "data/test.csv",
    "docs/live_log.txt",
    "*.rar",
    "*.zip",
    "__pycache__/",
    ".venv/",
}

TEXT_SUFFIXES = {
    ".py", ".txt", ".md", ".yml", ".yaml", ".toml", ".ini", ".cff",
}
SECRET_PATTERNS = [
    re.compile(
        r"""(?i)(api[_-]?key|client[_-]?secret|password|passwd|access[_-]?token)
        \s*[:=]\s*['"][^'"]{8,}['"]""",
        re.VERBOSE,
    ),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]

def run_git(*args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None

def is_git_repo() -> bool:
    result = run_git("rev-parse", "--is-inside-work-tree")
    return result is not None and result.returncode == 0

def is_tracked(relative_path: str) -> bool:
    result = run_git("ls-files", "--error-unmatch", "--", relative_path)
    return result is not None and result.returncode == 0

def is_ignored(relative_path: str) -> bool:
    result = run_git("check-ignore", "--no-index", "-q", "--", relative_path)
    return result is not None and result.returncode == 0

issues: list[str] = []
warnings: list[str] = []

if not GITIGNORE.is_file():
    issues.append("Missing .gitignore")
    ignore_lines: set[str] = set()
else:
    ignore_lines = {
        line.strip()
        for line in GITIGNORE.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    missing_rules = sorted(REQUIRED_IGNORE_RULES - ignore_lines)
    if missing_rules:
        issues.extend(f"Missing .gitignore rule: {rule}" for rule in missing_rules)

git_available = is_git_repo()

for current_root, dirs, files in os.walk(ROOT):
    dirs[:] = [name for name in dirs if name not in EXCLUDED_DIRS]

    for filename in files:
        path = Path(current_root) / filename
        relative = path.relative_to(ROOT).as_posix()

        # Ignore files inside excluded directories even if traversal reaches them.
        if any(part in EXCLUDED_DIRS for part in Path(relative).parts):
            continue

        local_only = (
            filename in LOCAL_ONLY_NAMES
            or path.suffix.lower() in LOCAL_ONLY_SUFFIXES
            or filename.startswith(".env") and filename != ".env.example"
        )

        if local_only:
            if git_available:
                if is_tracked(relative):
                    issues.append(f"Local-only file is tracked by Git: {relative}")
                elif not is_ignored(relative):
                    issues.append(f"Local-only file is not ignored by Git: {relative}")
            else:
                # Before git init, verify that the expected ignore rules exist.
                if relative == "data/plant.db" and "data/*.db" not in ignore_lines:
                    issues.append(f"Local database is not covered by .gitignore: {relative}")
                elif relative == "data/train.csv" and "data/train.csv" not in ignore_lines:
                    issues.append(f"Generated dataset is not covered by .gitignore: {relative}")
                elif relative == "data/test.csv" and "data/test.csv" not in ignore_lines:
                    issues.append(f"Generated dataset is not covered by .gitignore: {relative}")
                elif relative == "docs/live_log.txt" and "docs/live_log.txt" not in ignore_lines:
                    issues.append(f"Local log is not covered by .gitignore: {relative}")
            continue

        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue

        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        for pattern in SECRET_PATTERNS:
            if pattern.search(content):
                issues.append(f"Possible secret pattern: {relative}")
                break

if issues:
    print("PUBLIC RELEASE CHECK: FAIL")
    for issue in issues:
        print(f" - {issue}")
    sys.exit(1)

print("PUBLIC RELEASE CHECK: PASS")
print("Local-only files are excluded from Git; they were not deleted.")
if git_available:
    print("Git repository detected; tracked-file status was checked.")
else:
    print("Git repository not initialized yet; .gitignore rules were checked.")
