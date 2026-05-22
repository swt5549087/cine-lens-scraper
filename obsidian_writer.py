"""
Generate Obsidian Markdown notes and JSON data files.
Expanded template with multi-dimensional analysis for PMs.
"""

import os
import json
from datetime import date
from jinja2 import Environment, BaseLoader
from config_loader import config as cfg


VAULT = cfg["obsidian"]["vault_path"]
DAILY_DIR = os.path.join(VAULT, cfg["obsidian"]["daily_dir"])
DATA_DIR = os.path.join(VAULT, cfg["obsidian"]["data_dir"])
REPORT_DIR = os.path.join(VAULT, cfg["obsidian"]["report_dir"])


def _money(val):
    if val is None: return "-"
    return f"{val:,.0f}"

def _int(val):
    if val is None: return ""
    return f"{int(val)}"

def _pct(val):
    if val is None: return "-"
    return f"{val:+.1f}"

def _pct_abs(val):
    if val is None: return "-"
    return f"{abs(val):.1f}"

def _plural(val):
    return "s" if val != 1 else ""


_env = Environment(loader=BaseLoader())
_env.filters["money"] = _money
_env.filters["int"] = _int
_env.filters["pct"] = _pct
_env.filters["pct_abs"] = _pct_abs
_env.filters["plural"] = _plural


