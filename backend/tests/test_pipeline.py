"""cc10014 跨模块数据流行为测试。"""
import unittest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.pipeline import (
    sync_monitor_on_batch_complete,
    audit_trigger_error,
    run_dedup_and_prepare_export,
    sync_cursor_to_batch,
    archive_and_trace_lineage,
    rate_guard_circuit_breaker,
)
from app.store import store


class TestBatchMonitorLink(unittest.TestCase):
    """批次完成→监控联动"""

    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_batch_complete_triggers_monitor(self):
        batches = store.rows("batch_registry")
        batch = {
            "id": 99,
            "批次编号": "B-TEST-01",
            "绑定任务": "TASK-A",
            "采集时间": "2026-01-01",
            "记录数": "100",
            "成功数": "95",
            "失败数": "5",
            "校验状态": "已通过",
            "status": "已完成",
        }
        batches.append(batch)
        result = sync_monitor_on_batch_complete(batch)
        self.assertTrue(result["ok"])
        monitors = store.rows("collection_monitor")
        self.assertTrue(any(m.get("绑定任务") == "TASK-A" for m in monitors))

    def test_batch_no_task_returns_error(self):
        batch = {"id": 1, "批次编号": "B-NOTASK", "绑定任务": "", "status": "已完成"}
        result = sync_monitor_on_batch_complete(batch)
        self.assertFalse(result["ok"])


class TestAuditToError(unittest.TestCase):
    """质量审计→异常处理"""

    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_low_success_rate_creates_errors(self):
        audits = store.rows("quality_audit")
        audit = {
            "id": 1,
            "规则名称": "成功率审计",
            "绑定任务": "TASK-B",
            "校验维度": "成功率",
            "阈值条件": "95",
            "status": "已启用",
        }
        audits.append(audit)
        batches = store.rows("batch_registry")
        batch = {
            "id": 100,
            "批次编号": "B-TEST-02",
            "绑定任务": "TASK-B",
            "采集时间": "2026-01-01",
            "记录数": "100",
            "成功数": "50",
            "失败数": "50",
            "校验状态": "",
            "status": "已完成",
        }
        batches.append(batch)
        errors = audit_trigger_error(audit)
        self.assertTrue(len(errors) > 0, f"Expected at least 1 error, got {len(errors)}")
        self.assertEqual(errors[0]["status"], "未处置")


class TestDedupExport(unittest.TestCase):
    """去重引擎→结果导出消费"""

    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_dedup_produces_data(self):
        batches = store.rows("batch_registry")
        batch = {
            "id": 101,
            "批次编号": "B-DEDUP-01",
            "绑定任务": "TASK-C",
            "采集时间": "2026-01-01",
            "记录数": "10",
            "成功数": "10",
            "失败数": "0",
            "校验状态": "",
            "status": "已完成",
        }
        batches.append(batch)
        dedups = store.rows("dedup_engine")
        dedup = {
            "id": 1,
            "策略名称": "test_dedup",
            "唯一键组合": "batch_id",
            "时间窗口": "24",
            "status": "已生效",
        }
        dedups.append(dedup)
        result = run_dedup_and_prepare_export(dedup)
        self.assertIn("total_before", result)
        self.assertIn("total_after", result)
        self.assertIn("checksum", result)


class TestCursorSync(unittest.TestCase):
    """增量游标→批次水位"""

    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_cursor_updates_batch_watermark(self):
        cursors = store.rows("incremental_tracker")
        cursor = {
            "id": 1,
            "游标名称": "C1",
            "绑定任务": "TASK-D",
            "增量字段": "updated_at",
            "上次水位": "2026-01-01",
            "当前水位": "2026-01-15",
            "增量方式": "时间戳",
            "偏移量": "0",
            "status": "正常",
        }
        cursors.append(cursor)
        batches = store.rows("batch_registry")
        batch = {
            "id": 102,
            "批次编号": "B-CURSOR-01",
            "绑定任务": "TASK-D",
            "采集时间": "",
            "记录数": "0",
            "成功数": "0",
            "失败数": "0",
            "校验状态": "",
            "status": "进行中",
        }
        batches.append(batch)
        result = sync_cursor_to_batch(cursor)
        self.assertTrue(result["ok"])
        self.assertIn("B-CURSOR-01", str(result["affected_batches"]))


class TestArchiveLineage(unittest.TestCase):
    """归档存储→血缘追溯"""

    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_archive_creates_lineage(self):
        archive_entry = {
            "id": 1,
            "归档编号": "ARCH-001",
            "数据来源": "batch_registry",
            "归档时间": "2026-01-01",
            "存储路径": "archive/2026/q1",
            "压缩算法": "gzip",
            "保留天数": "90",
            "校验和": "abc123",
            "status": "已完成",
        }
        result = archive_and_trace_lineage(archive_entry)
        self.assertTrue(result["ok"])
        lineages = store.rows("lineage_graph")
        self.assertTrue(any("LN-1" in str(l.get("关系ID", "")) for l in lineages))


class TestRateGuardCircuit(unittest.TestCase):
    """限速守护→熔断联动"""

    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_healthy_monitor_no_circuit_break(self):
        monitors = store.rows("collection_monitor")
        monitor = {
            "id": 1,
            "指标名称": "TASK-E-监控",
            "绑定任务": "TASK-E",
            "采集周期": "小时",
            "成功率": "95%",
            "健康评分": "95",
            "status": "正常",
        }
        monitors.append(monitor)
        rate_rules = store.rows("rate_guard")
        rule = {
            "id": 1,
            "规则名称": "RL-TEST",
            "绑定任务": "TASK-E",
            "每秒上限": "100",
            "熔断阈值": "60",
            "status": "已生效",
        }
        rate_rules.append(rule)
        result = rate_guard_circuit_breaker(rule)
        self.assertEqual(result["action"], "无需操作")

    def test_unhealthy_monitor_triggers_breaker(self):
        monitors = store.rows("collection_monitor")
        monitor = {
            "id": 2,
            "指标名称": "TASK-F-监控",
            "绑定任务": "TASK-F",
            "采集周期": "小时",
            "成功率": "30%",
            "健康评分": "30",
            "status": "异常",
        }
        monitors.append(monitor)
        rate_rules = store.rows("rate_guard")
        rule = {
            "id": 2,
            "规则名称": "RL-TEST2",
            "绑定任务": "TASK-F",
            "每秒上限": "100",
            "熔断阈值": "60",
            "status": "已生效",
        }
        rate_rules.append(rule)
        result = rate_guard_circuit_breaker(rule)
        self.assertEqual(result["action"], "熔断触发")
        self.assertEqual(rule["status"], "已熔断")


if __name__ == "__main__":
    unittest.main()