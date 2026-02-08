"""
临时调试：查看 Polymarket API 返回的 event 结构，找出为何结果为 None。
"""
import json
from datetime import datetime, timedelta
from dateutil import tz

from src.polymarket import (
    search_events,
    list_events,
    get_event_by_slug,
    _event_end_ts,
    _parse_outcome,
)
from src.scanner import get_period_end_times

def main():
    zone = tz.UTC
    now = datetime.now(zone)
    period_ends = get_period_end_times(now, periods=5, tz_name="UTC")
    t_min = min(period_ends)
    t_max = max(period_ends)

    print("=== 1. 当前计算的 5 个时段 (period_ends) ===")
    for i, t in enumerate(period_ends):
        print(f"  {i+1}: {t}")

    print("\n=== 2. search_events('BTC 15', limit=20) 返回数量 ===")
    events_search = search_events("BTC 15", limit=20)
    print(f"  共 {len(events_search)} 条")

    if events_search:
        e0 = events_search[0]
        print("\n=== 3. 第一条 event 的键 ===")
        print("  ", list(e0.keys())[:30], "...")
        print("  有 'markets':", "markets" in e0)
        print("  有 'endDate':", "endDate" in e0)
        print("  有 'endDateIso':", "endDateIso" in e0)
        print("  有 'closedTime':", "closedTime" in e0)
        end_ts = _event_end_ts(e0)
        print("  _event_end_ts(e0):", end_ts)

        markets = e0.get("markets") or []
        print(f"\n=== 4. 第一条 event 的 markets 数量: {len(markets)} ===")
        if markets:
            m0 = markets[0]
            print("  第一个 market 的键 (部分):", [k for k in m0.keys() if k in ("outcomes", "outcomePrices", "closed", "question")])
            print("  outcomes:", repr(m0.get("outcomes")))
            print("  outcomePrices:", repr(m0.get("outcomePrices")))
            print("  closed:", m0.get("closed"))
            print("  _parse_outcome(m0):", _parse_outcome(m0))
        else:
            print("  (无 markets，可能 search 接口不返回完整 market 数据)")

        slug = e0.get("slug")
        if slug:
            print(f"\n=== 5. get_event_by_slug('{slug}') 获取完整 event ===")
            full = get_event_by_slug(slug)
            if full:
                mkts = full.get("markets") or []
                print(f"  markets 数量: {len(mkts)}")
                if mkts:
                    m0 = mkts[0]
                    print("  outcomes:", repr(m0.get("outcomes")))
                    print("  outcomePrices:", repr(m0.get("outcomePrices")))
                    print("  closed:", m0.get("closed"))
                    print("  _parse_outcome(m0):", _parse_outcome(m0))
            else:
                print("  获取失败")

    print("\n=== 6. 按时间范围过滤后的事件 (用于 fetch_results_for_asset) ===")
    events_in_range = [
        e for e in events_search
        if _event_end_ts(e) is not None
        and t_min - timedelta(minutes=1) <= _event_end_ts(e) <= t_max + timedelta(minutes=1)
    ]
    print(f"  在 [{t_min - timedelta(minutes=1)}, {t_max + timedelta(minutes=1)}] 内的事件数: {len(events_in_range)}")
    if not events_in_range:
        print("  --> 没有事件落在 5 个时段范围内，所以全部匹配不到，结果为 None")
        print("  尝试 list_events 拉取该时间段的已关闭事件...")
        events_list = list_events(
            end_date_min=t_min - timedelta(minutes=16),
            end_date_max=t_max + timedelta(minutes=2),
            closed=True,
            limit=100,
        )
        print(f"  list_events(closed=True) 返回: {len(events_list)} 条")
        btc_list = [e for e in events_list if ("btc" in (e.get("title") or "").lower() or "btc" in (e.get("slug") or "").lower())]
        print(f"  其中标题/slug 含 btc 的: {len(btc_list)} 条")
        if btc_list:
            e0 = btc_list[0]
            print("  第一条 endDate:", e0.get("endDate"), "slug:", e0.get("slug"))
            print("  有 markets:", bool(e0.get("markets")))
            if e0.get("markets"):
                m0 = e0["markets"][0]
                print("  第一个 market outcomes:", repr(m0.get("outcomes")), "outcomePrices:", repr(m0.get("outcomePrices")))
                print("  _parse_outcome(m0):", _parse_outcome(m0))

if __name__ == "__main__":
    main()
