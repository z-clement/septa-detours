"""Tests for ``cli.py``, the ``septa-detours`` command."""

import subprocess
import sys
from pathlib import Path

import pytest

from septa_detours import cli
from septa_detours.export import __main__ as export_main
from septa_detours.gtfs import __main__ as gtfs_main
from septa_detours.ingest import __main__ as ingest_main
from septa_detours.match import __main__ as match_main
from septa_detours.streets import __main__ as streets_main

# Each command's package, imported by hand rather than by the name cli.py
# builds, so a wrong module path fails here.
PACKAGE_MAINS = {
    "ingest": ingest_main,
    "gtfs": gtfs_main,
    "streets": streets_main,
    "match": match_main,
    "export": export_main,
}


def recording_main(calls: list[list[str]], code: int):
    """A stand-in for a package's ``main``: records its ``argv``, returns ``code``."""

    def main(argv: list[str]) -> int:
        calls.append(argv)
        return code

    return main


def test_commands_are_the_packages_with_a_main() -> None:
    assert list(cli.COMMANDS) == list(PACKAGE_MAINS)


@pytest.mark.parametrize("name", list(PACKAGE_MAINS))
def test_runs_the_commands_package_with_the_rest_of_the_arguments(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    calls = []
    monkeypatch.setattr(PACKAGE_MAINS[name], "main", recording_main(calls, 7))

    code = cli.main([name, "data/raw/alerts/2026-11-25T025344Z.json", "--web", "x"])

    assert code == 7
    assert calls == [["data/raw/alerts/2026-11-25T025344Z.json", "--web", "x"]]


@pytest.mark.parametrize(
    "rest",
    [[], ["site"], ["site", "-h"], ["--help"], ["deploy", "_site", "--web", "web"]],
)
def test_passes_options_after_the_command_through(
    monkeypatch: pytest.MonkeyPatch, rest: list[str]
) -> None:
    calls = []
    monkeypatch.setattr(export_main, "main", recording_main(calls, 0))

    assert cli.main(["export", *rest]) == 0
    assert calls == [rest]


@pytest.mark.parametrize("name", list(PACKAGE_MAINS))
def test_command_help_is_the_packages_own(
    capsys: pytest.CaptureFixture[str], name: str
) -> None:
    with pytest.raises(SystemExit) as direct:
        PACKAGE_MAINS[name].main(["--help"])
    expected = capsys.readouterr()

    with pytest.raises(SystemExit) as through_cli:
        cli.main([name, "--help"])
    got = capsys.readouterr()

    assert direct.value.code == through_cli.value.code == 0
    assert got == expected
    assert got.out.startswith(f"usage: septa-detours {name} ")


def test_help_lists_every_command(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])

    out = capsys.readouterr().out
    assert excinfo.value.code == 0
    assert out.startswith("usage: septa-detours [-h] <command> ...\n")
    listed = [line.split()[0] for line in out.splitlines() if line.startswith("    ")]
    assert [name for name in listed if name in cli.COMMANDS] == list(cli.COMMANDS)


@pytest.mark.parametrize(
    ("argv", "error"),
    [
        ([], "the following arguments are required: <command>"),
        (["fetch"], "argument <command>: invalid choice: 'fetch'"),
    ],
)
def test_missing_or_unknown_command_is_a_usage_error(
    capsys: pytest.CaptureFixture[str], argv: list[str], error: str
) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(argv)

    assert excinfo.value.code == 2
    assert f"septa-detours: error: {error}" in capsys.readouterr().err


@pytest.mark.parametrize(("argv", "code"), [(["--help"], 0), (["fetch"], 2)])
def test_installed_command(argv: list[str], code: int) -> None:
    # The console script that uv installs from [project.scripts].
    script = Path(sys.executable).parent / "septa-detours"

    result = subprocess.run(
        [script, *argv], capture_output=True, text=True, check=False
    )

    assert result.returncode == code
    assert (result.stdout + result.stderr).startswith("usage: septa-detours ")
