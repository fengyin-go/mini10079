"""现有技术领域服务：引用文献要求公开日早于申请日，引用结果会生成一条审查建议。

专利意义上的现有技术必须在申请日之前公开，所以引用文献时会把公开日和申请日比一次；
登记检索要给出可核对的公开号与公开日；排除文献会把由它生成的待确认建议一并撤回。
"""

from __future__ import annotations

import re

from app.services.base import BaseModuleService, is_date, reject, text_of, today
from app.store import store

PUBLICATION_RE = re.compile(r"^[A-Z]{2}\d{6,}[A-Z]?$")


class PriorService(BaseModuleService):
    MODULE = "prior"
    ENTITY = "现有技术"
    LIST_FIELDS = ["现有编号", "申请编号", "公开号", "公开日", "检索人", "备注"]
    DETAIL_FIELDS = ["引用时间"]
    REQUIRED_FIELDS = ["现有编号", "申请编号", "公开号"]
    STATUS_ORDER = ["待检索", "已检索", "已引用", "已排除"]
    ACTION_RULES = {"登记检索": "已检索", "引用文献": "已引用", "排除文献": "已排除"}
    TRANSITIONS = {
        "登记检索": ["待检索"],
        "引用文献": ["已检索"],
        "排除文献": ["已检索", "已引用"],
    }
    NEGATIVE_ACTIONS = ["排除文献"]
    CLOSED_STATUSES = ["已排除"]
    LINKS = [
        {"label": "文献所属的申请案", "module": "case", "field": "申请编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("case", "申请编号", values.get("申请编号")) is None:
            errors.append(f"申请编号 {values.get('申请编号')} 不存在")
        if not PUBLICATION_RE.match(str(values.get("公开号") or "").strip()):
            errors.append("公开号要写成国家代码加数字，例如 CN114567890A")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        case = store.find_by("case", "申请编号", entry.get("申请编号"))
        if case is None:
            reject("现有技术指向的申请案不存在")
        if action == "登记检索":
            if not is_date(entry.get("公开日")):
                reject("公开日要写成 YYYY-MM-DD，检索结果无法核对")
            if not PUBLICATION_RE.match(text_of(entry, "公开号")):
                reject("公开号格式不对，无法登记检索")
            return
        if action == "引用文献":
            if not is_date(entry.get("公开日")) or not is_date(case.get("申请日")):
                reject("公开日或申请日不是合法日期，无法比对先后")
            if str(entry.get("公开日")) >= str(case.get("申请日")):
                reject(
                    f"公开日 {entry.get('公开日')} 不早于申请日 {case.get('申请日')}，"
                    "不能作为本案的现有技术引用"
                )
            entry["引用时间"] = today()
            return
        if action == "排除文献":
            if len(text_of(entry, "备注")) < 4:
                reject("排除文献要写明理由")

    def after(self, entry, action, operator, snapshot):
        code = text_of(entry, "现有编号")
        if action == "引用文献":
            sequence = store.next_id("advice")
            store.append(
                "advice",
                {
                    "建议编号": f"ADVI-{sequence:04d}",
                    "申请编号": text_of(entry, "申请编号"),
                    "建议要点": text_of(entry, "备注") or f"对照 {text_of(entry, '公开号')} 核对新颖性",
                    "生成依据": f"现有技术 {code}（{text_of(entry, '公开号')}）",
                    "采纳状态": "待确认",
                    "备注": f"公开日 {text_of(entry, '公开日')}",
                    "采纳时间": "",
                    "经办人": operator,
                },
                "待确认",
            )
        elif action == "排除文献":
            for row in store.rows("advice"):
                if code in text_of(row, "生成依据") and row.get("status") == "待确认":
                    row["status"] = "已撤回"
                    row["pending"] = False
                    row["abnormal"] = True
                    row["version"] = int(row.get("version", 1)) + 1
