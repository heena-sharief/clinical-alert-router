"""Automated tests. Each test matches a test case in docs/test-plan.md.

    python -m unittest -v
"""

import os
import sys
import unittest
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from router.census import Census  # noqa: E402
from router.engine import AlertRouter  # noqa: E402
from router.files import read_feed, read_responses  # noqa: E402
from router.rules import RuleSet  # noqa: E402
from router.staffing import Staffing  # noqa: E402


def new_router():
    rules = RuleSet.from_json(os.path.join(ROOT, "config", "rules.json"))
    staffing = Staffing.from_csv(os.path.join(ROOT, "config", "staff_assignments.csv"))
    return AlertRouter(rules, staffing, Census())


def events(result, alert_id):
    return [(row["time"].strftime("%H:%M:%S"), row["event"], row["badge"])
            for row in result.alert_log if row["alert_id"] == alert_id]


def alert_for(result, message_id):
    matches = [a for a in result.alerts.values() if a.message_id == message_id]
    return matches[0] if matches else None


def exceptions_for(result, message_id):
    return [e["type"] for e in result.exceptions if e["message_id"] == message_id]


class SampleDayTests(unittest.TestCase):
    """Runs the full sample feed once and checks each scenario in it."""

    @classmethod
    def setUpClass(cls):
        messages = read_feed(os.path.join(ROOT, "data", "inbound_feed.hl7"))
        responses = read_responses(os.path.join(ROOT, "data", "badge_responses.csv"))
        cls.router = new_router()
        cls.result = cls.router.run(messages, responses)
        cls.messages = messages

    def test_tc01_admit_updates_census(self):
        self.assertEqual(self.router.census.lookup("4827315"), ("active", "4W-12"))

    def test_tc02_critical_lab_to_assigned_nurse(self):
        alert = alert_for(self.result, "MSG0005")
        self.assertEqual(events(self.result, alert.id), [
            ("08:00:00", "SENT", "B101"),
            ("08:01:10", "ACCEPTED", "B101"),
        ])

    def test_tc03_escalates_up_the_list_when_nobody_answers(self):
        alert = alert_for(self.result, "MSG0018")
        sent = [e for e in events(self.result, alert.id) if e[1] != "RESPONSE IGNORED"]
        self.assertEqual(sent, [
            ("12:00:00", "SENT", "B101"),
            ("12:02:00", "ESCALATED (level 1)", "B150"),
            ("12:04:00", "ESCALATED (level 2)", "B190"),
            ("12:04:45", "ACCEPTED", "B190"),
        ])

    def test_tc04_normal_lab_does_not_alert(self):
        self.assertIsNone(alert_for(self.result, "MSG0006"))
        self.assertIn("MSG0006", [r["message_id"] for r in self.result.filtered])

    def test_tc05_abnormal_lab_is_normal_priority_and_never_escalates(self):
        alert = alert_for(self.result, "MSG0007")
        self.assertEqual(alert.rule.priority, "normal")
        self.assertEqual(events(self.result, alert.id), [("08:15:00", "SENT", "B201")])

    def test_tc06_low_spo2_escalates_after_60_seconds_then_flags_no_response(self):
        alert = alert_for(self.result, "MSG0009")
        self.assertEqual(events(self.result, alert.id), [
            ("09:00:00", "SENT", "B201"),
            ("09:01:00", "ESCALATED (level 1)", "B250"),
            ("09:02:00", "NO RESPONSE", ""),
        ])
        self.assertIn("No response", exceptions_for(self.result, "MSG0009"))

    def test_tc07_code_blue_goes_to_whole_team_at_once(self):
        alert = alert_for(self.result, "MSG0012")
        first = [e for e in events(self.result, alert.id) if e[1] == "SENT"]
        self.assertEqual({badge for _, _, badge in first}, {"B900", "B901", "B902", "B150"})
        self.assertTrue(all(t == "10:00:00" for t, _, _ in first))

    def test_tc08_transfer_routes_to_new_bed(self):
        alert = alert_for(self.result, "MSG0011")
        self.assertEqual(alert.location, "5E-07")
        self.assertEqual(events(self.result, alert.id)[0], ("09:45:00", "SENT", "B202"))
        self.assertIn("Location corrected", exceptions_for(self.result, "MSG0011"))

    def test_tc09_discharged_patient_goes_to_exceptions(self):
        self.assertIsNone(alert_for(self.result, "MSG0015"))
        self.assertEqual(exceptions_for(self.result, "MSG0015"), ["Patient discharged"])

    def test_tc10_uncovered_bed_goes_to_charge_nurse(self):
        alert = alert_for(self.result, "MSG0013")
        self.assertEqual(events(self.result, alert.id)[0], ("10:30:00", "SENT", "B150"))
        self.assertIn("Coverage gap", exceptions_for(self.result, "MSG0013"))

    def test_tc11_broken_message_gets_AE_and_no_alert(self):
        self.assertIsNone(alert_for(self.result, "MSG0017"))
        acks = [a for a in self.result.acks if "|MSG0017|" in a]
        self.assertEqual(len(acks), 1)
        self.assertIn("MSA|AE|MSG0017|", acks[0])

    def test_tc12_duplicate_message_does_not_alert_twice(self):
        alerts = [a for a in self.result.alerts.values() if a.message_id == "MSG0005"]
        self.assertEqual(len(alerts), 1)
        self.assertIn("Duplicate", exceptions_for(self.result, "MSG0005"))

    def test_tc13_unknown_patient_goes_to_exceptions(self):
        self.assertIsNone(alert_for(self.result, "MSG0016"))
        self.assertEqual(exceptions_for(self.result, "MSG0016"), ["Unknown patient"])

    def test_tc14_every_message_gets_exactly_one_ack(self):
        self.assertEqual(len(self.result.acks), len(self.messages))
        for raw, ack in zip(self.messages, self.result.acks):
            control_id = raw.split("\r")[0].split("|")[9]
            self.assertIn(f"MSA|", ack)
            self.assertEqual(ack.split("\r")[1].split("|")[2], control_id)

    def test_tc15_response_from_wrong_badge_is_ignored(self):
        alert = alert_for(self.result, "MSG0018")
        self.assertIn(("12:01:00", "RESPONSE IGNORED", "B202"), events(self.result, alert.id))
        # and the escalation still happened on time
        self.assertIn(("12:02:00", "ESCALATED (level 1)", "B150"), events(self.result, alert.id))

    def test_tc16_late_response_after_accept_is_ignored(self):
        alert = alert_for(self.result, "MSG0008")
        self.assertEqual(events(self.result, alert.id)[-1], ("08:24:00", "RESPONSE IGNORED", "B101"))

    def test_tc18_badge_text_has_no_patient_name(self):
        names = ["MORALES", "BENNETT", "OKAFOR", "LINDQVIST", "HARRIS", "ROSA", "FRANK", "GRACE", "PAUL", "DENISE"]
        for alert in self.result.alerts.values():
            for name in names:
                self.assertNotIn(name.upper(), alert.text.upper())


class BoundaryTests(unittest.TestCase):

    def _monitor(self, control_id, value):
        return "\r".join([
            f"MSH|^~\\&|MONITOR|GENHOSP|ALERTROUTER|GENHOSP|20261214090000||ORU^R01|{control_id}|P|2.5.1",
            "PV1|1|I|5E^03",
            f"OBX|1|NM|SPO2^Oxygen saturation||{value}|%|90-100|L|||F",
        ])

    def test_tc17_spo2_threshold_is_below_88_not_at_88(self):
        result = new_router().run([self._monitor("T1", "88"), self._monitor("T2", "87")], [])
        self.assertIsNone(alert_for(result, "T1"))
        self.assertIsNotNone(alert_for(result, "T2"))


if __name__ == "__main__":
    unittest.main()
