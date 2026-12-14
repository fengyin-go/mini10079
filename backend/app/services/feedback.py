"""反馈回流领域服务：处理结论留痕后，纳入训练会写成一条待标注样本回到语料。

反馈必须指向一条真实存在的预测；处理反馈要在备注里写清结论；
纳入训练时取这条预测已经落定的领域，没有落定就取分类器给出的领域，
两者都没有则拒绝，避免把没有依据的样本塞进语料。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, is_date, reject, text_of, today
from app.store import store


def prediction_of(entry: dict):
    return store.find_by("predict", "预测编号", entry.get("预测编号"))


class FeedbackService(BaseModuleService):
    MODULE = "feedback"
    ENTITY = "反馈单"
    LIST_FIELDS = ["反馈单号", "预测编号", "反馈内容", "反馈人", "反馈时间", "备注"]
    DETAIL_FIELDS = ["处理结论", "处理时间"]
    REQUIRED_FIELDS = ["反馈单号", "预测编号", "反馈内容"]
    STATUS_ORDER = ["待处理", "已处理", "已纳入训练", "已作废"]
    ACTION_RULES = {"处理反馈": "已处理", "纳入训练": "已纳入训练", "作废反馈": "已作废"}
    TRANSITIONS = {
        "处理反馈": ["待处理"],
        "纳入训练": ["已处理"],
        "作废反馈": ["待处理", "已处理"],
    }
    NEGATIVE_ACTIONS = ["作废反馈"]
    CLOSED_STATUSES = ["已纳入训练", "已作废"]
    LINKS = [
        {"label": "反馈指向的预测", "module": "predict", "field": "预测编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("predict", "预测编号", values.get("预测编号")) is None:
            errors.append(f"预测编号 {values.get('预测编号')} 不存在")
        if len(str(values.get("反馈内容") or "").strip()) < 8:
            errors.append("反馈内容至少 8 个字，处理人无法据此判断")
        if not is_date(values.get("反馈时间")):
            errors.append("反馈时间要写成 YYYY-MM-DD")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        prediction = prediction_of(entry)
        if prediction is None:
            reject("反馈单指向的预测记录不存在")
        if action == "处理反馈":
            if len(text_of(entry, "备注")) < 8:
                reject("处理结论至少 8 个字，采纳和作废都要留依据")
            entry["处理结论"] = text_of(entry, "备注")
            entry["处理时间"] = today()
            return
        if action == "纳入训练":
            if prediction.get("status") == "已撤回":
                reject("这条预测已经撤回，没有可纳入训练的领域")
            if not (text_of(prediction, "落定领域") or text_of(prediction, "预测领域")):
                reject("这条预测既没有落定领域也没有预测领域，无法生成样本")
            return
        if action == "作废反馈":
            if len(text_of(entry, "备注")) < 4:
                reject("作废反馈要写明原因")

    def after(self, entry, action, operator, snapshot):
        if action != "纳入训练":
            return
        from app.services.labelsample import append_sample

        prediction = prediction_of(entry)
        if prediction is None:
            return
        domain_name = text_of(prediction, "落定领域") or text_of(prediction, "预测领域")
        append_sample(
            text_of(prediction, "申请编号"), domain_name,
            text_of(entry, "反馈人") or operator,
            f"由反馈单 {text_of(entry, '反馈单号')} 纳入训练",
        )
