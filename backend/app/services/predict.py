"""预测记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PredictService(BaseModuleService):
    MODULE = "predict"
    ENTITY = "预测记录"
    OPERATION_TERM = "采纳预测"
    ACTION_HOLD = None
    LIST_FIELDS = ["预测编号", "申请编号", "模型编号", "预测领域", "置信度", "备注"]
    REQUIRED_FIELDS = ["预测编号", "申请编号", "模型编号"]
    STATUS_ORDER = ["待确认", "已采纳", "已改判", "已撤回"]
    ACTION_RULES = {"采纳预测": "已采纳", "改判预测": "已改判", "撤回预测": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回预测"]
