"""标注样本领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LabelsampleService(BaseModuleService):
    MODULE = "labelsample"
    ENTITY = "标注样本"
    OPERATION_TERM = "提交标注"
    ACTION_HOLD = None
    LIST_FIELDS = ["样本编号", "申请编号", "标注领域", "标注人", "标注时间", "备注"]
    REQUIRED_FIELDS = ["样本编号", "申请编号", "标注领域"]
    STATUS_ORDER = ["待标注", "已标注", "已复核", "已作废"]
    ACTION_RULES = {"提交标注": "已标注", "完成复核": "已复核", "作废标注": "已作废"}
    NEGATIVE_ACTIONS = ["作废标注"]
