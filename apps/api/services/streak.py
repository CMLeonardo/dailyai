"""Streak (ofensiva) engine: pure and deterministic.

Replays the user's days with tecnico.md's `fechar_dia`, from the first day with any study
up to yesterday, then applies today in real time:

- a day is valid when the day's sessions add up to >= 15 minutes: streak +1, gap reset;
- an invalid day increments the gap; on the 3rd day in a row without study the streak
  resets to 0 (days 1 and 2 only freeze it);
- today counts +1 as soon as it reaches 15 minutes; until then it is pending, never a miss;
- the record never decreases.

Replaying instead of keeping incremental state makes the result correct after the computer
was off at midnight, after duration corrections and for sessions crossing midnight.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

VALID_MINUTES = 15
RESET_AFTER_DAYS = 3

State = Literal["none", "active", "frozen", "reset"]


@dataclass(frozen=True)
class StreakState:
    current: int
    record: int
    last_valid_day: date | None
    days_without_study: int  # consecutive closed days without a valid day
    state: State
    days_left_to_lose: int | None  # only when frozen: 2 after one missed day, 1 after two
    today_minutes: int
    today_valid: bool


def is_valid(minutes: int) -> bool:
    return minutes >= VALID_MINUTES


def compute_streak(
    minutes_by_day: Mapping[date, int], today: date, previous_record: int = 0
) -> StreakState:
    studied = [d for d, m in minutes_by_day.items() if m > 0 and d <= today]
    first_day = min(studied) if studied else None

    current = 0
    gap = 0
    record = previous_record
    last_valid: date | None = None

    if first_day is not None:
        day = first_day
        while day < today:
            if is_valid(minutes_by_day.get(day, 0)):
                current += 1
                gap = 0
                last_valid = day
            else:
                gap += 1
                if gap >= RESET_AFTER_DAYS:
                    current = 0
            record = max(record, current)
            day += timedelta(days=1)

    today_minutes = minutes_by_day.get(today, 0)
    today_valid = is_valid(today_minutes)
    if today_valid:
        current += 1
        gap = 0
        last_valid = today
        record = max(record, current)

    state: State
    days_left: int | None = None
    if first_day is None:
        state = "none"
    elif current == 0:
        state = "reset"
    elif gap == 0:
        state = "active"
    else:
        state = "frozen"
        days_left = RESET_AFTER_DAYS - gap

    return StreakState(
        current=current,
        record=record,
        last_valid_day=last_valid,
        days_without_study=gap,
        state=state,
        days_left_to_lose=days_left,
        today_minutes=today_minutes,
        today_valid=today_valid,
    )
