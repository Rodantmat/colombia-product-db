"""USDA FoodData Central - Branded Foods (public domain / CC0) matched to our barcodes.
Finds the newest branded CSV zip on the FDC download page, streams branded_food.csv + food_nutrient.csv and keeps only
products whose GTIN/UPC matches a barcode our stores carry (any padding: UPC-12 / EAN-13 / GTIN-14).
Output records use the same schema as the store crawlers; nutrition goes to specs.nutriments with OFF-style keys (per 100 g).
Usage: python crawler/usda.py eans.txt usda.jsonl.gz
"""
import csv, datetime, gzip, io, json, re, sys, urllib.request, zipfile

csv.field_size_limit(10 ** 8)
UA = {"User-Agent": "colombia-product-db/1.0 (+https://github.com/Rodantmat/colombia-product-db)"}
known = {l.strip() for l in open(sys.argv[1]) if l.strip()}
variant = {}
for e in known:
    for v in (e, e.lstrip("0"), e.zfill(12), e.zfill(13), e.zfill(14)):
        variant.setdefault(v, e)

page = urllib.request.urlopen(urllib.request.Request("https://fdc.nal.usda.gov/download-datasets", headers=UA), timeout=120).read().decode("utf-8", "replace")
links = sorted(set(re.findall(r'(https?://[^"\']*FoodData_Central_branded_food_csv_(\d{4}-\d{2}-\d{2})\.zip)', page)), key=lambda x: x[1])
if not links:
    links = sorted(set(re.findall(r'(/fdc-datasets/FoodData_Central_branded_food_csv_(\d{4}-\d{2}-\d{2})\.zip)', page)), key=lambda x: x[1])
    links = [("https://fdc.nal.usda.gov" + u, d) for u, d in links]
if not links:
    raise SystemExit("no branded CSV link found on FDC download page")
url, ver = links[-1]
print("downloading", url, flush=True)
zpath = "fdc_branded.zip"
with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=1800) as r, open(zpath, "wb") as f:
    while True:
        b = r.read(1 << 22)
        if not b:
            break
        f.write(b)
z = zipfile.ZipFile(zpath)
names = {n.split("/")[-1]: n for n in z.namelist()}
print("files:", sorted(names)[:20], flush=True)


def rows(fname):
    with z.open(names[fname]) as fh:
        yield from csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"))


hit = {}
for r in rows("branded_food.csv"):
    g = (r.get("gtin_upc") or "").strip()
    if not g.isdigit():
        continue
    store = variant.get(g) or variant.get(g.lstrip("0")) or variant.get(g.zfill(13))
    if store:
        hit[r["fdc_id"]] = dict(store=store, gtin=g, brand=r.get("brand_name") or r.get("brand_owner"), owner=r.get("brand_owner"),
                                ingredients=r.get("ingredients"), serving_size=r.get("serving_size"),
                                serving_unit=r.get("serving_size_unit"), household=r.get("household_serving_fulltext"),
                                category=r.get("branded_food_category"), country=r.get("market_country"),
                                modified=r.get("modified_date") or r.get("available_date"))
print("matched branded rows:", len(hit), flush=True)

desc = {}
for r in rows("food.csv"):
    if r["fdc_id"] in hit:
        desc[r["fdc_id"]] = r.get("description")

NID = {"1008": "energy-kcal_100g", "1003": "proteins_100g", "1004": "fat_100g", "1005": "carbohydrates_100g", "2000": "sugars_100g",
       "1235": "added-sugars_100g", "1258": "saturated-fat_100g", "1257": "trans-fat_100g", "1093": "sodium_100g", "1079": "fiber_100g",
       "1253": "cholesterol_100g", "1092": "potassium_100g", "1087": "calcium_100g", "1089": "iron_100g", "1062": "energy-kj_100g"}
MG = {"1093", "1253", "1092", "1087", "1089"}  # FDC gives mg; OFF-style keys use grams
nut = {}
for r in rows("food_nutrient.csv"):
    fid = r["fdc_id"]
    if fid in hit and r.get("nutrient_id") in NID and r.get("amount") not in (None, ""):
        try:
            a = float(r["amount"])
        except ValueError:
            continue
        nut.setdefault(fid, {})[NID[r["nutrient_id"]]] = round(a / 1000, 6) if r["nutrient_id"] in MG else a

now = datetime.datetime.now(datetime.timezone.utc).isoformat()
n = 0
best = {}
for fid, h in hit.items():  # keep the most recently modified FDC record per store barcode
    if h["store"] not in best or (h.get("modified") or "") > (hit[best[h["store"]]].get("modified") or ""):
        best[h["store"]] = fid
with gzip.open(sys.argv[2], "wt", encoding="utf-8") as f:
    for store, fid in best.items():
        h = hit[fid]
        rec = {"source": "usda", "source_sku_id": fid, "source_product_id": h["gtin"], "ean": store,
               "name": desc.get(fid), "brand": h["brand"], "categories": [h["category"]] if h["category"] else [],
               "link": f"https://fdc.nal.usda.gov/food-details/{fid}/nutrients", "images": [], "description": None,
               "specs": {"ingredients_text": h["ingredients"], "nutriments": nut.get(fid, {}),
                         "serving_size": h["serving_size"], "serving_unit": h["serving_unit"], "household_serving": h["household"],
                         "brand_owner": h["owner"], "market_country": h["country"], "fdc_release": ver, "license": "CC0 (USDA FDC)"},
               "price_cop": None, "seller": None, "crawled_at": now}
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        n += 1
json.dump({"source": "usda", "release": ver, "matched": n, "with_nutrients": sum(1 for s in best.values() if nut.get(s)),
           "with_ingredients": sum(1 for s in best.values() if hit[s]["ingredients"])}, open(sys.argv[2] + ".stats.json", "w"))
print("usda products written:", n)
