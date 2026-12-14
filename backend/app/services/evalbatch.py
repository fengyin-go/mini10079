"""评估批次领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EvalbatchService(BaseModuleService):
    MODULE = "evalbatch"
    ENTITY = "评估批次"
    OPERATION_TERM = "完成评估"
    ACTION_HOLD = None
    LIST_FIELDS = ["评估编号", "模型编号", "评估样本数", "准确率", "评估人", "备注"]
    REQUIRED_FIELDS = ["评估编号", "模型编号", "评估样本数"]
    STATUS_ORDER = ["待评估", "已评估", "已发布", "已撤回"]
    ACTION_RULES = {"完成评估": "已评估", "发布结果": "已发布", "撤回结果": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回结果"]
