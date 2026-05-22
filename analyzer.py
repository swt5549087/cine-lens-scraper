"""
Multi-dimensional trend analysis for cine lens market.
Computes price bands, focal, aperture, sensor, lens type, age distributions,
plus product credibility scores and rank stability.
"""

from history_db import (
    get_price_changes,
    get_new_entries,
    get_brand_distribution,
    get_mount_distribution,
    get_price_stats,
    get_previous_date,
    get_lenses_for_date,
    get_price_band_distribution,
    get_focal_distribution,
    get_lens_type_distribution,
    get_aperture_distribution,
    get_sensor_distribution,
    get_age_distribution,
    get_rank_stability,
    get_page_counts,
)


def analyze_today(scrape_date: str) -> dict:
    prev_date = get_previous_date(scrape_date)

    lenses_count = len(get_lenses_for_date(scrape_date, limit=200))
    price_changes = get_price_changes(scrape_date)
    new_entries = get_new_entries(scrape_date) if prev_date else []

    brand_dist = get_brand_distribution(scrape_date)
    mount_dist = get_mount_distribution(scrape_date)
    price_stats = get_price_stats(scrape_date)
    price_bands = get_price_band_distribution(scrape_date)
    focal_dist = get_focal_distribution(scrape_date)
    lens_type_dist = get_lens_type_distribution(scrape_date)
    aperture_dist = get_aperture_distribution(scrape_date)
    sensor_dist = get_sensor_distribution(scrape_date)
    age_data = get_age_distribution(scrape_date) if prev_date else None
    credibility = compute_credibility(scrape_date)
    page_counts = get_page_counts(scrape_date)

    price_rises = [p for p in price_changes if p["change"] and p["change"] > 0]
    price_drops = [p for p in price_changes if p["change"] and p["change"] < 0]

    return {
        "date": scrape_date,
        "prev_date": prev_date,
        "item_count": lenses_count,
        "new_entries": new_entries,
        "price_rises": price_rises,
        "price_drops": price_drops,
        "brand_distribution": brand_dist,
        "mount_distribution": mount_dist,
        "price_stats": price_stats,
        "price_bands": price_bands,
        "focal_distribution": focal_dist,
        "lens_type_distribution": lens_type_dist,
        "aperture_distribution": aperture_dist,
        "sensor_distribution": sensor_dist,
        "age_data": age_data,
        "credibility": credibility,
        "page_counts": page_counts,
    }


def compute_credibility(scrape_date: str) -> list[dict]:
    """Score each product's ranking credibility (0-100)."""
    lenses = get_lenses_for_date(scrape_date, limit=200)
    stability = get_rank_stability(scrape_date, days=7)
    stability_map = {s["url"]: s for s in stability}

    all_prices = [l.get("price") or 0 for l in lenses]
    all_prices = [p for p in all_prices if p > 0]
    median_price = sorted(all_prices)[len(all_prices) // 2] if all_prices else 1000

    results = []
    for l in lenses:
        score = 0
        reasons = []

        # 1. B&H Top Seller badge (+30)
        if l.get("is_top_seller"):
            score += 30
        else:
            reasons.append("无Top Seller徽章")

        # 2. Has reviews (+20)
        reviews = l.get("reviews_count") or 0
        if reviews > 0:
            score += 20
        else:
            reasons.append("无评论")

        # 3. High review count (+10)
        if reviews >= 10:
            score += 10

        # 4. Rank stable over time (+20)
        st = stability_map.get(l.get("product_url", ""))
        if st and st["history_days"] >= 3 and st["avg_rank"]:
            diff = abs(l["rank"] - st["avg_rank"])
            if diff < 5:
                score += 20
            elif diff < 10:
                score += 10
        elif not st or st["history_days"] < 2:
            reasons.append("新入榜(排名未稳定)")

        # 5. Price in reasonable range (+10)
        price = l.get("price") or 0
        if price > 0 and median_price > 0:
            ratio = price / median_price
            if 0.3 <= ratio <= 3.0:
                score += 10
            elif ratio > 5:
                reasons.append("价格异常偏高")

        # 6. Appears in first 2 pages (+10)
        if l["rank"] <= 56:
            score += 10
        else:
            reasons.append("仅出现在后2页")

        # 7. Cross-page boosted by B&H algorithm (-15 penalty)
        appearances = l.get("appearance_count", 1)
        if appearances > 1:
            score -= 15
            pages = l.get("appearance_pages", [])
            reasons.append(f"B&H跨页助推({appearances}次,页{','.join(map(str,pages))})")

        level = "high" if score >= 50 else ("medium" if score >= 35 else "low")

        results.append({
            "rank": l["rank"],
            "name": l.get("name", ""),
            "brand": l.get("brand", ""),
            "url": l.get("product_url", ""),
            "price": price,
            "score": score,
            "level": level,
            "reasons": reasons,
            "is_top_seller": l.get("is_top_seller", False),
            "reviews_count": reviews,
            "history_days": st["history_days"] if st else 0,
            "appearance_count": appearances,
        })

    return results
