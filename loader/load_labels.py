"""Load free-tier label results (labels-*.jsonl.gz) into cpdb.label_reads and fill cpdb.products.
Usage: python loader/load_labels.py file1.jsonl.gz [...]   Env: DATABASE_URL
"""
import gzip, json, os, sys
import psycopg

with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as con:
    cur = con.cursor()
    n = good = 0
    for path in sys.argv[1:]:
        for line in gzip.open(path, "rt", encoding="utf-8"):
            r = json.loads(line.replace("\\u0000", "").replace("\x00", "")); j = r.get("result") or {}
            if not isinstance(j, dict):
                continue
            cur.execute("""INSERT INTO cpdb.label_reads (ean, image_url, model, result, in_tokens, out_tokens)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (ean, image_url) DO UPDATE SET result=EXCLUDED.result,
                model=EXCLUDED.model, in_tokens=EXCLUDED.in_tokens, out_tokens=EXCLUDED.out_tokens, read_at=now()""",
                (r["ean"], r["image_url"], r["model"], json.dumps(j, ensure_ascii=False), r.get("in_tokens"), r.get("out_tokens")))
            n += 1
            nut = {"per_100": j.get("nutrition_per_100"), "per_serving": j.get("nutrition_per_serving"),
                   "serving_size": j.get("serving_size"), "servings_per_pack": j.get("servings_per_pack"),
                   "fruit_veg_nuts_legumes_pct": j.get("fruit_veg_nuts_legumes_pct")}
            has_nut = bool(j.get("nutrition_per_100") or j.get("nutrition_per_serving"))
            if j.get("label_visible") and (j.get("ingredients") or has_nut):
                good += 1
                cur.execute("""UPDATE cpdb.products SET ingredients=coalesce(%s, ingredients),
                    nutrition=CASE WHEN %s::jsonb IS NOT NULL THEN %s::jsonb ELSE nutrition END,
                    seals=%s, allergens=%s, quantity=coalesce(quantity,%s), updated_at=now() WHERE ean=%s""",
                    (j.get("ingredients"), json.dumps(nut) if has_nut else None, json.dumps(nut) if has_nut else None,
                     j.get("warning_seals") or [], j.get("allergens") or [], j.get("net_quantity"), r["ean"]))
    print(f"label rows loaded: {n}, products filled: {good}")
