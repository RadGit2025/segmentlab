import subprocess
import sys

import db
from engine import run_source, SSH_OPTS
from policy import load_policy

SEED = "seed@192.168.100.7"
OVPN = "~/fw-UDP4-1194-vpnuser-config.ovpn"
AUTH = "~/vpn-auth.txt"
NETS = ["10.10.10.0/24", "10.10.30.0/24", "10.10.99.0/24", "172.16.50.0/24"]
TUN_NETS = ["10.10.30.0/24", "10.10.10.0/24", "172.16.50.0/24"]  # 10.10.99.0/24 is pushed

DEL_ROUTES = "for n in %s; do sudo ip route del $n 2>/dev/null; done" % " ".join(NETS)


def seed(cmd, timeout=120):
    r = subprocess.run(["ssh"] + SSH_OPTS + [SEED, cmd],
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def stop_tunnel():
    seed("sudo pkill openvpn; sleep 2; " + DEL_ROUTES + "; true")


def prepare_outside():
    """Tunnel off, four routes via the firewall's WAN address."""
    stop_tunnel()
    rc, out = seed("for n in %s; do sudo ip route replace $n via 192.168.100.6; done; "
                   "ip route | grep -c 'via 192.168.100.6'" % " ".join(NETS))
    return rc == 0 and out.split("\n")[-1] == "4", out


def prepare_vpn():
    """Remove the WAN routes, start the tunnel, route three zones into tun0."""
    stop_tunnel()
    script = (
        "test -f %s || { echo NOAUTH: %s is missing; exit 1; }; "
        "sudo openvpn --config %s --auth-user-pass %s --daemon "
        "--log /tmp/ovpn.log --writepid /tmp/ovpn.pid; "
        "for i in $(seq 1 40); do ip -4 -br a show tun0 2>/dev/null | grep -q 10.8.0. && break; sleep 1; done; "
        "ip -4 -br a show tun0 2>/dev/null | grep -q 10.8.0. "
        "|| { echo NOTUN; sudo tail -5 /tmp/ovpn.log; exit 1; }; "
        "for n in %s; do sudo ip route replace $n dev tun0; done; echo TUNNEL-OK"
        % (AUTH, AUTH, OVPN, AUTH, " ".join(TUN_NETS)))
    rc, out = seed(script, timeout=150)
    return rc == 0 and out.endswith("TUNNEL-OK"), out


def skip_rows(zone, reason):
    rows = []
    for t in load_policy("policy.csv"):
        if t["Source"] == zone:
            rows.append({"id": t["ID"], "source": t["Source"],
                         "destination": t["Destination"], "proto": t["Proto"],
                         "port": t["Port"], "expected": t["Expected"],
                         "service": t.get("Service", "-"),
                         "got": "-", "verdict": "SKIP", "note": reason})
    print("%s: %d tests SKIPPED (%s)\n" % (zone, len(rows), reason))
    return rows


if __name__ == "__main__":
    rows = []
    for z in ["Management", "Student", "DMZ", "Server"]:
        rows += run_source(z)

    print("== Seed Target: tunnel off, routes via 192.168.100.6 ==")
    ok, out = prepare_outside()
    rows += run_source("Outside") if ok else skip_rows("Outside", "Seed Target routes: " + out)

    print("== Seed Target: starting the VPN tunnel ==")
    ok, out = prepare_vpn()
    if ok:
        print("tunnel is up\n")
        rows += run_source("VPN")
    else:
        print(out + "\n")
        rows += skip_rows("VPN", "tunnel did not come up")
    stop_tunnel()

    p = sum(r["verdict"] == "PASS" for r in rows)
    f = sum(r["verdict"] == "FAIL" for r in rows)
    s = sum(r["verdict"] == "SKIP" for r in rows)
    rate = 100.0 * p / (p + f) if (p + f) else 0.0
    print("TOTAL: %d PASS, %d FAIL, %d SKIP. Compliance %.1f%% (%d of %d run)"
          % (p, f, s, rate, p, p + f))
    for r in rows:
        if r["verdict"] == "FAIL":
            print("  FAIL %s %s -> %s %s/%d expected %s, got %s"
                  % (r["id"], r["source"], r["destination"], r["proto"],
                     r["port"], r["expected"], r["got"]))
    print("Saved as run %d in %s" % (db.save_run(rows, label="full run"), db.DB_PATH))
