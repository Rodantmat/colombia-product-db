"""Per-product profile flags: diets, allergens, intolerances, health conditions (food), skin conditions (personal care)
and household-product sensitivities. Rule-based, Spanish-first (Colombian labels) with English/INCI terms.

Status vocabulary (kept short because one row is stored per product):
  diets / preferences : yes (certified or claimed) | likely (nothing conflicting found in a full ingredient list)
                        | caution (ambiguous ingredient) | no | unknown
  allergens           : contains | traces | free (claimed) | not_detected | unknown
  intolerances        : contains | traces | reduced | free | not_detected | unknown
  conditions          : avoid | caution | ok | unknown
Every non-unknown status carries reasons (matched ingredient / claim / nutrient), so the app can always explain a flag.
This is consumer information, not medical advice.
"""
import re
import unicodedata

VERSION = "flags-v1-2026-12-18"


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s)


def rx(terms):
    """Compile a list of (accent-free) phrases into one word-boundary regex."""
    parts = sorted({t for t in terms if t}, key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(t).replace(r"\ ", r"[\s-]*") for t in parts) + r")(?![a-z0-9])")


def enums(*codes):
    """E-number / INS patterns, e.g. enums('102','951') matches E102, E-102, INS 102, (102)."""
    return [f"e{c}" for c in codes] + [f"e {c}" for c in codes] + [f"ins {c}" for c in codes] + [f"ins{c}" for c in codes]


# --------------------------------------------------------------------------------------------------------------
# Phrases removed before matching so they cannot trigger false positives
EXCLUDE = [
    "leche de coco", "leche de almendras", "leche de almendra", "leche de soya", "leche de soja", "leche de avena",
    "leche de arroz", "leche vegetal", "bebida vegetal", "mantequilla de mani", "mantequilla de cacao", "manteca de cacao",
    "crema de mani", "crema de cacao", "acido lactico", "lactato", "lactobacillus", "lactobacilos", "bacterias lacticas",
    "fermentos lacticos", "nuez moscada", "trigo sarraceno", "sin gluten", "libre de gluten", "gluten free", "sin lactosa",
    "libre de lactosa", "sin leche", "libre de leche", "sin huevo", "sin azucar", "sin azucar anadida", "cocoa butter",
    "coconut milk", "almond milk", "peanut butter", "lactic acid", "sodium lactate", "buckwheat", "nutmeg",
    "huevo de chocolate", "sin mani", "libre de mani", "jabon de leche", "milk of magnesia",
]
EXCLUDE_RX = rx(EXCLUDE)
TRACES_SPLIT = re.compile(r"(puede contener|podria contener|contiene trazas|trazas de|puede tener trazas|elaborad[oa] en (una )?"
                          r"(planta|linea|fabrica|instalacion)|procesad[oa] en (una )?(planta|linea)|may contain|traces of)")

# ---------------------------------- ALLERGENS (Colombia Res. 5109/2005 + Res. 810/2021, EU Reg. 1169/2011 Annex II)
ALLERGENS = {
    "gluten": dict(label_es="Gluten (trigo, cebada, centeno, avena)", terms=[
        "trigo", "harina de trigo", "gluten", "cebada", "centeno", "espelta", "kamut", "triticale", "malta", "extracto de malta",
        "jarabe de malta", "semola", "salvado de trigo", "germen de trigo", "seitan", "cuscus", "bulgur", "cerveza", "avena",
        "wheat", "barley", "rye", "spelt", "malt", "oat", "oats", "triticum", "hordeum", "secale", "avena sativa"],
        off=["en:gluten"]),
    "crustaceans": dict(label_es="Crustáceos", terms=["camaron", "camarones", "langostino", "langostinos", "langosta", "cangrejo",
        "jaiba", "crustaceo", "crustaceos", "krill", "shrimp", "prawn", "crab", "lobster"], off=["en:crustaceans"]),
    "eggs": dict(label_es="Huevo", terms=["huevo", "huevos", "clara de huevo", "yema", "yema de huevo", "ovoalbumina", "albumina de huevo",
        "lisozima", "mayonesa", "merengue", "egg", "eggs", "egg white", "egg yolk", "ovalbumin", "lysozyme"] + enums("1105"),
        off=["en:eggs"]),
    "fish": dict(label_es="Pescado", terms=["pescado", "atun", "salmon", "sardina", "sardinas", "bacalao", "anchoa", "anchoas",
        "merluza", "tilapia", "trucha", "arenque", "caballa", "bagre", "mojarra", "aceite de pescado", "gelatina de pescado",
        "colageno marino", "surimi", "fish", "tuna", "cod", "anchovy", "fish oil", "fish gelatin"], off=["en:fish"]),
    "peanuts": dict(label_es="Maní", terms=["mani", "cacahuate", "cacahuete", "aceite de mani", "peanut", "peanuts", "arachis",
        "arachis hypogaea", "groundnut"], off=["en:peanuts"]),
    "soy": dict(label_es="Soya", terms=["soya", "soja", "lecitina de soya", "lecitina de soja", "proteina de soya", "proteina de soja",
        "tofu", "salsa de soya", "salsa de soja", "edamame", "miso", "tempeh", "soy", "soybean", "glycine soja", "glycine max"],
        off=["en:soybeans"], refined=["aceite de soya", "aceite de soja", "aceite vegetal de soya", "soybean oil", "glycine soja oil"]),
    "milk": dict(label_es="Leche y derivados", terms=["leche", "lacteo", "lacteos", "lactosa", "suero de leche", "lactosuero", "suero lacteo",
        "caseina", "caseinato", "caseinato de sodio", "mantequilla", "crema de leche", "nata", "queso", "quesos", "yogur", "yogurt",
        "kumis", "arequipe", "dulce de leche", "leche en polvo", "solidos lacteos", "solidos de leche", "ghee", "kefir",
        "lactoalbumina", "lactoglobulina", "proteina de leche", "proteina lactea", "whey", "milk", "butter", "cheese", "cream",
        "lactose", "casein", "yogurt", "buttermilk", "milk powder", "lac", "lactis proteinum"], off=["en:milk"]),
    "tree_nuts": dict(label_es="Frutos secos (nueces)", terms=["almendra", "almendras", "nuez", "nueces", "avellana", "avellanas",
        "maranon", "maranones", "anacardo", "castana", "castanas", "pistacho", "pistachos", "macadamia", "pecana", "nuez de brasil",
        "nuez del brasil", "almond", "hazelnut", "cashew", "walnut", "pecan", "pistachio", "brazil nut", "prunus amygdalus",
        "prunus amygdalus dulcis", "corylus avellana", "juglans regia", "macadamia ternifolia", "butyrospermum"], off=["en:nuts"]),
    "celery": dict(label_es="Apio", terms=["apio", "celery", "celeriac"], off=["en:celery"]),
    "mustard": dict(label_es="Mostaza", terms=["mostaza", "mustard"], off=["en:mustard"]),
    "sesame": dict(label_es="Ajonjolí / sésamo", terms=["ajonjoli", "sesamo", "tahini", "tahin", "sesame", "sesamum indicum"],
        off=["en:sesame-seeds"]),
    "sulphites": dict(label_es="Sulfitos", terms=["sulfito", "sulfitos", "metabisulfito", "bisulfito", "dioxido de azufre",
        "anhidrido sulfuroso", "sulphite", "sulfite", "sulphites", "sulfur dioxide", "sodium metabisulfite"]
        + enums("220", "221", "222", "223", "224", "225", "226", "227", "228"), off=["en:sulphur-dioxide-and-sulphites"]),
    "lupin": dict(label_es="Altramuz / chocho", terms=["altramuz", "lupino", "chocho", "chochos", "lupin", "lupine"], off=["en:lupin"]),
    "molluscs": dict(label_es="Moluscos", terms=["calamar", "pulpo", "mejillon", "mejillones", "almeja", "almejas", "ostra", "ostras",
        "ostion", "caracol", "molusco", "moluscos", "vieira", "squid", "octopus", "mussel", "clam", "oyster", "scallop"],
        off=["en:molluscs"]),
    "corn": dict(label_es="Maíz", terms=["maiz", "almidon de maiz", "fecula de maiz", "harina de maiz", "jarabe de maiz", "maicena",
        "aceite de maiz", "corn", "cornstarch", "zea mays"], off=[]),
    "coconut": dict(label_es="Coco", terms=["coco", "aceite de coco", "leche de coco", "coconut", "cocos nucifera"], off=[], noexclude=True),
    "latex_fruits": dict(label_es="Látex / frutas del síndrome látex-fruta", terms=["latex", "caucho natural", "hevea brasiliensis",
        "kiwi", "aguacate", "banano", "castana"], off=[]),
}
ALLERGEN_NOTE = {"soy": "aceite de soya altamente refinado: normalmente tolerado, consulte a su médico"}

