
import csv
import io
import sqlite3
import subprocess
import threading
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from flask import (
    Flask, Response, abort, jsonify,
    redirect, render_template_string, url_for
)

import db


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__)

RUN_STATE = {
    "running": False,
    "output": "",
    "success": None
}

RUN_LOCK = threading.Lock()


# --------------------------------------------------
# DATABASE HELPERS
# --------------------------------------------------

def q(sql, args=()):
    """Execute a database query and return all rows."""
    conn = sqlite3.connect(db.DB_PATH)
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute(sql, args).fetchall()
        return rows
    finally:
        conn.close()


def get_run(run_id):
    rows = q(
        "SELECT id, started, label FROM runs WHERE id = ?",
        (run_id,)
    )
    return rows[0] if rows else None


def get_summary(run_id):
    rows = q("""
        SELECT
            UPPER(verdict) AS verdict,
            COUNT(*) AS total
        FROM results
        WHERE run_id = ?
        GROUP BY UPPER(verdict)
    """, (run_id,))

    summary = {
        "PASS": 0,
        "FAIL": 0,
        "SKIP": 0
    }

    for row in rows:
        if row["verdict"] in summary:
            summary[row["verdict"]] = row["total"]

    total = sum(summary.values())
    completed = summary["PASS"] + summary["FAIL"]

    compliance = (
        round(summary["PASS"] / completed * 100, 1)
        if completed else 0
    )

    return {
        **summary,
        "total": total,
        "compliance": compliance
    }


# --------------------------------------------------
# TEST EXECUTION
# --------------------------------------------------

def do_run():
    global RUN_STATE

    with RUN_LOCK:
        RUN_STATE["running"] = True
        RUN_STATE["output"] = "Starting SegmentLab tests..."
        RUN_STATE["success"] = None

    try:
        result = subprocess.run(
            ["sudo", "python3", "fullrun.py"],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=240
        )

        output = (result.stdout or "") + "\n" + (result.stderr or "")

        with RUN_LOCK:
            RUN_STATE["output"] = output[-12000:]
            RUN_STATE["success"] = result.returncode == 0

    except subprocess.TimeoutExpired:
        with RUN_LOCK:
            RUN_STATE["output"] = "Test execution timed out after 240 seconds."
            RUN_STATE["success"] = False

    except Exception as exc:
        with RUN_LOCK:
            RUN_STATE["output"] = str(exc)
            RUN_STATE["success"] = False

    finally:
        with RUN_LOCK:
            RUN_STATE["running"] = False


# --------------------------------------------------
# SHARED HTML DESIGN
# --------------------------------------------------

BASE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{{ page_title }} | SegmentLab</title>

<style>
:root {
    --bg: #080f1c;
    --panel: #111c2d;
    --panel2: #16243a;
    --border: #26364d;
    --text: #e8eef8;
    --muted: #91a2b9;
    --blue: #4b91ff;
    --cyan: #38c9d9;
    --green: #29c58b;
    --red: #ff6577;
    --yellow: #f2bd58;
}

* { box-sizing: border-box; }

body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: Inter, "Segoe UI", Arial, sans-serif;
}

a {
    color: var(--blue);
    text-decoration: none;
}

a:hover { color: var(--cyan); }

.navbar {
    background: #0d1727;
    border-bottom: 1px solid var(--border);
    padding: 17px 5%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 20px;
    flex-wrap: wrap;
}

.brand {
    font-size: 21px;
    font-weight: 800;
    letter-spacing: 1px;
}

.brand span { color: var(--cyan); }

.nav-links {
    display: flex;
    gap: 22px;
    flex-wrap: wrap;
}

.nav-links a {
    color: var(--muted);
    font-size: 14px;
}

.nav-links a.active,
.nav-links a:hover { color: white; }

.container {
    width: 92%;
    max-width: 1450px;
    margin: 32px auto;
}

.header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 15px;
    margin-bottom: 25px;
}

h1 {
    font-size: 27px;
    margin: 0 0 7px;
}

h2 {
    font-size: 18px;
    margin: 0 0 18px;
}

.subtitle {
    color: var(--muted);
    font-size: 14px;
}

.grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 17px;
    margin-bottom: 22px;
}

.card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 13px;
    padding: 21px;
    min-width: 0;
}

.metric-label {
    color: var(--muted);
    font-size: 13px;
    margin-bottom: 13px;
}

