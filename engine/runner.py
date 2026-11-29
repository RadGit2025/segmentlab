import sys
from policy import load_policy
from targets import TARGETS, is_up
from probe import tcp_probe


def verdict(expected, result, service="no"):
    """allow: packet must get through. deny: packet must be dropped."""
    if expected == "allow" and service == "yes":
        return "PASS" if result == "open" else "FAIL"
    if expected == "allow":
        return "PASS" if result in ("open", "closed") else "FAIL"
    return "PASS" if result == "filtered" else "FAIL"


def run_local(source, policy_file="policy.csv"):
    tests = [t for t in load_policy(policy_file) if t["Source"] == source]
    counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for t in tests:
        ip = TARGETS[t["Destination"]]
        label = "%-4s %-10s -> %-10s %s/%-5d expect %-5s" % (
            t["ID"], t["Source"], t["Destination"], t["Proto"], t["Port"], t["Expected"])
        if t["Proto"] != "TCP":
            print(label, "SKIP (UDP probe not written yet)")
            counts["SKIP"] += 1
            continue
        if not is_up(ip):
            print(label, "SKIP (target %s is down)" % ip)
            counts["SKIP"] += 1
            continue
        result = tcp_probe(ip, t["Port"])
        v = verdict(t["Expected"], result)
        note = ""
        if t["Expected"] == "allow" and result == "closed":
            note = "  [note: firewall allows it, but no service is listening]"
        print(label, "got %-8s %s%s" % (result, v, note))
        counts[v] += 1
    print("\n%s: %d PASS, %d FAIL, %d SKIP" % (
        source, counts["PASS"], counts["FAIL"], counts["SKIP"]))


if __name__ == "__main__":
    run_local(sys.argv[1])
