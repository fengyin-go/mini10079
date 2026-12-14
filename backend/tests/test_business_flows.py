"""分拣台业务流测试：每条用例都从真实示例数据出发，走完整条链路再核对落库结果。"""

from __future__ import annotations

import os
import tempfile
import unittest

_TMP = tempfile.mkdtemp(prefix="patent-triage-tests-")
os.environ["WORKBENCH_DB"] = os.path.join(_TMP, "workbench.sqlite3")

from app.services import service_for  # noqa: E402
from app.store import ConflictError, store  # noqa: E402
from app.triage_feature import active_threshold, build_corpus, classify, run_triage  # noqa: E402


class FlowCase(unittest.TestCase):
    def setUp(self):
        store.reset()

    def act(self, module, entry_id, action, **kwargs):
        return service_for(module).run_action(entry_id, action, **kwargs)

    def create(self, module, values, **kwargs):
        return service_for(module).create_entry(values, **kwargs)

    def find(self, module, field, value):
        return store.find_by(module, field, value)

    def patch(self, module, field, value, **updates):
        """在一次写事务里改一条示例记录的字段，模拟业务上已经落库的改动。"""
        with store.transaction():
            row = store.find_by(module, field, value)
            row.update(updates)
        return row


class TriageChain(FlowCase):
    def test_submit_triage_writes_prediction_similar_and_confidence(self):
        case = self.find("case", "申请编号", "CASE-0001")
        entry, message = self.act("case", case["id"], "提交分拣", operator="周敏")
        self.assertIsNotNone(entry, message)
        prediction = self.find("predict", "申请编号", "CASE-0001")
        self.assertIsNotNone(prediction)
        self.assertEqual(prediction["预测领域"], "机械结构")
        self.assertEqual(prediction["status"], "待确认")
        self.assertEqual(prediction["模型编号"], "MODE-0003")
        similar = store.where("similar", 申请编号="CASE-0001")
        self.assertTrue(similar)
        self.assertEqual(similar[0]["排序位次"], 1)
        confidence = self.find("confidence", "预测编号", prediction["预测编号"])
        self.assertEqual(confidence["status"], "待判定")
        self.assertEqual(confidence["是否转人工"], "否")
        self.assertIsNone(self.find("review", "预测编号", prediction["预测编号"]))
        self.assertEqual(entry["status"], "已分拣")

    def test_low_confidence_opens_review_and_moves_case(self):
        entry, message = self.create(
            "case",
            {"申请编号": "CASE-0009", "发明名称": "一种复合式处理装置",
             "申请人": "杭州通用设备有限公司", "申请日": "2026-06-20",
             "代理人": "周敏", "备注": "该装置兼具多种功能，具体结构与工艺待补充"},
            operator="周敏",
        )
        self.assertIsNotNone(entry, message)
        case, message = self.act("case", entry["id"], "提交分拣", operator="周敏")
        self.assertIsNotNone(case, message)
        prediction = self.find("predict", "申请编号", "CASE-0009")
        self.assertEqual(prediction["预测领域"], "")
        sheet = self.find("review", "预测编号", prediction["预测编号"])
        self.assertIsNotNone(sheet)
        self.assertEqual(sheet["status"], "待复核")
        confidence = self.find("confidence", "预测编号", prediction["预测编号"])
        self.assertEqual(confidence["status"], "超阈值")
        self.assertEqual(case["status"], "待复核")

    def test_replay_does_not_duplicate_prediction(self):
        case = self.find("case", "申请编号", "CASE-0001")
        self.act("case", case["id"], "提交分拣")
        before = len(store.rows("predict"))
        with store.transaction():
            result = run_triage("CASE-0001", "周敏")
        self.assertTrue(result["replayed"])
        self.assertEqual(len(store.rows("predict")), before)

    def test_review_confirms_prediction_and_reflows_sample(self):
        sheet = self.patch("review", "复核单号", "REVI-0001",
                           复核结论="材料化工", 备注="涂布浆料属于材料化工领域")
        entry, message = self.act("review", sheet["id"], "提交复核", operator="王雪")
        self.assertIsNotNone(entry, message)
        prediction = self.find("predict", "预测编号", "PRED-0003")
        self.assertEqual(prediction["status"], "已改判")
        self.assertEqual(prediction["落定领域"], "材料化工")
        self.assertEqual(self.find("confidence", "预测编号", prediction["预测编号"])["status"], "已判定")
        self.assertEqual(self.find("case", "申请编号", "CASE-0003")["status"], "已分拣")
        sample = store.where("labelsample", 申请编号="CASE-0003")
        self.assertTrue(sample)
        self.assertEqual(sample[-1]["标注领域"], "材料化工")

    def test_review_with_wrong_conclusion_is_rejected(self):
        record = self.patch("confidence", "记录编号", "CONF-0001", 置信度值=0.12)
        self.act("confidence", record["id"], "标记超阈值")
        sheet = next(
            row for row in store.rows("review")
            if row["预测编号"] == "PRED-0001" and row["status"] == "待复核"
        )
        sheet = self.patch("review", "复核单号", sheet["复核单号"],
                           复核结论="机械结构", 备注="看起来像机械结构，但预测给的是通信算法")
        with self.assertRaises(ConflictError):
            self.act("review", sheet["id"], "提交复核")

    def test_correction_reflows_sample_and_closes_review(self):
        prediction = self.find("predict", "预测编号", "PRED-0001")
        entry, message = self.act(
            "predict", prediction["id"], "改判预测", values={"备注": "改判为 电气控制"})
        self.assertIsNotNone(entry, message)
        self.assertEqual(entry["落定领域"], "电气控制")
        self.assertEqual(self.find("review", "复核单号", "REVI-0003")["status"], "已关闭")
        sample = store.where("labelsample", 申请编号="CASE-0002")
        self.assertTrue(sample)
        self.assertEqual(sample[-1]["标注领域"], "电气控制")

    def test_reviewed_sample_enters_corpus_and_training_count(self):
        sample = self.find("labelsample", "样本编号", "LABE-0002")
        before = int(self.find("model", "模型编号", "MODE-0001")["训练样本数"])
        entry, message = self.act("labelsample", sample["id"], "完成复核", operator="王雪")
        self.assertIsNotNone(entry, message)
        self.assertEqual(entry["status"], "已复核")
        self.assertEqual(int(self.find("model", "模型编号", "MODE-0001")["训练样本数"]), before + 1)
        corpus = dict((text, label) for label, text in build_corpus())
        self.assertTrue(any("涂布" in text for text in corpus))

    def test_second_label_for_same_case_is_rejected(self):
        entry, message = self.create(
            "labelsample",
            {"样本编号": "LABE-0009", "申请编号": "CASE-0004", "标注领域": "机械结构",
             "标注人": "周敏", "标注时间": "2026-06-10", "备注": ""},
        )
        self.assertIsNotNone(entry, message)
        with self.assertRaises(ConflictError):
            self.act("labelsample", entry["id"], "提交标注")


