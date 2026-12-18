# Architecture

```
sources (store sites/APIs) --GitHub Actions crawlers--> raw JSONL.gz (GitHub Releases, free)
        |                                                   |
        |                                    loader (Actions) v
        |                              DigitalOcean Postgres, schema `cpdb`
        |                                                   |
        +-- product photos (links only) ---> label reader (Gemini) -> ingredients / nutrition / seals
                                            thumbnails ---> Cloudflare R2 bucket (4th fallback)
backup: every release asset mirrored to the owner's D: drive
```

## Stages
1. **Crawl** (`crawler/`): one crawler per platform. `vtex.py` covers every VTEX store (Éxito group and many others). Output: one JSON line per SKU with source ids, EAN barcode, name, brand, categories, link, image URLs, description, specs, price.
2. **Raw storage**: GitHub Release `raw-YYYYMMDD-<run>` per crawl run (assets ≤2 GB each, free, public).
3. **Merge** by EAN barcode into one product record; keep every source listing.
4. **Label reading**: Gemini reads back-label photos for ingredients, nutrition table, warning seals (only where text is missing).
5. **Images**: `image_1..3` = best 3 working links from different sources (fallback chain), `image_4` = R2 thumbnail.
6. **Backup**: all raw files + DB dumps synced to D:\Rodo\Projects\ColombiaProductDB.

## Database (Postgres schema `cpdb`) - planned
- `products(ean pk, name, brand, quantity, category, ingredients, nutrition jsonb, seals text[], img1, img2, img3, img_r2, updated_at)`
- `listings(source, source_sku_id, ean, name, brand, link, images text[], price_cop, specs jsonb, crawled_at, pk(source, source_sku_id))`
- `sources(id, base, platform, status, last_crawl, skus)`
- `label_reads(ean, image_url, model, result jsonb, cost_tokens, read_at)`

## Free-tier guard rails
- R2 free tier: 10 GB stored, 1M writes, 10M reads per month. Thumbnails ~8 KB WebP; writes rate-limited to stay under 1M/month.
- Postgres target < 5 GB for this schema.
- Public repo => unlimited Actions minutes; each job ≤ 6 h.
