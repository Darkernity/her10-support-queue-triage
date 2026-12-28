"""Separate rule examples from the end-to-end test on recorded Spark outputs."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from verify_v2 import ALLOWED_CAT, MODEL_FIELDS, overlay, verify

ROOT = Path(__file__).resolve().parents[1]


def route(subject="", body="", category="other", urgency="normal", prior="none"):
    raw = dict(ticket_id="example", category=category, urgency=urgency, action="Ask the operator.",
               needs_review=str("agent" in prior.split("+")), review_reason="")
    ticket = {"subject": subject, "body": body}
    return overlay(ticket, raw, {"flag_source": prior})


def read(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


class PolicyTests(unittest.TestCase):
    def test_keyword_fallback_and_review_even_without_prior_flag(self):
        for text, expected in [
            ("Service down", "outage"), ("App error", "technical_fault"),
            ("Locked out", "account_access"), ("Duplicate invoice", "billing"),
            ("How can I export a file?", "how_to"), ("Feature request", "feature_request"),
            ("GDPR deletion", "data_request"), ("Unsubscribe from the newsletter", "other"),
        ]:
            with self.subTest(text=text):
                row = route(body=text, category="critical")
                self.assertEqual(row["category"], "critical")
                self.assertEqual(row["v2_category_fallback"], expected)
                self.assertEqual(row["needs_review"], "TRUE")
                self.assertIn("category_fallback", row["flag_source"].split("+"))

    def test_exact_enum_and_first_matching_category(self):
        for invalid in ("", "Billing", " outage ", "bad, value"):
            row = route("Refund invoice", body="Data deletion", category=invalid)
            self.assertEqual(row["category"], invalid)
            self.assertEqual(row["v2_category_fallback"], "data_request")
        for valid in ALLOWED_CAT:
            row = route("Invoice", category=valid)
            self.assertEqual(row["category"], valid)
            self.assertEqual(row["v2_category_fallback"], "")
            self.assertEqual(row["flag_source"], "none")

    def test_deadline_in_either_field(self):
        for text in ("2027-01-12", "by January 5th", "by tomorrow", "15 Feb 2027", "By next Friday",
                     "within 3 days", "WITHIN 10 BUSINESS DAYS", "by EOD", "SLA breach", "deadline"):
            for field in ("subject", "body"):
                with self.subTest(field=field, text=text):
                    row = route(**{field: text}, urgency="low")
                    self.assertEqual(row["urgency"], "low")
                    self.assertEqual(row["v2_floor_reason"], "deadline")
                    self.assertEqual(row["v2_urgency_floor"], "high")
                    self.assertEqual(row["flag_source"], "urgency_floor")
                    self.assertEqual(row["needs_review"], "TRUE")

    def test_compliance_without_keyword_conflict(self):
        for text in ("Delete my data", "ERASURE", "privacy request", "GDPR", "compliance", "DSAR"):
            row = route(body=text)
            self.assertEqual(row["v2_floor_reason"], "compliance")
            self.assertEqual(row["flag_source"], "urgency_floor")
            self.assertEqual(row["needs_review"], "TRUE")
            self.assertEqual(row["urgency"], "normal")

    def test_high_and_critical_satisfy_floor(self):
        for value in ("high", "critical"):
            row = route("Urgent GDPR request", urgency=value)
            self.assertEqual(row["v2_urgency_floor"], "high")
            self.assertEqual(row["urgency"], value)
            self.assertEqual(row["needs_review"], "FALSE")
            self.assertEqual(row["flag_source"], "none")

    def test_multiple_sources_one_flag(self):
        row = route("GDPR", "deadline in 10 days", "invalid", prior="agent+baseline_conflict+validation")
        self.assertEqual(row["v2_floor_reason"], "deadline+compliance")
        self.assertEqual(row["flag_source"], "agent+baseline_conflict+validation+category_fallback+urgency_floor")
        self.assertEqual(row["raw_needs_review"], "True")
        self.assertEqual(row["needs_review"], "TRUE")

    def test_non_deadlines(self):
        for text in ("renews in March", "Maintenance next Sunday", "past 48 hours", "No deadline",
                     "since 09:12", "SAML-207", "export project data to CSV"):
            self.assertEqual(route(text)["v2_urgency_floor"], "")


class ReplayTests(unittest.TestCase):
    def setUp(self):
        build = ROOT / "build"
        build.mkdir(exist_ok=True)
        tmp = TemporaryDirectory(dir=build)
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.tickets = ROOT / "data" / "tickets.csv"
        self.agent = ROOT / "results" / "raw" / "triage.csv"
        self.xlsx = self.agent.with_suffix(".xlsx")

    def test_frozen_run(self):
        files = [self.tickets, self.agent, self.xlsx]
        before = [f.read_bytes() for f in files]
        verify(*files, self.out)
        self.assertEqual(before, [f.read_bytes() for f in files])
        final = read(self.out / "triage_final.csv")
        self.assertEqual(len(final), 24)
        for row, raw in zip(final, read(self.agent), strict=True):
            recovered = {k: row[k] for k in MODEL_FIELDS}
            recovered["needs_review"] = row["raw_needs_review"]
            self.assertEqual(recovered, raw)
        diff = read(self.out / "v1-vs-v2.csv")
        v1 = read(ROOT / "results" / "triage_final.csv")
        self.assertEqual([(r["ticket_id"], r["v1_needs_review"], r["v1_flag_source"]) for r in diff],
                         [(r["ticket_id"], r["needs_review"], r["flag_source"]) for r in v1])
        self.assertEqual([r["needs_review"] for r in final], [r["needs_review"] for r in v1])
        changed = {r["ticket_id"]: r["v2_flag_source"] for r in diff
                   if r["v1_flag_source"] != r["v2_flag_source"]}
        self.assertEqual(changed, {"T010": "baseline_conflict+urgency_floor",
                                   "T021": "validation+category_fallback"})
        by_id = {r["ticket_id"]: r for r in final}
        self.assertEqual(by_id["T021"]["v2_category_fallback"], "other")
        self.assertEqual(by_id["T010"]["v2_urgency_floor"], "high")
        self.assertEqual(by_id["T010"]["v2_floor_reason"], "deadline+compliance")

    def test_rejects_duplicate_and_missing_ids(self):
        faulty = self.out / "sample.csv"
        lines = self.agent.read_bytes().splitlines(keepends=True)
        for sample in (lines + lines[1:2], lines[:-1]):
            faulty.write_bytes(b"".join(sample))
            with self.assertRaises(ValueError):
                verify(self.tickets, faulty, self.xlsx, self.out)
            self.assertFalse((self.out / "triage_final.csv").exists())

    def test_refuses_to_write_over_input(self):
        same = self.out / "triage_final.csv"
        same.write_bytes(self.agent.read_bytes())
        with self.assertRaises(ValueError):
            verify(self.tickets, same, self.xlsx, self.out)
        self.assertEqual(same.read_bytes(), self.agent.read_bytes())


if __name__ == "__main__":
    unittest.main()
