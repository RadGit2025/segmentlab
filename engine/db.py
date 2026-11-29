import os
import pwd
import sqlite3
import time

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "results", "segmentlab.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    started TEXT NOT NULL,
    label   TEXT
);
CREATE TABLE IF NOT EXISTS results (
    run_id      INTEGER NOT NULL REFERENCES runs(id),
    test_id     TEXT NOT NULL,
    source      TEXT, destination TEXT, proto TEXT, port INTEGER,
    expected    TEXT, service TEXT,
    got         TEXT, verdict TEXT, note TEXT
);
"""


def save_run(rows, label=""):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    cur = conn.execute("INSERT INTO runs(started, label) VALUES (?, ?)",
                       (time.strftime("%Y-%m-%d %H:%M:%S"), label))
    run_id = cur.lastrowid
    conn.executemany(
        "INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        [(run_id, r["id"], r["source"], r["destination"], r["proto"], r["port"],
          r["expected"], r["service"], r["got"], r["verdict"], r["note"])
         for r in rows])
    conn.commit()
    conn.close()
    # The engine runs under sudo, so give the files back to the normal user.
    user = os.environ.get("SUDO_USER")
    if user:
        pw = pwd.getpwnam(user)
        for p in (os.path.dirname(DB_PATH), DB_PATH):
            os.chown(p, pw.pw_uid, pw.pw_gid)
    return run_id
