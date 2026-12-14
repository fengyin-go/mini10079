"""期限提醒领域服务：延期必须给出更晚的到期日，处理结果会回写申请案的审查意见。

补正期限由复核单开出，责任人取申请案的代理人；登记延期要求新的到期日晚于原到期日，
并累计延期次数；处理提醒时要把处理结果写进备注，并同步到申请案的审查意见里。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, is_date, reject, text_of, today
from app.store import store


class DeadlineService(BaseModuleService):
    MODULE = "deadline"
    ENTITY = "期限提醒"
    LIST_FIELDS = ["提醒编号", "申请编号", "期限类型", "到期日", "责任人", "备注"]
    DETAIL_FIELDS = ["处理时间", "延期次数"]
    REQUIRED_FIELDS = ["提醒编号", "申请编号", "期限类型", "到期日"]
    STATUS_ORDER = ["待处理", "已处理", "已延期", "已作废"]
    ACTION_RULES = {"处理提醒": "已处理", "登记延期": "已延期", "作废提醒": "已作废"}
    TRANSITIONS = {
        "处理提醒": ["待处理", "已延期"],
        "登记延期": ["待处理", "已处理"],
        "作废提醒": ["待处理"],
    }
    NEGATIVE_ACTIONS = ["作废提醒"]
    CLOSED_STATUSES = ["已处理", "已作废"]
    LINKS = [
        {"label": "提醒所属的申请案", "module": "case", "field": "申请编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("case", "申请编号", values.get("申请编号")) is None:
            errors.append(f"申请编号 {values.get('申请编号')} 不存在")
        if not is_date(values.get("到期日")):
            errors.append("到期日要写成 YYYY-MM-DD")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        case = store.find_by("case", "申请编号", entry.get("申请编号"))
        if case is None:
            reject("期限提醒指向的申请案不存在")
        if action == "处理提醒":
            if case.get("status") == "已归档":
                reject("申请案已经归档，不能再处理期限提醒")
            if len(text_of(entry, "备注")) < 6:
                reject("处理提醒要写明处理结果，至少 6 个字")
            entry["处理时间"] = today()
            return
        if action == "登记延期":
            new_date = str(values.get("到期日") or "").strip()
            if not new_date:
                reject("登记延期要给出新的到期日")
            if not is_date(new_date):
                reject("新的到期日要写成 YYYY-MM-DD")
            if new_date <= text_of(entry, "到期日"):
                reject(f"新的到期日 {new_date} 必须晚于原到期日 {text_of(entry, '到期日')}")
            entry["到期日"] = new_date
            entry["延期次数"] = int(entry.get("延期次数") or 0) + 1
            return
        if action == "作废提醒":
            if len(text_of(entry, "备注")) < 4:
                reject("作废提醒要写明原因")

    def after(self, entry, action, operator, snapshot):
        if action != "处理提醒":
            return
        case = store.find_by("case", "申请编号", entry.get("申请编号"))
        if case is None:
            return
        current = text_of(case, "审查意见")
        note = f"{text_of(entry, '提醒编号')}（{text_of(entry, '期限类型')}）：{text_of(entry, '备注')}"
        case["审查意见"] = f"{current}；{note}" if current else note
        case["version"] = int(case.get("version", 1)) + 1
