"""Easing: what is written into a spline is the named curve."""

from __future__ import annotations

import pytest

from resolve_studio_mcp import ease
from resolve_studio_mcp.errors import ResolveError

ALL = [*ease.CURVES, "out_back", "out_back(0.2)", "settle", "settle(0.15)", "elastic", "bounce", [0.1, 0.9, 0.2, 1.0]]


@pytest.mark.parametrize("name", ALL, ids=str)
@pytest.mark.parametrize(("start", "end", "frames"), [(0.0, 1.0, 12), (0.08, 0.5, 48), (200.0, -40.0, 24)])
def test_the_spline_is_the_curve(name: object, start: float, end: float, frames: int) -> None:
    keys, f = ease.table([[10, start, name], [10 + frames, end]]), ease.curve_of(name)
    worst = max(abs(ease.evaluate(keys, 10 + frames * n / 100) - (start + (end - start) * f(n / 100))) for n in range(101))
    assert worst < 0.005 * abs(end - start), worst
    assert ease.evaluate(keys, 0) == start and ease.evaluate(keys, 999) == end


def test_hold_jumps_at_the_next_key() -> None:
    keys = ease.table([[0, 1, "hold"], [10, 5, "step"], [20, 2]])
    assert [ease.evaluate(keys, f) for f in (0, 5, 9, 10, 19, 20)] == [1, 1, 1, 5, 5, 2]


def test_handles_are_counted_from_their_key() -> None:
    keys = ease.table([[0, 0, "in_out"], [10, 4, "linear"], [20, 4]])
    assert (
        keys[0.0]["RH"] == {1: pytest.approx(4.2), 2: 0.0}
        and keys[10.0]["LH"] == {1: pytest.approx(-4.2), 2: pytest.approx(0)}
        and "LH" not in keys[0.0]
        and "RH" not in keys[20.0]
    )
    text = ease.setting_keys(keys)
    assert text.startswith("[0] = { 0, RH = { 4.2, 0 } }, [10] = { 4, LH = { 5.8, 4 }")  # absolute in files


@pytest.mark.parametrize(("amount", "top"), [(0.08, 1.08), (0.3, 1.3)])
def test_out_back_goes_exactly_too_far(amount: float, top: float) -> None:
    keys = ease.table([[0, 0, f"out_back({amount})"], [100, 1]])
    assert max(ease.evaluate(keys, f) for f in range(101)) == pytest.approx(top, abs=0.004)
    assert ease.overshoot(keys) == pytest.approx(100 * amount, abs=0.4) and ease.describe(keys)[0]["ease"] == "overshoot"


@pytest.mark.parametrize(
    ("name", "word"),
    [
        ("linear", "linear"),
        ("ease_in", "ease_in"),
        ("cubic_out", "ease_out"),
        ("expo_out", "ease_out"),
        ("cubic_io", "ease_in_out"),
        ("in_back", "anticipate"),
        ("out_back", "overshoot"),
    ],
)
def test_a_curve_is_named_again(name: str, word: str) -> None:
    assert ease.describe(ease.table([[0, 0, name], [24, 1]]))[0]["ease"] == word


@pytest.mark.parametrize("bad", ["out_bak", "", "out_back(5)", [0, 1], [2, 0, 1, 1]])
def test_wrong_eases_say_what_is_possible(bad: object) -> None:
    if bad == "":
        assert ease.parse(bad) == ("curve", ease.LINEAR)
        return
    with pytest.raises(ResolveError) as err:
        ease.parse(bad)
    assert err.value.code == "BAD_ARGUMENTS" and (bad != "out_bak" or "out_back" in err.value.fix)


def test_wrong_keys() -> None:
    for bad in ([], [[0]], [[0, "x"]], [[0, 1], [0, 2]], ["a"]):
        with pytest.raises(ResolveError):
            ease.table(bad)