class Guards(FlowCase):
    def test_prior_art_must_be_published_before_filing(self):
        prior = self.patch("prior", "现有编号", "PRIO-0002", 公开日="2026-08-01")
        with self.assertRaises(ConflictError):
            self.act("prior", prior["id"], "引用文献")

    def test_citing_prior_creates_advice(self):
        prior = self.find("prior", "现有编号", "PRIO-0002")
        entry, message = self.act("prior", prior["id"], "引用文献", operator="王雪")
        self.assertIsNotNone(entry, message)
        advice = [row for row in store.rows("advice") if "PRIO-0002" in row["生成依据"]]
        self.assertTrue(advice)
        self.assertEqual(advice[0]["status"], "待确认")

    def test_claim_review_requires_search_finished(self):
        claim = self.find("claim", "要求编号", "CLAI-0002")
        self.patch("prior", "现有编号", "PRIO-0002", status="待检索")
        with self.assertRaises(ConflictError):
            self.act("claim", claim["id"], "完成审阅")

    def test_archive_requires_settled_prediction(self):
        case = self.find("case", "申请编号", "CASE-0003")
        with self.assertRaises(ConflictError):
            self.act("case", case["id"], "归档申请")

    def test_domain_merge_migrates_references(self):
        knowledge, message = self.create(
            "knowledge",
            {"知识编号": "KNOW-0009", "领域编号": "DOMA-0007",
             "条目内容": "光学类申请要写清光路与元件参数关系", "维护人": "陈默",
             "更新时间": "2026-06-10", "备注": ""},
        )
        self.assertIsNotNone(knowledge, message)
        domain = self.find("domain", "领域编号", "DOMA-0007")
        entry, message = self.act("domain", domain["id"], "合并领域",
                                  values={"备注": "并入 DOMA-0006"})
        self.assertIsNotNone(entry, message)
        self.assertEqual(entry["status"], "已合并")
        self.assertEqual(entry["迁移条数"], 1)
        self.assertEqual(self.find("knowledge", "知识编号", "KNOW-0009")["领域编号"], "DOMA-0006")

    def test_model_online_requires_published_evaluation(self):
        model = self.find("model", "模型编号", "MODE-0002")
        with self.assertRaises(ConflictError):
            self.act("model", model["id"], "上线模型")

    def test_evalbatch_publish_requires_accuracy(self):
        batch = self.patch("evalbatch", "评估编号", "EVAL-0001", 评估样本数=0)
        with self.assertRaises(ConflictError):
            self.act("evalbatch", batch["id"], "完成评估")
        batch = self.patch("evalbatch", "评估编号", "EVAL-0001", 评估样本数=120, 准确率=0.6)
        self.act("evalbatch", batch["id"], "完成评估")
        with self.assertRaises(ConflictError):
            self.act("evalbatch", batch["id"], "发布结果")

    def test_withdraw_result_blocked_when_model_online(self):
        batch = self.find("evalbatch", "评估编号", "EVAL-0003")
        with self.assertRaises(ConflictError):
            self.act("evalbatch", batch["id"], "撤回结果")

    def test_mark_over_threshold_creates_review(self):
        record = self.patch("confidence", "记录编号", "CONF-0001", 置信度值=0.12)
        entry, message = self.act("confidence", record["id"], "标记超阈值")
        self.assertIsNotNone(entry, message)
        sheets = [row for row in store.rows("review")
                  if row["预测编号"] == "PRED-0001" and row["status"] == "待复核"]
        self.assertTrue(sheets)

    def test_handover_transfers_pending_deadlines(self):
        handover = self.find("handover", "交接单号", "HAND-0002")
        self.patch("deadline", "提醒编号", "DEAD-0003", 责任人="李航", status="待处理")
        entry, message = self.act("handover", handover["id"], "确认签收", operator="陈默")
        self.assertIsNotNone(entry, message)
        self.assertEqual(self.find("deadline", "提醒编号", "DEAD-0003")["责任人"], "陈默")
        self.assertEqual(entry["转移条数"], 1)

    def test_metric_computes_period_totals(self):
        metric = self.find("metric", "指标编号", "METR-0001")
        entry, message = self.act("metric", metric["id"], "完成统计")
        self.assertIsNotNone(entry, message)
        self.assertEqual(int(entry["分拣总量"]), 2)
        self.assertEqual(entry["复核比例"], 1.0)


