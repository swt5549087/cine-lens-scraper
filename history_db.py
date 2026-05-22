"""
SQLite database for historical lens data.
Tracks daily snapshots, price changes, new entries, and multi-dimensional analysis.
"""

import sqlite3
from datetime import date, datetime
from typing import Optional
from config_loader import get_db_path


SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scrape_date TEXT NOT NULL,
    rank INTEGER NOT NULL,
    product_url TEXT NOT NULL,
    product_id INTEGER DEFAULT 0,
    estimated_year INTEGER DEFAULT 0,
    name TEXT NOT NULL,
    brand TEXT,
    price REAL,
    price_original REAL,
    mount TEXT,
    focal_range TEXT,
    max_aperture TEXT,
    sensor_coverage TEXT,
    lens_type TEXT,
    rating REAL,
    reviews_count INTEGER,
    in_stock INTEGER,
    image_url TEXT,
    scraped_at TEXT NOT NULL,
    UNIQUE(scrape_date, product_url)
);

CREATE TABLE IF NOT EXISTS price_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_url TEXT NOT NULL,
    scrape_date TEXT NOT NULL,
    price REAL,
    price_change REAL,
    change_pct REAL,
    UNIQUE(product_url, scrape_date)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_date ON daily_snapshots(scrape_date);
CREATE INDEX IF NOT EXISTS idx_snapshots_url ON daily_snapshots(product_url);
CREATE INDEX IF NOT EXISTS idx_snapshots_brand ON daily_snapshots(brand);
CREATE INDEX IF NOT EXISTS idx_snapshots_lens_type ON daily_snapshots(lens_type);
CREATE INDEX IF NOT EXISTS idx_snapshots_mount ON daily_snapshots(mount);
CREATE INDEX IF NOT EXISTS idx_snapshots_sensor ON daily_snapshots(sensor_coverage);
CREATE INDEX IF NOT EXISTS idx_price_history_url ON price_history(product_url);
CREATE INDEX IF NOT EXISTS idx_price_history_date ON price_history(scrape_date);
"""

# Ensure new columns exist
MIGRATIONS = [
    "ALTER TABLE daily_snapshots ADD COLUMN product_id INTEGER DEFAULT 0",
    "ALTER TABLE daily_snapshots ADD COLUMN estimated_year INTEGER DEFAULT 0",
    "ALTER TABLE daily_snapshots ADD COLUMN is_top_seller INTEGER DEFAULT 0",
    "ALTER TABLE daily_snapshots ADD COLUMN appearance_count INTEGER DEFAULT 1",
    "ALTER TABLE daily_snapshots ADD COLUMN appearance_pages TEXT DEFAULT ''",
]


def get_db() -> sqlite3.Connection:
    path = get_db_path()
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    for sql in MIGRATIONS:
        try:
            conn.execute(sql)
        except sqlite3.OperationalError:
            pass  # Column already exists
    conn.commit()
    return conn


def save_daily_snapshot(lenses: list[dict], scrape_date: str, scraped_at: str):
    conn = get_db()
    inserted = 0
    skipped = 0
    for lens in lenses:
        try:
            conn.execute("""
                INSERT INTO daily_snapshots
                    (scrape_date, rank, product_url, product_id, estimated_year,
                     name, brand, price, price_original,
                     mount, focal_range, max_aperture, sensor_coverage, lens_type,
                     rating, reviews_count, in_stock, is_top_seller,
                     appearance_count, appearance_pages, image_url, scraped_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                scrape_date, lens["rank"], lens["url"],
                lens.get("product_id", 0), lens.get("estimated_year", 0),
                lens["name"], lens["brand"],
                lens.get("price"), lens.get("price_original"),
                lens.get("mount"), lens.get("focal_range"), lens.get("max_aperture"),
                lens.get("sensor_coverage"), lens.get("lens_type"),
                lens.get("rating"), lens.get("reviews_count"),
                1 if lens.get("in_stock") else 0,
                1 if lens.get("is_top_seller") else 0,
                lens.get("appearance_count", 1),
                ",".join(map(str, lens.get("appearance_pages", []))),
                lens.get("image_url"), scraped_at,
            ))
            inserted += 1
        except sqlite3.IntegrityError:
            # Update metadata for existing row (e.g. product_id from URL, is_top_seller)
            pid = lens.get("product_id", 0)
            ey = lens.get("estimated_year", 0)
            ts = 1 if lens.get("is_top_seller") else 0
            if pid > 0 or ts > 0:
                conn.execute("""
                    UPDATE daily_snapshots SET product_id=?, estimated_year=?, is_top_seller=?
                    WHERE scrape_date=? AND product_url=?
                """, (pid, ey, ts, scrape_date, lens["url"]))
            skipped += 1
    conn.commit()

    if skipped > 0:
        print(f"  DB: {inserted} inserted, {skipped} duplicates skipped")

    _update_price_history(conn, lenses, scrape_date)
    conn.close()


