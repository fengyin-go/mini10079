"""审查建议领域服务：采纳的建议会写进申请案的审查意见，撤回前要确认申请案还没归档。

建议必须能追溯到一条已发布的知识条目或一篇已引用的现有技术，否则代理师无法核对依据；
采纳后建议要点会追加到申请案的审查意见里，随申请案一起归档。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, reject, text_of, today
from app.store import store


def basis_exists(basis: str) -> bool:
    """生成依据里提到的知识编号或现有编号必须真实存在且处于可用状态。"""
    for row in store.rows("knowledge"):
        code = text_of(row, "知识编号")
        if code and code in basis and row.get("status") == "已发布":
            return True
    for row in store.rows("prior"):
        code = text_of(row, "现有编号")
        if code and code in basis and row.get("status") == "已引用":
            return True
    return False


class AdviceService(BaseModuleService):
    MODULE = "advice"
    ENTITY = "审查建议"
    LIST_FIELDS = ["建议编号", "申请编号", "建议要点", "生成依据", "采纳状态", "备注"]
    DETAIL_FIELDS = ["采纳时间"]
    REQUIRED_FIELDS = ["建议编号", "申请编号", "建议要点", "生成依据"]
    STATUS_ORDER = ["待确认", "已采纳", "已忽略", "已撤回"]
    ACTION_RULES = {"采纳建议": "已采纳", "忽略建议": "已忽略", "撤回建议": "已撤回"}
    TRANSITIONS = {
        "采纳建议": ["待确认"],
        "忽略建议": ["待确认"],
        "撤回建议": ["已采纳"],
    }
    NEGATIVE_ACTIONS = ["忽略建议", "撤回建议"]
    CLOSED_STATUSES = ["已忽略", "已撤回"]
    LINKS = [
        {"label": "建议所属的申请案", "module": "case", "field": "申请编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("case", "申请编号", values.get("申请编号")) is None:
            errors.append(f"申请编号 {values.get('申请编号')} 不存在")
        if len(str(values.get("建议要点") or "").strip()) < 10:
            errors.append("建议要点至少 10 个字，代理师无法据此修改材料")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        case = store.find_by("case", "申请编号", entry.get("申请编号"))
        if case is None:
            reject("审查建议指向的申请案不存在")
        if action == "采纳建议":
            if case.get("status") == "已归档":
                reject("申请案已经归档，不能再采纳新的审查建议")
            if not basis_exists(text_of(entry, "生成依据")):
                reject("生成依据里没有可用的已发布知识条目或已引用文献，建议无法核对")
            entry["采纳时间"] = today()
            return
        if action == "忽略建议":
            if len(text_of(entry, "备注")) < 4:
                reject("忽略建议要写明理由")
            return
        if action == "撤回建议":
            if case.get("status") == "已归档":
                reject("申请案已经归档，撤回建议会让归档结论失去依据")
            entry["采纳时间"] = ""

    def after(self, entry, action, operator, snapshot):
        case = store.find_by("case", "申请编号", entry.get("申请编号"))
        if case is None:
            return
        if action == "采纳建议":
            current = text_of(case, "审查意见")
            note = f"{text_of(entry, '建议编号')}：{text_of(entry, '建议要点')}"
            case["审查意见"] = f"{current}；{note}" if current else note
            case["version"] = int(case.get("version", 1)) + 1
        elif action == "撤回建议":
            current = text_of(case, "审查意见")
            note = f"{text_of(entry, '建议编号')}：{text_of(entry, '建议要点')}"
            case["审查意见"] = current.replace(f"；{note}", "").replace(note, "")
            case["version"] = int(case.get("version", 1)) + 1
