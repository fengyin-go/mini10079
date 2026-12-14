"""分拣指标领域服务：完成统计时按统计周期把预测与复核重新点一遍。

统计周期写成 YYYY-MM 的月份口径；完成统计会把落在该周期内的预测条数写成补充分拣总量，
把其中开过复核单的条数换算成复核比例，并记下改判条数；发布指标要求分拣总量大于 0。
"""

from __future__ import annotations

from app.services.audit import write_audit
from app.services.base import BaseModuleService, as_int, reject, text_of, today
from app.store import store


def period_predictions(period: str) -> list[dict]:
    return [row for row in store.rows("predict")
            if str(row.get("预测时间") or "").startswith(period)]


class MetricService(BaseModuleService):
    MODULE = "metric"
    ENTITY = "分拣指标"
    LIST_FIELDS = ["指标编号", "统计周期", "分拣总量", "复核比例", "编制人", "备注"]
    DETAIL_FIELDS = ["统计时间", "改判数量"]
    REQUIRED_FIELDS = ["指标编号", "统计周期"]
    STATUS_ORDER = ["待统计", "已统计", "已发布", "已撤回"]
    ACTION_RULES = {"完成统计": "已统计", "发布指标": "已发布", "撤回指标": "已撤回"}
    TRANSITIONS = {"完成统计": ["待统计"], "发布指标": ["已统计"], "撤回指标": ["已发布"]}
    NEGATIVE_ACTIONS = ["撤回指标"]
    CLOSED_STATUSES = ["已撤回"]
    LINKS = []

    def validate(self, values):
        errors = super().validate(values)
        period = str(values.get("统计周期") or "").strip()
        if len(period) != 7 or period[4] != "-":
            errors.append("统计周期要写成 YYYY-MM 的月份口径")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        period = text_of(entry, "统计周期")
        if action == "完成统计":
            if len(period) != 7 or period[4] != "-":
                reject("统计周期要写成 YYYY-MM 的月份口径")
            rows = period_predictions(period)
            if not rows:
                reject(f"统计周期 {period} 内没有预测记录，无法完成统计")
            reviewed = {row.get("预测编号") for row in store.rows("review")}
            hit = [row for row in rows if row.get("预测编号") in reviewed]
            entry["分拣总量"] = len(rows)
            entry["复核比例"] = round(len(hit) / len(rows), 4)
            entry["改判数量"] = len([row for row in rows if row.get("status") == "已改判"])
            entry["统计时间"] = today()
            return
        if action == "发布指标":
            if as_int(entry.get("分拣总量")) <= 0:
                reject("分拣总量为 0 的指标不能发布")
            return
        if action == "撤回指标":
            if len(text_of(entry, "备注")) < 4:
                reject("撤回指标要写明原因")

    def after(self, entry, action, operator, snapshot):
        if action == "发布指标":
            write_audit(text_of(entry, "指标编号"), "发布指标", operator,
                        f"周期 {text_of(entry, '统计周期')} 分拣总量 {text_of(entry, '分拣总量')}")
