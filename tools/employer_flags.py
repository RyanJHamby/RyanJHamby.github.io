#!/usr/bin/env python3
"""Flags for the employer rules that need Ryan's judgment, not a hard block.

Ryan's rules: don't work within the employer's space of products and
inventions, and don't use the employer's time or resources. A script can't
decide either one, so this one only reports what a human should look at:

  time      commits whose author time (in the author's own UTC offset) falls on
            a weekday inside working hours
  identity  commits authored with an email that isn't on the personal list
  overlap   README lines that mention topics near the employer's product space

Usage:
  python3 tools/employer_flags.py REPO [REPO ...] [--since 2026-01-01]
         [--hours 9-18] [--personal-email a@x.com ...] [--only-email a@x.com ...]
         [--topics FILE]

Always exits 0: these are prompts for the weekly review, not failures.
Standard library only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

# Topics near a voice and emotion AI product space. Edit freely; this list is
# about subject matter, not about any employer's internals.
DEFAULT_TOPICS = [
    "emotion recognition", "emotion detection", "affective computing", "facial expression",
    "vocal expression", "prosody", "empathic", "expressive speech", "expressive tts",
    "text-to-speech", "speech-to-speech", "voice agent", "voice assistant", "speech emotion",
    "sentiment from voice", "voice cloning",
]


def git_commits(repo: Path, since: str | None) -> list[tuple[str, str, datetime, str]]:
    """Return (sha, author email, author time with its own offset, subject)."""
    cmd = ["git", "-C", str(repo), "log", "--no-merges", "--format=%H%x1f%ae%x1f%aI%x1f%s"]
    if since:
        cmd.append(f"--since={since}")
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    commits = []
    for line in out.splitlines():
        sha, email, when, subject = line.split("\x1f", 3)
        commits.append((sha, email, datetime.fromisoformat(when), subject))
    return commits


def in_work_hours(when: datetime, start: int, end: int) -> bool:
    return when.weekday() < 5 and start <= when.hour < end


def topic_hits(text: str, topics: list[str]) -> list[tuple[int, str]]:
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        for topic in topics:
            if re.search(rf"\b{re.escape(topic)}\b", low):
                hits.append((i, topic))
    return hits


def report(repo: Path, args, topics: list[str]) -> list[str]:
    lines = []
    start, end = (int(x) for x in args.hours.split("-"))
    commits = git_commits(repo, args.since)
    if args.only_email:
        only = {e.lower() for e in args.only_email}
        commits = [c for c in commits if c[1].lower() in only]
    timed = [c for c in commits if in_work_hours(c[2], start, end)]
    if commits:
        share = 100 * len(timed) / len(commits)
        lines.append(f"{repo.resolve().name}: {len(timed)} of {len(commits)} commits on weekdays {start}:00-{end}:00 "
                     f"author-local time ({share:.0f}%)")
        for sha, _, when, subject in timed[: args.show]:
            lines.append(f"  time      {sha[:7]} {when:%a %Y-%m-%d %H:%M %z} {subject[:60]}")
    if args.personal_email:
        personal = {e.lower() for e in args.personal_email}
        other = sorted({c[1] for c in commits if c[1].lower() not in personal and "noreply" not in c[1].lower()})
        for email in other:
            lines.append(f"  identity  commits authored as {email}")
    readme = next((p for p in (repo / "README.md", repo / "readme.md") if p.is_file()), None)
    if readme:
        for n, topic in topic_hits(readme.read_text(errors="replace"), topics):
            lines.append(f"  overlap   README.md:{n} mentions '{topic}'")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("repos", nargs="+", type=Path)
    ap.add_argument("--since")
    ap.add_argument("--hours", default="9-18", help="working hours as START-END, 24h (default 9-18)")
    ap.add_argument("--personal-email", action="append", default=[])
    ap.add_argument("--only-email", action="append", default=[],
                    help="count only commits by these author emails (e.g. leave out agent commits)")
    ap.add_argument("--topics", type=Path, help="file with one topic per line (replaces the defaults)")
    ap.add_argument("--show", type=int, default=5, help="work-hours commits to list per repo")
    args = ap.parse_args(argv)
    topics = DEFAULT_TOPICS
    if args.topics:
        topics = [t.strip().lower() for t in args.topics.read_text().splitlines()
                  if t.strip() and not t.startswith("#")]
    for repo in args.repos:
        try:
            for line in report(repo, args, topics):
                print(line)
        except subprocess.CalledProcessError as e:
            print(f"{repo}: not a git repository ({e.stderr.strip()})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
