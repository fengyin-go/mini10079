"""代理师复核领域服务：复核结论确认或改判预测，标记补正会开出一条补正期限。

提交复核时，结论与预测领域一致就确认这条预测；分类器本来没给出领域时，
代理师写下的结论直接成为落定领域并记为改判。标记补正要求写清缺什么，
并按申请案的代理人开出一条补正期限提醒；关闭复核前复核结论必须已经落定。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, reject, shift_days, text_of, today
from app.store import store


def prediction_of(entry: dict):
    return store.find_by("predict", "预测编号", entry.get("预测编号"))


def open_review_of(predict_no: str):
    return next(
        (row for row in store.rows("review")
         if row.get("预测编号") == predict_no and row.get("status") == "待复核"),
        None,
    )


def enabled_domain(name: str):
    return next(
        (row for row in store.rows("domain")
         if row.get("领域名称") == name and row.get("status") == "已启用"),
        None,
    )


class ReviewService(BaseModuleService):
    MODULE = "review"
    ENTITY = "复核单"
    LIST_FIELDS = ["复核单号", "预测编号", "复核结论", "复核人", "复核时间", "备注"]
    DETAIL_FIELDS = ["补正期限", "关闭时间"]
    REQUIRED_FIELDS = ["复核单号", "预测编号"]
    STATUS_ORDER = ["待复核", "已复核", "需补正", "已关闭"]
    ACTION_RULES = {"提交复核": "已复核", "标记补正": "需补正", "关闭复核": "已关闭"}
    TRANSITIONS = {
        "提交复核": ["待复核"],
        "标记补正": ["待复核"],
        "关闭复核": ["已复核", "需补正"],
    }
    CLOSED_STATUSES = ["已关闭"]
    LINKS = [
        {"label": "复核单指向的预测", "module": "predict", "field": "预测编号"},
        {"label": "这张复核单的升级单", "module": "escalate", "field": "复核单号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("predict", "预测编号", values.get("预测编号")) is None:
            errors.append(f"预测编号 {values.get('预测编号')} 不存在")
        twin = open_review_of(str(values.get("预测编号") or ""))
        if twin is not None:
            errors.append(f"该预测已有待处理的复核单 {twin.get('复核单号')}")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        prediction = prediction_of(entry)
        if prediction is None:
            reject("复核单指向的预测记录不存在")
        conclusion = text_of(entry, "复核结论")
        if action == "提交复核":
            if len(text_of(entry, "备注")) < 8:
                reject("复核理由至少 8 个字，否则无法追溯判断依据")
            if not conclusion:
                reject("提交复核必须写明复核结论")
            if enabled_domain(conclusion) is None:
                reject(f"复核结论 {conclusion} 不在启用中的领域目录里")
            if prediction.get("预测领域") and conclusion != prediction.get("预测领域"):
                reject("复核结论与预测领域不同，应在预测记录上执行改判")
            entry["复核时间"] = today()
            return
        if action == "标记补正":
            if len(text_of(entry, "备注")) < 8:
                reject("标记补正要写清缺什么材料")
            entry["补正期限"] = shift_days(today(), 30)
            return
        if action == "关闭复核":
            if not conclusion:
                reject("复核结论为空，不能关闭复核")
            entry["关闭时间"] = today()

    def after(self, entry, action, operator, snapshot):
        prediction = prediction_of(entry)
        predict_no = text_of(entry, "预测编号")
        if action == "提交复核" and prediction is not None:
            conclusion = text_of(entry, "复核结论")
            from app.services.confidence import settle_confidence
            from app.services.labelsample import append_sample

            if prediction.get("预测领域"):
                prediction["status"] = "已采纳"
            else:
                prediction["status"] = "已改判"
            prediction["落定领域"] = conclusion
            prediction["pending"] = False
            prediction["version"] = int(prediction.get("version", 1)) + 1
            settle_confidence(predict_no, "已判定")
            append_sample(
                text_of(prediction, "申请编号"), conclusion, operator,
                f"由复核单 {text_of(entry, '复核单号')} 回流",
            )
            case = store.find_by("case", "申请编号", prediction.get("申请编号"))
            if case is not None and case.get("status") == "待复核":
                case["status"] = "已分拣"
                case["version"] = int(case.get("version", 1)) + 1
        elif action == "标记补正":
            case = store.find_by("case", "申请编号", prediction.get("申请编号")) if prediction else None
            if case is not None:
                store.append(
                    "deadline",
                    {
                        "提醒编号": f"DEAD-R{entry['id']:04d}",
                        "申请编号": case.get("申请编号"),
                        "期限类型": "补正期限",
                        "到期日": entry.get("补正期限"),
                        "责任人": case.get("代理人") or operator,
                        "备注": f"复核单 {text_of(entry, '复核单号')} 要求补正：{text_of(entry, '备注')}",
                        "经办人": operator,
                    },
                    "待处理",
                )