# ---------------------------------- INTOLERANCES / SENSITIVITIES
SOUTHAMPTON = enums("102", "104", "110", "122", "124", "129") + ["tartrazina", "amarillo de quinolina", "amarillo ocaso", "amarillo crepusculo",
    "azorrubina", "carmoisina", "rojo ponceau", "ponceau 4r", "rojo allura", "rojo 40", "amarillo 5", "amarillo 6", "tartrazine",
    "sunset yellow", "allura red", "carmoisine", "quinoline yellow", "ci 19140", "ci 15985", "ci 16035", "ci 16255", "ci 14720", "ci 47005"]
POLYOLS = ["sorbitol", "manitol", "xilitol", "maltitol", "isomalt", "isomaltitol", "eritritol", "lactitol", "jarabe de maltitol",
           "polioles", "sorbitol", "mannitol", "xylitol", "erythritol"] + enums("420", "421", "953", "965", "966", "967", "968")
INTOLERANCES = {
    "lactose": dict(label_es="Lactosa", via="milk", reduced=["deslactosad", "sin lactosa", "libre de lactosa", "0% lactosa",
        "lactasa", "lactose free", "baja en lactosa", "reducida en lactosa"]),
    "gluten_sensitivity": dict(label_es="Sensibilidad al gluten (no celíaca)", via="gluten"),
    "fructose": dict(label_es="Fructosa (malabsorción)", terms=["fructosa", "jarabe de maiz alto en fructosa", "jarabe de alta fructosa",
        "jarabe de fructosa", "jarabe de agave", "miel", "miel de abejas", "concentrado de jugo", "jugo concentrado", "pulpa de fruta",
        "fructose", "high fructose corn syrup", "agave syrup", "honey"] + POLYOLS),
    "polyols": dict(label_es="Polialcoholes (sorbitol, xilitol…)", terms=POLYOLS),
    "histamine": dict(label_es="Histamina", terms=["vino", "cerveza", "vinagre", "salsa de soya", "salsa de soja", "salsa inglesa",
        "anchoa", "anchoas", "atun", "sardina", "caballa", "queso madurado", "parmesano", "queso parmesano", "cheddar", "gouda",
        "salami", "chorizo", "jamon serrano", "embutido curado", "curado", "fermentado", "chucrut", "kimchi", "miso", "tempeh",
        "cacao", "chocolate", "fresa", "espinaca", "tomate", "extracto de levadura", "wine", "beer", "vinegar", "soy sauce"]),
    "sulphites": dict(label_es="Sulfitos", via="sulphites"),
    "caffeine": dict(label_es="Cafeína", terms=["cafe", "cafeina", "extracto de cafe", "guarana", "te negro", "te verde", "te rojo",
        "yerba mate", "mate", "extracto de te", "nuez de cola", "cola", "energizante", "caffeine", "coffee", "green tea",
        "black tea", "guarana", "paullinia cupana", "camellia sinensis"]),
    "msg_glutamate": dict(label_es="Glutamato (MSG)", terms=["glutamato monosodico", "glutamato", "extracto de levadura",
        "levadura autolizada", "proteina hidrolizada", "proteina vegetal hidrolizada", "monosodium glutamate", "yeast extract",
        "hydrolyzed protein"] + enums("620", "621", "622", "623", "624", "625")),
    "artificial_colours": dict(label_es="Colorantes artificiales (grupo Southampton)", terms=SOUTHAMPTON + enums("127", "129", "133", "151", "155")
        + ["eritrosina", "azul brillante", "negro brillante", "colorante artificial", "colorantes artificiales"]),
    "tartrazine": dict(label_es="Tartrazina (amarillo 5)", terms=enums("102") + ["tartrazina", "amarillo 5", "amarillo no 5", "tartrazine", "ci 19140"]),
    "benzoates": dict(label_es="Benzoatos", terms=["benzoato", "benzoato de sodio", "benzoato de potasio", "acido benzoico",
        "sodium benzoate", "benzoic acid"] + enums("210", "211", "212", "213")),
    "nitrites": dict(label_es="Nitritos / nitratos", terms=["nitrito", "nitrito de sodio", "nitrato", "nitrato de sodio", "nitrato de potasio",
        "sal de cura", "sal nitrada", "sodium nitrite", "nitrate"] + enums("249", "250", "251", "252")),
    "fodmap": dict(label_es="FODMAP (colon irritable)", terms=["cebolla", "ajo", "cebolla en polvo", "ajo en polvo", "inulina",
        "fructooligosacaridos", "fos", "oligofructosa", "achicoria", "raiz de achicoria", "frijol", "frijoles", "garbanzo", "garbanzos",
        "lenteja", "lentejas", "arveja", "manzana", "pera", "mango", "sandia", "miel", "jarabe de agave", "fructosa", "jarabe de maiz alto en fructosa",
        "trigo", "centeno", "cebada", "lactosa", "leche", "onion", "garlic", "inulin", "chicory"] + POLYOLS),
    "spicy_capsaicin": dict(label_es="Picante (capsaicina)", terms=["aji", "chile", "jalapeno", "habanero", "cayena", "chipotle", "pimienta de cayena",
        "capsaicina", "paprika picante", "chili", "capsicum"]),
    "alcohol_food": dict(label_es="Alcohol en alimentos", terms=["alcohol", "alcohol etilico", "licor", "ron", "brandy", "vino", "cerveza",
        "aguardiente", "whisky", "vodka", "tequila", "crema de whisky", "wine", "beer", "rum", "liqueur", "ethanol"]),
}

# ---------------------------------- DIET TERM GROUPS
MEAT = ["carne", "carnes", "res", "carne de res", "ternera", "cerdo", "carne de cerdo", "pollo", "pavo", "gallina", "pato", "cordero",
        "chivo", "conejo", "tocino", "tocineta", "panceta", "jamon", "salchicha", "salchichon", "chorizo", "mortadela", "salami",
        "pernil", "chicharron", "longaniza", "butifarra", "morcilla", "hamburguesa", "albondiga", "carne molida", "higado", "visceras",
        "callo", "mondongo", "paté", "pate", "caldo de pollo", "caldo de res", "caldo de carne", "consome", "extracto de carne",
        "grasa de res", "grasa de cerdo", "sebo", "manteca de cerdo", "manteca animal", "grasa animal", "beef", "pork", "chicken",
        "turkey", "bacon", "ham", "lard", "tallow", "meat", "chicken broth", "beef broth", "sausage", "pepperoni"]
LAND_ANIMAL_BY = ["gelatina", "grenetina", "colageno", "colageno hidrolizado", "cuajo", "cuajo animal", "sebo", "manteca de cerdo",
                  "gelatin", "collagen", "rennet", "bone broth", "caldo de huesos"] + enums("441")
FISH_SEAFOOD = ALLERGENS["fish"]["terms"] + ALLERGENS["crustaceans"]["terms"] + ALLERGENS["molluscs"]["terms"]
PORK = ["cerdo", "carne de cerdo", "tocino", "tocineta", "panceta", "jamon", "pernil", "chicharron", "manteca de cerdo", "manteca de puerco",
        "lomo de cerdo", "costilla de cerdo", "salami", "pepperoni", "pork", "bacon", "ham", "lard", "porcine"]
PORK_MAYBE = ["gelatina", "grenetina", "chorizo", "salchicha", "mortadela", "salchichon", "butifarra", "longaniza", "gelatin"]
BEE = ["miel", "miel de abejas", "cera de abejas", "propoleo", "propoleos", "jalea real", "honey", "beeswax", "cera alba", "propolis",
       "royal jelly"] + enums("901")
INSECT = ["carmin", "carmin de cochinilla", "cochinilla", "acido carminico", "goma laca", "laca", "shellac", "carmine", "cochineal",
          "carminic acid", "ci 75470"] + enums("120", "904")