def _update_price_history(conn: sqlite3.Connection, lenses: list[dict], scrape_date: str):
    for lens in lenses:
        if lens.get("price") is None:
            continue
        row = conn.execute(
            "SELECT price FROM price_history WHERE product_url=? ORDER BY scrape_date DESC LIMIT 1",
            (lens["url"],)
        ).fetchone()
        prev_price = row[0] if row else None
        price_change = None
        change_pct = None
        if prev_price is not None and prev_price != 0:
            price_change = lens["price"] - prev_price
            change_pct = round((price_change / prev_price) * 100, 2)
        conn.execute("""
            INSERT OR REPLACE INTO price_history
                (product_url, scrape_date, price, price_change, change_pct)
            VALUES (?, ?, ?, ?, ?)
        """, (lens["url"], scrape_date, lens["price"], price_change, change_pct))
    conn.commit()


# ── Basic queries ──

def get_previous_date(current_date: str) -> Optional[str]:
    conn = get_db()
    row = conn.execute(
        "SELECT DISTINCT scrape_date FROM daily_snapshots WHERE scrape_date < ? ORDER BY scrape_date DESC LIMIT 1",
        (current_date,)
    ).fetchone()
    conn.close()
    return row[0] if row else None


def get_lenses_for_date(scrape_date: str, limit: int = 200) -> list[dict]:
    conn = get_db()
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM daily_snapshots WHERE scrape_date = ? ORDER BY rank LIMIT ?",
        (scrape_date, limit)
    ).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        # Normalize: product_url -> url for template compatibility
        d["url"] = d.get("product_url", "")
        result.append(d)
    return result


def get_all_dates() -> list[str]:
    conn = get_db()
    rows = conn.execute("SELECT DISTINCT scrape_date FROM daily_snapshots ORDER BY scrape_date").fetchall()
    conn.close()
    return [r[0] for r in rows]


# ── Price change / New entries ──

def get_price_changes(scrape_date: str) -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        SELECT ds.name, ds.brand, ph.price, ph.price_change, ph.change_pct, ds.product_url
        FROM price_history ph
        JOIN daily_snapshots ds ON ph.product_url = ds.product_url AND ph.scrape_date = ds.scrape_date
        WHERE ph.scrape_date = ? AND ph.price_change IS NOT NULL AND ph.price_change != 0
        ORDER BY ABS(ph.change_pct) DESC
    """, (scrape_date,)).fetchall()
    conn.close()
    return [{"name": r[0], "brand": r[1], "price": r[2], "change": r[3], "change_pct": r[4], "url": r[5]} for r in rows]


def get_new_entries(scrape_date: str) -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        SELECT ds.name, ds.brand, ds.rank, ds.price, ds.product_url
        FROM daily_snapshots ds
        WHERE ds.scrape_date = ?
          AND ds.product_url NOT IN (
              SELECT DISTINCT product_url FROM daily_snapshots WHERE scrape_date < ?
          )
        ORDER BY ds.rank
    """, (scrape_date, scrape_date)).fetchall()
    conn.close()
    return [{"name": r[0], "brand": r[1], "rank": r[2], "price": r[3], "url": r[4]} for r in rows]


