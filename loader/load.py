"""Load raw crawl files (JSONL.gz) into Postgres schema cpdb, then rebuild cpdb.products.

Usage: python loader/load.py file1.jsonl.gz [file2 ...]
Env: DATABASE_URL (user cpdb_loader, schema cpdb only)
"""
import gzip, json, os, sys
import psycopg

COLS = ["source", "source_sku_id", "source_product_id", "ean", "name", "brand", "categories", "link",
        "images", "description", "specs", "price_cop", "seller", "crawled_at"]

REBUILD = """
WITH l AS (
  SELECT * FROM cpdb.listings WHERE cpdb.gtin_ok(ean)
), best AS (
  SELECT DISTINCT ON (ean) ean, name, brand, categories[1] AS category
  FROM l ORDER BY ean, length(coalesce(description,'')) DESC, crawled_at DESC
), imgs AS (
  -- one image per source first (different sources = independent fallbacks), then extra images
  SELECT ean, array_agg(url ORDER BY rnk, src) AS urls FROM (
    SELECT ean, source AS src, u.url, u.ord AS rnk
    FROM l, unnest(images) WITH ORDINALITY AS u(url, ord)
  ) x GROUP BY ean
), nsrc AS (
  SELECT ean, count(DISTINCT source) n FROM l GROUP BY ean
)
INSERT INTO cpdb.products (ean, name, brand, category, img1, img2, img3, n_sources, updated_at)
SELECT b.ean, b.name, b.brand, b.category, i.urls[1], i.urls[2], i.urls[3], n.n, now()
FROM best b LEFT JOIN imgs i USING (ean) JOIN nsrc n USING (ean)
ON CONFLICT (ean) DO UPDATE SET name=EXCLUDED.name, brand=EXCLUDED.brand, category=EXCLUDED.category,
  img1=EXCLUDED.img1, img2=EXCLUDED.img2, img3=EXCLUDED.img3, n_sources=EXCLUDED.n_sources, updated_at=now()
"""

FILL_INGREDIENTS = """
WITH c AS (
  SELECT ean, source,
    coalesce(specs->'Ingredientes'->>0, specs->'Ingredientes:'->>0, specs->'Componentes Activos / Ingredientes'->>0,
             specs->>'ingredients_text',
             left(substring(description from '(?i)ingredientes?\\s*:\\s*([^\\n]{15,})'), 2000)) ing
  FROM cpdb.listings WHERE ean IS NOT NULL AND cpdb.gtin_ok(ean)),
s AS (SELECT DISTINCT ON (ean) ean, ing FROM c WHERE length(coalesce(ing,''))>15 ORDER BY ean, length(ing) DESC)
UPDATE cpdb.products p SET ingredients=s.ing, updated_at=now() FROM s WHERE p.ean=s.ean AND p.ingredients IS NULL
"""

FILL_OFF_NUTRITION = """
WITH s AS (SELECT DISTINCT ON (ean) ean, specs->'nutriments' n, source AS src FROM cpdb.listings
  WHERE source IN ('off','obf','usda') AND jsonb_typeof(specs->'nutriments')='object' AND specs->'nutriments'<>'{}'
  ORDER BY ean, CASE source WHEN 'off' THEN 1 WHEN 'usda' THEN 2 ELSE 3 END)
UPDATE cpdb.products p SET nutrition=jsonb_build_object('per_100', s.n, 'source', s.src), updated_at=now()
FROM s WHERE p.ean=s.ean AND p.nutrition IS NULL
"""


def gtin_ok(x):
    d = [int(c) for c in x]
    return (10 - sum(v * (3 if i % 2 == 0 else 1) for i, v in enumerate(reversed(d[:-1]))) % 10) % 10 == d[-1]


def gtin_norm(e):
    """Canonical barcode: GTIN-8 as is; UPC-A/EAN-13 (with or without leading zeros) as 13 digits; GTIN-14 kept.
    Returns the input unchanged when it is not a valid GTIN (store-internal codes stay as listings only)."""
    x = (e or "").strip()
    if not x.isdigit() or not 8 <= len(x) <= 14:
        return e
    if len(x) == 8 and gtin_ok(x):
        return x
    if len(x) <= 13 and gtin_ok(x.zfill(13)):
        return x.zfill(13)
    if len(x) == 14 and x[0] == "0" and gtin_ok(x[1:]):
        return x[1:]
    return x


def rows(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            r = json.loads(line.replace("\\u0000", "").replace("\x00", ""))
            yield (r["source"], r["source_sku_id"], r.get("source_product_id"), gtin_norm(r.get("ean")), r.get("name"),
                   r.get("brand"), r.get("categories") or [], r.get("link"), r.get("images") or [],
                   r.get("description"), json.dumps(r.get("specs") or {}, ensure_ascii=False),
                   r.get("price_cop"), r.get("seller"), r.get("crawled_at"))


def main():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=False) as con:
        cur = con.cursor()
        for path in sys.argv[1:]:
            cur.execute("CREATE TEMP TABLE IF NOT EXISTS stg (LIKE cpdb.listings INCLUDING DEFAULTS) ON COMMIT DROP")
            n = 0
            with cur.copy(f"COPY stg ({','.join(COLS)}) FROM STDIN") as cp:
                for r in rows(path):
                    cp.write_row(r); n += 1
            cur.execute(f"""INSERT INTO cpdb.listings ({','.join(COLS)})
                SELECT DISTINCT ON (source, source_sku_id) {','.join(COLS)} FROM stg
                ON CONFLICT (source, source_sku_id) DO UPDATE SET
                {','.join(f'{c}=EXCLUDED.{c}' for c in COLS[2:])}""")
            src = os.path.basename(path).split(".")[0]
            cur.execute("""INSERT INTO cpdb.sources (id, platform, status, last_crawl, skus, with_ean)
                SELECT %s, CASE WHEN %s IN ('off','obf') THEN 'openfoodfacts' ELSE 'store' END, 'ok', now(), count(*), count(ean) FROM cpdb.listings WHERE source=%s
                ON CONFLICT (id) DO UPDATE SET status='ok', last_crawl=now(), skus=EXCLUDED.skus, with_ean=EXCLUDED.with_ean""",
                        (src, src, src))
            con.commit()
            print(f"{path}: {n} rows loaded", flush=True)
        cur.execute(REBUILD)
        cur.execute(FILL_INGREDIENTS)
        cur.execute(FILL_OFF_NUTRITION)
        con.commit()
        cur.execute("SELECT (SELECT count(*) FROM cpdb.products), (SELECT count(*) FROM cpdb.listings), pg_size_pretty((SELECT sum(pg_total_relation_size(oid)) FROM pg_class WHERE relnamespace='cpdb'::regnamespace))")
        print("products, listings, schema size:", cur.fetchone())


if __name__ == "__main__":
    main()
