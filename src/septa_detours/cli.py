"""The ``septa-detours`` command, one entry point for every package's command.

``septa-detours <command> [args...]`` is the same as ``python -m
septa_detours.<command> [args...]``: the arguments after the command name go
to that package's ``main`` unchanged, so ``septa-detours match --help`` shows
match's own help. A package is imported only when its command runs.
"""

import argparse
import importlib
from collections.abc import Sequence

COMMANDS = {
    "ingest": "fetch raw data (alerts, GTFS, OSM) into data/raw/, or store a snapshot",
    "gtfs": "unpack a GTFS release into data/gtfs/, or check the feeds' end dates",
    "streets": "build the street cache from the OSM extracts",
    "match": "parse and match an alerts snapshot",
    "export": "write the map's data to web/data/, or the copy of web/ to publish",
}
"""Each command (a package with a ``__main__`` module) and its help line."""


def _build_parser() -> argparse.ArgumentParser:
    """Build the parser: a command, whose own arguments are left unparsed."""
    parser = argparse.ArgumentParser(
        prog="septa-detours",
        description=(
            "Map SEPTA's detours: fetch the notices, parse and match them, and "
            "export the map's data. Run 'septa-detours <command> --help' for a "
            "command's own arguments."
        ),
    )
    commands = parser.add_subparsers(
        dest="command", required=True, metavar="<command>", title="commands"
    )
    for name, help_line in COMMANDS.items():
        # No help here: "--help" after the command is the command's own.
        commands.add_parser(name, help=help_line, add_help=False)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and return its exit code.

    Args:
        argv: Arguments without the program name. ``None`` means
            ``sys.argv[1:]``, so tests can pass a list.
    """
    args, command_args = _build_parser().parse_known_args(argv)
    module = importlib.import_module(f"septa_detours.{args.command}.__main__")
    return module.main(command_args)
