import os
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
"""结构化查询分支：模型生成 SQL → 只读执行 → 结果并入检索上下文。

设计要点：
1. 只有带型号/统计/参数意图的问题才进这个分支，避免每条问题都多一次 LLM 调用；
2. SQL 结果不是当成第四路向量去算分（分数空间不可比），而是置顶占位 + 用结果里的
   部件/型号做一次术语回流检索，把手册段落拉上来；
3. 任何异常都吞掉并返回 None，保证主链路不会因为查库失败而 500。
"""

from typing import Dict, List, Optional
import logging
import os

from .schema import Passage, RetrievedContext

logger = logging.getLogger(__name__)

ROW_LIMIT = 12
MAX_TERMS = 4
TERM_TOP_K = 3

# auto: 只对型号/统计类问题走 SQL；always: 每题都先出 SQL；off: 关闭该分支
MODE = str(os.getenv("RAG_SQL_BRANCH_MODE", "auto") or "auto").strip().lower()

# 统计 / 参数 / 时间窗 / 运维动作类提示词
_DATA_HINTS = (
    "多少", "几个", "几次", "多久", "几号", "几天", "哪个", "哪些", "哪种", "排行",
    "最多", "最少", "最近", "上个月", "上月", "本月", "今年", "去年", "上周", "统计",
    "次数", "参数", "功率", "转速", "压力", "温度", "型号", "编号", "备件", "间隔",
    "额定", "排量", "日期", "时间", "上次", "下次", "有没有", "是否", "记录", "台账",
)

# 领域名词 / 部件名，避免把“今天的温度是多少”这类闲聊送进设备库
_TABLE_HINTS = (
    "设备", "型号", "系统", "主机", "辅机", "柴油机", "发动机", "泵", "阀", "缸",
    "发电机", "电动机", "空压机", "增压器", "滤器", "滤清器", "冷却器", "热交换器",
    "液压", "电气", "报警", "故障", "检修", "保养", "维护", "操舵", "气动", "燃油",
    "滑油", "冷却", "监测", "轴承", "密封", "皮带", "叶轮", "活塞", "喷油",
    "调速器", "断路器", "接触器", "继电器", "传感器", "控制器", "控制单元",
    "配电板", "应急电源", "舵机", "机舱",
)

# 纯手册原理类问题：只有在没有命中任何库内词条时才拦下，避免白跑一次 SQL
_MANUAL_ONLY_HINTS = (
    "原理", "工作过程", "工作原理", "定义", "是什么东西", "由哪些组成", "结构组成",
)

_QUESTION_HINTS = (
    "吗", "？", "?", "怎么", "如何", "为什么", "什么", "哪", "多少", "是否",
    "能不能", "可以", "需要", "应该",
)

_VOCAB: Optional[set] = None


def _load_vocab() -> set:
    """把设备库里出现过的部件名/型号/故障码/系统名/现象词读进内存，作为高置信触发词表。"""
    global _VOCAB
    if _VOCAB is not None:
        return _VOCAB
    words: set = set()
    try:
        import sqlite3
        from pathlib import Path as _Path

        db = _Path(__file__).resolve().parent.parent / "data" / "equipment.db"
        if db.is_file():
            conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
            try:
                for sql in (
                    "SELECT component, model, fault_code, system_name, symptom FROM v_system_faults",
                    "SELECT name, code FROM equipment",
                ):
                    for row in conn.execute(sql):
                        for value in row:
                            token = str(value or "").strip()
                            if not token:
                                continue
                            words.add(token)
                            # 现象字段是“油温高、油液乳化”这种短句，拆成短语入表
                            for part in token.replace("，", "、").replace(",", "、").split("、"):
                                part = part.strip()
                                if 2 <= len(part) <= 12:
                                    words.add(part)
            finally:
                conn.close()
    except Exception as exc:  # pragma: no cover
        logger.warning("设备词表加载失败，退化为关键词判断: %s", exc)
    _VOCAB = words
    return _VOCAB


def _vocab_hit(text: str) -> bool:
    for word in _load_vocab():
        if len(word) >= 2 and word in text:
            return True
    return False


