"""转换流水线 → 结果导出「关系清单」跨模块行为测试。

覆盖本次故障修复的核心契约：
- 取图/导出链路的图构建与依赖解析；
- 关系清单写入结果导出台账、两处编号状态一致；
- 中断重试按幂等键只记一笔；
- 冻结范围不随后续补登记变化；
- 受理中清单在图恢复后冻结时，已生效补登记步骤连同完整依赖纳入；
- 工作台记录范围与下载 CSV 内容一致。
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.seed import SEED_ROWS
from app.services.relationship_export import (
    STATUS_FROZEN,
    STATUS_ACCEPTED,
    relationship_service,
)
from app.services.transform_pipeline import TransformPipelineService, build_graph
from app.store import store


def reset_store() -> None:
    store._tables.clear()
    store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})


class TestGraphDependency(unittest.TestCase):
    def setUp(self) -> None:
        reset_store()

    def test_seed_graph_has_three_named_nodes_and_chain_edges(self) -> None:
        graph = TransformPipelineService().get_graph()
        self.assertEqual([n["id"] for n in graph["nodes"]], [1, 2, 3])
        # 节点名称必须是步骤名称，而不是状态字段（旧实现误取 keys()[1]）。
        self.assertEqual(graph["nodes"][0]["name"], "转换流水线样例1")
        self.assertEqual([(e["from"], e["to"]) for e in graph["edges"]], [(1, 2), (2, 3)])

    def test_new_step_auto_links_dependency_on_previous(self) -> None:
        svc = TransformPipelineService()
        entry, missing = svc.create_entry({
            "步骤序号": "STEP-4", "步骤名称": "第四个转换步骤", "输入字段": "a",
        })
        self.assertFalse(missing)
        graph = build_graph(store.rows("transform_pipeline"))
        self.assertIn((3, 4), [(e["from"], e["to"]) for e in graph["edges"]])

    def test_explicit_dependency_by_id_and_name(self) -> None:
        rows = store.rows("transform_pipeline")
        rows.append({"id": 4, "status": "已生效", "步骤序号": "S4",
                     "步骤名称": "补登记步骤", "依赖步骤": "3"})
        rows.append({"id": 5, "status": "草稿", "步骤序号": "S5",
                     "步骤名称": "再后一步", "依赖步骤": "转换流水线样例2"})
        graph = build_graph(rows)
        keys = {(e["from"], e["to"]) for e in graph["edges"]}
        self.assertIn((3, 4), keys)   # 显式 id 依赖，与链边去重
        self.assertIn((2, 5), keys)   # 按步骤名称解析
        # 样例自带的自引用垃圾数据不得产生自环。
        self.assertFalse(any(e["from"] == e["to"] for e in graph["edges"]))


class TestRelationshipListLedger(unittest.TestCase):
    def setUp(self) -> None:
        reset_store()
        # 清掉可能残留的关系清单台账。
        store._tables.pop("relationship_list", None)

    def test_freeze_issue_records_three_steps_and_csv(self) -> None:
        record, created = relationship_service.issue(idempotency_key="k-1")
        self.assertTrue(created)
        self.assertEqual(record["清单编号"], "REL-0001")
        self.assertEqual(record["status"], STATUS_FROZEN)
        self.assertEqual(record["node_count"], 3)
        self.assertEqual(record["edge_count"], 2)
        self.assertEqual(record["node_ids"], [1, 2, 3])

        got, csv_text = relationship_service.csv_for("REL-0001")
        self.assertEqual(got["id"], record["id"])
        lines = csv_text.splitlines()
        self.assertEqual(lines[0].lstrip("﻿"), "type,id,name,from,to,label,status")
        self.assertIn("node,1,转换流水线样例1,", csv_text)
        self.assertIn("edge,,,1,2,依赖,", csv_text)
        self.assertIn("edge,,,2,3,依赖,", csv_text)
        # 台账校验和与 CSV 一致，工作台范围即下载内容。
        import hashlib
        self.assertEqual(record["csv_checksum"],
                         hashlib.sha256(csv_text.encode("utf-8")).hexdigest()[:16])

    def test_idempotent_retry_records_once(self) -> None:
        first, created1 = relationship_service.issue(idempotency_key="same-key")
        second, created2 = relationship_service.issue(idempotency_key="same-key")
        self.assertTrue(created1)
        self.assertFalse(created2)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(relationship_service.list_records()), 1)

        # 不带键的两次发起是两笔独立清单。
        relationship_service.issue()
        relationship_service.issue()
        self.assertEqual(len(relationship_service.list_records()), 3)

    def test_frozen_scope_excludes_later_supplement(self) -> None:
        record, _ = relationship_service.issue(idempotency_key="freeze-first")
        self.assertEqual(record["node_count"], 3)

        svc = TransformPipelineService()
        step4, missing = svc.create_entry({
            "步骤序号": "STEP-4", "步骤名称": "第四个转换步骤", "输入字段": "a",
            "依赖步骤": "3",
        })
        self.assertFalse(missing)
        svc.run_action(step4["id"], "测试步骤")
        step4, msg = svc.run_action(step4["id"], "启用步骤")
        self.assertEqual(step4["status"], "已生效", msg)

        # 原编号下载仍是冻结时的三个步骤。
        _, csv_text = relationship_service.csv_for(record["清单编号"])
        self.assertNotIn("第四个转换步骤", csv_text)
        self.assertEqual(record["node_ids"], [1, 2, 3])

        # 下一次导出才采用四个步骤与完整依赖。
        nxt, _ = relationship_service.issue(idempotency_key="freeze-second")
        self.assertEqual(nxt["清单编号"], "REL-0002")
        self.assertEqual(nxt["node_count"], 4)
        self.assertEqual(nxt["edge_count"], 3)
        _, csv2 = relationship_service.csv_for("REL-0002")
        self.assertIn("第四个转换步骤", csv2)
        self.assertIn("edge,,,3,4,依赖,", csv2)

    def test_pending_list_finalizes_after_recovery_with_supplement(self) -> None:
        pending, created = relationship_service.issue(
            idempotency_key="deferred", policy="pending")
        self.assertTrue(created)
        self.assertEqual(pending["status"], STATUS_ACCEPTED)
        self.assertFalse(pending["scope_frozen"])
        with self.assertRaises(Exception):
            relationship_service.csv_for(pending["id"])

        # 中断期间另一个值班员补登记第四步并完成测试、启用、依赖第三步。
        svc = TransformPipelineService()
        step4, _ = svc.create_entry({
            "步骤序号": "STEP-4", "步骤名称": "第四个转换步骤", "输入字段": "a",
            "依赖步骤": "3",
        })
        svc.run_action(step4["id"], "测试步骤")
        svc.run_action(step4["id"], "启用步骤")

        # 图恢复后清单才取得交付资格。
        finalized = relationship_service.finalize(pending["id"])
        self.assertEqual(finalized["status"], STATUS_FROZEN)
        self.assertEqual(finalized["node_count"], 4)
        self.assertEqual(finalized["edge_count"], 3)
        self.assertEqual(finalized["node_ids"], [1, 2, 3, 4])

        _, csv_text = relationship_service.csv_for(finalized["清单编号"])
        self.assertIn("第四个转换步骤", csv_text)
        for edge in ("edge,,,1,2,依赖,", "edge,,,2,3,依赖,", "edge,,,3,4,依赖,"):
            self.assertIn(edge, csv_text)

        # 重复 finalize 不改变快照。
        again = relationship_service.finalize(pending["id"])
        self.assertEqual(again["csv_checksum"], finalized["csv_checksum"])

    def test_workbench_and_pipeline_read_same_ledger(self) -> None:
        record, _ = relationship_service.issue(idempotency_key="shared")
        view = relationship_service.workbench_view(record)
        self.assertNotIn("csv", view)
        self.assertNotIn("snapshot", view)
        self.assertEqual(view["清单编号"], "REL-0001")
        # 两个路由共用单例服务，解析编号一致。
        self.assertIsNotNone(relationship_service.resolve_ref("REL-0001"))
        self.assertIsNotNone(relationship_service.resolve_ref(1))
        self.assertIsNone(relationship_service.resolve_ref(999))


if __name__ == "__main__":
    unittest.main()
