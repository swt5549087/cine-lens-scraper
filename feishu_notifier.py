"""
Feishu notification helper: send success/failure alerts to user.
"""

import traceback
from datetime import datetime
import requests
from config_loader import config as cfg


_USER_OPEN_ID = "ou_ec2930e1825f791db8063acaa6245cea"


def _get_session():
    s = requests.Session()
    s.trust_env = False
    return s


def _get_headers():
    cfg_f = cfg["feishu"]
    session = _get_session()
    resp = session.post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": cfg_f["app_id"], "app_secret": cfg_f["app_secret"]},
        timeout=10,
    )
    token = resp.json()["tenant_access_token"]
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _send_text(text: str):
    try:
        headers = _get_headers()
        _get_session().post(
            "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=open_id",
            headers=headers,
            json={
                "receive_id": _USER_OPEN_ID,
                "msg_type": "text",
                "content": f'{{"text":"{text}"}}'
            },
            timeout=10,
        )
    except Exception:
        pass  # Don't crash if notification itself fails


def notify_success(items: int, new_entries: int, insights: int, scrape_date: str,
                   sanity_overall: str = "ok", sanity_warnings: int = 0):
    status_icon = {"ok": "✅", "warning": "⚠️", "error": "🔴"}.get(sanity_overall, "✅")
    msg = (
        f"{status_icon} B&H 镜头数据同步完成\\n"
        f"日期: {scrape_date}\\n"
        f"抓取: {items} 款镜头\\n"
        f"新品入榜: {new_entries} 款\\n"
        f"PM洞察: {insights} 条\\n"
        f"数据自检: {sanity_overall}"
    )
    if sanity_warnings > 0:
        msg += f" ({sanity_warnings}项需关注)"
    _send_text(msg)


def notify_error(stage: str, error: str):
    msg = (
        f"⚠️ B&H 镜头同步异常\\n"
        f"阶段: {stage}\\n"
        f"时间: {datetime.now().strftime('%H:%M')}\\n"
        f"错误: {error[:200]}"
    )
    _send_text(msg)
