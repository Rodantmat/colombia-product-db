"""Load INVIMA registrations (ref-invima-* release) into cpdb.invima (replace all rows). Env: DATABASE_URL"""
import gzip, json, os, sys
import psycopg

with psycopg.connect(os.environ["DATABASE_URL"]) as con:
    cur = con.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS cpdb.invima (rsynso text, expediente text PRIMARY KEY, producto text, grupo text,
        nivelriesgo text, usos text, estado text, fecha_expedicion text, fecha_vencimiento text, vida_util text,
        titular text, modalidad text, roles jsonb)""")
    cur.execute("CREATE INDEX IF NOT EXISTS invima_rs ON cpdb.invima (upper(replace(rsynso,' ','')))")
    cur.execute("TRUNCATE cpdb.invima")
    n = 0
    with cur.copy("COPY cpdb.invima (rsynso, expediente, producto, grupo, nivelriesgo, usos, estado, fecha_expedicion, fecha_vencimiento, vida_util, titular, modalidad, roles) FROM STDIN") as cp:
        seen = set()
        for path in sys.argv[1:]:
            for line in gzip.open(path, "rt", encoding="utf-8"):
                d = json.loads(line)
                if not d.get("expediente") or d["expediente"] in seen:
                    continue
                seen.add(d["expediente"])
                cp.write_row((d.get("rsynso"), d["expediente"], d.get("producto"), d.get("grupo"), d.get("nivelriesgo"), d.get("usos"),
                              d.get("estado"), d.get("fecha_expedicion"), d.get("fecha_vencimiento"), d.get("vida_util"),
                              d.get("titular"), d.get("modalidad"), json.dumps(d.get("roles") or {}, ensure_ascii=False)))
                n += 1
    con.commit()
    print("invima registrations loaded:", n)

# --- link products to INVIMA registrations (label reads + store spec fields) ---
LINK = [
"CREATE INDEX IF NOT EXISTS invima_rsnorm ON cpdb.invima ((upper(regexp_replace(rsynso,'[^A-Za-z0-9]','','g'))))",
"CREATE TABLE IF NOT EXISTS cpdb.product_invima (ean text, expediente text, rs text, match text, PRIMARY KEY(ean, expediente))",
"TRUNCATE cpdb.product_invima",
"""INSERT INTO cpdb.product_invima SELECT DISTINCT r.ean, i.expediente, i.rsynso, 'label_rs'
 FROM (SELECT DISTINCT ean, upper(regexp_replace(result->>'registro_sanitario','[^A-Za-z0-9]','','g')) rs
       FROM cpdb.label_reads WHERE coalesce(result->>'registro_sanitario','')<>'') r
 JOIN cpdb.invima i ON upper(regexp_replace(i.rsynso,'[^A-Za-z0-9]','','g'))=r.rs ON CONFLICT DO NOTHING""",
"""INSERT INTO cpdb.product_invima SELECT DISTINCT l.ean, i.expediente, i.rsynso, 'store_spec'
 FROM cpdb.listings l, jsonb_each(CASE WHEN jsonb_typeof(l.specs)='object' THEN l.specs ELSE '{}'::jsonb END) kv,
 LATERAL (SELECT upper(regexp_replace(regexp_replace(CASE WHEN jsonb_typeof(kv.value)='array' THEN kv.value->>0 ELSE kv.value#>>'{}' END,
   '(?i)^\\s*(registro sanitario|invima)\\s*:?',''),'[^A-Za-z0-9]','','g')) rs) x
 JOIN cpdb.invima i ON upper(regexp_replace(i.rsynso,'[^A-Za-z0-9]','','g'))=x.rs
 WHERE kv.key ~* 'registro|invima' AND length(x.rs)>5 AND cpdb.gtin_ok(l.ean) ON CONFLICT DO NOTHING""",
]
with psycopg.connect(os.environ["DATABASE_URL"]) as con:
    cur = con.cursor()
    for s in LINK:
        cur.execute(s)
    con.commit()
    cur.execute("SELECT count(DISTINCT ean) FROM cpdb.product_invima")
    print("products linked to INVIMA:", cur.fetchone()[0])
