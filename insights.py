"""
PM Insight Engine: generates actionable product recommendations
from scraped lens market data using rule-based analysis.
"""


def generate_insights(analysis: dict) -> list[dict]:
    """Generate a ranked list of PM insights from today's analysis."""
    insights = []

    # ── 1. Price band gap analysis ──
    bands = analysis.get("price_bands", {})
    if bands:
        total = sum(b["count"] for b in bands.values())
        for b in bands.values():
            pct = b["count"] / total * 100 if total else 0
            b["pct"] = round(pct, 1)

        # Find most crowded band
        crowded = max(bands.values(), key=lambda x: x["count"])
        insights.append({
            "priority": "high",
            "category": "price_positioning",
            "title": "价格段分析",
            "body": f"{crowded['range']} 价位段最拥挤 ({crowded['count']}款, 占{crowded['pct']}%)。",
            "detail": _price_band_detail(bands),
        })

        # Find least crowded band (excluding premium which is naturally small)
        sparse_bands = [b for b in bands.values() if b["label"] not in ("premium",) and b["count"] > 0]
        if sparse_bands:
            sparse = min(sparse_bands, key=lambda x: x["count"])
            crowded_label = crowded["label"]
            if sparse["label"] != crowded["label"] and sparse["pct"] < 10:
                insights.append({
                    "priority": "high",
                    "category": "price_opportunity",
                    "title": "价格空白机会",
                    "body": f"{sparse['range']} 价位段仅有 {sparse['count']} 款产品 ({sparse['pct']}%)，竞争较少。",
                    "detail": "该价位段主流品牌缺位明显，新品定价在此区间可获得较高能见度。",
                })

    # ── 2. Lens type insights ──
    lens_types = analysis.get("lens_type_distribution", [])
    anamorphic = next((t for t in lens_types if t["type"] == "anamorphic"), None)
    prime = next((t for t in lens_types if t["type"] == "prime"), None)
    zoom = next((t for t in lens_types if t["type"] == "zoom"), None)
    total_types = sum(t["count"] for t in lens_types)

    if anamorphic and total_types > 0:
        anamorphic_pct = anamorphic["count"] / total_types * 100
        if anamorphic_pct >= 15:
            insights.append({
                "priority": "high",
                "category": "lens_type_trend",
                "title": "变形宽银幕镜头持续火热",
                "body": f"Anamorphic 镜头占热销榜 {anamorphic_pct:.0f}% ({anamorphic['count']} 款)，均价 ${anamorphic['avg_price']:,.0f}。",
                "detail": "入门级 Anamorphic ($500-1500) 增速最快，建议优先布局该价格段的自动对焦变形宽银幕产品。",
            })

    if zoom and total_types > 0:
        zoom_pct = zoom["count"] / total_types * 100
        if zoom_pct < 10:
            insights.append({
                "priority": "medium",
                "category": "lens_type_opportunity",
                "title": "变焦电影镜头供给不足",
                "body": f"Zoom 镜头仅占 {zoom_pct:.0f}% ({zoom['count']} 款)，市场供给低于需求。",
                "detail": "全画幅电动变焦电影镜头尤其稀缺（仅 Sony/Nikon/DJI 三家），是巨大的差异化机会。",
            })

    # ── 3. Mount ecosystem & gap analysis ──
    mounts = analysis.get("mount_distribution", [])
    total_mount = sum(m["count"] for m in mounts)
    mount_pl = next((m for m in mounts if m["mount"] == "PL"), None)
    mount_e = next((m for m in mounts if m["mount"] == "E"), None)
    mount_rf = next((m for m in mounts if m["mount"] == "RF"), None)

    if mount_rf and total_mount > 0:
        rf_pct = mount_rf["count"] / total_mount * 100
        if rf_pct > 5:
            insights.append({
                "priority": "high",
                "category": "mount_ecosystem",
                "title": "Canon RF 卡口生态正在崛起",
                "body": f"RF 卡口产品占 {rf_pct:.0f}% ({mount_rf['count']} 款)，增速明显。",
                "detail": "Canon Cinema EOS 系列推动 RF 卡口电影镜头需求，Sirui/Thypoch 已率先布局，建议跟进。",
            })

    # ── 4. AF (autofocus) lens analysis ──
    af_brands = _find_af_lenses(analysis)
    if af_brands:
        insights.append({
            "priority": "high",
            "category": "af_opportunity",
            "title": "自动对焦电影镜头是蓝海",
            "body": f"仅 {len(af_brands)} 个品牌提供 AF 电影镜头：{'、'.join(af_brands)}。",
            "detail": "Sony FX/Canon C 系列用户对 AF 电影镜头需求旺盛，目前供给严重不足。任何新 AF 电影镜头都有先发优势。",
        })

    # ── 5. Age / longevity analysis ──
    age = analysis.get("age_data")
    if age:
        evergreen = age.get("evergreen", [])
        rockets = age.get("rockets", [])
        veteran = age.get("veteran", [])

        if len(evergreen) >= 2:
            oldest_names = ", ".join(f"{e['name'][:30]}(#{e['rank']})" for e in evergreen[:3])
            insights.append({
                "priority": "medium",
                "category": "evergreen_alert",
                "title": "长青产品暴露市场缺口",
                "body": f"{len(evergreen)} 款上市超 2 年仍居 Top20：{oldest_names}。",
                "detail": "这些老产品长期霸榜说明该细分市场缺乏有力竞争者。产品经理应重点研究这些品的功能组合与定价，寻找替代升级机会。",
            })

        if rockets:
            rocket_names = ", ".join(f"{r['name'][:25]}" for r in rockets[:3])
            insights.append({
                "priority": "high",
                "category": "newcomer_rockets",
                "title": "新锐冲榜产品揭示市场风向",
                "body": f"{len(rockets)} 款新品 3 月内杀入 Top20：{rocket_names}。",
                "detail": "这些产品的共同特征（自动对焦/变形宽银幕/全画幅轻量化）是当前市场最饥渴的需求方向。",
            })

    # ── 6. Sensor coverage shift ──
    sensors = analysis.get("sensor_distribution", [])
    ff = next((s for s in sensors if "Full" in s["label"]), None)
    s35 = next((s for s in sensors if "Super 35" in s["label"]), None)
    total_sensor = sum(s["count"] for s in sensors)
    if ff and s35 and total_sensor > 0:
        ff_pct = ff["count"] / total_sensor * 100
        s35_pct = s35["count"] / total_sensor * 100
        insights.append({
            "priority": "medium",
            "category": "sensor_trend",
            "title": f"Full Frame 占 {ff_pct:.0f}%，S35 占 {s35_pct:.0f}%",
            "body": f"全画幅 ({ff['count']}款) 已超越 S35 ({s35['count']}款)，均价 ${ff['avg_price']:,.0f} vs ${s35['avg_price']:,.0f}。",
            "detail": "全画幅是主流方向，但 S35 在低成本/轻量化领域仍有不可替代性。做高端差异选 FF，做性价比选 S35。",
        })

    # ── 7. Focal length hotspot ──
    focals = analysis.get("focal_distribution", [])
    if focals:
        most = max(focals, key=lambda x: x["count"])
        total_focal = sum(f["count"] for f in focals)
        most_pct = most["count"] / total_focal * 100 if total_focal else 0
        insights.append({
            "priority": "low",
            "category": "focal_hotspot",
            "title": "焦距热门段分析",
            "body": f"「{most['label']}」焦距产品最多 ({most['count']}款, {most_pct:.0f}%)。",
            "detail": "做单颗产品时优先考虑热门焦段 (35/50mm)，做套组时需覆盖全焦段以提升客单价。",
        })

    # Sort by priority
    prio_map = {"high": 0, "medium": 1, "low": 2}
    insights.sort(key=lambda x: prio_map.get(x["priority"], 2))

    return insights


def _price_band_detail(bands: dict) -> str:
    parts = []
    for b in bands.values():
        parts.append(f"{b['label']}({b['range']}): {b['count']}款 ({b.get('pct', 0)}%)")
    return " | ".join(parts)


def _find_af_lenses(analysis: dict) -> list[str]:
    """Find brands that have autofocus cine lenses in today's data."""
    # We detect AF from product names (AF, Autofocus, auto focus)
    af_keywords = ["AF ", " AF", "Autofocus", "auto focus", "AF Lens"]
    af_brands = set()
    lenses = analysis.get("all_lenses", [])
    for l in lenses:
        name = l.get("name", "")
        if any(kw.lower() in name.lower() for kw in af_keywords):
            af_brands.add(l.get("brand", "Unknown"))
    return sorted(af_brands)
