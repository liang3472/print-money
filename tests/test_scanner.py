"""
测试 scanner：时段计算 get_period_end_times、连续判定 max_consecutive_run、尾部连续 tail_consecutive_count。
"""

import unittest
from datetime import datetime

from dateutil import tz

from src.scanner import get_period_end_times, max_consecutive_run, tail_consecutive_count


class TestGetPeriodEndTimes(unittest.TestCase):
    """时段结束时间计算：当前时段往前推 N 个 15 分钟，从旧到新。"""

    def test_five_periods_at_14_17(self):
        # now=14:17 → 当前段结束 14:15，往前 5 个：13:15, 13:30, 13:45, 14:00, 14:15
        zone = tz.UTC
        now = datetime(2026, 2, 7, 14, 17, 0, tzinfo=zone)
        ends = get_period_end_times(now, periods=5, tz_name="UTC")
        self.assertEqual(len(ends), 5)
        self.assertEqual(ends[0].hour, 13)
        self.assertEqual(ends[0].minute, 15)
        self.assertEqual(ends[1].minute, 30)
        self.assertEqual(ends[2].minute, 45)
        self.assertEqual(ends[3].hour, 14)
        self.assertEqual(ends[3].minute, 0)
        self.assertEqual(ends[4].hour, 14)
        self.assertEqual(ends[4].minute, 15)

    def test_five_periods_at_00_02(self):
        # 跨日：00:02 → 当前段结束 00:00，往前 5 个会跨到前一天
        zone = tz.UTC
        now = datetime(2026, 2, 8, 0, 2, 0, tzinfo=zone)
        ends = get_period_end_times(now, periods=5, tz_name="UTC")
        self.assertEqual(len(ends), 5)
        # 00:02 当前段结束 00:00，往前 5 个 = 23:00, 23:15, 23:30, 23:45, 00:00
        self.assertEqual(ends[0].day, 7)
        self.assertEqual(ends[0].hour, 23)
        self.assertEqual(ends[0].minute, 0)
        self.assertEqual(ends[4].day, 8)
        self.assertEqual(ends[4].hour, 0)
        self.assertEqual(ends[4].minute, 0)

    def test_three_periods(self):
        zone = tz.UTC
        # 10:30:00 恰在整点，实现视为「刚结束段」为 10:15，故往前 3 个：09:45, 10:00, 10:15
        now = datetime(2026, 2, 7, 10, 30, 0, tzinfo=zone)
        ends = get_period_end_times(now, periods=3, tz_name="UTC")
        self.assertEqual(len(ends), 3)
        self.assertEqual(ends[0].minute, 45)
        self.assertEqual(ends[0].hour, 9)
        self.assertEqual(ends[1].minute, 0)
        self.assertEqual(ends[2].minute, 15)


class TestMaxConsecutiveRun(unittest.TestCase):
    """最长连续相同非 None 的段。"""

    def test_empty(self):
        self.assertEqual(max_consecutive_run([]), (0, None))

    def test_all_none(self):
        self.assertEqual(max_consecutive_run([None, None]), (0, None))

    def test_single_up(self):
        self.assertEqual(max_consecutive_run(["UP"]), (1, "UP"))

    def test_three_up(self):
        self.assertEqual(max_consecutive_run(["UP", "UP", "UP"]), (3, "UP"))

    def test_three_down(self):
        self.assertEqual(max_consecutive_run(["DOWN", "DOWN", "DOWN"]), (3, "DOWN"))

    def test_mixed_take_longest(self):
        # UP,UP, DOWN, UP,UP,UP → 最长 3 个 UP
        self.assertEqual(
            max_consecutive_run(["UP", "UP", "DOWN", "UP", "UP", "UP"]),
            (3, "UP"),
        )

    def test_none_breaks_run(self):
        self.assertEqual(
            max_consecutive_run(["UP", "UP", None, "UP", "UP"]),
            (2, "UP"),
        )

    def test_five_same_triggers_alert(self):
        self.assertEqual(
            max_consecutive_run(["DOWN", "DOWN", "DOWN", "DOWN", "DOWN"]),
            (5, "DOWN"),
        )


class TestTailConsecutiveCount(unittest.TestCase):
    """从靠近当前时间的尾部往前数，连续相同非 None 的个数（告警用）。"""

    def test_empty(self):
        self.assertEqual(tail_consecutive_count([]), (0, None))

    def test_tail_none(self):
        self.assertEqual(tail_consecutive_count(["UP", "UP", None]), (0, None))

    def test_tail_two_down_not_three_up(self):
        # 时间顺序 [UP, UP, UP, DOWN, DOWN]：最近 2 次是 DOWN，不足 3 次，不告警
        self.assertEqual(
            tail_consecutive_count(["UP", "UP", "UP", "DOWN", "DOWN"]),
            (2, "DOWN"),
        )

    def test_tail_three_up(self):
        self.assertEqual(tail_consecutive_count(["UP", "UP", "UP"]), (3, "UP"))

    def test_tail_three_down(self):
        self.assertEqual(
            tail_consecutive_count(["UP", "DOWN", "DOWN", "DOWN"]),
            (3, "DOWN"),
        )

    def test_tail_one_down(self):
        self.assertEqual(
            tail_consecutive_count(["UP", "UP", "UP", "DOWN"]),
            (1, "DOWN"),
        )

    def test_tail_five_same(self):
        self.assertEqual(
            tail_consecutive_count(["DOWN", "DOWN", "DOWN", "DOWN", "DOWN"]),
            (5, "DOWN"),
        )


if __name__ == "__main__":
    unittest.main()
