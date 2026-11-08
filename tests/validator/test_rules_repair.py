import itertools
import random

import pytest

from agents.curator.candidates import Candidate
from agents.validator.repair import repair
from agents.validator.rules import hard_violations, validate

_ids = itertools.count(1)


def cand(
    minutes: int,
    *,
    topic: str = "ai_agents",
    source: str | None = None,
    fmt: str = "text",
    score: float = 5.0,
    url: str | None = None,
) -> Candidate:
    i = next(_ids)
    return Candidate(
        id=i,
        title=f"Item {i}",
        url=url or f"https://example.com/{i}",
        source=source or f"source-{i}",
        format=fmt,
        minutes=minutes,
        topic=topic,
        level="intermediate",
        language="en",
        score=score,
        summary="Resumo.",
    )


def pool(*cs: Candidate) -> dict[int, Candidate]:
    return {c.id: c for c in cs}


def codes(ids: list[int], candidates: dict[int, Candidate]) -> set[str]:
    return {v.code for v in validate(ids, candidates)}


def balanced() -> dict[int, Candidate]:
    return pool(
        cand(12, topic="ai_agents", fmt="video"),
        cand(10, topic="ai_evolution"),
        cand(10, topic="software_engineering"),
        cand(8, topic="emerging_methods"),
    )


def test_balanced_pill_is_valid() -> None:
    c = balanced()
    assert validate(list(c), c) == []


@pytest.mark.parametrize(("minutes", "code"), [(10, "too_short"), (70, "too_long")])
def test_total_time_bounds(minutes: int, code: str) -> None:
    c = pool(cand(minutes))
    assert code in codes(list(c), c)


def test_topic_share_over_40_percent() -> None:
    c = pool(
        cand(20, topic="ai_agents"), cand(5, topic="ai_evolution"), cand(10, topic="ai_agents")
    )
    assert "topic_share" in codes(list(c), c)


def test_more_than_two_items_from_one_source() -> None:
    c = pool(*(cand(8, source="reddit", topic=t) for t in ("a", "b", "c")), cand(10, topic="d"))
    assert "per_source" in codes(list(c), c)


def test_two_papers() -> None:
    c = pool(cand(30, fmt="paper", topic="a"), cand(30, fmt="paper", topic="b"))
    assert "papers" in codes(list(c), c)


def test_unknown_or_repeated_items() -> None:
    c = balanced()
    assert "unknown_item" in codes([*c, 99999], c)
    first = next(iter(c))
    assert "duplicate_item" in codes([*c, first], c)


def test_mix_is_soft_and_only_when_material_exists() -> None:
    texts_only = pool(*(cand(10, topic=t) for t in ("a", "b", "c", "d")))
    assert validate(list(texts_only), texts_only) == []  # no video available: no demand
    with_video = pool(*(cand(10, topic=t) for t in ("a", "b", "c", "d")), cand(15, fmt="video"))
    text_ids = [i for i, x in with_video.items() if x.format == "text"]
    violations = validate(text_ids, with_video)
    assert [v.code for v in violations] == ["mix_video"]
    assert not violations[0].hard


def test_invalid_link_is_hard() -> None:
    c = pool(cand(12, url="http://insecure.example.com"), cand(10, topic="b"), cand(10, topic="c"))
    assert "link" in codes(list(c), c)


def test_repair_keeps_curator_choice_when_it_is_valid() -> None:
    c = balanced()
    assert repair(list(c), c) == list(c)


def test_repair_drops_only_what_breaks_the_rules() -> None:
    keep = [cand(12, topic="a", fmt="video"), cand(10, topic="b"), cand(10, topic="c")]
    second_paper = cand(30, topic="d", fmt="paper", score=1)
    first_paper = cand(20, topic="e", fmt="paper", score=2)
    c = pool(*keep, first_paper, second_paper)
    fixed = repair([k.id for k in keep] + [first_paper.id, second_paper.id], c)
    assert fixed is not None
    assert [k.id for k in keep] == fixed[:3]  # curator picks kept, in its order
    assert second_paper.id not in fixed


