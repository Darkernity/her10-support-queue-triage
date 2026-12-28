# Support Queue Triage Desk

**HER Hack-Astron #10 · 5 of 24 synthetic tickets need human review.** The two new rules change what the operator sees on T010 and T021. Both were already in the queue. The other 22 tickets keep their original review decisions and reasons.

[Open the v2 queue](results/v2/triage_final.csv) · [Compare all 24 tickets](results/v2/v1-vs-v2.csv) · [Read the verification report](results/v2/verification-report.md) · [Read the v2 addendum](results/v2/V2-ADDENDUM-FINAL.md)

## The five referrals

A support lead can filter `needs_review` to `TRUE` and check the [source tickets](data/tickets.csv) by ID. Start with the time limit on T010 and the missing account reference on T001. Each row below represents one ticket, even when it has several reasons for review.

| ID | Source excerpt | Spark category / urgency | Why it reached the lead | Decision to make |
| --- | --- | --- | --- | --- |
| T010 | “Our compliance deadline is in 10 days” | `data_request` / `normal` | Baseline conflict and a priority below the `high` minimum | Confirm the deadline and assign the privacy request at least high priority. |
| T001 | “I am locked out of my account” | `account_access` / `critical` | Spark flagged a missing account reference | Establish which account is affected before taking action. |
| T021 | “please unsubscribe me from the monthly newsletter” | `critical` / `critical` | Invalid category with a fallback of `other` | Check the suggested category and judge urgency from the actual impact. |
| T006 | “Not urgent at all” | `feature_request` / `normal` | The baseline matched “urgent” despite the negation | Check whether this can stay a routine feature request. |
| T017 | “It doesn't work.” | `other` / `low` | Spark flagged missing context | Ask what failed, who is affected and which account to check. |

## How the two rules work

SparkACEHarness sent the [task prompt](src/task-prompt.txt) to Spark-X2.6-1.7B Q4_K_M on a local CPU. The agent read the queue and wrote a Python script that produced a [CSV](results/raw/triage.csv) and [Excel workbook](results/raw/triage.xlsx). Only the local llama.cpp server handled inference. No action or ticket closure runs automatically.

The [v2 verifier](src/verify_v2.py) runs the [original checks](src/verify.py) on the same files first. It keeps all v1 referrals and adds two rules using only the subject and body.

- **Invalid category.** Always request review. The first matching group of keywords suggests a category in `v2_category_fallback`. The order is data requests, outages, account access, billing, feature requests, technical faults and how-to questions. The default is `other`. T021 is the sole match. V1 recorded `validation`. V2 records `validation+category_fallback`.
- **Deadline or compliance request.** A date, deadline, SLA or compliance cue such as GDPR or erasure sets `v2_urgency_floor` to `high`. Either `high` or `critical` satisfies the minimum. A lower value requires human review. Only T010 matched, with `v2_floor_reason=deadline+compliance`. Its source changed from `baseline_conflict` to `baseline_conflict+urgency_floor`.

In the v2 table, `category`, `urgency`, `action` and `review_reason` are Spark’s original values. `raw_needs_review` holds its original flag. Use `flag_source` for the final decision. An empty `review_reason` can coexist with a verifier referral.

## Four pre-registered checks

The original [v1 queue](results/triage_final.csv) and [v1 report](results/verification-report.md) remain available. Holding the predictions fixed leaves the raw scores unchanged.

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

agent-flagged rows: 2 | final flagged rows (agent OR conflict OR validation): 5
SUMMARY: check1=True check2=False check3=False check4=True
```

### Two model runs, two policies

The closing screen of the original demo compares two separate local model runs. To isolate the effect of the rules, each row below holds the Spark predictions fixed. The model, prompt and input tickets were the same across runs.

| Saved predictions | Spark review | Baseline agreement | v1 review | v2 review |
| --- | ---: | ---: | ---: | ---: |
| [Original run](results/v2/verification-report.md) | 2 | 22/24 | 5/24 | 5/24 |
| [Second run](results/video-control/verification-report.md) | 3 | 20/24 | 7/24 | 7/24 |

On the [second CSV](results/video-control/raw/triage.csv) and [workbook](results/video-control/raw/triage.xlsx), T011 gained a Spark flag and T012 and T020 gained baseline conflicts. T021 left the queue when Spark chose an allowed category, `account_access`, and kept the newsletter request at `critical`. The seven referrals belong to this second set of predictions.

### Limits

- The baseline searches for substrings and groups `critical` with `high` and `normal` with `low`. T006 shows a false alarm. Date patterns can also match historical dates or miss unfamiliar wording. The tickets lack independent labels, so these figures measure agreement and review workload.
- A valid value can still be inappropriate. In the original output, T011 has no account reference and passed through unflagged. The checks do not establish that suggested actions are safe. The 2FA suggestion on T023, for instance, needs independent human judgment.
- The four checks leave some prompt requirements untested. Spark supplied reasons on all 21 unflagged rows of the second run, compared with 0 of 22 in the original run. The v2 report records this separately.

## Replay both policies offline

Run from the repository root with Python 3.10+ and a POSIX shell. The standard library is sufficient. No model download or network connection is needed. The two raw failures above are expected. The `cmp` commands finish silently when every byte matches.

```sh
set -e
python3 -B src/verify.py
cmp build/triage_final.csv results/triage_final.csv
cmp build/verification-report.md results/verification-report.md

