"""相近申请领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class SimilarService(BaseModuleService):
    MODULE = "similar"
    ENTITY = "相近申请"
    OPERATION_TERM = "确认相近"
    ACTION_HOLD = None
    LIST_FIELDS = ["相近编号", "申请编号", "参照申请", "相似度", "计算人", "备注"]
    REQUIRED_FIELDS = ["相近编号", "申请编号", "参照申请"]
    STATUS_ORDER = ["待确认", "已确认", "已排除", "已作废"]
    ACTION_RULES = {"确认相近": "已确认", "排除相近": "已排除", "作废记录": "已作废"}
    NEGATIVE_ACTIONS = ["作废记录"]
