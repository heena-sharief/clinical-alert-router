"""Decides whether a message should become an alert, and how urgent it is.

Rules live in config/rules.json so they can be changed without touching
code. That is how real clinical communication systems work too: clinical
staff agree on the rules in workflow sessions, and the implementation
engineer configures them.

Rules are checked in order, and the first match wins. Anything that
matches no rule (a normal lab value, for example) does not go to a badge.
That is on purpose. Sending everything is how alarm fatigue starts.
"""

import json


class Rule:
    def __init__(self, data):
        self.id = data["id"]
        self.name = data["name"]
        self.source = data["source"]                 # LAB, MONITOR or NURSECALL (MSH-3)
        self.match = data["match"]
        self.priority = data["priority"]             # critical, urgent or normal
        self.notify = data["notify"]                 # first role to get the alert
        self.also_notify = data.get("also_notify", [])
        self.escalate = data.get("escalate", [])     # next roles, in order, if nobody accepts
        self.escalate_after = data.get("escalate_after_seconds", 0)

    def matches(self, obs):
        m = self.match
        if "codes" in m and obs.code not in m["codes"]:
            return False
        if "flags" in m and obs.flag not in m["flags"]:
            return False
        if "values" in m and obs.value not in m["values"]:
            return False
        number = obs.numeric_value()
        if "below" in m and (number is None or number >= m["below"]):
            return False
        if "above" in m and (number is None or number <= m["above"]):
            return False
        return True


class RuleSet:
    def __init__(self, rules):
        self.rules = rules

    @classmethod
    def from_json(cls, path):
        with open(path, encoding="utf-8") as f:
            return cls([Rule(r) for r in json.load(f)])

    def evaluate(self, message):
        """Returns (rule, matching observations) for the first rule that fits, or (None, [])."""
        for rule in self.rules:
            if rule.source != message.sending_app:
                continue
            hits = [obs for obs in message.observations if rule.matches(obs)]
            if hits:
                return rule, hits
        return None, []
