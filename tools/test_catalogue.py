# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with gexis-curator installed (the commit in tools/curator-ref):
PYTHONPATH=tools python -m pytest tools
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from gexis_curator import packages, plugins

import catalogue
import check
from catalogue import Invalid

SOURCE = "https://github.com/someone/curator-short-tracks"
MANIFEST: dict[str, Any] = {
    "contract": 1,
    "id": "short-tracks",
    "name": "Short tracks",
    "version": "0.1.0",
    "licence": "GPL-3.0-or-later",
    "kinds": ["report_check"],
    "form": "python",
    "entry": "short_tracks:ShortTracks",
    "hosts": [{"host": "example.org", "per_second": 1}],
}
CODE = "class ShortTracks:\n    def __init__(self, settings):\n        pass\n"


@pytest.fixture
def make(tmp_path: Path) -> Any:
    """A package from a tiny plugin folder: its manifest, with any changes, and its code."""
    count = iter(range(1000))

    def build(extra: dict[str, bytes] | None = None, **changes: Any) -> bytes:
        folder = tmp_path / f"plugin-{next(count)}"
        folder.mkdir()
        (folder / "plugin.json").write_text(json.dumps({**MANIFEST, **changes}))
        (folder / "short_tracks.py").write_text(CODE)
        for name, data in (extra or {}).items():
            (folder / name).write_bytes(data)
        return packages.pack(folder)

    return build


def version(data: bytes, number: str = "0.1.0", **changes: Any) -> dict[str, Any]:
    return {
        "version": number,
        "url": f"{SOURCE}/releases/download/v{number}/short-tracks-{number}.tar.gz",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "contract": 1,
        "curator": "0.1.0",
        "kinds": ["report_check"],
        "hosts": [{"host": "example.org", "per_second": 1}],
        **changes,
    }


def entry(*versions: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return {
        "id": "short-tracks",
        "name": "Short tracks",
        "summary": "Lists tracks shorter than a set length in the health report.",
        "author": "someone",
        "source": SOURCE,
        "licence": "GPL-3.0-or-later",
        "versions": list(versions),
        **changes,
    }


def run(
    base: dict[str, Any] | None,
    head: dict[str, Any] | None,
    served: dict[str, bytes],
    path: str = "plugins/short-tracks.json",
) -> list[str]:
    def fetch(url: str, _limit: int) -> bytes:
        return served[url]

    return check.check_entry(
        path,
        base,
        head,
        fetch=fetch,
        package_check=packages.check,
        contracts=frozenset(plugins.CONTRACTS),
    )


def test_a_new_listing_passes_when_its_package_is_what_it_says(make: Any) -> None:
    data = make()
    head = entry(version(data))
    done = run(None, head, {head["versions"][0]["url"]: data})
    assert any("package check passes" in line for line in done)


def test_a_package_that_differs_from_its_checksum_is_refused(make: Any) -> None:
    data = make()
    head = entry(version(data))
    other = make(extra={"notes.txt": b"changed"})
    head["versions"][0]["size"] = len(other)
    with pytest.raises(Invalid, match="sha256"):
        run(None, head, {head["versions"][0]["url"]: other})


def test_a_package_of_another_size_is_refused(make: Any) -> None:
    data = make()
    head = entry(version(data))
    head["versions"][0]["size"] += 1
    with pytest.raises(Invalid, match="bytes, not"):
        run(None, head, {head["versions"][0]["url"]: data})


def test_what_the_curator_would_refuse_is_refused(make: Any) -> None:
    data = make(extra={"helper.so": b"\x7fELF compiled"})
    head = entry(version(data))
    with pytest.raises(Invalid, match="curator would refuse it"):
        run(None, head, {head["versions"][0]["url"]: data})


def test_compiled_code_under_another_name_is_refused_too(make: Any) -> None:
    data = make(extra={"helper.bin": b"\x7fELF\x02\x01\x01"})
    head = entry(version(data))
    with pytest.raises(Invalid, match="compiled code"):
        run(None, head, {head["versions"][0]["url"]: data})


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"name": "Shorter tracks"}, "name"),
        ({"version": "0.2.0"}, "version"),
        ({"licence": "MIT"}, "licence"),
        ({"kinds": ["report_check", "notifier"]}, "kinds"),
        ({"hosts": [{"host": "example.org", "per_second": 2}]}, "hosts"),
        ({"hosts": []}, "hosts"),
        ({"contacts": "the services you set"}, "contacts"),
    ],
)
def test_the_manifest_must_say_what_the_entry_says(
    make: Any, changes: dict[str, Any], field: str
) -> None:
    data = make(**changes)
    head = entry(version(data))
    with pytest.raises(Invalid, match=rf"plugin\.json says {field}"):
        run(None, head, {head["versions"][0]["url"]: data})


