#!/usr/bin/env python3
"""
Main entry point: scrape B&H cine lenses, analyze, write to Obsidian + Feishu.
Usage: python main.py
"""

import sys
from datetime import datetime, timezone

from bh_scraper import BHScraper
from lens_parser import parse_all_pages
from history_db import save_daily_snapshot
from analyzer import analyze_today
from obsidian_writer import write_daily_note, write_json_data
from report_generator import generate_weekly_report
from insights import generate_insights
from product_tracker import update_product_notes
from feishu_writer import sync_to_feishu
from feishu_notifier import notify_success, notify_error
from sanity_check import run_sanity_checks
from config_loader import config, get_db_path


def main():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    scraped_at = datetime.now(timezone.utc).isoformat()
    feishu_enabled = config.get("feishu", {}).get("sync_enabled", False)

    print(f"=== B&H Cine Lens Scraper === {today}")
    print()

    # ── Step 1: Scrape ──
    print("[1/7] Scraping B&H product listing pages...")
    try:
        scraper = BHScraper()
        pages_html = scraper.run()
    except Exception as e:
        notify_error("B&H 爬取", str(e))
        sys.exit(1)

    if not pages_html:
        notify_error("B&H 爬取", "未获取到任何页面数据")
        sys.exit(1)
    print(f"  Got {len(pages_html)} page(s) of HTML")

    # ── Step 2: Parse ──
    print("[2/7] Parsing lens data from HTML...")
    try:
        lenses = parse_all_pages(pages_html)
    except Exception as e:
        notify_error("数据解析", str(e))
        sys.exit(1)

    if not lenses:
        notify_error("数据解析", "未解析到任何镜头数据")
        sys.exit(1)
    print(f"  Parsed {len(lenses)} lenses")

    # ── Step 3: Save DB ──
    print("[3/7] Saving to history database...")
    try:
        save_daily_snapshot(lenses, today, scraped_at)
    except Exception as e:
        notify_error("数据库写入", str(e))
        sys.exit(1)

    # ── Step 4: Analyze ──
    print("[4/8] Running trend analysis + PM insights...")
    try:
        analysis = analyze_today(today)
        analysis["all_lenses"] = lenses
        insights = generate_insights(analysis)
    except Exception as e:
        notify_error("数据分析和洞察生成", str(e))
        analysis = {"new_entries": [], "item_count": len(lenses)}
        insights = []

    # ── Step 5: Sanity check ──
    print("[5/8] Running data sanity check...")
    try:
        credibility = analysis.get("credibility", [])
        sanity_checks, sanity_overall = run_sanity_checks(today, credibility)
        warn_count = sum(1 for c in sanity_checks if c["level"] in ("warning", "error"))
        print(f"  Checks: {len(sanity_checks)} total, {warn_count} alerts")
        if sanity_overall == "error":
            notify_error("数据自检严重异常", f"{warn_count} 项检查未通过")
    except Exception as e:
        sanity_checks, sanity_overall = [], "ok"
        print(f"  Sanity check failed: {e}")

    # ── Step 6: Obsidian ──
    print("[6/8] Writing Obsidian daily note + JSON...")
    try:
        write_daily_note(lenses, analysis, insights, sanity_checks, sanity_overall, today)
        write_json_data(lenses, today, scraped_at)
    except Exception as e:
        notify_error("Obsidian 写入", str(e))

    # ── Step 7: Product tracker ──
    print("[7/8] Updating product tracking notes...")
    try:
        update_product_notes(today)
    except Exception as e:
        notify_error("产品追踪更新", str(e))

    # ── Step 8: Feishu sync ──
    print("[8/8] Syncing to Feishu Bitable...")
    if feishu_enabled:
        try:
            sync_to_feishu(today)
        except Exception as e:
            print(f"  Feishu sync failed (non-fatal): {e}")
            notify_error("飞书同步", str(e))
    else:
        print("  Feishu sync disabled")

    # ── Weekly report ──
    if analysis.get("prev_date"):
        try:
            print("  Generating weekly report...")
            generate_weekly_report()
        except Exception as e:
            print(f"  Weekly report failed: {e}")

    # ── Success notification ──
    new_count = len(analysis.get("new_entries", []))
    insight_count = len(insights)
    sanity_warns = sum(1 for c in (sanity_checks or []) if c["level"] in ("warning", "error"))
    notify_success(len(lenses), new_count, insight_count, today, sanity_overall, sanity_warns)

    print()
    print("=== Done ===")
    print(f"  Daily note:    Obsidian/CineLensDaily/{today}.md")
    print(f"  Dashboard:     Obsidian/CineLensDashboard.md")
    print(f"  JSON data:     Obsidian/CineLensData/daily_lenses_{today}.json")
    print(f"  Product notes: Obsidian/CineLensProducts/ ({len(lenses)} files)")
    print(f"  Feishu:        {'synced' if feishu_enabled else 'disabled'}")
    print(f"  Database:      {get_db_path()}")
    print(f"  Items:         {len(lenses)}")
    print(f"  New entries:   {new_count}")
    print(f"  Insights:      {insight_count} generated")
    print(f"  Notification:  sent to Feishu")


if __name__ == "__main__":
    main()
