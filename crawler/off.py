"""Stream an Open Food Facts / Open Beauty Facts JSONL dump and keep products relevant to Colombia.

Keeps a product if: sold in Colombia (countries_tags), OR its barcode starts with 770 (GS1 Colombia),
OR its barcode is in the set of barcodes our store crawlers found (eans.txt, optional).
Usage: python crawler/off.py <source_id> <dump_url> <out.jsonl.gz> [eans.txt]
Data licence: ODbL (Open Food Facts) - attribution + share-alike apply to the derived database.
"""
import gzip, io, json, sys, urllib.request
from datetime import datetime, timezone

source, url, out = sys.argv[1], sys.argv[2], sys.argv[3]
known = set()
if len(sys.argv) > 4:
    known = {l.strip() for l in open(sys.argv[4]) if l.strip()}
# map every padding variant (UPC-12 / EAN-13 / GTIN-14, with or without leading zeros) to the store's own form
variant = {}
for e in known:
    for v in (e, e.lstrip("0"), e.zfill(12), e.zfill(13), e.zfill(14)):
        variant.setdefault(v, e)
NUT = ["energy-kcal_100g", "fat_100g", "saturated-fat_100g", "trans-fat_100g", "carbohydrates_100g", "sugars_100g",
       "added-sugars_100g", "fiber_100g", "proteins_100g", "salt_100g", "sodium_100g"]
req = urllib.request.Request(url, headers={"User-Agent": "colombia-product-db/1.0 (github.com/Rodantmat/colombia-product-db)"})
n = kept = 0
now = datetime.now(timezone.utc).isoformat(timespec="seconds")
with urllib.request.urlopen(req, timeout=120) as resp, gzip.open(out, "wt", encoding="utf-8") as f:
    for line in io.TextIOWrapper(gzip.GzipFile(fileobj=resp), encoding="utf-8", errors="replace"):
        n += 1
        try:
            p = json.loads(line)
        except ValueError:
            continue
        code = str(p.get("code") or "").strip()
        if not code:
            continue
        co = "en:colombia" in (p.get("countries_tags") or [])
        store_code = variant.get(code) or variant.get(code.lstrip("0")) or variant.get(code.zfill(13)) if known else None
        if not (co or code.startswith("770") or store_code):
            continue
        nm = p.get("nutriments") or {}
        imgs = []
        for k in ("image_front_url", "image_ingredients_url", "image_nutrition_url", "image_url"):
            v = p.get(k)
            if v and v not in imgs:
                imgs.append(v)
        # Dumps carry no *_url fields: build selected-image URLs from the 'images' dict (front, ingredients, nutrition, packaging)
        if not imgs and isinstance(p.get("images"), dict):
            host = "images.openfoodfacts.org" if source.startswith("off") else (
                "images.openbeautyfacts.org" if source == "obf" else "images.openproductsfacts.org" if source == "opf" else "images.openpetfoodfacts.org")
            c13 = code.zfill(13) if len(code) <= 13 else code
            folder = "/".join([c13[0:3], c13[3:6], c13[6:9], c13[9:]]) if len(code) > 8 else code
            im = p["images"]
            for kind in ("front", "ingredients", "nutrition", "packaging"):
                for lang in ("es", "en", "fr", "pt", "de", "it", ""):
                    key = f"{kind}_{lang}" if lang else kind
                    v = im.get(key)
                    if isinstance(v, dict) and v.get("rev"):
                        u = f"https://{host}/images/products/{folder}/{key}.{v['rev']}.400.jpg"
                        if u not in imgs:
                            imgs.append(u)
                        break
        rec = {
            "source": source, "source_sku_id": code, "source_product_id": code, "ean": store_code or code,
            "name": p.get("product_name_es") or p.get("product_name") or None,
            "brand": (p.get("brands") or "").split(",")[0].strip() or None,
            "categories": p.get("categories_tags") or [],
            "link": f"https://world.openfoodfacts.org/product/{code}" if source.startswith("off") else f"https://world.openbeautyfacts.org/product/{code}",
            "images": imgs,
            "description": None,
            "specs": {"quantity": p.get("quantity"), "sold_in_colombia": co,
                      "ingredients_text": p.get("ingredients_text_es") or p.get("ingredients_text"),
                      "allergens": p.get("allergens_tags"), "nutriscore": p.get("nutriscore_grade"),
                      "nova": p.get("nova_group"), "additives": p.get("additives_tags"),
                      "traces": p.get("traces_tags"), "labels": p.get("labels_tags"),
                      "analysis": p.get("ingredients_analysis_tags"), "categories_tags": p.get("categories_tags"),
                      "nutriments": {k: nm.get(k) for k in NUT if nm.get(k) is not None}},
            "measurement_unit": None, "unit_multiplier": None, "price_cop": None, "seller": None,
            "crawled_at": now,
        }
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        kept += 1
        if n % 500000 == 0:
            print(f"[{source}] scanned {n:,} kept {kept:,}", flush=True)
stats = {"source": source, "base": url, "categories": 0, "skus": kept, "with_ean": kept, "scanned": n, "finished_at": now}
print(json.dumps(stats))
json.dump(stats, open(out + ".stats.json", "w"))
