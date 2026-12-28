## V2 · Two more reasons to review the same five tickets

**Both versions sent 5 of 24 tickets to a human.** I replayed the 24 synthetic tickets using the original CSV and workbook from SparkACEHarness running Spark-X2.6-1.7B Q4_K_M locally. Holding Spark’s predictions fixed let me measure the effect of the rules. Both queues contained T001, T006, T010, T017 and T021. No ticket entered or left the queue.

Spark flagged T001 and T017. The v1 verifier added T006 and T010 for disagreements with its urgency baseline and T021 for an invalid category. V2 gives the reviewer two additional instructions.

| Ticket | What Spark wrote | Why v1 flagged it | What v2 adds |
| --- | --- | --- | --- |
| T021 · Newsletter unsubscribe | Category `critical`, urgency `critical`, review `False` | `critical` is valid only as an urgency | `v2_category_fallback=other` and `validation+category_fallback` |
| T010 · GDPR deletion due in ten days | Category `data_request`, urgency `normal`, review `False` | The word “deadline” put it in the high band | `v2_urgency_floor=high`, `v2_floor_reason=deadline+compliance` and `baseline_conflict+urgency_floor` |

**Invalid category.** A category outside the allowed list always requires review. The verifier looks for category keywords in the subject and body, uses the first matching category and defaults to `other`. No category keyword matched the newsletter request. The fallback gives the reviewer a starting point. Spark’s category and urgency remain visible.

**Deadline or compliance request.** A date, deadline, SLA, privacy request or compliance term in either field sets a minimum priority of `high`. A lower priority triggers review. An existing `high` or `critical` meets the minimum. T010 matched both a deadline and a compliance term and counts once. The reviewer sees the original `normal` alongside the minimum.

Each rule matched one ticket. The other 22 rows kept their review sources. The final CSV stores Spark’s flag in `raw_needs_review` and the routing decision in `needs_review`. I read back all 24 rows and checked all six Spark fields against the original CSV.

### What still failed

The four original checks stayed **PASS, FAIL, FAIL, PASS**. Each input ID appeared exactly once and the workbook opened with 24 data rows. T021 failed the category check. The urgency bands agreed on 22/24 tickets, and Spark flagged neither disagreement. T006 shows how the baseline itself can mislead. It finds “urgent” in “Not urgent at all.” The sample has no independent labels for measuring accuracy.

### Why the second model run shows seven

The last screen of the earlier walkthrough compares two local Spark runs with the same model, prompt and tickets. I scored each saved output with both verifiers.

| Saved Spark output | Spark flags | Band agreement | v1 review | v2 review |
| --- | ---: | ---: | ---: | ---: |
| Original, used for the rule comparison | 2 | 22/24 | 5/24 | 5/24 |
| Separate model run | 3 | 20/24 | 7/24 | 7/24 |

In the second run, Spark flagged T011 and raised the urgency of two refunds, T012 and T020, creating two new conflicts. T021 left the queue because Spark chose the allowed category `account_access`. Its newsletter request still received `critical` urgency. The rules cannot detect every plausible-looking but misplaced label. Spark also supplied a reason on all 21 rows it marked false in that run. The original run had zero such reasons across 22 unflagged rows. These differences came from model output variation.
