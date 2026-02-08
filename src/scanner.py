"""
扫描逻辑：计算 5 个时段、拉取结果、判定连续、触发钉钉。
"""

import logging
from datetime import datetime, timedelta
from typing import Optional

from dateutil import tz

from .config import load_config
from .dingtalk import send_markdown
from .polymarket import fetch_results_for_asset

logger = logging.getLogger(__name__)

# 消息展示：UP 绿色球 🟢，DOWN 红色球 🔴


def _value_display(value: Optional[str]) -> str:
    """UP -> 🟢 UP，DOWN -> 🔴 DOWN；序列用球或 -。"""
    if value == "UP":
        return "🟢 UP"
    if value == "DOWN":
        return "🔴 DOWN"
    return value or ""


def _result_display(r: Optional[str], is_estimated: bool = False) -> str:
    """单次结果展示：UP -> 🟢，DOWN -> 🔴，None -> -；预估时追加 (预估)。"""
    s = "🟢" if r == "UP" else ("🔴" if r == "DOWN" else "-")
    if is_estimated and r:
        s += "(估)"
    return s


def tail_consecutive_count_resolved(
    values: list[Optional[str]],
    estimated: list[bool],
) -> tuple[int, Optional[str]]:
    """
    从末尾往前数连续相同且「已结算」（非预估）的个数；预估位视为 None。
    用于告警：仅当已结算的连续次数达到阈值才触发钉钉。
    """
    if not values or len(values) != len(estimated):
        return 0, None
    # 将预估位视为 None 再计数
    resolved = [v if not estimated[i] else None for i, v in enumerate(values)]
    return tail_consecutive_count(resolved)


