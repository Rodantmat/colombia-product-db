"""NIH Dietary Supplement Label Database (DSLD) -> supplements with UPC + full Supplement Facts.

Licence: CC0 1.0 (public domain), API https://api.ods.od.nih.gov/dsld/v9 (no key).
Walks every brand (browse-brands, letters a-z and 0-9), pulls each brand's labels (brand-products),
and fetches the full label (/label/{id}) only when the brand listing lacks the ingredient rows.
Keeps labels with a UPC. Polite: ~2 requests/second, retries with backoff.

Usage: python crawler/dsld.py out.jsonl.gz [max_brands]
"""
import gzip, json, re, sys, time
from datetime import datetime, timezone
import requests

BASE = "https://api.ods.od.nih.gov/dsld/v9"
out = sys.argv[1]
MAXB = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
S = requests.Session()
S.headers.update({"User-Agent": "colombia-product-db/1.0 (+https://github.com/Rodantmat/colombia-product-db)"})
now = datetime.now(timezone.utc).isoformat(timespec="seconds")
dbg = [0]


def get(path, **params):
    for i in range(5):
        try:
            r = S.get(BASE + path, params=params, timeout=60)
            time.sleep(0.5)
            if r.status_code == 200:
                j = r.json()
                if dbg[0] < 3:
                    dbg[0] += 1
                    print("DEBUG", path, params, json.dumps(j)[:600], flush=True)
                return j
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(10 * (i + 1)); continue
            print("HTTP", r.status_code, path, params, flush=True)
            return None
        except (requests.RequestException, ValueError) as e:
            print("ERR", path, e, flush=True); time.sleep(5)
    return None


def hits(j):
    if j is None:
        return []
    if isinstance(j, list):
        return j
    h = j.get("hits")
    if isinstance(h, dict):
        h = h.get("hits")
    return h or j.get("results") or j.get("data") or []


def src(x):
    return x.get("_source", x) if isinstance(x, dict) else {}


def total(j):
    t = (j or {}).get("total") if isinstance(j, dict) else None
    return t.get("value", 0) if isinstance(t, dict) else (t or 0)


def brands():
    """browse-brands returns one hit per label; Elasticsearch caps paging at 10,000, so prefixes with more
    labels are split into longer prefixes until each fits."""
    seen = set()
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    queue = list(alphabet)
    while queue:
        pre = queue.pop(0)
        frm = 0
        while True:
            j = get("/browse-brands", method="by_letter", q=pre, size=1000, **{"from": frm})
            if frm == 0 and total(j) > 9500 and len(pre) < 4 and \
                    total(get("/browse-brands", method="by_letter", q=pre + "a", size=1)) + total(get("/browse-brands", method="by_letter", q=pre + "e", size=1)) > 0:
                print(f"[dsld] prefix {pre!r} has {total(j)} labels - splitting", flush=True)
                queue = [pre + c for c in alphabet + " &'-."] + queue
                break
            hs = hits(j)
            if not hs:
                break
            for h in hs:
                s = src(h)
                b = s.get("brandName") or s.get("brand") or s.get("key") or s.get("name") or (h if isinstance(h, str) else None)
                if b and b not in seen:
                    seen.add(b); yield b
            if len(hs) < 1000 or frm + 1000 >= 10000:
                break
            frm += 1000


def fmt_rows(rows, depth=0):
    parts = []
    for r in rows or []:
        q = r.get("quantity") or []
        q = q[0] if isinstance(q, list) and q else (q if isinstance(q, dict) else {})
        amt = " ".join(str(x) for x in (q.get("quantity"), q.get("unit")) if x not in (None, ""))
        dv = q.get("dailyValueTargetGroup") or []
        name = r.get("name") or r.get("ingredientName") or ""
        parts.append(name + (f" {amt}" if amt else ""))
        sub = r.get("nestedRows") or r.get("forms") or []
        if sub and isinstance(sub, list) and isinstance(sub[0], dict) and sub[0].get("name") and "nestedRows" in r:
            parts[-1] += " (" + "; ".join(fmt_rows(sub, depth + 1)) + ")"
    return parts


