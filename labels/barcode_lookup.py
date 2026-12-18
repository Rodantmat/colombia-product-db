"""Barcode -> product facts via Gemini with Google Search grounding (text only, no images).
Every answer must carry the web sources it used; answers without sources, or whose sources don't mention the
barcode or the product name, are marked unverified. Usage: python barcode_lookup.py out.json EAN [EAN ...]
"""
import json, os, sys, time, urllib.error, urllib.request

KEY = os.environ["GEMINI_API_KEY"]
MODEL = os.environ.get("MODEL", "gemini-3.1-flash-lite")
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

PROMPT = """Barcode (GTIN/EAN/UPC): {ean}. The product is sold in Colombia.
Use Google Search to find THIS exact barcode (search the number itself, retailer pages, the manufacturer site,
Open Food Facts, INVIMA). Only report facts you found on a page about this exact product. Never estimate.
Return ONLY JSON:
{{"found": true/false, "name": "...", "brand": "...", "net_quantity": "...", "category": "...",
 "ingredients": "exact ingredient list as printed, in the original language, or null",
 "allergens": "contains / may contain statements or null",
 "nutrition_per_100": {{"energy_kcal":n,"fat_g":n,"saturated_fat_g":n,"trans_fat_g":n,"carbohydrates_g":n,"fiber_g":n,
                        "sugars_g":n,"added_sugars_g":n,"protein_g":n,"sodium_mg":n}} or null,
 "nutrition_per_serving": {{...same keys...}} or null, "serving_size": "...",
 "registro_sanitario": "...", "warning_seals": ["exceso en ..."],
 "sources": ["url where each fact was found"], "confidence": "high/medium/low"}}"""


def ask(ean):
    body = {"contents": [{"parts": [{"text": PROMPT.format(ean=ean)}]}], "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0}}
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read()[:300]
            if e.code in (429, 500, 503):
                time.sleep(15 * (i + 1)); continue
            return {"error": f"HTTP {e.code} {msg}"}
    return {"error": "retries exhausted"}


out = []
for ean in sys.argv[2:]:
    res = ask(ean)
    rec = {"ean": ean}
    if "error" in res:
        rec["error"] = res["error"]
    else:
        cand = res["candidates"][0]
        txt = "".join(p.get("text", "") for p in cand["content"].get("parts", []))
        t = txt.strip()
        if t.startswith("```"):
            t = t.strip("`").split("\n", 1)[1].rsplit("```", 1)[0] if "\n" in t else t
        try:
            j = json.loads(t[t.find("{"): t.rfind("}") + 1])
        except Exception:
            j = {"parse_error": True, "raw": txt[:800]}
        gm = cand.get("groundingMetadata", {})
        rec.update(j)
        rec["search_queries"] = gm.get("webSearchQueries", [])
        rec["grounding_urls"] = [c.get("web", {}).get("uri") for c in gm.get("groundingChunks", [])][:10]
        rec["grounding_titles"] = [c.get("web", {}).get("title") for c in gm.get("groundingChunks", [])][:10]
        um = res.get("usageMetadata", {})
        rec["tokens"] = [um.get("promptTokenCount"), um.get("candidatesTokenCount"), um.get("thoughtsTokenCount")]
        rec["verified"] = bool(rec["grounding_urls"]) and j.get("found") is True
    out.append(rec)
    print(json.dumps({k: rec.get(k) for k in ("ean", "found", "name", "brand", "verified", "search_queries")}, ensure_ascii=False), flush=True)
    time.sleep(2)
json.dump(out, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
print("queries used:", sum(len(r.get("search_queries", [])) for r in out))