.metric-value {
    font-size: 30px;
    font-weight: 800;
}

.metric-note {
    color: var(--muted);
    font-size: 12px;
    margin-top: 8px;
}

.green { color: var(--green); }
.red { color: var(--red); }
.yellow { color: var(--yellow); }
.blue { color: var(--blue); }
.cyan { color: var(--cyan); }

.two-column {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
    margin-bottom: 22px;
}

.chart {
    width: 100%;
    display: block;
    border-radius: 8px;
    background: #111c2d;
}

.button {
    display: inline-block;
    border: 0;
    border-radius: 8px;
    padding: 11px 17px;
    background: var(--blue);
    color: white;
    font-size: 13px;
    font-weight: 700;
    cursor: pointer;
}

.button:hover {
    background: #3478df;
    color: white;
}

.button.secondary {
    background: var(--panel2);
    border: 1px solid var(--border);
}

.button:disabled {
    opacity: .5;
    cursor: not-allowed;
}

.table-wrap { overflow-x: auto; }

table {
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
}

th, td {
    padding: 13px 12px;
    border-bottom: 1px solid var(--border);
    text-align: left;
    white-space: nowrap;
}

th {
    color: var(--muted);
    font-weight: 600;
}

tr:last-child td { border-bottom: 0; }

.badge {
    display: inline-block;
    padding: 5px 9px;
    border-radius: 20px;
    font-size: 11px;
    font-weight: 800;
}

.badge.pass {
    color: var(--green);
    background: #153a35;
}

.badge.fail {
    color: var(--red);
    background: #40232d;
}

.badge.skip {
    color: var(--yellow);
    background: #3e3523;
}

.badge.neutral {
    color: var(--cyan);
    background: #173644;
}

.empty {
    color: var(--muted);
    padding: 25px 0;
    text-align: center;
}

.progress {
    height: 9px;
    background: #26364d;
    border-radius: 20px;
    overflow: hidden;
    margin-top: 12px;
}

.progress > div {
    height: 100%;
    background: var(--green);
}

.run-output {
    background: #060b13;
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 15px;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
    max-height: 350px;
    overflow-y: auto;
    color: #b9d4e9;
    font: 12px/1.6 monospace;
}

.footer {
    text-align: center;
    color: var(--muted);
    font-size: 12px;
    padding: 30px 10px;
}

@media (max-width: 900px) {
    .grid { grid-template-columns: repeat(2, 1fr); }
    .two-column { grid-template-columns: 1fr; }
}

@media (max-width: 520px) {
    .grid { grid-template-columns: 1fr 1fr; gap: 10px; }
    .card { padding: 15px; }
    .metric-value { font-size: 24px; }
    h1 { font-size: 22px; }
    .container { width: 94%; margin-top: 23px; }
}
</style>
</head>

<body>

<nav class="navbar">
    <div class="brand">SEGMENT<span>LAB</span></div>

    <div class="nav-links">
        <a href="{{ url_for('home') }}"
           class="{{ 'active' if active == 'dashboard' else '' }}">Dashboard</a>

        <a href="{{ url_for('history') }}"
           class="{{ 'active' if active == 'history' else '' }}">Run History</a>
    </div>
</nav>

<main class="container">
{% block content %}{% endblock %}
</main>

<footer class="footer">
    SEGMENTLAB · NETWORK SEGMENTATION VALIDATION PLATFORM
</footer>

</body>
</html>
"""

def render_page(body, **context):
    template = BASE.replace(
        "{% block content %}{% endblock %}",
        body
    )
    return render_template_string(template, **context)

# --------------------------------------------------
# DASHBOARD HOME
# --------------------------------------------------

@app.route("/")
def home():

    latest_rows = q("""
        SELECT id, started, label
        FROM runs
        ORDER BY id DESC
        LIMIT 1
    """)

    latest = latest_rows[0] if latest_rows else None

    summary = {
        "PASS": 0,
        "FAIL": 0,
        "SKIP": 0,
        "total": 0,
        "compliance": 0
    }

    zone_rows = []
    recent_runs = []

    if latest:
        summary = get_summary(latest["id"])

        zone_rows = q("""
            SELECT source, COUNT(*) AS total
            FROM results
            WHERE run_id = ?
            GROUP BY source
            ORDER BY total DESC
        """, (latest["id"],))

    recent_runs = q("""
        SELECT
            r.id,
            r.started,
            r.label,
            COUNT(res.run_id) AS total,
            SUM(CASE WHEN UPPER(res.verdict) = 'PASS' THEN 1 ELSE 0 END) AS passed,
            SUM(CASE WHEN UPPER(res.verdict) = 'FAIL' THEN 1 ELSE 0 END) AS failed,
            SUM(CASE WHEN UPPER(res.verdict) = 'SKIP' THEN 1 ELSE 0 END) AS skipped
        FROM runs r
        LEFT JOIN results res ON r.id = res.run_id
        GROUP BY r.id
        ORDER BY r.id DESC
        LIMIT 6
    """)

    body = """
{% block content %}