def rec_from(s, lid):
    upc = re.sub(r"\D", "", str(s.get("upcSku") or ""))
    if not (8 <= len(upc) <= 14):
        return None
    rows = s.get("ingredientRows") or []
    other = s.get("otheringredients") or s.get("otherIngredients") or {}
    other_txt = other.get("text") if isinstance(other, dict) else (other if isinstance(other, str) else "")
    if not other_txt and isinstance(other, dict):
        other_txt = ", ".join(i.get("name", "") for i in other.get("ingredients") or [] if isinstance(i, dict))
    facts = "; ".join(fmt_rows(rows))
    ingredients = ". ".join(x for x in [("Supplement Facts: " + facts) if facts else "", ("Other ingredients: " + other_txt) if other_txt else ""] if x)
    serv = s.get("servingSizes") or []
    serv_txt = "; ".join(" ".join(str(v) for v in (z.get("minQuantity"), z.get("unit")) if v) for z in serv if isinstance(z, dict))
    stm = s.get("statements") or []
    stm_txt = [z.get("notes") for z in stm if isinstance(z, dict) and z.get("notes")]
    pdf = s.get("pdf") or s.get("pdfLink")
    thumb = s.get("thumbnail")
    imgs = [x for x in (thumb, f"https://api.ods.od.nih.gov/dsld/s3/pdf/thumbnails/{lid}.jpg" if lid else None) if x]
    return {"source": "dsld", "source_sku_id": str(lid), "source_product_id": str(lid), "ean": upc,
            "name": s.get("fullName") or s.get("productName"), "brand": s.get("brandName"),
            "categories": ["Suplementos dietarios", str((s.get("productType") or {}).get("langualCodeDescription") or "")],
            "link": f"https://dsld.od.nih.gov/label/{lid}", "images": imgs,
            "description": " ".join(stm_txt)[:4000] or None,
            "specs": {"ingredients_text": ingredients or None, "serving_size": serv_txt or None,
                      "net_contents": "; ".join(str(z.get("display") or "") for z in (s.get("netContents") or []) if isinstance(z, dict)) or None,
                      "supplement_form": (s.get("physicalState") or {}).get("langualCodeDescription"),
                      "target_groups": s.get("targetGroups"), "label_pdf": pdf,
                      "ingredient_rows": rows, "off_market": s.get("offMarket"), "entry_date": s.get("entryDate")},
            "measurement_unit": None, "unit_multiplier": None, "price_cop": None, "seller": "dsld", "crawled_at": now}


n = nb = fetched = 0
seen_ids = set()
with gzip.open(out, "wt", encoding="utf-8") as f:
    for b in brands():
        nb += 1
        if nb > MAXB:
            break
        frm = 0
        while True:
            hs = hits(get("/brand-products", q=b, size=1000, **{"from": frm}))
            for h in hs:
                s = src(h)
                lid = (h.get("_id") if isinstance(h, dict) else None) or s.get("id") or s.get("dsldId")
                if not lid or lid in seen_ids:
                    continue
                seen_ids.add(lid)
                if not s.get("upcSku"):
                    continue
                if not s.get("ingredientRows"):
                    full = get(f"/label/{lid}"); fetched += 1
                    if full:
                        s = src(full)
                r = rec_from(s, lid)
                if r:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n"); n += 1
            if len(hs) < 1000:
                break
            frm += 1000
        if nb % 200 == 0:
            print(f"[dsld] brands {nb}, labels {len(seen_ids)}, with UPC {n}, full fetches {fetched}", flush=True)
stats = {"source": "dsld", "brands": nb, "labels": len(seen_ids), "skus": n, "with_ean": n, "full_fetches": fetched, "finished_at": now}
print(json.dumps(stats)); json.dump(stats, open(out + ".stats.json", "w"))
