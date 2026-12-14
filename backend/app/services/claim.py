"""权利要求领域服务：审阅要等现有技术检索完成，定稿要等复核单落定。

完成审阅前，这件申请案名下不允许还有待检索的现有技术，否则审阅结论没有检索依据；
定稿要求申请案没有待处理的复核单，并且把定稿动作写进审阅日志。
全部权利要求定稿后，申请案才具备归档条件。
"""

from __future__ import annotations

from app.services.audit import write_audit
from app.services.base import BaseModuleService, reject, text_of, today
from app.store import store

CLAIM_TYPES = ("独立权利要求", "从属权利要求")


class ClaimService(BaseModuleService):
    MODULE = "claim"
    ENTITY = "权利要求"
    LIST_FIELDS = ["要求编号", "申请编号", "要求类型", "要求内容", "撰写人", "备注"]
    DETAIL_FIELDS = ["审阅时间", "定稿时间"]
    REQUIRED_FIELDS = ["要求编号", "申请编号", "要求类型", "要求内容"]
    STATUS_ORDER = ["草稿", "待审阅", "已审阅", "已定稿"]
    ACTION_RULES = {"提交审阅": "待审阅", "完成审阅": "已审阅", "定稿要求": "已定稿"}
    TRANSITIONS = {"提交审阅": ["草稿"], "完成审阅": ["待审阅"], "定稿要求": ["已审阅"]}
    CLOSED_STATUSES = ["已定稿"]
    LINKS = [
        {"label": "权利要求所属的申请案", "module": "case", "field": "申请编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("case", "申请编号", values.get("申请编号")) is None:
            errors.append(f"申请编号 {values.get('申请编号')} 不存在")
        if str(values.get("要求类型") or "") not in CLAIM_TYPES:
            errors.append(f"要求类型只能是 {'/'.join(CLAIM_TYPES)}")
        if len(str(values.get("要求内容") or "").strip()) < 10:
            errors.append("要求内容至少 10 个字，审阅人无法据此判断保护范围")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        case_no = text_of(entry, "申请编号")
        if action == "提交审阅":
            if not text_of(entry, "撰写人"):
                reject("撰写人为空，提交审阅后无法回溯")
            return
        if action == "完成审阅":
            waiting = [row for row in store.where("prior", 申请编号=case_no)
                       if row.get("status") == "待检索"]
            if waiting:
                reject(f"还有 {len(waiting)} 篇现有技术待检索，审阅结论没有检索依据")
            cited = [row for row in store.where("prior", 申请编号=case_no)
                     if row.get("status") == "已引用"]
            entry["审阅时间"] = today()
            entry["备注"] = f"审阅时引用文献 {len(cited)} 篇"
            return
        if action == "定稿要求":
            case = store.find_by("case", "申请编号", case_no)
            if case is None:
                reject("权利要求指向的申请案不存在")
            if case.get("status") == "已归档":
                reject("申请案已经归档，不能再定稿新的权利要求")
            predictions = {row.get("预测编号") for row in store.where("predict", 申请编号=case_no)}
            waiting = [row for row in store.rows("review")
                       if row.get("预测编号") in predictions and row.get("status") == "待复核"]
            if waiting:
                reject(f"还有 {len(waiting)} 张复核单没处理，定稿会让保护范围失去分拣依据")
            entry["定稿时间"] = today()

    def after(self, entry, action, operator, snapshot):
        if action == "定稿要求":
            write_audit(text_of(entry, "要求编号"), "定稿要求", operator,
                        f"申请案 {text_of(entry, '申请编号')}")
