"""
Parse B&H product listing HTML into structured lens data.
Targets B&H's React-based product grid (data-selenium attributes).
"""

import re
from typing import Optional
from bs4 import BeautifulSoup


KNOWN_BRANDS = {
    # Major
    "ARRI", "Canon", "Sony", "DZOFILM", "ZEISS", "Cooke", "Angenieux",
    "FUJINON", "Tokina", "Samyang", "Rokinon", "Laowa", "Sigma",
    "Viltrox", "NiSi", "Sirui", "Meike", "7artisans", "Venus Optics",
    "Schneider", "Leica", "Atlas Lens", "Vazen", "SLR Magic", "Xeen",
    "TAMRON", "Nikon", "Panasonic", "Irix", "BLAZAR", "BLAZAR LENS",
    "Whitepoint Optics", "Dulens", "Spirit Lab", "NANOMORPH",
    "THY", "Great Joy", "VESPID", "Pictor Zoom", "Catta Zoom",
    "ARLES", "Talon", "Neo", "Pavo", "Ouroboros", "DJI",
    "RED", "Blackmagic Design", "Kinefinity", "Z CAM",
}

MOUNT_PATTERNS = [
    (r'\bPL[-\s]Mount\b', 'PL'), (r'\bPL\b(?![\w-])', 'PL'),
    (r'\bLPL[-\s]Mount\b', 'LPL'), (r'\bLPL\b(?![\w-])', 'LPL'),
    (r'\bEF[-\s]Mount\b', 'EF'), (r'\bEF\b(?![\w-])', 'EF'),
    (r'\bRF[-\s]Mount\b', 'RF'), (r'\bRF\b(?![\w-])', 'RF'),
    (r'\bE[-\s]Mount\b', 'E'), (r'\bSony\s*E\b', 'E'),
    (r'\(Sony\s*E\)', 'E'), (r'\bSony E\b', 'E'),
    (r'\bMFT[-\s]Mount\b', 'MFT'), (r'\bMFT\b(?![\w-])', 'MFT'),
    (r'\bMicro\s*Four\s*Thirds\b', 'MFT'), (r'\bM4/3\b', 'MFT'),
    (r'\bX[-\s]Mount\b', 'X'), (r'\bF[-\s]Mount\b', 'F'),
    (r'\bB4[-\s]Mount\b', 'B4'), (r'\bZ[-\s]Mount\b', 'Z'),
    (r'\bDL[-\s]Mount\b', 'DL'), (r'\(DL\)', 'DL'),
    (r'\(FE\)', 'E'), (r'\bFE[-\s]Mount\b', 'E'),
    (r'\bCanon\s*EF\b', 'EF'), (r'\bCanon\s*RF\b', 'RF'),
    (r'\bSony\s*FE?\b', 'E'), (r'\bARRI\s*PL\b', 'PL'),
    (r'\bARRI\s*LPL\b', 'LPL'), (r'\(PL\)', 'PL'),
    (r'\(EF\)', 'EF'), (r'\(E\)(?!\w)', 'E'),
    (r'\(RF\)', 'RF'), (r'\(LPL\)', 'LPL'),
    (r'PL Mount', 'PL'), (r'EF Mount', 'EF'),
    (r'E Mount', 'E'), (r'LPL Mount', 'LPL'),
    (r'RF Mount', 'RF'), (r'Micro Four Thirds', 'MFT'),
]

SENSOR_PATTERNS = [
    (r'\bFull[-\s]?Frame\b', 'Full Frame'), (r'\bFF\b(?!\w)', 'Full Frame'),
    (r'\bVista\s*Vision\b', 'Full Frame'), (r'\bLarge\s*Format\b', 'Full Frame'),
    (r'\bSuper\s*35\b', 'Super 35'), (r'\bS35\b(?!\w)', 'Super 35'),
    (r'\bAPS-C\b', 'APS-C'), (r'\bAPS\s*C\b', 'APS-C'),
    (r'\bMFT\b(?!\w)', 'MFT'), (r'\bMedium\s*Format\b', 'Medium Format'),
    (r'\bSuper\s*16\b', 'Super 16'), (r'\bS16\b(?!\w)', 'Super 16'),
]


def _clean(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r'\s+', ' ', str(text).strip())


