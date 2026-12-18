"""Sitemap + JSON-LD crawler for non-VTEX stores and brand sites that publish product pages with schema.org data.

Usage: python crawler/sitemap_jsonld.py <source_id> <sitemap_url> <url_regex> <out.jsonl.gz> [max_pages]
Fetches the sitemap (and nested sitemaps), keeps product URLs matching url_regex, fetches each page
politely (~1 req/s) and reads the schema.org Product JSON-LD: gtin/gtin13/gtin8, name, brand, image, category, price.
"""
import gzip, json, re, sys, time
from datetime import datetime, timezone
import requests

source, smap, rx, out = sys.argv[1], sys.argv[2], re.compile(sys.argv[3]), sys.argv[4]
MAX = int(sys.argv[5]) if len(sys.argv) > 5 else 100000
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (compatible; colombia-product-db/1.0; +https://github.com/Rodantmat/colombia-product-db)"})


def get(u, verbose=False):
    for i in range(4):
        try:
            r = S.get(u, timeout=40)
            if verbose:
                print(f"GET {u} -> {r.status_code} {r.headers.get('content-type')} {r.content[:200]!r}", flush=True)
            if r.status_code == 200:
                return r
            if r.status_code in (429, 500, 502, 503):
                time.sleep(10 * (i + 1)); continue
            return None
        except requests.RequestException:
            time.sleep(5)
    return None


def locs(u, depth=0):
    r = get(u, verbose=(depth == 0))
    if not r:
        return []
    txt = r.content
    if u.endswith(".gz"):
        txt = gzip.decompress(txt)
    found = re.findall(rb"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]]+?)\s*(?:\]\]>)?\s*</loc>", txt)
    urls = []
    for f in found:
        f = f.decode()
        if (".xml" in f.split("?")[0] or "sitemap" in f.lower()) and depth < 2:
            urls += locs(f, depth + 1)
        else:
            urls.append(f)
    return urls


def products(html):
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            d = json.loads(m.group(1).strip())
        except ValueError:
            continue
        stack = d if isinstance(d, list) else [d]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                if "@graph" in x:
                    stack += x["@graph"]
                t = x.get("@type")
                if t == "Product" or (isinstance(t, list) and "Product" in t):
                    yield x


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def gallery(html, page, imgs):
    """Add every product-gallery image on the page (Magento media/catalog, Shopify cdn) - back/label shots feed our own OCR.
    One URL per distinct file name, keeping the largest-looking cache variant."""
    from urllib.parse import urljoin
    seen, out = {}, []
    for x in list(imgs) + re.findall(r'(?:https?:)?//[^"' + "'" + r'\s)]+?/media/catalog/product/[^"' + "'" + r'\s)?]+\.(?:jpe?g|png|webp)', html, re.I) \
            + re.findall(r'(?:https?:)?//cdn\.shopify\.com/[^"' + "'" + r'\s)?]+\.(?:jpe?g|png|webp)', html, re.I):
        if not x:
            continue
        x = urljoin(page, x if not x.startswith("//") else "https:" + x)
        key = x.rsplit("/", 1)[-1].lower()
        if "placeholder" in key or "logo" in key:
            continue
        if key not in seen:
            seen[key] = len(out); out.append(x)
    return out[:12]


urls = [u for u in locs(smap) if rx.search(u)][:MAX]
print(f"[{source}] {len(urls)} product URLs", flush=True)
n = ean_n = 0
now = datetime.now(timezone.utc).isoformat(timespec="seconds")
with gzip.open(out, "wt", encoding="utf-8") as f:
    for i, u in enumerate(urls):
        r = get(u)
        time.sleep(1.0)
        if not r:
            continue
        for p in products(r.text):
            code = str(p.get("gtin13") or p.get("gtin") or p.get("gtin12") or p.get("gtin8") or p.get("gtin14") or "").strip()
            if not code:
                m = re.search(r"(?:UPC|EAN|GTIN|C[oó]digo de barras)\s*:?\s*(\d{8,14})\b", plain(r.text), re.I)
                code = m.group(1) if m else ""
            img = p.get("image")
            imgs = img if isinstance(img, list) else ([img] if img else [])
            imgs = [x.get("url") if isinstance(x, dict) else x for x in imgs]
            imgs = gallery(r.text, u, imgs)
            br = p.get("brand"); br = br.get("name") if isinstance(br, dict) else br
            off = p.get("offers"); off = off[0] if isinstance(off, list) and off else off
            price = off.get("price") if isinstance(off, dict) else None
            cat = p.get("category")
            rec = {"source": source, "source_sku_id": str(p.get("sku") or u), "source_product_id": str(p.get("productID") or p.get("sku") or ""),
                   "ean": code or None, "name": p.get("name"), "brand": br,
                   "categories": [cat] if isinstance(cat, str) else (cat or []), "link": u, "images": [x for x in imgs if x],
                   "description": p.get("description"), "specs": {k: p.get(k) for k in ("weight", "size", "material") if p.get(k)},
                   "measurement_unit": None, "unit_multiplier": None, "price_cop": price, "seller": source, "crawled_at": now}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1; ean_n += int(bool(code))
            break
        if (i + 1) % 200 == 0:
            print(f"[{source}] {i+1}/{len(urls)} pages, {n} products, {ean_n} with barcode", flush=True)
stats = {"source": source, "base": smap, "categories": 0, "skus": n, "with_ean": ean_n, "finished_at": now}
print(json.dumps(stats)); json.dump(stats, open(out + ".stats.json", "w"))
