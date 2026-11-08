"""Deterministic repair: the closest valid pill to the curator's choice.

Depth-first search over candidates in preference order (curator's picks first, in its
order, then the rest by score), include-first, pruning branches that already exceed 60
minutes, 2 items per source or 1 paper. A selection is accepted only when the validator
says so, so the result is correct by construction. Soft rules (format mix) are tried
first; when no selection satisfies them, hard rules alone are used.
"""

from collections import Counter
from collections.abc import Mapping, Sequence

from agents.curator.candidates import Candidate
from agents.validator.rules import (
    MAX_MINUTES,
    MAX_PAPERS,
    MAX_PER_SOURCE,
    MIN_MINUTES,
    validate,
)

NODE_BUDGET = 50_000


class _ExhaustedError(Exception):
    pass


def _search(
    order: Sequence[Candidate],
    candidates: Mapping[int, Candidate],
    *,
    preferred: int,
    with_soft: bool,
) -> list[int] | None:
    """`preferred`: how many leading entries of `order` are the curator's picks."""
    nodes = 0

    def acceptable(ids: list[int]) -> bool:
        return not any(v.hard or with_soft for v in validate(ids, candidates))

    def dfs(
        index: int, chosen: list[int], total: int, sources: Counter[str], papers: int
    ) -> list[int] | None:
        nonlocal nodes
        nodes += 1
        if nodes > NODE_BUDGET:
            raise _ExhaustedError
        # Decide on every curator pick before accepting, so none is dropped needlessly.
        if index >= preferred and total >= MIN_MINUTES and acceptable(chosen):
            return chosen
        if index == len(order):
            return None
        c = order[index]
        fits = (
            total + c.minutes <= MAX_MINUTES
            and sources[c.source] < MAX_PER_SOURCE
            and (c.format != "paper" or papers < MAX_PAPERS)
            and c.url.startswith("https://")
        )
        if fits:
            sources[c.source] += 1
            found = dfs(
                index + 1,
                [*chosen, c.id],
                total + c.minutes,
                sources,
                papers + (c.format == "paper"),
            )
            sources[c.source] -= 1
            if found is not None:
                return found
        return dfs(index + 1, chosen, total, sources, papers)

    try:
        return dfs(0, [], 0, Counter(), 0)
    except _ExhaustedError:
        return None


def repair(selected: Sequence[int], candidates: Mapping[int, Candidate]) -> list[int] | None:
    """Valid selection (hard rules always; soft ones when possible), or None."""
    preferred = [candidates[i] for i in dict.fromkeys(selected) if i in candidates]
    preferred_ids = {c.id for c in preferred}
    rest = sorted(
        (c for c in candidates.values() if c.id not in preferred_ids),
        key=lambda c: (-c.score, c.id),
    )
    order = [*preferred, *rest]
    for with_soft in (True, False):
        found = _search(order, candidates, preferred=len(preferred), with_soft=with_soft)
        if found is not None:
            return found
    return None
