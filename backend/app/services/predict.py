"""预测记录领域服务：采纳、改判和撤回都会回写置信度、复核单、标注样本和申请案。

采纳要求这条预测名下没有待处理的复核单，且预测领域仍在启用中的领域目录里；
改判要在备注里写明「改判为 某领域」，改判结果会写成一条待标注样本回流到语料；
撤回会把这条预测名下的相近申请一并作废，避免留下悬空的判断依据。
"""

from __future__ import annotations

import re

from app.services.base import BaseModuleService, as_optional_float, reject, text_of, today
from app.store import store

CORRECT_RE = re.compile(r"改判为\s*([^\s；;，,。]+)")


def parse_corrected_domain(note: str) -> str:
    match = CORRECT_RE.search(str(note or ""))
    return match.group(1) if match else ""


def enabled_domain(name: str):
    return next(
        (row for row in store.rows("domain")
         if row.get("领域名称") == name and row.get("status") == "已启用"),
        None,
    )


class PredictService(BaseModuleService):
    MODULE = "predict"
    ENTITY = "预测记录"
    LIST_FIELDS = ["预测编号", "申请编号", "模型编号", "预测领域", "置信度", "备注"]
    DETAIL_FIELDS = ["落定领域", "预测时间", "复核轮次"]
    REQUIRED_FIELDS = ["预测编号", "申请编号"]
    STATUS_ORDER = ["待确认", "已采纳", "已改判", "已撤回"]
    ACTION_RULES = {"采纳预测": "已采纳", "改判预测": "已改判", "撤回预测": "已撤回"}
    TRANSITIONS = {
        "采纳预测": ["待确认"],
        "改判预测": ["待确认", "已采纳"],
        "撤回预测": ["待确认", "已采纳", "已改判"],
    }
    NEGATIVE_ACTIONS = ["撤回预测"]
    CLOSED_STATUSES = ["已撤回"]
    LINKS = [
        {"label": "预测所属的申请案", "module": "case", "field": "申请编号"},
        {"label": "这条预测的相近申请", "module": "similar", "field": "申请编号"},
        {"label": "这条预测的复核单", "module": "review", "field": "预测编号"},
        {"label": "这条预测的置信度记录", "module": "confidence", "field": "预测编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("case", "申请编号", values.get("申请编号")) is None:
            errors.append(f"申请编号 {values.get('申请编号')} 不存在")
        model_no = str(values.get("模型编号") or "").strip()
        if model_no and store.find_by("model", "模型编号", model_no) is None:
            errors.append(f"模型编号 {model_no} 不在模型版本里")
        score = values.get("置信度")
        if score not in (None, "") and as_optional_float(score) is None:
            errors.append("置信度必须写成数值")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        from app.services.review import open_review_of

        predict_no = text_of(entry, "预测编号")
        if action == "采纳预测":
            if open_review_of(predict_no) is not None:
                reject("这条预测还有待处理的复核单，不能直接采纳")
            if not text_of(entry, "预测领域"):
                reject("分类器没有给出领域，无法采纳")
            if enabled_domain(entry.get("预测领域")) is None:
                reject("预测领域已不在启用中的领域目录里，不能采纳")
            entry["落定领域"] = text_of(entry, "预测领域")
            entry["预测时间"] = entry.get("预测时间") or today()
            return
        if action == "改判预测":
            corrected = parse_corrected_domain(entry.get("备注"))
            if not corrected:
                reject("备注里要写明改判为哪个领域，例如「改判为 机械结构」")
            if corrected == text_of(entry, "预测领域"):
                reject("改判目标与原预测领域相同，直接采纳即可")
            if enabled_domain(corrected) is None:
                reject(f"改判目标 {corrected} 不在启用中的领域目录里")
            entry["落定领域"] = corrected
            return
        if action == "撤回预测":
            if len(text_of(entry, "备注")) < 6:
                reject("撤回要写明原因，至少 6 个字")

    def after(self, entry, action, operator, snapshot):
        from app.services.confidence import settle_confidence
        from app.services.labelsample import append_sample

        predict_no = text_of(entry, "预测编号")
        case = store.find_by("case", "申请编号", entry.get("申请编号"))
        if action == "采纳预测":
            settle_confidence(predict_no, "已判定")
            if case is not None and case.get("status") == "待复核":
                case["status"] = "已分拣"
                case["version"] = int(case.get("version", 1)) + 1
        elif action == "改判预测":
            corrected = parse_corrected_domain(entry.get("备注"))
            settle_confidence(predict_no, "已判定")
            sheet = next(
                (row for row in store.rows("review")
                 if row.get("预测编号") == predict_no
                 and row.get("status") in {"待复核", "需补正"}),
                None,
            )
            if sheet is not None:
                sheet["status"] = "已关闭"
                sheet["pending"] = False
                sheet["复核结论"] = corrected
                sheet["复核时间"] = today()
                sheet["关闭时间"] = today()
                sheet["version"] = int(sheet.get("version", 1)) + 1
            append_sample(text_of(entry, "申请编号"), corrected, operator,
                          f"由预测 {predict_no} 改判回流")
            if case is not None and case.get("status") == "待复核":
                case["status"] = "已分拣"
                case["version"] = int(case.get("version", 1)) + 1
        elif action == "撤回预测":
            settle_confidence(predict_no, "已丢弃")
            for row in store.rows("similar"):
                if row.get("申请编号") != entry.get("申请编号"):
                    continue
                if row.get("status") in {"待确认", "已确认"}:
                    row["status"] = "已作废"
                    row["pending"] = False
                    row["abnormal"] = True
                    row["version"] = int(row.get("version", 1)) + 1
