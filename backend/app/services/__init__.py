"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.case import CaseService
from app.services.domain import DomainService
from app.services.model import ModelService
from app.services.labelsample import LabelsampleService
from app.services.predict import PredictService
from app.services.similar import SimilarService
from app.services.review import ReviewService
from app.services.fallback import FallbackService
from app.services.confidence import ConfidenceService
from app.services.advice import AdviceService
from app.services.knowledge import KnowledgeService
from app.services.feedback import FeedbackService
from app.services.claim import ClaimService
from app.services.prior import PriorService
from app.services.deadline import DeadlineService
from app.services.evalbatch import EvalbatchService
from app.services.metric import MetricService
from app.services.escalate import EscalateService
from app.services.handover import HandoverService
from app.services.audit import AuditService

SERVICES: dict[str, BaseModuleService] = {
    "case": CaseService(),
    "domain": DomainService(),
    "model": ModelService(),
    "labelsample": LabelsampleService(),
    "predict": PredictService(),
    "similar": SimilarService(),
    "review": ReviewService(),
    "fallback": FallbackService(),
    "confidence": ConfidenceService(),
    "advice": AdviceService(),
    "knowledge": KnowledgeService(),
    "feedback": FeedbackService(),
    "claim": ClaimService(),
    "prior": PriorService(),
    "deadline": DeadlineService(),
    "evalbatch": EvalbatchService(),
    "metric": MetricService(),
    "escalate": EscalateService(),
    "handover": HandoverService(),
    "audit": AuditService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
