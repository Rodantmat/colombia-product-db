"""Free-tier label reader (runs in the public repo, key: GEMINI_FREE_API_KEY).

Builds its own work list from the raw store files (no DB access needed):
products whose barcode has extra (non-front) photos and no ingredient text in any store listing,
minus barcodes already read in earlier labels-* releases. Reads until Google's free daily quota
runs out (or the time budget ends) and writes labels_free.jsonl.gz for the loader.
Usage: python labels/free_reader.py raw_dir done_eans.txt out.jsonl.gz [model]
"""
import gzip, glob, json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_argv = sys.argv
sys.argv = [_argv[0]]                       # label_reader reads argv/env at import
os.environ.setdefault("GEMINI_API_KEY", "")
from label_reader import PROMPT, fetch_img  # same prompt (v2) and image prep
sys.argv = _argv

raw_dir, done_path, out = sys.argv[1], sys.argv[2], sys.argv[3]
MODEL = sys.argv[4] if len(sys.argv) > 4 else "gemini-3.1-flash-lite"
KEY = os.environ["GEMINI_FREE_API_KEY"]
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
DEADLINE = time.time() + float(os.environ.get("MAX_MINUTES", "300")) * 60
THREADS = int(os.environ.get("THREADS", "4"))

done = set(l.strip() for l in open(done_path)) if os.path.exists(done_path) else set()
imgs, has_ingr, nsrc = {}, set(), {}
for f in glob.glob(os.path.join(raw_dir, "*.jsonl.gz")):
    for line in gzip.open(f, "rt", encoding="utf-8"):
        r = json.loads(line)
        e = r.get("ean")
        if not e or not e.isdigit():
            continue
        sp = r.get("specs") or {}
        if sp.get("Ingredientes") or sp.get("ingredients_text"):
            has_ingr.add(e)
        im = r.get("images") or []
        extra = im if r["source"] in ("off", "obf") else im[1:]
        if extra:
            imgs.setdefault(e, [])
            imgs[e] += [u for u in extra if u not in imgs[e]]
        nsrc[e] = nsrc.get(e, 0) + 1
todo = [e for e in imgs if e not in done]
todo.sort(key=lambda e: (e in has_ingr, -nsrc.get(e, 0)))   # no-ingredient + most stores first
print(f"work list: {len(todo)} barcodes (done before: {len(done)})", flush=True)

stop = {"quota": False}
results, stats = [], {"done": 0, "label": 0, "tin": 0, "tout": 0}


def ask(data):
    parts = [{"text": PROMPT}] + [{"inline_data": {"mime_type": "image/jpeg", "data": d}} for d in data]
    body = {"contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0, "mediaResolution": "MEDIA_RESOLUTION_MEDIUM"}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    for i in range(6):
        if stop["quota"]:
            return None
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read()[:600].decode("utf-8", "replace")
            if e.code == 429:
                if "PerDay" in msg or "per day" in msg.lower() or "daily" in msg.lower():
                    print("daily free quota reached", flush=True); stop["quota"] = True; return None
                time.sleep(15 * (i + 1)); continue          # per-minute limit: wait and retry
            if e.code in (500, 503):
                time.sleep(10); continue
            print("HTTP", e.code, msg[:200], flush=True); return None
        except Exception:
            time.sleep(5)
    return None


def work(e):
    if stop["quota"] or time.time() > DEADLINE:
        return
    try:
        urls = imgs[e][:4]
        data = [d for d in (fetch_img(u) for u in urls) if d]
        if not data:
            return
        res = ask(data)
        if not res:
            return
        um = res.get("usageMetadata", {})
        j = json.loads(res["candidates"][0]["content"]["parts"][0]["text"])
        if isinstance(j, list):
            j = next((x for x in j if isinstance(x, dict)), {})
        results.append({"ean": e, "image_url": urls[0], "model": MODEL + ":v2:free", "result": j,
                        "in_tokens": um.get("promptTokenCount", 0), "out_tokens": um.get("candidatesTokenCount", 0)})
        stats["done"] += 1; stats["label"] += int(bool(j.get("label_visible")))
        if stats["done"] % 50 == 0:
            print(json.dumps(stats), flush=True)
    except Exception as ex:
        print("skip", e, type(ex).__name__, flush=True)


with ThreadPoolExecutor(THREADS) as ex:
    list(ex.map(work, todo))
with gzip.open(out, "wt", encoding="utf-8") as f:
    for r in results:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(json.dumps({"final": stats, "quota_hit": stop["quota"], "written": len(results)}))
