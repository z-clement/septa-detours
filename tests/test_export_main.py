"""Tests for ``export.__main__``: argument handling, the ``python -m`` entry
point, and ``find_latest_detours``. ``site`` is tested in
``test_export_site.py`` and ``deploy`` in ``test_deploy.py``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from septa_detours.export.__main__ import MATCH_COMMAND, find_latest_detours, main
from septa_detours.paths import PROCESSED_DIR, WEB_DATA_DIR


@pytest.fixture
def in_empty_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty folder as the cwd, so nothing reaches the real repo's data."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


# --- main -------------------------------------------------------------------


@pytest.mark.usefixtures("in_empty_repo")
@pytest.mark.parametrize(
    "argv",
    [
        pytest.param([], id="no-command"),
        pytest.param(["bus", "21"], id="no-command-before-arguments"),
        pytest.param(["route", "bus", "21"], id="unknown-command"),
        pytest.param(["site", "a.json", "b.json"], id="site-extra-arg"),
        pytest.param(["deploy"], id="deploy-without-folder"),
    ],
)
def test_main_bad_arguments_exit_2_without_writing(argv, capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(argv)

    assert excinfo.value.code == 2
    assert "usage:" in capsys.readouterr().err
    assert not WEB_DATA_DIR.exists()


@pytest.mark.usefixtures("in_empty_repo")
@pytest.mark.parametrize(
    ("argv", "expected_code"),
    [
        pytest.param(["site"], 1, id="no-detours-file"),
        pytest.param(["route", "bus", "21"], 2, id="unknown-command"),
    ],
)
def test_python_dash_m_exit_code(argv, expected_code):
    # Checks the `raise SystemExit(main())` wiring that in-process tests
    # can't reach.
    result = subprocess.run(
        [sys.executable, "-m", "septa_detours.export", *argv],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == expected_code, result.stderr


# --- find_latest_detours ----------------------------------------------------


def touch_all(root: Path, *names: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name in names:
        (root / name).touch()


def test_find_latest_detours_picks_newest_stamp(tmp_path):
    touch_all(
        tmp_path,
        "detours-2026-11-25T121123Z.json",
        "detours-2027-01-02T000000Z.json",
        "detours-2026-11-25T025344Z.json",
    )
    assert find_latest_detours(tmp_path).name == "detours-2027-01-02T000000Z.json"


@pytest.mark.parametrize(
    "stray",
    [
        "detours-2027-01-01T000000Z.json.tmp",  # write_bytes_atomic leftover
        "detours-mine.json",  # output of a hand-named snapshot
        "2027-01-01T000000Z.json",  # a snapshot, not detours
        "detours-2027-01-01T000000.json",  # no Z
        "xdetours-2027-01-01T000000Z.json",
        "detours-2027-01-01T000000Z.geojson",
        "streets.parquet",
        "detours-\u0662\u0660\u0662\u0667-01-01T000000Z.json",  # Arabic-Indic 2027
    ],
)
def test_find_latest_detours_ignores_other_files(tmp_path, stray):
    touch_all(tmp_path, "detours-2026-11-25T025344Z.json", stray)
    assert find_latest_detours(tmp_path).name == "detours-2026-11-25T025344Z.json"


@pytest.mark.parametrize("make_dir", [False, True], ids=["no-directory", "empty"])
def test_find_latest_detours_none_names_match_command(tmp_path, make_dir):
    root = tmp_path / "processed"
    if make_dir:
        touch_all(root, "streets.parquet")
    with pytest.raises(FileNotFoundError, match="no detours file") as excinfo:
        find_latest_detours(root)
    assert str(root) in str(excinfo.value)
    assert MATCH_COMMAND in str(excinfo.value)
    assert MATCH_COMMAND == "uv run septa-detours match"


def test_find_latest_detours_default_root(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    touch_all(PROCESSED_DIR, "detours-2026-11-25T025344Z.json")
    expected = PROCESSED_DIR / "detours-2026-11-25T025344Z.json"
    assert find_latest_detours() == expected
