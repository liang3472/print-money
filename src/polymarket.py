"""
Polymarket Gamma API 客户端：获取 15 分钟市场的结算结果（UP/DOWN）。
API 文档: https://docs.polymarket.com/llms.txt
"""

import json
import logging
from datetime import datetime
from typing import Optional

import requests

GAMMA_API_BASE = "https://gamma-api.polymarket.com"

# 标的与搜索关键词 / 系列标识（可扩展）
ASSET_SEARCH_QUERIES = {
    "btc": "BTC 15",
    "eth": "ETH 15",
    "sol": "SOL 15",
}

logger = logging.getLogger(__name__)


def _parse_outcome(market: dict) -> Optional[str]:
    """
    从已关闭市场中解析结算结果：UP 或 DOWN。
    依据 outcomes 与 outcomePrices：胜出方价格为 1，另一方为 0。
    支持 API 返回的 JSON 字符串格式（如 '["Yes", "No"]'、'["1", "0"]'）或逗号分隔格式。
    """
    raw_outcomes = market.get("outcomes")
    raw_prices = market.get("outcomePrices")
    if raw_outcomes is None and raw_prices is None:
        return None
    outcomes = (raw_outcomes if isinstance(raw_outcomes, str) else str(raw_outcomes or "")).strip()
    prices = (raw_prices if isinstance(raw_prices, str) else str(raw_prices or "")).strip()
    if not outcomes or not prices:
        return None
    # API 常返回 JSON 数组字符串，如 '["Yes", "No"]'、'["1", "0"]'
    if outcomes.startswith("["):
        try:
            outcome_list = json.loads(outcomes)
            outcome_list = [str(x).strip() for x in outcome_list if x is not None]
        except (json.JSONDecodeError, TypeError):
            outcome_list = [o.strip() for o in outcomes.split(",") if o.strip()]
    else:
        outcome_list = [o.strip() for o in outcomes.split(",") if o.strip()]
    if prices.startswith("["):
        try:
            price_list = [float(x) for x in json.loads(prices) if x is not None]
        except (json.JSONDecodeError, TypeError, ValueError):
            return None
    else:
        try:
            price_list = [float(p.strip()) for p in prices.split(",") if p.strip()]
        except ValueError:
            return None
    if len(outcome_list) != 2 or len(price_list) != 2:
        return None
    # 胜出方为 1
    if price_list[0] >= 0.99:
        first = outcome_list[0].upper()
        if "UP" in first or "YES" in first:
            return "UP"
        if "DOWN" in first or "NO" in first:
            return "DOWN"
        return "UP" if first.startswith("U") or first.startswith("Y") else "DOWN"
    if price_list[1] >= 0.99:
        second = outcome_list[1].upper()
        if "UP" in second or "YES" in second:
            return "UP"
        if "DOWN" in second or "NO" in second:
            return "DOWN"
        return "UP" if second.startswith("U") or second.startswith("Y") else "DOWN"
    return None


def _event_end_ts(event: dict) -> Optional[datetime]:
    """从 event 取 endDate 并转为 datetime（用于时段对齐）。"""
    end = event.get("endDate") or event.get("endDateIso") or event.get("closedTime")
    if not end:
        return None
    try:
        from dateutil import parser as date_parser
        return date_parser.parse(end)
    except Exception:
        return None