DAILY_TEMPLATE_STR = """---
date: {{ analysis.date }}
source: B&H Photo Video
category: Digital Cine Lenses
items: {{ analysis.item_count }}
new_entries: {{ analysis.new_entries|length }}
top_brand: {{ top_brand.brand }}
avg_price: {{ analysis.price_stats.avg|int }}
price_range_min: {{ analysis.price_stats.min|int }}
price_range_max: {{ analysis.price_stats.max|int }}
{% if analysis.age_data %}
recent_products: {{ analysis.age_data.counts.recent }}
medium_products: {{ analysis.age_data.counts.medium }}
older_products: {{ analysis.age_data.counts.older }}
veteran_products: {{ analysis.age_data.counts.veteran }}
evergreen_count: {{ analysis.age_data.evergreen|length }}
rocket_count: {{ analysis.age_data.rockets|length }}
{% endif %}
---

# B&H 电影镜头热销榜 Top{{ analysis.item_count }} — {{ analysis.date }}

## 每日概览

| 指标 | 值 |
|------|-----|
| 品牌 TOP3 | {% for b in analysis.brand_distribution[:3] %}{{ b.brand }}({{ b.count }}){% if not loop.last %}, {% endif %}{% endfor %} |
| 价格区间 | ${{ analysis.price_stats.min|money }} ~ ${{ analysis.price_stats.max|money }} |
| 均价 | ${{ analysis.price_stats.avg|money }} |
| 今日新品 | {{ analysis.new_entries|length }} 款 |
| 涨价/降价 | {{ analysis.price_rises|length }}↑ / {{ analysis.price_drops|length }}↓ |

---

## 价格段分析

| 价格段 | 产品数 | 占比 | 均价 | 竞争度 |
|--------|--------|------|------|--------|
{% for b in analysis.price_bands.values() %}| {{ b.range }} | {{ b.count }} | {{ b.pct }}% | ${{ b.avg|money }} | {% if b.count >= 20 %}红海{% elif b.count >= 10 %}中等{% else %}蓝海{% endif %} |
{% endfor %}

---

## 产品维度分布

### 卡口类型
| 卡口 | 数量 | 占比 |
|------|------|------|
{% for m in analysis.mount_distribution %}| {{ m.mount }} | {{ m.count }} | {{ (m.count / analysis.item_count * 100)|round(1) }}% |
{% endfor %}

### 镜头类型
| 类型 | 数量 | 均价 |
|------|------|------|
{% for t in analysis.lens_type_distribution %}| {{ t.type }} | {{ t.count }} | ${{ t.avg_price|money }} |
{% endfor %}

### 光圈速度
| 光圈 | 数量 | 均价 |
|------|------|------|
{% for a in analysis.aperture_distribution %}| {{ a.label }} | {{ a.count }} | ${{ a.avg_price|money }} |
{% endfor %}

### 画幅覆盖
| 画幅 | 数量 | 均价 |
|------|------|------|
{% for s in analysis.sensor_distribution %}| {{ s.label }} | {{ s.count }} | ${{ s.avg_price|money }} |
{% endfor %}

### 焦距分布
| 焦段 | 数量 |
|------|------|
{% for f in analysis.focal_distribution %}| {{ f.label }} | {{ f.count }} |
{% endfor %}

---

## 品牌分布

| 品牌 | 数量 | 均价 |
|------|------|------|
{% for b in analysis.brand_distribution[:10] %}| {{ b.brand }} | {{ b.count }} | ${{ b.avg_price|money }} |
{% endfor %}

{% if analysis.age_data %}
---

## 产品年龄分析

### 年龄分层
| 入榜时长 | 数量 |
|----------|------|
| 3 个月内 | {{ analysis.age_data.counts.recent }} |
| 3-12 月 | {{ analysis.age_data.counts.medium }} |
| 1-2 年 | {{ analysis.age_data.counts.older }} |
| 2 年以上 | {{ analysis.age_data.counts.veteran }} |

{% if analysis.age_data.rockets %}
### 新锐冲榜 (3月内入榜即进Top20)
| 排名 | 产品 | 品牌 | 价格 | 首现 |
|------|------|------|------|------|
{% for r in analysis.age_data.rockets[:10] %}| {{ r.rank }} | {{ r.name }} | {{ r.brand }} | ${{ r.price|money }} | {{ r.first_seen }} |
{% endfor %}
{% endif %}

{% if analysis.age_data.evergreen %}
### 长青爆款 (入榜超2年仍在Top20)
| 排名 | 产品 | 品牌 | 价格 | 首现 |
|------|------|------|------|------|
{% for e in analysis.age_data.evergreen[:10] %}| {{ e.rank }} | {{ e.name }} | {{ e.brand }} | ${{ e.price|money }} | {{ e.first_seen }} |
{% endfor %}

> 这些产品长期霸榜说明该细分市场缺乏有力竞争者。
{% endif %}
{% endif %}

---

{% if insights %}
## PM 洞察与行动建议

{% for ins in insights %}
### {{ loop.index }}. {{ ins.title }}
**{{ ins.body }}**

{{ ins.detail }}

{% endfor %}
{% endif %}

---

## 🔬 排名可信度分析

{% set high = credibility|selectattr('level', 'equalto', 'high')|list %}
{% set mid = credibility|selectattr('level', 'equalto', 'medium')|list %}
{% set low = credibility|selectattr('level', 'equalto', 'low')|list %}

| 可信度 | 数量 | 占比 |
|--------|------|------|
| ✅ 高可信 (≥60分) | {{ high|length }} | {{ (high|length / credibility|length * 100)|round(0)|int }}% |
| ⚠️ 中等 (40-59) | {{ mid|length }} | {{ (mid|length / credibility|length * 100)|round(0)|int }}% |
| ❌ 可疑 (<40分) | {{ low|length }} | {{ (low|length / credibility|length * 100)|round(0)|int }}% |

{% if low|length > 0 %}
### ❌ 可疑产品清单
| 排名 | 产品 | 品牌 | 评分 | 可疑原因 |
|------|------|------|------|------|
{% for c in low[:10] %}| {{ c.rank }} | {{ c.name[:40] }} | {{ c.brand }} | {{ c.score }} | {{ c.reasons|join(', ') }} |
{% endfor %}
{% endif %}

{% set boosted = credibility|selectattr('appearance_count', 'gt', 1)|list %}
{% if boosted|length > 0 %}
### 📢 B&H 跨页助推产品 (同品出现在多个页面)
| 排名 | 产品 | 品牌 | 出现次数 | 可信评分 |
|------|------|------|----------|----------|
{% for b in boosted[:10] %}| {{ b.rank }} | {{ b.name[:40] }} | {{ b.brand }} | {{ b.appearance_count }}次 | {{ b.score }}分 |
{% endfor %}

> 这些产品在多个页面重复出现，可能是B&H算法偏好或付费推广位，排名信号已打折(-15分)。
{% endif %}

{% if high|length > 0 %}
### ✅ 高可信 Top10
| 排名 | 产品 | 品牌 | 评分 | 评论 | 历史天数 |
|------|------|------|------|------|------|
{% for c in high[:10] %}| {{ c.rank }} | {{ c.name[:40] }} | {{ c.brand }} | {{ c.score }} | {{ c.reviews_count }} | {{ c.history_days }}天 |
{% endfor %}
{% endif %}

---

## 🩺 数据自检报告

{% for check in sanity_checks %}
| {{ check.name }} | {% if check.level == 'error' %}🔴{% elif check.level == 'warning' %}⚠️{% elif check.level == 'info' %}ℹ️{% else %}✅{% endif %} | {{ check.detail }} |
{% endfor %}

{% if sanity_overall != 'ok' %}
> {% if sanity_overall == 'error' %}🔴 数据严重异常，建议人工复核{% else %}⚠️ 部分数据可疑，建议关注{% endif %}
{% endif %}

{% if analysis.new_entries %}
---

## 新品入榜

| 排名 | 产品 | 品牌 | 价格 |
|------|------|------|------|
{% for n in analysis.new_entries[:15] %}| {{ n.rank }} | [{{ n.name }}]({{ n.url }}) | {{ n.brand }} | ${{ n.price|money }} |
{% endfor %}
{% endif %}

{% if analysis.price_rises %}
---

## 涨价产品

| 产品 | 品牌 | 现价 | 涨幅 |
|------|------|------|------|
{% for p in analysis.price_rises[:10] %}| [{{ p.name }}]({{ p.url }}) | {{ p.brand }} | ${{ p.price|money }} | {% if p.change_pct %}↑{{ p.change_pct|pct }}%{% endif %} |
{% endfor %}
{% endif %}

{% if analysis.price_drops %}
---

## 降价产品

| 产品 | 品牌 | 现价 | 降幅 |
|------|------|------|------|
{% for p in analysis.price_drops[:10] %}| [{{ p.name }}]({{ p.url }}) | {{ p.brand }} | ${{ p.price|money }} | {% if p.change_pct %}↓{{ p.change_pct|pct_abs }}%{% endif %} |
{% endfor %}
{% endif %}

---

## 完整榜单 Top 50

| 排名 | 产品 | 品牌 | 价格 | 卡口 | 画幅 | 类型 |
|------|------|------|------|------|------|------|
{% for l in lenses[:50] %}| {{ l.rank }} | [{{ l.name }}]({{ l.url }}) | {{ l.brand }} | ${{ l.price|money }} | {{ l.mount }} | {{ l.sensor_coverage }} | {{ l.lens_type }} |
{% endfor %}

{% if lenses|length > 50 %}
完整 Top{{ lenses|length }} 数据文件见: `{{ data_rel_path }}`
{% endif %}

---

## 🔍 Dataview 可排序视图

```dataview
TABLE latest_rank as "排名", brand as "品牌", latest_price as "价格", mount as "卡口", sensor as "画幅", lens_type as "类型"
FROM "CineLensProducts"
WHERE latest_date = "{{ analysis.date }}"
SORT latest_rank ASC
```
"""

