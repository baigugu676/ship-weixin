"""用聊天模型对候选段落做相关性重排。

交叉编码器（bge-reranker-base）在这台 8G / 纯 CPU 的容器上单问要 21 秒，
不可用；这里改成让已在线的聊天模型对候选段落批量打分，一次调用完成，
追加 2~4 秒就能把最相关的段落顶到前面。

只在 RAG_USE_LLM_RERANK=true 时由 pipeline 调用，失败时原样返回，不影响主链路。
"""

from __future__ import annotations

import json
import logging
import re
from typing import Dict, List, Optional, Sequence

from .schema import Passage

LOG = logging.getLogger(__name__)

_CANDIDATE_TMPL = "[{index}] {source}\n{body}"

PROMPT_TEMPLATE = """你是船舶设备手册的检索相关性判定员，只做打分，不做回答。

用户问题：{question}

候选资料（编号从 1 开始，每条截断到 {clip} 字）：
{candidates}

判定标准：
- 10 分：直接给出问题答案（同一种故障现象、同一部件、同一处置步骤）
- 7-9 分：强相关，包含答案的一部分或明确线索
- 4-6 分：同主题（同一系统/部件），但没答到点上
- 1-3 分：只是术语重合
- 0 分：无关

只输出 JSON，格式：{{"scores": [{{"i": 1, "s": 8}}, {{"i": 2, "s": 3}}]}}，必须覆盖全部 {count} 条，不要输出解释。"""


def _clip(text: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(value) <= limit:
        return value
    return value[:limit] + "…"


def _extract_json(text: str) -> Optional[dict]:
    raw = str(text or "")
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    raw = re.sub(r"<think.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        return json.loads(raw[start : end + 1])
    except Exception:
        return None


def parse_scores(text: str, expected: int) -> Dict[int, float]:
    """把模型输出解析成 {候选序号: 分数}，序号从 1 开始。"""
    data = _extract_json(text)
    if not isinstance(data, dict):
        return {}
    items = data.get("scores") or data.get("data") or []
    if not isinstance(items, list):
        return {}
    scores: Dict[int, float] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("i") or item.get("index") or 0)
            score = float(item.get("s") if item.get("s") is not None else item.get("score"))
        except (TypeError, ValueError):
            continue
        if 1 <= index <= expected:
            scores[index] = max(0.0, min(10.0, score))
    return scores


def build_prompt(question: str, passages: Sequence[Passage], clip: int = 360) -> str:
    blocks = []
    for index, passage in enumerate(passages, start=1):
        blocks.append(
            _CANDIDATE_TMPL.format(
                index=index,
                source=_clip(passage.source, 80),
                body=_clip(passage.text, clip),
            )
        )
    return PROMPT_TEMPLATE.format(
        question=_clip(question, 200),
        candidates="\n\n".join(blocks),
        clip=clip,
        count=len(passages),
    )


def rerank_passages(
    question: str,
    passages: Sequence[Passage],
    *,
    top_k: Optional[int] = None,
    clip: int = 360,
    provider: Optional[str] = None,
    model_name: Optional[str] = None,
    base_url: Optional[str] = None,
    api_key: Optional[str] = None,
    timeout: int = 45,
) -> List[Passage]:
    """按模型打分重排；任何异常都退回原顺序。"""
    items = list(passages)
    if len(items) < 2:
        return items[: top_k] if top_k else items

    try:
        from .model import build_chat_llm

        llm = build_chat_llm(
            provider=provider,
            model_name=model_name,
            base_url=base_url,
            api_key=api_key,
            temperature=0.0,
            max_tokens=600,
        )
        for attr in ("request_timeout", "timeout"):
            if hasattr(llm, attr):
                setattr(llm, attr, timeout)
        if hasattr(llm, "max_retries"):
            llm.max_retries = 0
        prompt = build_prompt(question, items, clip=clip)
        raw = llm.invoke(prompt)
        content = getattr(raw, "content", raw)
        scores = parse_scores(str(content), len(items))
    except Exception as exc:  # pragma: no cover - 网络/模型异常时静默降级
        LOG.warning("llm rerank failed, fallback to original order: %s", exc)
        return items[: top_k] if top_k else items

    if len(scores) < max(2, len(items) // 3):
        LOG.warning("llm rerank returned too few scores (%s/%s)", len(scores), len(items))
        return items[: top_k] if top_k else items

    ranked = sorted(
        enumerate(items, start=1),
        key=lambda pair: (-scores.get(pair[0], 0.0), pair[0]),
    )
    output: List[Passage] = []
    for index, passage in ranked:
        score = scores.get(index)
        if score is not None:
            payload = {"score": round(score / 10.0, 4)}
            if hasattr(passage, "model_copy"):
                passage = passage.model_copy(update=payload)
            else:  # pydantic v1 兼容
                passage = passage.copy(update=payload)
        output.append(passage)
    return output[: top_k] if top_k else output
