"""Plays back the sample feed and writes everything that happened to output/.

    python run.py
"""

import os

from router.census import Census
from router.engine import AlertRouter
from router.files import read_feed, read_responses, write_outputs
from router.rules import RuleSet
from router.staffing import Staffing

HERE = os.path.dirname(os.path.abspath(__file__))


def build_router():
    rules = RuleSet.from_json(os.path.join(HERE, "config", "rules.json"))
    staffing = Staffing.from_csv(os.path.join(HERE, "config", "staff_assignments.csv"))
    return AlertRouter(rules, staffing, Census())


def main():
    messages = read_feed(os.path.join(HERE, "data", "inbound_feed.hl7"))
    responses = read_responses(os.path.join(HERE, "data", "badge_responses.csv"))
    result = build_router().run(messages, responses)
    print(write_outputs(result, os.path.join(HERE, "output")))
    print("Details are in the output folder.")


if __name__ == "__main__":
    main()
