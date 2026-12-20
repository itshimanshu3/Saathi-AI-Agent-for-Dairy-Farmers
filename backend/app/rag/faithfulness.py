"""Lightweight faithfulness check: is each answer sentence supported by the retrieved sources?

A sentence counts as supported when at least ``threshold`` of its content words (after
removing stop words and Hinglish glue words) appear in one retrieved chunk. This is a
cheap, deterministic proxy suitable for CI; an LLM judge can replace it when a key exists.
"""

from __future__ import annotations

import re

from app.rag.retriever import tokenize

SKIP = {"vet", "1962", "helpline", "call", "karein", "kripya", "dhyan", "rakhein", "aap", "please", "ji"}


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?।])\s+|\n+", text)
    return [p.strip(" -•\t") for p in parts if len(tokenize(p)) >= 3]


def support(sentence: str, contexts: list[str], threshold: float = 0.6) -> tuple[bool, float]:
    toks = [t for t in tokenize(sentence) if t not in SKIP]
    if not toks:
        return True, 1.0
    best = 0.0
    for ctx in contexts:
        ctoks = set(tokenize(ctx))
        best = max(best, sum(1 for t in toks if t in ctoks) / len(toks))
    return best >= threshold, best


def faithfulness(answer: str, contexts: list[str], threshold: float = 0.6) -> dict:
    sents = sentences(answer)
    if not sents:
        return {"score": 1.0, "supported": 0, "total": 0, "unsupported": []}
    results = [(s, *support(s, contexts, threshold)) for s in sents]
    ok = [r for r in results if r[1]]
    return {"score": round(len(ok) / len(results), 3), "supported": len(ok), "total": len(results),
            "unsupported": [r[0] for r in results if not r[1]]}
