# User profiles and product flags

Every product gets flags in `cpdb.product_flags.flags` (jsonb `{key: [status, [reasons]]}`), computed by `scoring/flags.py`
(rules version in `version`) from ingredients (stores, OFF, label photos), label claims/certifications, OFF tags, INVIMA
group, normalized nutrition (`cpdb.nutrition_100`) and Colombian seals (`cpdb.seals_final`).
Consumer information only, not medical advice.

## Layers (account settings — `cpdb.profile_options` lists every option with its Spanish label)
1. **Diets / preferences** (`d_*`): vegan, vegetarian (lacto/ovo), pescatarian, no red meat, no pork, halal, kosher, jain,
   gluten-free, dairy-free, keto, low-carb, paleo, Whole30, Mediterranean, DASH, low sodium/sugar/fat, sugar-free,
   no sweeteners, high protein/fiber, low FODMAP, alcohol-free, organic, non-GMO, palm-oil-free, no ultra-processed,
   no seed oils; cosmetics: vegan, cruelty-free, fragrance/paraben/sulfate/silicone/mineral-oil free, "clean beauty".
   Status: yes (certified/claimed) · likely · caution · no · unknown. Halal/kosher/organic/cruelty-free are only "yes" with a claim.
2. **Allergies** (`al_*`, strict — contains AND traces warn): gluten, crustaceans, eggs, fish, peanuts, soy, milk, tree nuts,
   celery, mustard, sesame, sulphites, lupin, molluscs, corn, coconut, latex-fruit; cosmetics: 26 EU fragrance allergens,
   MI/MCI, formaldehyde releasers, parabens, PPD, lanolin, nickel, propylene glycol, cocamidopropyl betaine.
   **Intolerances** (`in_*`, softer): lactose (detects lactose-free/lactase), non-celiac gluten, fructose, polyols, histamine,
   sulphites, caffeine, MSG, artificial colours (Southampton), tartrazine, benzoates, nitrites, FODMAP, spicy, alcohol.
   Status: contains · traces · reduced · free (claimed) · not_detected · unknown.
3. **Conditions** (`c_*`, need `health_consent`): diabetes, hypertension, high cholesterol, heart disease, kidney disease,
   gout, celiac, PKU, IBS, GERD, overweight, fatty liver, pregnancy, breastfeeding, infants <1, young children, ADHD (colours),
   migraine, osteoporosis, anxiety/insomnia, asthma; skin (personal care & cleaning): atopic dermatitis/eczema, contact
   dermatitis, psoriasis, rosacea, acne, sensitive skin, photosensitivity, seborrheic dermatitis.
   Status: avoid · caution · ok · unknown.

## Using it
- `cpdb.user_profiles(user_id, diets[], allergies[], intolerances[], conditions[], health_consent, ...)`
- `SELECT * FROM cpdb.profile_warnings('<ean>', '<user_id>')` → one row per selected option with level
  danger / warning / notice / check / ok and the reasons (matched ingredients, nutrients, claims).
- Health conditions are sensitive personal data under Colombian Ley 1581/2012: store only with explicit consent
  (`health_consent`), which `profile_warnings` enforces.

## Known limits (v1)
Keyword rules on ingredient text: an "unknown" means no ingredient list yet. "likely" is not a certification.
Nutrition-based diets need per-100 g data (growing via label reading). Rules are tuned on Colombian Spanish labels.
