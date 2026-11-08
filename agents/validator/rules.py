"""Pill rules (CLAUDE.md "Regras de negócio que não podem quebrar" + negocio.md mix).

Anchor exception (ADR 0003): with a 60-minute cap and a 40% topic share, no item over 24
minutes could ever fit. One "anchor" item of 25-40 minutes (usually a talk or a paper) is
allowed per pill; it is exempt from the topic share, and no other item may share its topic.

Hard rules must always hold. Soft rules ("pelo menos um vídeo e dois textos, quando houver
material bom") are requested from the curator and pursued by the repair, but never make a
pill fail on their own.
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from agents.curator.candidates import Candidate

MIN_MINUTES = 30
MAX_MINUTES = 60
MAX_TOPIC_SHARE = 0.40
MAX_PER_SOURCE = 2
MAX_PAPERS = 1
MIN_VIDEOS = 1
# Longest regular item: anything longer alone exceeds 40% of even a 60-minute pill.
MAX_ITEM_MINUTES = int(MAX_TOPIC_SHARE * MAX_MINUTES)
# Longest anchor item (at most one per pill, exempt from the topic share; ADR 0003).
ANCHOR_MAX_MINUTES = 40
MAX_ANCHORS = 1
MIN_TEXTS = 2


@dataclass(frozen=True)
class Violation:
    code: str
    message: str  # English: sent back to the curator model
    hard: bool = True


def total_minutes(ids: Sequence[int], candidates: Mapping[int, Candidate]) -> int:
    return sum(candidates[i].minutes for i in ids if i in candidates)


def validate(ids: Sequence[int], candidates: Mapping[int, Candidate]) -> list[Violation]:
    violations: list[Violation] = []
    unknown = [i for i in ids if i not in candidates]
    if unknown:
        violations.append(
            Violation("unknown_item", f"items {unknown} are not candidates (or were used before)")
        )
    if len(set(ids)) != len(ids):
        violations.append(Violation("duplicate_item", "the same item was selected twice"))
    chosen = [candidates[i] for i in dict.fromkeys(ids) if i in candidates]
    if not chosen:
        violations.append(Violation("empty", "no valid item selected"))
        return violations

    total = sum(c.minutes for c in chosen)
    if total < MIN_MINUTES:
        violations.append(Violation("too_short", f"total is {total} min; must be at least 30"))
    if total > MAX_MINUTES:
        violations.append(Violation("too_long", f"total is {total} min; must be at most 60"))

    anchors = [c for c in chosen if is_anchor(c)]
    for c in chosen:
        if c.minutes > ANCHOR_MAX_MINUTES:
            violations.append(
                Violation("too_long_item", f"item {c.id} has {c.minutes} min; at most 40")
            )
    if len(anchors) > MAX_ANCHORS:
        violations.append(
            Violation("anchors", f"{len(anchors)} items over 24 min; at most 1 (the anchor)")
        )
    anchor_topic = anchors[0].topic if len(anchors) == 1 else None
    if anchor_topic is not None and sum(1 for c in chosen if c.topic == anchor_topic) > 1:
        violations.append(
            Violation(
                "anchor_topic",
                f"no other item may share topic {anchor_topic} with the anchor item",
            )
        )

    topic_minutes: Counter[str] = Counter()
    for c in chosen:
        topic_minutes[c.topic] += c.minutes
    for topic, minutes in topic_minutes.items():
        if topic == anchor_topic:
            continue  # the anchor is exempt from the topic share
        if total and minutes / total > MAX_TOPIC_SHARE:
            violations.append(
                Violation(
                    "topic_share",
                    f"topic {topic} has {minutes} of {total} min (over 40% of the time)",
                )
            )

    for source, count in Counter(c.source for c in chosen).items():
        if count > MAX_PER_SOURCE:
            violations.append(
                Violation("per_source", f"source {source} has {count} items; at most 2")
            )

    papers = sum(1 for c in chosen if c.format == "paper")
    if papers > MAX_PAPERS:
        violations.append(Violation("papers", f"{papers} papers selected; at most 1 per day"))

    for c in chosen:
        if not c.url.startswith("https://"):
            violations.append(Violation("link", f"item {c.id} has an invalid link"))

    # Mix is only demanded when an item of that format can actually fit in a pill.
    available = [c for c in candidates.values() if fits_in_a_pill(c)]
    videos_available = any(c.format == "video" for c in available)
    if videos_available and sum(1 for c in chosen if c.format == "video") < MIN_VIDEOS:
        violations.append(Violation("mix_video", "include at least one video", hard=False))
    texts_available = sum(1 for c in available if c.format == "text") >= MIN_TEXTS
    if texts_available and sum(1 for c in chosen if c.format == "text") < MIN_TEXTS:
        violations.append(Violation("mix_text", "include at least two texts", hard=False))
    return violations


def is_anchor(candidate: Candidate) -> bool:
    return MAX_ITEM_MINUTES < candidate.minutes <= ANCHOR_MAX_MINUTES


def fits_in_a_pill(candidate: Candidate) -> bool:
    return candidate.minutes <= ANCHOR_MAX_MINUTES


def hard_violations(ids: Sequence[int], candidates: Mapping[int, Candidate]) -> list[Violation]:
    return [v for v in validate(ids, candidates) if v.hard]
