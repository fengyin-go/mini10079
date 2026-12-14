"""本机 TF-IDF 领域分类器：给出申请材料的技术领域与相近申请，低置信度转代理师复核。

这条链路是分拣台的核心：一条申请案的发明名称与技术方案要点进来，分类器在
「内置领域样本 + 已复核标注样本」上做最近邻检索，产出预测领域、置信度和相近申请；
置信度不够或两个领域分不开时不开结果，只留一张复核单；代理师复核确认或改判之后，
结论会写成一条标注样本，下一次预测就能检索到它。全程不调用外部模型。

与常见的「反馈分拣」不同，这里检索的原文来自申请案本身（发明名称 + 技术方案要点），
标注样本只记录它指向哪一件申请案和人工认定的领域，所以语料会随申请案和标注的积累而变化。
"""

from __future__ import annotations

from collections import Counter
from math import log, sqrt
import re

from fastapi import APIRouter, HTTPException

from app.schemas import TriageRequest, TriageReview
from app.services import service_for
from app.services.base import today
from app.store import store

router = APIRouter(prefix="/api/triage", tags=["申请材料分拣"])

# 内置样本按技术领域组织；真实业务里它们是分类器冷启动时的检索底座。
SEED_SAMPLES = {
    "机械结构": [
        "一种用于轴承装配的自动压装装置，伺服压机与力位移传感器闭环控制压装力",
        "减速器壳体采用分体式法兰结构，降低装配同轴度误差",
        "传送机构设有张紧轮与防跑偏导轨，减少皮带边缘磨损",
        "夹具通过凸轮连杆实现快速锁紧，缩短工件装夹时间",
    ],
    "电气控制": [
        "一种电机驱动控制电路，根据母线电压波动调整开关频率",
        "变频器过流保护电路在复位后短时间内再次报警的抑制方法",
        "接触器与继电器双重互锁的控制回路，防止电机误启动",
        "编码器信号丢失后的定位回零补偿控制方法",
    ],
    "通信算法": [
        "一种基站切换参数优化方法，根据切换失败样本动态调整邻区偏置",
        "面向多小区干扰协调的功率分配算法，降低边缘用户误块率",
        "基于信道状态信息反馈的波束赋形权重更新方法",
        "一种面向时延敏感业务的调度优先级计算方法",
    ],
    "生物医药": [
        "一种从发酵液中分离纯化重组蛋白的层析工艺",
        "用于肿瘤靶向递送的脂质纳米粒制剂及其制备方法",
        "一种体外诊断试剂盒及其在早期标志物检测中的应用",
        "细胞培养微载体表面修饰方法，提高贴壁细胞扩增效率",
    ],
    "材料化工": [
        "一种锂电池极片涂布浆料的均匀性控制方法",
        "高分子复合材料界面改性工艺，提升拉伸强度与耐热性",
        "一种低气味环保型溶剂配方及其在涂料中的应用",
        "催化剂载体孔结构调控方法，提高选择性反应收率",
    ],
    "半导体器件": [
        "一种晶圆等离子体刻蚀均匀性调节方法，分区射频电极按膜厚分布调节功率",
        "半导体器件的浅沟槽隔离结构及其形成方法",
        "一种降低栅极漏电流的高介电常数栅介质叠层结构",
        "封装基板焊盘布局结构，减少回流焊过程中的翘曲",
    ],
}

DEFAULT_THRESHOLD = 0.18
DEFAULT_MARGIN = 0.055
MIN_SIMILARITY = 0.05
TOP_N = 3
THRESHOLD_RE = re.compile(r"置信度\s*<\s*([0-9.]+)")


def tokens(text: str) -> Counter:
    chunks = re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", str(text).lower())
    return Counter(
        token
        for chunk in chunks
        for token in (
            [chunk]
            if chunk.isascii() or len(chunk) == 1
            else [chunk[i: i + 2] for i in range(len(chunk) - 1)]
        )
    )


def _vectors(text: str, examples: list[tuple[str, str]]):
    documents = [tokens(sample) for _, sample in examples]
    frequency = Counter(term for doc in documents for term in doc)

    def vector(counts):
        return {
            t: (1 + log(n)) * (1 + log((1 + len(documents)) / (1 + frequency[t])))
            for t, n in counts.items()
        }

    query = vector(tokens(text))
    query_norm = sqrt(sum(v * v for v in query.values()))
    scored = []
    for (label, sample), doc in zip(examples, documents):
        vec = vector(doc)
        denom = query_norm * sqrt(sum(v * v for v in vec.values()))
        sim = sum(v * vec.get(t, 0) for t, v in query.items()) / denom if denom else 0.0
        scored.append((round(sim, 4), label, sample))
    scored.sort(key=lambda item: (-item[0], item[2]))
    return scored


