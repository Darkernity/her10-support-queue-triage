#!/usr/bin/env python3
"""Independent verification for Support Queue Triage Desk.

Checks (defined before the run, per the entry template):
 1. every input ticket appears exactly once in the output
 2. category/urgency/action fields are non-empty (and within the allowed sets)
 3. rows whose Spark output conflicts with a simple keyword baseline are flagged for human review
 4. the spreadsheet opens and its row count matches the input count

Also emits triage_final.csv with a flag_source column. Final needs_review is
the agent flag OR a baseline conflict OR a field validation failure.
"""
import csv
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

if len(sys.argv) == 1:
    root = Path(__file__).resolve().parents[1]
    raw = root / "results" / "raw"
    build = root / "build"
    build.mkdir(exist_ok=True)
    IN_CSV = root / "data" / "tickets.csv"
    AGENT_CSV = raw / "triage.csv"
    XLSX = raw / "triage.xlsx"
    REPORT = build / "verification-report.md"
    FINAL_CSV = build / "triage_final.csv"
elif len(sys.argv) == 6:
    IN_CSV, AGENT_CSV, XLSX, REPORT, FINAL_CSV = sys.argv[1:]
else:
    sys.exit("Usage: python3 src/verify.py [TICKETS_CSV AGENT_CSV XLSX REPORT FINAL_CSV]")

ALLOWED_CAT = {"outage","technical_fault","account_access","billing","how_to","feature_request","data_request","other"}
ALLOWED_URG = {"critical","high","normal","low"}
HIGH_BAND = {"critical","high"}

# Simple keyword baseline, fixed before the run: any of these words in
# subject+body (case-insensitive) puts the ticket in the HIGH urgency band.
BASELINE_HIGH_WORDS = ["urgent","asap","immediately","right now","emergency","outage",
    "unreachable","500","all customers","connection errors","stopped","not arriving",
    "cannot sign in","unable to log in","locked out","compromised","deadline","piling up"]

def baseline_band(text):
    t = text.lower()
    return "high" if any(w in t for w in BASELINE_HIGH_WORDS) else "low"

def spark_band(urgency):
    return "high" if urgency.strip().lower() in HIGH_BAND else "low"

def truthy(v):
    return str(v).strip().lower() in {"true","yes","1","y"}

with open(IN_CSV, newline="", encoding="utf-8") as source:
    inputs = list(csv.DictReader(source))
with open(AGENT_CSV, newline="", encoding="utf-8") as source:
    agent = list(csv.DictReader(source))
in_by_id = {r["ticket_id"]: r for r in inputs}
out_by_id = {r["ticket_id"]: r for r in agent}

lines = []
def say(s=""):
    lines.append(s); print(s)

say("# Verification report — Support Queue Triage Desk")
say(f"input rows: {len(inputs)} | agent output rows: {len(agent)}")
say()

# Check 1
in_ids = Counter(r["ticket_id"] for r in inputs)
out_ids = Counter(r["ticket_id"] for r in agent)
c1 = in_ids == out_ids
say(f"CHECK 1 (each input exactly once): {'PASS' if c1 else 'FAIL'}")
if not c1:
    say(f"  missing: {sorted((in_ids-out_ids).elements())} extra/dup: {sorted((out_ids-in_ids).elements())}")

# Check 2
bad = []
for r in agent:
    if not r.get("category","").strip() or not r.get("urgency","").strip() or not r.get("action","").strip():
        bad.append((r["ticket_id"], "empty field"))
    elif r["category"].strip() not in ALLOWED_CAT or r["urgency"].strip().lower() not in ALLOWED_URG:
        bad.append((r["ticket_id"], f"out-of-set value: {r['category']}/{r['urgency']}"))
c2 = not bad
say(f"CHECK 2 (fields non-empty & in allowed sets): {'PASS' if c2 else 'FAIL'}")
for b in bad: say(f"  {b[0]}: {b[1]}")

# Check 3
conflicts, violations = [], []
agree = 0
for tid, r in out_by_id.items():
    src = in_by_id.get(tid)
    if src is None: continue
    bb = baseline_band(src["subject"] + " " + src["body"])
    sb = spark_band(r["urgency"])
    if bb == sb: agree += 1
    else:
        conflicts.append((tid, bb, sb, r["urgency"]))
        if not truthy(r.get("needs_review","")):
            violations.append(tid)
c3 = not violations
say(f"CHECK 3 (baseline-conflict rows flagged for review): {'PASS' if c3 else 'FAIL'}")
say(f"  band agreement: {agree}/{len(out_by_id)} | conflicts: {len(conflicts)} | unflagged conflicts: {len(violations)}")
for tid, bb, sb, urg in conflicts:
    say(f"  conflict {tid}: baseline={bb} spark={sb} (urgency={urg}) flagged={out_by_id[tid].get('needs_review')}")
if violations: say(f"  VIOLATIONS (conflict but not flagged): {violations}")

# Check 4
xlsx_rows = None; xlsx_ok = False
try:
    with zipfile.ZipFile(XLSX) as z:
        names = z.namelist()
        sheet = next(n for n in names if re.match(r"xl/worksheets/sheet1\.xml", n))
        xml = z.read(sheet).decode("utf-8", "replace")
        xlsx_rows = len(re.findall(r"<row[ >]", xml)) - 1  # minus header
        xlsx_ok = True
except Exception as e:
    say(f"  xlsx open error: {e}")
c4 = xlsx_ok and xlsx_rows == len(inputs)
say(f"CHECK 4 (spreadsheet opens, data rows == input): {'PASS' if c4 else 'FAIL'} (xlsx data rows: {xlsx_rows})")
say()

# Spot-check samples
say("## Spot-check samples (input excerpt vs agent output)")
for tid in ["T001","T002","T016","T017","T021"]:
    src, out = in_by_id.get(tid), out_by_id.get(tid)
    if not src or not out: continue
    say(f"- {tid} input: subject={src['subject']!r} account_ref={src['account_ref']!r} body={src['body'][:110]!r}")
    say(f"  agent: category={out['category']} urgency={out['urgency']} action={out['action']!r} needs_review={out['needs_review']} reason={out.get('review_reason','')!r}")
say()

# Final artifact with deterministic overlay: a row goes to human review if the
# agent flagged it, OR it conflicts with the keyword baseline, OR it failed
# field validation (check 2). flag_source records which rule(s) fired.
conflict_ids = {c[0] for c in conflicts}
invalid_ids = {b[0] for b in bad}
flagged = sum(1 for r in agent if truthy(r.get("needs_review","")))
with open(FINAL_CSV, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["ticket_id","category","urgency","action","needs_review","review_reason","flag_source"])
    for r in agent:
        a = truthy(r.get("needs_review","")); c = r["ticket_id"] in conflict_ids; v = r["ticket_id"] in invalid_ids
        srcs = [n for n, on in [("agent", a), ("baseline_conflict", c), ("validation", v)] if on]
        w.writerow([r["ticket_id"], r["category"], r["urgency"], r["action"],
                    "TRUE" if srcs else "FALSE", r.get("review_reason",""), "+".join(srcs) if srcs else "none"])
final_flagged = sum(1 for r in agent if truthy(r.get('needs_review','')) or r['ticket_id'] in conflict_ids or r['ticket_id'] in invalid_ids)
say(f"agent-flagged rows: {flagged} | final flagged rows (agent OR conflict OR validation): {final_flagged}")
say(f"SUMMARY: check1={c1} check2={c2} check3={c3} check4={c4}")

with open(REPORT, "w", encoding="utf-8", newline="\n") as report:
    report.write("\n".join(lines) + "\n")