def _period_end_norm(period_end: datetime) -> datetime:
    """将 period_end 规范到 15 分钟整点（分=0,15,30,45，秒=0）。"""
    minute = (period_end.minute // 15) * 15
    return period_end.replace(minute=minute, second=0, microsecond=0)


def search_events(q: str, limit: int = 50) -> list:
    """GET /public-search?q=... 返回 events 列表。"""
    url = f"{GAMMA_API_BASE}/public-search"
    params = {"q": q, "limit_per_type": limit}
    try:
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
        return (data.get("events") or [])[:limit]
    except Exception as e:
        logger.warning("search_events %s failed: %s", q, e)
        return []


def list_events(end_date_min: Optional[datetime] = None, end_date_max: Optional[datetime] = None,
                closed: Optional[bool] = None, limit: int = 100) -> list:
    """GET /events 支持 end_date_min, end_date_max, closed。"""
    url = f"{GAMMA_API_BASE}/events"
    params = {"limit": limit, "order": "endDate", "ascending": False}
    if end_date_min is not None:
        params["end_date_min"] = end_date_min.strftime("%Y-%m-%dT%H:%M:%SZ")
    if end_date_max is not None:
        params["end_date_max"] = end_date_max.strftime("%Y-%m-%dT%H:%M:%SZ")
    if closed is not None:
        params["closed"] = str(closed).lower()
    try:
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        return r.json() or []
    except Exception as e:
        logger.warning("list_events failed: %s", e)
        return []


def get_event_by_slug(slug: str) -> Optional[dict]:
    """GET /events/slug/{slug} 获取单个 event（含 markets）。"""
    url = f"{GAMMA_API_BASE}/events/slug/{slug}"
    try:
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        logger.debug("get_event_by_slug %s failed: %s", slug, e)
        return None


def fetch_results_for_asset(
    asset: str,
    period_end_times: list[datetime],
    *,
    search_first: bool = True,
    use_rtds_estimate: bool = False,
    rtds_price_store_path: Optional[str] = None,
) -> tuple[list[Optional[str]], list[Optional[str]], list[bool]]:
    """
    获取某标的在指定 5 个时段（period_end_times，从旧到新）的结算结果。
    返回 (results, slugs, estimated)：
    - results: 长度为 len(period_end_times)，每个元素为 "UP" | "DOWN" | None
    - slugs: 每个时段对应事件的 slug，用于构建 Polymarket 链接
    - estimated: 对应位为 True 表示该结果为 RTDS 预估（未结算），与官方同源
    """
    if not period_end_times:
        return [], [], []
    asset_lower = asset.lower()
    query = ASSET_SEARCH_QUERIES.get(asset_lower) or f"{asset_lower.upper()} 15"
    # 用时段范围拉事件：最早时段前 15 分钟 到 最晚时段后 1 分钟
    t_min = min(period_end_times)  # 已为 datetime
    t_max = max(period_end_times)
    from datetime import timedelta
    end_min = (t_min - timedelta(minutes=16)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end_max = (t_max + timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")

    events_in_range: list[dict] = []
    if search_first:
        events_in_range = search_events(query, limit=80)
        # 只保留 endDate 在范围内的
        events_in_range = [
            e for e in events_in_range
            if _event_end_ts(e) is not None
            and t_min - timedelta(minutes=1) <= _event_end_ts(e) <= t_max + timedelta(minutes=1)
        ]
    if not events_in_range:
        events_in_range = list_events(
            end_date_min=t_min - timedelta(minutes=16),
            end_date_max=t_max + timedelta(minutes=2),
            closed=True,
            limit=100,
        )
        # 按标题/ slug 过滤出该标的的 15 分钟市场
        title_slug = f"{asset_lower}"
        events_in_range = [
            e for e in events_in_range
            if (e.get("title") or "").lower().find(title_slug) >= 0
            or (e.get("slug") or "").lower().find(title_slug) >= 0
        ]

    # 为每个 period_end 匹配一个 event（endDate 最接近该 15 分钟整点）
    results: list[Optional[str]] = [None] * len(period_end_times)
    slugs: list[Optional[str]] = [None] * len(period_end_times)
    used_events = set()

    for i, period_end in enumerate(period_end_times):
        period_norm = _period_end_norm(period_end)
        best_event = None
        best_diff_sec = 999999
        for e in events_in_range:
            if e.get("id") in used_events:
                continue
            et = _event_end_ts(e)
            if et is None:
                continue
            diff = abs((et - period_norm).total_seconds())
            if diff < best_diff_sec and diff <= 60 * 8:  # 8 分钟内认为同一时段
                best_diff_sec = diff
                best_event = e
        if best_event is None:
            continue
        used_events.add(best_event.get("id"))
        slug = (best_event.get("slug") or "").strip() or None
        slugs[i] = slug if slug else None
        markets = best_event.get("markets") or []
        for m in markets:
            if m.get("closed") and _parse_outcome(m) is not None:
                results[i] = _parse_outcome(m)
                break
        if results[i] is None and markets:
            # 未标记 closed 但可能有 outcomePrices
            for m in markets:
                o = _parse_outcome(m)
                if o is not None:
                    results[i] = o
                    break

    estimated = [False] * len(period_end_times)
    if use_rtds_estimate and rtds_price_store_path:
        try:
            from .rtds_store import get_estimated_result
            for i, period_end in enumerate(period_end_times):
                if results[i] is not None:
                    continue
                est = get_estimated_result(asset_lower, period_end, rtds_price_store_path)
                if est is not None:
                    results[i] = est
                    estimated[i] = True
        except Exception as e:
            logger.debug("rtds estimate failed: %s", e)

    return results, slugs, estimated
