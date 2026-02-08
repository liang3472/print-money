"""
RTDS 价格快照存储：按 15 分钟边界保存 Polymarket RTDS（Binance/Chainlink）价格，
用于在未结算时用同一数据源预估 UP/DOWN，与官方结算一致。
文档: https://docs.polymarket.com/developers/RTDS/RTDS-crypto-prices
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from dateutil import parser as date_parser
from dateutil import tz

logger = logging.getLogger(__name__)

# 快照文件最多保留条数（约 24 小时）
MAX_SNAPSHOTS = 96

# 资产 -> RTDS symbol (Binance)
ASSET_TO_SYMBOL = {"btc": "btcusdt", "eth": "ethusdt", "sol": "solusdt"}


def _period_key(dt: datetime) -> str:
    """将 datetime 规范到 15 分钟整点并转为 ISO 字符串（UTC）。"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz.UTC)
    dt = dt.astimezone(tz.UTC)
    minute = (dt.minute // 15) * 15
    norm = dt.replace(minute=minute, second=0, microsecond=0)
    return norm.strftime("%Y-%m-%dT%H:%M:%SZ")


def load_snapshots(path: str) -> list[dict]:
    """加载快照列表，每项为 { "period_end_iso": "...", "prices": { "btc": float, ... } }。"""
    p = Path(path)
    if not p.is_file():
        return []
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception as e:
        logger.warning("load_snapshots %s failed: %s", path, e)
        return []


def save_snapshot(path: str, period_end_iso: str, prices: dict[str, float]) -> None:
    """追加一条快照并保留最近 MAX_SNAPSHOTS 条。prices 键为 btc/eth/sol。"""
    snapshots = load_snapshots(path)
    snapshots.append({"period_end_iso": period_end_iso, "prices": prices})
    snapshots = snapshots[-MAX_SNAPSHOTS:]
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(p, "w", encoding="utf-8") as f:
            json.dump(snapshots, f, ensure_ascii=False, indent=0)
    except Exception as e:
        logger.warning("save_snapshot %s failed: %s", path, e)


def get_price_at_period(snapshots: list[dict], period_end: datetime, asset: str) -> Optional[float]:
    """从快照列表中取最接近 period_end 的该资产价格（允许 ±2 分钟内）。"""
    key = _period_key(period_end)
    try:
        target_ts = date_parser.parse(key)
        if target_ts.tzinfo is None:
            target_ts = target_ts.replace(tzinfo=tz.UTC)
    except Exception:
        return None
    best = None
    best_diff_sec = 999999
    for s in snapshots:
        iso = s.get("period_end_iso")
        if not iso:
            continue
        try:
            ts = date_parser.parse(iso)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=tz.UTC)
        except Exception:
            continue
        diff = abs((ts - target_ts).total_seconds())
        if diff <= 120 and diff < best_diff_sec:  # 2 分钟内
            prices = s.get("prices") or {}
            v = prices.get(asset.lower())
            if v is not None and isinstance(v, (int, float)):
                best_diff_sec = diff
                best = float(v)
    return best


def get_estimated_result(
    asset: str,
    period_end: datetime,
    snapshots_path: str,
) -> Optional[str]:
    """
    用 RTDS 快照计算该时段预估结果：period_end 时刻价格 vs period_end-15min 时刻价格。
    UP = 涨，DOWN = 跌；无快照则返回 None。
    """
    snapshots = load_snapshots(snapshots_path)
    if not snapshots:
        return None
    from datetime import timedelta
    price_end = get_price_at_period(snapshots, period_end, asset)
    price_start = get_price_at_period(snapshots, period_end - timedelta(minutes=15), asset)
    if price_end is None or price_start is None:
        return None
    if price_end > price_start:
        return "UP"
    if price_end < price_start:
        return "DOWN"
    return "DOWN"  # 平盘按 DOWN 处理（与常见规则一致，可改）
