"""知识条目领域服务：发布条目供审查建议引用，下线和归档都要先确认没有建议还挂在它上面。

条目必须挂在已启用的技术领域下，否则分拣台检索不到；下线条目前要确认没有待确认的审查建议
仍然把它写成生成依据；归档则要求没有任何已采纳的建议还引用它。
"""

from __future__ import annotations

from app.services.audit import write_audit
from app.services.base import BaseModuleService, reject, text_of, today
from app.store import store


def advices_citing(code: str, statuses: set[str]) -> list[dict]:
    return [row for row in store.rows("advice")
            if code in text_of(row, "生成依据") and row.get("status") in statuses]


class KnowledgeService(BaseModuleService):
    MODULE = "knowledge"
    ENTITY = "知识条目"
    LIST_FIELDS = ["知识编号", "领域编号", "条目内容", "维护人", "更新时间", "备注"]
    DETAIL_FIELDS = ["发布时间"]
    REQUIRED_FIELDS = ["知识编号", "领域编号", "条目内容"]
    STATUS_ORDER = ["草稿", "已发布", "已下线", "已归档"]
    ACTION_RULES = {"发布条目": "已发布", "下线条目": "已下线", "归档条目": "已归档"}
    TRANSITIONS = {"发布条目": ["草稿"], "下线条目": ["已发布"], "归档条目": ["已下线"]}
    NEGATIVE_ACTIONS = ["下线条目"]
    CLOSED_STATUSES = ["已归档"]
    LINKS = [
        {"label": "条目所属的技术领域", "module": "domain", "field": "领域编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("domain", "领域编号", values.get("领域编号")) is None:
            errors.append(f"领域编号 {values.get('领域编号')} 不在技术领域目录里")
        if len(str(values.get("条目内容") or "").strip()) < 12:
            errors.append("条目内容至少 12 个字，代理师无法据此判断")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        code = text_of(entry, "知识编号")
        if action == "发布条目":
            domain = store.find_by("domain", "领域编号", entry.get("领域编号"))
            if domain is None or domain.get("status") != "已启用":
                reject("条目挂在未启用的技术领域下，发布后也检索不到")
            if len(text_of(entry, "条目内容")) < 12:
                reject("条目内容不足 12 个字，不能发布")
            entry["发布时间"] = today()
            return
        if action == "下线条目":
            waiting = advices_citing(code, {"待确认"})
            if waiting:
                reject(f"还有 {len(waiting)} 条待确认的审查建议引用该条目")
            return
        if action == "归档条目":
            cited = advices_citing(code, {"已采纳"})
            if cited:
                reject(f"还有 {len(cited)} 条已采纳的审查建议引用该条目，不能归档")

    def after(self, entry, action, operator, snapshot):
        if action == "发布条目":
            entry["更新时间"] = today()
            write_audit(text_of(entry, "知识编号"), "发布条目", operator,
                        f"领域 {text_of(entry, '领域编号')}")
