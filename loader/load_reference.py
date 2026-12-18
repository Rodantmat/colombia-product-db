"""Load small reference dictionaries committed in reference/ (additives from the OFF taxonomy, ODbL) into cpdb."""
import json, os
import psycopg

ROOT = os.path.join(os.path.dirname(__file__), "..", "reference")
adds = json.load(open(os.path.join(ROOT, "additives.json"), encoding="utf-8"))
cols = ["code", "ins", "name_en", "name_es", "synonyms", "parent", "classes", "vegan", "vegetarian", "overexposure_risk",
        "anses_of_interest", "from_palm_oil", "sweetener", "efsa_date", "efsa_url", "efsa_adi", "wikidata"]
with psycopg.connect(os.environ["DATABASE_URL"]) as con:
    cur = con.cursor()
    cur.execute("""CREATE TABLE IF NOT EXISTS cpdb.additives (code text PRIMARY KEY, ins text, name_en text, name_es text, synonyms text[],
        parent text, classes text[], vegan text, vegetarian text, overexposure_risk text, anses_of_interest boolean, from_palm_oil text,
        sweetener text, efsa_date text, efsa_url text, efsa_adi text, wikidata text, source text DEFAULT 'openfoodfacts-taxonomy (ODbL)')""")
    cur.execute("TRUNCATE cpdb.additives")
    with cur.copy("COPY cpdb.additives (" + ",".join(cols) + ") FROM STDIN") as cp:
        for a in adds:
            cp.write_row([a.get(c) for c in cols])
    con.commit()
    print("additives loaded:", len(adds))
