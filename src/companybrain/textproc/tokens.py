"""A fast, offline token estimate.

Budgets only need to be approximately right, so this avoids shipping a tokenizer: roughly four characters per token
for alphabetic scripts (the usual rule of thumb for English BPE vocabularies) and one token per character for
Chinese, Japanese and Korean, where BPE vocabularies spend about a token per character.
"""

from __future__ import annotations

import math
import re

_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\uf900-\ufaff]")

#: Tokens a numbered passage header ("[12] Title · p.3 · Section") adds on top of its text.
PASSAGE_OVERHEAD = 14


def estimate_tokens(text: str) -> int:
    """Approximate token count of ``text`` (0 for an empty string)."""
    if not text:
        return 0
    cjk = len(_CJK.findall(text))
    return cjk + math.ceil((len(text) - cjk) / 4)