<div class="header">
    <div>
        <h1>Security Dashboard</h1>
        <div class="subtitle">
            Network segmentation monitoring and policy validation
        </div>
    </div>

    <div>
        <button class="button" id="runButton" onclick="startRun()">
            ▶ Run All Tests
        </button>
    </div>
</div>

<div class="grid">
    <div class="card">
        <div class="metric-label">Total Tests</div>
        <div class="metric-value blue">{{ summary.total }}</div>
        <div class="metric-note">Latest run</div>
    </div>

    <div class="card">
        <div class="metric-label">Passed Tests</div>
        <div class="metric-value green">{{ summary.PASS }}</div>
        <div class="metric-note">Expected behavior confirmed</div>
    </div>

    <div class="card">
        <div class="metric-label">Failed Tests</div>
        <div class="metric-value red">{{ summary.FAIL }}</div>
        <div class="metric-note">Policy violations detected</div>
    </div>

    <div class="card">
        <div class="metric-label">Compliance</div>
        <div class="metric-value cyan">{{ summary.compliance }}%</div>
        <div class="metric-note">PASS / (PASS + FAIL); SKIP excluded</div>
    </div>
</div>

<div class="two-column">

    <section class="card">
        <h2>Tests by Source Zone</h2>
        {% if latest %}
            <img class="chart"
                 src="{{ url_for('zone_chart') }}?run_id={{ latest.id }}"
                 alt="Tests by source zone chart">
        {% else %}
            <div class="empty">No test data available yet.</div>
        {% endif %}
    </section>

    <section class="card">
        <h2>Verdict Distribution</h2>
        {% if latest %}
            <img class="chart"
                 src="{{ url_for('verdict_chart') }}?run_id={{ latest.id }}"
                 alt="Test verdict distribution chart">
        {% else %}
            <div class="empty">No test data available yet.</div>
        {% endif %}
    </section>

</div>

<section class="card" style="margin-bottom:22px;">
    <h2>Latest Run Overview</h2>

    {% if latest %}
        <div class="subtitle">
            Run #{{ latest.id }} · {{ latest.started }}
            {% if latest.label %} · {{ latest.label }}{% endif %}
        </div>

        <div class="progress">
            <div style="width:{{ summary.compliance }}%;"></div>
        </div>

        <div class="subtitle" style="margin-top:12px;">
            {{ summary.PASS }} passed ·
            {{ summary.FAIL }} failed ·
            {{ summary.SKIP }} skipped
        </div>

        <div style="margin-top:18px;">
            <a class="button secondary"
               href="{{ url_for('run_detail', run_id=latest.id) }}">
                View Full Report
            </a>

            <a class="button secondary"
               href="{{ url_for('export', run_id=latest.id) }}">
                Export CSV
            </a>
        </div>
    {% else %}
        <div class="empty">No runs found. Start your first test run.</div>
    {% endif %}
</section>

<section class="card">
    <div class="header">
        <h2>Recent Test Runs</h2>
        <a href="{{ url_for('history') }}">View all history →</a>
    </div>

    {% if recent_runs %}
    <div class="table-wrap">
        <table>
            <thead>
                <tr>
                    <th>Run</th>
                    <th>Date</th>
                    <th>Total</th>
                    <th>PASS</th>
                    <th>FAIL</th>
                    <th>SKIP</th>
                    <th>Report</th>
                </tr>
            </thead>

            <tbody>
            {% for run in recent_runs %}
                <tr>
                    <td>#{{ run.id }}</td>
                    <td>{{ run.started }}</td>
                    <td>{{ run.total or 0 }}</td>
                    <td class="green">{{ run.passed or 0 }}</td>
                    <td class="red">{{ run.failed or 0 }}</td>
                    <td class="yellow">{{ run.skipped or 0 }}</td>
                    <td>
                        <a href="{{ url_for('run_detail', run_id=run.id) }}">
                            Open
                        </a>
                    </td>
                </tr>
            {% endfor %}
            </tbody>
        </table>
    </div>
    {% else %}
        <div class="empty">No run history available.</div>
    {% endif %}