DAILY_TEMPLATE = _env.from_string(DAILY_TEMPLATE_STR)


def ensure_dirs():
    for d in [DAILY_DIR, DATA_DIR, REPORT_DIR]:
        os.makedirs(d, exist_ok=True)


def write_daily_note(lenses: list[dict], analysis: dict, insights: list[dict],
                      sanity_checks: list[dict] = None, sanity_overall: str = "ok",
                      scrape_date: str = ""):
    ensure_dirs()

    top_brand = analysis["brand_distribution"][0] if analysis["brand_distribution"] else {"brand": "N/A", "count": 0}
    data_filename = f"daily_lenses_{scrape_date}.json"
    data_rel_path = f"../CineLensData/{data_filename}"

    # Add percentage to price bands
    total_items = analysis.get("item_count", 1) or 1
    for b in analysis.get("price_bands", {}).values():
        b["pct"] = round(b["count"] / total_items * 100, 1)

    credibility = analysis.get("credibility", [])

    md = DAILY_TEMPLATE.render(
        lenses=lenses,
        analysis=analysis,
        insights=insights,
        credibility=credibility,
        sanity_checks=sanity_checks or [],
        sanity_overall=sanity_overall,
        top_brand=top_brand,
        data_rel_path=data_rel_path,
    )

    filepath = os.path.join(DAILY_DIR, f"{scrape_date}.md")
    with open(filepath, "w") as f:
        f.write(md)
    print(f"  Wrote daily note: {filepath}")


def write_json_data(lenses: list[dict], scrape_date: str, scraped_at: str):
    ensure_dirs()
    data = {
        "date": scrape_date,
        "scraped_at": scraped_at,
        "count": len(lenses),
        "source": "B&H Photo Video",
        "lenses": lenses,
    }
    filepath = os.path.join(DATA_DIR, f"daily_lenses_{scrape_date}.json")
    with open(filepath, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
    print(f"  Wrote JSON data: {filepath}")


def write_report(md_content: str, filename: str):
    ensure_dirs()
    filepath = os.path.join(REPORT_DIR, filename)
    with open(filepath, "w") as f:
        f.write(md_content)
    print(f"  Wrote report: {filepath}")
