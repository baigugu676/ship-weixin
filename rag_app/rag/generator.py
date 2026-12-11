from typing import Dict, Iterable, List, Optional
import re

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableWithMessageHistory
from langchain_core.messages import AIMessage, HumanMessage

from .schema import Passage
from .config import SETTINGS
from .model import build_chat_llm
from .store_history import get_history


USER_PROMPT_TEMPLATE = (
    "问题: {question}\n"
    "检索资料:\n{context}\n"
    "知识图谱三元组:\n{kg_context}\n"
    "请严格按系统规则输出。"
)


def get_system_prompt_text() -> str:
    return (
        "你是船舶装备故障诊断助手。你的唯一任务是基于检索资料与知识图谱三元组回答用户问题。\n"
        "\n"
        "硬性规则:\n"
        "1) 只使用输入证据推理，禁止编造，禁止使用外部信息补全关键结论。\n"
        "2) 输出保持简洁、结构化、口语化，输出关键要点，省略输出用于推理的资料展示，面向现场执行。\n"
        "3) 若资料中出现【结构化查询结果】，其中的数值、条数、日期、型号结论以它为准；"
        "手册段落用于解释机理、步骤与注意事项，两者冲突时以结构化结果为准。"
        "\n"
    )


def _is_domain_related(question: str) -> bool:
    text = str(question or "").strip().lower()
    if not text:
        return False
    if any(k.lower() in text for k in SETTINGS.domain_keywords):
        return True
    return bool(re.search(r"[A-Za-z]{2,}-\d+", text))


D2Q_SENTINEL = "[可能的问题]"


def strip_d2q(text: str) -> str:
    """去掉 doc2query 追加的问句尾巴（只影响 prompt，不影响引用展示）。"""
    value = str(text or "")
    index = value.find(D2Q_SENTINEL)
    return value if index < 0 else value[:index].rstrip()


def build_context_text(passages: List[Passage]) -> str:
    ctx = []
    for i, p in enumerate(passages[:10], start=1):
        cleaned = strip_d2q(p.text).replace("\n", " ")
        ctx.append(f"[资料{i}] {cleaned}")
    return "\n".join(ctx) if ctx else "无"


def build_kg_text(kg_triplets: List[Dict[str, str]]) -> str:
    rows = []
    for i, t in enumerate(kg_triplets[:8], start=1):
        head = str(t.get("head", "") or "")
        rel = str(t.get("relation", "") or "")
        tail = str(t.get("tail", "") or "")
        if head or rel or tail:
            rows.append(f"[图谱{i}] ({head}, {rel}, {tail})")
    return "\n".join(rows) if rows else "无"


def render_user_prompt_text(
    question: str, passages: List[Passage], kg_triplets: List[Dict[str, str]]
) -> str:
    return USER_PROMPT_TEMPLATE.format(
        question=question,
        context=build_context_text(passages),
        kg_context=build_kg_text(kg_triplets),
    )


def _entity_label(text: str) -> str:
    head = str(text or "").split("›")[0].split("::")[0].strip()
    return head.strip("《》").strip()


def _compact_row(line: str) -> str:
    """把「部件：X；型号：Y；…」压成主要信息，去掉年份等噪声列。"""
    parts = [item.strip() for item in str(line or "").split("；") if item.strip()]
    data = {}
    for part in parts:
        if "：" in part:
            key, value = part.split("：", 1)
            data[key.strip()] = value.strip()
    keep = ("部件", "型号", "典型问题", "现象", "影响等级", "处置措施", "建议备件", "备件")
    picked = [f"{key}：{data[key]}" for key in keep if data.get(key) and data[key] not in ("未记录", "无")]
    if not picked:
        return "；".join(parts[:4])
    return "；".join(picked[:4])



