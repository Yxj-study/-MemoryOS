from __future__ import annotations

import re

from rank_bm25 import BM25Okapi


class BM25Index:
    """CJK + English hybrid lexical BM25 index rebuilt dynamically from active/filtered memories."""

    @staticmethod
    def tokenize(text: str) -> list[str]:
        t = text.lower().strip()
        tokens = re.findall(r"[a-z0-9_]+", t)
        cjk = re.findall(r"[\u4e00-\u9fff]", t)
        tokens.extend(cjk)
        tokens.extend(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
        return tokens or ["<empty>"]

    def search(self, query: str, docs: list[tuple[str, str]], top_k: int = 20) -> list[tuple[str, float]]:
        if not docs:
            return []
        ids = [d[0] for d in docs]
        corpus = [self.tokenize(d[1]) for d in docs]
        bm25 = BM25Okapi(corpus)
        q_tokens = self.tokenize(query)
        scores = bm25.get_scores(q_tokens)
        ranked = sorted(zip(ids, [float(s) for s in scores]), key=lambda x: x[1], reverse=True)
        return [(mid, sc) for mid, sc in ranked[:top_k] if sc > 0.0]
