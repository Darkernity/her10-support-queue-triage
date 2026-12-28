#!/usr/bin/env python3
"""Replay v1 and apply two review rules to the same untouched Spark table.

Run with no arguments in the package, or pass TICKETS CSV XLSX OUTPUT_DIRECTORY.
The original four checks come from the sibling v1 verifier.
"""
import argparse
import csv
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ALLOWED_CAT = {"outage", "technical_fault", "account_access", "billing", "how_to",
               "feature_request", "data_request", "other"}
MODEL_FIELDS = ("ticket_id", "category", "urgency", "action", "needs_review", "review_reason")
KEEP = tuple(key for key in MODEL_FIELDS if key != "needs_review")
V2_FIELDS = ("v2_category_fallback", "v2_urgency_floor", "v2_floor_reason")
FINAL_FIELDS = MODEL_FIELDS + ("flag_source", "raw_needs_review") + V2_FIELDS


def truthy(v):
    return str(v).strip().lower() in {"true", "yes", "1", "y"}


# English cues in the ticket only. Dates are text matches, not calendar validation.
MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
         r"aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
DAY = r"(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
WEEKDAY = r"(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
DATE = re.compile(
    rf"\b(?:\d{{4}}[-/.]\d{{1,2}}[-/.]\d{{1,2}}(?=\b|T\d{{2}}:)|"
    rf"\d{{1,2}}[-/.]\d{{1,2}}[-/.]\d{{2,4}}\b|\d{{1,2}}/\d{{1,2}}\b|"
    rf"{MONTH}\s+(?:the\s+)?{DAY}\b|{DAY}(?:\s+of)?\s+{MONTH}\b)", re.I)
DEADLINE = re.compile(
    r"\b(?:(?<!no )deadlines?|due date|slas?|service[ -]level[ -](?:agreements?|targets?)|"
    r"(?:within|due in|expires? in)\s+(?:the\s+next\s+)?(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"fifteen|twenty|thirty|sixty|ninety)[ -]+(?:(?:business|working|calendar)[ -]+)?"
    r"(?:minutes?|hours?|hrs?|days?|weeks?|months?)|"
    r"end of (?:the )?(?:day|week|month|year)|close of business|"
    r"(?:by|before|due|no later than)\s+(?:(?:the|next|this)\s+)?"
    rf"(?:{WEEKDAY}|{MONTH}|\d{{1,2}}(?:st|nd|rd|th)|today|tomorrow|tonight|midnight|noon|eod|cob|"
    r"\d{1,2}:\d{2}|\d{1,2}(?::\d{2})?\s*[ap]m))\b", re.I)
PRIVACY = re.compile(
    r"\b(?:gdpr|ccpa|cpra|dsar|dpa|compliance|erasure|right to be forgotten|"
    r"privacy[ -](?:rights?|requests?|complaints?|inquir(?:y|ies))|"
    r"data[ -](?:protection|privacy|subject|deletion|removal)|"
    r"personal (?:information|details|info) (?:request|deletion|removal)|"
    r"(?:delet(?:e|ing|ion)|eras(?:e|ing)|remov(?:e|al)|purge|wipe)\b"
    r"(?:[ -]+\w+){0,6}[ -]+(?:data|info(?:rmation)?|records?|account|profile|details|pii))\b", re.I)


def floor_reason(text):
    reasons = []
    if DATE.search(text) or DEADLINE.search(text):
        reasons.append("deadline")
    if PRIVACY.search(text):
        reasons.append("compliance")
    return "+".join(reasons)


# V1 had no category classifier. Use the first matching rule, only on a bad enum.
CATEGORY_RULES = [
    ("data_request", PRIVACY),
    ("data_request", re.compile(r"\b(?:data request|personal data|data export|export my data)\b", re.I)),
    ("outage", re.compile(r"\b(?:outage|unreachable|(?:service|site|system|production) (?:is )?down|all customers|connection errors)\b", re.I)),
    ("account_access", re.compile(r"\b(?:password|log[ -]?in|sign[ -]?in|locked out|account locked|sso|2fa|two[ -]factor|compromised)\b", re.I)),
    ("billing", re.compile(r"\b(?:billing|invoices?|refunds?|charged?|payments?|pricing|price|subscription)\b", re.I)),
    ("feature_request", re.compile(r"\b(?:feature (?:idea|request)|suggestion|please add|dark mode)\b", re.I)),
    ("technical_fault", re.compile(r"\b(?:errors?|bugs?|broken|crash(?:es)?|fail(?:ing|s|ed)?|slow|stopped|500)\b", re.I)),
    ("how_to", re.compile(r"\b(?:how (?:to|can|do)|instructions|guide|tutorial|training)\b", re.I)),
]


