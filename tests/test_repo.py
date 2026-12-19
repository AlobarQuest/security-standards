import subprocess

import pytest

from security_scan import repo


def test_grep_tracked_finds_pattern_with_location(git_repo):
    git_repo.write("a.txt", "hello\nTOKEN=0.45eb083f-4b05-4251-924d-b46700e5a643.K:V==\n")
    git_repo.commit()
    hits = repo.grep_tracked(git_repo.path, r"0\.[0-9a-f-]{36}\.")
    assert len(hits) == 1
    assert hits[0].file == "a.txt" and hits[0].line == 2
    assert "0.45eb083f" in hits[0].match


def test_grep_tracked_ignores_untracked(git_repo):
    git_repo.write("tracked.txt", "clean\n")
    git_repo.commit()
    git_repo.write("untracked.txt", "0.45eb083f-4b05-4251-924d-b46700e5a643.K:V==\n")
    assert repo.grep_tracked(git_repo.path, r"0\.[0-9a-f-]{36}\.") == []


def test_grep_history_finds_removed_secret(git_repo):
    git_repo.write("a.txt", "0.45eb083f-4b05-4251-924d-b46700e5a643.K:V==\n")
    git_repo.commit("add secret")
    git_repo.write("a.txt", "clean\n")
    git_repo.commit("remove secret")
    assert repo.grep_tracked(git_repo.path, r"0\.[0-9a-f-]{36}\.") == []
    assert repo.grep_history(git_repo.path, r"0\.[0-9a-f-]{36}\.")  # still in history (non-empty)


def test_grep_history_reports_every_matching_commit_newest_first(git_repo):
    """More commits than parallel parts, with matches in several parts and on another branch."""

    def git(*args):
        cmd = ["git", *args]
        out = subprocess.run(cmd, cwd=git_repo.path, check=True, capture_output=True, text=True)
        return out.stdout.strip()

    matching = []
    for n in range(10):
        if n == 8:
            git("checkout", "-q", "-b", "side")
        git_repo.write(f"f{n}.txt", "needle\n" if n in (0, 3, 5, 9) else "clean\n")
        git_repo.commit(f"c{n}")
        if n in (0, 3, 5, 9):
            matching.append(git("rev-parse", "HEAD"))
    git("checkout", "-q", "--detach", "HEAD~2")
    assert sorted(repo.grep_history(git_repo.path, "needle")) == sorted(matching)
    order = git("rev-list", "--all").splitlines()
    assert repo.grep_history(git_repo.path, "needle") == [s for s in order if s in matching]


def test_grep_history_of_a_repo_with_no_commits_is_empty(git_repo):
    assert repo.grep_history(git_repo.path, "needle") == []


def test_grep_history_raises_when_git_fails(git_repo):
    """An unreadable history must never look like a clean one."""
    git_repo.write("a.txt", "x\n")
    git_repo.commit()
    with pytest.raises(subprocess.CalledProcessError):
        repo.grep_history(git_repo.path, "(")


def test_is_ignored(git_repo):
    git_repo.write(".gitignore", "*.env\n")
    git_repo.commit()
    assert repo.is_ignored(git_repo.path, "secrets.env") is True
    assert repo.is_ignored(git_repo.path, "main.py") is False


def test_is_git_repo(git_repo, tmp_path):
    assert repo.is_git_repo(git_repo.path) is True
    plain = tmp_path / "plain"
    plain.mkdir()
    assert repo.is_git_repo(plain) is False