def test_repair_fixes_a_bad_choice() -> None:
    c = pool(
        cand(25, topic="ai_agents", source="reddit", score=9),
        cand(25, topic="ai_agents", source="reddit", score=8),
        cand(20, topic="ai_agents", source="reddit", score=7),
        cand(10, topic="ai_evolution", score=6),
        cand(12, topic="software_engineering", fmt="video", score=6),
        cand(9, topic="emerging_methods", score=5),
    )
    fixed = repair(list(c), c)
    assert fixed is not None
    assert hard_violations(fixed, c) == []


def test_repair_returns_none_without_enough_material() -> None:
    c = pool(cand(5), cand(6))
    assert repair(list(c), c) is None


def test_repair_prefers_soft_rules_when_possible() -> None:
    c = pool(
        *(cand(10, topic=t, score=9) for t in ("a", "b", "c", "d")),
        cand(12, topic="e", fmt="video", score=1),
    )
    fixed = repair([], c)
    assert fixed is not None
    assert any(c[i].format == "video" for i in fixed)
    assert validate(fixed, c) == []


def test_repair_property_on_random_pools() -> None:
    rng = random.Random(20261103)
    topics = [
        "ai_evolution",
        "ai_agents",
        "software_engineering",
        "software_development",
        "emerging_methods",
    ]
    for _ in range(300):
        c = pool(
            *(
                cand(
                    rng.randint(1, 35),
                    topic=rng.choice(topics),
                    source=rng.choice(["reddit", "devto", "hackernews", "infoq", "arxiv", "yt"]),
                    fmt=rng.choice(["text", "text", "text", "video", "paper"]),
                    score=rng.randint(0, 10),
                )
                for _ in range(rng.randint(0, 25))
            )
        )
        picked = rng.sample(list(c), k=min(len(c), rng.randint(0, 8)))
        fixed = repair(picked, c)
        if fixed is not None:
            assert hard_violations(fixed, c) == [], (picked, fixed)


def test_mix_ignores_formats_that_cannot_fit() -> None:
    # A 45-minute video is longer than an anchor (40 min): it can never fit.
    c = pool(*(cand(10, topic=t) for t in ("a", "b", "c", "d")), cand(45, fmt="video"))
    text_ids = [i for i, x in c.items() if x.format == "text"]
    assert validate(text_ids, c) == []


def test_anchor_is_exempt_from_topic_share() -> None:
    # 35-minute talk = 64% of 55 min, allowed as the single anchor.
    c = pool(cand(35, topic="a", fmt="video"), cand(10, topic="b"), cand(10, topic="c"))
    assert validate(list(c), c) == []


def test_two_anchors_are_rejected() -> None:
    c = pool(cand(28, topic="a", fmt="video"), cand(28, topic="b", fmt="paper"))
    assert "anchors" in codes(list(c), c)


def test_no_other_item_may_share_the_anchor_topic() -> None:
    c = pool(cand(30, topic="a", fmt="video"), cand(8, topic="a"), cand(10, topic="b"))
    assert "anchor_topic" in codes(list(c), c)


def test_items_over_40_minutes_never_fit() -> None:
    c = pool(cand(45, topic="a", fmt="video"), cand(10, topic="b"))
    assert "too_long_item" in codes(list(c), c)


def test_other_topics_still_limited_with_an_anchor() -> None:
    # Anchor 25 (a) + 20 (b) + 5 (c): b has 20/50 = 40% (ok); make b 22 -> 22/52 > 40%.
    c = pool(cand(25, topic="a", fmt="video"), cand(22, topic="b"), cand(5, topic="c"))
    assert "topic_share" in codes(list(c), c)


def test_repair_can_build_an_anchor_pill() -> None:
    c = pool(
        cand(35, topic="a", fmt="video", score=10),
        cand(9, topic="b", score=8),
        cand(8, topic="c", score=7),
        cand(8, topic="a", score=6),  # same topic as the anchor: must be left out
    )
    fixed = repair([], c)
    assert fixed is not None
    assert hard_violations(fixed, c) == []
    assert any(c[i].minutes == 35 for i in fixed)
