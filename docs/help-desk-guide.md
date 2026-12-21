# Help Desk Guide

For the hospital's IT help desk and system admins after go-live. It covers where to look when someone calls about an alert, and when to pass the call on.

## Where to look

Everything the router does is written to the `output` folder.

| File | What's in it | Use it when |
| --- | --- | --- |
| `alert_log.csv` | Every alert sent, escalated, accepted or ignored, with the time and badge | Someone says they did or didn't get an alert |
| `exceptions.csv` | Messages the router couldn't route safely | Something should have alerted and didn't |
| `census_log.csv` | Every admit, transfer and discharge | The alert went to the wrong unit |
| `acks.hl7` | The reply sent back for every message | The lab or EHR team says messages aren't being accepted |
| `no_alert_results.csv` | Results that matched no rule | Someone asks why a result didn't alert |
| `summary.txt` | Totals for the run | Daily check |

## Common calls

| The call | Check this | Usual cause |
| --- | --- | --- |
| "I never got the alert" | Find the bed in `alert_log.csv` | Their badge isn't assigned to that bed in `staff_assignments.csv`, or the alert went to someone else first and they accepted it |
| "The alert went to the wrong nurse" | `census_log.csv` for that patient | The transfer (ADT A02) came in late or not at all, so the census still had the old bed |
| "A critical lab never alerted" | Search the message ID in `exceptions.csv` | Patient not admitted yet, already discharged, or the message was rejected |
| "My charge nurse got it before me" | `alert_log.csv` for the alert | Nobody was assigned to the bed (coverage gap), or it escalated because nobody accepted in time |
| "I accepted but it kept going" | `alert_log.csv`, look for RESPONSE IGNORED | They accepted from a badge that wasn't sent the alert, or after someone else did |
| "The lab system keeps resending" | `acks.hl7` for that message ID | The message got AE. The reason is in the MSA line |

## When to pass it on

Send to the interface or vendor team (tier 2) if:

- the same message is rejected (AE) more than once, or a whole feed stops
- `exceptions.csv` shows the same problem many times in a day
- a critical alert shows NO RESPONSE. Tell the unit manager the same day

Include the message ID, the time, the bed and what was expected vs what happened.

## Changing rules or assignments

- Rules are in `config/rules.json`. Staff and badges are in `config/staff_assignments.csv`
- Change them only with sign off from the unit's clinical lead
- After any change, run `python -m unittest -v` and make sure all tests pass before it goes live
