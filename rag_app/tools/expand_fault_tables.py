"""把手册里的「症状 → 故障编号」表和「编号 → 原因」清单拼成可直接命中的条目。

原始 markdown 里两者是分开的：表格只写「排气黑烟 | 19」，编号含义在几十行之后的
列表里。切块后它们必然分家，检索只能看到「19」看不到含义——于是模型答「资料未给出
编号 19 的含义」。这里把每一行症状展开成完整句子，作为额外的 chunk 追加进语料。
"""

import json
import os
import re
import sys

sys.path.insert(0, os.getcwd())

DOC_DIR = "data/docs"
CHUNKS = "data/KG/chunks/chunks.json"

ROW_RE = re.compile(r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>", re.S)
TAG_RE = re.compile(r"<[^>]+>")
NUM_LIST_RE = re.compile(r"^#*\s*(\d{1,2})\s+(.+)$")
CJK_NUM_RE = re.compile(r"^(\d{1,2})([\u4e00-\u9fff（(].*)$")


def strip_tags(text):
    return re.sub(r"\s+", " ", TAG_RE.sub(" ", text)).strip()


def parse_numbered(lines, start, end):
    """从 start 行往后解析「编号 原因」条目，遇到下一个 ### 章节或空窗结束。"""
    causes = {}
    current = None
    for line in lines[start:end]:
        raw = line.strip()
        if not raw or raw.startswith("<!--"):
            continue
        match = NUM_LIST_RE.match(raw)
        if not match:
            match = CJK_NUM_RE.match(raw)
            if match:
                num = int(match.group(1))
                current = num
                causes[num] = match.group(2).strip()
                continue
        else:
            num = int(match.group(1))
            current = num
            causes[num] = match.group(2).strip()
            continue
        if raw.startswith("#"):
            if current is not None:
                break
            continue
        if current is None:
            continue
        body = raw.lstrip("-•· ").strip()
        if not body:
            continue
        causes[current] = f"{causes[current]}；{body}" if causes.get(current) else body
    return causes


def main():
    chunks = json.load(open(CHUNKS, encoding="utf-8"))
    existing = {c["chunk_id"] for c in chunks}
    added = []

    for name in sorted(os.listdir(DOC_DIR)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(DOC_DIR, name)
        text = open(path, encoding="utf-8", errors="ignore").read()
        if "症状和可能的原因" not in text or "<td>" not in text:
            continue
        lines = text.splitlines()
        doc_id = name[:-3]

        for index, line in enumerate(lines):
            if re.sub(r"^#+\s*", "", line).strip() != "症状和可能的原因":
                continue
            table_html = "\n".join(lines[index : index + 400])
            table_html = table_html.split("<!--")[0]
            rows = ROW_RE.findall(table_html)
            if not rows:
                continue
            causes = parse_numbered(lines, index, min(index + 900, len(lines)))
            if len(causes) < 5:
                continue
            for symptom_raw, numbers_raw in rows:
                symptom = strip_tags(symptom_raw)
                numbers = [int(n) for n in re.findall(r"\d+", numbers_raw)]
                if not symptom or not numbers:
                    continue
                resolved = []
                for num in numbers:
                    cause = causes.get(num)
                    if cause:
                        resolved.append(f"{num} {cause}")
                if not resolved:
                    continue
                body = (
                    f"《{doc_id}》 › 故障查寻：{symptom}\n"
                    f"对应故障原因编号 {'、'.join(str(n) for n in numbers)}。\n"
                    "具体含义：" + "；".join(resolved) + "。"
                )
                chunk_id = f"{doc_id}::symptom_{len(added)}"
                if chunk_id in existing:
                    continue
                added.append(
                    {
                        "doc_id": doc_id,
                        "chunk_id": chunk_id,
                        "chunk_index": 10000 + len(added),
                        "text": body,
                        "source": "fault_symptom_table",
                        "section": f"故障查寻 › {symptom}",
                        "char_count": len(body),
                    }
                )
            break

    chunks.extend(added)
    json.dump(chunks, open(CHUNKS, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"新增 {len(added)} 条症状条目，语料共 {len(chunks)} 块")
    for item in added[:5]:
        print("-", item["text"][:150].replace("\n", " "))


if __name__ == "__main__":
    main()