def _is_figure_noise(text: str) -> bool:
    """图注类块（大量零件字母、P 编号）没什么可读性，兜底时直接跳过。"""
    value = str(text or "")
    if not value:
        return True
    latin = sum(1 for ch in value if ch.isascii() and ch.isalpha())
    if latin / max(len(value), 1) > 0.30:
        return True
    if len(re.findall(r"P\d{6,}", value)) >= 2:
        return True
    cjk = sum(1 for ch in value if "\u4e00" <= ch <= "\u9fff")
    return cjk / max(len(value), 1) < 0.45

def _clean_snippet(text: str, limit: int = 260) -> str:
    cleaned = strip_d2q(text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:limit].rstrip("，,；;、") + ("…" if len(cleaned) > limit else "")


def extractive_answer(
    question: str, passages: List[Passage], kg_triplets: List[Dict[str, str]]
) -> str:
    """模型不可用时的兜底回答：按「型号库结果 / 手册依据」分段，去掉 SQL 与问句噪声。"""
    structured = [p for p in passages if str(p.doc_id).startswith("sql::")]
    docs = [p for p in passages if not str(p.doc_id).startswith("sql::")]
    lines: List[str] = []
    if structured:
        body = str(structured[0].text or "").splitlines()
        rows = [
            line.strip()
            for line in body
            if line.strip()
            and not line.startswith("SQL:")
            and not line.startswith("SQL：")
            and not line.startswith("【")
            and "命中" not in line
        ]
        summary = next((line for line in rows if line.startswith("返回")), "")
        lines.append("一、型号知识库查询结果" + (f"（{summary.replace('返回', '').strip()}）" if summary else ""))
        for line in rows:
            if line == summary:
                continue
            trimmed = re.sub(r"^\d+\.\s*", "", line)
            lines.append(f"· {_compact_row(trimmed)}")
        lines.append("")
    if docs:
        lines.append("二、手册依据")
        seen = set()
        for passage in docs[:6]:
            source = _entity_label(str(passage.doc_id) or passage.source)
            if source in seen:
                continue
            snippet = _clean_snippet(passage.text)
            if not snippet or _is_figure_noise(snippet):
                continue
            seen.add(source)
            lines.append(f"· 【{source}】{snippet}")
            if len(seen) >= 3:
                break
        lines.append("")
    if not lines:
        return "没有检索到可用资料，换个说法再问一次试试。"
    lines.append("> 模型服务暂不可用，以上为检索原文摘录，未经改写。")
    return "\n".join(lines).strip()


def _build_context(passages: List[Passage]) -> str:
    """构造用于LLM的上下文文本。"""
    return build_context_text(passages)


def _build_prompt() -> ChatPromptTemplate:
    """构造用于LLM的结构化提示词模板。"""
    system_prompt = get_system_prompt_text()
    user_prompt = USER_PROMPT_TEMPLATE
    return ChatPromptTemplate.from_messages(
        [
            ("system", system_prompt),
            MessagesPlaceholder(variable_name="history", optional=True),
            ("human", user_prompt),
        ]
    )


def _friendly_llm_error_text(exc: Exception, llm_model: Optional[str]) -> str:
    raw = str(exc or "").strip()
    text = raw.lower()
    model_name = (llm_model or SETTINGS.llm_model_name or "").strip() or "当前模型"
    if SETTINGS.llm_provider != "ollama" and "ollama" not in text:
        return ""

    if (
        ("model" in text and "not found" in text)
        or "pull" in text
        or "manifest" in text
    ) and "ollama" in text:
        return (
            "当前本地未找到 Ollama 模型，已切换为提示模式。\n"
            f"请先在本机执行：ollama pull {model_name}\n"
            "模型下载完成后，刷新页面或重试提问即可。"
        )

    if (
        "connection refused" in text
        or "failed to connect" in text
        or "max retries exceeded" in text
        or "timed out" in text
        or "cannot connect" in text
    ):
        return (
            "当前无法连接到 Ollama 服务，已切换为提示模式。\n"
            "请先启动 Ollama（可执行：ollama serve），并确认地址可访问："
            f"{SETTINGS.llm_base_url}\n"
            "服务可用后，刷新页面或重试提问即可。"
        )

    return ""


