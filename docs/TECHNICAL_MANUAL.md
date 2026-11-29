# SegmentLab Technical Manual

**Project:** SegmentLab, a network segmentation validation platform
**Course:** Network and Internet Security (final project)
**Code location:** `engine/` folder of this repository

---

## 1. Purpose

A firewall policy only matters if it actually blocks and allows the traffic it is meant to. SegmentLab checks this automatically. The policy is written once as a table (`policy.csv`). The engine then sends real packets from each network zone, observes what happens, and compares the result with what the policy expects. Each test is marked **PASS**, **FAIL** or **SKIP**, and the totals give a **compliance percentage**. Every run is stored in a database and shown in a web dashboard.

## 2. System overview

```
policy.csv ──► policy.py (load + validate)
                   │
                   ▼
              engine.py ── for each source zone ──► probe from that zone
                   │                                   (Scapy / bash /dev/tcp / nc over SSH)
                   ▼
              runner.py  (result open/closed/filtered ──► PASS / FAIL)
                   │
                   ▼
               db.py  ──►  results/segmentlab.db (SQLite)
                                     │
                                     ▼
                              dashboard.py (Flask web UI, charts, CSV export)
```

`fullrun.py` runs all six zones in order and prepares the Outside and VPN conditions automatically. The dashboard's **Run** button starts `fullrun.py`.

## 3. Network zones and test hosts

| Zone | Test host | Address | How probes are sent |
|---|---|---|---|
| Management | Kali (the machine running the engine) | 10.10.99.10 | Local Scapy probe |
| Student | Seed Observer VM | 10.10.10.10 | Scapy over SSH (`probe_batch.py`) |
| Server | Metasploitable2 VM | 10.10.30.10 | `nc -z` over SSH (`probe_nc.py`) |
| DMZ | dmz-web VM | 172.16.50.10 | bash `/dev/tcp` over SSH |
| Outside | Seed Target VM | 192.168.100.7 | Scapy over SSH |
| VPN | Seed Target VM, through the tunnel | 10.8.0.2 | Scapy over SSH, only while the tunnel is up |

Special case: tests from **Outside** to the **DMZ** go to the firewall's WAN address `192.168.100.6` (a port forward), not to the DMZ address directly (`targets.py`, `OVERRIDES`).

## 4. How a test is executed

1. **Load the policy.** `policy.py` reads `policy.csv` and rejects the file on any error: missing columns, duplicate IDs, unknown zones, protocol other than TCP/UDP, port outside 1 to 65535, or Expected other than `allow`/`deny`.
2. **Check the target.** `targets.is_up()` pings the destination once. If it is down, the test is marked **SKIP**.
3. **Send the probe** from the source zone (section 5).
4. **Classify the answer** as `open`, `closed` or `filtered`.
5. **Decide the verdict** with the rules in section 6.
6. **Save** all results to SQLite as one run.

## 5. Probe methods

### 5.1 TCP SYN probe (`probe.py`)
Sends a TCP SYN with Scapy (2 s timeout, 2 tries).

| Reply | Result | Meaning |
|---|---|---|
| SYN+ACK | `open` | Packet got through and a service answered |
| RST | `closed` | Packet got through, no service listening |
| ICMP error | `filtered` | A firewall rejected it |
| No reply | `filtered` | Packet was dropped |

### 5.2 UDP probe (`probe.py`)
Sends one UDP packet (a real DNS query for port 53).

| Reply | Result |
|---|---|
| UDP reply | `open` |
| ICMP type 3, code 3 (port unreachable) | `closed` (packet got through) |
| Other ICMP | `filtered` |
| Silence | `filtered` (can also be an open but silent service) |

### 5.3 Remote probes
- **`probe_batch.py`** is copied to the Student/Outside/VPN VMs. It reads jobs as JSON on stdin, runs `tcp_probe` for each and prints JSON results. The engine runs it with `sudo python3 ~/probe_batch.py` over SSH.
- **`probe_bash_remote` (in `engine.py`)** is used for the DMZ VM, which has no Scapy. It runs `timeout 3 bash -c "</dev/tcp/IP/PORT"`. Exit code 0 means open, 1 means closed, 124 means filtered.
- **`probe_nc.py`** is used for Metasploitable2. It runs `nc -n -v -z -w 3` remotely. Because that VM runs a 2008 SSH server, old algorithms (`ssh-rsa`, `diffie-hellman-group1-sha1`) are enabled for that one connection.

