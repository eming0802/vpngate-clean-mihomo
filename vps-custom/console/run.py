import sys
sys.path.insert(0, "/opt/vpngate-console")
from console import make_server, EGRESS_URL
token = open("/opt/vpngate-console/token.txt").read().strip()
server, _ = make_server(
    "127.0.0.1", 8787,
    "/opt/vpngate-console/report.json",
    "/var/lib/docker/volumes/vpngate-data/_data/pool.std.yaml",
    clash_api="http://127.0.0.1:19091",
    clash_secret=None,
    egress_url=EGRESS_URL,
    token=token,
)
server.serve_forever()
