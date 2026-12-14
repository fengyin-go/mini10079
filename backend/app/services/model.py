"""模型版本领域服务：上线要有一份已发布的评估结果，替换线上版本要等在途预测处理完。

训练样本数为 0 的版本不能提交评估；上线必须挂在一份已发布的评估批次上；
如果线上已有版本且还有待确认的预测引用它，替换前必须在备注里写明在途预测已复核，
否则那些预测会失去依据。下线则要求没有待确认预测仍在引用这个版本。
"""

from __future__ import annotations

from app.services.audit import write_audit
from app.services.base import BaseModuleService, as_int, reject, text_of, today
from app.store import store


def online_model():
    return next((row for row in store.rows("model") if row.get("status") == "已上线"), None)


def waiting_predictions(model_no: str) -> list[dict]:
    return [row for row in store.rows("predict")
            if row.get("模型编号") == model_no and row.get("status") == "待确认"]


class ModelService(BaseModuleService):
    MODULE = "model"
    ENTITY = "模型版本"
    LIST_FIELDS = ["模型编号", "模型名称", "训练样本数", "生效状态", "训练人", "备注"]
    DETAIL_FIELDS = ["上线时间", "下线原因"]
    REQUIRED_FIELDS = ["模型编号", "模型名称", "训练样本数"]
    NUMERIC_FIELDS = ["训练样本数"]
    STATUS_ORDER = ["训练中", "待评估", "已上线", "已下线"]
    ACTION_RULES = {"提交评估": "待评估", "上线模型": "已上线", "下线模型": "已下线"}
    TRANSITIONS = {"提交评估": ["训练中"], "上线模型": ["待评估"], "下线模型": ["已上线"]}
    NEGATIVE_ACTIONS = ["下线模型"]
    CLOSED_STATUSES = ["已下线"]
    LINKS = [
        {"label": "该版本的评估批次", "module": "evalbatch", "field": "模型编号"},
        {"label": "该版本产生的预测", "module": "predict", "field": "模型编号"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        count = as_int(values.get("训练样本数"), -1)
        if count < 0:
            errors.append("训练样本数必须是不小于 0 的整数")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        model_no = text_of(entry, "模型编号")
        if action == "提交评估":
            if as_int(entry.get("训练样本数")) <= 0:
                reject("训练样本数为 0 的版本不能提交评估")
            return
        if action == "上线模型":
            published = [row for row in store.where("evalbatch", 模型编号=model_no)
                         if row.get("status") == "已发布"]
            if not published:
                reject(f"模型 {model_no} 还没有已发布的评估批次，不能上线")
            current = online_model()
            if current is not None and current.get("id") != entry.get("id"):
                waiting = waiting_predictions(current.get("模型编号"))
                if waiting and "在途预测已复核" not in text_of(entry, "备注"):
                    reject(
                        f"线上版本 {current.get('模型编号')} 还有 {len(waiting)} 条待确认预测，"
                        "替换前要在备注里写明在途预测已复核"
                    )
            entry["上线时间"] = today()
            return
        if action == "下线模型":
            waiting = waiting_predictions(model_no)
            if waiting:
                reject(f"还有 {len(waiting)} 条待确认预测引用该版本，下线会让它们失去依据")
            entry["下线原因"] = text_of(entry, "备注") or "训练人主动下线"

    def after(self, entry, action, operator, snapshot):
        model_no = text_of(entry, "模型编号")
        if action == "上线模型":
            for row in store.rows("model"):
                if row.get("status") == "已上线" and row.get("id") != entry.get("id"):
                    row["status"] = "已下线"
                    row["pending"] = False
                    row["abnormal"] = True
                    row["version"] = int(row.get("version", 1)) + 1
                    row["下线原因"] = f"被 {model_no} 替代"
            write_audit(model_no, "上线模型", operator, f"上线时间 {entry.get('上线时间')}")
        elif action == "下线模型":
            write_audit(model_no, "下线模型", operator, str(entry.get("下线原因") or ""))
