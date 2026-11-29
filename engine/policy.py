import csv
import sys
from collections import Counter

REQUIRED = ["ID", "Source", "Destination", "Proto", "Port", "Expected", "Group"]
ZONES = {"Student", "Server", "Management", "DMZ", "Outside", "VPN"}


def load_policy(path):
    """Read the policy CSV, validate every row, return a list of test dicts."""
    tests, seen = [], set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("missing columns: %s" % missing)
        for line, row in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in row.items()}
            where = "line %d (%s)" % (line, row["ID"])
            if row["ID"] in seen:
                raise ValueError("%s: duplicate ID" % where)
            seen.add(row["ID"])
            for col in ("Source", "Destination"):
                if row[col] not in ZONES:
                    raise ValueError("%s: unknown zone %r" % (where, row[col]))
            if row["Proto"] not in ("TCP", "UDP"):
                raise ValueError("%s: Proto must be TCP or UDP" % where)
            if not row["Port"].isdigit() or not 1 <= int(row["Port"]) <= 65535:
                raise ValueError("%s: bad port %r" % (where, row["Port"]))
            if row["Expected"] not in ("allow", "deny"):
                raise ValueError("%s: Expected must be allow or deny" % where)
            row["Port"] = int(row["Port"])
            tests.append(row)
    return tests


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "policy.csv"
    tests = load_policy(path)
    print("%d tests loaded from %s" % (len(tests), path))
    print("expected:", dict(Counter(t["Expected"] for t in tests)))
    print("groups:  ", dict(Counter(t["Group"] for t in tests)))
    for t in tests:
        print("%-4s %-10s -> %-10s %s/%-5d %s" % (
            t["ID"], t["Source"], t["Destination"], t["Proto"], t["Port"], t["Expected"]))

