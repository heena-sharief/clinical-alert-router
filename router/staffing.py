"""Looks up who covers a bed, from config/staff_assignments.csv.

Each row is one person in one role:
    primary_nurse  covers one bed (unit 4W, bed 12)
    charge_nurse   covers a whole unit (bed is *)
    unit_manager   covers a whole unit (bed is *)
    code_team      covers the whole hospital (unit and bed are *)

In a real hospital this comes from the nurse assignment screen in the EHR
or the staffing system and changes every shift. Here it is a fixed file.
"""

import csv


class Staffing:
    def __init__(self, rows):
        self.rows = rows

    @classmethod
    def from_csv(cls, path):
        with open(path, newline="", encoding="utf-8") as f:
            return cls(list(csv.DictReader(f)))

    def who(self, role, location):
        """Everyone in this role for this location, as (name, badge) pairs."""
        unit, _, bed = location.partition("-")
        people = []
        for row in self.rows:
            if row["role"] != role:
                continue
            unit_ok = row["unit"] in ("*", unit)
            bed_ok = row["bed"] in ("*", bed)
            if unit_ok and bed_ok:
                people.append((row["name"], row["badge"]))
        return people
