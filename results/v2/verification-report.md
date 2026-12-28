# Support Queue Triage Desk · v2 verification

Both policies used the same tickets, Spark CSV and workbook. The v1 verifier scored Spark before either policy added review flags.

## Four original checks on raw output

```text
input rows: 24 | agent output rows: 24

CHECK 1 (each input exactly once): PASS
CHECK 2 (fields non-empty & in allowed sets): FAIL
  T021: out-of-set value: critical/critical
CHECK 3 (baseline-conflict rows flagged for review): FAIL
  band agreement: 22/24 | conflicts: 2 | unflagged conflicts: 2
  conflict T006: baseline=high spark=low (urgency=normal) flagged=False
  conflict T010: baseline=high spark=low (urgency=normal) flagged=False
  VIOLATIONS (conflict but not flagged): ['T006', 'T010']
CHECK 4 (spreadsheet opens, data rows == input): PASS (xlsx data rows: 24)
```

## Routing by unique ticket ID

| Measure | Count | Ticket IDs |
| --- | ---: | --- |
| Spark flags | 2 | T001, T017 |
| v1 review | 5 | T001, T006, T010, T017, T021 |
| v2 review | 5 | T001, T006, T010, T017, T021 |
| Added by verification beyond Spark | 3 | T006, T010, T021 |
| New in v2 vs v1 | 0 | none |
| Removed in v2 vs v1 | 0 | none |
| Changed review sources | 2 | T010, T021 |
| Category fallbacks | 1 | T021 |
| High floor applies | 1 | T010 |
| Below the floor | 1 | T010 |

One ticket can trigger several rules. The queue counts it once.

## Review queue and floor matches

| ID | Raw category | Fallback | Raw urgency | Floor | Trigger | v1 source | v2 source |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T001 | account_access | — | critical | — | — | agent | agent |
| T006 | feature_request | — | normal | — | — | baseline_conflict | baseline_conflict |
| T010 | data_request | — | normal | high | deadline+compliance | baseline_conflict | baseline_conflict+urgency_floor |
| T017 | other | — | low | — | — | agent | agent |
| T021 | critical | other | critical | — | — | validation | validation+category_fallback |

## File checks

The final CSV preserves all six Spark fields for 24/24 rows. The original flag is in `raw_needs_review`. The final flag is in `needs_review`.
The comparison covers 24 unique IDs. Both tables passed read-back.

Separately, Spark supplied a reason on 0/22 rows it marked false. The prompt requests empty reasons for those rows. This observation does not affect routing.

The minimum priority is a review instruction. No action runs automatically. Keyword agreement does not measure accuracy. These tickets have no independent labels.