# ── Brand / Mount / Price stats ──

def get_brand_distribution(scrape_date: str) -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        SELECT brand, COUNT(*) as cnt, ROUND(AVG(price), 0) as avg_price
        FROM daily_snapshots WHERE scrape_date = ?
        GROUP BY brand ORDER BY cnt DESC LIMIT 15
    """, (scrape_date,)).fetchall()
    conn.close()
    return [{"brand": r[0], "count": r[1], "avg_price": r[2]} for r in rows]


def get_mount_distribution(scrape_date: str) -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        SELECT mount, COUNT(*) as cnt FROM daily_snapshots
        WHERE scrape_date = ? AND mount != 'Unknown'
        GROUP BY mount ORDER BY cnt DESC
    """, (scrape_date,)).fetchall()
    conn.close()
    return [{"mount": r[0], "count": r[1]} for r in rows]


def get_price_stats(scrape_date: str) -> dict:
    conn = get_db()
    row = conn.execute("""
        SELECT MIN(price), MAX(price), ROUND(AVG(price), 0)
        FROM daily_snapshots WHERE scrape_date = ? AND price IS NOT NULL
    """, (scrape_date,)).fetchone()
    conn.close()
    return {"min": row[0] or 0, "max": row[1] or 0, "avg": row[2] or 0}


# ── Multi-dimensional analysis ──

def get_price_band_distribution(scrape_date: str) -> dict:
    conn = get_db()
    bands = {
        "budget": (0, 500),
        "entry": (500, 1000),
        "mid": (1000, 3000),
        "high": (3000, 10000),
        "premium": (10000, 999999),
    }
    result = {}
    for label, (lo, hi) in bands.items():
        row = conn.execute(
            "SELECT COUNT(*), ROUND(AVG(price),0) FROM daily_snapshots WHERE scrape_date = ? AND price >= ? AND price < ?",
            (scrape_date, lo, hi)
        ).fetchone()
        result[label] = {"label": label, "range": f"${lo:,}-${hi:,}" if hi < 999999 else f"${lo:,}+", "count": row[0], "avg": row[1] or 0}
    conn.close()
    return result


def get_focal_distribution(scrape_date: str) -> list[dict]:
    conn = get_db()
    cats = {
        "ultra_wide": "Ultra Wide (<24mm)",
        "wide": "Wide (24-35mm)",
        "standard": "Standard (35-70mm)",
        "tele": "Tele (>70mm)",
        "zoom_set": "Zoom / Kit",
    }
    result = []
    for key, label in cats.items():
        if key == "zoom_set":
            where = "(lens_type = 'zoom' OR name LIKE '%Kit%' OR name LIKE '%Set%')"
        elif key == "ultra_wide":
            where = "(focal_range LIKE '%mm' AND CAST(REPLACE(REPLACE(focal_range, 'mm', ''), '-', '.') AS REAL) < 24) AND lens_type != 'zoom'"
        elif key == "wide":
            where = "(focal_range LIKE '%mm' AND CAST(REPLACE(REPLACE(focal_range, 'mm', ''), '-', '.') AS REAL) >= 24 AND CAST(REPLACE(REPLACE(focal_range, 'mm', ''), '-', '.') AS REAL) < 35) AND lens_type != 'zoom'"
        elif key == "standard":
            where = "(focal_range LIKE '%mm' AND CAST(REPLACE(REPLACE(focal_range, 'mm', ''), '-', '.') AS REAL) >= 35 AND CAST(REPLACE(REPLACE(focal_range, 'mm', ''), '-', '.') AS REAL) < 70) AND lens_type != 'zoom'"
        elif key == "tele":
            where = "(focal_range LIKE '%mm' AND CAST(REPLACE(REPLACE(focal_range, 'mm', ''), '-', '.') AS REAL) >= 70) AND lens_type != 'zoom'"
        row = conn.execute(f"SELECT COUNT(*) FROM daily_snapshots WHERE scrape_date = ? AND {where}", (scrape_date,)).fetchone()
        result.append({"label": label, "count": row[0]})
    conn.close()
    return result