python3 -B src/verify_v2.py
for file in triage_final.csv verification-report.md v1-vs-v2.csv
do
  cmp "build/v2/$file" "results/v2/$file"
done
python3 -B src/test_verify_v2.py -v
```

To reproduce the seven-review control, use the second saved output with the very same tickets. Each invocation of `verify_v2.py` reruns v1 internally to calculate the comparison.

```sh
raw=results/video-control/raw
python3 -B src/verify_v2.py data/tickets.csv "$raw/triage.csv" "$raw/triage.xlsx" build/video-control
cmp build/video-control/verification-report.md results/video-control/verification-report.md
```

### Optional workbook rebuild

The original agent script embedded 24 decisions as Python tuples. [The adapted builder](src/build_triage.py) reads those same decisions from `results/raw/triage.csv`. It reconstructs the table without classifying new tickets. To rebuild and check it with Python 3.13 and openpyxl, run these commands. Installing the dependencies may need network access.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python src/build_triage.py
cmp build/triage.csv results/raw/triage.csv
python3 src/verify.py data/tickets.csv build/triage.csv build/triage.xlsx \
  build/verification-report.md build/triage_final.csv
cmp build/triage_final.csv results/triage_final.csv
cmp build/verification-report.md results/verification-report.md
```

Workbook metadata such as creation time can vary. Check 4 opens the XLSX archive and counts first-sheet rows after the header. Separately, an openpyxl read-back matched the header and every cell in both recorded workbooks to the corresponding CSV, rendering Boolean values as text.

## Optional fresh local inference on Linux

The pinned Harness version provides prebuilt runtimes for macOS ARM64 and Windows x64. On Linux x86-64, v1 used the Node.js core library with a separate CPU build of llama.cpp through a custom OpenAI-compatible endpoint. The model and runtimes are separate downloads. Setup and the first Harness run can fetch dependencies. Only the local server handles inference.

1. Put Node.js 24.11.1, pnpm 11.5.2, uv 0.11.19, Python 3 and `llama-server` build `b13733` on `PATH`. The Linux CPU build used `libgomp.so.1`. Install the [SparkACEHarness 0.1.0 source](https://github.com/XHToken/spark-ace-harness/tree/241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6) and place uv where the core expects it.

```sh
mkdir -p .runtime
git clone https://github.com/XHToken/spark-ace-harness.git .runtime/harness
git -C .runtime/harness checkout --detach 241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6
pnpm --dir .runtime/harness install --frozen-lockfile
install -D -m 0755 "$(command -v uv)" .runtime/harness/resources/bin/linux-x64/uv
```

2. Download `XHToken/Spark-X2.6-1.7B-GGUF` at revision `d975b0a516dc8246432468178e28bc32d1ba52dc`. The commands below check the Q4_K_M file against the Harness catalog's SHA-256 before starting the local server. Leave the server running in this terminal.

```sh
model=.runtime/Spark-X2.6-1.7B-Q4_K_M.gguf
curl --fail --location --output "$model" \
  https://www.modelscope.cn/models/XHToken/Spark-X2.6-1.7B-GGUF/resolve/d975b0a516dc8246432468178e28bc32d1ba52dc/Spark-X2.6-1.7B-Q4_K_M.gguf
printf '%s  %s\n' 7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7 "$model" |
  sha256sum --check - &&
  llama-server --model "$model" --alias spark-x2.6-1.7b --host 127.0.0.1 --port 8080 \
    --threads 10 --gpu-layers 0 --ctx-size 32768 --parallel 4 --kv-unified
```

3. In another terminal at the repository root, start the [launcher](src/run_harness.mjs). Review each requested tool operation before approving it. The original run used full tool access. This launcher asks for confirmation.

```sh
node src/run_harness.mjs
```

The launcher uses the recorded model settings with a 32,768-token context, an 8,192-token output limit, temperature 0.6, top-p 0.95, top-k 20 and presence penalty 1.5. It gives the agent a fresh copy of the tickets and runs the same verifier on the new CSV and workbook. The printed `build/run-…` directory contains the raw files. Its `v2/` subdirectory contains the final table, comparison and report. Stop the server with Ctrl+C when finished.

Sampling and tool choices can change the results. The packaged launcher was tested with the recorded outputs in place of a new model call. Use the offline replay to reproduce the measurements for both policies.

## Walkthrough

These four annotated images follow the original model run through v1 verification. See the [v2 comparison](results/v2/v1-vs-v2.csv) for the two new review instructions.

[1. Input queue](walkthrough/walkthrough-1-input.png) · [2. Harness execution](walkthrough/walkthrough-2-harness.png) · [3. Raw Spark decisions](walkthrough/walkthrough-3-spark-output.png) · [4. Verification and routing](walkthrough/walkthrough-4-verification.png)