OTHER_ANIMAL = ["lanolina", "lanolin", "queratina", "keratin", "escualeno de tiburon", "aceite de higado de bacalao", "seda", "silk",
                "baba de caracol", "mucina de caracol", "snail secretion filtrate", "guanina", "guanine", "isinglass", "cola de pescado",
                "vitamina d3", "colecalciferol", "omega 3 de pescado", "l cisteina", "l-cisteina", "estearina animal", "elastina", "elastin"]
ANIMAL_MAYBE = ["mono y digliceridos", "monogliceridos", "digliceridos", "estearato", "estearato de magnesio", "acido estearico",
                "glicerina", "glicerol", "lecitina", "vitamina d", "aroma natural", "saborizante natural", "sabor natural",
                "mono and diglycerides", "stearic acid", "glycerin", "squalene", "escualeno", "natural flavor"] + enums("471", "472", "422", "570", "920")
ROOT_VEG = ["papa", "papas", "cebolla", "ajo", "zanahoria", "remolacha", "jengibre", "yuca", "rabano", "nabo", "batata", "name", "arracacha",
            "potato", "onion", "garlic", "carrot", "ginger"]
GRAINS = ["trigo", "maiz", "arroz", "avena", "cebada", "centeno", "quinua", "harina", "semola", "salvado", "malta", "wheat", "corn", "rice",
          "oat", "flour", "cereal", "cereales", "almidon de maiz", "almidon de trigo"]
LEGUMES = ["soya", "soja", "frijol", "frijoles", "garbanzo", "garbanzos", "lenteja", "lentejas", "arveja", "arvejas", "haba", "habas",
           "mani", "cacahuate", "lupino", "chocho", "soy", "beans", "peanut", "lentils", "chickpea"]
REFINED_SUGARS = ["azucar", "azucar refinada", "azucar morena", "panela", "jarabe", "jarabe de maiz", "jarabe de glucosa", "glucosa",
                  "fructosa", "dextrosa", "maltodextrina", "sacarosa", "melaza", "miel", "jarabe de agave", "sugar", "syrup", "dextrose",
                  "maltodextrin", "sucrose"]
SWEETENERS = ["sucralosa", "aspartame", "aspartamo", "acesulfame", "acesulfame k", "acesulfamo", "sacarina", "ciclamato", "stevia",
              "estevia", "glucosidos de esteviol", "neotame", "advantame", "fruta del monje", "monk fruit", "sucralose", "saccharin",
              "cyclamate", "steviol glycosides"] + POLYOLS + enums("950", "951", "952", "954", "955", "957", "959", "960", "961", "962", "969")
SEED_OILS = ["aceite de soya", "aceite de soja", "aceite de canola", "aceite de girasol", "aceite de maiz", "aceite de algodon",
             "aceite vegetal", "aceites vegetales", "aceite de palma", "oleina de palma", "aceite de palmiste", "grasa vegetal",
             "margarina", "soybean oil", "canola oil", "sunflower oil", "vegetable oil", "palm oil"]
PALM = ["aceite de palma", "oleina de palma", "estearina de palma", "aceite de palmiste", "grasa de palma", "palma", "palmiste",
        "palm oil", "palm kernel", "elaeis guineensis", "sodium palmate", "palmitato"]
HYDROGENATED = ["parcialmente hidrogenad", "aceite hidrogenado", "grasa hidrogenada", "hidrogenad", "partially hydrogenated", "hydrogenated"]
ALCOHOL_BEV = ["vino", "cerveza", "licor", "ron", "aguardiente", "whisky", "vodka", "tequila", "ginebra", "brandy", "champana",
               "espumoso", "sangria", "coctel", "wine", "beer", "liqueur", "gin", "rum"]
UPF_MARKERS = ["almidon modificado", "proteina hidrolizada", "proteina aislada", "aislado de proteina", "jarabe de maiz alto en fructosa",
               "maltodextrina", "saborizante artificial", "sabor artificial", "aroma artificial", "saborizante", "saborizantes",
               "potenciador de sabor", "resaltador de sabor", "acentuador del sabor", "emulsificante", "emulsionante", "estabilizante",
               "espesante", "colorante", "edulcorante", "glutamato", "carragenina", "goma xantana", "goma guar", "polisorbato",
               "carboximetilcelulosa", "dextrosa", "jarabe de glucosa", "grasa vegetal hidrogenada", "antiespumante"]
PHOSPHATES = ["fosfato", "fosfatos", "polifosfato", "pirofosfato", "tripolifosfato", "acido fosforico", "phosphate", "phosphoric acid"] \
    + enums("338", "339", "340", "341", "343", "450", "451", "452")
POTASSIUM_ADD = ["cloruro de potasio", "potassium chloride", "sal light", "sustituto de sal"] + enums("508")
PURINES = ["higado", "rinon", "visceras", "corazon", "mollejas", "anchoa", "anchoas", "sardina", "sardinas", "arenque", "mejillon",
           "mejillones", "extracto de levadura", "levadura de cerveza", "caldo de carne", "extracto de carne", "consome", "cerveza",
           "jarabe de maiz alto en fructosa", "fructosa", "trucha", "atun", "bacalao", "camaron", "langostino"]
TYRAMINE = ["queso madurado", "parmesano", "cheddar", "gouda", "queso azul", "salami", "chorizo", "embutido curado", "jamon serrano",
            "salsa de soya", "salsa de soja", "miso", "chucrut", "kimchi", "vino", "cerveza", "extracto de levadura"]
REFLUX = ["cafe", "cafeina", "chocolate", "cacao", "menta", "hierbabuena", "peppermint", "alcohol", "aji", "chile", "picante", "jalapeno",
          "capsaicina", "limon", "naranja", "toronja", "tomate", "salsa de tomate", "ajo", "cebolla", "carbonatada", "gas carbonico",
          "dioxido de carbono", "agua carbonatada"]
HIGH_MERCURY = ["pez espada", "tiburon", "caballa rey", "blanquillo", "marlin", "atun aleta azul", "swordfish", "shark", "king mackerel"]
UNPASTEURIZED = ["sin pasteurizar", "no pasteurizad", "leche cruda", "leche sin pasteurizar", "raw milk", "unpasteurized"]
HERBS_PREGNANCY = ["regaliz", "orozuz", "ginseng", "ruda", "artemisa", "salvia", "poleo", "sen", "cascara sagrada", "aloe", "licorice",
                   "dong quai", "angelica", "hierba de san juan", "hiperico"]

# ---------------------------------- PERSONAL CARE (INCI)
FRAGRANCE = ["fragancia", "perfume", "parfum", "fragrance", "aroma", "aceite esencial", "aceites esenciales", "essential oil"]
EU_FRAGRANCE_ALLERGENS = ["amyl cinnamal", "benzyl alcohol", "cinnamyl alcohol", "citral", "eugenol", "hydroxycitronellal", "isoeugenol",
    "amylcinnamyl alcohol", "benzyl salicylate", "cinnamal", "coumarin", "geraniol", "hydroxyisohexyl 3 cyclohexene carboxaldehyde",
    "anise alcohol", "anisyl alcohol", "benzyl cinnamate", "farnesol", "butylphenyl methylpropional", "linalool", "benzyl benzoate",
    "citronellol", "hexyl cinnamal", "limonene", "d limonene", "methyl 2 octynoate", "alpha isomethyl ionone", "evernia prunastri",
    "evernia furfuracea", "oakmoss", "treemoss", "lyral", "lilial"]
ISOTHIAZOLINONES = ["methylisothiazolinone", "methylchloroisothiazolinone", "metilisotiazolinona", "metilcloroisotiazolinona", "kathon",
                    "benzisothiazolinone", "octylisothiazolinone"]
FORMALDEHYDE = ["formaldehyde", "formaldehido", "formalina", "dmdm hydantoin", "imidazolidinyl urea", "diazolidinyl urea", "quaternium 15",
                "bronopol", "2 bromo 2 nitropropane 1 3 diol", "sodium hydroxymethylglycinate", "methenamine", "glyoxal", "polyoxymethylene urea"]
PARABENS = ["paraben", "parabeno", "parabenos", "methylparaben", "ethylparaben", "propylparaben", "butylparaben", "isobutylparaben",
            "isopropylparaben", "metilparabeno", "propilparabeno", "butilparabeno", "etilparabeno"]
SULFATES = ["sodium lauryl sulfate", "sodium laureth sulfate", "ammonium lauryl sulfate", "ammonium laureth sulfate", "lauril sulfato de sodio",
            "laurilsulfato de sodio", "laureth sulfato de sodio", "lauril eter sulfato de sodio", "sodium coco sulfate", "sls", "sles"]
