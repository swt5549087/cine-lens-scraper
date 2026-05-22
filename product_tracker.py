"""
Product Tracker: maintains individual product notes in Obsidian
with rank/price history, updated daily.
"""

import os
from datetime import date, datetime

from jinja2 import Environment, BaseLoader

from config_loader import config as cfg
from history_db import (
    get_all_product_urls,
    get_product_history,
    get_price_history_for_product,
)

from obsidian_writer import _money, _int

VAULT = cfg["obsidian"]["vault_path"]
PRODUCTS_DIR = os.path.join(VAULT, "CineLensProducts")

_env = Environment(loader=BaseLoader())
_env.filters["money"] = _money
_env.filters["int"] = _int


PRODUCT_TEMPLATE_STR = """---
name: "{{ product.name | replace('"', '') }}"
brand: {{ product.brand }}
product_id: {{ product.product_id or 0 }}
estimated_year: {{ product.estimated_year or 0 }}
latest_rank: {{ product.rank }}
latest_price: {{ product.price|int }}
latest_date: {{ today }}
first_seen: {{ first_seen }}
mount: {{ product.mount }}
sensor: {{ product.sensor_coverage }}
lens_type: {{ product.lens_type }}
rating: {{ product.rating or '' }}
reviews: {{ product.reviews_count or '' }}
---

# {{ product.name }}

| 品牌 | 产品ID | 估算年份 | 卡口 | 画幅 | 类型 |
|------|--------|----------|------|------|------|
| {{ product.brand }} | {{ product.product_id }} | {{ product.estimated_year }} | {{ product.mount }} | {{ product.sensor_coverage }} | {{ product.lens_type }} |

[B&H 产品页]({{ product.product_url }})

## 排名 & 价格历史

| 日期 | 排名 | 价格 | 库存 |
|------|------|------|------|
{% for h in history %}| {{ h.scrape_date }} | #{{ h.rank }} | ${{ h.price|money }} | {% if h.in_stock %}✓{% else %}✗{% endif %} |
{% endfor %}

## 价格波动

{% if price_history|length > 1 %}
| 日期 | 价格 | 变动 |
|------|------|------|
{% for ph in price_history[:20] %}| {{ ph.scrape_date }} | ${{ ph.price|money }} | {% if ph.change_pct is not none and ph.change_pct != 0 %}{% if ph.change_pct > 0 %}↑{% else %}↓{% endif %}{{ ph.price_change|money }} ({{ ph.change_pct }}%){% else %}—{% endif %} |
{% endfor %}
{% else %}
暂无历史价格变动数据
{% endif %}
"""

PRODUCT_TEMPLATE = _env.from_string(PRODUCT_TEMPLATE_STR)


INDEX_TEMPLATE_STR = """---
date: {{ today }}
type: product_index
total_products: {{ products|length }}
---

# 产品索引

> 更新于 {{ today }}

## 按品牌分组

{% for brand in brands %}
### {{ brand.name }} ({{ brand.count }}款)

| 排名 | 产品 | 价格 | 卡口 | 画幅 |
|------|------|------|------|------|
{% for p in brand.products %}| {{ p.rank }} | [[{{ p.name|replace('"', '') }}]] | ${{ p.price|money }} | {{ p.mount }} | {{ p.sensor_coverage }} |
{% endfor %}

{% endfor %}
"""

INDEX_TEMPLATE = _env.from_string(INDEX_TEMPLATE_STR)


def _sanitize_filename(name: str) -> str:
    """Remove chars that are invalid in filenames."""
    return name.replace("/", "-").replace(":", "-").replace("?", "").replace("*", "")


def ensure_dir():
    os.makedirs(PRODUCTS_DIR, exist_ok=True)


def _product_note_path(product_name: str) -> str:
    safe = _sanitize_filename(product_name)
    return os.path.join(PRODUCTS_DIR, f"{safe}.md")


def update_product_notes(scrape_date: str):
    """Update each product's individual note with today's snapshot."""
    ensure_dir()
    products = get_all_product_urls(scrape_date)
    today = scrape_date

    for product in products:
        url = product["product_url"]
        history = get_product_history(url)
        price_hist = get_price_history_for_product(url)

        first_seen = history[-1]["scrape_date"] if history else today

        md = PRODUCT_TEMPLATE.render(
            product=product,
            history=history,
            price_history=price_hist,
            first_seen=first_seen,
            today=today,
        )

        filepath = _product_note_path(product["name"])
        with open(filepath, "w") as f:
            f.write(md)

    print(f"  Product Tracker: updated {len(products)} product notes")

    # Build brand index
    _build_index(products, today)


def _build_index(products: list[dict], today: str):
    """Generate the product index note grouped by brand."""
    brands_map = {}
    for p in products:
        brand = p["brand"]
        if brand not in brands_map:
            brands_map[brand] = {"name": brand, "count": 0, "products": []}
        brands_map[brand]["count"] += 1
        brands_map[brand]["products"].append(p)

    brands = sorted(brands_map.values(), key=lambda b: b["count"], reverse=True)

    md = INDEX_TEMPLATE.render(
        today=today,
        products=products,
        brands=brands,
    )

    filepath = os.path.join(PRODUCTS_DIR, "产品索引.md")
    with open(filepath, "w") as f:
        f.write(md)
    print(f"  Product Index: wrote with {len(brands)} brands")
