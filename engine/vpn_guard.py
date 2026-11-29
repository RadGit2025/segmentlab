import subprocess

# Destinations that must be reached through the tunnel during the VPN tests.
NEED = {"10.10.99.10": "Management", "10.10.30.10": "Server",
        "10.10.10.10": "Student", "172.16.50.10": "DMZ"}


def check_vpn_tunnel(ssh_opts, host="seed@192.168.100.7"):
    """Stop with a clear message unless tun0 is up and every target routes through it."""
    cmd = "ip -4 -br a show tun0; " + "; ".join("ip route get %s" % ip for ip in NEED)
    r = subprocess.run(["ssh"] + ssh_opts + [host, cmd],
                       capture_output=True, text=True, timeout=30)
    lines = r.stdout.strip().split("\n")
    problems = []
    if not lines[0].startswith("tun0") or "10.8.0." not in lines[0]:
        problems.append("tun0 is not up with a 10.8.0.x address")
    for ip, zone in NEED.items():
        line = next((l for l in lines if l.startswith(ip + " ")), "")
        if " dev tun0" not in line:
            problems.append("%s (%s) is not routed through tun0: %s"
                            % (ip, zone, line or "no route output"))
    if problems:
        raise SystemExit("VPN guard: refusing to run.\n  " + "\n  ".join(problems))
    print("VPN guard: tunnel is up and all four zones route through tun0.\n")
