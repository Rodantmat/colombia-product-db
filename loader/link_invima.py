"""Link products (EAN) to INVIMA registrations (RS/NSO and CUM drug registers) via label reads and store spec fields."""
import os
import psycopg


LINK = [
"CREATE INDEX IF NOT EXISTS invima_rsnorm ON cpdb.invima ((upper(regexp_replace(rsynso,'[^A-Za-z0-9]','','g'))))",
"CREATE TABLE IF NOT EXISTS cpdb.product_invima (ean text, expediente text, rs text, match text, PRIMARY KEY(ean, expediente))",
"TRUNCATE cpdb.product_invima",
"CREATE TABLE IF NOT EXISTS cpdb.invima_cum (rs text, rsnorm text, expediente text, producto text, estado text, titular text, principio_activo text, atc text, data jsonb)",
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
"""INSERT INTO cpdb.product_invima SELECT DISTINCT l.ean, 'CUM-'||c.expediente, c.rs, 'store_spec_cum'
 FROM cpdb.listings l, jsonb_each(CASE WHEN jsonb_typeof(l.specs)='object' THEN l.specs ELSE '{}'::jsonb END) kv,
 LATERAL (SELECT upper(regexp_replace(CASE WHEN jsonb_typeof(kv.value)='array' THEN kv.value->>0 ELSE kv.value#>>'{}' END,'[^A-Za-z0-9]','','g')) rs) x
 JOIN cpdb.invima_cum c ON c.rsnorm = regexp_replace(x.rs,'^INVIMA','')
 WHERE kv.key ~* 'registro|invima' AND length(x.rs)>5 AND cpdb.gtin_ok(l.ean) ON CONFLICT DO NOTHING""",
"""INSERT INTO cpdb.product_invima SELECT DISTINCT r.ean, 'CUM-'||c.expediente, c.rs, 'label_rs_cum'
 FROM (SELECT DISTINCT ean, regexp_replace(upper(regexp_replace(result->>'registro_sanitario','[^A-Za-z0-9]','','g')),'^INVIMA','') rs
       FROM cpdb.label_reads WHERE coalesce(result->>'registro_sanitario','')<>'') r
 JOIN cpdb.invima_cum c ON c.rsnorm=r.rs ON CONFLICT DO NOTHING""",
]
with psycopg.connect(os.environ["DATABASE_URL"]) as con:
    cur = con.cursor()
    for s in LINK:
        cur.execute(s)
    con.commit()
    cur.execute("SELECT count(DISTINCT ean) FROM cpdb.product_invima")
    print("products linked to INVIMA:", cur.fetchone()[0])
