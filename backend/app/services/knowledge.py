"""知识条目领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class KnowledgeService(BaseModuleService):
    MODULE = "knowledge"
    ENTITY = "知识条目"
    OPERATION_TERM = "发布条目"
    ACTION_HOLD = None
    LIST_FIELDS = ["知识编号", "领域编号", "条目内容", "维护人", "更新时间", "备注"]
    REQUIRED_FIELDS = ["知识编号", "领域编号", "条目内容"]
    STATUS_ORDER = ["草稿", "已发布", "已下线", "已归档"]
    ACTION_RULES = {"发布条目": "已发布", "下线条目": "已下线", "归档条目": "已归档"}
    NEGATIVE_ACTIONS = ["下线条目"]
