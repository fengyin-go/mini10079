"""相近申请领域服务：确认或排除分类器给出的参照申请，确认结果回写到预测依据。

相似度太低的参照不足以作为判断依据；参照申请必须真实存在（内置样本除外），
且不能是本申请案自己。已经落定的预测不能再作废它的相近申请，否则依据会悬空。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, as_optional_float, reject, text_of
from app.store import store

MIN_SIMILARITY = 0.05
BUILTIN_REFERENCE = "内置样本"


class SimilarService(BaseModuleService):
    MODULE = "similar"
    ENTITY = "相近申请"
    LIST_FIELDS = ["相近编号", "申请编号", "参照申请", "相似度", "计算人", "备注"]
    DETAIL_FIELDS = ["命中领域", "排序位次"]
    REQUIRED_FIELDS = ["相近编号", "申请编号", "参照申请"]
    STATUS_ORDER = ["待确认", "已确认", "已排除", "已作废"]
    ACTION_RULES = {"确认相近": "已确认", "排除相近": "已排除", "作废记录": "已作废"}
    TRANSITIONS = {
        "确认相近": ["待确认"],
        "排除相近": ["待确认", "已确认"],
        "作废记录": ["已确认", "已排除"],
    }
    NEGATIVE_ACTIONS = ["排除相近", "作废记录"]
    CLOSED_STATUSES = ["已排除", "已作废"]
    LINKS = [
        {"label": "相近申请所属的申请案", "module": "case", "field": "申请编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("case", "申请编号", values.get("申请编号")) is None:
            errors.append(f"申请编号 {values.get('申请编号')} 不存在")
        score = as_optional_float(values.get("相似度"))
        if score is None or score < 0:
            errors.append("相似度必须是不小于 0 的数值")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        reference = text_of(entry, "参照申请")
        case_no = text_of(entry, "申请编号")
        if action == "确认相近":
            score = as_optional_float(entry.get("相似度"))
            if score is None or score < MIN_SIMILARITY:
                reject(f"相似度低于 {MIN_SIMILARITY} 的参照不足以作为判断依据")
            if reference != BUILTIN_REFERENCE:
                if reference == case_no:
                    reject("参照申请不能是本申请案自己")
                if store.find_by("case", "申请编号", reference) is None:
                    reject(f"参照申请 {reference} 不存在")
            return
        if action == "排除相近":
            if len(text_of(entry, "备注")) < 4:
                reject("排除相近要写明理由")
            return
        if action == "作废记录":
            settled = [row for row in store.rows("predict")
                       if row.get("申请编号") == case_no
                       and row.get("status") in {"已采纳", "已改判"}]
            if settled:
                reject("这条申请案的预测已经落定，作废相近申请会让依据悬空")

    def after(self, entry, action, operator, snapshot):
        if action != "确认相近":
            return
        prediction = next(
            (row for row in store.rows("predict")
             if row.get("申请编号") == entry.get("申请编号")
             and row.get("status") != "已撤回"),
            None,
        )
        if prediction is None:
            return
        note = text_of(prediction, "备注")
        evidence = f"相近依据 {text_of(entry, '相近编号')}（参照 {text_of(entry, '参照申请')}）"
        prediction["备注"] = f"{note}；{evidence}" if note else evidence
        prediction["version"] = int(prediction.get("version", 1)) + 1
