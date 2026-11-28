"""Tests for parse/kind.py: a stop closure or a detour.

Messages are real (verbatim from the 2026-11-25 fixtures and the
2026-11-27 snapshot) unless a test says it's hand-built.
"""

import pytest

from septa_detours.parse.kind import notice_kind
from septa_detours.parse.steps import parse_route_steps

kind = notice_kind


@pytest.mark.parametrize(
    "message",
    [
        # The canonical form (route 6 #0), and with a direction (64 #0).
        "Discontinued Transit Stop, at Ogontz and Roselyn, Until 12/31/2027",
        "Discontinued Transit Stop, EB at 2nd & Washington, until 12-31-2026",
        # "Transit Stop discontinued" after the place (route 44 #0).
        "24/7 EB 5th St & Market St, Transit Stop discontinued, until 12/31/26",
        # Plural "stops" (64 #1); lower case "stop at" (49 #1).
        "Discontinued transit stops, EB,, 4th & Washington,, Moyamensing &, Washington",
        "Until Further notice, SB Transit stop at Market &, Schuylkill Ave "
        "discontinued, due to construction",
        # Imperative (49 #3); all capitals (route 124, 2026-11-27).
        "Discontinue the transit stop, NB on Convention Ave, between, Health "
        "Science Dr and 33rd, Street until further notice.",
        "Until 12pm on 11-30-2026, DISCONTINUE TRANSIT, STOP ACROSS FROM, "
        "HENDERSON & OFFICE, BUILDING",
        # In prose, with the typo "disontiuned" (route 9 #0).
        "The NB Transit Stop at, Schuylkill and JFK and is, disontiuned until "
        "further, notice due to construction., Please board passengers, on "
        "Schuylkill between, Walnut and Chestnut",
        # "bus stop" (route 4, 2026-11-27).
        "24/7 Mon - Sun, until 12/31/26 discontinued, bus stop NB Broad St &, Arch St",
    ],
)
def test_stop_closures(message: str) -> None:
    assert kind(message) == "stop_closure"


@pytest.mark.parametrize(
    "message",
    [
        # A reroute (route 2 #0).
        "7am - 4pm Mon thru Fri, 11/27/26, SB via 17th, Left on Washington, "
        "Right on Broad, Right on Passyunk, Left on 17th, Reg Rt",
        # A stop relocation (BSO #0): "stop", but nothing discontinued.
        "Until 12/31/26 11:59pm SB, When servicing the transit, stop at 15th "
        "Street & Market, Street, please use the, designated Clothespin stop, "
        "as follows: Pick up and, discharge passengers",
        # A reroute "Close Clearance" (route 43, 2026-11-27): no stop word.
        "Spring Garden Station Trips, Only!, 24/7 until Further Notice, EB via "
        "Spring Garden, Left on  Front, Right on Fairmount, Right on Delaware, "
        "Right on Spring Garden, Reg Rt",
    ],
)
def test_detours(message: str) -> None:
    assert kind(message) == "detour"


def test_a_route_makes_it_a_detour_even_with_a_closed_stop() -> None:
    # Hand-built: both a reroute and a closure. Never "just a closed stop".
    message = (
        "Discontinued Transit Stop at Broad & Erie, NB via Broad, Right on "
        "Erie, Left on 15th, Reg Rt"
    )
    assert parse_route_steps(message)  # the steps are read...
    assert kind(message) == "detour"


def test_a_via_without_readable_steps_is_still_a_detour() -> None:
    # Hand-built: parse can't follow this route, but it is one.
    message = "Discontinued Transit Stop at Broad & Erie, NB via the parking lot"
    with pytest.raises(ValueError, match="Reg Rt"):
        parse_route_steps(message)
    assert kind(message) == "detour"
    assert kind("Stops discontinued, viaTasker") == "detour"  # glued
    assert kind("Stops discontinued, VIA Erie") == "detour"  # any case


@pytest.mark.parametrize(
    "message",
    [
        # Hand-built: discontinued, but not a stop (a service cut).
        "Service discontinued between Frankford TC and Bridge St",
        # Hand-built: a stop, but "stopped", not closed.
        "Buses stopped by police at Broad & Erie, discontinued until 5pm",
        # Hand-built: a stop and nothing discontinued.
        "Temporary stop at Broad & Erie",
        "",
    ],
)
def test_needs_both_a_stop_and_a_discontinue_word(message: str) -> None:
    assert kind(message) == "detour"
