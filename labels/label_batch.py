"""Gemini Batch API label reader (50% of standard price). Two modes:
  submit <n_products> [model]   -> fetch up to 3 non-front photos per product, write JSONL, upload, create batch, record in cpdb.label_batches
  collect                       -> poll pending batches; when done download results and apply them exactly like label_reader.py
Budget guard: submit refuses to create a batch whose estimated cost would exceed BUDGET_USD (env, default 3.00).
"""
import base64, io, json, os, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

import psycopg
from PIL import Image

sys.argv_backup = list(sys.argv)
sys.argv = [sys.argv[0]]
os.environ.setdefault("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", "x"))
from label_reader import PROMPT  # noqa: E402

sys.argv = sys.argv_backup
KEY = os.environ["GEMINI_API_KEY"]
API = "https://generativelanguage.googleapis.com"
UA = {"User-Agent": "Mozilla/5.0 (compatible; colombia-product-db/1.0)"}
PRICE_IN, PRICE_OUT = 0.125 / 1e6, 0.75 / 1e6   # gemini-3.1-flash-lite batch pricing per token
EST_IN, EST_OUT = 1900, 260                      # measured averages per product (v2 prompt, <=4 images, medium res)


def http(method, url, body=None, headers=None, raw=False, timeout=300):
    h = {"x-goog-api-key": KEY}
    h.update(headers or {})
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    if data is not None and "Content-Type" not in h:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
                return (b if raw else (json.loads(b) if b else {})), r.headers
        except urllib.error.HTTPError as e:
            msg = e.read()[:500]
            if e.code in (429, 500, 502, 503) and i < 4:
                time.sleep(15 * (i + 1)); continue
            raise SystemExit(f"HTTP {e.code} {url}: {msg}")


