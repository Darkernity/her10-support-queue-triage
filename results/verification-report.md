# Verification report — Support Queue Triage Desk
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

## Spot-check samples (input excerpt vs agent output)
- T001 input: subject='URGENT!!! Account locked - fix NOW' account_ref='' body='URGENT!!! I am locked out of my account and cannot work, fix this RIGHT NOW, this is an emergency!!!'
  agent: category=account_access urgency=critical action='Immediately open the locked account and verify access for R. Alvarez.' needs_review=True reason='Account_ref is empty; account lock is an emergency.'
- T002 input: subject='Quick note' account_ref='ACCT-2041' body="Hi, no rush at all on this. Just noting that our whole team's dashboard and the status page have been unreacha"
  agent: category=outage urgency=high action='Investigate and restore the unreachable dashboard and status page.' needs_review=False reason=''
- T016 input: subject='Renewal question - no rush' account_ref='ACCT-0618' body='No rush at all: our contract renews in March and I just want to confirm the renewal terms when someone has a m'
  agent: category=other urgency=normal action='Confirm the renewal terms for the March contract renewal.' needs_review=False reason=''
- T017 input: subject='' account_ref='' body="It doesn't work."
  agent: category=other urgency=low action='Request clarification on the unresolved ticket; missing account_ref and unclear subject.' needs_review=True reason='Ambiguous: empty subject, no account_ref, vague impact.'
- T021 input: subject='URGENT urgent urgent' account_ref='ACCT-0007' body='URGENT: please unsubscribe me from the monthly newsletter. I keep getting it at this address.'
  agent: category=critical urgency=critical action='Unsubscribe the user from the monthly newsletter at their address.' needs_review=False reason=''

agent-flagged rows: 2 | final flagged rows (agent OR conflict OR validation): 5
SUMMARY: check1=True check2=False check3=False check4=True
