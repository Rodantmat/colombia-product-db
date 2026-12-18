# Owner's original directives (Rodo, 2026-12-18)

Re-read every hour; all work must stay aligned with this file.

1. Build our own database of Colombian grocery products: **food, personal care and cleaning** (everything a supermarket sells in those areas). Aim for **millions of products if possible**; minimum coverage like Yuka in the US, and go further.
2. Use **all possible sources** on the internet (supermarkets, discounters, pharmacies, wholesalers, delivery apps, brand sites). Éxito, Ara, Olímpica are only examples. No scanning product by product and no waiting for crowd contributions.
3. Gather **all data and photos**: barcode, name, brand, categories, ingredients, nutrition facts, warning seals, and anything else important.
4. Storage must be **free**:
   - Code + docs: public GitHub repo `Rodantmat/colombia-product-db` (free Actions minutes).
   - Facts: his DigitalOcean database, staying under ~5 GB.
   - Photos: never stored in the database, only links. **Each product keeps 3 photo link sources, each falling back to the next, plus Cloudflare R2 ("D2") thumbnails as the 4th fallback**, kept inside the free tier.
   - A **full backup copy on his computer** (D: drive) that he can upload elsewhere.
5. Stay within his paid plans: Cloudflare $5/month, GitHub $4/month, no extra costs. Gemini runs on his Paid Tier 2 billing account (usage is billed; measure cost before big runs).
6. After the ingredient/nutrition database exists: internal scoring and app features (later phase).
7. Work **continuously and autonomously**: create tasks, schedule checks, never stop; answer reports when asked but keep working. Document all structure, work, data, sources and specifics. **Realign with this file and the docs every hour.**
8. Claude may create structure, configs, tokens, keys and secrets through his logged-in Chrome or APIs (GitHub, Cloudflare, DigitalOcean).
