"""标注样本领域服务：复核通过才进入检索语料，并给训练中的模型版本累加样本数。

一件申请案在同一时刻只能有一条权威的领域标注：已经有一条已复核样本指向另一个领域时，
新的标注会被拒绝，否则分类器会在同一段原文上检索到两个互相矛盾的领域。
作废一条已复核样本前要确认没有已采纳的预测正靠它当依据。
"""

from __future__ import annotations

from app.services.audit import write_audit
from app.services.base import BaseModuleService, is_date, reject, text_of, today
from app.store import store


def enabled_domain(name: str):
    return next(
        (row for row in store.rows("domain")
         if row.get("领域名称") == name and row.get("status") == "已启用"),
        None,
    )


def append_sample(case_no: str, domain_name: str, operator: str, note: str) -> dict:
    """在当前事务里追加一条待标注样本；单号按样本序号派生。"""
    sequence = store.next_id("labelsample")
    return store.append(
        "labelsample",
        {
            "样本编号": f"LABE-{sequence:04d}",
            "申请编号": case_no,
            "标注领域": domain_name,
            "标注人": operator,
            "标注时间": today(),
            "备注": note,
            "入集时间": "",
            "经办人": operator,
        },
        "待标注",
    )


class LabelsampleService(BaseModuleService):
    MODULE = "labelsample"
    ENTITY = "标注样本"
    LIST_FIELDS = ["样本编号", "申请编号", "标注领域", "标注人", "标注时间", "备注"]
    DETAIL_FIELDS = ["入集时间"]
    REQUIRED_FIELDS = ["样本编号", "申请编号", "标注领域"]
    STATUS_ORDER = ["待标注", "已标注", "已复核", "已作废"]
    ACTION_RULES = {"提交标注": "已标注", "完成复核": "已复核", "作废标注": "已作废"}
    TRANSITIONS = {
        "提交标注": ["待标注"],
        "完成复核": ["已标注"],
        "作废标注": ["已标注", "已复核"],
    }
    NEGATIVE_ACTIONS = ["作废标注"]
    CLOSED_STATUSES = ["已作废"]
    LINKS = [
        {"label": "样本指向的申请案", "module": "case", "field": "申请编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("case", "申请编号", values.get("申请编号")) is None:
            errors.append(f"申请编号 {values.get('申请编号')} 不存在")
        if enabled_domain(values.get("标注领域")) is None:
            errors.append(f"标注领域 {values.get('标注领域')} 不在启用中的领域目录里")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        case_no = text_of(entry, "申请编号")
        domain_name = text_of(entry, "标注领域")
        if action == "提交标注":
            if enabled_domain(domain_name) is None:
                reject(f"标注领域 {domain_name} 不在启用中的领域目录里")
            rival = next(
                (row for row in store.rows("labelsample")
                 if row.get("申请编号") == case_no and row.get("status") == "已复核"
                 and row.get("标注领域") != domain_name and row.get("id") != entry.get("id")),
                None,
            )
            if rival is not None:
                reject(
                    f"申请案 {case_no} 已有已复核样本 {rival.get('样本编号')} 指向 "
                    f"{rival.get('标注领域')}，同一件申请案只能有一条权威标注"
                )
            return
        if action == "完成复核":
            if not text_of(entry, "标注人"):
                reject("标注人为空，复核通过后无法回溯是谁标的")
            if not is_date(entry.get("标注时间")):
                reject("标注时间不是合法日期，无法完成复核")
            entry["入集时间"] = today()
            return
        if action == "作废标注":
            if len(text_of(entry, "备注")) < 4:
                reject("作废标注要写明原因")
            backed = [row for row in store.rows("predict")
                      if row.get("申请编号") == case_no
                      and row.get("落定领域") == domain_name
                      and row.get("status") in {"已采纳", "已改判"}]
            if backed:
                reject(
                    f"还有 {len(backed)} 条已落定的预测靠这条标注当依据，作废会让依据悬空"
                )

    def after(self, entry, action, operator, snapshot):
        if action != "完成复核":
            return
        training = next((row for row in store.rows("model") if row.get("status") == "训练中"), None)
        if training is not None:
            training["训练样本数"] = int(training.get("训练样本数") or 0) + 1
            training["version"] = int(training.get("version", 1)) + 1
        write_audit(text_of(entry, "样本编号"), "完成复核", operator,
                    f"进入语料，领域 {text_of(entry, '标注领域')}")
