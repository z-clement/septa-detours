"""Tests for ``export.write``.

Every test that touches disk uses pytest's ``tmp_path`` fixture (a fresh,
empty directory per test), so nothing is written to ``web/data/``.
"""

import json
import math
from pathlib import Path

import pytest

from septa_detours.export import write
from septa_detours.export.write import SITE_FILES, write_site

# --- write_site ------------------------------------------------------------------

# Small stand-ins: write_site only encodes, so any JSON value will do.
SITE = {
    "status.json": {"schema_version": 1, "snapshot": "2026-11-25T121123Z.json"},
    "routes/bus-21.json": {"key": "bus-21", "long_name": "Chestnut\u2013Walnut"},
    "routes.json": [{"key": "bus-21"}, {"key": "rail-AIR"}],
    "network.geojson": {"type": "FeatureCollection", "features": []},
    "routes/rail-AIR.json": {"key": "rail-AIR"},
    "starts.geojson": {"type": "FeatureCollection", "features": []},
}


def files_under(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_site_files_are_the_contract_ones() -> None:
    assert {
        "status.json",
        "routes.json",
        "network.geojson",
        "starts.geojson",
        "skipped.geojson",
        "paths.geojson",
        "stops.geojson",
    } == SITE_FILES


def test_write_site_writes_every_file(tmp_path: Path) -> None:
    write_site(SITE, tmp_path)
    assert files_under(tmp_path) == {
        name: (
            json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"
        ).encode()
        for name, value in SITE.items()
    }


def test_write_site_keeps_non_ascii_text(tmp_path: Path) -> None:
    write_site(SITE, tmp_path)
    text = (tmp_path / "routes" / "bus-21.json").read_text(encoding="utf-8")
    assert text == '{"key":"bus-21","long_name":"Chestnut\u2013Walnut"}\n'


def test_write_site_writes_routes_first_and_status_last(tmp_path: Path) -> None:
    written = write_site(SITE, tmp_path)
    assert [path.relative_to(tmp_path).as_posix() for path in written] == [
        "routes/bus-21.json",
        "routes/rail-AIR.json",
        "routes.json",
        "network.geojson",
        "starts.geojson",
        "status.json",
    ]


def test_write_site_replaces_old_files(tmp_path: Path) -> None:
    (tmp_path / "status.json").write_text("old")
    write_site({"status.json": {"schema_version": 1}}, tmp_path)
    assert (tmp_path / "status.json").read_text() == '{"schema_version":1}\n'


def test_write_site_deletes_stale_route_files_only(tmp_path: Path) -> None:
    routes = tmp_path / "routes"
    routes.mkdir()
    for name in (
        "bus-9.json",
        "rail-CHW.json",
        "notes.txt",
        "README.json",
        "bus-9.json.bak",
    ):
        (routes / name).write_text("old")
    (routes / "bus-1.json").mkdir()  # a directory with a route-file name
    write_site(SITE, tmp_path)
    assert sorted(path.name for path in routes.iterdir()) == [
        "README.json",
        "bus-1.json",
        "bus-21.json",
        "bus-9.json.bak",
        "notes.txt",
        "rail-AIR.json",
    ]


def test_write_site_deletes_old_top_level_data_files_only(tmp_path: Path) -> None:
    for name in (
        "bus-21.geojson",  # an older contract's per-route file
        "detours.json",
        "skipped.geojson",  # a contract file, even when not written now
        "status.json.bak",
        "notes.txt",
        "README.md",
        "data.JSON",
    ):
        (tmp_path / name).write_text("old")
    (tmp_path / "old.json").mkdir()  # a directory with a data-file name
    (tmp_path / "stops").mkdir()
    (tmp_path / "stops" / "bus-21.json").write_text("old")
    write_site(SITE, tmp_path)
    assert sorted(
        path.relative_to(tmp_path).as_posix() for path in tmp_path.rglob("*")
    ) == [
        "README.md",
        "data.JSON",
        "network.geojson",
        "notes.txt",
        "old.json",
        "routes",
        "routes.json",
        "routes/bus-21.json",
        "routes/rail-AIR.json",
        "skipped.geojson",
        "starts.geojson",
        "status.json",
        "status.json.bak",
        "stops",
        "stops/bus-21.json",
    ]
    assert (tmp_path / "skipped.geojson").read_text() == "old"


def test_write_site_with_nothing_to_write_creates_nothing(tmp_path: Path) -> None:
    assert write_site({}, tmp_path / "data") == []
    assert list(tmp_path.iterdir()) == []


def test_write_site_without_route_files(tmp_path: Path) -> None:
    write_site({"status.json": {}, "routes.json": []}, tmp_path)
    assert sorted(files_under(tmp_path)) == ["routes.json", "status.json"]


@pytest.mark.parametrize(
    "name",
    [
        "../status.json",
        "/tmp/status.json",
        "other.json",
        "routes/../status.json",
        "routes/sub/bus-1.json",
        "routes/bus 21.json",
        "routes/tram-1.json",
        "routes/bus-21.geojson",
        "routes/",
        "routes/bus-21xjson",
        "routes/bus-21.json.bak",
        "stops/bus-21.json",
    ],
)
def test_write_site_rejects_other_paths_and_writes_nothing(
    tmp_path: Path, name: str
) -> None:
    with pytest.raises(ValueError, match="not data contract files"):
        write_site({**SITE, name: {}}, tmp_path)
    assert files_under(tmp_path) == {}


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf])
def test_write_site_nan_anywhere_writes_nothing(tmp_path: Path, bad) -> None:
    (tmp_path / "status.json").write_text("old")
    files = {**SITE, "starts.geojson": {"x": bad}}
    with pytest.raises(ValueError, match="Out of range float"):
        write_site(files, tmp_path)
    assert files_under(tmp_path) == {"status.json": b"old"}