</section>

<section class="card" id="executionPanel" style="margin-top:22px; display:none;">
    <h2>Test Execution Status</h2>
    <div id="executionStatus" class="subtitle">Waiting...</div>
    <pre id="executionOutput" class="run-output"></pre>
</section>

<script>
let pollTimer = null;

async function startRun() {
    const button = document.getElementById("runButton");
    const panel = document.getElementById("executionPanel");
    const status = document.getElementById("executionStatus");

    button.disabled = true;
    button.textContent = "Running...";
    panel.style.display = "block";
    status.textContent = "Starting test execution...";

    try {
        const response = await fetch("{{ url_for('run_now') }}", {
            method: "POST"
        });

        const data = await response.json();

        if (!response.ok) {
            status.textContent = data.message || "Could not start tests.";
            button.disabled = false;
            button.textContent = "▶ Run All Tests";
            return;
        }

        if (pollTimer) clearInterval(pollTimer);
        pollTimer = setInterval(checkRunStatus, 1500);
        checkRunStatus();

    } catch (error) {
        status.textContent = "Connection error: " + error;
        button.disabled = false;
        button.textContent = "▶ Run All Tests";
    }
}

async function checkRunStatus() {
    try {
        const response = await fetch("{{ url_for('run_status_json') }}");
        const data = await response.json();

        document.getElementById("executionStatus").textContent =
            data.running ? "Tests are currently running..." :
            data.success === true ? "Execution completed successfully." :
            data.success === false ? "Execution finished with an error." :
            "Ready.";

        document.getElementById("executionOutput").textContent =
            data.output || "";

        if (!data.running) {
            clearInterval(pollTimer);
            document.getElementById("runButton").disabled = false;
            document.getElementById("runButton").textContent = "▶ Run All Tests";

            if (data.success === true) {
                setTimeout(() => location.reload(), 1200);
            }
        }
    } catch (error) {
        document.getElementById("executionStatus").textContent =
            "Unable to retrieve execution status.";
    }
}
</script>