SLS_ONLY = ["sodium lauryl sulfate", "lauril sulfato de sodio", "laurilsulfato de sodio", "ammonium lauryl sulfate", "sls"]
DRYING_ALCOHOL = ["alcohol denat", "alcohol denaturado", "alcohol etilico", "ethanol", "sd alcohol", "isopropyl alcohol", "alcohol isopropilico"]
IRRITANT_COOLING = ["menthol", "mentol", "camphor", "alcanfor", "eucalyptus", "eucalipto", "mentha piperita", "peppermint oil", "hamamelis",
                    "witch hazel", "hamamelis virginiana"]
AHA_BHA = ["glycolic acid", "acido glicolico", "lactic acid", "mandelic acid", "salicylic acid", "acido salicilico", "betaine salicylate"]
RETINOIDS = ["retinol", "retinyl palmitate", "palmitato de retinilo", "retinaldehyde", "retinal", "tretinoin", "tretinoina", "adapalene",
             "isotretinoin", "hydroxypinacolone retinoate", "retinyl acetate"]
PREG_COSMETIC_AVOID = RETINOIDS + ["hydroquinone", "hidroquinona", "benzophenone 3", "oxybenzone", "oxibenzona"] + FORMALDEHYDE
PREG_COSMETIC_CAUTION = ["salicylic acid", "acido salicilico", "thioglycolate", "tioglicolato", "tea tree", "melaleuca alternifolia",
                         "aceite de arbol de te", "homosalate", "octinoxate", "ethylhexyl methoxycinnamate"]
COMEDOGENIC = ["cocos nucifera oil", "coconut oil", "aceite de coco", "theobroma cacao seed butter", "cocoa butter", "manteca de cacao",
               "isopropyl myristate", "isopropyl palmitate", "isopropyl isostearate", "myristyl myristate", "laureth 4", "oleth 3",
               "acetylated lanolin", "lanolin", "lanolina", "wheat germ oil", "triticum vulgare germ oil", "algae extract", "carrageenan",
               "decyl oleate", "ethylhexyl palmitate", "octyl palmitate", "isocetyl stearate", "butyl stearate", "myristyl lactate",
               "sodium lauryl sulfate", "linseed oil", "soybean oil", "glycine soja oil", "shea butter"]
PPD = ["p phenylenediamine", "phenylenediamine", "parafenilendiamina", "toluene 2 5 diamine", "ppd"]
ENDOCRINE = ["triclosan", "triclocarban", "propylparaben", "butylparaben", "isobutylparaben", "benzophenone 3", "oxybenzone", "bha",
             "butylated hydroxyanisole", "dibutyl phthalate", "diethyl phthalate", "phthalate", "ftalato", "cyclotetrasiloxane",
             "homosalate", "octinoxate", "ethylhexyl methoxycinnamate", "4 methylbenzylidene camphor"]
SILICONES = ["dimethicone", "dimeticona", "cyclopentasiloxane", "cyclomethicone", "amodimethicone", "cyclohexasiloxane", "siloxane",
             "silicona", "dimethiconol", "phenyl trimethicone"]
MINERAL_OIL = ["paraffinum liquidum", "mineral oil", "aceite mineral", "petrolatum", "vaselina", "petroleum jelly", "parafina", "paraffin"]
BABY_AVOID = ISOTHIAZOLINONES + ["camphor", "alcanfor", "menthol", "mentol", "eucalyptus", "eucalipto", "alcohol denat"]
NICKEL = ["nickel", "niquel"]

# ---------------------------------- HOUSEHOLD / CLEANING
RESPIRATORY = ["aerosol", "spray", "atomizador", "amoniaco", "ammonia", "hipoclorito", "hipoclorito de sodio", "cloro", "blanqueador",
               "sodium hypochlorite", "benzalkonium chloride", "cloruro de benzalconio", "amonio cuaternario", "quaternary ammonium",
               "acido clorhidrico", "acido muriatico", "hydrochloric acid", "solvente", "thinner", "trementina"] + FRAGRANCE
CORROSIVE = ["hidroxido de sodio", "soda caustica", "sodium hydroxide", "hidroxido de potasio", "potassium hydroxide", "acido clorhidrico",
             "acido muriatico", "hipoclorito", "acido sulfurico", "acido fosforico", "corrosivo"]

CLAIMS = {
    "vegan": ["vegano", "vegana", "vegan", "100% vegetal", "plant based", "certified vegan", "en:vegan", "en:vegan-society"],
    "vegetarian": ["vegetariano", "vegetariana", "vegetarian", "en:vegetarian"],
    "gluten_free": ["sin gluten", "libre de gluten", "gluten free", "sin tacc", "en:no-gluten", "en:gluten-free", "espiga barrada"],
    "lactose_free": ["sin lactosa", "libre de lactosa", "deslactosad", "0% lactosa", "lactose free", "en:no-lactose", "en:lactose-free"],
    "dairy_free": ["sin leche", "libre de leche", "sin lacteos", "libre de lacteos", "dairy free", "en:no-milk", "en:dairy-free"],
    "kosher": ["kosher", "en:kosher", "parve", "pareve", "ou kosher"],
    "halal": ["halal", "en:halal"],
    "organic": ["organico", "organica", "ecologico", "bio", "organic", "usda organic", "en:organic", "en:eu-organic"],
    "non_gmo": ["no gmo", "non gmo", "sin ogm", "libre de transgenicos", "no transgenico", "en:no-gmos", "en:non-gmo-project"],
    "sugar_free": ["sin azucar", "0% azucar", "cero azucar", "sugar free", "en:no-added-sugar", "sin azucares anadidos", "sin azucar anadida"],
    "palm_free": ["sin aceite de palma", "libre de aceite de palma", "palm oil free", "en:palm-oil-free"],
    "fragrance_free": ["sin fragancia", "sin perfume", "libre de fragancia", "fragrance free", "0% perfume", "sin perfumes"],
    "paraben_free": ["sin parabenos", "libre de parabenos", "0% parabenos", "paraben free"],
    "sulfate_free": ["sin sulfatos", "libre de sulfatos", "0% sulfatos", "sulfate free"],
    "alcohol_free": ["sin alcohol", "libre de alcohol", "0% alcohol", "alcohol free"],
    "silicone_free": ["sin siliconas", "libre de siliconas", "0% siliconas", "silicone free"],
    "hypoallergenic": ["hipoalergenico", "hipoalergenica", "hipoalergenicas", "hypoallergenic"],
    "cruelty_free": ["cruelty free", "cruelty-free", "libre de crueldad", "no testado en animales", "peta approved", "leaping bunny"],
    "non_comedogenic": ["no comedogenico", "no comedogenica", "non comedogenic", "non-comedogenic"],
    "pediatric": ["pediatras", "pediatrico", "para bebes", "para bebe", "baby", "no mas lagrimas"],
    "nut_free": ["sin mani", "libre de mani", "sin frutos secos", "nut free", "peanut free"],
    "egg_free": ["sin huevo", "libre de huevo", "egg free"],
}

# Compile
R = {}
for k, v in ALLERGENS.items():
    R["al_" + k] = rx(v["terms"])
    if v.get("refined"):
        R["al_" + k + "_ref"] = rx(v["refined"])
for k, v in INTOLERANCES.items():
    if v.get("terms"):
        R["in_" + k] = rx(v["terms"])
for name in ["MEAT", "LAND_ANIMAL_BY", "FISH_SEAFOOD", "PORK", "PORK_MAYBE", "BEE", "INSECT", "OTHER_ANIMAL", "ANIMAL_MAYBE", "ROOT_VEG",
             "GRAINS", "LEGUMES", "REFINED_SUGARS", "SWEETENERS", "SEED_OILS", "PALM", "HYDROGENATED", "ALCOHOL_BEV", "UPF_MARKERS",
             "PHOSPHATES", "POTASSIUM_ADD", "PURINES", "TYRAMINE", "REFLUX", "HIGH_MERCURY", "UNPASTEURIZED", "HERBS_PREGNANCY",
             "FRAGRANCE", "EU_FRAGRANCE_ALLERGENS", "ISOTHIAZOLINONES", "FORMALDEHYDE", "PARABENS", "SULFATES", "SLS_ONLY",
             "DRYING_ALCOHOL", "IRRITANT_COOLING", "AHA_BHA", "RETINOIDS", "PREG_COSMETIC_AVOID", "PREG_COSMETIC_CAUTION", "COMEDOGENIC",
             "PPD", "ENDOCRINE", "SILICONES", "MINERAL_OIL", "BABY_AVOID", "NICKEL", "RESPIRATORY", "CORROSIVE", "SOUTHAMPTON"]:
    R[name] = rx(globals()[name])