def classify(text: str, examples: list[tuple[str, str]]):
    """返回 (领域或 None, 最高相似度, 命中样本)。两个领域分不开时不给结论。"""
    scored = _vectors(text, examples)
    if not scored:
        return None, 0.0, None
    best: dict[str, tuple[float, str]] = {}
    for sim, label, sample in scored:
        if label not in best:
            best[label] = (sim, sample)
    ranked = sorted(best, key=lambda label: -best[label][0])
    top = ranked[0]
    score, sample = best[top]
    runner_up = best[ranked[1]][0] if len(ranked) > 1 else 0.0
    certain = score >= DEFAULT_THRESHOLD and score - runner_up >= DEFAULT_MARGIN
    return (top if certain else None, round(score, 4), sample if score else None)


def rank_similar(text: str, examples: list[tuple[str, str]], top_n: int = TOP_N):
    """按相似度给出最相近的样本，作为代理师的判断依据。"""
    return [item for item in _vectors(text, examples)[:top_n] if item[0] >= MIN_SIMILARITY]


def case_text(case: dict) -> str:
    """申请案的检索原文 = 发明名称 + 技术方案要点。"""
    return " ".join(
        part for part in (
            str(case.get("发明名称") or "").strip(),
            str(case.get("备注") or "").strip(),
        ) if part
    )


def enabled_domain(name: str):
    return next(
        (row for row in store.rows("domain")
         if str(row.get("领域名称")) == str(name) and row.get("status") == "已启用"),
        None,
    )


def build_corpus() -> list[tuple[str, str]]:
    """检索底座 = 内置样本 + 已复核且领域仍启用的标注样本；同原文以人工标注为准。"""
    corpus: dict[str, str] = {}
    for label, samples in SEED_SAMPLES.items():
        for sample in samples:
            corpus[sample] = label
    for row in store.rows("labelsample"):
        if row.get("status") != "已复核":
            continue
        if enabled_domain(row.get("标注领域")) is None:
            continue
        case = store.find_by("case", "申请编号", row.get("申请编号"))
        if case is None:
            continue
        text = case_text(case)
        if text:
            corpus[text] = str(row.get("标注领域"))
    return [(label, text) for text, label in corpus.items()]


def active_threshold() -> float:
    """生效阈值取所有启用中的置信度兜底规则里最严格的那个；没有可用规则时回到内置阈值。"""
    thresholds = [
        float(match.group(1))
        for rule in store.rows("fallback")
        if rule.get("status") == "已启用"
        for match in [THRESHOLD_RE.search(str(rule.get("触发条件") or ""))]
        if match
    ]
    return max(thresholds) if thresholds else DEFAULT_THRESHOLD


def strictest_rule() -> dict | None:
    """返回决定当前阈值的那条兜底规则；它的处理动作决定低置信度时怎么走。"""
    chosen, best = None, None
    for rule in store.rows("fallback"):
        if rule.get("status") != "已启用":
            continue
        match = THRESHOLD_RE.search(str(rule.get("触发条件") or ""))
        if not match:
            continue
        value = float(match.group(1))
        if best is None or value > best:
            chosen, best = rule, value
    return chosen


def online_model():
    return next((row for row in store.rows("model") if row.get("status") == "已上线"), None)


