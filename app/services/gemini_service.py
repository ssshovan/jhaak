"""
Gemini AI search (Module 3 – Shovan).

Gemini only TRANSLATES the buyer's sentence into catalog filters:
    "phone under 20k with good camera"  ->  {"category": "phones", "max_price": 20000, "tags": ["camera"]}
The products always come from our own database (catalog_service), so Gemini can
never invent a product, a price or stock. Every value Gemini returns is checked
against what really exists (clean_filters).

If Gemini is not set up or fails, keyword_parse() does a simple rule-based version
(the "AI unavailable" fallback in the Figma design).
"""
import json
import re

import requests
from flask import current_app

from app.models.product import Category, Product

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# extra words for the keyword fallback: category slug -> words buyers use
CATEGORY_WORDS = {
    "phones": ["phone", "mobile", "smartphone"],
    "laptops": ["laptop", "notebook", "macbook"],
    "audio-earbuds": ["earbud", "earphone", "headphone", "headset", "speaker", "audio"],
    "wearables": ["watch", "smartwatch", "band", "fitness tracker"],
    "accessories": ["charger", "cable", "mouse", "keyboard", "power bank", "case"],
    "tv-home": ["tv", "television", "monitor", "home"],
}


# ---------- what exists in our database ----------

def known_categories():
    """{slug: name} of every category, e.g. {"phones": "Phones", ...}"""
    return {c.slug: c.name for c in Category.query.order_by(Category.id).all()}


def known_tags():
    """Every search tag used by a live product, e.g. ["battery", "camera", "gaming", ...]"""
    tags = set()
    for (text,) in Product.query.filter_by(status="active").with_entities(Product.tags).all():
        tags.update(t for t in (text or "").split(",") if t)
    return sorted(tags)


# ---------- 1. Gemini ----------

def is_configured():
    return bool(current_app.config.get("GEMINI_API_KEY"))


def ask_gemini(prompt):
    """Send one prompt and return Gemini's JSON answer as a Python dict. Raises on any problem."""
    for attempt in range(2):                       # Gemini is sometimes briefly busy (503): try once more
        response = requests.post(
            GEMINI_URL.format(model=current_app.config.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"),
            headers={"x-goog-api-key": current_app.config["GEMINI_API_KEY"]},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                # ask for JSON only, and temperature 0 = the same question gives the same answer
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
            },
            timeout=12,
        )
        if response.status_code != 503:
            break
    response.raise_for_status()
    text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def gemini_parse(query, categories, tags):
    """
    Returns (filters, error). error is None when Gemini worked.
    filters = {"category": slug or None, "min_price", "max_price", "tags": [...]}
    """
    if not is_configured():
        return None, "GEMINI_API_KEY is not set"

    prompt = f"""You turn a shopping request from Bangladesh into search filters.
Prices are in Bangladeshi Taka (BDT). "20k" means 20000, "1.5 lakh" means 150000.
Allowed categories (use the key on the left): {json.dumps(categories)}
Allowed tags: {json.dumps(tags)}
Return ONLY JSON with exactly these keys:
{{"category": one allowed category key or null,
  "min_price": number or null,
  "max_price": number or null,
  "tags": list of allowed tags that match the request (can be empty)}}
Only add a tag when the request clearly asks for it. Never invent a category or tag that is not in the allowed lists.
Request: "{query}" """

    try:
        raw = ask_gemini(prompt)
    except requests.Timeout:
        return None, "Gemini didn't respond in time"
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
        return None, "Gemini could not be reached"
    return clean_filters(raw, categories, tags), None


def clean_filters(raw, categories, tags):
    """Keep only values that really exist in our database (Gemini can't add anything new)."""
    if not isinstance(raw, dict):
        raw = {}

    def price(value):
        try:
            value = float(value)
            return value if value > 0 else None
        except (TypeError, ValueError):
            return None

    # Gemini may answer with the key ("phones") or the name ("Phones"): accept both
    by_name = {name.lower(): slug for slug, name in categories.items()}
    answer = str(raw.get("category") or "").strip()
    category = answer if answer in categories else by_name.get(answer.lower())
    raw_tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
    return {
        "category": category,
        "min_price": price(raw.get("min_price")),
        "max_price": price(raw.get("max_price")),
        "tags": [t for t in raw_tags if t in tags],
    }


# ---------- 2. keyword fallback (no AI) ----------

def to_taka(number, k):
    value = float(number.replace(",", ""))
    return value * 1000 if k else value


