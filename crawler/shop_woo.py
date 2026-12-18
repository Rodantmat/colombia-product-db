"""Crawler for Shopify and WooCommerce stores (public storefront APIs), ~1 request/second.

Shopify:     /products.json?limit=250&page=N  (list)  +  /products/<handle>.json (barcode per variant)
WooCommerce: /wp-json/wc/store/v1/products?per_page=100&page=N  (EAN often in sku)
Usage: python crawler/shop_woo.py <shopify|woocommerce> <source_id> <base> <out.jsonl.gz> [sku_is_ean]
"""
import gzip, json, re, sys, time
from datetime import datetime, timezone
import requests

kind, source, base, out = sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/"), sys.argv[4]
SKU_EAN = len(sys.argv) > 5 and sys.argv[5].lower() == "true"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (compatible; colombia-product-db/1.0; +https://github.com/Rodantmat/colombia-product-db)",
                  "Accept": "application/json"})
now = datetime.now(timezone.utc).isoformat(timespec="seconds")


def get(u):
    for i in range(4):
        try:
            r = S.get(u, timeout=40)
            time.sleep(1.0)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503):
                time.sleep(15 * (i + 1)); continue
            print("HTTP", r.status_code, u, flush=True); return None
        except (requests.RequestException, ValueError):
            time.sleep(5)
    return None


def gtin(x):
    x = re.sub(r"\D", "", str(x or ""))
    return x if 8 <= len(x) <= 14 else None


n = ne = 0
with gzip.open(out, "wt", encoding="utf-8") as f:
    page = 1
    while True:
        if kind == "shopify":
            data = get(f"{base}/products.json?limit=250&page={page}")
            items = (data or {}).get("products") or []
        else:
            data = get(f"{base}/wp-json/wc/store/v1/products?per_page=100&page={page}")
            items = data or []
        if not items:
            break
        for p in items:
            if kind == "shopify":
                full = get(f"{base}/products/{p['handle']}.json") or {}
                full = full.get("product") or p
                imgs = [i.get("src") for i in full.get("images") or [] if i.get("src")]
                for v in full.get("variants") or []:
                    code = gtin(v.get("barcode"))
                    rec = {"source": source, "source_sku_id": str(v.get("id")), "source_product_id": str(full.get("id")),
                           "ean": code, "name": full.get("title") + ("" if v.get("title") in (None, "Default Title") else f" - {v.get('title')}"),
                           "brand": full.get("vendor"), "categories": [full.get("product_type")] if full.get("product_type") else [],
                           "link": f"{base}/products/{full.get('handle')}", "images": imgs,
                           "description": re.sub(r"<[^>]+>", " ", full.get("body_html") or "").strip() or None,
                           "specs": {"tags": full.get("tags")}, "measurement_unit": None, "unit_multiplier": None,
                           "price_cop": v.get("price"), "seller": source, "crawled_at": now}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1; ne += int(bool(code))
            else:
                code = gtin(p.get("sku")) if SKU_EAN else None
                pr = (p.get("prices") or {})
                price = None
                if pr.get("price"):
                    price = int(pr["price"]) / (10 ** int(pr.get("currency_minor_unit") or 0))
                rec = {"source": source, "source_sku_id": str(p.get("id")), "source_product_id": str(p.get("id")), "ean": code,
                       "name": p.get("name"), "brand": None, "categories": [c.get("name") for c in p.get("categories") or []],
                       "link": p.get("permalink"), "images": [i.get("src") for i in p.get("images") or [] if i.get("src")],
                       "description": re.sub(r"<[^>]+>", " ", p.get("description") or "").strip() or None,
                       "specs": {"sku": p.get("sku")}, "measurement_unit": None, "unit_multiplier": None,
                       "price_cop": price, "seller": source, "crawled_at": now}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1; ne += int(bool(code))
        print(f"[{source}] page {page}: {n} items, {ne} with barcode", flush=True)
        page += 1
stats = {"source": source, "base": base, "categories": 0, "skus": n, "with_ean": ne, "finished_at": now}
print(json.dumps(stats)); json.dump(stats, open(out + ".stats.json", "w"))
