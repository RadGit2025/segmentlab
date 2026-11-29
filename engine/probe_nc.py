import os
import subprocess

# With sudo, "~" would mean /root, so look up the real user's home folder.
HOME = os.path.expanduser("~" + os.environ.get("SUDO_USER", ""))
KEY = os.path.join(HOME, ".ssh", "id_segmentlab_rsa")

# Metaspoitable2 runs a 2008 SSH server, so allow its old algorithms for this one VM.
OLD_SSH = ["-i", KEY,
           "-o", "HostKeyAlgorithms=+ssh-rsa",
           "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
           "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1",
           "-o", "BatchMode=yes", "-o", "LogLevel=ERROR",
           "-o", "StrictHostKeyChecking=accept-new"]


def classify(text):
    t = text.strip().lower()
    if t.endswith(" open"):
        return "open"
    if "refused" in t:
        return "closed"
    return "filtered"  # timed out, or no answer


def probe_nc_remote(host, jobs):
    """Run 'nc -z' on the remote VM for each job. Returns {id: result}."""
    script = "\n".join(
        'echo "%s $(nc -n -v -z -w 3 %s %d 2>&1 </dev/null | tr \'\\n\' \' \')"'
        % (j["id"], j["ip"], j["port"]) for j in jobs)
    cmd = ["ssh"] + OLD_SSH + [host, "bash -s"]
    r = subprocess.run(cmd, input=script + "\n", capture_output=True,
                       text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("remote probe failed: " + r.stderr.strip())
    out = {}
    for line in r.stdout.split("\n"):
        parts = line.split(" ", 1)
        if len(parts) == 2:
            out[parts[0]] = classify(parts[1])
    return out
