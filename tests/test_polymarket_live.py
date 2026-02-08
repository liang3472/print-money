"""
真实 API 集成测试：调用 Polymarket Gamma API，不 mock。
需要网络；若 API 无数据或超时，部分断言可能为宽松（如结果为 None）。
"""

import unittest
from datetime import datetime

from dateutil import tz

from src.polymarket import (
    search_events,
    list_events,
    fetch_results_for_asset,
    _event_end_ts,
    _parse_outcome,
)
from src.scanner import get_period_end_times


class TestSearchEventsLive(unittest.TestCase):
    """GET /public-search 真实调用。"""

    def test_search_btc_15_returns_list(self):
        events = search_events("BTC 15", limit=20)
        self.assertIsInstance(events, list)
        # 可能有 0 条或多条
        for e in events[:5]:
            self.assertIn("id", e)
            self.assertTrue("endDate" in e or "endDateIso" in e or "title" in e)

    def test_search_eth_15_returns_list(self):
        events = search_events("ETH 15", limit=20)
        self.assertIsInstance(events, list)

    def test_search_sol_15_returns_list(self):
        events = search_events("SOL 15", limit=20)
        self.assertIsInstance(events, list)


class TestListEventsLive(unittest.TestCase):
    """GET /events 真实调用（带时间范围）。"""

    def test_list_events_with_date_range_returns_list(self):
        zone = tz.UTC
        now = datetime.now(zone)
        from datetime import timedelta
        end_min = now - timedelta(hours=2)
        end_max = now + timedelta(minutes=30)
        events = list_events(end_date_min=end_min, end_date_max=end_max, closed=None, limit=50)
        self.assertIsInstance(events, list)


def _format_period_local(end_ts) -> str:
    """将时段结束时间转为本地时间显示。"""
    if not hasattr(end_ts, "astimezone"):
        return str(end_ts)
    local_tz = tz.tzlocal()
    local_ts = end_ts.astimezone(local_tz)
    return local_ts.strftime("%Y-%m-%d %H:%M") + " (本地)"


class TestFetchResultsForAssetLive(unittest.TestCase):
    """fetch_results_for_asset 真实 API：用当前时间算 5 个时段并拉取结果。"""

    def test_fetch_btc_returns_five_slots(self):
        zone = tz.UTC
        now = datetime.now(zone)
        period_ends = get_period_end_times(now, periods=5, tz_name="UTC")
        self.assertEqual(len(period_ends), 5)
        results, slugs, estimated = fetch_results_for_asset("btc", period_ends, search_first=True)
        self.assertEqual(len(results), 5, "应返回 5 个时段的结果")
        self.assertEqual(len(slugs), 5, "应返回 5 个时段的 slug")
        self.assertEqual(len(estimated), 5)
        print("\n--- BTC 时段及结果 ---")
        for i, (end_ts, r) in enumerate(zip(period_ends, results)):
            label = _format_period_local(end_ts)
            print(f"  时段 {i + 1}: {label} -> 结果: {r}")
        for i, r in enumerate(results):
            self.assertIn(r, (None, "UP", "DOWN"), f"第 {i} 个结果应为 None/UP/DOWN，得到 {r!r}")

    def test_fetch_eth_returns_five_slots(self):
        zone = tz.UTC
        now = datetime.now(zone)
        period_ends = get_period_end_times(now, periods=5, tz_name="UTC")
        results, slugs, estimated = fetch_results_for_asset("eth", period_ends, search_first=True)
        self.assertEqual(len(results), 5)
        self.assertEqual(len(slugs), 5)
        self.assertEqual(len(estimated), 5)
        print("\n--- ETH 时段及结果 ---")
        for i, (end_ts, r) in enumerate(zip(period_ends, results)):
            label = _format_period_local(end_ts)
            print(f"  时段 {i + 1}: {label} -> 结果: {r}")
        for r in results:
            self.assertIn(r, (None, "UP", "DOWN"))

    def test_fetch_sol_returns_five_slots(self):
        zone = tz.UTC
        now = datetime.now(zone)
        period_ends = get_period_end_times(now, periods=5, tz_name="UTC")
        results, slugs, estimated = fetch_results_for_asset("sol", period_ends, search_first=True)
        self.assertEqual(len(results), 5)
        self.assertEqual(len(slugs), 5)
        self.assertEqual(len(estimated), 5)
        print("\n--- SOL 时段及结果 ---")
        for i, (end_ts, r) in enumerate(zip(period_ends, results)):
            label = _format_period_local(end_ts)
            print(f"  时段 {i + 1}: {label} -> 结果: {r}")
        for r in results:
            self.assertIn(r, (None, "UP", "DOWN"))


if __name__ == "__main__":
    unittest.main()