def get_lens_type_distribution(scrape_date: str) -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        SELECT lens_type, COUNT(*) as cnt, ROUND(AVG(price),0) as avg_price
        FROM daily_snapshots WHERE scrape_date = ?
        GROUP BY lens_type ORDER BY cnt DESC
    """, (scrape_date,)).fetchall()
    conn.close()
    return [{"type": r[0], "count": r[1], "avg_price": r[2]} for r in rows]


def get_aperture_distribution(scrape_date: str) -> list[dict]:
    conn = get_db()
    # T<2.0=fast, T2.0-T2.9=standard, T3+=slow
    rows = conn.execute("""
        SELECT
            CASE
                WHEN max_aperture LIKE 'T1.%' OR max_aperture LIKE 'T0.%' OR max_aperture LIKE 'f/1.%' OR max_aperture LIKE 'f/0.%' THEN 'Fast (<T2.0)'
                WHEN max_aperture LIKE 'T2.%' OR max_aperture LIKE 'f/2.%' THEN 'Standard (T2.0-T2.9)'
                WHEN max_aperture != 'Unknown' THEN 'Slow (T3.0+)'
                ELSE 'Unknown'
            END as speed,
            COUNT(*) as cnt,
            ROUND(AVG(price),0) as avg_price
        FROM daily_snapshots WHERE scrape_date = ?
        GROUP BY speed ORDER BY cnt DESC
    """, (scrape_date,)).fetchall()
    conn.close()
    return [{"label": r[0], "count": r[1], "avg_price": r[2]} for r in rows]


def get_sensor_distribution(scrape_date: str) -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        SELECT sensor_coverage, COUNT(*) as cnt, ROUND(AVG(price),0) as avg_price
        FROM daily_snapshots WHERE scrape_date = ? AND sensor_coverage != 'Unknown'
        GROUP BY sensor_coverage ORDER BY cnt DESC
    """, (scrape_date,)).fetchall()
    conn.close()
    return [{"label": r[0], "count": r[1], "avg_price": r[2]} for r in rows]


# ── Product age / longevity ──

def get_first_seen_dates(scrape_date: str) -> dict:
    """Map product_url -> first_scrape_date from all history."""
    conn = get_db()
    rows = conn.execute("""
        SELECT ds.product_url, MIN(ds.scrape_date) as first_seen
        FROM daily_snapshots ds
        WHERE ds.product_url IN (SELECT product_url FROM daily_snapshots WHERE scrape_date = ?)
        GROUP BY ds.product_url
    """, (scrape_date,)).fetchall()
    conn.close()
    return {r[0]: r[1] for r in rows}


