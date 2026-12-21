"""The router itself.

It plays back a day of inbound HL7 messages and badge responses in time
order and does what a clinical communication system does:

1. Replies to every message with an ACK (AA accepted, AE error).
2. Keeps the patient census up to date from ADT messages.
3. Checks results and events against the rules.
4. Finds who covers that bed and sends the alert to their badge.
5. If nobody accepts in time, escalates to the next role on the list.
6. Puts anything it can't route safely on an exceptions list for a person to review.

Nothing is sent anywhere for real. Every step is written to the output files.
"""

from datetime import datetime, timedelta

from .hl7 import HL7Error, Message, build_ack, control_id_from_raw

BED_BASED_SOURCES = ("MONITOR", "NURSECALL")


class Alert:
    def __init__(self, alert_id, message_id, rule, location, text, sent_at):
        self.id = alert_id
        self.message_id = message_id
        self.rule = rule
        self.location = location
        self.text = text
        self.sent_at = sent_at
        self.chain = [rule.notify] + list(rule.escalate)   # roles in escalation order
        self.step = 0                                        # index into chain
        self.notified = {}                                   # badge -> name
        self.deadline = None
        self.closed = False


class RunResult:
    def __init__(self):
        self.alert_log = []      # every send, escalation and response
        self.acks = []           # HL7 ACK replies, one per inbound message
        self.exceptions = []     # things a person needs to look at
        self.census_log = []     # every ADT change
        self.filtered = []       # results that matched no rule (no badge alert)
        self.alerts = {}         # alert_id -> Alert
        self.messages_in = 0
        self.rejected = 0
        self.duplicates = 0