def run_triage(case_no: str, operator: str = "") -> dict:
    """对一件申请案跑一次分拣，写出预测、相近申请、置信度和必要的复核单。

    必须在已经开启的跨模块事务里调用。同一件申请案重复提交时不会重复写预测。
    """
    case = store.find_by("case", "申请编号", case_no)
    if case is None:
        raise ValueError(f"申请案 {case_no} 不存在")
    existing = next(
        (row for row in store.rows("predict")
         if row.get("申请编号") == case_no and row.get("status") != "已撤回"),
        None,
    )
    if existing is not None:
        return {
            "replayed": True,
            "predict": existing,
            "similar": store.where("similar", 预测编号=existing.get("预测编号")),
            "confidence": store.find_by("confidence", "预测编号", existing.get("预测编号")),
            "review": store.find_by("review", "预测编号", existing.get("预测编号")),
            "threshold": active_threshold(),
        }

    text = case_text(case)
    corpus = build_corpus()
    label, score, sample = classify(text, corpus)
    threshold = active_threshold()
    rule = strictest_rule()
    model = online_model()
    predict_no = f"PRED-{store.next_id('predict'):04d}"
    predict = store.append(
        "predict",
        {
            "预测编号": predict_no,
            "申请编号": case_no,
            "模型编号": model.get("模型编号") if model else "",
            "预测领域": label or "",
            "置信度": score,
            "备注": f"阈值 {threshold}；命中样本 {sample or '无'}",
            "落定领域": "",
            "预测时间": today(),
            "复核轮次": 0,
            "经办人": operator,
        },
        "待确认",
    )
    similar_rows = []
    for index, (sim, hit_label, hit_sample) in enumerate(rank_similar(text, corpus), start=1):
        reference = "内置样本"
        for row in store.rows("labelsample"):
            if row.get("status") != "已复核":
                continue
            source = store.find_by("case", "申请编号", row.get("申请编号"))
            if source is not None and case_text(source) == hit_sample:
                reference = str(row.get("申请编号"))
                break
        similar_rows.append(store.append(
            "similar",
            {
                "相近编号": f"SIMI-{store.next_id('similar'):04d}",
                "申请编号": case_no,
                "参照申请": reference,
                "相似度": sim,
                "计算人": operator or "本机分类器",
                "备注": hit_sample,
                "命中领域": hit_label,
                "排序位次": index,
                "经办人": operator,
            },
            "待确认",
        ))
    confidence = store.append(
        "confidence",
        {
            "记录编号": f"CONF-{store.next_id('confidence'):04d}",
            "预测编号": predict_no,
            "置信度值": score,
            "阈值口径": threshold,
            "记录人": operator or "本机分类器",
            "备注": str(rule.get("规则编号")) if rule else "内置阈值",
            "判定时间": today(),
            "是否转人工": "否",
            "经办人": operator,
        },
        "待判定",
    )
    review = None
    if label is None or score < threshold:
        confidence["status"] = "超阈值"
        confidence["pending"] = True
        confidence["是否转人工"] = "是"
        action_hint = str(rule.get("处理动作") or "转人工复核") if rule else "转人工复核"
        review = store.append(
            "review",
            {
                "复核单号": f"REVI-{store.next_id('review'):04d}",
                "预测编号": predict_no,
                "复核结论": "",
                "复核人": operator,
                "复核时间": "",
                "备注": f"分类器未给出可信领域，按{action_hint}处理" if label is None
                else f"置信度 {score} 低于阈值 {threshold}，按{action_hint}处理",
                "经办人": operator,
            },
            "待复核",
        )
        case["status"] = "待复核"
        case["pending"] = True
        case["version"] = int(case.get("version", 1)) + 1
    else:
        case["status"] = "已分拣"
        case["pending"] = True
        case["version"] = int(case.get("version", 1)) + 1
    case["分拣领域"] = label or ""
    return {
        "replayed": False,
        "predict": predict,
        "similar": similar_rows,
        "confidence": confidence,
        "review": review,
        "threshold": threshold,
    }


@router.post("/predict")
def predict(item: TriageRequest):
    with store.transaction():
        try:
            return run_triage(item.case_no.strip(), item.operator.strip())
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc


@router.get("/recent")
def recent(limit: int = 20):
    rows = list(store.rows("predict"))[-limit:]
    rows.reverse()
    return {
        "labels": list(SEED_SAMPLES),
        "threshold": active_threshold(),
        "items": [
            {
                "predict": row,
                "similar": store.where("similar", 预测编号=row.get("预测编号")),
                "confidence": store.find_by("confidence", "预测编号", row.get("预测编号")),
                "review": store.find_by("review", "预测编号", row.get("预测编号")),
            }
            for row in rows
        ],
    }


@router.post("/{predict_id}/review")
def review(predict_id: int, item: TriageReview):
    with store.transaction():
        predict_row = store.find("predict", predict_id)
        if predict_row is None:
            raise HTTPException(404, "预测记录不存在")
        sheet = store.find_by("review", "预测编号", predict_row.get("预测编号"))
        if sheet is None:
            raise HTTPException(404, "该预测没有待处理的复核单")
        sheet["复核人"] = item.reviewer.strip() or sheet.get("复核人") or ""
        sheet["复核结论"] = item.label.strip()
        sheet["备注"] = item.reason.strip()
        entry, message = service_for("review").act_within(
            sheet["id"], "提交复核", operator=item.reviewer.strip())
        if entry is None:
            raise HTTPException(409, message)
        return {
            "ok": True,
            "message": message,
            "review": entry,
            "predict": store.find("predict", predict_id),
        }