class Consistency(FlowCase):
    def test_repeated_request_key_returns_original_receipt(self):
        case = self.find("case", "申请编号", "CASE-0001")
        first, _ = self.act("case", case["id"], "提交分拣", request_key="REQ-1")
        second, message = self.act("case", case["id"], "提交分拣", request_key="REQ-1")
        self.assertEqual(first["version"], second["version"])
        self.assertIn("原回执", message)
        self.assertEqual(len(store.where("predict", 申请编号="CASE-0001")), 1)

    def test_stale_version_is_rejected(self):
        case = self.find("case", "申请编号", "CASE-0001")
        self.act("case", case["id"], "提交分拣")
        entry, message = self.act("case", case["id"], "转入复核", expected_version=1)
        self.assertIsNone(entry)
        self.assertIn("刷新", message)

    def test_conflict_rolls_back_cross_module_writes(self):
        case = self.find("case", "申请编号", "CASE-0002")
        before = len(store.rows("predict"))
        with self.assertRaises(ConflictError):
            self.act("case", case["id"], "归档申请")
        self.assertEqual(len(store.rows("predict")), before)
        self.assertEqual(self.find("case", "申请编号", "CASE-0002")["status"], "已分拣")


class Classifier(FlowCase):
    def test_classify_returns_domain_for_clear_text(self):
        label, score, sample = classify(
            "一种用于轴承装配的自动压装装置，伺服压机与力位移传感器闭环控制压装力",
            build_corpus(),
        )
        self.assertEqual(label, "机械结构")
        self.assertGreaterEqual(score, active_threshold())
        self.assertTrue(sample)

    def test_classify_abstains_for_unknown_text(self):
        label, score, _ = classify("一种复合式处理装置 该装置兼具多种功能", build_corpus())
        self.assertIsNone(label)
        self.assertLess(score, active_threshold())

    def test_threshold_comes_from_enabled_rule(self):
        self.assertEqual(active_threshold(), 0.22)
        rule = self.find("fallback", "规则编号", "FALL-0001")
        self.act("fallback", rule["id"], "启用规则")
        self.assertEqual(active_threshold(), 0.30)


if __name__ == "__main__":
    unittest.main()
