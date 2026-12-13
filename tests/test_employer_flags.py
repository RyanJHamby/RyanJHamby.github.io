"""tools/employer_flags.py: reports for the employer rules that need judgment."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "employer_flags.py"


def make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "proj"
    repo.mkdir()
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null"}

    def git(*args, when=None, email="me@personal.dev"):
        e = dict(env, GIT_AUTHOR_NAME="Me", GIT_AUTHOR_EMAIL=email,
                 GIT_COMMITTER_NAME="Me", GIT_COMMITTER_EMAIL=email)
        if when:
            e["GIT_AUTHOR_DATE"] = e["GIT_COMMITTER_DATE"] = when
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=e)

    git("init", "-q")
    (repo / "README.md").write_text("# Proj\n\nA voice agent with prosody controls.\n")
    git("add", "README.md")
    git("commit", "-q", "--no-gpg-sign", "-m", "Weekday noon", when="2026-12-09T12:00:00-05:00")
    (repo / "a.txt").write_text("a")
    git("add", "a.txt")
    git("commit", "-q", "--no-gpg-sign", "-m", "Saturday", when="2026-12-12T12:00:00-05:00")
    (repo / "b.txt").write_text("b")
    git("add", "b.txt")
    git("commit", "-q", "--no-gpg-sign", "-m", "Weekday night", when="2026-12-09T22:00:00-05:00",
        email="me@work.example")
    return repo


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def test_reports_work_hour_commits_identity_and_topic_overlap(tmp_path):
    repo = make_repo(tmp_path)
    done = run(str(repo), "--personal-email", "me@personal.dev")
    assert done.returncode == 0, done.stderr
    out = done.stdout
    assert "1 of 3 commits on weekdays 9:00-18:00" in out
    assert "Weekday noon" in out and "Saturday" not in out and "Weekday night" not in out
    assert "identity  commits authored as me@work.example" in out
    assert "mentions 'voice agent'" in out and "mentions 'prosody'" in out


def test_custom_hours_and_topics(tmp_path):
    repo = make_repo(tmp_path)
    topics = tmp_path / "topics.txt"
    topics.write_text("# comment\norder book\n")
    done = run(str(repo), "--hours", "20-23", "--topics", str(topics))
    assert "1 of 3 commits on weekdays 20:00-23:00" in done.stdout
    assert "overlap" not in done.stdout


def test_not_a_repo_still_exits_zero(tmp_path):
    done = run(str(tmp_path))
    assert done.returncode == 0 and "not a git repository" in done.stderr


def test_only_email_filters_commits(tmp_path):
    repo = make_repo(tmp_path)
    done = run(str(repo), "--only-email", "me@work.example")
    assert "0 of 1 commits" in done.stdout