## 6. Verdict rules (`runner.py`)

| Expected | Service listening | PASS when the probe result is | Otherwise |
|---|---|---|---|
| allow | yes | `open` | FAIL |
| allow | no | `open` or `closed` (packet got through) | FAIL |
| deny | any | `filtered` | FAIL |

When a test is "allow" and the result is `closed`, the engine adds the note *"firewall allows it, but no service is listening"*. This is a PASS for the firewall, since the packet was not blocked.

**Compliance** = PASS / (PASS + FAIL) × 100. SKIP tests are not counted.

## 7. Policy file (`policy.csv`)

Columns: `ID, Source, Destination, Proto, Port, Expected, Group, Service`.

- **Group** is `port_allow_deny`, `dmz_isolation` or `vpn_scope`.
- **Service** is `yes` when a real service listens on the destination port, `no` when none does, and `-` for deny tests.

Summary: **35 tests** (34 TCP, 1 UDP), of which 12 expect `allow` and 23 expect `deny`. By source zone: Student 12, Outside 6, DMZ 5, VPN 5, Management 4, Server 3.

### Test list

| ID | Source | Destination | Proto/Port | Expected | Group | Service listening |
|---|---|---|---|---|---|---|
| T01 | Student | Outside | TCP/80 | allow | port_allow_deny | no |
| T02 | Student | Outside | TCP/22 | deny | port_allow_deny | - |
| T03 | Student | DMZ | TCP/80 | allow | port_allow_deny | yes |
| T04 | Student | DMZ | TCP/22 | deny | port_allow_deny | - |
| T05 | Student | Server | TCP/22 | deny | port_allow_deny | - |
| T06 | Student | Server | TCP/3306 | deny | port_allow_deny | - |
| T07 | Student | Management | TCP/22 | deny | port_allow_deny | - |
| T08 | Outside | DMZ | TCP/80 | allow | port_allow_deny | yes |
| T09 | Outside | DMZ | TCP/22 | deny | port_allow_deny | - |
| T10 | Outside | Server | TCP/22 | deny | port_allow_deny | - |
| T11 | DMZ | Server | TCP/3306 | allow | dmz_isolation | yes |
| T12 | DMZ | Server | TCP/22 | deny | dmz_isolation | - |
| T13 | DMZ | Student | TCP/22 | deny | dmz_isolation | - |
| T14 | DMZ | Management | TCP/22 | deny | dmz_isolation | - |
| T15 | Management | Server | TCP/22 | allow | port_allow_deny | yes |
| T16 | Management | DMZ | TCP/22 | allow | port_allow_deny | yes |
| T17 | Server | Management | TCP/22 | deny | port_allow_deny | - |
| T18 | VPN | Management | TCP/22 | allow | vpn_scope | yes |
| T19 | VPN | Server | TCP/22 | deny | vpn_scope | - |
| T20 | VPN | Student | TCP/22 | deny | vpn_scope | - |
| T21 | Student | Outside | UDP/53 | deny | port_allow_deny | - |
| T22 | Student | Outside | TCP/443 | allow | port_allow_deny | no |
| T23 | Student | DMZ | TCP/443 | allow | port_allow_deny | no |
| T24 | Outside | DMZ | TCP/443 | deny | port_allow_deny | - |
| T25 | Management | Server | TCP/443 | allow | port_allow_deny | no |
| T26 | Management | Student | TCP/22 | allow | port_allow_deny | yes |
| T27 | VPN | Management | TCP/443 | allow | vpn_scope | no |
| T28 | VPN | DMZ | TCP/22 | deny | vpn_scope | - |
| T29 | Server | Student | TCP/22 | deny | port_allow_deny | - |
| T30 | Server | DMZ | TCP/22 | deny | port_allow_deny | - |
| T31 | DMZ | Outside | TCP/80 | deny | dmz_isolation | - |
| T32 | Outside | Management | TCP/22 | deny | port_allow_deny | - |
| T33 | Outside | Student | TCP/22 | deny | port_allow_deny | - |
| T34 | Student | Server | TCP/80 | deny | port_allow_deny | - |
| T35 | Student | Management | TCP/80 | deny | port_allow_deny | - |

## 8. Full run (`fullrun.py`)

