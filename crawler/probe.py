"""Probe every candidate source; print a GitHub Actions matrix of the VTEX ones that answer."""
import json, os, sys
import requests
H = {"User-Agent": "Mozilla/5.0 (compatible; colombia-product-db/1.0)", "Accept": "application/json"}
src = json.load(open("sources/sources.json"))["vtex"]
ok, report = [], []
for s in src:
    st = None
    try:
        r = requests.get(s["base"].rstrip("/") + "/api/catalog_system/pub/category/tree/1", headers=H, timeout=30)
        st = r.status_code
        good = r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json") and isinstance(r.json(), list) and len(r.json()) > 0
    except Exception as e:
        good = False; st = type(e).__name__
    report.append({"id": s["id"], "base": s["base"], "status": st, "vtex": good})
    if good:
        ok.append({"id": s["id"], "base": s["base"]})
    print(s["id"], st, good, file=sys.stderr)
json.dump(report, open("probe_report.json", "w"), indent=1)
only = os.environ.get("ONLY", "").strip()
if only:
    ok = [o for o in ok if o["id"] in only.split(",")]
with open(os.environ.get("GITHUB_OUTPUT", "/dev/stdout"), "a") as f:
    f.write("matrix=" + json.dumps({"include": ok}) + "\n")
