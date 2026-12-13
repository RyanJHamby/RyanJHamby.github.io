#!/usr/bin/env python3
"""publint: the gate for anything that goes public.

Checks posts, READMEs, commit messages and resume text against the rules in
writing-rules/publint.toml. Deterministic, standard library only, no network.

Usage:
  python3 tools/publint.py FILE [FILE ...] [--profile post|page|readme|commit|resume]
                           [--claims claims.yaml] [--strict] [--rules PATH]

The profile is inferred from the path when --profile is not given:
  README*.md                       -> readme
  drafts/*/draft.md, content/writing/** -> post
  other content/*.md                -> page
  COMMIT_EDITMSG, *.commit         -> commit
  anything else                    -> page

Output: one line per finding, `path:line: BLOCK|WARN <rule> <name>: <detail>`.
Exit 1 if any BLOCK finding (or any WARN with --strict), else 0.

Baseline: `--baseline FILE` fails only on findings not listed in FILE, so CI
can block new problems while old ones are fixed over time. Entries ignore line
numbers, so edits that shift lines don't matter. `--write-baseline FILE`
records the current findings and exits 0.

Exceptions: put `<!-- publint: allow P3 reason="quoting a paper" -->` on the
line, or alone on the line above, to silence one or more rules (comma
separated) for that line. `<!-- publint: allow-file P3 reason="..." -->`
anywhere silences them for the whole file. A missing reason is an E1 block.
In commit messages use `publint: allow G1 reason="..."` on its own line.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_RULES = REPO / "writing-rules" / "publint.toml"
PROFILES = ("post", "page", "readme", "commit", "resume")

TAG = re.compile(r"\[(run|cite|est):([A-Za-z0-9_\-]+)\]")
FOOTNOTE = re.compile(r"\[\^[^\]]+\](?!:)")
# Same notion of "a number worth tagging" as tools/lint.py.
NUMBER = re.compile(
    r"(?<![\w./#-])\$?\d[\d,]*(\.\d+)?\s?(%|ms|s|W|kW|kWh|Wh|J|GB|tok/s|x|×)?(?![\w/-])"
)
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]"
)
ALLOW = re.compile(
    r"publint:\s*allow(?P<file>-file)?\s+(?P<ids>[A-Z]\d+(?:\s*,\s*[A-Z]\d+)*)"
    r"(?:\s+reason=\"(?P<reason>[^\"]*)\")?"
)
SENTENCE = re.compile(r"(?<=[.?!])\s+")


@dataclass
class Finding:
    path: str
    line: int
    severity: str
    rule: str
    name: str
    detail: str

    def key(self) -> str:
        """Baseline entry: everything except the line number."""
        return f"{self.path}\t{self.rule}\t{self.detail}"

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.severity.upper()} {self.rule} {self.name}: {self.detail}"


def load_rules(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def infer_profile(path: Path) -> str:
    name = path.name
    parts = path.parts
    if name.upper().startswith("README"):
        return "readme"
    if name == "COMMIT_EDITMSG" or name.endswith(".commit"):
        return "commit"
    if "resume" in name.lower():
        return "resume"
    if "drafts" in parts and name == "draft.md":
        return "post"
    if "content" in parts:
        return "post" if "writing" in parts and not name.startswith("_") else "page"
    return "page"


def blank_keep_lines(match: re.Match) -> str:
    """Replace a match with blank lines so line numbers stay correct."""
    return "\n" * match.group(0).count("\n")


def strip_markup(text: str) -> str:
    """Remove what is not prose: front matter, fenced and inline code, HTML
    comments and tags, link and image targets. Keeps line numbering."""
    text = re.sub(r"\A(---|\+\+\+)\n.*?\n\1\n", blank_keep_lines, text, flags=re.S)
    text = re.sub(r"^(```|~~~).*?^\1[^\n]*$", blank_keep_lines, text, flags=re.S | re.M)
    text = re.sub(r"<!--.*?-->", blank_keep_lines, text, flags=re.S)
    text = re.sub(r"`[^`\n]*`", "", text)
    text = re.sub(r"\]\([^)]*\)", "]", text)
    text = re.sub(r"<[^>\n]+>", "", text)
    text = re.sub(r"https?://\S+", "", text)
    return text


def strip_allowed_terms(line: str, terms: list[str]) -> str:
    for term in terms:
        line = re.sub(rf"\b{re.escape(term)}\b", "", line)
    return line


def parse_exceptions(raw: str, path: str, findings: list[Finding]) -> tuple[set[str], dict[int, set[str]]]:
    """Return (file-wide allowed rule IDs, {line number: allowed rule IDs})."""
    whole: set[str] = set()
    per_line: dict[int, set[str]] = {}
    lines = raw.splitlines()
    for i, line in enumerate(lines, 1):
        for m in ALLOW.finditer(line):
            ids = {s.strip() for s in m.group("ids").split(",")}
            if not (m.group("reason") or "").strip():
                findings.append(Finding(path, i, "block", "E1", "exception without a reason",
                                        f"allow {','.join(sorted(ids))} needs reason=\"...\""))
                continue
            if m.group("file"):
                whole |= ids
                continue
            # A comment alone on its line applies to the next line; otherwise to its own line.
            alone = re.fullmatch(r"\s*(<!--\s*)?" + re.escape(m.group(0)) + r"(\s*-->)?\s*", line)
            target = i + 1 if alone else i
            per_line.setdefault(target, set()).update(ids)
    return whole, per_line


def term_hash(phrase: str) -> str:
    return hashlib.sha256(phrase.lower().strip().encode()).hexdigest()


def load_claim_keys(path: Path) -> set[str]:
    keys = set()
    for line in path.read_text().splitlines():
        m = re.match(r"\s*-\s*key:\s*([A-Za-z0-9_\-]+)", line)
        if m:
            keys.add(m.group(1))
    return keys


class Linter:
    def __init__(self, rules: dict, strict: bool = False):
        self.rules = rules.get("rules", {})
        self.allow_terms = rules.get("allow", {}).get("terms", [])
        self.strict = strict

    def active(self, rule_id: str, profile: str) -> dict | None:
        rule = self.rules.get(rule_id)
        if rule and profile in rule.get("profiles", []):
            return rule
        return None

    def severity(self, rule: dict, profile: str) -> str:
        return rule.get("severity_by_profile", {}).get(profile, rule["severity"])

    def lint_text(self, raw: str, path: str, profile: str, claim_keys: set[str] | None = None) -> list[Finding]:
        findings: list[Finding] = []
        whole, per_line = parse_exceptions(raw, path, findings)

        def add(line_no: int, rule_id: str, detail: str, severity: str | None = None):
            rule = self.rules[rule_id]
            if rule_id in whole or rule_id in per_line.get(line_no, set()):
                return
            sev = severity or self.severity(rule, profile)
            findings.append(Finding(path, line_no, sev, rule_id, rule["name"], detail))

        if profile == "commit":
            raw = "\n".join(l for l in raw.splitlines() if not l.startswith("#"))
            prose = raw
        else:
            prose = strip_markup(raw)
        lines = prose.splitlines()

        # Phrase rules, line by line.
        phrase_rules = [r for r in ("P1", "P2", "P5", "P7", "P8", "P9", "C3", "C6", "C7")
                        if self.active(r, profile)]
        for i, line in enumerate(lines, 1):
            clean = strip_allowed_terms(line, self.allow_terms)
            low = clean.lower()
            tagged = bool(TAG.search(line))
            for rid in phrase_rules:
                if rid == "C3" and tagged:
                    continue
                seen = set()
                for pat in self.rules[rid]["patterns"]:
                    m = re.search(pat, low)
                    if m and m.group(0).strip() not in seen:
                        seen.add(m.group(0).strip())
                        add(i, rid, repr(m.group(0).strip()))

        self._emoji(lines, profile, add)
        self._triplets(lines, profile, add)
        self._em_dashes(lines, profile, add)
        self._bullets(lines, profile, add)
        self._markers(raw, profile, add)
        self._numbers(lines, profile, add, claim_keys)

        self._employer(lines, profile, add)
        self._commerce(raw, profile, add)

        if self.active("F1", profile) and "AI disclosure" not in raw:
            add(len(raw.splitlines()) or 1, "F1", "add the STYLE.md section 8 footer")
        if self.active("R1", profile) and len(Path(path).parts) == 1:  # top-level README only
            if not re.search(self.rules["R1"]["heading"], raw, re.I | re.M):
                add(1, "R1", "add a 'How this was built' or 'AI assistance' section")
        if self.active("R2", profile):
            badges = len(re.findall(r"!\[[^\]]*\]\([^)]*(badge|shields\.io)[^)]*\)", raw, re.I))
            if badges > self.rules["R2"]["max_badges"]:
                add(1, "R2", f"{badges} badges (max {self.rules['R2']['max_badges']})")
        if self.active("G1", profile):
            self._commit(raw, add)
        return findings

    def _employer(self, lines, profile, add):
        rule = self.active("X3", profile)
        if not rule:
            return
        wanted = set(rule["hashes"])
        for i, line in enumerate(lines, 1):
            words = re.findall(r"[a-z0-9][a-z0-9.\-]*[a-z0-9]|[a-z0-9]", line.lower())
            for n in (1, 2, 3):
                hit = next((" ".join(words[j:j + n]) for j in range(len(words) - n + 1)
                            if term_hash(" ".join(words[j:j + n])) in wanted), None)
                if hit:
                    # Print a hash prefix, not the term, so CI logs don't repeat it.
                    add(i, "X3", f"denylisted term (sha256 {term_hash(hit)[:8]})")
                    break

    def _commerce(self, raw, profile, add):
        rule = self.active("X5", profile)
        if not rule:
            return
        text = re.sub(r"^(```|~~~).*?^\1[^\n]*$", blank_keep_lines, raw, flags=re.S | re.M)
        for i, line in enumerate(text.splitlines(), 1):
            for pat in rule["patterns"]:
                m = re.search(pat, line, re.I)
                if m:
                    add(i, "X5", f"{m.group(0)!r}: needs Ryan's explicit OK")
                    break

    def _emoji(self, lines, profile, add):
        if not self.active("P4", profile):
            return
        for i, line in enumerate(lines, 1):
            if line.lstrip().startswith("|"):
                continue  # tables may use symbols as data
            m = EMOJI.search(line)
            if m:
                add(i, "P4", f"emoji {m.group(0)!r}")
            elif profile != "commit" and re.search(r"\w!(\s|$)", line) and not re.search(r"[\"“].*!.*[\"”]", line):
                add(i, "P4", "exclamation mark")

    def _triplets(self, lines, profile, add):
        rule = self.active("P6", profile)
        if not rule:
            return
        adj = set(rule["adjectives"])
        for i, line in enumerate(lines, 1):
            for m in re.finditer(r"\b([a-z]+), ([a-z]+),? and ([a-z]+)\b", line.lower()):
                if sum(w in adj for w in m.groups()) >= 2:
                    add(i, "P6", repr(m.group(0)))

    def _em_dashes(self, lines, profile, add):
        rule = self.active("P3", profile)
        if not rule:
            return
        words = sum(len(l.split()) for l in lines)
        dashes = [(i, l.count("—")) for i, l in enumerate(lines, 1) if "—" in l]
        total = sum(n for _, n in dashes)
        for i, line in enumerate(lines, 1):
            for sentence in SENTENCE.split(line):
                if sentence.count("—") >= 2:
                    add(i, "P3", "two or more em dashes in one sentence")
                    break
        if words >= rule["min_words"] and total:
            first = dashes[0][0]
            ratio = words / total
            if ratio < rule["block_words"]:
                add(first, "P3", f"{total} em dashes in {words} words "
                    f"(1 per {ratio:.0f}; block under 1 per {rule['block_words']})", severity="block")
            elif ratio < rule["warn_words"]:
                add(first, "P3", f"{total} em dashes in {words} words (1 per {ratio:.0f}; warn under 1 per {rule['warn_words']})")

    def _bullets(self, lines, profile, add):
        rule = self.active("P10", profile)
        if not rule:
            return
        body = [l for l in lines if l.strip() and not l.lstrip().startswith(("#", "|"))]
        if len(body) < rule["min_lines"]:
            return
        bullets = sum(bool(re.match(r"\s*([-*+]|\d+\.)\s", l)) for l in body)
        if bullets / len(body) > rule["max_ratio"]:
            add(1, "P10", f"{bullets} of {len(body)} prose lines are bullets")

    def _markers(self, raw, profile, add):
        rule = self.active("M1", profile)
        if not rule:
            return
        text = re.sub(r"<!--.*?-->", blank_keep_lines, raw, flags=re.S)
        pats = list(rule["patterns"]) + (rule.get("post_only", []) if profile == "post" else [])
        for i, line in enumerate(text.splitlines(), 1):
            for pat in pats:
                m = re.search(pat, line, re.I if "lorem" in pat else 0)
                if m:
                    add(i, "M1", repr(m.group(0)))

    def _numbers(self, lines, profile, add, claim_keys):
        c1 = self.active("C1", profile)
        c2 = self.active("C2", profile)
        for i, line in enumerate(lines, 1):
            stripped = line.lstrip()
            tags = TAG.findall(line)
            if c2 and claim_keys is not None:
                for _, key in tags:
                    if key not in claim_keys:
                        add(i, "C2", f"[{key}] not in claims.yaml")
            if not c1 or tags or FOOTNOTE.search(line):
                continue
            if stripped.startswith(("#", "|", "[", "**Published", "**Reproduce", "**Data", "**Raw data")):
                continue
            nums = [m.group(0).strip() for m in NUMBER.finditer(line)]
            nums = [n for n in nums if not re.fullmatch(r"(19|20)\d\d", n)]  # bare years
            nums = [n for n in nums if not re.fullmatch(r"\d", n)]  # single digits: list items, counts of things
            if nums:
                add(i, "C1", f"untagged {nums[:3]}")

    def _commit(self, raw, add):
        rule = self.rules["G1"]
        lines = [l for l in raw.splitlines() if not l.startswith("#")]
        subject = next((l for l in lines if l.strip()), "")
        line_no = lines.index(subject) + 1 if subject in lines else 1
        if subject.startswith(("Merge ", "Revert \"")):
            return
        for pat in rule["patterns"]:
            if re.search(pat, subject.strip().lower()):
                add(line_no, "G1", f"say what changed and why: {subject.strip()!r}")
                break
        if len(subject) > rule["max_subject"]:
            add(line_no, "G1", f"subject is {len(subject)} characters (max {rule['max_subject']})")

    def failed(self, findings: list[Finding]) -> bool:
        return any(f.severity == "block" or (self.strict and f.severity == "warn") for f in findings)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--hash-term", metavar="PHRASE", help="print the X3 hash for a phrase and exit")
    ap.add_argument("--profile", choices=PROFILES)
    ap.add_argument("--claims", type=Path, help="claims.yaml whose keys tags must resolve to")
    ap.add_argument("--strict", action="store_true", help="fail on WARN findings too")
    ap.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    ap.add_argument("--baseline", type=Path, help="known findings to tolerate (fail only on new ones)")
    ap.add_argument("--write-baseline", type=Path, help="write current findings to this file and exit 0")
    args = ap.parse_args(argv)
    if args.hash_term:
        print(term_hash(args.hash_term))
        return 0
    if not args.files:
        ap.error("no files given")

    linter = Linter(load_rules(args.rules), strict=args.strict)
    claim_keys = load_claim_keys(args.claims) if args.claims else None
    findings: list[Finding] = []
    for path in args.files:
        if not path.is_file():
            print(f"{path}: not a file", file=sys.stderr)
            return 2
        profile = args.profile or infer_profile(path)
        findings += linter.lint_text(path.read_text(errors="replace"), str(path), profile, claim_keys)

    if args.write_baseline:
        keys = sorted({f.key() for f in findings})
        header = "# publint baseline: known findings tolerated by CI. Shrink it; never grow it by hand.\n"
        args.write_baseline.write_text(header + "".join(k + "\n" for k in keys))
        print(f"Wrote {len(keys)} entries to {args.write_baseline}.")
        return 0

    known: set[str] = set()
    if args.baseline:
        known = {l for l in args.baseline.read_text().splitlines() if l and not l.startswith("#")}
    new = [f for f in findings if f.key() not in known]
    old = len(findings) - len(new)

    for f in new:
        print(f)
    blocks = sum(f.severity == "block" for f in new)
    warns = len(new) - blocks
    summary = f"\n{blocks} block, {warns} warn." if new else "OK: no new findings." if old else "OK: no findings."
    if old:
        summary += f" {old} known finding(s) in the baseline."
    if args.baseline:
        files = {str(p) for p in args.files}
        fixed = {k for k in known - {f.key() for f in findings} if k.split("\t", 1)[0] in files}
        if fixed:
            summary += f" {len(fixed)} baseline entr{'y' if len(fixed) == 1 else 'ies'} no longer found: regenerate the baseline to lock in the fix."
    print(summary)
    return 1 if linter.failed(new) else 0


if __name__ == "__main__":
    sys.exit(main())
