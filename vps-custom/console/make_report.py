import json,os,re,urllib.request
POOL_YAML=os.environ.get("POOL_YAML","/var/lib/docker/volumes/vpngate-data/_data/pool.std.yaml")
HARVEST_STATE=os.environ.get("HARVEST_STATE","/var/lib/docker/volumes/vpngate-data/_data/harvest_state.json")
REPORT_JSON=os.environ.get("REPORT_JSON","/opt/vpngate-console/report.json")
pool=open(POOL_YAML).read()
try: state=json.load(open(HARVEST_STATE))
except Exception: state={"nodes":{}}
nodes=[]; cur=None; inprox=False
for line in pool.splitlines():
    if line.startswith("proxies:"): inprox=True; continue
    if inprox and re.match(r"^[a-z-]+:",line): break
    if not inprox: continue
    m=re.match(r'\s*- name:\s*"?([^"]+)"?',line)
    if m:
        cur={"name":m.group(1),"tier":"main","purity":"干净"}; nodes.append(cur); continue
    if cur is not None:
        m=re.match(r"\s+(server|port|proto|type):\s*(.+)",line)
        if m: cur[m.group(1)]=m.group(2).strip().strip('"')
for n in nodes:
    st=(state.get("nodes") or {}).get(n.get("server"),{}) or {}
    n["sessions"]=st.get("alive_count")
    if str(n.get("port","")).isdigit(): n["port"]=int(n["port"])

# purity: ip-api hosting/proxy flags, cached so the 5-min cron does not re-query
cache_path = os.environ.get("IPCHECK_CACHE","/opt/vpngate-console/ipcheck_cache.json")
try: cache = json.load(open(cache_path))
except Exception: cache = {}
todo = sorted({n["server"] for n in nodes if n.get("server") and n["server"] not in cache})
for i in range(0, len(todo), 100):
    batch = todo[i:i+100]
    try:
        req = urllib.request.Request(
            "http://ip-api.com/batch?fields=status,hosting,proxy,query",
            data=json.dumps(batch).encode(),
            headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for item in json.load(opener.open(req, timeout=15)):
            if item.get("status") == "success":
                cache[item["query"]] = {"hosting": bool(item.get("hosting")),
                                        "proxy": bool(item.get("proxy"))}
    except Exception:
        pass
try:
    with open(cache_path+".tmp","w") as f: json.dump(cache,f)
    os.replace(cache_path+".tmp",cache_path)
except Exception: pass
for n in nodes:
    if n.get("server") in cache:
        n["ip_check"] = cache[n["server"]]
with open(REPORT_JSON+".tmp","w") as f: json.dump(nodes,f,ensure_ascii=False)
os.replace(REPORT_JSON+".tmp",REPORT_JSON)
print(len(nodes))