def keyword_parse(query, categories, tags):
    """Simple rules: category words, tag words and 'under 20k' / 'above 5000' / 'between 10k and 20k'."""
    q = query.lower()
    filters = {"category": None, "min_price": None, "max_price": None, "tags": []}

    for slug, name in categories.items():
        words = CATEGORY_WORDS.get(slug, []) + [name.lower(), slug.replace("-", " ")]
        if any(re.search(rf"\b{re.escape(w)}s?\b", q) for w in words):
            filters["category"] = slug
            break

    for tag in tags:
        if tag.replace("-", " ") in q or tag in q:
            filters["tags"].append(tag)

    number = r"(\d[\d,]*(?:\.\d+)?)\s*(k)?\b"
    between = re.search(rf"between\s+(?:tk\.?\s*|৳\s*)?{number}\s+(?:and|to|-)\s+(?:tk\.?\s*|৳\s*)?{number}", q)
    if between:
        filters["min_price"] = to_taka(between.group(1), between.group(2))
        filters["max_price"] = to_taka(between.group(3), between.group(4))
    else:
        under = re.search(rf"(?:under|below|less than|within|max|up to|upto)\s+(?:tk\.?\s*|৳\s*)?{number}", q)
        if under:
            filters["max_price"] = to_taka(under.group(1), under.group(2))
        over = re.search(rf"(?:over|above|more than|min|at least|from)\s+(?:tk\.?\s*|৳\s*)?{number}", q)
        if over:
            filters["min_price"] = to_taka(over.group(1), over.group(2))
    return filters


# ---------- 3. the whole AI search ----------

def understood_anything(filters):
    return bool(filters["category"] or filters["min_price"] or filters["max_price"] or filters["tags"])


def interpret(query):
    """
    Turn the buyer's sentence into catalog URL arguments.
    Returns (args, used_ai, error):
      args    -> for url_for("catalog.index", **args)
      used_ai -> True if Gemini did it, False if the keyword fallback did
    """
    categories, tags = known_categories(), known_tags()
    filters, error = gemini_parse(query, categories, tags)
    used_ai = filters is not None
    if not used_ai:
        filters = keyword_parse(query, categories, tags)

    # a tag that only repeats the category ("laptop" + Laptops) would hide most results, so drop it
    if filters["category"]:
        same_as_category = CATEGORY_WORDS.get(filters["category"], []) + [filters["category"], filters["category"].rstrip("s")]
        filters["tags"] = [t for t in filters["tags"] if t not in same_as_category]

    args = {}
    if filters["category"]:
        args["category"] = [filters["category"]]
    if filters["min_price"]:
        args["min_price"] = f"{filters['min_price']:.0f}"
    if filters["max_price"]:
        args["max_price"] = f"{filters['max_price']:.0f}"
    if filters["tags"]:
        args["tag"] = filters["tags"]
    if not understood_anything(filters):
        args["q"] = query          # nothing understood: search the words instead
    return args, used_ai, error


# ---------- 4. product writer for sellers (SCRUM-40) ----------

def write_product(name, category, specs, tags):
    """
    Gemini writes a draft description + search tags from the seller's own specs.
    Returns (draft, error):  draft = {"description": "...", "tags": ["wireless", ...]}
    Price and stock are never sent or changed. The seller reviews the draft before saving.
    """
    if not is_configured():
        return None, "AI is not set up on this server (GEMINI_API_KEY is missing)"

    prompt = f"""You write product descriptions for Jhaak, a group-buying shop in Bangladesh.
Product name: "{name}"
Category: "{category}"
Seller's key specifications (one per line):
{specs}

Write:
1. "description": 50 to 90 words, friendly and clear, using ONLY facts from the name and the specifications.
   Do not invent features, numbers, prices, stock or delivery promises.
2. "tags": 4 to 8 short lowercase search words buyers would type (for example "wireless", "camera", "battery").
   Prefer words from this list when they fit: {json.dumps(tags)}
Return ONLY JSON: {{"description": "...", "tags": ["..."]}}"""

    try:
        raw = ask_gemini(prompt)
    except requests.Timeout:
        return None, "The AI service didn't respond in time"
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
        return None, "The AI service could not be reached"

    description = str(raw.get("description") or "").strip() if isinstance(raw, dict) else ""
    draft_tags = raw.get("tags") if isinstance(raw, dict) and isinstance(raw.get("tags"), list) else []
    if not description:
        return None, "The AI returned an empty draft"
    return {"description": description[:3000], "tags": [str(t) for t in draft_tags]}, None
