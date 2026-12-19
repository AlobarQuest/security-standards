import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

# A history search diffs every commit, which outgrows the limit the other git calls get.
_HISTORY_TIMEOUT_S = 300
_HISTORY_WORKERS = min(4, os.cpu_count() or 1)


@dataclass
class Hit:
    file: str
    line: int
    match: str


def _git(repo_path, *args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo_path, capture_output=True, text=True, timeout=30)


def is_git_repo(repo_path) -> bool:
    """True only if repo_path is inside a usable git work tree.
    The scan relies entirely on git; if this is False the scan must fail closed."""
    res = _git(repo_path, "rev-parse", "--is-inside-work-tree")
    return res.returncode == 0 and res.stdout.strip() == "true"


def root(repo_path) -> Path | None:
    """Return the containing worktree root, including from a subdirectory."""
    res = _git(repo_path, "rev-parse", "--show-toplevel")
    if res.returncode != 0:
        return None
    return Path(res.stdout.strip()).resolve()


def tracked_files(repo_path) -> list[str]:
    out = _git(repo_path, "ls-files").stdout
    return [p for p in out.splitlines() if p]


def grep_tracked(repo_path, pattern: str) -> list[Hit]:
    """Regex search across git-tracked files in the working tree."""
    repo_path = Path(repo_path)
    rx = re.compile(pattern)
    hits: list[Hit] = []
    for rel in tracked_files(repo_path):
        try:
            text = (repo_path / rel).read_text(errors="ignore")
        except OSError, UnicodeDecodeError:
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            m = rx.search(line)
            if m:
                hits.append(Hit(file=rel, line=i, match=m.group(0)))
    return hits


def _history_git(repo_path, *args, stdin: str | None = None) -> list[str]:
    """The lines a git command prints. Raises when git fails: an unread history isn't clean."""
    return subprocess.run(
        ["git", *args],
        cwd=repo_path,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=_HISTORY_TIMEOUT_S,
        check=True,
    ).stdout.splitlines()


def grep_history(repo_path, pattern: str) -> list[str]:
    """Commit SHAs whose diff added or removed a line matching the pattern.
    Runs `git log -G<pattern>` over every ref's commits, split between parallel processes.
    Returns full SHAs (newest first); empty if none."""
    commits = _history_git(repo_path, "rev-list", "--all")

    def search(part: list[str]) -> list[str]:
        args = ("log", "--no-walk", "--stdin", "-G", pattern, "--format=%H")
        return _history_git(repo_path, *args, stdin="\n".join(part) + "\n")

    # git log with no commits on stdin would search HEAD, so empty parts are dropped.
    parts = [part for n in range(_HISTORY_WORKERS) if (part := commits[n::_HISTORY_WORKERS])]
    with ThreadPoolExecutor(_HISTORY_WORKERS) as pool:
        found = {sha for shas in pool.map(search, parts) for sha in shas}
    return [sha for sha in commits if sha in found]


def is_ignored(repo_path, path: str) -> bool:
    """True if `path` is covered by .gitignore (git check-ignore exits 0)."""
    res = _git(repo_path, "check-ignore", "-q", path)
    return res.returncode == 0
