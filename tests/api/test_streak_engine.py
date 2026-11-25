"""Streak engine: every mandatory case of tecnico.md ("Casos de teste obrigatórios")."""

from datetime import date, timedelta

from api.services.streak import compute_streak

D0 = date(2026, 11, 2)  # Monday


def days(*minutes: int, start: date = D0) -> dict[date, int]:
    return {start + timedelta(days=i): m for i, m in enumerate(minutes)}


def test_three_valid_days_build_the_streak() -> None:
    s = compute_streak(days(20, 30, 15), today=D0 + timedelta(days=3))
    assert (s.current, s.record, s.state, s.days_without_study) == (3, 3, "active", 0)


def test_one_day_without_study_freezes_with_two_days_left() -> None:
    s = compute_streak(days(20, 20, 0), today=D0 + timedelta(days=3))
    assert (s.current, s.state, s.days_without_study, s.days_left_to_lose) == (2, "frozen", 1, 2)


def test_two_days_without_study_still_freeze_last_day_left() -> None:
    s = compute_streak(days(20, 20, 0, 5), today=D0 + timedelta(days=4))
    assert (s.current, s.state, s.days_without_study, s.days_left_to_lose) == (2, "frozen", 2, 1)


def test_third_day_without_study_resets_but_keeps_record() -> None:
    s = compute_streak(days(20, 20, 0, 0, 0), today=D0 + timedelta(days=5))
    assert (s.current, s.record, s.state) == (0, 2, "reset")


def test_studying_after_a_freeze_continues_the_streak() -> None:
    # valid, valid, miss, miss, valid -> 3 (the gap froze it, it did not reset)
    s = compute_streak(days(20, 20, 0, 0, 20), today=D0 + timedelta(days=5))
    assert (s.current, s.state) == (3, "active")


def test_two_sessions_of_ten_minutes_count_as_a_valid_day() -> None:
    # The daily total is the sum of the day's sessions (10 + 10 = 20 >= 15).
    s = compute_streak({D0: 10 + 10}, today=D0 + timedelta(days=1))
    assert (s.current, s.last_valid_day) == (1, D0)


def test_today_counts_as_soon_as_it_reaches_15_minutes() -> None:
    s = compute_streak(days(20, 16), today=D0 + timedelta(days=1))
    assert (s.current, s.today_valid, s.today_minutes) == (2, True, 16)


def test_today_below_15_is_pending_not_a_miss() -> None:
    s = compute_streak(days(20, 5), today=D0 + timedelta(days=1))
    assert (s.current, s.state, s.days_without_study, s.today_valid) == (1, "active", 0, False)


def test_record_never_decreases() -> None:
    s = compute_streak(days(20, 0, 0, 0, 20), today=D0 + timedelta(days=5), previous_record=7)
    assert (s.current, s.record) == (1, 7)


def test_replay_after_the_computer_was_off_for_days() -> None:
    # No job ran for a week: the replay still applies every closed day.
    s = compute_streak(days(20, 20, 20), today=D0 + timedelta(days=10))
    assert (s.current, s.record, s.state) == (0, 3, "reset")


def test_never_studied() -> None:
    s = compute_streak({}, today=D0)
    assert (s.current, s.record, s.state, s.days_left_to_lose) == (0, 0, "none", None)