def test_write_site_failed_write_keeps_stale_files(tmp_path: Path, monkeypatch) -> None:
    routes = tmp_path / "routes"
    routes.mkdir()
    (routes / "bus-9.json").write_text("old")
    (tmp_path / "bus-9.geojson").write_text("old")
    real_write = write.write_bytes_atomic

    def fail_on_network(content: bytes, path: Path) -> None:
        if path.name == "network.geojson":
            raise OSError("disk full")
        real_write(content, path)

    monkeypatch.setattr(write, "write_bytes_atomic", fail_on_network)
    with pytest.raises(OSError, match="disk full"):
        write_site(SITE, tmp_path)
    assert (routes / "bus-9.json").read_text() == "old"
    assert (tmp_path / "bus-9.geojson").read_text() == "old"
    assert not (tmp_path / "status.json").exists()


def test_write_site_leaves_the_timetable_folder_alone(tmp_path: Path) -> None:
    old = tmp_path / "timetable" / "bus-21" / "2026-12-16.json"
    old.parent.mkdir(parents=True)
    old.write_text("[]")
    write_site(SITE, tmp_path)
    assert old.read_text() == "[]"


# --- timetable files --------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "ok"),
    [
        ("timetable/bus-21/2026-12-16.json", True),
        ("timetable/bus-L1/2027-01-01.json", True),
        ("timetable/bus-21/2026-02-30.json", False),  # not a real date
        ("timetable/bus-21/2026-12-16.geojson", False),
        ("timetable/bus-21/2026-12-16", False),
        ("timetable/bus-21/20261216.json", False),
        ("timetable/bus-21/2026-12-1.json", False),
        ("timetable/bus-2 1/2026-12-16.json", False),
        ("timetable/tram-21/2026-12-16.json", False),
        ("timetable/../2026-12-16.json", False),
        ("timetable/bus-21/x/2026-12-16.json", False),
        ("routes/bus-21/2026-12-16.json", False),
        ("timetable/2026-12-16.json", False),
    ],
)
def test_is_timetable_file(name: str, ok: bool) -> None:
    assert write.is_timetable_file(name) is ok


def test_write_timetables_writes_bytes_as_given(tmp_path: Path) -> None:
    files = {
        "timetable/bus-21/2026-12-16.json": b"[1]\n",
        "timetable/bus-L1/2026-12-17.json": b"[]\n",
    }
    written = write.write_timetables(files, tmp_path)
    assert written == [tmp_path / name for name in files]
    assert files_under(tmp_path) == files


def test_write_timetables_bad_name_writes_nothing(tmp_path: Path) -> None:
    files = {
        "timetable/bus-21/2026-12-16.json": b"[]\n",
        "timetable/bus-21/../../status.json": b"{}\n",
    }
    with pytest.raises(ValueError, match="not timetable files"):
        write.write_timetables(files, tmp_path)
    assert files_under(tmp_path) == {}


def test_delete_stale_timetables(tmp_path: Path) -> None:
    for name in [
        "timetable/bus-21/2026-12-15.json",
        "timetable/bus-21/2026-12-16.json",
        "timetable/bus-9/2026-12-15.json",
        "timetable/bus-9/notes.txt",
        "timetable/bus-44/2026-12-15.json",
        "timetable/readme.md",
        "timetable/not a key/2026-12-15.json",
    ]:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x")
    write.delete_stale_timetables(tmp_path, {"timetable/bus-21/2026-12-16.json"})
    assert sorted(files_under(tmp_path)) == [
        "timetable/bus-21/2026-12-16.json",
        "timetable/bus-9/notes.txt",
        "timetable/not a key/2026-12-15.json",
        "timetable/readme.md",
    ]
    # bus-44 lost its only file, so its folder goes too.
    assert not (tmp_path / "timetable" / "bus-44").exists()


def test_delete_stale_timetables_without_a_folder(tmp_path: Path) -> None:
    write.delete_stale_timetables(tmp_path, set())
    assert files_under(tmp_path) == {}
