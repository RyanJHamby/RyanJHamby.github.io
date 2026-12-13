"""tools/publint.py: the public-content gate.

All fixtures are written into tmp_path or passed as strings. Nothing under content/ or drafts/ is read
or written, except the smoke test that loads the real rules file.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools" / "publint.py"
sys.path.insert(0, str(REPO / "tools"))

import publint  # noqa: E402

RULES = publint.load_rules(publint.DEFAULT_RULES)
FOOTER = "\n\n**AI disclosure:** Drafted from my notes; numbers verified by hand.\n"


def lint(text: str, profile: str = "post", claims: set[str] | None = None, strict: bool = False):
    linter = publint.Linter(RULES, strict=strict)
    return linter.lint_text(text, "x.md", profile, claims)


def ids(findings) -> list[str]:
    return [f.rule for f in findings]


def sev(findings, rule: str) -> str:
    return next(f.severity for f in findings if f.rule == rule)


# Prose rules -----------------------------------------------------------------------------------

@pytest.mark.parametrize("phrase", ["Let's delve into it.", "A seamless setup.", "We leverage caching.",
                                    "This will unlock speed.", "It's worth noting that it works."])
def test_banned_phrases_block(phrase):
    f = lint(phrase + FOOTER)
    assert "P1" in ids(f) and sev(f, "P1") == "block"


def test_clean_post_passes():
    text = "I measured p99 latency at 35 ms [run:p99_base] on one H100.\n" + FOOTER
    assert lint(text) == []


def test_allowlisted_proper_noun_is_not_flagged():
    text = "PJM used HyperQ, a tool from Tapestry, to review documents." + FOOTER
    assert "P1" not in ids(lint(text))


def test_lowercase_tapestry_still_flagged():
    assert "P1" in ids(lint("A rich tapestry of tools." + FOOTER))


def test_utilization_is_a_technical_term_not_a_banned_verb():
    assert "P1" not in ids(lint("GPU utilization stayed flat." + FOOTER))
    assert "P1" in ids(lint("I utilized the GPU." + FOOTER))


def test_code_blocks_inline_code_links_and_comments_are_ignored():
    text = (
        "Plain sentence.\n\n```python\nleverage = 'seamless'  # 99%\n```\n\n"
        "Run `delve --fast` here. See [docs](https://x.dev/leverage).\n"
        "<!-- seamless notes 42% -->\n" + FOOTER
    )
    assert lint(text) == []


def test_front_matter_is_ignored():
    text = '+++\ntitle = "Seamless 99%"\n+++\n\nBody text.' + FOOTER
    assert lint(text) == []


def test_puffery_warns():
    f = lint("A powerful and comprehensive tool." + FOOTER)
    assert sev(f, "P2") == "warn"


def test_emoji_blocks_in_prose_but_not_in_tables():
    assert "P4" in ids(lint("Shipped it \U0001F680" + FOOTER))
    assert "P4" not in ids(lint("| status | ✅ |\n|---|---|" + FOOTER))


def test_exclamation_blocks_outside_quotes():
    assert "P4" in ids(lint("It worked!" + FOOTER))
    assert "P4" not in ids(lint('He said "it worked!" and left.' + FOOTER))


def test_formula_constructions_block():
    assert "P5" in ids(lint("It's not just a cache, it's a database." + FOOTER))
    assert "P5" in ids(lint("Here's the thing: it was slow." + FOOTER))


def test_triplet_padding_warns_only_for_generic_qualities():
    assert "P6" in ids(lint("Fast, scalable, and reliable storage." + FOOTER))
    assert "P6" not in ids(lint("I tested Rust, Go, and Python." + FOOTER))


def test_assistant_residue_blocks():
    assert "P8" in ids(lint("Certainly! Here is the post." + FOOTER))
    assert "P8" in ids(lint("I hope this helps." + FOOTER))


def test_summary_closer_blocks():
    assert "P9" in ids(lint("In conclusion, caching matters." + FOOTER))


def test_bullet_soup_warns():
    text = "\n".join(["Intro line."] + [f"- point {chr(97 + i)}" for i in range(24)]) + FOOTER
    assert "P10" in ids(lint(text))


# Em dashes ----------------------------------------------------------------------------------------

def words(n: int) -> str:
    return " ".join(["word"] * n)


def test_em_dash_density_levels():
    ok = words(300) + " a — b." + FOOTER
    warn = words(200) + " a — b. c — d." + FOOTER
    block = words(200) + " a — b. c — d. e — f. g — h." + FOOTER
    assert "P3" not in ids(lint(ok))
    assert sev(lint(warn), "P3") == "warn"
    assert sev(lint(block), "P3") == "block"


def test_two_em_dashes_in_one_sentence_warn():
    assert "P3" in ids(lint("The cache — the hot one — missed." + FOOTER))


# Claims -------------------------------------------------------------------------------------------

def test_untagged_number_blocks_in_post_warns_in_readme():
    assert sev(lint("Throughput rose 40% overall." + FOOTER), "C1") == "block"
    readme = "# x\n\nThroughput rose 40% overall.\n\n## How this was built\n\nBy hand.\n"
    assert sev(lint(readme, "readme"), "C1") == "warn"


def test_tag_footnote_year_and_single_digit_are_not_untagged_numbers():
    text = (
        "Rose 40% [run:k].\nRose 40% in my runs[^runs].\nIn 2026 I tried it.\nI tried 3 caches.\n"
        "[^runs]: results/2026-12-01-bench\n" + FOOTER
    )
    assert "C1" not in ids(lint(text))


def test_unresolved_claim_tag_blocks():
    f = lint("Rose 40% [run:missing]." + FOOTER, claims={"present"})
    assert "C2" in ids(f)
    assert "C2" not in ids(lint("Rose 40% [run:present]." + FOOTER, claims={"present"}))


def test_superlative_blocks_unless_tagged():
    assert "C3" in ids(lint("A production-ready engine." + FOOTER))
    assert "C3" not in ids(lint("Production-ready per the audit [cite:audit]." + FOOTER))


def test_unattributed_authority_blocks():
    assert "C7" in ids(lint("Studies show caching helps." + FOOTER))


def test_test_count_as_accomplishment_warns_in_readme():
    readme = "# x\n\nShips with 250+ unit tests.\n\n## AI assistance\n\nNone.\n"
    assert "C6" in ids(lint(readme, "readme"))


# Markers and footers ----------------------------------------------------------------------------

def test_markers_block_but_not_inside_comments():
    assert "M1" in ids(lint("Result: {{TODO: number}}" + FOOTER))
    assert "M1" in ids(lint("BLOCKED on data." + FOOTER))
    assert "M1" not in ids(lint("<!-- {{TODO}} BLOCKED -->\nFine." + FOOTER))


def test_post_needs_disclosure_footer():
    assert "F1" in ids(lint("A post with no footer."))


def test_readme_needs_ai_assistance_section():
    assert "R1" in ids(lint("# Tool\n\nDoes a thing.\n", "readme"))
    assert "R1" not in ids(lint("# Tool\n\nDoes a thing.\n\n## How this was built\n\nWith Claude.\n", "readme"))


def test_ai_assistance_section_only_required_in_root_readme():
    linter = publint.Linter(RULES)
    assert "R1" not in ids(linter.lint_text("# Profiles\n\nImages.\n", "profiles/README.md", "readme"))
    assert "R1" in ids(linter.lint_text("# Tool\n\nImages.\n", "README.md", "readme"))


def test_badge_wall_warns():
    badges = "\n".join(f"![b{i}](https://img.shields.io/b{i})" for i in range(8))
    assert "R2" in ids(lint("# x\n" + badges + "\n## AI assistance\nNone.\n", "readme"))


# Commit messages ----------------------------------------------------------------------------------

@pytest.mark.parametrize("subject", ["Update README.md", "fix", "wip", "Initial commit"])
def test_generic_commit_subjects_warn(subject):
    assert "G1" in ids(lint(subject + "\n", "commit"))


def test_specific_commit_subject_passes_and_merge_is_skipped():
    assert lint("Add em-dash density rule to publint\n\nWhy: README tells.\n", "commit") == []
    assert lint("Merge pull request #9 from RyanJHamby/agent/x\n", "commit") == []


def test_long_subject_and_git_comment_lines():
    f = lint("Add " + "x" * 80 + "\n# Please enter the commit message\n# leverage\n", "commit")
    assert ids(f) == ["G1"]


# Exceptions ---------------------------------------------------------------------------------------

def test_line_exception_with_reason_silences_rule():
    text = 'Rose 40% overall. <!-- publint: allow C1 reason="quoted from the paper" -->' + FOOTER
    assert lint(text) == []


def test_exception_on_line_above_applies_to_next_line():
    text = '<!-- publint: allow P1 reason="title of a cited talk" -->\nThe "Seamless" talk.' + FOOTER
    assert lint(text) == []


def test_file_exception():
    text = '<!-- publint: allow-file R1 reason="profile README, not a project" -->\n# Hi\n'
    assert "R1" not in ids(lint(text, "readme"))


def test_exception_without_reason_blocks():
    f = lint("Rose 40% overall. <!-- publint: allow C1 -->" + FOOTER)
    assert "E1" in ids(f) and "C1" in ids(f)


# Profiles and CLI ---------------------------------------------------------------------------------

@pytest.mark.parametrize("path,profile", [
    ("README.md", "readme"),
    ("docs/README.rst.md", "readme"),
    ("drafts/x/draft.md", "post"),
    ("content/writing/x/index.md", "post"),
    ("content/writing/_index.md", "page"),
    ("content/about.md", "page"),
    (".git/COMMIT_EDITMSG", "commit"),
    ("static/resume.md", "resume"),
    ("docs/roadmap.md", "page"),
    ("notes.md", "page"),
])
def test_infer_profile(path, profile):
    assert publint.infer_profile(Path(path)) == profile


def test_page_profile_skips_footer_and_downgrades_numbers():
    f = lint("I ran 112 trials.", "page")
    assert "F1" not in ids(f) and sev(f, "C1") == "warn"


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def test_cli_exit_codes_and_strict(tmp_path):
    clean = tmp_path / "clean.md"
    clean.write_text("Plain words." + FOOTER)
    warn = tmp_path / "warn.md"
    warn.write_text("A powerful tool." + FOOTER)
    bad = tmp_path / "bad.md"
    bad.write_text("Let's delve in." + FOOTER)
    assert run(str(clean)).returncode == 0
    assert run(str(warn)).returncode == 0
    assert run("--strict", str(warn)).returncode == 1
    done = run(str(bad))
    assert done.returncode == 1
    assert "BLOCK P1" in done.stdout and f"{bad}:1:" in done.stdout


def test_cli_claims_and_profile_flags(tmp_path):
    draft = tmp_path / "notes.md"
    draft.write_text("Rose 40% [run:a]." + FOOTER)
    claims = tmp_path / "claims.yaml"
    claims.write_text("- key: b\n  kind: run\n")
    done = run("--profile", "post", "--claims", str(claims), str(draft))
    assert done.returncode == 1 and "C2" in done.stdout


def test_cli_missing_file_is_usage_error(tmp_path):
    assert run(str(tmp_path / "nope.md")).returncode == 2


def test_every_rule_in_rules_file_is_well_formed():
    for rid, rule in RULES["rules"].items():
        assert rule["severity"] in ("block", "warn"), rid
        assert set(rule["profiles"]) <= set(publint.PROFILES), rid
        assert rule["name"], rid


# Baseline -----------------------------------------------------------------------------------------

def test_baseline_tolerates_known_findings_and_fails_on_new_ones(tmp_path):
    page = tmp_path / "page.md"
    page.write_text("Let's delve in." + FOOTER)
    base = tmp_path / "baseline.txt"
    assert run("--write-baseline", str(base), str(page)).returncode == 0
    assert "P1" in base.read_text()

    # Known finding, shifted down a line by an edit: still tolerated.
    page.write_text("New first line.\nLet's delve in." + FOOTER)
    done = run("--baseline", str(base), str(page))
    assert done.returncode == 0, done.stdout
    assert "1 known finding" in done.stdout

    # A new block finding fails even with the baseline.
    page.write_text("Let's delve in. A seamless tool." + FOOTER)
    done = run("--baseline", str(base), str(page))
    assert done.returncode == 1 and "seamless" in done.stdout


def test_baseline_reports_fixed_entries(tmp_path):
    page = tmp_path / "page.md"
    page.write_text("Let's delve in." + FOOTER)
    base = tmp_path / "baseline.txt"
    run("--write-baseline", str(base), str(page))
    page.write_text("Plain words." + FOOTER)
    done = run("--baseline", str(base), str(page))
    assert done.returncode == 0
    assert "no longer found" in done.stdout


def test_committed_baseline_covers_published_content():
    """CI runs exactly this; it must pass on the repo as committed."""
    files = sorted(str(p.relative_to(REPO)) for p in (REPO / "content").rglob("*.md")) + ["README.md"]
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--baseline", "writing-rules/publint-baseline.txt", *files],
        cwd=REPO, capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stdout


# Employer and selling rules ----------------------------------------------------------------------

def test_employer_terms_block_without_printing_the_term():
    term = "Hume AI"
    f = lint(f"I build things at {term} by day." + FOOTER, "page")
    assert "X3" in ids(f)
    assert term.lower() not in next(x for x in f if x.rule == "X3").detail.lower()


def test_employer_rule_skips_resume_and_respects_exceptions():
    assert "X3" not in ids(lint("Software engineer, Hume AI, 2026.", "resume"))
    text = 'Notes on David Hume. <!-- publint: allow X3 reason="the philosopher" -->'
    assert "X3" not in ids(lint(text, "page"))


def test_hash_term_matches_rules_file():
    assert publint.term_hash("Hume AI") in RULES["rules"]["X3"]["hashes"]
    done = run("--hash-term", "Hume AI")
    assert done.returncode == 0 and done.stdout.strip() == publint.term_hash("hume ai")


@pytest.mark.parametrize("line", [
    "Get it at https://buy.stripe.com/abc",
    "## Pricing",
    "Pro is $9/month.",
    "Start your free trial today.",
    "Upgrade to Pro for more seats.",
])
def test_selling_blocks(line):
    assert "X5" in ids(lint(line, "page"))


@pytest.mark.parametrize("line", [
    "The agent processes 500 PDFs per month at GPU-class pricing.",
    "Spot instances cost $2.49/GPU-hr in my runs [cite:aws].",
    "```\ncurl https://buy.stripe.com/test\n```",
])
def test_cost_discussion_and_code_are_not_selling(line):
    assert "X5" not in ids(lint(line, "page"))


def test_approved_selling_passes_with_reason():
    text = 'Pro is $9/month. <!-- publint: allow X5 reason="approved by Ryan on 2027-01-05" -->'
    assert "X5" not in ids(lint(text, "page"))
