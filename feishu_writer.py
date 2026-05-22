"""
Feishu Bitable Writer: sync B&H daily lens data to Feishu Bitable.
Uses app-level tenant_access_token for server-to-server calls.

Table structure: one big table with date column, filterable by date.
"""

import os
import time
import requests
from datetime import datetime
from config_loader import config as cfg

# Feishu API base
BASE_URL = "https://open.feishu.cn/open-apis"

# Tenant access token cache
_token_cache = {"token": None, "expires_at": 0}

# Bypass system proxy (common issue with Clash/Xray)
_API_SESSION = None


def _get_session() -> requests.Session:
    global _API_SESSION
    if _API_SESSION is None:
        _API_SESSION = requests.Session()
        _API_SESSION.trust_env = False
    return _API_SESSION


def _get_app_credentials():
    """Read App ID and App Secret from lark-cli config or config.yaml."""
    # Try lark-cli config first
    cli_config_path = os.path.expanduser("~/.larksuite/config.json")
    if os.path.exists(cli_config_path):
        import json
        with open(cli_config_path) as f:
            cli_cfg = json.load(f)
        app_id = cli_cfg.get("app_id", "")
        app_secret = cli_cfg.get("app_secret", "")
        if app_id and app_secret:
            return app_id, app_secret

    # Fallback to config.yaml
    feishu_cfg = cfg.get("feishu", {})
    return feishu_cfg.get("app_id", ""), feishu_cfg.get("app_secret", "")


def _get_tenant_token() -> str:
    """Get or refresh tenant_access_token."""
    now = time.time()
    if _token_cache["token"] and now < _token_cache["expires_at"] - 60:
        return _token_cache["token"]

    app_id, app_secret = _get_app_credentials()
    if not app_id or not app_secret:
        raise RuntimeError(
            "Feishu App ID / Secret not found. "
            "Run 'lark-cli config init --new' or set feishu.app_id / feishu.app_secret in config.yaml"
        )

    resp = _get_session().post(
        f"{BASE_URL}/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"Failed to get tenant token: {data}")

    _token_cache["token"] = data["tenant_access_token"]
    _token_cache["expires_at"] = now + data.get("expire", 7200)
    return _token_cache["token"]


def _api_headers():
    return {
        "Authorization": f"Bearer {_get_tenant_token()}",
        "Content-Type": "application/json",
    }


# ── Table Configuration ──

TABLE_NAME = "B&H Cine Lens Daily"
TABLE_FIELDS = [
    {"field_name": "日期", "type": 5},           # Date
    {"field_name": "排名", "type": 2},            # Number
    {"field_name": "产品名称", "type": 1},         # Text
    {"field_name": "品牌", "type": 1},             # Text
    {"field_name": "价格", "type": 2},             # Number
    {"field_name": "卡口", "type": 3},             # Select
    {"field_name": "画幅", "type": 3},             # Select
    {"field_name": "镜头类型", "type": 3},          # Select
    {"field_name": "光圈", "type": 1},             # Text
    {"field_name": "焦距", "type": 1},             # Text
    {"field_name": "评分", "type": 2},             # Number
    {"field_name": "评论数", "type": 2},            # Number
    {"field_name": "库存", "type": 1},             # Text
    {"field_name": "产品ID", "type": 2},           # Number
    {"field_name": "估算年份", "type": 2},          # Number
    {"field_name": "B&H链接", "type": 15},          # URL
    {"field_name": "首次入榜", "type": 1},          # Text (date string)
]

# Cache for existing table/app IDs
_table_cache = {}


def _get_or_create_table(app_token: str) -> str:
    """Find existing table or create one. Returns table_id."""
    if "table_id" in _table_cache:
        return _table_cache["table_id"]

    # List existing tables
    resp = _get_session().get(
        f"{BASE_URL}/bitable/v1/apps/{app_token}/tables",
        headers=_api_headers(),
        timeout=10,
    )
    data = resp.json()
    if data.get("code") == 0:
        for table in data.get("data", {}).get("items", []):
            if table.get("name") == TABLE_NAME:
                _table_cache["table_id"] = table["table_id"]
                return table["table_id"]

    # Create new table
    resp = _get_session().post(
        f"{BASE_URL}/bitable/v1/apps/{app_token}/tables",
        headers=_api_headers(),
        json={
            "table": {
                "name": TABLE_NAME,
                "default_view_name": "按日期分组",
                "fields": TABLE_FIELDS,
            }
        },
        timeout=10,
    )
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"Failed to create table: {data}")

    table_id = data["data"]["table_id"]
    _table_cache["table_id"] = table_id
    return table_id


def _get_or_create_app() -> str:
    """Get or create the Bitable app. Returns app_token."""
    if "app_token" in _table_cache:
        return _table_cache["app_token"]

    feishu_cfg = cfg.get("feishu", {})

    # Use configured app_token if exists
    app_token = feishu_cfg.get("bitable_app_token", "")
    if app_token:
        _table_cache["app_token"] = app_token
        return app_token

    raise RuntimeError(
        "No Bitable app found. Set feishu.bitable_app_token in config.yaml"
    )


def sync_to_feishu(scrape_date: str):
    """Sync today's lens data from SQLite to Feishu Bitable."""
    # Lazy import to avoid circular deps
    from history_db import get_lenses_for_date

    lenses = get_lenses_for_date(scrape_date, limit=200)

    if not lenses:
        print("  Feishu: No data to sync")
        return

    app_token = _get_or_create_app()
    table_id = _get_or_create_table(app_token)
    print(f"  Feishu: syncing {len(lenses)} records to table {table_id[:8]}...")

    # Batch create records (Feishu API max 500 per call)
    BATCH_SIZE = 100
    total_synced = 0
    total_skipped = 0

    for i in range(0, len(lenses), BATCH_SIZE):
        batch = lenses[i:i + BATCH_SIZE]
        records = []
        for lens in batch:
            fields = {
                "日期": int(datetime.strptime(scrape_date, "%Y-%m-%d").timestamp() * 1000),
                "排名": lens.get("rank", 0),
                "产品名称": lens.get("name", "")[:200],
                "品牌": lens.get("brand", "Unknown"),
                "价格(USD)": lens.get("price") or 0,
                "卡口": lens.get("mount", "Unknown"),
                "画幅": lens.get("sensor_coverage", "Unknown"),
                "镜头类型": lens.get("lens_type", "Unknown"),
                "光圈": lens.get("max_aperture", "Unknown"),
                "焦距": lens.get("focal_range", "Unknown"),
                "评分": lens.get("rating") or 0,
                "评论数": lens.get("reviews_count") or 0,
                "库存": "有货" if lens.get("in_stock") else "缺货",
                "产品ID": lens.get("product_id", 0),
                "估算年份": lens.get("estimated_year", 0),
                "B&H链接": {"link": lens.get("url", ""), "text": "B&H页面"},
            }
            records.append({"fields": fields})

        resp = _get_session().post(
            f"{BASE_URL}/bitable/v1/apps/{app_token}/tables/{table_id}/records/batch_create",
            headers=_api_headers(),
            json={"records": records},
            timeout=30,
        )
        data = resp.json()
        if data.get("code") == 0:
            total_synced += len(batch)
        else:
            print(f"  Feishu batch error: {data}")
            total_skipped += len(batch)

    print(f"  Feishu: {total_synced} synced, {total_skipped} skipped")


# ── CLI entry ──

if __name__ == "__main__":
    import sys
    today = sys.argv[1] if len(sys.argv) > 1 else __import__("datetime").datetime.now().strftime("%Y-%m-%d")
    sync_to_feishu(today)
