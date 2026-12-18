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
                d = json.loads(line.replace("\\u0000", "").replace("\x00", ""))
                if not d.get("expediente") or d["expediente"] in seen:
                    continue
                seen.add(d["expediente"])
                cp.write_row((d.get("rsynso"), d["expediente"], d.get("producto"), d.get("grupo"), d.get("nivelriesgo"), d.get("usos"),
                              d.get("estado"), d.get("fecha_expedicion"), d.get("fecha_vencimiento"), d.get("vida_util"),
                              d.get("titular"), d.get("modalidad"), json.dumps(d.get("roles") or {}, ensure_ascii=False)))
                n += 1
    con.commit()
    print("invima registrations loaded:", n)