def get_age_distribution(scrape_date: str) -> dict:
    """Group today's products by age based on first_seen dates and estimated_year."""
    first_seen = get_first_seen_dates(scrape_date)
    today = date.today()
    conn = get_db()
    rows = conn.execute("""
        SELECT product_url, name, brand, rank, price, estimated_year
        FROM daily_snapshots WHERE scrape_date = ?
    """, (scrape_date,)).fetchall()
    conn.close()

    recent = []     # < 3 months
    medium = []     # 3-12 months
    older = []      # 1-2 years
    veteran = []    # 2+ years

    for r in rows:
        fs = first_seen.get(r[0])
        est_year = r[5] or 0
        if fs:
            try:
                fs_date = date.fromisoformat(fs)
                months = (today.year - fs_date.year) * 12 + (today.month - fs_date.month)
                if months < 3:
                    recent.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": fs, "months": max(months, 0)})
                elif months < 12:
                    medium.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": fs, "months": months})
                elif months < 24:
                    older.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": fs, "months": months})
                else:
                    veteran.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": fs, "months": months})
            except ValueError:
                # Fallback: use estimated_year
                years = max(today.year - est_year, 0)
                months = years * 12
                if months < 3:
                    recent.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})
                elif months < 12:
                    medium.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})
                elif months < 24:
                    older.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})
                else:
                    veteran.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})
        else:
            years = max(today.year - est_year, 0)
            months = years * 12
            if years < 1:
                recent.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})
            elif years < 2:
                medium.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})
            elif years < 3:
                older.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})
            else:
                veteran.append({"name": r[1], "brand": r[2], "rank": r[3], "price": r[4], "first_seen": f"~{est_year}", "months": months})

    # Products in Top20 that are veteran = "evergreen anomalies"
    evergreen = [p for p in veteran if p["rank"] <= 20]
    # Products in Top20 that are recent = "newcomer rockets"
    rockets = [p for p in recent if p["rank"] <= 20]

    return {
        "recent": recent,
        "medium": medium,
        "older": older,
        "veteran": veteran,
        "evergreen": evergreen,
        "rockets": rockets,
        "counts": {
            "recent": len(recent),
            "medium": len(medium),
            "older": len(older),
            "veteran": len(veteran),
        }
    }


def get_brand_trends() -> list[dict]:
    conn = get_db()
    rows = conn.execute("""
        WITH brand_counts AS (
            SELECT scrape_date, brand, COUNT(*) as cnt FROM daily_snapshots
            GROUP BY scrape_date, brand
        ),
        daily_totals AS (
            SELECT scrape_date, COUNT(*) as total FROM daily_snapshots GROUP BY scrape_date
        )
        SELECT bc.scrape_date, bc.brand, bc.cnt, ROUND(bc.cnt * 100.0 / dt.total, 1) as pct
        FROM brand_counts bc JOIN daily_totals dt ON bc.scrape_date = dt.scrape_date
        ORDER BY bc.scrape_date, bc.cnt DESC
    """).fetchall()
    conn.close()
    return [{"date": r[0], "brand": r[1], "count": r[2], "pct": r[3]} for r in rows]


