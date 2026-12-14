"""申请案领域服务：提交分拣驱动本机分类器，归档要等预测、权利要求和期限全部落定。

提交分拣会把申请案的发明名称与技术方案要点交给分类器，产出预测记录、相近申请和置信度，
置信度不够时顺带开出一张复核单并把申请案推进到待复核；归档申请则要求预测已经落定、
权利要求全部定稿、没有未处理的期限提醒和升级单，并在归档时写一条审阅日志。
"""

from __future__ import annotations

from typing import Any

from app.services.audit import write_audit
from app.services.base import BaseModuleService, is_date, reject, text_of, today
from app.store import store


def settled_prediction(case_no: str) -> dict[str, Any] | None:
    """返回这件申请案已经落定的预测；还在等代理师确认的不算。"""
    return next(
        (row for row in store.rows("predict")
         if row.get("申请编号") == case_no and row.get("status") in {"已采纳", "已改判"}),
        None,
    )


def open_reviews(case_no: str) -> list[dict[str, Any]]:
    """这张申请案名下还没处理完的复核单。"""
    predictions = {row.get("预测编号") for row in store.rows("predict")
                   if row.get("申请编号") == case_no}
    return [row for row in store.rows("review")
            if row.get("预测编号") in predictions and row.get("status") == "待复核"]


def open_escalations(case_no: str) -> list[dict[str, Any]]:
    """这张申请案的复核单上还没闭环的升级单。"""
    predictions = {row.get("预测编号") for row in store.rows("predict")
                   if row.get("申请编号") == case_no}
    reviews = {row.get("复核单号") for row in store.rows("review")
               if row.get("预测编号") in predictions}
    return [row for row in store.rows("escalate")
            if row.get("复核单号") in reviews and row.get("status") in {"待处理", "处理中"}]


class CaseService(BaseModuleService):
    MODULE = "case"
    ENTITY = "申请案"
    LIST_FIELDS = ["申请编号", "发明名称", "申请人", "申请日", "代理人", "备注"]
    DETAIL_FIELDS = ["分拣领域", "审查意见", "归档时间"]
    REQUIRED_FIELDS = ["申请编号", "发明名称", "申请人", "申请日"]
    STATUS_ORDER = ["待分拣", "已分拣", "待复核", "已归档"]
    ACTION_RULES = {"提交分拣": "已分拣", "转入复核": "待复核", "归档申请": "已归档"}
    TRANSITIONS = {
        "提交分拣": ["待分拣"],
        "转入复核": ["已分拣"],
        "归档申请": ["已分拣", "待复核"],
    }
    CLOSED_STATUSES = ["已归档"]
    LINKS = [
        {"label": "本案的预测记录", "module": "predict", "field": "申请编号"},
        {"label": "本案的权利要求", "module": "claim", "field": "申请编号"},
        {"label": "本案的现有技术", "module": "prior", "field": "申请编号"},
        {"label": "本案的期限提醒", "module": "deadline", "field": "申请编号"},
        {"label": "本案的审查建议", "module": "advice", "field": "申请编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        if not is_date(values.get("申请日")):
            errors.append("申请日要写成 YYYY-MM-DD，现有技术比对要靠它")
        if len(str(values.get("发明名称") or "").strip()) < 6:
            errors.append("发明名称至少 6 个字，分类器无法据此检索")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        case_no = text_of(entry, "申请编号")
        if action == "提交分拣":
            if len(text_of(entry, "备注")) < 10:
                reject("技术方案要点不足 10 个字，分类器检索不到可用特征")
            if not is_date(entry.get("申请日")):
                reject("申请日不是合法日期，无法提交分拣")
            return
        if action == "转入复核":
            if not store.where("predict", 申请编号=case_no):
                reject(f"申请案 {case_no} 还没有跑过分拣，没有可复核的预测")
            if open_reviews(case_no):
                reject(f"申请案 {case_no} 已经有待处理的复核单，不必重复转入")
            return
        if action == "归档申请":
            if settled_prediction(case_no) is None:
                reject(f"申请案 {case_no} 的预测还没有落定，不能归档")
            waiting = open_reviews(case_no)
            if waiting:
                reject(f"还有 {len(waiting)} 张复核单没处理，不能归档")
            drafts = [row for row in store.where("claim", 申请编号=case_no)
                      if row.get("status") != "已定稿"]
            if drafts:
                reject(f"还有 {len(drafts)} 项权利要求没有定稿，不能归档")
            pending_deadlines = [row for row in store.where("deadline", 申请编号=case_no)
                                 if row.get("status") == "待处理"]
            if pending_deadlines:
                reject(f"还有 {len(pending_deadlines)} 条期限提醒待处理，不能归档")
            if open_escalations(case_no):
                reject("还有未闭环的疑难升级，不能归档")
            entry["归档时间"] = today()

    def after(self, entry, action, operator, snapshot):
        case_no = text_of(entry, "申请编号")
        if action == "提交分拣":
            from app.triage_feature import run_triage

            run_triage(case_no, operator)
        elif action == "转入复核":
            prediction = next(
                (row for row in store.where("predict", 申请编号=case_no)
                 if row.get("status") == "待确认"), None)
            if prediction is not None and store.find_by(
                    "review", "预测编号", prediction.get("预测编号")) is None:
                store.append(
                    "review",
                    {
                        "复核单号": f"REVI-M{entry['id']:04d}",
                        "预测编号": prediction.get("预测编号"),
                        "复核结论": "",
                        "复核人": operator,
                        "复核时间": "",
                        "备注": "代理师主动转入复核",
                        "经办人": operator,
                    },
                    "待复核",
                )
        elif action == "归档申请":
            write_audit(case_no, "归档申请", operator, f"归档时间 {entry.get('归档时间')}")
