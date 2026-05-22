"""
Data sanity checker: cross-day validation to detect scraping anomalies,
ranking inconsistencies, and data quality issues.
"""

from history_db import (
    get_previous_date,
    get_top_n_urls,
    get_rank_shifts,
    get_price_anomalies,
    get_brand_share,
    get_page_counts,
)


def run_sanity_checks(scrape_date: str, credibility: list[dict]) -> list[dict]:
    """Run all sanity checks. Returns list of {name, ok, level, detail}."""
    checks = []
    prev_date = get_previous_date(scrape_date)

    # ── 1. Top10 turnover rate ──
    if prev_date:
        today_top10 = set(get_top_n_urls(scrape_date, 10))
        yesterday_top10 = set(get_top_n_urls(prev_date, 10))
        if yesterday_top10:
            replaced = len(yesterday_top10 - today_top10)
            level = "error" if replaced >= 7 else ("warning" if replaced >= 5 else "ok")
            checks.append({
                "name": "Top10 替换率",
                "ok": level != "error",
                "level": level,
                "detail": f"{replaced}/10 个位置变化" + (
                    " 🔴 过半替换，B&H 可能调整排序算法" if level == "error"
                    else " ⚠️ 高于正常波动" if level == "warning"
                    else ""
                ),
            })

    # ── 2. Credibility summary ──
    high_count = sum(1 for c in credibility if c["score"] >= 50)
    low_count = sum(1 for c in credibility if c["score"] < 40)
    total = len(credibility) or 1
    checks.append({
        "name": "高可信产品占比",
        "ok": True,  # Low credibility is B&H's issue, not our scraping failure
        "level": "info" if high_count < 30 else "ok",
        "detail": f"{high_count}/{total} ({round(high_count/total*100)}%)" + (
            " — B&H Best Seller排名缺乏客观销售信号（缺少TopSeller徽章/评论）"
            if high_count < 30 else ""
        ),
    })

    # ── 3. Suspicious product count ──
    if low_count >= 15:
        checks.append({
            "name": "可疑产品过多",
            "ok": False,
            "level": "warning",
            "detail": f"{low_count} 个低可信产品 (>{round(low_count/total*100)}%)，后2页可能有填充物",
        })
    else:
        checks.append({
            "name": "可疑产品数",
            "ok": True,
            "level": "ok",
            "detail": f"{low_count} 个低可信产品",
        })

    # ── 4. Rank shifts (>=30 positions) ──
    if prev_date:
        shifts = get_rank_shifts(scrape_date, prev_date, threshold=30)
        if shifts:
            items = ", ".join(f"{s['name'][:25]}(#{s['old_rank']}→#{s['new_rank']})" for s in shifts[:5])
            checks.append({
                "name": "排名突变",
                "ok": False,
                "level": "warning",
                "detail": f"{len(shifts)} 个产品排名变动超过30位: {items}",
            })
        else:
            checks.append({
                "name": "排名突变",
                "ok": True,
                "level": "ok",
                "detail": "无异常波动",
            })

    # ── 5. Price anomalies (>=30% change) ──
    if prev_date:
        price_anomalies = get_price_anomalies(scrape_date, prev_date, pct_threshold=30)
        if price_anomalies:
            items = ", ".join(f"{p['name'][:20]}({p['pct']}%)" for p in price_anomalies[:5])
            checks.append({
                "name": "价格异常",
                "ok": False,
                "level": "warning",
                "detail": f"{len(price_anomalies)} 个产品价格波动超过30%: {items}",
            })
        else:
            checks.append({
                "name": "价格异常",
                "ok": True,
                "level": "ok",
                "detail": "无异常价格波动",
            })

    # ── 6. Brand concentration spike ──
    today_brand = get_brand_share(scrape_date)
    if prev_date:
        yesterday_brand = get_brand_share(prev_date)
        if yesterday_brand["share"] > 0 and today_brand["share"] > 0:
            diff = today_brand["share"] - yesterday_brand["share"]
            if diff > 10:
                checks.append({
                    "name": "品牌集中度异常",
                    "ok": False,
                    "level": "warning",
                    "detail": f"{today_brand['brand']} 占比从 {yesterday_brand['share']}% 升至 {today_brand['share']}% (↑{diff}%)，B&H页面可能异常",
                })
            else:
                checks.append({
                    "name": "品牌集中度",
                    "ok": True,
                    "level": "ok",
                    "detail": f"{today_brand['brand']} {today_brand['share']}%",
                })
    else:
        checks.append({
            "name": "品牌集中度",
            "ok": True,
            "level": "ok",
            "detail": f"{today_brand['brand']} {today_brand['share']}% (无历史数据对比)",
        })

    # ── 7. Page completeness ──
    page_counts = get_page_counts(scrape_date)
    per_page = [page_counts[i] for i in range(4)]
    low_pages = [i+1 for i, c in enumerate(per_page) if c < 20]
    if low_pages:
        checks.append({
            "name": "页面完整性",
            "ok": False,
            "level": "warning",
            "detail": f"第{'、'.join(str(p) for p in low_pages)}页产品不足20个 ({', '.join(str(c) for c in per_page)})",
        })
    else:
        checks.append({
            "name": "页面完整性",
            "ok": True,
            "level": "ok",
            "detail": f"4页共{sum(per_page)}个产品 ({', '.join(str(c) for c in per_page)})",
        })

    # Compute overall status
    has_error = any(c["level"] == "error" for c in checks)
    has_warning = any(c["level"] == "warning" for c in checks)

    if has_error:
        overall = "error"
    elif has_warning:
        overall = "warning"
    else:
        overall = "ok"

    return checks, overall
