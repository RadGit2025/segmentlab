import json
import os
import subprocess
import sys

import db
from policy import load_policy
from targets import TARGETS, is_up, dest_ip
from probe import run_probe
from runner import verdict
from probe_nc import probe_nc_remote
from vpn_guard import check_vpn_tunnel

# With sudo, "~" would mean /root, so look up the real user's home folder.
HOME = os.path.expanduser("~" + os.environ.get("SUDO_USER", ""))
KEY = os.path.join(HOME, ".ssh", "id_segmentlab")

# Zones probed with Scapy on another VM (probe.py and probe_batch.py are copied there).
REMOTE_SCAPY = {"Student": "seed@10.10.10.10",
                "Outside": "seed@192.168.100.7",
                "VPN": "seed@192.168.100.7"}
# Zones probed with bash /dev/tcp (the VM has no Scapy).
REMOTE_BASH = {"DMZ": "nodi@172.16.50.10"}

SSH_OPTS = ["-i", KEY, "-o", "BatchMode=yes", "-o", "LogLevel=ERROR",
            "-o", "StrictHostKeyChecking=accept-new"]


def probe_scapy_remote(host, jobs):
    cmd = ["ssh"] + SSH_OPTS + [host, "sudo python3 ~/probe_batch.py"]
    r = subprocess.run(cmd, input=json.dumps(jobs), capture_output=True,
                       text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("remote probe failed: " + r.stderr.strip())
    return {x["id"]: x["result"] for x in json.loads(r.stdout)}


def probe_bash_remote(host, jobs):
    """timeout 3 bash /dev/tcp: exit 0 = open, 1 = closed, 124 = filtered."""
    script = "\n".join(
        'timeout 3 bash -c "</dev/tcp/%s/%d" </dev/null 2>/dev/null; echo "%s $?"'
        % (j["ip"], j["port"], j["id"]) for j in jobs)
    cmd = ["ssh"] + SSH_OPTS + [host, "bash -s"]
    r = subprocess.run(cmd, input=script + "\n", capture_output=True,
                       text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("remote probe failed: " + r.stderr.strip())
    names = {"0": "open", "1": "closed", "124": "filtered"}
    out = {}
    for line in r.stdout.split("\n"):
        parts = line.split()
        if len(parts) == 2:
            out[parts[0]] = names.get(parts[1], "filtered")
    return out


def probe_from(source, jobs):
    if source in REMOTE_SCAPY:
        return probe_scapy_remote(REMOTE_SCAPY[source], jobs)
    if source in REMOTE_BASH:
        return probe_bash_remote(REMOTE_BASH[source], jobs)
    if source == "Server":
        return probe_nc_remote("msfadmin@10.10.30.10", jobs)
    if source == "Management":
        return {j["id"]: run_probe(j["ip"], j["port"], j.get("proto", "TCP"))
                for j in jobs}
    raise ValueError("no probe runner for source zone %s" % source)


def run_source(source, policy_file="policy.csv"):
    """Run every test of one source zone. Prints each line, returns result rows."""
    tests = [t for t in load_policy(policy_file) if t["Source"] == source]
    if source == "VPN":
        check_vpn_tunnel(SSH_OPTS)
    skip, jobs = {}, []
    for t in tests:
        ip = dest_ip(t["Source"], t["Destination"])
        if t["Proto"] == "UDP" and source not in REMOTE_SCAPY and source != "Management":
            skip[t["ID"]] = "SKIP (UDP probe not written yet)"
        elif not is_up(ip):
            skip[t["ID"]] = "SKIP (target %s is down)" % ip
        else:
            jobs.append({"id": t["ID"], "ip": ip, "port": t["Port"], "proto": t["Proto"]})
    results = probe_from(source, jobs) if jobs else {}

    rows, counts = [], {"PASS": 0, "FAIL": 0, "SKIP": 0}
    for t in tests:
        label = "%-4s %-10s -> %-10s %s/%-5d expect %-5s" % (
            t["ID"], t["Source"], t["Destination"], t["Proto"], t["Port"], t["Expected"])
        row = {"id": t["ID"], "source": t["Source"], "destination": t["Destination"],
               "proto": t["Proto"], "port": t["Port"], "expected": t["Expected"],
               "service": t.get("Service", "-")}
        if t["ID"] in skip:
            print(label, skip[t["ID"]])
            row.update(got="-", verdict="SKIP", note=skip[t["ID"]])
            counts["SKIP"] += 1
        else:
            res = results[t["ID"]]
            v = verdict(t["Expected"], res, t.get("Service", "no"))
            note = ""
            if t["Expected"] == "allow" and res == "closed" and t.get("Service") != "yes":
                note = "firewall allows it, but no service is listening"
            print(label, "got %-8s %s%s" % (res, v, "  [note: %s]" % note if note else ""))
            row.update(got=res, verdict=v, note=note)
            counts[v] += 1
        rows.append(row)
    print("\n%s: %d PASS, %d FAIL, %d SKIP\n" % (
        source, counts["PASS"], counts["FAIL"], counts["SKIP"]))
    return rows


if __name__ == "__main__":
    zones = sys.argv[1:]
    if not zones:
        sys.exit("usage: sudo python3 engine.py ZONE [ZONE ...]")
    rows = []
    for z in zones:
        rows += run_source(z)
    p = sum(r["verdict"] == "PASS" for r in rows)
    f = sum(r["verdict"] == "FAIL" for r in rows)
    s = sum(r["verdict"] == "SKIP" for r in rows)
    rate = 100.0 * p / (p + f) if (p + f) else 0.0
    print("TOTAL: %d PASS, %d FAIL, %d SKIP. Compliance %.1f%% (%d of %d run)"
          % (p, f, s, rate, p, p + f))
    run_id = db.save_run(rows, label=" ".join(zones))
    print("Saved as run %d in %s" % (run_id, db.DB_PATH))
