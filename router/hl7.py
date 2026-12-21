"""Reads HL7 v2 messages and builds ACK replies.

HL7 v2 is the format most hospital systems (EHR, lab, monitors, nurse call)
use to send each other updates. A message is a set of lines called segments.
Each segment starts with a 3 letter name (MSH, PID, PV1, OBX...) and its
fields are split by "|". Some fields have parts split by "^".

Example:
    MSH|^~\\&|LAB|GENHOSP|ALERTROUTER|GENHOSP|20261214080000||ORU^R01|MSG0005|P|2.5.1
    PID|1||4827315^^^GENHOSP^MR||MORALES^ROSA
    PV1|1|I|4W^12
    OBX|1|NM|K^Potassium||6.8|mmol/L|3.5-5.1|HH|||F

This file only reads the pieces the router needs. Real interface engines
handle far more, but the idea is the same.
"""

import re
from datetime import datetime


class HL7Error(Exception):
    """The message can't be used. The text says why, and goes back in the ACK."""


class Observation:
    """One OBX line: a single result, reading or event."""

    def __init__(self, code, name, value, units, ref_range, flag):
        self.code = code            # OBX-3.1, e.g. K, SPO2, CALLTYPE
        self.name = name            # OBX-3.2, e.g. Potassium
        self.value = value          # OBX-5, e.g. 6.8
        self.units = units          # OBX-6, e.g. mmol/L
        self.ref_range = ref_range  # OBX-7, e.g. 3.5-5.1
        self.flag = flag            # OBX-8, e.g. HH = critical high

    def numeric_value(self):
        try:
            return float(self.value)
        except (TypeError, ValueError):
            return None

    def short_text(self):
        flag = f" ({self.flag})" if self.flag else ""
        units = f" {self.units}" if self.units else ""
        label = self.code if self.code not in ("CALLTYPE",) else "Call"
        return f"{label} {self.value}{units}{flag}"


class Message:
    """One parsed HL7 v2 message."""

    def __init__(self, raw):
        self.raw = raw.strip()
        lines = [line for line in re.split(r"\r\n|\r|\n", self.raw) if line.strip()]
        self.segments = [line.split("|") for line in lines]

        # The message header has to be there, or we can't even reply properly.
        if not self.segments or self.segments[0][0] != "MSH":
            raise HL7Error("Message does not start with an MSH segment")

    # ----- basic lookups -------------------------------------------------

    def _segment(self, name):
        for seg in self.segments:
            if seg[0] == name:
                return seg
        return None

    def _segments(self, name):
        return [seg for seg in self.segments if seg[0] == name]

    @staticmethod
    def _field(seg, number, part=None):
        """Get field N from a segment, counting the way HL7 does.

        In MSH the "|" itself counts as field 1, so MSH-3 sits at index 2.
        In every other segment, field 3 sits at index 3.
        """
        if seg is None:
            return ""
        index = number - 1 if seg[0] == "MSH" else number
        if index >= len(seg):
            return ""
        value = seg[index]
        if part is not None:
            pieces = value.split("^")
            return pieces[part - 1] if part - 1 < len(pieces) else ""
        return value

    # ----- header (MSH) --------------------------------------------------

    @property
    def sending_app(self):
        return self._field(self._segment("MSH"), 3)

    @property
    def sending_facility(self):
        return self._field(self._segment("MSH"), 4)

    @property
    def control_id(self):
        """MSH-10. A unique ID for this message. The ACK has to echo it back."""
        return self._field(self._segment("MSH"), 10)

    @property
    def message_type(self):
        return self._field(self._segment("MSH"), 9, 1)   # ADT or ORU

    @property
    def trigger_event(self):
        return self._field(self._segment("MSH"), 9, 2)   # A01, A02, R01...

    @property
    def timestamp(self):
        text = self._field(self._segment("MSH"), 7)
        try:
            return datetime.strptime(text[:14], "%Y%m%d%H%M%S")
        except ValueError:
            return None

    # ----- patient (PID / PV1) -------------------------------------------

    @property
    def mrn(self):
        """PID-3.1, the patient's medical record number."""
        return self._field(self._segment("PID"), 3, 1)

    @property
    def location(self):
        """PV1-3 as unit-bed, e.g. 4W-12. Empty if not sent."""
        seg = self._segment("PV1")
        unit = self._field(seg, 3, 1)
        bed = self._field(seg, 3, 2)
        return f"{unit}-{bed}" if unit and bed else ""

    # ----- results (OBX) -------------------------------------------------

    @property
    def observations(self):
        obs = []
        for seg in self._segments("OBX"):
            obs.append(Observation(
                code=self._field(seg, 3, 1),
                name=self._field(seg, 3, 2),
                value=self._field(seg, 5),
                units=self._field(seg, 6, 1),
                ref_range=self._field(seg, 7),
                flag=self._field(seg, 8),
            ))
        return obs

    # ----- checks --------------------------------------------------------

    def validate(self):
        """Reject messages the router can't safely act on."""
        if not self.control_id:
            raise HL7Error("MSH-10 (message control ID) is empty")
        if not self.message_type or not self.trigger_event:
            raise HL7Error("MSH-9 (message type) is empty")
        if self.timestamp is None:
            raise HL7Error("MSH-7 (message time) is missing or not a date")
        if self.message_type not in ("ADT", "ORU"):
            raise HL7Error(f"Message type {self.message_type} is not supported")

        # Nurse call and monitor events are tied to a bed, not a patient.
        bed_based = self.sending_app in ("MONITOR", "NURSECALL")
        if not bed_based:
            if self._segment("PID") is None:
                raise HL7Error("PID segment is missing, so the patient is unknown")
            if not self.mrn:
                raise HL7Error("PID-3 (patient ID) is empty")
        if self.message_type == "ADT" and self.trigger_event in ("A01", "A02") and not self.location:
            raise HL7Error("PV1-3 (patient location) is empty on an admit or transfer")
        if bed_based and not self.location:
            raise HL7Error("PV1-3 (bed) is empty on a bed-based event")
        if self.message_type == "ORU" and not self.observations:
            raise HL7Error("ORU message has no OBX results")


def control_id_from_raw(raw):
    """Best effort at reading MSH-10 from a message that failed to parse."""
    for line in re.split(r"\r\n|\r|\n", raw.strip()):
        if line.startswith("MSH"):
            parts = line.split("|")
            if len(parts) > 9 and parts[9]:
                return parts[9]
    return "UNKNOWN"


def build_ack(control_id, code, text, when, receiving_app="", receiving_facility="", event=""):
    """Build the reply the sending system expects for every message.

    code is AA (accepted) or AE (error). The sender uses the ACK to know
    the message arrived. No ACK usually means the sender will resend it.
    """
    stamp = when.strftime("%Y%m%d%H%M%S") if when else ""
    msh = "|".join([
        "MSH", "^~\\&", "ALERTROUTER", "GENHOSP",
        receiving_app, receiving_facility, stamp, "",
        f"ACK^{event}" if event else "ACK", f"ACK{control_id}", "P", "2.5.1",
    ])
    msa = "|".join(["MSA", code, control_id, text])
    return msh + "\r" + msa