def _extract_price(text: str) -> Optional[float]:
    """B&H price format: '$1,09900' means $1,099.00 (cents are superscript)."""
    if not text:
        return None
    text = _clean(text).replace('$', '').strip()
    # Check for standard price like '1,099.00'
    m = re.search(r'([\d,]+(?:\.\d{2})?)', text)
    if m:
        num_str = m.group(1).replace(',', '')
        if '.' in num_str:
            return float(num_str)
        # No decimal point: treat last 2 digits as cents (B&H format)
        if len(num_str) >= 3:
            return float(num_str[:-2] + '.' + num_str[-2:])
        return float(num_str)
    return None


def _detect_mount(text: str) -> str:
    for pattern, mount in MOUNT_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return mount
    return "Unknown"


def _detect_sensor(text: str) -> str:
    for pattern, sensor in SENSOR_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return sensor
    return "Unknown"


def _detect_focal_range(text: str) -> str:
    m = re.search(r'(\d{1,3}(?:[.-]\d{1,3})?\s*(?:mm))', text, re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r'(\d{1,3}(?:[.-]\d{1,3})?)', text)
    if m:
        return m.group(1) + 'mm'
    return "Unknown"


def _detect_aperture(text: str) -> str:
    m = re.search(r'T\s*(\d+(?:\.\d+)?)', text, re.IGNORECASE)
    if m:
        return f"T{m.group(1)}"
    m = re.search(r'f/\s*(\d+(?:\.\d+)?)', text, re.IGNORECASE)
    if m:
        return f"f/{m.group(1)}"
    return "Unknown"


def _detect_lens_type(text: str) -> str:
    if re.search(r'\bzoom\b', text, re.IGNORECASE):
        return "zoom"
    if re.search(r'\bprime\b', text, re.IGNORECASE):
        return "prime"
    if '-' in text and re.search(r'\d+mm\s*[-–—]\s*\d+mm', text, re.IGNORECASE):
        return "zoom"
    if re.search(r'anamorphic', text, re.IGNORECASE):
        return "anamorphic"
    return "prime"


def _extract_brand(name: str) -> str:
    if not name:
        return "Unknown"
    # Check multi-word brands first
    multi_word = ["BLAZAR LENS", "Whitepoint Optics", "Great Joy", "Venus Optics",
                   "Spirit Lab", "SLR Magic", "Atlas Lens", "Catta Zoom", "Pictor Zoom"]
    for mw in multi_word:
        if name.upper().startswith(mw.upper()):
            return mw
    # Try first word
    word = name.split()[0].rstrip(',.')
    if word.upper() in {b.upper() for b in KNOWN_BRANDS}:
        return word
    # Try first 2 words
    parts = name.split()[:2]
    if len(parts) >= 2:
        two_word = ' '.join(parts).rstrip(',.')
        if two_word.upper() in {b.upper() for b in KNOWN_BRANDS}:
            return two_word
    return word if word else "Unknown"


def _extract_product_id(url: str) -> int:
    """Extract B&H product ID from URL like /c/product/1948541-REG/..."""
    m = re.search(r'/product/(\d+)', url)
    return int(m.group(1)) if m else 0


def _estimate_year_from_product_id(pid: int) -> int:
    """Roughly estimate product launch year from B&H product ID.
    B&H IDs are roughly sequential, increasing ~73,000/year.
    Calibrated: 1,570,000 ≈ mid-2020, 1,970,000 ≈ early 2026."""
    if pid < 1570000:
        return 2019
    return round(2020 + (pid - 1570000) / 73000)