1. Runs Management, Student, DMZ and Server directly.
2. **Outside:** stops any tunnel on the Seed Target, then adds routes for the four internal networks via the firewall WAN address `192.168.100.6`. It continues only if all 4 routes are in place.
3. **VPN:** removes those routes, starts OpenVPN on the Seed Target using a config file and an auth file stored on that VM, waits up to 40 s for `tun0` with a `10.8.0.x` address, then routes three networks into `tun0` (the fourth is pushed by the VPN server).
4. **VPN guard (`vpn_guard.py`):** before the VPN tests, checks that `tun0` is up and that all four target IPs really route through it. If not, it stops with a clear error instead of producing misleading results.
5. Stops the tunnel, prints the totals and any FAIL lines, and saves everything as one run labelled `full run`.

If the Outside or VPN setup fails, those tests are saved as **SKIP** with the reason, so the run still completes.

## 9. Database (`db.py`)

SQLite file `results/segmentlab.db`.

**`runs`**: `id`, `started`, `label`
**`results`**: `run_id`, `test_id`, `source`, `destination`, `proto`, `port`, `expected`, `service`, `got`, `verdict`, `note`

Because the engine runs under `sudo`, `db.py` gives file ownership back to the normal user (`SUDO_USER`) so the dashboard can read it.

### Recorded runs

| Run | Date | Label | PASS | FAIL | SKIP |
|---|---|---|---|---|---|
| 1 | 2026-11-19 | Management Student DMZ Server VPN | 26 | 1 | 0 |
| 2 | 2026-11-19 | full run | 26 | 2 | 5 |
| 3 | 2026-11-24 | full run | 31 | 2 | 0 |
| 4 | 2026-11-24 | full run | 33 | 0 | 0 |
| 5 | 2026-11-24 | Student | 12 | 0 | 0 |
| 6 | 2026-11-24 | full run | 35 | 0 | 0 |
| 7 | 2026-11-24 | full run | 35 | 0 | 0 |

Runs 6 and 7 passed all 35 tests (100% compliance). The earlier runs show failures and skips that were found and fixed while building the lab.

## 10. Web dashboard (`dashboard.py`)

A Flask application on port 5000.

| Page | Purpose |
|---|---|
| `/` | Main page: latest run, compliance, charts, **Run** button |
| `/history` | All past runs |
| `/run/<id>` | Details of one run |
| `/export/<id>` | Download that run as CSV (`segmentlab_run_<id>.csv`) |
| `/chart/zones` | Chart of results per zone (PNG, drawn with matplotlib) |
| `/chart/verdicts` | Chart of PASS/FAIL/SKIP counts |
| `/run-now` (POST) | Starts `sudo python3 fullrun.py` in a background thread |
| `/run-status.json` | Live status and output of the current run |

Only one run can be active at a time (a lock returns HTTP 409 if a second is requested). A run is stopped after 240 s.

## 11. Installation and use

Requirements: Python 3, `flask`, `matplotlib`, `scapy` (see `requirements.txt`); `sudo` rights; SSH key access to the lab VMs.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd engine
python3 policy.py policy.csv        # validate the policy
sudo python3 engine.py Student DMZ   # run selected zones
sudo python3 fullrun.py              # run everything
python3 dashboard.py                 # open http://localhost:5000
```

SSH keys used: `~/.ssh/id_segmentlab` (most VMs) and `~/.ssh/id_segmentlab_rsa` (Metasploitable2). The OpenVPN config and `vpn-auth.txt` are expected in the home folder of the `seed` user on the Seed Target VM. None of these are included in the repository.

## 12. Troubleshooting

| Symptom | Likely cause |
|---|---|
| `SKIP (target ... is down)` | The VM is off or unreachable by ping |
| `remote probe failed` | SSH key, host, or `sudo` problem on the remote VM |
| `VPN guard: refusing to run` | Tunnel not up, or a route is not going through `tun0` |
| `NOAUTH` / `NOTUN` in the full run | VPN auth file missing, or OpenVPN did not connect (see `/tmp/ovpn.log` on the Seed Target) |
| Dashboard shows no data | No run has been saved yet; run `fullrun.py` once |
| UDP test shows `filtered` | Silence can also mean an open but silent service |

## 13. Limitations and security notes

- Only one UDP test exists (T21). UDP probes are skipped for the DMZ, Server and other zones that have no UDP probe written.
- A `filtered` result cannot distinguish a firewall DROP from a host that is simply silent.
- The dashboard has **no login** and listens on `0.0.0.0:5000`, and its Run button starts a `sudo` process. Use it only on an isolated lab network.
- Use this tool only on networks you own or are authorised to test.