def get_product_history(product_url: str) -> list[dict]:
    """Get full rank/price history for a single product."""
    conn = get_db()
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT scrape_date, rank, price, in_stock, name, brand, mount, lens_type, sensor_coverage
        FROM daily_snapshots WHERE product_url = ?
        ORDER BY scrape_date DESC
    """, (product_url,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_product_urls(scrape_date: str) -> list[dict]:
    """Get all unique product URLs for today's snapshot with their current data."""
    conn = get_db()
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT product_url, name, brand, rank, price, mount, sensor_coverage, lens_type,
               estimated_year, product_id, rating, reviews_count, image_url
        FROM daily_snapshots WHERE scrape_date = ?
        ORDER BY rank
    """, (scrape_date,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_price_history_for_product(product_url: str) -> list[dict]:
    """Get price change history for a single product."""
    conn = get_db()
    conn.row_factory = sqlite3.Row
    rows = conn.execute("""
        SELECT scrape_date, price, price_change, change_pct
        FROM price_history WHERE product_url = ?
        ORDER BY scrape_date DESC
    """, (product_url,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Sanity check & credibility queries ──

def get_top_n_urls(scrape_date: str, n: int = 10) -> list[str]:
    """Get product URLs of top-N ranked items for a given date."""
    conn = get_db()
    rows = conn.execute(
        "SELECT product_url FROM daily_snapshots WHERE scrape_date = ? ORDER BY rank LIMIT ?",
        (scrape_date, n)
    ).fetchall()
    conn.close()
    return [r[0] for r in rows]


def get_rank_shifts(scrape_date: str, prev_date: str, threshold: int = 30) -> list[dict]:
    """Find products whose rank shifted >= threshold positions vs previous day."""
    conn = get_db()
    rows = conn.execute("""
        SELECT t.name, t.rank as new_rank, p.rank as old_rank, t.product_url
        FROM daily_snapshots t
        JOIN daily_snapshots p ON t.product_url = p.product_url AND p.scrape_date = ?
        WHERE t.scrape_date = ?
          AND ABS(t.rank - p.rank) >= ?
        ORDER BY ABS(t.rank - p.rank) DESC
    """, (prev_date, scrape_date, threshold)).fetchall()
    conn.close()
    return [
        {"name": r[0], "new_rank": r[1], "old_rank": r[2], "url": r[3]}
        for r in rows
    ]


def get_price_anomalies(scrape_date: str, prev_date: str, pct_threshold: float = 30.0) -> list[dict]:
    """Find products whose price changed >= threshold % vs previous day."""
    conn = get_db()
    rows = conn.execute("""
        SELECT t.name, t.price as new_price, p.price as old_price, t.product_url
        FROM daily_snapshots t
        JOIN daily_snapshots p ON t.product_url = p.product_url AND p.scrape_date = ?
        WHERE t.scrape_date = ?
          AND t.price IS NOT NULL AND p.price IS NOT NULL AND p.price > 0
          AND ABS((t.price - p.price) / p.price * 100) >= ?
    """, (prev_date, scrape_date, pct_threshold)).fetchall()
    conn.close()
    return [
        {"name": r[0], "new_price": r[1], "old_price": r[2],
         "pct": round((r[1] - r[2]) / r[2] * 100, 1), "url": r[3]}
        for r in rows
    ]


def get_brand_share(scrape_date: str) -> dict:
    """Get the market share of the #1 brand as a percentage."""
    conn = get_db()
    row = conn.execute("""
        SELECT brand, COUNT(*)*100.0/(SELECT COUNT(*) FROM daily_snapshots WHERE scrape_date=?)
        FROM daily_snapshots WHERE scrape_date=?
        GROUP BY brand ORDER BY COUNT(*) DESC LIMIT 1
    """, (scrape_date, scrape_date)).fetchone()
    conn.close()
    if row:
        return {"brand": row[0], "share": round(row[1], 1)}
    return {"brand": "", "share": 0}


def get_page_counts(scrape_date: str) -> list[int]:
    """Count products per 'page' (rank buckets of ~30)."""
    conn = get_db()
    counts = []
    for lo, hi in [(1, 30), (31, 60), (61, 90), (91, 200)]:
        row = conn.execute(
            "SELECT COUNT(*) FROM daily_snapshots WHERE scrape_date=? AND rank BETWEEN ? AND ?",
            (scrape_date, lo, hi)
        ).fetchone()
        counts.append(row[0])
    conn.close()
    return counts


def get_rank_stability(scrape_date: str, days: int = 7) -> list[dict]:
    """For today's products, compute rank stability over the last N days."""
    import datetime as dt
    end = dt.date.fromisoformat(scrape_date)
    start = end - dt.timedelta(days=days)
    start_str = start.isoformat()

    conn = get_db()
    rows = conn.execute("""
        SELECT ds.product_url, ds.name, ds.brand, ds.rank as today_rank,
               AVG(h.rank) as avg_rank,
               (SELECT COUNT(*) FROM daily_snapshots WHERE product_url=ds.product_url
                AND scrape_date < ? AND scrape_date >= ?) as history_days
        FROM daily_snapshots ds
        LEFT JOIN daily_snapshots h ON ds.product_url = h.product_url
            AND h.scrape_date < ? AND h.scrape_date >= ?
        WHERE ds.scrape_date = ?
        GROUP BY ds.product_url
        ORDER BY ds.rank
    """, (scrape_date, start_str, scrape_date, start_str, scrape_date)).fetchall()
    conn.close()
    return [
        {"url": r[0], "name": r[1], "brand": r[2], "today_rank": r[3],
         "avg_rank": round(r[4], 1) if r[4] else None, "history_days": r[5] or 0}
        for r in rows
    ]
