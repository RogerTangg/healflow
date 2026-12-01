"""Token counting for compression statistics.

Uses tiktoken's `o200k_base` encoding as a provider-neutral yardstick. Claude
uses its own tokenizer, so absolute counts are approximate; the *ratio*
between raw HTML and distilled AXTree is what the experiments compare.
LLM usage billed per call is taken from the API response, not from here.
"""

from functools import lru_cache

import tiktoken

ENCODING_NAME = "o200k_base"


@lru_cache(maxsize=1)
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding(ENCODING_NAME)


def warm_up() -> None:
    """Load the vocabulary now (it may be downloaded on first use) instead of
    during the first healed step."""
    _encoding()


def count_tokens(text: str) -> int:
    return len(_encoding().encode(text, disallowed_special=()))
