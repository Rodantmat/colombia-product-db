"""Load INVIMA CUM drug-register rows (from crawler/cum.py) into cpdb.invima_cum. Usage: load_cum.py cum.jsonl.gz"""
import gzip, json, os, re, sys
import psycopg

def norm(s):
    return re.sub(r"^INVIMA", "", re.sub(r"[^A-Za-z0-9]", "", (s or "")).upper())

with psycopg.connect(os.environ["DATABASE_URL"]) as con:
    cur = con.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS cpdb.invima_cum (rs text, rsnorm text, expediente text, producto text, estado text,
        titular text, principio_activo text, atc text, data jsonb)""")
    cur.execute("CREATE INDEX IF NOT EXISTS invima_cum_rsnorm ON cpdb.invima_cum (rsnorm)")
    cur.execute("TRUNCATE cpdb.invima_cum")
    n = 0
    with cur.copy("COPY cpdb.invima_cum (rs, rsnorm, expediente, producto, estado, titular, principio_activo, atc, data) FROM STDIN") as cp:
        for line in gzip.open(sys.argv[1], "rt", encoding="utf-8"):
            d = json.loads(line.replace("\\u0000", "").replace("\x00", ""))
            cp.write_row((d.get("rs"), norm(d.get("rs")), d.get("expediente"), d.get("producto"),
                          d.get("estadoregistro") or d.get("estado_registro"), d.get("titular"),
                          d.get("principioactivo") or d.get("principio_activo"), d.get("atc"), json.dumps(d, ensure_ascii=False)))
            n += 1
    con.commit()
    print("CUM rows loaded:", n)
