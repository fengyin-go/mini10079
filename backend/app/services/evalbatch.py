"""评估批次领域服务：发布结果要有准确率门槛，撤回结果前要确认模型还没上线。

评估样本数为 0 的批次不能完成评估；发布结果要求准确率达到 0.8 的门槛，
模型版本只有挂在一份已发布的评估批次上才能上线；撤回一份已发布的结果前，
必须确认没有模型已经靠它上线，否则线上版本会失去评估依据。
"""

from __future__ import annotations

from app.services.audit import write_audit
from app.services.base import BaseModuleService, as_float, as_int, reject, text_of, today
from app.store import store

PUBLISH_ACCURACY = 0.8


class EvalbatchService(BaseModuleService):
    MODULE = "evalbatch"
    ENTITY = "评估批次"
    LIST_FIELDS = ["评估编号", "模型编号", "评估样本数", "准确率", "评估人", "备注"]
    DETAIL_FIELDS = ["发布时间"]
    REQUIRED_FIELDS = ["评估编号", "模型编号", "评估样本数", "准确率"]
    NUMERIC_FIELDS = ["评估样本数", "准确率"]
    STATUS_ORDER = ["待评估", "已评估", "已发布", "已撤回"]
    ACTION_RULES = {"完成评估": "已评估", "发布结果": "已发布", "撤回结果": "已撤回"}
    TRANSITIONS = {"完成评估": ["待评估"], "发布结果": ["已评估"], "撤回结果": ["已发布"]}
    NEGATIVE_ACTIONS = ["撤回结果"]
    CLOSED_STATUSES = ["已撤回"]
    LINKS = [
        {"label": "评估针对的模型版本", "module": "model", "field": "模型编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("model", "模型编号", values.get("模型编号")) is None:
            errors.append(f"模型编号 {values.get('模型编号')} 不在模型版本里")
        if as_int(values.get("评估样本数"), -1) <= 0:
            errors.append("评估样本数必须是大于 0 的整数")
        score = as_float(values.get("准确率"), -1)
        if not 0 <= score <= 1:
            errors.append("准确率必须写成 0 到 1 之间的小数")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        model_no = text_of(entry, "模型编号")
        if action == "完成评估":
            if as_int(entry.get("评估样本数")) <= 0:
                reject("评估样本数为 0 的批次不能完成评估")
            return
        if action == "发布结果":
            score = as_float(entry.get("准确率"), -1)
            if score < PUBLISH_ACCURACY:
                reject(f"准确率 {score} 低于发布门槛 {PUBLISH_ACCURACY}，不能发布评估结果")
            entry["发布时间"] = today()
            return
        if action == "撤回结果":
            online = next((row for row in store.rows("model")
                           if row.get("模型编号") == model_no and row.get("status") == "已上线"), None)
            if online is not None:
                reject(f"模型 {model_no} 已经靠这份结果上线，撤回会让线上版本失去评估依据")

    def after(self, entry, action, operator, snapshot):
        if action == "发布结果":
            write_audit(text_of(entry, "评估编号"), "发布结果", operator,
                        f"准确率 {text_of(entry, '准确率')}")
