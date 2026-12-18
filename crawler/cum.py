"""Download INVIMA drug registers (CUM: vigentes, en tramite de renovacion, vencidos, otros estados) from datos.gov.co.
Dataset ids are discovered at runtime through the Socrata catalog by name, so renamed/new ids are picked up.
Writes one JSON line per CUM row (all original columns kept) plus a normalized 'rs' field.
Usage: python crawler/cum.py cum.jsonl.gz
"""
import gzip, json, sys, time, urllib.parse, urllib.request

OUT = sys.argv[1]
H = {"User-Agent": "colombia-product-db/1.0 (github.com/Rodantmat/colombia-product-db)", "Accept": "application/json"}


def get(url):
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=120) as r:
                return json.load(r)
        except Exception as e:
            print("retry", i, type(e).__name__, url[:120], flush=True); time.sleep(10 * (i + 1))
    raise SystemExit("unreachable: " + url)


cat = get("https://api.us.socrata.com/api/catalog/v1?" + urllib.parse.urlencode(
    {"domains": "www.datos.gov.co", "q": "CUM Código Único de Medicamentos", "limit": 50}))
ids = []
for res in cat.get("results", []):
    r = res["resource"]
    name = (r.get("name") or "").upper()
    if "MEDICAMENTO" in name and ("CUM" in name or "DIGO" in name) and r.get("type") == "dataset":
        ids.append((r["id"], r["name"]))
print("datasets:", ids, flush=True)
if not ids:
    raise SystemExit("no CUM datasets found")

n = 0
with gzip.open(OUT, "wt", encoding="utf-8") as f:
    for did, name in ids:
        off = 0
        while True:
            rows = get(f"https://www.datos.gov.co/resource/{did}.json?" + urllib.parse.urlencode(
                {"$limit": 50000, "$offset": off, "$order": ":id"}))
            if not rows:
                break
            for r in rows:
                rs = r.get("registrosanitario") or r.get("registro_sanitario") or r.get("registro") or ""
                r["_dataset"] = name
                r["rs"] = rs
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
            off += len(rows)
            print(f"{name}: {off}", flush=True)
            if len(rows) < 50000:
                break
json.dump({"source": "invima_cum", "rows": n, "datasets": ids}, open(OUT + ".stats.json", "w"), ensure_ascii=False)
print("total CUM rows", n)
