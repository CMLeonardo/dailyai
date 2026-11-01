"""Reading-time estimate for text items (~230 words per minute)."""

import math
import re

WORDS_PER_MINUTE = 230
# Below this, feed text is likely just a summary, not the article.
SHORT_TEXT_WORDS = 150


def word_count(text: str | None) -> int:
    return len(re.findall(r"\w+", text or ""))


def reading_minutes(words: int) -> int:
    return max(1, math.ceil(words / WORDS_PER_MINUTE))


def is_short(text: str | None) -> bool:
    return word_count(text) < SHORT_TEXT_WORDS