{% endblock %}
"""

    return render_page(
        body,
        page_title="Dashboard",
        active="dashboard",
        latest=latest,
        summary=summary,
        zone_rows=zone_rows,
        recent_runs=recent_runs
    )


# --------------------------------------------------
# ZONE CHART
# --------------------------------------------------

@app.route("/chart/zones")
def zone_chart():

    run_id = __import__("flask").request.args.get("run_id", type=int)

    if run_id is None:
        rows = q("""
            SELECT id FROM runs ORDER BY id DESC LIMIT 1
        """)
        if not rows:
            abort(404)
        run_id = rows[0]["id"]

    data = q("""
        SELECT source, COUNT(*) AS total
        FROM results
        WHERE run_id = ?
        GROUP BY source
        ORDER BY total DESC
    """, (run_id,))

    names = [row["source"] for row in data]
    values = [row["total"] for row in data]

    fig, ax = plt.subplots(figsize=(7, 3.5))
    fig.patch.set_facecolor("#111c2d")
    ax.set_facecolor("#111c2d")

    if values:
        bars = ax.bar(names, values, color="#38c9d9", width=0.58)
        ax.bar_label(bars, color="white", padding=4, fontsize=9)
        ax.set_ylim(0, max(values) * 1.25)
    else:
        ax.text(
            0.5, 0.5, "No test data",
            color="white", ha="center", va="center"
        )

    ax.tick_params(colors="#c7d5e8", labelsize=8)
    ax.set_ylabel("Number of tests", color="#c7d5e8")
    ax.spines["bottom"].set_color("#52647d")
    ax.spines["left"].set_color("#52647d")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.xticks(rotation=20, ha="right")
    fig.tight_layout()

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)
    buffer.seek(0)

    return Response(buffer.getvalue(), mimetype="image/png")


# --------------------------------------------------
# VERDICT CHART
# --------------------------------------------------

@app.route("/chart/verdicts")
def verdict_chart():

    run_id = __import__("flask").request.args.get("run_id", type=int)

    if run_id is None:
        rows = q("""
            SELECT id FROM runs ORDER BY id DESC LIMIT 1
        """)
        if not rows:
            abort(404)
        run_id = rows[0]["id"]

    summary = get_summary(run_id)

    labels = ["PASS", "FAIL", "SKIP"]
    values = [
        summary["PASS"],
        summary["FAIL"],
        summary["SKIP"]
    ]

    fig, ax = plt.subplots(figsize=(7, 3.5))
    fig.patch.set_facecolor("#111c2d")
    ax.set_facecolor("#111c2d")

    nonzero = [
        (label, value)
        for label, value in zip(labels, values)
        if value > 0
    ]

    if nonzero:
        pie_labels = [item[0] for item in nonzero]
        pie_values = [item[1] for item in nonzero]

        ax.pie(
            pie_values,
            labels=pie_labels,
            autopct="%1.1f%%",
            startangle=90,
            colors=["#29c58b", "#ff6577", "#f2bd58"],
            textprops={"color": "white", "fontsize": 10},
            wedgeprops={"edgecolor": "#111c2d", "linewidth": 2}
        )
    else:
        ax.text(
            0.5, 0.5, "No test data",
            color="white", ha="center", va="center"
        )

    ax.axis("equal")
    fig.tight_layout()

    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=130, facecolor=fig.get_facecolor())
    plt.close(fig)
    buffer.seek(0)

    return Response(buffer.getvalue(), mimetype="image/png")


# --------------------------------------------------
# RUN HISTORY
# --------------------------------------------------

@app.route("/history")
def history():

    runs = q("""
        SELECT
            r.id,
            r.started,
            r.label,
            COUNT(res.run_id) AS total,
            SUM(CASE WHEN UPPER(res.verdict) = 'PASS' THEN 1 ELSE 0 END) AS passed,
            SUM(CASE WHEN UPPER(res.verdict) = 'FAIL' THEN 1 ELSE 0 END) AS failed,
            SUM(CASE WHEN UPPER(res.verdict) = 'SKIP' THEN 1 ELSE 0 END) AS skipped
        FROM runs r
        LEFT JOIN results res ON r.id = res.run_id
        GROUP BY r.id
        ORDER BY r.id DESC
    """)

    body = """
{% block content %}
<div class="header">
    <div>
        <h1>Run History</h1>
        <div class="subtitle">Review previous segmentation validation runs</div>
    </div>
    <a class="button secondary" href="{{ url_for('home') }}">← Dashboard</a>
</div>

<section class="card">
    {% if runs %}
    <div class="table-wrap">
        <table>
            <thead>
                <tr>
                    <th>Run ID</th>
                    <th>Date</th>
                    <th>Label</th>
                    <th>Total</th>
                    <th>PASS</th>
                    <th>FAIL</th>
                    <th>SKIP</th>
                    <th>Actions</th>
                </tr>
            </thead>
            <tbody>
            {% for run in runs %}
                <tr>
                    <td>#{{ run.id }}</td>
                    <td>{{ run.started }}</td>
                    <td>{{ run.label or "—" }}</td>
                    <td>{{ run.total or 0 }}</td>
                    <td class="green">{{ run.passed or 0 }}</td>
                    <td class="red">{{ run.failed or 0 }}</td>
                    <td class="yellow">{{ run.skipped or 0 }}</td>
                    <td>
                        <a href="{{ url_for('run_detail', run_id=run.id) }}">Report</a>
                        &nbsp;·&nbsp;
                        <a href="{{ url_for('export', run_id=run.id) }}">CSV</a>
                    </td>
                </tr>
            {% endfor %}
            </tbody>
        </table>
    </div>
    {% else %}
        <div class="empty">No previous runs found.</div>
    {% endif %}
</section>
{% endblock %}
"""

    return render_page(
        body,
        page_title="Run History",
        active="history",
        runs=runs
    )


# --------------------------------------------------
# INDIVIDUAL RUN REPORT
# --------------------------------------------------

@app.route("/run/<int:run_id>")
def run_detail(run_id):

    run = get_run(run_id)

    if not run:
        abort(404)

    results = q("""
        SELECT
            test_id, source, destination, proto, port,
            expected, service, got, verdict, note
        FROM results
        WHERE run_id = ?
        ORDER BY test_id
    """, (run_id,))

    summary = get_summary(run_id)

    body = """
{% block content %}
<div class="header">
    <div>
        <h1>Run #{{ run.id }} Report</h1>
        <div class="subtitle">{{ run.started }} · {{ run.label or "Segmentation validation" }}</div>
    </div>

    <div>
        <a class="button secondary" href="{{ url_for('history') }}">← History</a>
        <a class="button" href="{{ url_for('export', run_id=run.id) }}">Export CSV</a>
    </div>
