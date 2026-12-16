# SPDX-License-Identifier: GPL-3.0-or-later
"""The check on a pull request that lists a plugin (gcarstoiu/gexis-curator, decision 0030).

    check.py --repo <checkout> --base <ref> --head <ref>

The pull request's files are read as data (`git show`), never run: what runs is this
repository's own tools at its base and the curator's own package check,
`gexis_curator.packages.check`, installed from the commit in `tools/curator-ref`. A
version that passes is one the curator would install.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import urllib.request
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue
from catalogue import Invalid

Fetch = Callable[[str, int], bytes]


def fetch(url: str, limit: int) -> bytes:
    """The package, refused once it passes `limit` bytes."""
    # Only https: catalogue.validate holds every url to a release of a GitHub repository.
    if not url.startswith("https://"):
        raise Invalid(f"{url} is not an https address")
    headers = {"User-Agent": "gexis-curator-plugins-check"}
    request = urllib.request.Request(url, headers=headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
        data: bytes = response.read(limit + 1)
    if len(data) > limit:
        raise Invalid(f"{url} is larger than {limit} bytes")
    return data


def check_path(path: str) -> None:
    parts = PurePosixPath(path).parts
    if len(parts) != 2 or parts[0] != "plugins" or not parts[1].endswith(".json"):
        raise Invalid(f"{path}: a listing changes only plugins/<id>.json")


def _contract(archive: bytes) -> Any:
    """The contract the package's plugin.json names, read after the curator's check
    has passed it."""
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        member = next(
            m for m in tar.getmembers() if PurePosixPath(m.name) == PurePosixPath("plugin.json")
        )
        data = tar.extractfile(member)
        assert data is not None
        return json.loads(data.read()).get("contract")


def _hosts(pairs: Any) -> list[tuple[str, float]]:
    return sorted((str(host).lower(), float(rate)) for host, rate in pairs)


def check_entry(
    path: str,
    base: dict[str, Any] | None,
    head: dict[str, Any] | None,
    *,
    fetch: Fetch,
    package_check: Callable[[bytes], Any],
    contracts: frozenset[int],
) -> list[str]:
    """One changed file: what was checked, or `Invalid` for why not."""
    check_path(path)
    if head is None:
        raise Invalid(f"{path}: a listed plugin is withdrawn or blocked, never deleted")
    catalogue.validate(head, path)
    done = [f"{path}: the entry's form"]
    old = {v["version"]: v for v in (base or {}).get("versions", [])}
    new = {v["version"]: v for v in head["versions"]}
    if base is not None:
        if base["id"] != head["id"]:
            raise Invalid(f"{path}: the id never changes")
        for version, before in old.items():
            after = new.get(version)
            if after is None:
                raise Invalid(
                    f"{path}: version {version} is listed; it can be withdrawn, not removed"
                )
            changed = [k for k in catalogue.PINNED if before.get(k) != after.get(k)]
            if changed:
                raise Invalid(
                    f"{path}: version {version} is listed; {', '.join(changed)} cannot change"
                )
        # The curator reads the list's order as the versions' age: a new one goes last.
        order = [v["version"] for v in head["versions"]]
        if order[: len(old)] != list(old):
            raise Invalid(f"{path}: new versions go after the listed ones, oldest first")
    for version, v in new.items():
        if version in old:
            continue
        archive = fetch(v["url"], catalogue.MAX_BYTES)
        if len(archive) != v["size"]:
            raise Invalid(f"{path}: {version}'s package is {len(archive)} bytes, not {v['size']}")
        digest = hashlib.sha256(archive).hexdigest()
        if digest != v["sha256"]:
            raise Invalid(f"{path}: {version}'s package has sha256 {digest}, not the one listed")
        try:
            plugin = package_check(archive).plugin
        except ValueError as exc:
            raise Invalid(f"{path}: {version}: the curator would refuse it: {exc}") from None
        for key, got, want in (
            ("id", plugin.id, head["id"]),
            ("name", plugin.name, head["name"]),
            ("version", plugin.version, version),
            ("licence", plugin.licence, head["licence"]),
            ("kinds", list(plugin.kinds), v["kinds"]),
            (
                "hosts",
                _hosts(plugin.hosts),
                _hosts((h["host"], h["per_second"]) for h in v["hosts"]),
            ),
            ("contacts", plugin.contacts, v.get("contacts", "")),
        ):
            if got != want:
                raise Invalid(
                    f"{path}: {version}: plugin.json says {key} {got!r}, the entry {want!r}"
                )
        contract = _contract(archive)
        if contract != v["contract"]:
            raise Invalid(
                f"{path}: {version}: plugin.json says contract {contract!r},"
                f" the entry {v['contract']!r}"
            )
        if contract not in contracts:
            raise Invalid(
                f"{path}: {version}: the curator at tools/curator-ref serves contracts"
                f" {sorted(contracts)}, not {contract}"
            )
        done.append(
            f"{path}: {version} downloaded, {len(archive)} bytes, sha256 matches,"
            " the curator's package check passes"
        )
    return done


def _show(repo: str, ref: str, path: str) -> dict[str, Any] | None:
    out = subprocess.run(["git", "-C", repo, "show", f"{ref}:{path}"], capture_output=True)  # noqa: S603, S607
    if out.returncode != 0:
        return None
    try:
        loaded: dict[str, Any] = json.loads(out.stdout)
    except ValueError:
        raise Invalid(f"{path} is not readable JSON") from None
    return loaded


def changed(repo: str, base: str, head: str) -> list[str]:
    out = subprocess.run(  # noqa: S603
        ["git", "-C", repo, "diff", "--name-only", "--no-renames", "-z", f"{base}...{head}"],  # noqa: S607
        capture_output=True,
        check=True,
    )
    return [p.decode("utf-8", "replace") for p in out.stdout.split(b"\0") if p]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args(argv)
    from gexis_curator import packages, plugins

    paths = changed(args.repo, args.base, args.head)
    if not paths:
        print("refused: the pull request changes nothing")
        return 1
    try:
        for path in paths:
            check_path(path)
            base = _show(args.repo, args.base, path)
            head = _show(args.repo, args.head, path)
            for line in check_entry(
                path,
                base,
                head,
                fetch=fetch,
                package_check=packages.check,
                contracts=frozenset(plugins.CONTRACTS),
            ):
                print(f"ok: {line}")
    except (Invalid, OSError) as exc:
        print(f"refused: {exc}")
        return 1
    print("Every check passed. A person reads the plugin before it is merged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
