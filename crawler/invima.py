"""Download INVIMA sanitary registrations (RS / NSO) from datos.gov.co dataset ui32-p9f2 (CC BY-SA 4.0)
for the product groups we cover, and write one record per registration (expediente) with roles pivoted.
Usage: python crawler/invima.py out.jsonl.gz
"""
import gzip, json, sys, time, urllib.parse, urllib.request

OUT = sys.argv[1]
BASE = "https://www.datos.gov.co/resource/ui32-p9f2.json"
GROUPS = ["ALIMENTOS", "BEBIDAS ALCOHOLICAS", "COSMETICOS", "ASEO Y LIMPIEZA", "SUPLEMENTO DIETARIO", "PLAGUICIDAS"]
H = {"User-Agent": "colombia-product-db/1.0 (github.com/Rodantmat/colombia-product-db)", "Accept": "application/json"}


def fetch(params):
    url = BASE + "?" + urllib.parse.urlencode(params)
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=120) as r:
                return json.load(r)
        except Exception as e:
            print("retry", i, type(e).__name__, flush=True); time.sleep(10 * (i + 1))
    raise SystemExit("datos.gov.co unreachable")


recs = {}
for g in GROUPS:
    off = 0
    while True:
        rows = fetch({"$where": f"grupo like '%{g}%'", "$limit": 50000, "$offset": off, "$order": ":id"})
        if not rows:
            break
        for r in rows:
            k = r.get("expediente") or r.get("rsynso")
            d = recs.setdefault(k, {"expediente": r.get("expediente"), "rsynso": r.get("rsynso"), "producto": r.get("producto"),
                                    "grupo": r.get("grupo"), "nivelriesgo": r.get("nivelriesgo"), "usos": r.get("usos"),
                                    "estado": r.get("estadoregistro"), "fecha_expedicion": r.get("fechaexpedicion"),
                                    "fecha_vencimiento": r.get("fechavencimiento"), "vida_util": r.get("vidautil"),
                                    "titular": r.get("titular"), "modalidad": r.get("modalidad"), "roles": {}})
            rol = (r.get("rol") or r.get("nombrerol") or "").strip().upper()
            name = (r.get("nombredireccion") or "").strip()
            if rol and name:
                d["roles"].setdefault(rol, [])
                if name not in d["roles"][rol]:
                    d["roles"][rol].append(name)
        off += len(rows)
        print(f"{g}: {off} rows, {len(recs)} registrations", flush=True)
        if len(rows) < 50000:
            break
with gzip.open(OUT, "wt", encoding="utf-8") as f:
    for d in recs.values():
        f.write(json.dumps(d, ensure_ascii=False) + "\n")
json.dump({"source": "invima", "registrations": len(recs)}, open(OUT + ".stats.json", "w"))
print("total registrations", len(recs))