def structured_intent(question: str) -> bool:
    """判断问题是否值得走一次 Text-to-SQL（放宽版）。"""
    text = str(question or "").strip()
    if not text:
        return False
    if MODE == "off":
        return False
    if MODE == "always":
        return True

    try:
        from equipment_query import codes_in, models_in

        if codes_in(text):
            return True
        if models_in(text):
            return True
    except Exception:  # pragma: no cover - 设备库不可用时退化为关键词判断
        pass

    # 1) 命中设备库真实词条（部件名/型号/故障码/系统名/现象）→ 高置信，直接走 SQL
    if _vocab_hit(text):
        return True

    has_data = any(hint in text for hint in _DATA_HINTS)
    has_table = any(hint in text for hint in _TABLE_HINTS)
    if has_data and has_table:
        return True

    # 2) 纯手册原理类问题，没命中词条就别浪费一次 LLM
    if any(hint in text for hint in _MANUAL_ONLY_HINTS) and not has_data:
        return False

    # 3) 领域词 + 疑问语气，也放进来（例如“海水泵怎么保养”）
    return has_table and any(hint in text for hint in _QUESTION_HINTS)


def _render_rows(result: Dict) -> str:
    rows = list(result.get("rows") or [])
    columns = list(result.get("columns") or (list(rows[0].keys()) if rows else []))
    suffix = "，已截断" if result.get("truncated") else ""
    lines = [f"【型号知识库命中 {len(rows)} 条（SQL 只读校验通过{suffix}）】"]
    for index, row in enumerate(rows[:ROW_LIMIT], start=1):
        cells = [
            f"{name}：{row.get(name) if row.get(name) is not None else '未记录'}"
            for name in columns
        ]
        lines.append(f"{index}. " + "；".join(cells))
    sql_text = str(result.get("sql") or "").strip()
    if sql_text:
        lines.append("")
        lines.append(f"SQL：{sql_text}")
    return "\n".join(lines)


def _extract_terms(result: Dict) -> List[str]:
    terms: List[str] = []
    for row in list(result.get("rows") or [])[:ROW_LIMIT]:
        for key in ("component", "model", "system_name", "部件", "型号", "系统名称"):
            value = str(row.get(key) or "").strip()
            if value and value not in terms:
                terms.append(value)
    return terms[:MAX_TERMS]


def structured_lookup(question: str) -> Optional[Dict]:
    """生成并执行只读 SQL；无意图、无结果或异常时返回 None。"""
    if not structured_intent(question):
        return None
    try:
        from equipment_query import query_equipment
    except Exception as exc:  # pragma: no cover
        logger.warning("结构化分支不可用: %s", exc)
        return None
    timeout = float(os.getenv("RAG_SQL_BRANCH_TIMEOUT", "8") or 8)
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(
                lambda: query_equipment(question, use_llm=True)
            ).result(timeout=timeout)
    except FutureTimeoutError:
        logger.warning("结构化查询超时 %.1fs，本次跳过 SQL 分支", timeout)
        return None
    except Exception as exc:
        logger.warning("结构化查询失败: %s", exc)
        return None
    # query_equipment 把 SQL 明细放在 sql_result 里，外层是回答结构。
    detail = result.get("sql_result") or result
    rows = list(detail.get("rows") or [])
    if not rows:
        return None
    text = _render_rows(detail)
    meta = result.get("meta") or {}
    return {
        "text": text,
        "sql": str(detail.get("sql") or "").strip(),
        "row_count": len(rows),
        "tables": list(detail.get("queried_tables") or []),
        "terms": _extract_terms(detail),
        "generated_by": str(meta.get("generated_by") or ""),
        "passage": Passage(
            doc_id="sql::structured", text=text, source="型号库", score=1.0
        ),
    }


def merge_into_context(
    context: RetrievedContext, structured: Dict, bm25, term_top_k: int = TERM_TOP_K
) -> RetrievedContext:
    """结构化结果置顶 + 术语回流，再拼上原有检索段落。"""
    passages: List[Passage] = [structured["passage"]]
    seen = {structured["passage"].doc_id}
    terms = structured.get("terms") or []
    if terms and bm25 is not None:
        try:
            docs = list(bm25.invoke(" ".join(terms)))[:term_top_k]
        except Exception as exc:  # pragma: no cover
            logger.warning("术语回流检索失败: %s", exc)
            docs = []
        for index, doc in enumerate(docs):
            metadata = getattr(doc, "metadata", None) or {}
            doc_id = str(metadata.get("doc_id") or f"term::{index}")
            if doc_id in seen:
                continue
            seen.add(doc_id)
            passages.append(
                Passage(
                    doc_id=doc_id,
                    text=str(getattr(doc, "page_content", "") or ""),
                    source="术语回流",
                    score=round(0.9 - 0.1 * index, 2),
                )
            )
    for passage in context.passages:
        if passage.doc_id in seen:
            continue
        seen.add(passage.doc_id)
        passages.append(passage)
    return RetrievedContext(passages=passages)