def img_b64(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
        im.thumbnail((1024, 1024))
        b = io.BytesIO(); im.save(b, "JPEG", quality=82)
        return base64.b64encode(b.getvalue()).decode()
    except Exception:
        return None


def db():
    con = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    con.execute("""CREATE TABLE IF NOT EXISTS cpdb.label_batches (name text PRIMARY KEY, model text, n int, est_usd numeric,
        state text, created_at timestamptz DEFAULT now(), done_at timestamptz, applied int, labels_found int, in_tokens bigint, out_tokens bigint)""")
    con.execute("""CREATE TABLE IF NOT EXISTS cpdb.label_batch_items (ean text, batch text, image_url text, PRIMARY KEY (ean, batch))""")
    return con


def submit(n, model):
    budget = float(os.environ.get("BUDGET_USD", "3.00"))
    n = min(n, int(budget / (EST_IN * PRICE_IN + EST_OUT * PRICE_OUT)))
    con = db()
    rows = con.execute("""
      SELECT * FROM (
        SELECT p.ean, (SELECT array_agg(u ORDER BY src_rank, o) FROM (
                 SELECT DISTINCT ON (u) u, o, CASE WHEN l.source IN ('off','obf','opf','opff') THEN 0 ELSE 1 END src_rank
                 FROM cpdb.listings l, unnest(l.images) WITH ORDINALITY AS t(u, o)
                 WHERE l.ean = p.ean AND (o > 1 OR l.source IN ('off','obf','opf','opff')) AND u NOT LIKE '%%front%%') z) imgs
        FROM cpdb.products p
        WHERE (p.ingredients IS NULL OR p.nutrition IS NULL OR NOT (p.nutrition ? 'per_100'))
          AND NOT EXISTS (SELECT 1 FROM cpdb.label_reads r WHERE r.ean = p.ean AND r.model LIKE '%%:v2')
          AND NOT EXISTS (SELECT 1 FROM cpdb.label_batch_items b JOIN cpdb.label_batches lb ON lb.name = b.batch
                          WHERE b.ean = p.ean AND lb.state NOT IN ('failed','expired','cancelled'))
      ) q WHERE imgs IS NOT NULL
      ORDER BY (SELECT count(*) FROM cpdb.listings l2 WHERE l2.ean = q.ean) DESC, random()
      LIMIT %s""", (n,)).fetchall()
    print("products selected:", len(rows), flush=True)

    def build(row):
        ean, imgs = row
        imgs = [u for u in imgs if u][:3]
        data = [d for d in (img_b64(u) for u in imgs) if d]
        if not data:
            return None
        parts = [{"text": PROMPT}] + [{"inline_data": {"mime_type": "image/jpeg", "data": d}} for d in data]
        return ean, imgs[0], json.dumps({"key": ean, "request": {"contents": [{"parts": parts}], "generationConfig": {
            "responseMimeType": "application/json", "temperature": 0, "mediaResolution": "MEDIA_RESOLUTION_MEDIUM"}}})

    path = "batch_input.jsonl"
    items = []
    with open(path, "w") as f, ThreadPoolExecutor(32) as ex:
        for r in ex.map(build, rows):
            if r:
                items.append((r[0], r[1])); f.write(r[2] + "\n")
    size = os.path.getsize(path)
    print("requests:", len(items), "bytes:", size, flush=True)
    if not items:
        return
    # resumable upload to the Files API
    _, hd = http("POST", f"{API}/upload/v1beta/files", {"file": {"display_name": f"cpdb-labels-{int(time.time())}"}},
                 headers={"X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                          "X-Goog-Upload-Header-Content-Length": str(size), "X-Goog-Upload-Header-Content-Type": "application/jsonl"})
    up = hd.get("x-goog-upload-url") or hd.get("X-Goog-Upload-URL")
    info, _ = http("POST", up, open(path, "rb").read(), headers={"Content-Length": str(size), "X-Goog-Upload-Offset": "0",
                                                                    "X-Goog-Upload-Command": "upload, finalize", "Content-Type": "application/jsonl"}, timeout=1800)
    fname = info["file"]["name"]
    op, _ = http("POST", f"{API}/v1beta/models/{model}:batchGenerateContent",
                 {"batch": {"display_name": f"cpdb-labels-{len(items)}", "input_config": {"file_name": fname}}})
    name = op.get("name") or op.get("metadata", {}).get("name")
    print("batch created:", name, json.dumps(op)[:300], flush=True)
    est = round(len(items) * (EST_IN * PRICE_IN + EST_OUT * PRICE_OUT), 2)
    con.execute("INSERT INTO cpdb.label_batches (name, model, n, est_usd, state) VALUES (%s,%s,%s,%s,'pending')", (name, model, len(items), est))
    with con.cursor().copy("COPY cpdb.label_batch_items (ean, batch, image_url) FROM STDIN") as cp:
        for ean, u in items:
            cp.write_row((ean, name, u))
    print(json.dumps({"batch": name, "requests": len(items), "est_usd": est}))


def apply(con, ean, img, model, res):
    um = res.get("usageMetadata", {})
    it, ot = um.get("promptTokenCount", 0), um.get("candidatesTokenCount", 0) + um.get("thoughtsTokenCount", 0)
    try:
        j = json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
        if isinstance(j, list):
            j = next((x for x in j if isinstance(x, dict) and x.get("label_visible")), j[0] if j and isinstance(j[0], dict) else {})
        if not isinstance(j, dict):
            j = {"parse_error": True}
    except Exception:
        j = {"parse_error": True}
    con.execute("""INSERT INTO cpdb.label_reads (ean, image_url, model, result, in_tokens, out_tokens) VALUES (%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (ean, image_url) DO UPDATE SET result=EXCLUDED.result, model=EXCLUDED.model, in_tokens=EXCLUDED.in_tokens,
                   out_tokens=EXCLUDED.out_tokens, read_at=now()""", (ean, img, model + ":v2", json.dumps(j, ensure_ascii=False), it, ot))
    nut = {"per_100": j.get("nutrition_per_100"), "per_serving": j.get("nutrition_per_serving"), "serving_size": j.get("serving_size"),
           "servings_per_pack": j.get("servings_per_pack"), "fruit_veg_nuts_legumes_pct": j.get("fruit_veg_nuts_legumes_pct"), "source": "label_photo"}
    has_nut = bool(j.get("nutrition_per_100") or j.get("nutrition_per_serving"))
    good = bool(j.get("label_visible") and (j.get("ingredients") or has_nut))
    if good:
        con.execute("""UPDATE cpdb.products SET ingredients=coalesce(%s, ingredients), nutrition=coalesce(%s::jsonb, nutrition),
                       seals=%s, allergens=%s, quantity=coalesce(quantity,%s), updated_at=now() WHERE ean=%s""",
                    (j.get("ingredients"), json.dumps(nut) if has_nut else None, j.get("warning_seals") or [], j.get("allergens") or [],
                     j.get("net_quantity"), ean))
    return it, ot, int(good)


def collect():
    con = db()
    for name, model in con.execute("SELECT name, model FROM cpdb.label_batches WHERE state IN ('pending','running')").fetchall():
        st, _ = http("GET", f"{API}/v1beta/{name}")
        meta = st.get("metadata", st)
        state = str(meta.get("state") or st.get("state") or "")
        print(name, state, flush=True)
        if "SUCCEEDED" not in state:
            if any(x in state for x in ("FAILED", "CANCELLED", "EXPIRED")):
                con.execute("UPDATE cpdb.label_batches SET state=%s, done_at=now() WHERE name=%s", (state.split("_")[-1].lower(), name))
            else:
                con.execute("UPDATE cpdb.label_batches SET state='running' WHERE name=%s", (name,))
            continue
        out = (st.get("response") or {}).get("responsesFile") or (meta.get("output") or {}).get("responsesFile") \
            or ((st.get("response") or {}).get("output") or {}).get("responsesFile")
        if not out:
            print("no responsesFile in", json.dumps(st)[:800]); continue
        body, _ = http("GET", f"{API}/download/v1beta/{out}:download?alt=media", raw=True, timeout=1800)
        imgmap = dict(con.execute("SELECT ean, image_url FROM cpdb.label_batch_items WHERE batch=%s", (name,)).fetchall())
        tin = tout = ok = n = 0
        for line in body.decode("utf-8", "replace").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            ean = r.get("key")
            res = r.get("response")
            if not ean or not res:
                continue
            a, b, g = apply(con, ean, imgmap.get(ean, ""), model, res)
            tin += a; tout += b; ok += g; n += 1
        con.execute("""UPDATE cpdb.label_batches SET state='applied', done_at=now(), applied=%s, labels_found=%s, in_tokens=%s, out_tokens=%s
                       WHERE name=%s""", (n, ok, tin, tout, name))
        print(json.dumps({"batch": name, "applied": n, "labels_found": ok, "in_tokens": tin, "out_tokens": tout,
                          "cost_usd": round(tin * PRICE_IN + tout * PRICE_OUT, 3)}), flush=True)


def cancel():
    con = db()
    for (name,) in con.execute("SELECT name FROM cpdb.label_batches WHERE state IN ('pending','running')").fetchall():
        try:
            http("POST", f"{API}/v1beta/{name}:cancel", {})
            con.execute("UPDATE cpdb.label_batches SET state='cancelled', done_at=now() WHERE name=%s", (name,))
            print("cancelled", name, flush=True)
        except SystemExit as e:
            print("cancel failed", name, e, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "cancel":
        cancel()
    elif sys.argv[1] == "submit":
        submit(int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "gemini-3.1-flash-lite")
    else:
        collect()
