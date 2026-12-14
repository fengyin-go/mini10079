"""申请案领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CaseService(BaseModuleService):
    MODULE = "case"
    ENTITY = "申请案"
    OPERATION_TERM = "提交分拣"
    ACTION_HOLD = None
    LIST_FIELDS = ["申请编号", "发明名称", "申请人", "申请日", "代理人", "备注"]
    REQUIRED_FIELDS = ["申请编号", "发明名称", "申请人"]
    STATUS_ORDER = ["待分拣", "已分拣", "待复核", "已归档"]
    ACTION_RULES = {"提交分拣": "已分拣", "转入复核": "待复核", "归档申请": "已归档"}
    NEGATIVE_ACTIONS = []