class AlertRouter:
    def __init__(self, rules, staffing, census):
        self.rules = rules
        self.staffing = staffing
        self.census = census

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------

    def run(self, raw_messages, badge_responses):
        """raw_messages: list of HL7 strings in the order they arrived.
        badge_responses: list of dicts with time (datetime), message_id, badge.
        """
        self.result = RunResult()
        self._seen_ids = set()
        self._alert_by_message = {}
        self._counter = 0

        # A message "arrives" at its MSH-7 time, but never before the one ahead
        # of it in the feed. A resent message keeps its old MSH-7, so without
        # this it would jump back in line.
        timeline = []
        last_time = datetime.min
        for i, raw in enumerate(raw_messages):
            try:
                stamp = Message(raw).timestamp
            except HL7Error:
                stamp = None
            when = max(stamp, last_time) if stamp else last_time
            last_time = when
            timeline.append((when, 0, i, "message", raw))
        for j, response in enumerate(badge_responses):
            timeline.append((response["time"], 1, j, "response", response))
        timeline.sort(key=lambda item: (item[0], item[1], item[2]))

        for when, _, _, kind, payload in timeline:
            self._run_timers(until=when)
            if kind == "message":
                self._handle_message(payload, when)
            else:
                self._handle_response(payload)

        self._run_timers(until=None)   # let any open escalations finish
        return self.result

    # ------------------------------------------------------------------
    # Inbound messages
    # ------------------------------------------------------------------

    def _handle_message(self, raw, when):
        r = self.result
        r.messages_in += 1

        try:
            msg = Message(raw)
            msg.validate()
        except HL7Error as problem:
            control_id = control_id_from_raw(raw)
            r.rejected += 1
            r.acks.append(build_ack(control_id, "AE", str(problem), when))
            self._exception(when, control_id, "Rejected", str(problem))
            return

        ack = lambda text: r.acks.append(build_ack(
            msg.control_id, "AA", text, when, msg.sending_app, msg.sending_facility, msg.trigger_event))

        # Interfaces resend messages when they miss an ACK. Same ID = same message.
        if msg.control_id in self._seen_ids:
            r.duplicates += 1
            ack("Duplicate of a message already processed. No new alert.")
            self._exception(when, msg.control_id, "Duplicate", "Same message ID received again. No second alert sent.")
            return
        self._seen_ids.add(msg.control_id)

        if msg.message_type == "ADT":
            note = self.census.apply(msg)
            r.census_log.append({"time": when, "message_id": msg.control_id, "mrn": msg.mrn,
                                 "event": msg.trigger_event, "note": note})
            ack("Accepted. Census updated.")
            return

        # ORU: a lab result, monitor alarm or nurse call event
        rule, hits = self.rules.evaluate(msg)
        if rule is None:
            r.filtered.append({"time": when, "message_id": msg.control_id, "source": msg.sending_app,
                               "results": "; ".join(o.short_text() for o in msg.observations)})
            ack("Accepted. No rule matched, so no alert.")
            return

        location, problem = self._find_location(msg)
        if problem:
            ack("Accepted. Not routed, sent to exceptions for review.")
            self._exception(when, msg.control_id, problem, f"{rule.name}: " + "; ".join(o.short_text() for o in hits))
            return

        alert = self._new_alert(msg, rule, hits, location, when)
        ack(f"Accepted. Alert {alert.id} sent.")

        stated = msg.location
        if stated and stated != location and msg.sending_app not in BED_BASED_SOURCES:
            self._exception(when, msg.control_id, "Location corrected",
                            f"Message said {stated}, census says {location}. Routed to {location}.")

    def _find_location(self, msg):
        """Where should this go? Returns (location, problem)."""
        if msg.sending_app in BED_BASED_SOURCES:
            return msg.location, None
        status, location = self.census.lookup(msg.mrn)
        if status == "unknown":
            return None, "Unknown patient"
        if status == "discharged":
            return None, "Patient discharged"
        return location, None

    # ------------------------------------------------------------------
    # Sending and escalating
    # ------------------------------------------------------------------

    def _new_alert(self, msg, rule, hits, location, when):
        self._counter += 1
        alert_id = f"A{self._counter:03d}"
        if msg.sending_app == "NURSECALL":
            detail = ""
        else:
            detail = ": " + "; ".join(o.short_text() for o in hits)
        # Badge text shows the bed and the result, not the patient's name.
        text = f"{rule.priority.upper()} {location} {rule.name}{detail}"

        alert = Alert(alert_id, msg.control_id, rule, location, text, when)
        self.result.alerts[alert_id] = alert
        self._alert_by_message[msg.control_id] = alert

        # Walk down the list until someone is actually assigned.
        while alert.step < len(alert.chain):
            role = alert.chain[alert.step]
            people = self.staffing.who(role, location)
            if people:
                self._send(alert, role, people, when, "SENT")
                break
            self._exception(when, msg.control_id, "Coverage gap",
                            f"No {role.replace('_', ' ')} assigned to {location}. Moved to next role.")
            alert.step += 1
        else:
            self._log(alert, when, "", "", "", "NO ONE TO SEND TO", "Nobody on the list is assigned to this location")
            alert.closed = True
            return alert

        for role in rule.also_notify:
            people = self.staffing.who(role, location)
            if people:
                self._send(alert, role, people, when, "SENT")

        self._set_deadline(alert, when)
        return alert

    def _send(self, alert, role, people, when, event):
        for name, badge in people:
            alert.notified[badge] = name
            self._log(alert, when, role, name, badge, event, alert.text)

    def _set_deadline(self, alert, when):
        if alert.rule.escalate and alert.rule.escalate_after:
            alert.deadline = when + timedelta(seconds=alert.rule.escalate_after)
        else:
            alert.deadline = None

    def _run_timers(self, until):
        """Escalate every open alert whose wait time ran out before `until`."""
        while True:
            due = [a for a in self.result.alerts.values()
                   if not a.closed and a.deadline is not None and (until is None or a.deadline <= until)]
            if not due:
                return
            alert = min(due, key=lambda a: a.deadline)
            self._escalate(alert, alert.deadline)

    def _escalate(self, alert, when):
        alert.step += 1
        while alert.step < len(alert.chain):
            role = alert.chain[alert.step]
            people = self.staffing.who(role, alert.location)
            if people:
                self._send(alert, role, people, when, f"ESCALATED (level {alert.step})")
                self._set_deadline(alert, when)
                return
            self._exception(when, alert.message_id, "Coverage gap",
                            f"No {role.replace('_', ' ')} assigned to {alert.location}. Skipped.")
            alert.step += 1
        self._log(alert, when, "", "", "", "NO RESPONSE",
                  "Nobody accepted and the escalation list is used up")
        self._exception(when, alert.message_id, "No response", f"{alert.id} was never accepted")
        alert.closed = True
        alert.deadline = None

    # ------------------------------------------------------------------
    # Badge responses
    # ------------------------------------------------------------------

    def _handle_response(self, response):
        when, badge, message_id = response["time"], response["badge"], response["message_id"]
        alert = self._alert_by_message.get(message_id)
        if alert is None:
            self._exception(when, message_id, "Response ignored", f"Badge {badge} answered an alert that does not exist")
            return
        if alert.closed:
            self._log(alert, when, "", "", badge, "RESPONSE IGNORED", "Alert was already closed")
            return
        if badge not in alert.notified:
            self._log(alert, when, "", "", badge, "RESPONSE IGNORED", f"Badge {badge} was never sent this alert")
            return
        seconds = int((when - alert.sent_at).total_seconds())
        self._log(alert, when, "", alert.notified[badge], badge, "ACCEPTED", f"Accepted {seconds} seconds after first sent")
        alert.closed = True
        alert.deadline = None

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------

    def _log(self, alert, when, role, name, badge, event, detail):
        self.result.alert_log.append({
            "time": when, "alert_id": alert.id, "message_id": alert.message_id,
            "rule": alert.rule.id, "priority": alert.rule.priority, "location": alert.location,
            "role": role, "name": name, "badge": badge, "event": event, "detail": detail,
        })

    def _exception(self, when, message_id, kind, detail):
        self.result.exceptions.append({"time": when, "message_id": message_id, "type": kind, "detail": detail})
