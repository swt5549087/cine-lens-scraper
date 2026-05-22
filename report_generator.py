"""
Generate weekly and monthly trend reports for Obsidian.
"""

from datetime import date, datetime, timedelta

from jinja2 import Environment, BaseLoader

from history_db import (
    get_all_dates,
    get_brand_distribution,
    get_mount_distribution,
    get_price_stats,
    get_new_entries,
)
from obsidian_writer import write_report, _money, _pct, _pct_abs


_env = Environment(loader=BaseLoader())
_env.filters["money"] = _money
_env.filters["pct"] = _pct
_env.filters["pct_abs"] = _pct_abs

WEEKLY_TEMPLATE_STR = """---
date: {{ report_date }}
type: weekly_report
period: {{ start_date }} ~ {{ end_date }}
days: {{ days_count }}
source: B&H Photo Video
---

# 电影镜头热销周报 — {{ start_date }} ~ {{ end_date }}

## 本周概览

| 指标 | 周一({{ start_date }}) | 周日({{ end_date }}) | 变化 |
|------|------|------|------|
| 品牌 TOP1 | {{ start_brand.brand }}({{ start_brand.count }}) | {{ end_brand.brand }}({{ end_brand.count }}) | — |
| 均价 | ${{ start_price.avg|money }} | ${{ end_price.avg|money }} | {% if end_price.avg > start_price.avg %}↑{% else %}↓{% endif %}${{ (end_price.avg - start_price.avg)|abs|money }} |
| PL 卡口占比 | {{ start_pl_pct }}% | {{ end_pl_pct }}% | — |

## 品牌 Top10 变化

| 品牌 | 周一 | 周日 | 变化 |
|------|------|------|------|
{% for b in brand_comparison %}| {{ b.brand }} | {{ b.start_count }} | {{ b.end_count }} | {% if b.diff > 0 %}↑{{ b.diff }}{% elif b.diff < 0 %}↓{{ b.diff|abs }}{% else %}—{% endif %} |
{% endfor %}

## 卡口类型变化

| 卡口 | 周一 | 周日 | 变化 |
|------|------|------|------|
{% for m in mount_comparison %}| {{ m.mount }} | {{ m.start_count }} | {{ m.end_count }} | {% if m.diff > 0 %}↑{{ m.diff }}{% elif m.diff < 0 %}↓{{ m.diff|abs }}{% else %}—{% endif %} |
{% endfor %}

{% if new_entries %}
## 本周新入榜产品

| 日期 | 产品 | 品牌 | 排名 | 价格 |
|------|------|------|------|------|
{% for n in new_entries %}| {{ n.date }} | {{ n.name }} | {{ n.brand }} | {{ n.rank }} | ${{ n.price|money }} |
{% endfor %}
{% endif %}
"""

WEEKLY_TEMPLATE = _env.from_string(WEEKLY_TEMPLATE_STR)


def generate_weekly_report():
    dates = get_all_dates()
    if len(dates) < 2:
        print("  Not enough data for weekly report (need at least 2 days)")
        return

    sorted_dates = sorted(dates)
    start_date = sorted_dates[0]
    end_date = sorted_dates[-1]

    reports = []
    week_start = date.fromisoformat(start_date)
    week_end = week_start + timedelta(days=6)

    while week_start.isoformat() <= end_date:
        monday = week_start.isoformat()
        sunday = min(week_end, date.fromisoformat(end_date)).isoformat()

        if monday in dates and sunday in dates:
            reports.append((monday, sunday))

        week_start = week_end + timedelta(days=1)
        week_end = week_start + timedelta(days=6)

    for mon, sun in reports:
        start_dist = get_brand_distribution(mon)
        end_dist = get_brand_distribution(sun)
        start_price = get_price_stats(mon)
        end_price = get_price_stats(sun)
        start_mount = get_mount_distribution(mon)
        end_mount = get_mount_distribution(sun)

        start_pl = next((m["count"] for m in start_mount if m["mount"] == "PL"), 0)
        end_pl = next((m["count"] for m in end_mount if m["mount"] == "PL"), 0)
        start_total = sum(m["count"] for m in start_mount) or 1
        end_total = sum(m["count"] for m in end_mount) or 1

        brand_set = set()
        for b in start_dist:
            brand_set.add(b["brand"])
        for b in end_dist:
            brand_set.add(b["brand"])

        brand_comparison = []
        for brand in brand_set:
            sc = next((b["count"] for b in start_dist if b["brand"] == brand), 0)
            ec = next((b["count"] for b in end_dist if b["brand"] == brand), 0)
            brand_comparison.append({"brand": brand, "start_count": sc, "end_count": ec, "diff": ec - sc})
        brand_comparison.sort(key=lambda x: x["end_count"], reverse=True)
        brand_comparison = brand_comparison[:15]

        mount_set = set()
        for m in start_mount:
            mount_set.add(m["mount"])
        for m in end_mount:
            mount_set.add(m["mount"])

        mount_comparison = []
        for mount_name in mount_set:
            sc = next((m["count"] for m in start_mount if m["mount"] == mount_name), 0)
            ec = next((m["count"] for m in end_mount if m["mount"] == mount_name), 0)
            mount_comparison.append({"mount": mount_name, "start_count": sc, "end_count": ec, "diff": ec - sc})
        mount_comparison.sort(key=lambda x: x["end_count"], reverse=True)

        new_entries = get_new_entries(sun)

        start_brand_top = start_dist[0] if start_dist else {"brand": "N/A", "count": 0}
        end_brand_top = end_dist[0] if end_dist else {"brand": "N/A", "count": 0}

        md = WEEKLY_TEMPLATE.render(
            report_date=date.today().isoformat(),
            start_date=mon,
            end_date=sun,
            days_count=len([d for d in dates if mon <= d <= sun]),
            start_brand=start_brand_top,
            end_brand=end_brand_top,
            start_price=start_price,
            end_price=end_price,
            start_pl_pct=round(start_pl / start_total * 100, 1) if start_total else 0,
            end_pl_pct=round(end_pl / end_total * 100, 1) if end_total else 0,
            brand_comparison=brand_comparison,
            mount_comparison=mount_comparison,
            new_entries=new_entries[:20],
        )

        filename = f"weekly_{mon}_{sun}.md"
        write_report(md, filename)
