"""Population growth between two mid-year estimates, one rule for districts and the territory (docs/HK_PLAN.md §5.2).

Helper module (no build()): used by cities.py and states.py.

growth = population(year) / population(base) − 1, a fraction, over growth_years = [base, year], where `year` is
the stats year (nation.json "year", the latest mid-year estimate) and `base` the start of the window
(hk.GROWTH_WINDOW = (2020, 2025)). Both figures are C&SD land-based mid-year population estimates for the same
district (table 110-02001), so the window is exactly five years. growth is null (never a guess) when either
figure is missing or |growth| > MAX_GROWTH (a sanity cap; five-year moves above 25% would mean a boundary
change, which the district boundaries do not have).
"""

from __future__ import annotations

from ..core import hk

MAX_GROWTH = 0.25


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def rate(pop, base) -> float | None:
    """pop / base − 1, rounded to 4 places; None if either is unknown or |rate| > MAX_GROWTH."""
    if not _is_num(pop) or not _is_num(base) or base <= 0 or pop <= 0:
        return None
    g = pop / base - 1
    return round(g, 4) if abs(g) <= MAX_GROWTH else None


def window(year: int | None) -> list[int] | None:
    """growth_years for the stats year, or None."""
    base = hk.GROWTH_WINDOW[0]
    return [base, year] if isinstance(year, int) and year > base else None