def test_the_contract_must_be_the_manifest_s(make: Any) -> None:
    data = make()
    listed = version(data, contract=2)
    with pytest.raises(Invalid, match=r"plugin\.json says contract"):
        run(None, entry(listed), {listed["url"]: data})


def test_a_contract_the_curator_does_not_serve_is_refused(make: Any) -> None:
    data = make()
    listed = version(data)

    def fetch(_url: str, _limit: int) -> bytes:
        return data

    with pytest.raises(Invalid, match="serves contracts"):
        check.check_entry(
            "plugins/short-tracks.json",
            None,
            entry(listed),
            fetch=fetch,
            package_check=packages.check,
            contracts=frozenset({2}),
        )


def test_hosts_are_compared_whatever_their_order_and_case(make: Any) -> None:
    hosts = [
        {"host": "api.example.org", "per_second": 1},
        {"host": "Example.org", "per_second": 0.5},
    ]
    data = make(hosts=[hosts[1], hosts[0]])
    listed = version(data, hosts=hosts)
    assert run(None, entry(listed), {listed["url"]: data})


@pytest.mark.parametrize(
    "plugin_id", ["musicbrainz", "caa", "plex", "gexis-extra", "curator-tools"]
)
def test_the_curator_s_own_ids_are_never_listed(make: Any, plugin_id: str) -> None:
    with pytest.raises(Invalid, match="belongs to the curator"):
        catalogue.validate(entry(version(make()), id=plugin_id))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"id": "Short"}, "not a usable id"),
        ({"name": ""}, "'name' is missing"),
        ({"summary": "x" * 141}, "at most 140"),
        ({"author": "-someone"}, "GitHub user name"),
        ({"source": "https://gitlab.com/someone/x"}, "public repository"),
        ({"licence": "GPL 3"}, "SPDX"),
        ({"homepage": "https://example.org"}, "unknown fields"),
        ({"versions": []}, "at least one version"),
    ],
)
def test_an_entry_s_form_is_checked(make: Any, changes: dict[str, Any], message: str) -> None:
    with pytest.raises(Invalid, match=message):
        catalogue.validate(entry(version(make()), **changes))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"size": 20 * 1024 * 1024 + 1}, "at most 20 MB"),
        ({"sha256": "A" * 64}, "lower-case hex"),
        ({"contract": -1}, "'contract'"),
        ({"contract": True}, "'contract'"),
        ({"curator": "1.0"}, "lowest gexis-curator release"),
        ({"kinds": []}, "'kinds'"),
        ({"kinds": ["report_check", "report_check"]}, "'kinds'"),
        ({"hosts": [{"host": "example.org"}]}, "'hosts'"),
        ({"hosts": [{"host": "example.org", "per_second": 0}]}, "'hosts'"),
        ({"hosts": None}, "'hosts'"),
        ({"permissions": ["usb"]}, "unknown fields"),
    ],
)
def test_a_version_s_form_is_checked(make: Any, changes: dict[str, Any], message: str) -> None:
    with pytest.raises(Invalid, match=message):
        catalogue.validate(entry(version(make(), **changes)))


def test_a_package_from_anywhere_but_the_source_repository_is_refused(make: Any) -> None:
    v = version(make())
    v["url"] = "https://example.com/short-tracks-0.1.0.tar.gz"
    with pytest.raises(Invalid, match="release of"):
        catalogue.validate(entry(v))


