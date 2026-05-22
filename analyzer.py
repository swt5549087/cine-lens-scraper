"""
Multi-dimensional trend analysis for cine lens market.
Computes price bands, focal, aperture, sensor, lens type, age distributions.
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
    }
