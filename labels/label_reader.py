"""Read product label photos with Gemini and store ingredients / nutrition / seals in cpdb.

Usage: python labels/label_reader.py <limit> [model]
Env: DATABASE_URL, GEMINI_API_KEY
Picks products with no ingredients yet (and not yet attempted), sends up to 4 of their photos in one request,
asks for strict JSON, stores the raw result + token counts in cpdb.label_reads and fills cpdb.products.
"""
import base64, io, json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
import psycopg
from PIL import Image

LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 200
MODEL = sys.argv[2] if len(sys.argv) > 2 else "gemini-3.1-flash-lite"
KEY = os.environ["GEMINI_API_KEY"]
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
UA = {"User-Agent": "Mozilla/5.0 (compatible; colombia-product-db/1.0)"}

PROMPT = """You are reading photos of ONE packaged product sold in Colombia (food, personal care or cleaning).
Return ONLY JSON with these keys (null when not visible; never guess):
{"label_visible": bool,            // true if an ingredients list or nutrition table is readable
 "ingredients": str|null,          // full ingredients / INCI list exactly as printed, original language
 "nutrition_basis": str|null,      // e.g. "100 g", "porcion 30 g"
 "nutrition": {"energy_kcal":num|null,"fat_g":num|null,"saturated_fat_g":num|null,"trans_fat_g":num|null,
               "carbohydrates_g":num|null,"sugars_g":num|null,"added_sugars_g":num|null,"fiber_g":num|null,
               "protein_g":num|null,"sodium_mg":num|null}|null,
 "warning_seals": [str],           // Colombian black octagons printed, e.g. "ALTO EN AZUCARES AÑADIDOS", "ALTO EN SODIO", "ALTO EN GRASAS SATURADAS", "CONTIENE EDULCORANTE", "ALTO EN GRASAS TRANS"
 "allergens": [str],               // as declared ("Contiene: ...")
 "net_quantity": str|null,
 "registro_sanitario": str|null}
"""


def fetch_img(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
        im.thumbnail((1024, 1024))
        b = io.BytesIO(); im.save(b, "JPEG", quality=85)
        return base64.b64encode(b.getvalue()).decode()
    except Exception:
        return None


def ask(images):
    parts = [{"text": PROMPT}] + [{"inline_data": {"mime_type": "image/jpeg", "data": d}} for d in images]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0, "mediaResolution": "MEDIA_RESOLUTION_MEDIUM"}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 503):
                time.sleep(10 * (i + 1)); continue
            print("HTTP", e.code, e.read()[:300], flush=True); return None
        except Exception as e:
            print("ERR", type(e).__name__, flush=True); time.sleep(3); continue
    return None


def main():
    con = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    cur = con.cursor()
    cur.execute("""
      SELECT * FROM (
        SELECT p.ean, (SELECT array_agg(DISTINCT u) FROM cpdb.listings l, unnest(l.images) WITH ORDINALITY AS t(u, o)
                       WHERE l.ean=p.ean AND (o > 1 OR l.source IN ('off','obf'))) imgs
        FROM cpdb.products p
        WHERE p.ingredients IS NULL
          AND NOT EXISTS (SELECT 1 FROM cpdb.label_reads r WHERE r.ean=p.ean)
      ) q WHERE imgs IS NOT NULL
      ORDER BY random() LIMIT %s""", (LIMIT,))
    rows = cur.fetchall()
    stats = {"tin": 0, "tout": 0, "ok": 0, "done": 0}

    def work(row):
        try:
            _work(row)
        except Exception as e:
            print("skip", row[0], type(e).__name__, e, flush=True)

    def _work(row):
        ean, imgs = row
        imgs = [u for u in (imgs or []) if u][:4]
        data = [d for d in (fetch_img(u) for u in imgs) if d]
        if not data:
            return
        res = ask(data)
        if not res:
            return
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
        with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c2:
            k = c2.cursor()
            k.execute("""INSERT INTO cpdb.label_reads (ean, image_url, model, result, in_tokens, out_tokens)
                       VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (ean, image_url) DO UPDATE SET result=EXCLUDED.result""",
                      (ean, imgs[0], MODEL, json.dumps(j, ensure_ascii=False), it, ot))
            good = bool(j.get("label_visible") and (j.get("ingredients") or j.get("nutrition")))
            if good:
                k.execute("""UPDATE cpdb.products SET ingredients=coalesce(%s, ingredients), nutrition=coalesce(%s::jsonb, nutrition),
                           seals=%s, allergens=%s, quantity=coalesce(quantity,%s), updated_at=now() WHERE ean=%s""",
                          (j.get("ingredients"), json.dumps(j.get("nutrition")) if j.get("nutrition") else None,
                           j.get("warning_seals") or [], j.get("allergens") or [], j.get("net_quantity"), ean))
        stats["tin"] += it; stats["tout"] += ot; stats["done"] += 1; stats["ok"] += int(good)
        if stats["done"] % 25 == 0:
            print(json.dumps(stats), flush=True)

    with ThreadPoolExecutor(int(os.environ.get("THREADS", "48"))) as ex:
        list(ex.map(work, rows))
    tin, tout, ok = stats["tin"], stats["tout"], stats["ok"]
    n = len(rows)
    print(json.dumps({"model": MODEL, "products_tried": n, "label_found": ok, "in_tokens": tin, "out_tokens": tout,
                      "avg_in": round(tin / max(n, 1)), "avg_out": round(tout / max(n, 1))}))


if __name__ == "__main__":
    main()