def test_a_listed_version_never_changes_and_is_never_removed(make: Any) -> None:
    first = make()
    base = entry(version(first))
    for key, value in (("sha256", "0" * 64), ("hosts", []), ("kinds", ["exporter"])):
        changed = copy.deepcopy(base)
        changed["versions"][0][key] = value
        with pytest.raises(Invalid, match=f"{key} cannot change"):
            run(base, changed, {})
    second = make(version="0.2.0")
    removed = entry(version(second, "0.2.0"))
    with pytest.raises(Invalid, match="not removed"):
        run(base, removed, {})


def test_a_new_version_is_checked_and_the_listed_one_is_not_downloaded_again(make: Any) -> None:
    first = make()
    second = make(version="0.2.0")
    base = entry(version(first))
    head = entry(version(first), version(second, "0.2.0"))
    done = run(base, head, {head["versions"][1]["url"]: second})
    assert len([line for line in done if "downloaded" in line]) == 1


def test_a_new_version_goes_after_the_listed_ones(make: Any) -> None:
    first = make()
    second = make(version="0.2.0")
    base = entry(version(first))
    head = entry(version(second, "0.2.0"), version(first))
    with pytest.raises(Invalid, match="oldest first"):
        run(base, head, {head["versions"][0]["url"]: second})


def test_the_id_never_changes(make: Any) -> None:
    base = entry(version(make()))
    head = copy.deepcopy(base)
    head["id"] = "short-tracks-2"
    with pytest.raises(Invalid, match="id never changes"):
        run(base, head, {}, path="plugins/short-tracks-2.json")


def test_withdrawing_a_listed_version_needs_no_download(make: Any) -> None:
    base = entry(version(make()))
    head = copy.deepcopy(base)
    head["versions"][0]["withdrawn"] = "Reads nothing on 0.2.0; 0.2.0 of the plugin fixes it."
    assert run(base, head, {})


def test_blocking_a_plugin_needs_no_download(make: Any) -> None:
    base = entry(version(make()))
    head = {**copy.deepcopy(base), "blocked": "Found to send more than it declares."}
    assert run(base, head, {})


def test_withdrawn_and_blocked_together_are_refused(make: Any) -> None:
    with pytest.raises(Invalid, match="not both"):
        catalogue.validate(entry(version(make()), withdrawn="a", blocked="b"))


@pytest.mark.parametrize(
    "path", ["README.md", "tools/check.py", "plugins/sub/short-tracks.json", "keys/signer"]
)
def test_a_listing_changes_nothing_but_its_entry(make: Any, path: str) -> None:
    with pytest.raises(Invalid, match="only plugins"):
        run(None, entry(version(make())), {}, path=path)


def test_a_listed_plugin_is_never_deleted(make: Any) -> None:
    with pytest.raises(Invalid, match="never deleted"):
        run(entry(version(make())), None, {})


def test_the_file_is_named_after_the_id(make: Any) -> None:
    with pytest.raises(Invalid, match=r"named short-tracks\.json"):
        catalogue.validate(entry(version(make())), "plugins/other.json")


def test_the_index_holds_every_entry_by_id_with_its_serial(make: Any, tmp_path: Path) -> None:
    listed = tmp_path / "listed"
    listed.mkdir()
    data = make()
    for plugin_id in ("zeta", "alpha"):
        e = entry(version(data), id=plugin_id)
        (listed / f"{plugin_id}.json").write_text(json.dumps(e))
    built = catalogue.index(catalogue.load(listed), 7, "2026-12-16T00:00:00Z")
    assert built["serial"] == 7 and built["format"] == 1
    assert [p["id"] for p in built["plugins"]] == ["alpha", "zeta"]
    for serial in (0, -1):
        with pytest.raises(ValueError):
            catalogue.index([], serial)


def test_contacts_listed_as_the_manifest_says_pass(make: Any) -> None:
    data = make(contacts="the services you set")
    listed = version(data, contacts="the services you set")
    assert run(None, entry(listed), {listed["url"]: data})[-1].endswith("package check passes")


def test_contacts_are_one_short_line(make: Any) -> None:
    data = make()
    listed = version(data, contacts="x" * 61)
    with pytest.raises(Invalid, match="'contacts'"):
        run(None, entry(listed), {listed["url"]: data})
