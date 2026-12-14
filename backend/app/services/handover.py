"""交接签收领域服务：签收时把交班人名下待处理的期限提醒转给接班人。

交班人和接班人不能是同一个人；提交交接要写清遗留事项；确认签收会把交班人名下
仍待处理的期限提醒逐条改成接班人，并在交接单上记下转移条数，
这样接班人打开期限提醒就能看到自己该跟的案子。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, reject, text_of, today
from app.store import store


class HandoverService(BaseModuleService):
    MODULE = "handover"
    ENTITY = "交接单"
    LIST_FIELDS = ["交接单号", "交班人", "接班人", "遗留事项", "交接时间", "备注"]
    DETAIL_FIELDS = ["签收时间", "转移条数"]
    REQUIRED_FIELDS = ["交接单号", "交班人", "接班人", "遗留事项"]
    STATUS_ORDER = ["待交接", "已交接", "已签收", "已撤回"]
    ACTION_RULES = {"提交交接": "已交接", "确认签收": "已签收", "撤回交接": "已撤回"}
    TRANSITIONS = {"提交交接": ["待交接"], "确认签收": ["已交接"], "撤回交接": ["已交接"]}
    NEGATIVE_ACTIONS = ["撤回交接"]
    CLOSED_STATUSES = ["已签收", "已撤回"]
    LINKS = []

    def validate(self, values):
        errors = super().validate(values)
        if text_of(values, "交班人") and text_of(values, "交班人") == text_of(values, "接班人"):
            errors.append("交班人和接班人不能是同一个人")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        if action == "提交交接":
            if len(text_of(entry, "遗留事项")) < 6:
                reject("遗留事项至少 6 个字，接班人无法据此接手")
            entry["交接时间"] = text_of(entry, "交接时间") or today()
            return
        if action == "确认签收":
            if not text_of(entry, "接班人"):
                reject("接班人为空，交接单无法签收")
            entry["签收时间"] = today()
            return
        if action == "撤回交接":
            if len(text_of(entry, "备注")) < 4:
                reject("撤回交接要写明原因")

    def after(self, entry, action, operator, snapshot):
        if action != "确认签收":
            return
        from_owner = text_of(entry, "交班人")
        to_owner = text_of(entry, "接班人")
        moved = 0
        for row in store.rows("deadline"):
            if text_of(row, "责任人") != from_owner or row.get("status") != "待处理":
                continue
            row["责任人"] = to_owner
            row["version"] = int(row.get("version", 1)) + 1
            moved += 1
        entry["转移条数"] = moved
        note = text_of(entry, "备注")
        entry["备注"] = f"{note}；已转移 {moved} 条待处理期限" if note else f"已转移 {moved} 条待处理期限"
