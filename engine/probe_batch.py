import json
import sys
from probe import tcp_probe

# Reads a JSON list of {"id", "ip", "port"} from stdin, probes each one,
# prints a JSON list of {"id", "result"} on stdout.
jobs = json.load(sys.stdin)
out = [{"id": j["id"], "result": tcp_probe(j["ip"], j["port"])} for j in jobs]
print(json.dumps(out))