def parse_product_card(card_soup: BeautifulSoup, rank: int) -> dict:
    name_el = card_soup.select_one('[data-selenium="miniProductPageProductName"]')
    name = _clean(name_el.text) if name_el else ""

    url = ""
    url_el = card_soup.select_one('[data-selenium="miniProductPageProductNameLink"]')
    if url_el:
        href = url_el.get("href", "")
        if href.startswith("/"):
            url = "https://www.bhphotovideo.com" + href
        else:
            url = href

    product_id = _extract_product_id(url)
    estimated_year = _estimate_year_from_product_id(product_id) if product_id else 0

    # Price: B&H uses uppedDecimalPrice format ($1,09900 = $1,099.00)
    price = None
    price_el = card_soup.select_one('[data-selenium="uppedDecimalPrice"]')
    if price_el:
        price = _extract_price(price_el.text)

    # Fallback: older price format
    if price is None:
        price_el = card_soup.select_one('[data-selenium="priceDisplay"], [data-selenium="uppedPrice"]')
        if price_el:
            price = _extract_price(price_el.text)

    price_org = None
    orig_el = card_soup.select_one('[data-selenium="originalPrice"]')
    if orig_el:
        price_org = _extract_price(orig_el.text)

    brand = _extract_brand(name)

    sku_el = card_soup.select_one('[data-selenium="miniProductPageProductSkuInfo"]')
    sku_text = _clean(sku_el.text) if sku_el else ""

    # Key features / selling points
    features = ""
    features_el = card_soup.select_one('[data-selenium="miniProductPageSellingPointsList"]')
    if features_el:
        features = _clean(features_el.get_text(" "))

    # Full text for mount/sensor/aperture detection
    full_text = f"{name} {sku_text} {features}"

    mount = _detect_mount(full_text)
    sensor = _detect_sensor(full_text)
    focal = _detect_focal_range(full_text)
    aperture = _detect_aperture(full_text)
    lens_type = _detect_lens_type(full_text)

    # Rating: star container SVG count, and review count text
    rating = None
    star_container = card_soup.select_one('[data-selenium="ratingContainer"]')
    if star_container:
        stars = star_container.select('svg.bhIcon')
        rating = float(len(stars)) if stars else None

    reviews_count = None
    reviews_el = card_soup.select_one('[data-selenium="miniProductPageProductReviews"]')
    if reviews_el:
        n = re.search(r'(\d+)', reviews_el.text)
        if n:
            reviews_count = int(n.group(1))

    # Stock status
    in_stock = True
    stock_el = card_soup.select_one('[data-selenium="stockStatus"]')
    if stock_el:
        stock_text = stock_el.text.strip().lower()
        if any(w in stock_text for w in ['out of stock', 'back-ordered', 'pre-order',
                                           'coming soon', 'no longer', 'discontinued']):
            in_stock = False

    # Image
    img_url = ""
    img_el = card_soup.select_one('[data-selenium="miniProductPageImg"]')
    if img_el:
        img_url = img_el.get("data-src") or img_el.get("src") or ""

    # Top seller badge
    badge_el = card_soup.select_one('[data-selenium="badgeIconTopSeller"]')
    is_top_seller = badge_el is not None

    return {
        "rank": rank,
        "name": name,
        "brand": brand,
        "price": price,
        "price_original": price_org,
        "mount": mount,
        "focal_range": focal,
        "max_aperture": aperture,
        "sensor_coverage": sensor,
        "lens_type": lens_type,
        "rating": rating,
        "reviews_count": reviews_count,
        "in_stock": in_stock,
        "is_top_seller": is_top_seller,
        "url": url,
        "image_url": img_url,
        "product_id": product_id,
        "estimated_year": estimated_year,
    }


def parse_all_pages(pages_html: list[str], max_items: int = 100) -> list[dict]:
    """Parse all pages, deduplicate by product_id, keep best rank.
    Track cross-page appearances as a signal for B&H algorithmic boosting."""
    raw_lenses = []
    rank = 0

    for page_idx, html in enumerate(pages_html, start=1):
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select('[data-selenium="miniProductPage"]')
        if not cards:
            cards = soup.select('[data-selenium="productGridItem"]')

        for card in cards:
            if rank >= max_items:
                break
            rank += 1
            lens = parse_product_card(card, rank)
            if lens["name"]:
                lens["page"] = page_idx
                raw_lenses.append(lens)
            else:
                rank -= 1

    # Deduplicate: same product_id (or same URL fallback) → keep best rank
    seen = {}
    duplicates_log = []

    for lens in raw_lenses:
        key = lens["product_id"] if lens["product_id"] > 0 else lens["url"]
        if not key:
            key = lens["name"]  # last resort

        if key in seen:
            existing = seen[key]
            existing["appearance_count"] += 1
            if lens["page"] not in existing["appearance_pages"]:
                existing["appearance_pages"].append(lens["page"])
            # Keep the best (lowest) rank
            if lens["rank"] < existing["rank"]:
                existing["rank"] = lens["rank"]
                existing["best_page"] = lens["page"]
            duplicates_log.append(lens["name"])
        else:
            lens["appearance_count"] = 1
            lens["appearance_pages"] = [lens["page"]]
            lens["best_page"] = lens["page"]
            seen[key] = lens

    result = sorted(seen.values(), key=lambda x: x["rank"])
    result = result[:max_items]

    # Log duplicates if any
    if duplicates_log:
        print(f"  Parser: {len(duplicates_log)} cross-page duplicates, deduped to {len(result)} unique")
        for name in list(set(duplicates_log))[:5]:
            print(f"    ↳ {name[:60]}")

    return result
