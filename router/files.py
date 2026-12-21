"""Reads the input files and writes the output files."""

import csv
import os
from collections import Counter
from datetime import datetime
from statistics import median

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def read_feed(path):
    """Split a .hl7 file into messages. Blank lines separate messages, # lines are notes."""
    messages, current = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if line.startswith("#"):
                continue
            if not line.strip():
                if current:
                    messages.append("\r".join(current))
                    current = []
                continue
            current.append(line)
    if current:
        messages.append("\r".join(current))
    return messages


def read_responses(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["time"] = datetime.strptime(row["time"], TIME_FORMAT)
    return rows


def _write_csv(path, rows, columns):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            out = dict(row)
            if isinstance(out.get("time"), datetime):
                out["time"] = out["time"].strftime(TIME_FORMAT)
            writer.writerow({c: out.get(c, "") for c in columns})


def summarize(result):
    log = result.alert_log
    alerts = result.alerts.values()
    accepted = [r for r in log if r["event"] == "ACCEPTED"]
    seconds = [int(r["detail"].split()[1]) for r in accepted]
    by_priority = Counter(a.rule.priority for a in alerts)
    escalations = sum(1 for r in log if r["event"].startswith("ESCALATED"))
    no_response = sum(1 for r in log if r["event"] == "NO RESPONSE")
    exception_types = Counter(e["type"] for e in result.exceptions)

    lines = [
        "Run summary",
        "",
        f"Messages received          {result.messages_in}",
        f"  Rejected (AE)            {result.rejected}",
        f"  Duplicates ignored       {result.duplicates}",
        f"  Census updates (ADT)     {len(result.census_log)}",
        f"  Results with no alert    {len(result.filtered)}",
        f"Alerts sent                {len(result.alerts)}",
    ]
    for p in ("critical", "urgent", "normal"):
        lines.append(f"  {p:<24} {by_priority.get(p, 0)}")
    lines += [
        f"Escalations                {escalations}",
        f"Alerts accepted            {len(accepted)}",
        f"  Median time to accept    {int(median(seconds)) if seconds else 0} seconds",
        f"Alerts with no response    {no_response}",
        f"Exceptions for review      {len(result.exceptions)}",
    ]
    for kind, count in sorted(exception_types.items()):
        lines.append(f"  {kind:<24} {count}")
    return "\n".join(lines) + "\n"


def write_outputs(result, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    _write_csv(os.path.join(out_dir, "alert_log.csv"), result.alert_log,
               ["time", "alert_id", "message_id", "rule", "priority", "location",
                "role", "name", "badge", "event", "detail"])
    _write_csv(os.path.join(out_dir, "exceptions.csv"), result.exceptions,
               ["time", "message_id", "type", "detail"])
    _write_csv(os.path.join(out_dir, "census_log.csv"), result.census_log,
               ["time", "message_id", "mrn", "event", "note"])
    _write_csv(os.path.join(out_dir, "no_alert_results.csv"), result.filtered,
               ["time", "message_id", "source", "results"])
    with open(os.path.join(out_dir, "acks.hl7"), "w", encoding="utf-8") as f:
        for ack in result.acks:
            f.write(ack.replace("\r", "\n") + "\n\n")
    summary = summarize(result)
    with open(os.path.join(out_dir, "summary.txt"), "w", encoding="utf-8") as f:
        f.write(summary)
    return summary