def baseline_category(text):
    return next((name for name, pattern in CATEGORY_RULES if pattern.search(text)), "other")


def overlay(ticket, raw, prior):
    """Add reviewer instructions without replacing a model classification."""
    text = ticket["subject"] + " " + ticket["body"]
    fallback = baseline_category(text) if raw["category"] not in ALLOWED_CAT else ""
    reason = floor_reason(text)
    below = bool(reason) and raw["urgency"].strip().lower() not in {"high", "critical"}
    sources = [] if prior["flag_source"] == "none" else prior["flag_source"].split("+")
    if fallback:
        sources.append("category_fallback")
    if below:
        sources.append("urgency_floor")
    return {
        **raw,
        "raw_needs_review": raw["needs_review"],
        "needs_review": "TRUE" if sources else "FALSE",
        "flag_source": "+".join(sources) or "none",
        "v2_category_fallback": fallback,
        "v2_urgency_floor": "high" if reason else "",
        "v2_floor_reason": reason,
    }


def difference(prior, row):
    notes = []
    if row["v2_category_fallback"]:
        notes.append(f"Invalid category {row['category']!r}. "
                     f"Review the keyword fallback {row['v2_category_fallback']!r}.")
    if row["v2_urgency_floor"]:
        effect = "below" if "urgency_floor" in row["flag_source"].split("+") else "at or above"
        notes.append(f"Matched {row['v2_floor_reason']}. Raw urgency {row['urgency']!r} is {effect} high.")
    if prior["needs_review"] != row["needs_review"]:
        state = "added" if truthy(row["needs_review"]) else "removed"
    else:
        state = "kept" if truthy(row["needs_review"]) else "unflagged"
    return {
        "ticket_id": row["ticket_id"],
        "review_change": state,
        "v1_needs_review": prior["needs_review"],
        "v2_needs_review": row["needs_review"],
        "v1_flag_source": prior["flag_source"],
        "v2_flag_source": row["flag_source"],
        "raw_category": row["category"],
        "raw_urgency": row["urgency"],
        "raw_needs_review": row["raw_needs_review"],
        **{k: row[k] for k in V2_FIELDS},
        "why": " ".join(notes) or "No change.",
    }


def index(path, fields):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        header = reader.fieldnames or []
        if not set(fields).issubset(header) or len(set(header)) != len(header):
            raise ValueError(f"Missing or duplicate columns in {path.name}")
        if fields == MODEL_FIELDS and set(header) != set(MODEL_FIELDS):
            raise ValueError("Expected the raw six-column Spark CSV")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Wrong number of cells in {path.name}")
    by_id = {r["ticket_id"]: r for r in rows}
    if not rows or len(by_id) != len(rows) or any(not key.strip() for key in by_id):
        raise ValueError(f"Empty table or blank/duplicate IDs in {path.name}")
    return by_id


