# SegmentLab Engine

A network segmentation validation tool. It reads a firewall policy from a CSV file, probes every rule from the correct network zone, compares the result with what the policy expects, and shows PASS / FAIL / SKIP verdicts and a compliance score in a Flask web dashboard.

Built as the final project for **Network and Internet Security**, tested against a pfSense + VLAN lab.

## How it works

1. `policy.csv` lists the tests: source zone, destination zone, protocol, port, and whether traffic should be `allow` or `deny`.
2. `engine.py` sends probes from each source zone (Scapy SYN/UDP probes, bash `/dev/tcp`, or `nc` over SSH).
3. `runner.py` turns each result (`open` / `closed` / `filtered`) into a PASS or FAIL.
4. `db.py` saves every run to SQLite (`results/segmentlab.db`).
5. `dashboard.py` shows runs, charts, history and CSV export.

## Repository layout

```
LICENSE
README.md
requirements.txt
demo/      sample results database (segmentlab-demo.db)
docs/      documentation, diagrams/ and images/ (screenshots)
engine/    all source code, policy.csv and results/
```

## Files (inside engine/)

| File | Purpose |
|---|---|
| `policy.csv` | The 35 test cases (zones, ports, expected result) |
| `policy.py` | Loads and validates the policy CSV |
| `targets.py` | Zone-to-IP map and host-up check |
| `probe.py` | Scapy TCP/UDP probes |
| `probe_batch.py` | Batch probe, copied to remote VMs |
| `probe_nc.py` | `nc`-based probe for the Metasploitable VM |
| `runner.py` | Verdict logic (PASS/FAIL) |
| `engine.py` | Runs all tests for one or more zones |
| `vpn_guard.py` | Refuses to run VPN tests unless the tunnel is up |
| `fullrun.py` | Runs every zone, including Outside and VPN setup |
| `db.py` | SQLite storage |
| `dashboard.py` | Flask web dashboard |

## Lab zones

| Zone | Host | IP |
|---|---|---|
| Management | Kali | 10.10.99.10 |
| Student | Seed Observer | 10.10.10.10 |
| Server | Metasploitable2 | 10.10.30.10 |
| DMZ | dmz-web | 172.16.50.10 |
| Outside | Seed Target | 192.168.100.7 |
| VPN | Seed Target (tunnel) | 10.8.0.2 |

These are private lab addresses. Change them in `targets.py` and `engine.py` for your own setup.

## Setup

```bash
git clone https://github.com/<your-username>/segmentlab.git
cd segmentlab
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd engine
```

Check the policy file:

```bash
python3 policy.py policy.csv
```

## Usage

Run specific zones (needs root for raw packets):

```bash
sudo python3 engine.py Management Student
```

Run everything:

```bash
sudo python3 fullrun.py
```

Start the dashboard:

```bash
python3 dashboard.py
# open http://localhost:5000
```

## Requirements for a full run

- SSH key access to the lab VMs (`~/.ssh/id_segmentlab`, `~/.ssh/id_segmentlab_rsa`), not included in this repo.
- For VPN tests: an OpenVPN config and `vpn-auth.txt` on the Seed Target VM, not included.
- `sudo` rights for the user running the engine.

## Security notes

- The dashboard has **no login** and listens on `0.0.0.0:5000`. Run it only on an isolated lab network.
- It can start a full test run (with `sudo`) from the web page, so do not expose it to the internet.
- Use this tool only on networks you own or are authorised to test.
