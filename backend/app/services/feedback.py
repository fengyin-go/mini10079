"""反馈回流领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FeedbackService(BaseModuleService):
    MODULE = "feedback"
    ENTITY = "反馈单"
    OPERATION_TERM = "处理反馈"
    ACTION_HOLD = None
    LIST_FIELDS = ["反馈单号", "预测编号", "反馈内容", "反馈人", "反馈时间", "备注"]
    REQUIRED_FIELDS = ["反馈单号", "预测编号", "反馈内容"]
    STATUS_ORDER = ["待处理", "已处理", "已纳入训练", "已作废"]
    ACTION_RULES = {"处理反馈": "已处理", "纳入训练": "已纳入训练", "作废反馈": "已作废"}
    NEGATIVE_ACTIONS = ["作废反馈"]