R["HYDROGENATED"] = re.compile("(" + "|".join(HYDROGENATED) + r")[a-z]*")
for k, v in CLAIMS.items():
    R["claim_" + k] = rx([norm(t) for t in v])

DOMAIN_RX = [
    ("medicine", re.compile(r"medicamento|farmaco|analgesic|antigripal|antibiotic|tableta|capsula|jarabe para la tos|suspension oral|droga")),
    ("personal_care", re.compile(r"cuidado personal|belleza|cosmetic|maquillaje|dermocosm|cuidado (facial|corporal|capilar|del cabello)|"
                                 r"shampoo|champu|acondicionador|crema (facial|corporal)|desodorante|protector solar|bloqueador|jabon|"
                                 r"higiene|bebes? y mamas|panal|toallas higienicas|cuidado oral|crema dental|enjuague bucal|perfum|"
                                 r"afeitad|depilac|tinte|coloracion|unas")),
    ("cleaning", re.compile(r"aseo|limpieza|detergente|lavaloza|desinfectante|blanqueador|suavizante|limpiador|ambientador|insecticida|"
                            r"cuidado (del hogar|de la ropa)|lavanderia|cloro|quitamanchas")),
    ("pet", re.compile(r"mascota|perro|gato|pet|concentrado para|alimento para (perro|gato)|arena para gato")),
    ("alcohol", re.compile(r"vino|licor|cerveza|aguardiente|whisky|ron |vodka|tequila|ginebra|espumoso|champana")),
    ("supplement", re.compile(r"suplemento|vitamina|proteina whey|nutricion deportiva|multivitamin|colageno")),
    ("food", re.compile(r"supermercado|despensa|alimento|lacteo|bebida|snack|pasabocas|dulce|galleta|panaderia|carne|fruta|verdura|"
                        r"congelad|enlatad|cereal|pasta|arroz|aceite|salsa|condimento|cafe|te |jugo|gaseosa|agua|chocolate|en:")),
]
INVIMA_DOMAIN = {"ALIMENTOS": "food", "BEBIDAS ALCOHOLICAS": "alcohol", "COSMETICOS": "personal_care", "ASEO Y LIMPIEZA": "cleaning",
                 "SUPLEMENTO DIETARIO": "supplement", "PLAGUICIDAS": "cleaning", "MEDICAMENTOS": "medicine"}


def domain_of(p):
    g = (p.get("invima_group") or "").upper()
    for k, v in INVIMA_DOMAIN.items():
        if k in g:
            return v
    text = norm((p.get("category") or "") + " " + (p.get("name") or ""))
    for d, r in DOMAIN_RX:
        if r.search(text):
            return d
    return "food" if p.get("nutrition") else "other"


def hits(key, text):
    if not text:
        return []
    return sorted({m.group(1) for m in R[key].finditer(text)})


# ---------------------------------- TAXONOMY EXPOSED TO THE APP (account settings)
TAXONOMY = {
    "diets": {
        "vegan": "Vegano", "vegetarian": "Vegetariano (lacto-ovo)", "lacto_vegetarian": "Lacto-vegetariano (sin huevo)",
        "ovo_vegetarian": "Ovo-vegetariano (sin lácteos)", "pescatarian": "Pescetariano", "no_red_meat": "Sin carnes rojas",
        "no_pork": "Sin cerdo", "halal": "Halal", "kosher": "Kosher", "jain": "Jainista (sin raíces, carne, huevo, miel)",
        "gluten_free": "Sin gluten", "dairy_free": "Sin lácteos", "keto": "Keto", "low_carb": "Bajo en carbohidratos",
        "paleo": "Paleo", "whole30": "Whole30", "mediterranean": "Mediterránea", "dash": "DASH (presión arterial)",
        "low_sodium": "Bajo en sodio", "low_sugar": "Bajo en azúcar", "sugar_free": "Sin azúcar", "no_sweeteners": "Sin edulcorantes",
        "low_fat": "Bajo en grasa", "high_protein": "Alto en proteína", "high_fiber": "Alto en fibra", "low_fodmap": "Baja en FODMAP",
        "alcohol_free": "Sin alcohol", "organic": "Orgánico", "non_gmo": "Sin transgénicos", "palm_oil_free": "Sin aceite de palma",
        "no_ultra_processed": "Sin ultraprocesados", "no_seed_oils": "Sin aceites de semillas", "clean_beauty": "Cosmética 'limpia'",
        "vegan_cosmetics": "Cosmética vegana", "cruelty_free": "Cruelty-free (no testado en animales)", "fragrance_free": "Sin fragancia",
        "paraben_free": "Sin parabenos", "sulfate_free": "Sin sulfatos", "silicone_free": "Sin siliconas", "mineral_oil_free": "Sin aceite mineral",
    },
    "allergies": {k: v["label_es"] for k, v in ALLERGENS.items()} | {
        "fragrance_allergens": "Alérgenos de fragancia (26 UE)", "isothiazolinones": "Metilisotiazolinona (MI/MCI)",
        "formaldehyde": "Formaldehído y liberadores", "parabens": "Parabenos", "ppd_hair_dye": "PPD (tintes de cabello)",
        "lanolin": "Lanolina", "nickel": "Níquel", "propylene_glycol": "Propilenglicol", "cocamidopropyl_betaine": "Cocamidopropil betaína"},
    "intolerances": {k: v["label_es"] for k, v in INTOLERANCES.items()},
    "conditions": {
        "diabetes": "Diabetes / prediabetes / resistencia a la insulina", "hypertension": "Hipertensión",
        "high_cholesterol": "Colesterol alto / dislipidemia", "heart_disease": "Enfermedad cardiovascular",
        "kidney_disease": "Enfermedad renal crónica", "gout": "Gota / ácido úrico alto", "celiac": "Enfermedad celíaca",
        "pku": "Fenilcetonuria (PKU)", "ibs": "Colon irritable (SII)", "gerd": "Reflujo / gastritis", "obesity": "Sobrepeso / control de peso",
        "fatty_liver": "Hígado graso", "pregnancy": "Embarazo", "breastfeeding": "Lactancia", "infant": "Bebés (menores de 1 año)",
        "young_children": "Niños pequeños (1-3 años)", "adhd": "TDAH / hiperactividad (colorantes)", "migraine": "Migraña",
        "osteoporosis": "Osteoporosis", "anxiety_insomnia": "Ansiedad / insomnio (cafeína)", "asthma": "Asma / sensibilidad respiratoria",
        "atopic_dermatitis": "Dermatitis atópica / eccema", "contact_dermatitis": "Dermatitis de contacto",
        "psoriasis": "Psoriasis", "rosacea": "Rosácea", "acne": "Piel con tendencia acnéica", "sensitive_skin": "Piel sensible",
        "photosensitivity": "Fotosensibilidad", "seborrheic_dermatitis": "Dermatitis seborreica",
    },
}