def get_period_end_times(now: datetime, periods: int, tz_name: str) -> list[datetime]:
    """
    计算「当前时段往前推 periods 个」的 15 分钟时段结束时间（从旧到新）。
    例如 now=14:17, periods=5 -> [13:15, 13:30, 13:45, 14:00, 14:15]。
    """
    try:
        zone = tz.gettz(tz_name) or tz.UTC
    except Exception:
        zone = tz.UTC
    if now.tzinfo is None:
        now = now.replace(tzinfo=zone)
    else:
        now = now.astimezone(zone)
    # 当前所在 15 分钟段的结束时间（整点、15、30、45）
    minute = (now.minute // 15) * 15
    latest_end = now.replace(minute=minute, second=0, microsecond=0)
    if minute == now.minute and now.second == 0 and now.microsecond == 0:
        # 恰好在整点，则「当前时段」为刚结束的那段
        latest_end = latest_end - timedelta(minutes=15)
    ends = []
    for i in range(periods):
        t = latest_end - timedelta(minutes=15 * (periods - 1 - i))
        ends.append(t)
    return ends


def max_consecutive_run(values: list[Optional[str]]) -> tuple[int, Optional[str]]:
    """
    在 values 中找最长连续相同非 None 的段。
    返回 (长度, 该段的值 "UP"|"DOWN")；若无则 (0, None)。
    """
    if not values:
        return 0, None
    best_len, best_val = 0, None
    cur_len, cur_val = 0, None
    for v in values:
        if v is None:
            cur_len, cur_val = 0, None
            continue
        if v == cur_val:
            cur_len += 1
        else:
            cur_val = v
            cur_len = 1
        if cur_len > best_len:
            best_len, best_val = cur_len, cur_val
    return best_len, best_val


def tail_consecutive_count(values: list[Optional[str]]) -> tuple[int, Optional[str]]:
    """
    从「靠近当前时间」的一端（列表末尾）往前数，连续相同非 None 的个数。
    values 按时间从旧到新排列，故末尾为最近时段。
    返回 (长度, 该值 "UP"|"DOWN")；若末尾为 None 或空则 (0, None)。
    用于告警：仅当最近 N 次结果连续相同时才触发。
    """
    if not values:
        return 0, None
    last_val = values[-1]
    if last_val is None:
        return 0, None
    count = 0
    for i in range(len(values) - 1, -1, -1):
        if values[i] != last_val:
            break
        count += 1
    return count, last_val


def run_once(config_path: Optional[str] = None) -> None:
    """
    执行一次扫描：对每个标的拉取 5 个时段结果，若「靠近当前时间」的最近 x 次连续相同则发钉钉。
    """
    cfg = load_config(config_path)
    logging.getLogger().setLevel(getattr(logging, (cfg.get("log_level") or "info").upper()))
    periods = (cfg.get("lookback") or {}).get("periods", 5)
    tz_name = cfg.get("timezone") or "UTC"
    zone = tz.gettz(tz_name) or tz.UTC
    # 使用带时区的“当前时间”，避免把本地时间误当 UTC 导致时段错位、结果全 None
    now = datetime.now(zone)
    period_ends = get_period_end_times(now, periods, tz_name)
    consecutive_count = (cfg.get("alert") or {}).get("consecutive_count", 3)
    assets = cfg.get("assets") or ["btc", "eth", "sol"]
    dingtalk_cfg = cfg.get("dingtalk") or {}
    webhook = dingtalk_cfg.get("webhook_url") or ""
    secret = dingtalk_cfg.get("secret") or ""
    retry = dingtalk_cfg.get("retry_count", 2)
    estimate_cfg = cfg.get("estimate") or {}
    use_rtds_estimate = bool(estimate_cfg.get("use_rtds_estimate", False))
    rtds_price_store_path = (estimate_cfg.get("rtds_price_store_path") or "").strip() or None

    POLYMARKET_EVENT_BASE = "https://polymarket.com/event/"

    logger.info("scan at %s (tz=%s), periods=%s, consecutive>=%s, assets=%s, rtds_estimate=%s",
                now.isoformat(), tz_name, periods, consecutive_count, assets, use_rtds_estimate)

    alerts: list[dict] = []  # 汇总所有触发的告警，最后一条消息发出

    for asset in assets:
        results, slugs, estimated = fetch_results_for_asset(
            asset, period_ends,
            use_rtds_estimate=use_rtds_estimate,
            rtds_price_store_path=rtds_price_store_path,
        )
        logger.info("asset=%s results=%s estimated=%s period_ends=%s", asset, results, estimated,
                    [t.strftime("%H:%M") for t in period_ends])
        # 告警仅基于已结算结果（预估不计入连续）
        length, value = tail_consecutive_count_resolved(results, estimated)
        if length >= consecutive_count and value:
            start_i = len(results) - length
            end_i = len(results) - 1
            start_end = period_ends[start_i]
            end_end = period_ends[end_i]
            time_range_str = f"{start_end.strftime('%Y-%m-%d %H:%M')} ~ {end_end.strftime('%H:%M')} ({tz_name})"
            # 链接使用当前事件（最近时段）的结束时间戳，格式: btc-updown-15m-{unix_ts}
            event_ts = int(end_end.timestamp())
            link_slug = f"{asset.lower()}-updown-15m-{event_ts}"
            event_link = f"{POLYMARKET_EVENT_BASE}{link_slug}"
            alerts.append({
                "asset": asset.upper(),
                "length": length,
                "value": value,
                "time_range_str": time_range_str,
                "results": results,
                "estimated": estimated,
                "event_link": event_link,
            })

    if alerts and webhook:
        # 汇总为一条钉钉消息，每条告警带链接
        title = f"Polymarket 15min 连续告警汇总（{len(alerts)} 条）"
        lines = [
            f"### {title}\n",
            f"共 **{len(alerts)}** 个标的触发连续相同结果告警。\n",
        ]
        for a in alerts:
            link_line = f"[打开市场]({a['event_link']})" if a.get("event_link") else "（无链接）"
            value_display = _value_display(a["value"])
            lines.append(
                f"- **{a['asset']}** 连续 **{a['length']}** 次 {value_display} — 时段 {a['time_range_str']} — {link_line}\n"
            )
            est = a.get("estimated") or [False] * len(a["results"])
            seq = ", ".join(_result_display(r, est[i] if i < len(est) else False)
                            for i, r in enumerate(a["results"]))
            lines.append(f"  - 序列: {seq}\n")
        text = "".join(lines)
        ok = send_markdown(webhook, title, text, secret=secret, retry_count=retry)
        if ok:
            logger.info("dingtalk sent aggregated alert for %s assets", len(alerts))
        else:
            logger.warning("dingtalk send failed for aggregated alert")
    elif alerts and not webhook:
        for a in alerts:
            logger.warning(
                "alert condition met for %s (%s x %s) but no webhook configured",
                a["asset"], a["length"], a["value"],
            )
