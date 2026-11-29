import subprocess

# One test host per zone: the address that is the destination of a test.
TARGETS = {
    "Management": "10.10.99.10",   # Kali
    "Student":    "10.10.10.10",   # Seed Observer
    "Server":     "10.10.30.10",   # Metaspoitable2
    "DMZ":        "172.16.50.10",  # dmz-web
    "Outside":    "192.168.100.7", # Seed Target
    "VPN":        "10.8.0.2",      # Seed Target, only while the tunnel is up
}


def is_up(ip):
    """True if the host answers one ping. Run from Kali (MGMT allows ICMP to any)."""
    r = subprocess.run(["ping", "-c", "1", "-W", "2", ip],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return r.returncode == 0


if __name__ == "__main__":
    for zone, ip in TARGETS.items():
        print("%-11s %-15s %s" % (zone, ip, "UP" if is_up(ip) else "DOWN"))



# Tests from Outside reach the DMZ only through pfSense's WAN address (port forward).
OVERRIDES = {("Outside", "DMZ"): "192.168.100.6"}


def dest_ip(source, dest):
    return OVERRIDES.get((source, dest), TARGETS[dest])