</div>

<div class="grid">
    <div class="card">
        <div class="metric-label">Total Tests</div>
        <div class="metric-value blue">{{ summary.total }}</div>
    </div>
    <div class="card">
        <div class="metric-label">Passed</div>
        <div class="metric-value green">{{ summary.PASS }}</div>
    </div>
    <div class="card">
        <div class="metric-label">Failed</div>
        <div class="metric-value red">{{ summary.FAIL }}</div>
    </div>
    <div class="card">
        <div class="metric-label">Compliance</div>
        <div class="metric-value cyan">{{ summary.compliance }}%</div>
    </div>
</div>

<section class="card">
    <h2>Detailed Test Results</h2>

    {% if results %}
    <div class="table-wrap">
        <table>
            <thead>
                <tr>
                    <th>Test ID</th>
                    <th>Source</th>
                    <th>Destination</th>
                    <th>Protocol</th>
                    <th>Port</th>
                    <th>Expected</th>
                    <th>Observed</th>
                    <th>Verdict</th>
                    <th>Note</th>
                </tr>
            </thead>

            <tbody>
            {% for item in results %}
                <tr>
                    <td>{{ item.test_id }}</td>
                    <td>{{ item.source }}</td>
                    <td>{{ item.destination }}</td>
                    <td>{{ item.proto }}</td>
                    <td>{{ item.port or "—" }}</td>
                    <td>{{ item.expected }}</td>
                    <td>{{ item.got }}</td>
                    <td>
                        {% set v = (item.verdict or '')|upper %}
                        <span class="badge {{ 'pass' if v == 'PASS' else 'fail' if v == 'FAIL' else 'skip' if v == 'SKIP' else 'neutral' }}">
                            {{ v or "UNKNOWN" }}
                        </span>
                    </td>
                    <td>{{ item.note or "—" }}</td>
                </tr>
            {% endfor %}
            </tbody>
        </table>
    </div>
    {% else %}
        <div class="empty">No test results found for this run.</div>
    {% endif %}
</section>
{% endblock %}
"""

    return render_page(
        body,
        page_title=f"Run {run_id}",
        active="history",
        run=run,
        results=results,
        summary=summary
    )


# --------------------------------------------------
# CSV EXPORT
# --------------------------------------------------

@app.route("/export/<int:run_id>")
def export(run_id):

    run = get_run(run_id)

    if not run:
        abort(404)

    results = q("""
        SELECT
            test_id, source, destination, proto, port,
            expected, service, got, verdict, note
        FROM results
        WHERE run_id = ?
        ORDER BY test_id
    """, (run_id,))

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Test ID", "Source", "Destination", "Protocol",
        "Port", "Expected", "Service", "Observed",
        "Verdict", "Note"
    ])

    for row in results:
        writer.writerow([
            row["test_id"],
            row["source"],
            row["destination"],
            row["proto"],
            row["port"],
            row["expected"],
            row["service"],
            row["got"],
            row["verdict"],
            row["note"]
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                f"attachment; filename=segmentlab_run_{run_id}.csv"
        }
    )


# --------------------------------------------------
# START A NEW RUN
# --------------------------------------------------

@app.route("/run-now", methods=["POST"])
def run_now():

    with RUN_LOCK:
        if RUN_STATE["running"]:
            return jsonify({
                "started": False,
                "message": "A test run is already in progress."
            }), 409

        thread = threading.Thread(target=do_run, daemon=True)
        thread.start()

    return jsonify({
        "started": True,
        "message": "Test execution started."
    })


# --------------------------------------------------
# LIVE EXECUTION STATUS
# --------------------------------------------------

@app.route("/run-status.json")
def run_status_json():

    with RUN_LOCK:
        return jsonify({
            "running": RUN_STATE["running"],
            "output": RUN_STATE["output"],
            "success": RUN_STATE["success"]
        })


# --------------------------------------------------
# START FLASK
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False,
        threaded=True
    )
