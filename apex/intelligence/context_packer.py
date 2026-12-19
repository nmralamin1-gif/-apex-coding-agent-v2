"""Budgeted, source-attributed code context packing."""
from dataclasses import dataclass

@dataclass(frozen=True)
class ContextChunk:
    path: str
    start_line: int
    end_line: int
    text: str
    score: int = 0

class ContextPacker:
    def __init__(self, max_chars=24000, max_chunks=20):
        self.max_chars=max(32,int(max_chars)); self.max_chunks=max(1,int(max_chunks))

    def pack(self, chunks, query=None):
        if not isinstance(chunks, list): raise ValueError('chunks must be a list')
        needle=(query or '').lower().strip()
        normalized=[]; seen=set()
        for raw in chunks:
            if isinstance(raw, ContextChunk): item=raw
            elif isinstance(raw, dict): item=ContextChunk(**raw)
            else: continue
            if not item.path or item.start_line < 1 or item.end_line < item.start_line: continue
            key=(item.path,item.start_line,item.end_line)
            if key in seen: continue
            seen.add(key)
            score=int(item.score)
            if needle:
                body=item.text.lower()
                score += 100 if needle in body else 0
                score += 30 if needle in item.path.lower() else 0
            normalized.append((score,item))
        normalized.sort(key=lambda x:(-x[0],x[1].path,x[1].start_line))
        output=[]; used=0; truncated=False
        for score,item in normalized:
            if len(output)>=self.max_chunks: truncated=True; break
            header=f"\n### {item.path}:{item.start_line}-{item.end_line}\n"
            remaining=self.max_chars-used-len(header)
            if remaining<=0: truncated=True; break
            body=item.text
            if len(body)>remaining:
                body=body[:remaining]; truncated=True
            if not body: continue
            output.append({'path':item.path,'start_line':item.start_line,'end_line':item.end_line,'score':score,'text':body})
            used += len(header)+len(body)
            if truncated: break
        return {'chunks':output,'text':'\n'.join(f"### {x['path']}:{x['start_line']}-{x['end_line']}\n{x['text']}" for x in output),'total_chars':used,'truncated':truncated,'included':len(output)}
