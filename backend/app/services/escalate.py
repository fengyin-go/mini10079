"""疑难升级领域服务：同一张复核单同时只能有一张在办升级单，结论要回写到复核单。

接手处理要写明升级对象；给出结论要求备注里写清判断依据，结论会追加到复核单的备注里，
方便代理师在复核时看到；关闭升级前复核单必须已经落定，否则升级会掩盖一个还没处理的判断。
"""

from __future__ import annotations

from app.services.base import BaseModuleService, reject, text_of, today
from app.store import store


def review_of(entry: dict):
    return store.find_by("review", "复核单号", entry.get("复核单号"))


class EscalateService(BaseModuleService):
    MODULE = "escalate"
    ENTITY = "升级单"
    LIST_FIELDS = ["升级单号", "复核单号", "升级原因", "升级对象", "发起人", "备注"]
    DETAIL_FIELDS = ["结论", "结论时间"]
    REQUIRED_FIELDS = ["升级单号", "复核单号", "升级原因"]
    STATUS_ORDER = ["待处理", "处理中", "已结论", "已关闭"]
    ACTION_RULES = {"接手处理": "处理中", "给出结论": "已结论", "关闭升级": "已关闭"}
    TRANSITIONS = {"接手处理": ["待处理"], "给出结论": ["处理中"], "关闭升级": ["已结论"]}
    CLOSED_STATUSES = ["已关闭"]
    LINKS = [
        {"label": "升级指向的复核单", "module": "review", "field": "复核单号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if store.find_by("review", "复核单号", values.get("复核单号")) is None:
            errors.append(f"复核单号 {values.get('复核单号')} 不存在")
        twin = next(
            (row for row in store.rows("escalate")
             if row.get("复核单号") == values.get("复核单号")
             and row.get("status") in {"待处理", "处理中"}),
            None,
        )
        if twin is not None:
            errors.append(f"该复核单已有在办升级单 {twin.get('升级单号')}")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        review = review_of(entry)
        if review is None:
            reject("升级单指向的复核单不存在")
        if action == "接手处理":
            if not text_of(entry, "升级对象"):
                reject("升级对象为空，没人能接手这张升级单")
            twin = next(
                (row for row in store.rows("escalate")
                 if row.get("复核单号") == entry.get("复核单号")
                 and row.get("status") == "处理中"
                 and row.get("id") != entry.get("id")),
                None,
            )
            if twin is not None:
                reject(f"同一张复核单已有 {twin.get('升级单号')} 在处理中")
            return
        if action == "给出结论":
            if len(text_of(entry, "备注")) < 8:
                reject("升级结论至少 8 个字，否则复核时无法判断依据")
            entry["结论"] = text_of(entry, "备注")
            entry["结论时间"] = today()
            return
        if action == "关闭升级":
            if review.get("status") == "待复核":
                reject("复核单还没有落定，关闭升级会掩盖一个没处理的判断")

    def after(self, entry, action, operator, snapshot):
        if action != "给出结论":
            return
        review = review_of(entry)
        if review is None:
            return
        note = text_of(review, "备注")
        conclusion = f"升级结论 {text_of(entry, '升级单号')}：{text_of(entry, '结论')}"
        review["备注"] = f"{note}；{conclusion}" if note else conclusion
        review["version"] = int(review.get("version", 1)) + 1
