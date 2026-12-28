#!/usr/bin/env python3
"""Rebuild the v1 agent's table from its recorded decisions, without inference."""

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw" / "triage.csv"
BUILD = ROOT / "build"
HEADER = ["ticket_id", "category", "urgency", "action", "needs_review", "review_reason"]


def recorded_rows():
    # The original Spark-generated script embedded these decisions as Python
    # tuples. Read its CSV so the package has one source for the 24 decisions.
    with RAW.open(encoding="utf-8", newline="") as source:
        reader = csv.reader(source)
        if next(reader) != HEADER:
            raise ValueError("Unexpected v1 agent CSV header")
        for ticket, category, urgency, action, review, reason in reader:
            flag = {"True": True, "False": False}[review]
            yield [ticket, category, urgency, action, flag, reason or None]


def main():
    rows = list(recorded_rows())
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError("Duplicate ticket ID in the recorded decisions")

    BUILD.mkdir(exist_ok=True)
    with (BUILD / "triage.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(HEADER)
        writer.writerows(rows)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Triage"
    sheet.append(HEADER)
    for cell, width in zip(sheet[1], (10, 16, 10, 52, 13, 48)):
        cell.font = Font(bold=True)
        sheet.column_dimensions[cell.column_letter].width = width
    for row in rows:
        sheet.append(row)
    workbook.save(BUILD / "triage.xlsx")
    print(f"Rebuilt {len(rows)} rows in build/triage.csv and build/triage.xlsx")


if __name__ == "__main__":
    main()