def compute(p):
    """p: {ean,name,category,invima_group,ingredients,claims:[...],label_allergens:[...],off_allergens:[...],off_traces:[...],
            off_labels:[...],off_analysis:[...],nova,nutrition:{kcal,sugars_g,added_sugars_g,sat_fat_g,trans_fat_g,sodium_mg,fat_g,
            protein_g,carbs_g,fiber_g,is_liquid},seals:{exceso_sodio,...}}"""
    dom = domain_of(p)
    raw = norm(p.get("ingredients"))
    claims_txt = norm(" ".join([str(x) for x in (p.get("claims") or [])] + (p.get("off_labels") or []) + (p.get("off_analysis") or [])
                               + [p.get("name") or ""]))
    has_ing = len(raw) >= 8
    text = EXCLUDE_RX.sub(" ", raw)
    m = TRACES_SPLIT.search(text)
    main, traces = (text[:m.start()], text[m.start():]) if m else (text, "")
    if p.get("label_allergens"):
        traces_extra = norm(" ".join(map(str, p["label_allergens"])))
    else:
        traces_extra = ""
    off_al = set(p.get("off_allergens") or [])
    off_tr = set(p.get("off_traces") or [])
    claim = {k: bool(R["claim_" + k].search(claims_txt)) for k in CLAIMS}
    n = p.get("nutrition") or {}
    s = p.get("seals") or {}
    out = {"domain": dom}
    F = {}

    def put(k, status, reasons=()):
        F[k] = [status, sorted(set(r for r in reasons if r))[:6]]

    # ---------------- allergens
    for k, v in ALLERGENS.items():
        if dom in ("medicine",):
            continue
        h = hits("al_" + k, main) if not v.get("noexclude") else hits("al_" + k, raw)
        ref = hits("al_" + k + "_ref", main) if v.get("refined") else []
        if k == "soy" and ref and not h:
            # only highly refined soy oil
            put("al_soy", "traces", ["aceite de soya refinado"])
            continue
        t = hits("al_" + k, traces)
        offc = any(o in off_al for o in v.get("off", []))
        offt = any(o in off_tr for o in v.get("off", []))
        freeclaim = (k == "gluten" and claim["gluten_free"]) or (k == "milk" and claim["dairy_free"]) or \
                    (k in ("peanuts", "tree_nuts") and claim["nut_free"]) or (k == "eggs" and claim["egg_free"])
        if k == "gluten" and h and set(h) <= {"avena", "oat", "oats", "avena sativa"}:
            put("al_gluten", "free" if freeclaim else "traces", ["avena (posible contaminación con gluten)"])
            continue
        if h or offc:
            put("al_" + k, "contains", h or ["Open Food Facts"])
        elif t or offt or (traces_extra and R["al_" + k].search(traces_extra) and "trazas" in traces_extra):
            put("al_" + k, "traces", t or ["trazas declaradas"])
        elif freeclaim:
            put("al_" + k, "free", ["declaración en el empaque"])
        elif has_ing:
            put("al_" + k, "not_detected")
        else:
            put("al_" + k, "unknown")

    # ---------------- cosmetic allergens
    if dom in ("personal_care", "cleaning"):
        for k, key in [("fragrance_allergens", "EU_FRAGRANCE_ALLERGENS"), ("isothiazolinones", "ISOTHIAZOLINONES"),
                       ("formaldehyde", "FORMALDEHYDE"), ("parabens", "PARABENS"), ("ppd_hair_dye", "PPD"), ("nickel", "NICKEL")]:
            h = hits(key, text)
            if k == "fragrance_allergens":
                h += hits("FRAGRANCE", text)
            put("al_" + k, "contains" if h else ("not_detected" if has_ing else "unknown"), h)
        for k, terms in [("lanolin", ["lanolin", "lanolina", "lanolin alcohol", "adeps lanae"]),
                         ("propylene_glycol", ["propylene glycol", "propilenglicol"]),
                         ("cocamidopropyl_betaine", ["cocamidopropyl betaine", "cocamidopropil betaina"])]:
            h = [t for t in terms if t in text]
            put("al_" + k, "contains" if h else ("not_detected" if has_ing else "unknown"), h)

    # ---------------- intolerances
    if dom in ("food", "supplement", "alcohol", "other"):
        for k, v in INTOLERANCES.items():
            if v.get("via"):
                base = F.get("al_" + v["via"], ["unknown", []])
                st, rs = base
                if k == "lactose" and st == "contains":
                    red = [r for r in v["reduced"] if r in raw or r in claims_txt]
                    if red:
                        st, rs = "reduced", red
                if k == "lactose" and claim["lactose_free"] and st in ("not_detected", "unknown"):
                    st, rs = "free", ["declaración en el empaque"]
                put("in_" + k, st, rs)
                continue
            h = hits("in_" + k, main)
            t = hits("in_" + k, traces)
            put("in_" + k, "contains" if h else ("traces" if t else ("not_detected" if has_ing else "unknown")), h or t)
        if dom == "alcohol":
            put("in_alcohol_food", "contains", ["bebida alcohólica"])
            put("in_sulphites", "contains" if R["al_sulphites"].search(text) or "vino" in norm(p.get("category")) else
                F["in_sulphites"][0], F["in_sulphites"][1] or ["vino (contiene sulfitos)"])

    # ---------------- diets
    meat, landby = hits("MEAT", main), hits("LAND_ANIMAL_BY", main)
    fish = hits("al_fish", main) + hits("al_crustaceans", main) + hits("al_molluscs", main)
    dairy = F.get("al_milk", ["", []])[0] == "contains"
    egg = F.get("al_eggs", ["", []])[0] == "contains"
    bee, insect, other, maybe = hits("BEE", main), hits("INSECT", main), hits("OTHER_ANIMAL", main), hits("ANIMAL_MAYBE", main)
    pork, porkm = hits("PORK", main), hits("PORK_MAYBE", main)
    alcohol_ing = hits("in_alcohol_food", main) or (["bebida alcohólica"] if dom == "alcohol" else [])
    an = p.get("off_analysis") or []

    def diet(k, bad, maybe_=(), claimed=False, need_ing=True):
        if claimed:
            put(k, "yes", ["certificación / declaración"])
        elif bad:
            put(k, "no", bad)
        elif maybe_:
            put(k, "caution", maybe_)
        elif has_ing or not need_ing:
            put(k, "likely")
        else:
            put(k, "unknown")

    if dom in ("food", "supplement", "alcohol", "other"):
        diet("d_vegan", meat + landby + fish + (["lácteos"] if dairy else []) + (["huevo"] if egg else []) + bee + insect + other
             + (["no vegano (OFF)"] if "en:non-vegan" in an else []), maybe, claim["vegan"] or "en:vegan" in an)
        diet("d_vegetarian", meat + landby + fish + insect + (["no vegetariano (OFF)"] if "en:non-vegetarian" in an else []),
             [], claim["vegetarian"] or claim["vegan"])
        diet("d_lacto_vegetarian", meat + landby + fish + insect + (["huevo"] if egg else []), [], claim["vegan"])
        diet("d_ovo_vegetarian", meat + landby + fish + insect + (["lácteos"] if dairy else []), [], claim["vegan"])
        diet("d_pescatarian", meat + [x for x in landby if "pescado" not in x], [], claim["vegan"] or claim["vegetarian"])
        diet("d_no_red_meat", [x for x in meat if x not in ("pollo", "pavo", "gallina", "pato", "chicken", "turkey", "caldo de pollo",
                                                                "chicken broth")], [], claim["vegan"] or claim["vegetarian"])
        diet("d_no_pork", pork, porkm, claim["vegan"] or claim["vegetarian"] or claim["halal"] or claim["kosher"])
        halal_bad = pork + alcohol_ing
        put("d_halal", "yes", ["certificación halal"]) if claim["halal"] else \
            put("d_halal", "no", halal_bad) if halal_bad else put("d_halal", "unknown", porkm + landby)
        shell = hits("al_crustaceans", main) + hits("al_molluscs", main)
        kosher_bad = pork + shell + (["carne con lácteos"] if meat and dairy else [])
        put("d_kosher", "yes", ["certificación kosher"]) if claim["kosher"] else \
            put("d_kosher", "no", kosher_bad) if kosher_bad else put("d_kosher", "unknown")
        diet("d_jain", meat + landby + fish + (["huevo"] if egg else []) + bee + insect + hits("ROOT_VEG", main), maybe)
        gl = F.get("al_gluten", ["unknown", []])
        put("d_gluten_free", {"free": "yes", "contains": "no", "traces": "caution", "not_detected": "likely"}.get(gl[0], "unknown"), gl[1])
        ml = F.get("al_milk", ["unknown", []])
        put("d_dairy_free", {"free": "yes", "contains": "no", "traces": "caution", "not_detected": "likely"}.get(ml[0], "unknown"), ml[1])
        put("d_alcohol_free", "no" if alcohol_ing else ("likely" if has_ing else "unknown"), alcohol_ing)
        put("d_organic", "yes" if claim["organic"] else "unknown")
        put("d_non_gmo", "yes" if claim["non_gmo"] else "unknown")
        palm = hits("PALM", main)
        put("d_palm_oil_free", "yes" if claim["palm_free"] else ("no" if palm or "en:palm-oil" in an else ("likely" if has_ing else "unknown")), palm)
        sw = hits("SWEETENERS", main)
        put("d_no_sweeteners", "no" if sw or s.get("contiene_edulcorante") else ("likely" if has_ing else "unknown"), sw)
        seeds = hits("SEED_OILS", main)
        put("d_no_seed_oils", "no" if seeds else ("likely" if has_ing else "unknown"), seeds)
        upf = hits("UPF_MARKERS", main) + sw + hits("HYDROGENATED", main)
        nova = str(p.get("nova") or "")
        put("d_no_ultra_processed", "no" if nova == "4" or len(upf) >= 1 else ("likely" if has_ing and nova in ("", "1", "2", "3") else "unknown"),
            upf + (["NOVA 4"] if nova == "4" else []))
        grains, legumes, sugars = hits("GRAINS", main), hits("LEGUMES", main), hits("REFINED_SUGARS", main)
        diet("d_paleo", grains + legumes + (["lácteos"] if dairy else []) + sugars + seeds + upf)
        diet("d_whole30", grains + legumes + (["lácteos"] if dairy else []) + sugars + sw + alcohol_ing + seeds
             + hits("in_msg_glutamate", main) + hits("al_sulphites", main) + (["carragenina"] if "carragenina" in main else []))
        fod = hits("in_fodmap", main)
        put("d_low_fodmap", "no" if fod else ("likely" if has_ing else "unknown"), fod)

    # nutrition-based diets (food/drink only)
    kcal, carbs, fiber = n.get("kcal"), n.get("carbs_g"), n.get("fiber_g")
    liquid = bool(n.get("is_liquid"))
    if dom in ("food", "supplement", "alcohol", "other") and n:
        if carbs is not None:
            net = max(0.0, float(carbs) - float(fiber or 0))
            put("d_keto", "yes" if net <= (2 if liquid else 5) else ("caution" if net <= 10 else "no"), [f"{net:.1f} g carb. netos/100{'ml' if liquid else 'g'}"])
            put("d_low_carb", "yes" if net <= 15 else ("caution" if net <= 30 else "no"), [f"{net:.1f} g carb. netos/100{'ml' if liquid else 'g'}"])
        na = n.get("sodium_mg")
        if na is not None:
            put("d_low_sodium", "yes" if na <= 120 else ("caution" if na <= 300 and not s.get("exceso_sodio") else "no"), [f"{na:.0f} mg sodio/100"])
        sug = n.get("sugars_g")
        if sug is not None:
            lim = 2.5 if liquid else 5
            put("d_low_sugar", "yes" if sug <= lim and not s.get("exceso_azucares") else ("no" if s.get("exceso_azucares") or sug > (11.25 if liquid else 22.5) else "caution"),
                [f"{sug:.1f} g azúcares/100"])
            put("d_sugar_free", "yes" if sug <= 0.5 else "no", [f"{sug:.1f} g azúcares/100"])
        fat = n.get("fat_g")
        if fat is not None:
            put("d_low_fat", "yes" if fat <= (1.5 if liquid else 3) else ("caution" if fat <= 17.5 else "no"), [f"{fat:.1f} g grasa/100"])
        prot = n.get("protein_g")
        if prot is not None and kcal:
            share = prot * 4 / kcal
            put("d_high_protein", "yes" if share >= 0.20 else "no", [f"{share*100:.0f}% energía de proteína"])
        if fiber is not None:
            put("d_high_fiber", "yes" if fiber >= 6 else ("caution" if fiber >= 3 else "no"), [f"{fiber:.1f} g fibra/100"])
        seals_on = [k for k in ("exceso_sodio", "exceso_grasas_saturadas", "exceso_grasas_trans", "exceso_azucares") if s.get(k)]
        put("d_dash", "no" if any(s.get(k) for k in ("exceso_sodio", "exceso_grasas_saturadas", "exceso_grasas_trans")) else "likely",
            [x.replace("_", " ") for x in seals_on])
        put("d_mediterranean", "no" if s.get("exceso_grasas_trans") or hits("HYDROGENATED", main) or len(seals_on) >= 2 else
            ("caution" if seals_on else "likely"), [x.replace("_", " ") for x in seals_on])
    # if no nutrition: sugar_free claim
    if dom in ("food", "supplement") and claim["sugar_free"] and "d_sugar_free" not in F:
        put("d_sugar_free", "yes", ["declaración en el empaque"])

    # ---------------- personal-care preferences
    if dom in ("personal_care",):
        animal_cos = hits("BEE", text) + hits("INSECT", text) + hits("OTHER_ANIMAL", text) + hits("al_milk", main) \
            + [x for x in hits("LAND_ANIMAL_BY", text)]
        diet("d_vegan_cosmetics", animal_cos, [m for m in hits("ANIMAL_MAYBE", text) if m in ("squalene", "escualeno", "estearato", "acido estearico")],
             claim["vegan"])
        put("d_cruelty_free", "yes" if claim["cruelty_free"] else "unknown")
        fr = hits("FRAGRANCE", text) + hits("EU_FRAGRANCE_ALLERGENS", text)
        put("d_fragrance_free", "yes" if claim["fragrance_free"] and not fr else ("no" if fr else ("likely" if has_ing else "unknown")), fr)
        pb = hits("PARABENS", text)
        put("d_paraben_free", "no" if pb else ("yes" if claim["paraben_free"] else ("likely" if has_ing else "unknown")), pb)
        sf = hits("SULFATES", text)
        put("d_sulfate_free", "no" if sf else ("yes" if claim["sulfate_free"] else ("likely" if has_ing else "unknown")), sf)
        si = hits("SILICONES", text)
        put("d_silicone_free", "no" if si else ("yes" if claim["silicone_free"] else ("likely" if has_ing else "unknown")), si)
        mo = hits("MINERAL_OIL", text)
        put("d_mineral_oil_free", "no" if mo else ("likely" if has_ing else "unknown"), mo)
        ed = hits("ENDOCRINE", text) + hits("FORMALDEHYDE", text) + hits("ISOTHIAZOLINONES", text)
        put("d_clean_beauty", "no" if ed else ("likely" if has_ing else "unknown"), ed)
        put("d_alcohol_free", "no" if hits("DRYING_ALCOHOL", text) else ("yes" if claim["alcohol_free"] else ("likely" if has_ing else "unknown")),
            hits("DRYING_ALCOHOL", text))

    # ---------------- conditions: food
    C = {}

    def cond(k, avoid, caution=(), ok_if=True):
        if avoid:
            C[k] = ["avoid", avoid]
        elif caution:
            C[k] = ["caution", list(caution)]
        elif ok_if:
            C[k] = ["ok", []]
        else:
            C[k] = ["unknown", []]

    if dom in ("food", "supplement", "alcohol", "other"):
        know = has_ing or bool(n)
        sug = n.get("sugars_g")
        sweet = hits("REFINED_SUGARS", main)
        first = main.split(",")[0] if main else ""
        cond("diabetes", (["sello exceso en azúcares"] if s.get("exceso_azucares") else []) + ([f"{sug:.0f} g azúcares/100"] if sug and sug >= 22.5 else [])
             + (["azúcar es el primer ingrediente"] if R["REFINED_SUGARS"].search(first) else []) + (["bebida alcohólica"] if dom == "alcohol" else []),
             sweet + (["harinas refinadas"] if hits("GRAINS", main) and (carbs or 0) > 60 else []), know)
        na = n.get("sodium_mg")
        cond("hypertension", (["sello exceso en sodio"] if s.get("exceso_sodio") else []) + ([f"{na:.0f} mg sodio/100"] if na and na >= 600 else []),
             ([f"{na:.0f} mg sodio/100"] if na and na >= 300 else []) + hits("in_msg_glutamate", main) + (["alcohol"] if alcohol_ing else []), know)
        hyd = hits("HYDROGENATED", main)
        cond("high_cholesterol", (["sello exceso en grasas trans"] if s.get("exceso_grasas_trans") else []) + hyd
             + (["sello exceso en grasas saturadas"] if s.get("exceso_grasas_saturadas") else []),
             hits("PALM", main) + [x for x in ("manteca", "mantequilla", "aceite de coco", "tocino", "crema de leche") if x in main], know)
        cond("heart_disease", [k.replace("exceso_", "exceso en ").replace("_", " ") for k in ("exceso_sodio", "exceso_grasas_trans", "exceso_grasas_saturadas") if s.get(k)] + hyd,
             (["sello exceso en azúcares"] if s.get("exceso_azucares") else []) + (["alcohol"] if alcohol_ing else []), know)
        cond("kidney_disease", hits("PHOSPHATES", main) + hits("POTASSIUM_ADD", main) + (["sello exceso en sodio"] if s.get("exceso_sodio") else []),
             (["alto en proteína"] if F.get("d_high_protein", [""])[0] == "yes" else []), know)
        cond("gout", hits("PURINES", main) + (["bebida alcohólica"] if dom == "alcohol" and "cerveza" in norm(p.get("name")) else []),
             (["alcohol"] if alcohol_ing else []) + meat[:3] + hits("al_crustaceans", main), know)
        gl = F.get("al_gluten", ["unknown", []])
        C["celiac"] = {"contains": ["avoid", gl[1]], "traces": ["avoid", gl[1] or ["trazas de gluten"]], "free": ["ok", ["certificado sin gluten"]],
                       "not_detected": ["ok", ["sin gluten en ingredientes (no certificado)"]]}.get(gl[0], ["unknown", []])
        asp = [x for x in hits("SWEETENERS", main) if x.startswith(("aspart", "e951", "e 951", "ins 951", "e962", "e 962", "ins 962"))]
        cond("pku", asp + (["contiene fuente de fenilalanina"] if "fenilalanina" in raw else []),
             (["alto en proteína"] if F.get("d_high_protein", [""])[0] == "yes" else []), know)
        cond("ibs", hits("in_polyols", main), hits("in_fodmap", main) + hits("in_caffeine", main) + hits("in_spicy_capsaicin", main), know)
        fat = n.get("fat_g")
        cond("gerd", [], hits("REFLUX", main) + ([f"{fat:.0f} g grasa/100"] if fat and fat >= 17.5 else []) + (["alcohol"] if alcohol_ing else []), know)
        nseals = sum(1 for k in ("exceso_sodio", "exceso_grasas_saturadas", "exceso_grasas_trans", "exceso_azucares") if s.get(k))
        cond("obesity", ([f"{nseals} sellos de advertencia"] if nseals >= 2 else []) + ([f"{kcal:.0f} kcal/100"] if kcal and kcal >= 400 and nseals else []),
             ([f"{nseals} sello"] if nseals == 1 else []) + (["ultraprocesado"] if F.get("d_no_ultra_processed", [""])[0] == "no" else []), know)
        cond("fatty_liver", [x for x in hits("in_fructose", main) if "fructosa" in x or "fructose" in x] + (["alcohol"] if alcohol_ing else [])
             + (["sello exceso en azúcares"] if s.get("exceso_azucares") else []), (["sello exceso en grasas saturadas"] if s.get("exceso_grasas_saturadas") else []), know)
        caf = hits("in_caffeine", main)
        energy = bool(re.search(r"energizante|energy drink|bebida energetica", norm((p.get("name") or "") + " " + (p.get("category") or ""))))
        cond("pregnancy", alcohol_ing + hits("UNPASTEURIZED", raw) + hits("HIGH_MERCURY", main) + (["bebida energizante"] if energy else [])
             + [x for x in ("higado", "pate", "paté") if x in main],
             caf + hits("HERBS_PREGNANCY", main) + [x for x in hits("SWEETENERS", main) if "sacarina" in x or "ciclamato" in x], know)
        cond("breastfeeding", alcohol_ing + (["bebida energizante"] if energy else []), caf, know)
        cond("infant", [x for x in hits("BEE", main) if "miel" in x or "honey" in x] + alcohol_ing + caf + hits("SWEETENERS", main)
             + (["sello exceso en sodio"] if s.get("exceso_sodio") else []) + (["sello exceso en azúcares"] if s.get("exceso_azucares") else []),
             hits("SOUTHAMPTON", main) + hits("in_spicy_capsaicin", main), know)
        cond("young_children", alcohol_ing + caf + (["bebida energizante"] if energy else []),
             hits("SWEETENERS", main) + hits("SOUTHAMPTON", main) + (["sello exceso en azúcares"] if s.get("exceso_azucares") else []), know)
        cond("adhd", hits("SOUTHAMPTON", main), hits("in_benzoates", main) + caf, know)
        cond("migraine", [], hits("in_msg_glutamate", main) + asp + hits("in_nitrites", main) + hits("TYRAMINE", main) + caf + alcohol_ing, know)
        cond("osteoporosis", [], [x for x in hits("PHOSPHATES", main) if "fosforico" in x or "338" in x] + caf
             + (["sello exceso en sodio"] if s.get("exceso_sodio") else []) + (["alcohol"] if alcohol_ing else []), know)
        cond("anxiety_insomnia", (["bebida energizante"] if energy else []), caf, know)
        cond("asthma", [], hits("al_sulphites", main), know)

    # ---------------- conditions: personal care
    if dom == "personal_care":
        know = has_ing
        fr = hits("FRAGRANCE", text) + hits("EU_FRAGRANCE_ALLERGENS", text)
        mi, fo, sls = hits("ISOTHIAZOLINONES", text), hits("FORMALDEHYDE", text), hits("SLS_ONLY", text)
        alc, cool, aha, ret = hits("DRYING_ALCOHOL", text), hits("IRRITANT_COOLING", text), hits("AHA_BHA", text), hits("RETINOIDS", text)
        lan = [t for t in ("lanolin", "lanolina") if t in text]
        pg = [t for t in ("propylene glycol", "propilenglicol") if t in text]
        cab = [t for t in ("cocamidopropyl betaine", "cocamidopropil betaina") if t in text]
        cond("atopic_dermatitis", fr + mi + fo + sls, alc + lan + pg + cab + cool, know)
        cond("contact_dermatitis", mi + fo + hits("EU_FRAGRANCE_ALLERGENS", text) + hits("PPD", text), hits("FRAGRANCE", text) + lan + cab + hits("PARABENS", text), know)
        cond("psoriasis", sls + alc, fr + cool, know)
        cond("rosacea", alc + cool + [x for x in aha if "glicol" in x or "glycol" in x], fr + sls + ret, know)
        cond("acne", hits("COMEDOGENIC", text), hits("MINERAL_OIL", text), know)
        cond("sensitive_skin", fr + mi + alc + sls, cool + aha + ret + fo, know)
        cond("photosensitivity", ret + [x for x in aha if "salicyl" not in x and "salicil" not in x],
             [t for t in ("bergamot", "bergamota", "citrus aurantium bergamia", "lime oil", "aceite de lima") if t in text], know)
        cond("seborrheic_dermatitis", [], alc + fr, know)
        cond("pregnancy", hits("PREG_COSMETIC_AVOID", text), hits("PREG_COSMETIC_CAUTION", text) + ["aceites esenciales"] * bool(hits("FRAGRANCE", text) and "esencial" in text), know)
        cond("breastfeeding", [], ret + [t for t in ("hydroquinone", "hidroquinona") if t in text], know)
        cond("infant", mi + [x for x in hits("BABY_AVOID", text) if x not in mi] + alc, fr + hits("PARABENS", text), know)
        cond("young_children", mi + [x for x in cool if "camphor" in x or "alcanfor" in x], fr + alc, know)
        spray = bool(re.search(r"aerosol|spray|atomizador", norm(p.get("name"))))
        cond("asthma", [], (["aerosol/spray"] + fr) if spray else [], know)

    # ---------------- conditions: household / cleaning
    if dom == "cleaning":
        know = has_ing or True
        nm = norm((p.get("name") or "") + " " + (p.get("ingredients") or ""))
        resp = sorted({m.group(1) for m in R["RESPIRATORY"].finditer(nm)})
        corr = sorted({m.group(1) for m in R["CORROSIVE"].finditer(nm)})
        cond("asthma", [r for r in resp if r in ("amoniaco", "ammonia", "hipoclorito", "hipoclorito de sodio", "cloro", "acido clorhidrico", "acido muriatico")],
             [r for r in resp if r not in ("amoniaco", "ammonia", "hipoclorito", "cloro")], know)
        cond("atopic_dermatitis", corr + hits("ISOTHIAZOLINONES", text), hits("FRAGRANCE", nm) + hits("SLS_ONLY", text), know)
        cond("contact_dermatitis", hits("ISOTHIAZOLINONES", text) + hits("FORMALDEHYDE", text) + corr, hits("FRAGRANCE", nm), know)
        cond("pregnancy", [], [r for r in resp if r in ("solvente", "thinner", "trementina")], know)
        cond("infant", corr, resp, know)

    for k, v in C.items():
        F["c_" + k] = [v[0], sorted(set(v[1]))[:6]]

    # claims useful in UI
    out["claims"] = sorted(k for k, v in claim.items() if v)
    out["flags"] = F
    out["has_ingredients"] = has_ing
    out["version"] = VERSION
    return out
