# Test Plan

## What is being tested

The alert router reads HL7 v2 messages from the EHR, lab, patient monitors and nurse call, and sends alerts to the right staff badge. This plan checks that it:

- sends each alert to the person who covers that bed right now
- escalates when nobody answers
- doesn't send alerts it shouldn't
- handles bad, repeated and unexpected messages without losing anything

## Setup

| Item | Value |
| --- | --- |
| Test data | `data/inbound_feed.hl7` (20 messages, one morning on units 4W and 5E) and `data/badge_responses.csv` (9 badge responses) |
| Rules | `config/rules.json` |
| Staffing | `config/staff_assignments.csv` |
| How to run | `python -m unittest -v` |
| Last run | Dec 21, 2026, Python 3.13. 18 of 18 passed |

All patients, staff and results are made up. Names, IDs and birth dates were invented.

## Pass rules

- Every test case passes
- Every inbound message gets exactly one ACK
- No critical result is dropped without showing up on the exceptions list

## Test cases

| ID | What we're checking | Input | Expected | Result |
| --- | --- | --- | --- | --- |
| TC-01 | Admit updates the census | ADT A01 for 4827315 to 4W-12 | Census shows 4827315 active in 4W-12 | Pass |
| TC-02 | Critical lab goes to the assigned nurse | Potassium 6.8 (HH) for 4W-12. Nurse accepts at 70 seconds | Sent to B101. Accepted. No escalation | Pass |
| TC-03 | Escalation goes up the full list | Lactate 4.5 (HH) for 4W-12. Only the unit manager answers | Nurse at 12:00, charge nurse at 12:02, unit manager at 12:04, accepted at 12:04:45 | Pass |
| TC-04 | Normal result doesn't alert | Sodium 139 (N) | No alert. Listed in `no_alert_results.csv` | Pass |
| TC-05 | Abnormal but not critical | Glucose 182 (H) | Normal priority alert to the nurse. Never escalates | Pass |
| TC-06 | Monitor alarm escalates faster | SpO2 84 in 5E-03. Nobody answers | Nurse at 09:00, charge nurse at 09:01, flagged as no response at 09:02 | Pass |
| TC-07 | Code Blue goes to everyone at once | Nurse call CODE_BLUE in 4W-12 | All 3 code team badges and the charge nurse at the same second | Pass |
| TC-08 | Transfer changes who gets the alert | Patient moves 4W-14 to 5E-07. Lab result still says 4W-14 | Sent to the 5E-07 nurse (B202). Location fix logged | Pass |
| TC-09 | Result after discharge | Critical hemoglobin after ADT A03 | No badge alert. On exceptions list as Patient discharged | Pass |
| TC-10 | Bed with no nurse assigned | Critical potassium for 4W-15 | Goes straight to the charge nurse. Coverage gap logged | Pass |
| TC-11 | Broken message | Lab result with no PID segment | ACK with AE and the reason. No alert | Pass |
| TC-12 | Resent message | Same message ID as MSG0005 sent again | ACK with AA. No second alert. Logged as duplicate | Pass |
| TC-13 | Patient never admitted | Critical potassium for MRN 4827356 with no ADT | No badge alert. On exceptions list as Unknown patient | Pass |
| TC-14 | One ACK per message | All 20 messages | 20 ACKs, each with the same control ID as its message | Pass |
| TC-15 | Accept from the wrong badge | B202 accepts an alert only sent to B101 | Ignored. Escalation still happens on time | Pass |
| TC-16 | Late accept | B101 accepts after B150 already did | Ignored, alert stays closed | Pass |
| TC-17 | Threshold edge | SpO2 exactly 88, then 87 | 88 doesn't alert. 87 does | Pass |
| TC-18 | No patient names on badges | All alerts | Badge text has the bed and result only | Pass |

## Defects found while building

Written the way I'd send them to a vendor, expected vs actual.

| # | Expected | Actual | Fix |
| --- | --- | --- | --- |
| 1 | A resent message is handled where it arrives in the feed | It kept its original MSH-7 time, so it jumped back in line to 08:00 | A message can't arrive earlier than the one before it |
| 2 | Tests run with `python -m unittest` | 0 tests found | Added `tests/__init__.py` |
