"""审阅日志领域服务：其它模块的关键动作在这里留痕，归档前要核对操作对象与时间。

日志本身不产生业务结论，它记录「谁在什么时候对哪个单号做了什么」，档案员据此归档。
作废日志要写明原因，已归档的日志不允许再作废。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, is_date, reject, text_of, today
from app.store import store


def write_audit(target: str, action: str, operator: str, note: str = "") -> dict:
    """在当前事务里追加一条待归档日志；单号按日志序号派生，保证不互相覆盖。"""
    sequence = store.next_id("audit")
    return store.append(
        "audit",
        {
            "日志编号": f"AUDI-{sequence:04d}",
            "操作对象": target,
            "操作类型": action,
            "操作人": operator or "系统",
            "操作时间": today(),
            "备注": note,
            "经办人": operator,
        },
        "待归档",
    )


class AuditService(BaseModuleService):
    MODULE = "audit"
    ENTITY = "审阅日志"
    LIST_FIELDS = ["日志编号", "操作对象", "操作类型", "操作人", "操作时间", "备注"]
    DETAIL_FIELDS = ["归档时间"]
    REQUIRED_FIELDS = ["日志编号", "操作对象", "操作类型"]
    STATUS_ORDER = ["待归档", "已归档", "已作废"]
    ACTION_RULES = {"归档日志": "已归档", "作废日志": "已作废"}
    TRANSITIONS = {"归档日志": ["待归档"], "作废日志": ["待归档"]}
    NEGATIVE_ACTIONS = ["作废日志"]
    CLOSED_STATUSES = ["已归档", "已作废"]
    LINKS = []

    def validate(self, values):
        errors = super().validate(values)
        if not is_date(values.get("操作时间")):
            errors.append("操作时间要写成 YYYY-MM-DD")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        if not text_of(entry, "操作对象"):
            reject("操作对象为空，日志无法回溯到具体单据")
        if not is_date(entry.get("操作时间")):
            reject("操作时间不是合法日期，无法归档")
        if action == "作废日志" and len(text_of(entry, "备注")) < 4:
            reject("作废日志要写明原因")
        if action == "归档日志":
            entry["归档时间"] = today()
