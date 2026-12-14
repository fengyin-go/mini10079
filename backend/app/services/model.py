"""模型版本领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ModelService(BaseModuleService):
    MODULE = "model"
    ENTITY = "模型版本"
    OPERATION_TERM = "提交评估"
    ACTION_HOLD = None
    LIST_FIELDS = ["模型编号", "模型名称", "训练样本数", "生效状态", "训练人", "备注"]
    REQUIRED_FIELDS = ["模型编号", "模型名称", "训练样本数"]
    STATUS_ORDER = ["训练中", "待评估", "已上线", "已下线"]
    ACTION_RULES = {"提交评估": "待评估", "上线模型": "已上线", "下线模型": "已下线"}
    NEGATIVE_ACTIONS = ["下线模型"]
