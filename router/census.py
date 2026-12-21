"""Keeps track of where every patient is right now, from ADT messages.

ADT messages come from the EHR when a patient is admitted (A01),
transferred (A02), discharged (A03) or has their details updated (A08).

This matters because a lab result often carries the location the patient
was in when the test was ordered. If they moved since then, sending the
alert to that old bed means the wrong nurse gets it. So the router always
asks the census, not the lab message, where the patient is.
"""


class Census:
    def __init__(self):
        self._patients = {}   # mrn -> {"status": "active"/"discharged", "location": "4W-12"}

    def apply(self, message):
        """Update the census from an ADT message. Returns a short note for the log."""
        event = message.trigger_event
        mrn = message.mrn

        if event == "A01":
            self._patients[mrn] = {"status": "active", "location": message.location}
            return f"Admitted to {message.location}"

        if event == "A02":
            old = self._patients.get(mrn, {}).get("location", "unknown")
            self._patients[mrn] = {"status": "active", "location": message.location}
            return f"Transferred from {old} to {message.location}"

        if event == "A03":
            where = self._patients.get(mrn, {}).get("location", "")
            self._patients[mrn] = {"status": "discharged", "location": where}
            return "Discharged"

        if event == "A08":
            if mrn in self._patients and message.location:
                self._patients[mrn]["location"] = message.location
            return "Patient details updated"

        return f"ADT {event} received, no census change"

    def lookup(self, mrn):
        """Returns (status, location). status is active, discharged or unknown."""
        record = self._patients.get(mrn)
        if record is None:
            return "unknown", ""
        return record["status"], record["location"]
