"""按 Markdown 小节分段，保留来源位置；长段落使用有限重叠。"""
import re

CHUNK_VERSION = 'markdown-section-v1'


def chunk_document(doc: dict, size: int = 360, overlap: int = 60) -> list[dict]:
    if size <= overlap or overlap < 0:
        raise ValueError('分段长度必须大于重叠长度')
    content = doc['content']
    headings = list(re.finditer(r'^#{1,6}\s+(.+)$', content, re.MULTILINE))
    boundaries = sorted(set([0, len(content)] + [match.start() for match in headings]))
    chunks = []
    for start, end in zip(boundaries, boundaries[1:]):
        heading = next((m.group(1).strip() for m in headings if m.start() == start), '正文')
        cursor = start
        while cursor < end:
            stop = min(cursor + size, end)
            raw = content[cursor:stop]
            text = raw.strip()
            if text:
                offset = cursor + len(raw) - len(raw.lstrip())
                chunks.append({'id': f"{doc['id']}:v{doc['version']}:{len(chunks)}",
                               'document_id': doc['id'], 'version': doc['version'],
                               'ordinal': len(chunks), 'heading': heading,
                               'text': text, 'start': offset, 'end': offset + len(text)})
            if stop == end:
                break
            cursor = stop - overlap
    return chunks
