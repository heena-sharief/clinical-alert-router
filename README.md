# Clinical Alert Router

When a lab result is critical or a patient's oxygen drops, the nurse caring for that patient needs to know in seconds. Hospitals use clinical communication systems for this. They take messages from the EHR, lab, monitors and nurse call, work out who is covering that bed right now, and send the alert to that person's badge or phone. If nobody answers, it goes to the next person.

This project is a small version of that. It plays back one morning of HL7 v2 messages on two hospital units and routes, escalates and logs every alert.

All patients, staff and data are made up. Every name, medical record number and birth date was invented for this project. No real patient data is used anywhere.

## What happened in the sample morning

| | Count |
| --- | --- |
| HL7 messages received | 20 |
| Alerts sent | 9 (1 critical, 6 urgent, 2 normal) |
| Escalated because nobody answered | 4 |
| Accepted | 7, median 70 seconds |
| Never accepted | 1, flagged for review |
| Results that didn't need an alert | 1 |
| Rejected as broken (AE) | 1 |
| Resent duplicates ignored | 1 |
| Exceptions for a person to review | 7 |

Every message got exactly one ACK. Nothing critical was dropped without landing on the exceptions list.

## Things that were harder than they look

| Problem | The simple version | Why it fails |
| --- | --- | --- |
| Where is the patient? | Use the bed on the lab message | The lab sends the bed from when the test was ordered. Frank Bennett moved from 4W to 5E, so his critical potassium would have gone to his old nurse. The router asks the census, built from admit, transfer and discharge messages |
| Repeated messages | Alert on every message | Interfaces resend when they don't get an ACK. Same message ID means same result, so it doesn't alert twice |
| Alarm fatigue | Send every result to the nurse | Normal results go nowhere. Abnormal but not critical results go once and never escalate. Only critical ones escalate |
| Nobody assigned | Send it to the bed's nurse | Bed 4W-15 had no nurse assigned, so the alert would go nowhere. The router moves to the charge nurse and logs a coverage gap |
| Wrong person accepts | Any accept closes the alert | Aisha, a nurse on another unit, accepted an alert she was never sent. If that counted, the real nurse's alert would stop escalating |

## How it works

```mermaid
flowchart LR
    EHR[EHR<br/>ADT] --> R
    LAB[Lab<br/>ORU] --> R
    MON[Monitors<br/>ORU] --> R
    NC[Nurse call<br/>ORU] --> R
    R[Router] -->|ACK| EHR
    R --> C[(Census)]
    R --> RU{Rules}
    RU --> S[Staff<br/>assignments]
    S --> B[Badge]
    B -->|no answer| E[Escalate to<br/>next role]
    R --> X[Exceptions<br/>for review]
```

| Step | Where |
| --- | --- |
| Read HL7 messages and build ACKs | [`router/hl7.py`](router/hl7.py) |
| Track where each patient is | [`router/census.py`](router/census.py) |
| Alert rules (what alerts, who gets it, how fast it escalates) | [`config/rules.json`](config/rules.json) |
| Who covers which bed | [`config/staff_assignments.csv`](config/staff_assignments.csv) |
| Route, escalate and log | [`router/engine.py`](router/engine.py) |
| Sample feed and badge responses | [`data`](data) |
| Results | [`output`](output) |

## Rules

| Rule | Source | Goes to first | Escalates to | Wait |
| --- | --- | --- | --- | --- |
| Critical lab (HH or LL) | Lab | Primary nurse | Charge nurse, then unit manager | 2 min each |
| Abnormal lab (H, L or A) | Lab | Primary nurse | No one | |
| SpO2 below 88 | Monitor | Primary nurse | Charge nurse | 1 min |
| Code Blue | Nurse call | Whole code team and charge nurse at once | No one | |
| Patient call | Nurse call | Primary nurse | Charge nurse | 5 min |

Badges show the bed and the result, never the patient's name.

## How I know it works

The [test plan](docs/test-plan.md) has 18 test cases, from a normal admit to broken messages, resends, transfers and uncovered beds. Each one is an automated test in [`tests/test_router.py`](tests/test_router.py), and all 18 pass. Changing the SpO2 limit from 88 to 89 makes the threshold test fail, so the tests catch rule changes that weren't meant to happen.

## Other documents

- [Test plan](docs/test-plan.md). Test cases, expected results and defects found while building
- [Help desk guide](docs/help-desk-guide.md). What to check when a nurse calls about an alert, and when to pass it on
- [Implementation playbook](docs/implementation-playbook.md). How I run a system go-live, from real projects at work

## How to run it

You need Python 3. Nothing else to install.

```
python run.py                # plays back the morning and writes the output folder
python -m unittest -v        # runs the 18 tests
```

## What this doesn't do

- It reads messages from a file. A real system listens on a network connection (usually MLLP over TCP)
- Nothing goes to a real badge or phone
- Staff assignments are a fixed file. In a hospital they change every shift and come from the EHR or staffing system
- Real HL7 feeds have many more message types, fields and local quirks than this handles
- Nothing is saved between runs

## What I learned

I learned that sending every alert isn't the safe choice. When people get too many alerts, the important ones start getting ignored. It adds to their workload and burnout, and the worst case is a patient who doesn't get help in time. In this project, normal results don't go to anyone, abnormal ones go to the nurse once, and only critical ones escalate.

I saw the same thing at work. A phone system integration was putting 50 to 75 false alerts a day into patient charts, so the real ones were easy to miss. I traced it to a category that wasn't being set and fixed it with a SQL correction that runs every 10 minutes.

It also came up in two Northwestern group projects. For a remote patient monitoring decision support system, I covered the system design, including the workflow and decision logic. For an AI tool that sorts patient portal messages, we sent red flags straight to a nurse and everything else to the right team the first time, since each extra message adds about 2.3 minutes of EHR time a day for a clinician (Holmgren et al., 2022).

## Tools

Python (standard library only), HL7 v2, unittest

I used Claude to make the sample data and help write the code.