def generate_answer(
    question: str,
    passages: List[Passage],
    kg_triplets: List[Dict[str, str]],
    use_llm: bool = True,
    use_history: bool = True,
    session_id: str = "default",
    llm_provider: Optional[str] = None,
    llm_model: Optional[str] = None,
    llm_api_key: Optional[str] = None,
    llm_api_base: Optional[str] = None,
) -> str:
    """根据配置选择LLM或抽取式策略生成答案。

    Args:
        question: 用户问题文本。
        passages: 检索到的片段列表。
        kg_triplets: 知识图谱三元组列表。
        use_llm: 是否启用LLM生成。

    Returns:
        str: 生成的答案文本。
    """
    # if not _is_domain_related(question):
    #     return "与本系统内容无关，请重新输入"

    if use_llm:
        context_text = _build_context(passages)
        kg_context_text = build_kg_text(kg_triplets)
        prompt = _build_prompt()
        try:
            llm = build_chat_llm(
                provider=llm_provider,
                model_name=llm_model,
                base_url=llm_api_base,
                api_key=llm_api_key,
            )
            chain = prompt | llm
            if use_history and SETTINGS.use_history:
                chain = RunnableWithMessageHistory(
                    chain,
                    lambda sid: get_history(sid),
                    input_messages_key="question",
                    history_messages_key="history",
                )
                response = chain.invoke(
                    {
                        "question": question,
                        "context": context_text,
                        "kg_context": kg_context_text,
                    },
                    config={"configurable": {"session_id": session_id}},
                )
            else:
                response = chain.invoke(
                    {
                        "question": question,
                        "context": context_text,
                        "kg_context": kg_context_text,
                    }
                )
            print("[llm] provider=ollama status=ok")
            return str(getattr(response, "content", response)).strip()
        except Exception as exc:
            print(f"[llm] provider=ollama status=fallback error={type(exc).__name__}")
            friendly = _friendly_llm_error_text(exc, llm_model)
            if friendly:
                return friendly
            return extractive_answer(question, passages, kg_triplets)
    if not use_llm:
        print("[llm] provider=none status=disabled")
    return extractive_answer(question, passages, kg_triplets)


def stream_answer(
    question: str,
    passages: List[Passage],
    kg_triplets: List[Dict[str, str]],
    use_llm: bool = True,
    use_history: bool = True,
    session_id: str = "default",
    llm_provider: Optional[str] = None,
    llm_model: Optional[str] = None,
    llm_api_key: Optional[str] = None,
    llm_api_base: Optional[str] = None,
) -> Iterable[str]:
    if use_llm:
        context_text = _build_context(passages)
        kg_context_text = build_kg_text(kg_triplets)
        prompt = _build_prompt()
        try:
            llm = build_chat_llm(
                provider=llm_provider,
                model_name=llm_model,
                base_url=llm_api_base,
                api_key=llm_api_key,
            )
            chain = prompt | llm
            stream_input = {
                "question": question,
                "context": context_text,
                "kg_context": kg_context_text,
            }
            history = None
            if use_history and SETTINGS.use_history:
                history = get_history(session_id)
                stream_input["history"] = list(history.messages)
            pieces: List[str] = []
            for chunk in chain.stream(stream_input):
                token = str(getattr(chunk, "content", chunk) or "")
                if not token:
                    continue
                pieces.append(token)
                yield token
            if history is not None:
                final_text = "".join(pieces).strip()
                if final_text:
                    history.add_messages([HumanMessage(content=question), AIMessage(content=final_text)])
            print("[llm] provider=ollama status=stream_ok")
            return
        except Exception as exc:
            print(
                f"[llm] provider=ollama status=stream_fallback error={type(exc).__name__}"
            )
            friendly = _friendly_llm_error_text(exc, llm_model)
            if friendly:
                yield friendly
                return
    else:
        print("[llm] provider=none status=disabled")
    yield extractive_answer(question, passages, kg_triplets)
