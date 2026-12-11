import re
from typing import List

from langchain_core.documents import Document

try:
    from langchain_community.retrievers import BM25Retriever
except Exception:  # pragma: no cover
    BM25Retriever = None


LATIN_RE = re.compile(r"[a-z0-9]+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]+")

# 手册用语与用户提问用语差别很大：用户说"冒黑烟"，手册写"排烟呈黑色"。
# 这里做轻量的领域同义扩展，只影响匹配，不改变任何输出内容。
QUERY_EXPANSIONS = (
    ("冒黑烟", "黑烟 排烟 烟色 燃烧不完全"),
    ("黑烟", "排烟 烟色"),
    ("白烟", "排烟 水汽"),
    ("蓝烟", "烧机油 窜油"),
    ("增压器", "涡轮增压器 涡轮 增压"),
    ("冷却液", "冷却水 淡水 防冻液"),
    ("冷却水", "冷却液 淡水"),
    ("机油", "润滑油 滑油 油压"),
    ("滑油", "机油 润滑油"),
    ("起动", "启动 开机"),
    ("启动", "起动 开机"),
    ("无法启动", "起动困难 不能起动 打不着"),
    ("过热", "温度过高 高温 过温 超温"),
    ("海水泵", "冷却水泵 海水泵组"),
    ("发电机", "辅机 发电机组"),
    ("跳闸", "断路器 保护动作 断电"),
    ("绝缘", "绝缘电阻 兆欧表 对地"),
    ("报警", "告警 声光报警 警报"),
    ("值班报警", "BNWAS 驾驶台值班 无人值班"),
    ("液压", "液压油 油压 油缸"),
    ("维护保养", "保养 检修 维护 更换周期"),
    ("检修", "维护保养 修理 检修周期"),
)


def expand_query(text: str) -> str:
    """为查询补上手册里的同义说法。"""
    value = str(text or "")
    extra = [alias for term, alias in QUERY_EXPANSIONS if term in value]
    if not extra:
        return value
    return value + " " + " ".join(extra)


def tokenize(text: str) -> List[str]:
    """中文按字二元组切分，英文/数字按连续串切分。

    原来的空格切分对中文等于零分词：整句会变成一个 token，BM25 分支形同虚设。

    Args:
        text: 输入文本。

    Returns:
        List[str]: 分词结果列表。
    """
    value = str(text or "").lower()
    if not value:
        return []
    if len(value) < 200:
        value = expand_query(value).lower()
    tokens: List[str] = LATIN_RE.findall(value)
    for run in CJK_RE.findall(value):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    return tokens


def build_bm25(chunks: List[dict]):
    """构建LangChain BM25Retriever，若依赖不可用返回None。

    Args:
        chunks: chunk列表。

    Returns:
        BM25Retriever | None: BM25检索器或None。
    """
    if BM25Retriever is None:
        return None
    docs = []
    for c in chunks:
        docs.append(
            Document(
                page_content=str(c.get("text", "") or ""),
                metadata={
                    "doc_id": str(c.get("doc_id", "") or ""),
                    "source": str(c.get("source", "") or ""),
                    "source_doc_id": str(c.get("source_doc_id", "") or ""),
                    "domain": str(c.get("domain", "") or ""),
                },
            )
        )
    if not docs:
        return None
    return BM25Retriever.from_documents(docs, preprocess_func=tokenize)
