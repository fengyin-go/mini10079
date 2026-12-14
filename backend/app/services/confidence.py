"""置信度记录领域服务：按冻结的阈值口径判定通过或转人工，落定要等复核单处理完。

完成判定只把这条记录落定，前提是它指向的预测已经给出领域；标记超阈值要求置信度确实低于
阈值口径，并顺手补一张复核单；丢弃记录会连带把预测撤回，避免留下没有依据的结论。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, as_optional_float, reject, text_of, today
from app.store import store


def settle_confidence(predict_no: str, status: str) -> None:
    """把一条预测名下还在途的置信度记录统一落定。"""
    for row in store.rows("confidence"):
        if row.get("预测编号") != predict_no:
            continue
        if row.get("status") not in {"待判定", "超阈值"}:
            continue
        row["status"] = status
        row["pending"] = status != "已判定"
        row["判定时间"] = today()
        row["version"] = int(row.get("version", 1)) + 1


def prediction_of(entry: dict):
    return store.find_by("predict", "预测编号", entry.get("预测编号"))


class ConfidenceService(BaseModuleService):
    MODULE = "confidence"
    ENTITY = "置信度"
    LIST_FIELDS = ["记录编号", "预测编号", "置信度值", "阈值口径", "记录人", "备注"]
    DETAIL_FIELDS = ["判定时间", "是否转人工"]
    REQUIRED_FIELDS = ["记录编号", "预测编号", "置信度值"]
    STATUS_ORDER = ["待判定", "已判定", "超阈值", "已丢弃"]
    ACTION_RULES = {"完成判定": "已判定", "标记超阈值": "超阈值", "丢弃记录": "已丢弃"}
    TRANSITIONS = {
        "完成判定": ["待判定"],
        "标记超阈值": ["待判定"],
        "丢弃记录": ["待判定", "超阈值"],
    }
    NEGATIVE_ACTIONS = ["丢弃记录"]
    CLOSED_STATUSES = ["已判定", "已丢弃"]
    LINKS = [
        {"label": "置信度指向的预测", "module": "predict", "field": "预测编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("predict", "预测编号", values.get("预测编号")) is None:
            errors.append(f"预测编号 {values.get('预测编号')} 不存在")
        if as_optional_float(values.get("置信度值")) is None:
            errors.append("置信度值必须写成数值")
        threshold = values.get("阈值口径")
        if threshold and as_optional_float(threshold) is None:
            errors.append("阈值口径必须写成数值")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        prediction = prediction_of(entry)
        if prediction is None:
            reject("置信度记录指向的预测不存在")
        score = as_optional_float(entry.get("置信度值"))
        threshold = as_optional_float(entry.get("阈值口径"))
        if action == "完成判定":
            if score is None or threshold is None:
                reject("置信度或阈值口径无法解析，不能完成判定")
            if not text_of(prediction, "预测领域"):
                reject("预测没有给出领域，不能完成判定")
            entry["是否转人工"] = "否"
            entry["判定时间"] = today()
            return
        if action == "标记超阈值":
            if score is None or threshold is None:
                reject("置信度或阈值口径无法解析，不能判定超阈值")
            if score >= threshold:
                reject(f"置信度 {score} 不低于阈值口径 {threshold}，不能标记超阈值")
            entry["是否转人工"] = "是"
            entry["判定时间"] = today()
            return
        if action == "丢弃记录":
            if len(text_of(entry, "备注")) < 4:
                reject("丢弃记录要写明原因")
            entry["判定时间"] = today()

    def after(self, entry, action, operator, snapshot):
        predict_no = text_of(entry, "预测编号")
        prediction = prediction_of(entry)
        if action == "标记超阈值":
            from app.services.review import open_review_of

            if open_review_of(predict_no) is None:
                store.append(
                    "review",
                    {
                        "复核单号": f"REVI-C{entry['id']:04d}",
                        "预测编号": predict_no,
                        "复核结论": "",
                        "复核人": operator,
                        "复核时间": "",
                        "备注": f"置信度 {entry.get('置信度值')} 低于阈值口径 {entry.get('阈值口径')}",
                        "经办人": operator,
                    },
                    "待复核",
                )
            case = store.find_by("case", "申请编号", prediction.get("申请编号")) if prediction else None
            if case is not None and case.get("status") == "已分拣":
                case["status"] = "待复核"
                case["version"] = int(case.get("version", 1)) + 1
        elif action == "丢弃记录" and prediction is not None:
            prediction["status"] = "已撤回"
            prediction["pending"] = False
            prediction["abnormal"] = True
            prediction["version"] = int(prediction.get("version", 1)) + 1