def write_table(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if list(index(path, fields).values()) != rows:
        raise ValueError(f"Read-back mismatch in {path.name}")


def report_text(raw_report, raw, prior, final, changes):
    checks = raw_report.split("## Spot-check samples", 1)[0].rstrip().splitlines()[1:]
    lines = [
        "# Support Queue Triage Desk · v2 verification", "",
        "Both policies used the same tickets, Spark CSV and workbook. "
        "The v1 verifier scored Spark before either policy added review flags.", "",
        "## Four original checks on raw output", "", "```text", *checks, "```", "",
        "## Routing by unique ticket ID", "",
        "| Measure | Count | Ticket IDs |", "| --- | ---: | --- |",
    ]

    def record(label, selected):
        ids = list(selected)
        lines.append(f"| {label} | {len(ids)} | {', '.join(ids) or 'none'} |")

    def flags(table):
        return [tid for tid, r in table.items() if truthy(r["needs_review"])]

    agent, v1, v2 = flags(raw), flags(prior), flags(final)
    record("Spark flags", agent)
    record("v1 review", v1)
    record("v2 review", v2)
    record("Added by verification beyond Spark", (tid for tid in v2 if tid not in agent))
    record("New in v2 vs v1", (tid for tid in v2 if tid not in v1))
    record("Removed in v2 vs v1", (tid for tid in v1 if tid not in v2))
    record("Changed review sources", (tid for tid, r in final.items() if prior[tid]["flag_source"] != r["flag_source"]))
    record("Category fallbacks", (tid for tid, r in final.items() if r["v2_category_fallback"]))
    record("High floor applies", (tid for tid, r in final.items() if r["v2_urgency_floor"]))
    record("Below the floor", (tid for tid, r in final.items() if "urgency_floor" in r["flag_source"].split("+")))
    unflagged = [r for r in raw.values() if not truthy(r["needs_review"])]
    extra = sum(bool(r["review_reason"].strip()) for r in unflagged)
    lines += [
        "", "One ticket can trigger several rules. The queue counts it once.", "",
        "## Review queue and floor matches", "",
        "| ID | Raw category | Fallback | Raw urgency | Floor | Trigger | v1 source | v2 source |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for d in changes:
        if d["ticket_id"] in v2 or d["v2_urgency_floor"]:
            lines.append("| " + " | ".join(d[k] or "—" for k in (
                "ticket_id", "raw_category", "v2_category_fallback", "raw_urgency",
                "v2_urgency_floor", "v2_floor_reason", "v1_flag_source", "v2_flag_source")) + " |")
    lines += [
        "", "## File checks", "",
        f"The final CSV preserves all six Spark fields for {len(final)}/{len(raw)} rows. "
        "The original flag is in `raw_needs_review`. The final flag is in `needs_review`.",
        f"The comparison covers {len(changes)} unique IDs. Both tables passed read-back.",
        "", f"Separately, Spark supplied a reason on {extra}/{len(unflagged)} rows it marked false. "
        "The prompt requests empty reasons for those rows. This observation does not affect routing.",
        "", "The minimum priority is a review instruction. No action runs automatically. "
        "Keyword agreement does not measure accuracy. These tickets have no independent labels.",
    ]
    return "\n".join(lines) + "\n"


def verify(tickets, agent, xlsx, out):
    inputs = index(tickets, ("ticket_id", "subject", "body"))
    raw = index(agent, MODEL_FIELDS)
    if inputs.keys() != raw.keys():
        raise ValueError("The input and Spark ticket IDs differ")
    out.mkdir(parents=True, exist_ok=True)
    report = out / "verification-report.md"
    result = out / "triage_final.csv"
    diff = out / "v1-vs-v2.csv"
    for target in (report, result, diff):
        if target.is_symlink() or (target.exists() and target.stat().st_nlink > 1):
            raise ValueError(f"Refusing to replace linked output {target.name}")
        if target.resolve() in {p.resolve() for p in (tickets, agent, xlsx)}:
            raise ValueError("An output path conflicts with an input")

    # Compute the control from the same files on every run. Never read a previous score.
    with TemporaryDirectory(dir=out) as scratch:
        v1_csv = Path(scratch) / "v1.csv"
        v1_report = Path(scratch) / "report.md"
        subprocess.run([sys.executable, "-B", Path(__file__).with_name("verify.py"),
                        tickets, agent, xlsx, v1_report, v1_csv],
                       stdout=subprocess.DEVNULL, check=True)
        prior = index(v1_csv, MODEL_FIELDS + ("flag_source",))
        raw_report = v1_report.read_text(encoding="utf-8")

    rows = [overlay(inputs[tid], row, prior[tid]) for tid, row in raw.items()]
    write_table(result, rows, FINAL_FIELDS)
    final = index(result, FINAL_FIELDS)
    for tid, row in final.items():
        if (any(row[k] != raw[tid][k] or row[k] != prior[tid][k] for k in KEEP)
                or row["raw_needs_review"] != raw[tid]["needs_review"]):
            raise ValueError(f"Changed a raw field for {tid}")
    changes = [difference(prior[tid], row) for tid, row in final.items()]
    write_table(diff, changes, list(changes[0]))
    report.write_text(report_text(raw_report, raw, prior, final, changes), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="*", metavar="PATH")
    paths = parser.parse_args().paths
    if not paths and Path(__file__).resolve().parent.name == "src":
        root = Path(__file__).resolve().parents[1]
        raw = root / "results" / "raw"
        paths = [root / "data" / "tickets.csv", raw / "triage.csv",
                 raw / "triage.xlsx", root / "build" / "v2"]
    elif not paths:
        root = Path(__file__).resolve().parent
        paths = [root / "tickets.csv", root / "task" / "triage.csv",
                 root / "task" / "triage.xlsx", root / "v2"]
    if len(paths) != 4:
        parser.error("Expected TICKETS CSV XLSX OUTPUT_DIRECTORY or no arguments")
    print(verify(*paths).read_text(encoding="utf-8"), end="")


if __name__ == "__main__":
    main()
