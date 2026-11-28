"""Whether a notice is a stop closure or a detour (mobile plan M8).

Real stop closures say a stop is discontinued and give no route:
"Discontinued Transit Stop, at Ogontz and Roselyn", "24/7 SB 5th St &
Market St, Transit Stop discontinued", or in prose with a typo ("The NB
Transit Stop at, Schuylkill and JFK and is, disontiuned until further,
notice"). Anything with a route (parsed steps, or a ``via`` parse
couldn't follow) is a detour, even if it also closes stops; so is
anything else unclear, like a stop relocation ("please use the,
designated Clothespin stop"). Decided 2026-11-27: nothing that reroutes
is shown as just a closed stop.
"""

import re

from septa_detours.model import NoticeKind

_STOP = re.compile(r"\bstops?\b", re.IGNORECASE)
"""The word "stop" or "stops" (not "stopped")."""

_DISCONTINUE = re.compile(r"\bdisc?onti", re.IGNORECASE)
"""Discontinue, discontinued, and the real typo "disontiuned"."""

_VIA = re.compile(r"\bvia", re.IGNORECASE)
"""A route's start (also glued: "viaTasker"). Wider than ``parse/steps.py``'s
``via``, so every message with route steps has one, and so does a route
parse couldn't follow."""


def notice_kind(message: str) -> NoticeKind:
    """Classify a notice from its message.

    Args:
        message: The raw API message.

    Returns:
        ``"stop_closure"`` when the message mentions a stop and a
        discontinue word and has no route (no ``via``: whether or not
        ``parse_route_steps`` can read it); otherwise ``"detour"``. Never
        raises.
    """
    if _VIA.search(message):
        return "detour"
    if _STOP.search(message) and _DISCONTINUE.search(message):
        return "stop_closure"
    return "detour"
