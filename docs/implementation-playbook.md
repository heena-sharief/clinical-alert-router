# Implementation Playbook

How I take a system from "we bought it" to "people use it every day." It's based on go-lives I ran as the operations and systems lead at a nine-provider outpatient practice with two business entities and about 25 users. The practice isn't named and no patient data is included.

## Projects this comes from

| Project | What I did | Outcome |
| --- | --- | --- |
| Patient messaging platform migration | Moved patient records to a new engagement platform. Coordinated the vendors and operations leadership through UAT and production validation | Nearly 10,000 records in 6 to 8 weeks. Confirmation, delivery and no-show rates improved 30% to 40% |
| Cloud phone system | Set up extensions, ring groups, call flows, the phone menu and desk phones | Live |
| Two-entity split in the EHR | Configured fee schedules, insurance plans and providers so each entity bills and reports on its own | Done in 8 weeks |
| Digital correspondence routing | Replaced paper routing slips with task inboxes for each provider in the EHR. Tested end to end and wrote the SOP | Approved by the owners and live |
| Phone integration alert fix | Traced a null category mismatch in the phone system's EHR integration that was creating false chart alerts. Deployed a SQL correction that Windows Task Scheduler runs every 10 minutes | 50 to 75 false alerts a day gone |
| Payment integration connectivity | Tested the server's connections to the payment domains in PowerShell, added antivirus exceptions and traced a sync failure with vendor support | Connections fixed. Sync issue with the vendor |
| Vendor reporting defect | Checked the vendor's scorecard against the source reports in a reconciliation workbook and opened a case | Vendor confirmed a bug affecting 3 of its clients and escalated it to its engineers |

## 1. Discovery and requirements

- Meet with the people who will use it, not only the people who bought it
- Map how the work flows today, including the workarounds
- Write user stories with acceptance criteria so "done" is agreed before the build
- Map the data flow between systems. Which system owns which data, and what happens when two disagree

**From my work.** For correspondence routing, I designed a task inbox for each provider to replace the paper slips, set up the inboxes that were missing and tested it end to end before the owners approved it.

## 2. Design and build

- Build and test in a test environment or with test records first
- Agree on rules with the people who will live with them. Every alert you add is one more thing someone has to answer
- Keep a running list of decisions, who made them and when

**From my work.** The phone system's integration was creating chart entries that caused alert fatigue, and the vendor couldn't change it on their end. I fixed it on our server with a scheduled SQL correction instead.

## 3. Testing

| Level | What it answers | Example |
| --- | --- | --- |
| Configuration | Is each setting what we agreed? | Each entity's fee schedule and providers |
| Integration | Does data move between systems correctly, both ways? | Payments syncing from the payment platform into the EHR |
| User acceptance (UAT) | Can staff do their real work with it? | Operations leadership testing the new messaging platform before cutover |
| Production validation | After go-live, does live data match? | Record counts and message delivery after the migration |

- Test with what people really enter, not only the clean example
- Log every defect as expected vs actual, with steps to reproduce, so the vendor can act on it without a call

**From my work.** A health history form was creating duplicate medications in patient charts. Testing on a call with the vendor showed the form only filled in medications from a preset shortlist, so patients typed the rest and those came in as duplicates.

## 4. Training

- Train right before go-live, not weeks ahead
- Train on the real workflow, with the screens people will see
- Leave behind a short SOP for each task, written for someone new
- Name a go-to person on each team for the first weeks

**From my work.** I train staff at go-live and wrote the SOP for the correspondence routing inboxes. I also train and supervise four coordinators through SOPs and report walkthroughs.

## 5. Go-live checklist

- [ ] UAT signed off by the people who will use it
- [ ] Data counts checked between the old and new system
- [ ] Integrations tested end to end with live connections
- [ ] Firewall and antivirus exceptions in place for every vendor domain and port
- [ ] Users, roles and permissions set up and checked
- [ ] Rollback plan written down and agreed
- [ ] Staff trained and SOPs shared
- [ ] Vendor support contact and case process confirmed
- [ ] Owners and leads know the go-live date and who to call

## 6. After go-live

- Daily check of exceptions and error logs for the first weeks
- Track every issue in one place with an owner and status
- Weekly status update to leadership: what's done, what's open, what needs a decision
- Hand off to support with a guide like the [help desk guide](help-desk-guide.md)

**From my work.** I keep a daily tracker and send the owners a weekly status update.
