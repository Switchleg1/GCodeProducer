"""Profiles in and out of a JSON file: machines, materials, nozzles and tools between libraries."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from gcodeproducer.core.libraries.libraries_constants import EXCHANGE_FORMAT, EXCHANGE_VERSION, KINDS
from gcodeproducer.core.libraries.profile import Profile


@dataclass
class Merged:
    """What bringing profiles into a library set did, by profile name."""

    added: list = field(default_factory=list)
    replaced: list = field(default_factory=list)
    kept_both: list = field(default_factory=list)
    skipped: list = field(default_factory=list)

    def summary(self) -> str:
        parts = [
            f"{len(names)} {word}"
            for word, names in (
                ("added", self.added),
                ("replaced", self.replaced),
                ("added beside one of the same id", self.kept_both),
                ("already there, left alone", self.skipped),
            )
            if names
        ]
        return ", ".join(parts) or "nothing to import"


def export_profiles(profiles, path) -> int:
    """Write ``profiles`` (of any kinds) to one JSON file; returns how many."""
    profiles = list(profiles)
    data = {"format": EXCHANGE_FORMAT, "version": EXCHANGE_VERSION, "profiles": [p.to_dict() for p in profiles]}
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return len(profiles)


def read_profiles(path) -> list:
    """The profiles in a JSON file.

    Reads a file written by export_profiles, a bare list of profiles, or one
    profile on its own (the form each profile has in the library folder).
    Raises ValueError, naming the entry, for anything that is not a profile
    of a known kind.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{Path(path).name} could not be read as JSON: {exc}") from exc
    if isinstance(data, dict) and "profiles" in data:
        if data.get("format", EXCHANGE_FORMAT) != EXCHANGE_FORMAT:
            raise ValueError(f"{Path(path).name} is not a profile file (format {data.get('format')!r})")
        if int(data.get("version", EXCHANGE_VERSION)) > EXCHANGE_VERSION:
            raise ValueError(f"{Path(path).name} was written by a newer version (format {data['version']})")
        entries = data["profiles"]
    else:
        entries = data if isinstance(data, list) else [data]
    profiles = []
    for number, entry in enumerate(entries, 1):
        if (
            not isinstance(entry, dict)
            or entry.get("kind") not in KINDS
            or not isinstance(entry.get("values", {}), dict)
        ):
            raise ValueError(f"{Path(path).name}: entry {number} is not a machine, material, nozzle or tool profile")
        if not (entry.get("name") or entry.get("id")):
            raise ValueError(f"{Path(path).name}: entry {number} has no name")
        profile = Profile.from_dict(entry)
        profile.resolved()  # values of the wrong type are refused here, not when the profile is first used
        profiles.append(profile)
    return profiles


def merge(libset, profiles, existing="skip") -> Merged:
    """Add ``profiles`` to the libraries of ``libset``; nothing is saved.

    A profile whose id is already in its library is handled as ``existing``
    says: ``skip`` leaves the library's own, ``replace`` overwrites it,
    ``both`` adds the incoming one under a new id and a name ending
    "(imported)". One identical to the library's is always left alone.
    """
    if existing not in ("skip", "replace", "both"):
        raise ValueError("existing must be 'skip', 'replace' or 'both'")
    result = Merged()
    for incoming in profiles:
        library = libset[incoming.kind]
        profile = Profile.from_dict(incoming.to_dict())
        if profile.id not in library.ids():
            library.add(profile)
            result.added.append(profile.name)
            continue
        if library.get(profile.id).to_dict() == profile.to_dict() or existing == "skip":
            result.skipped.append(profile.name)
        elif existing == "replace":
            library.add(profile)
            result.replaced.append(profile.name)
        else:
            base, n = profile.id, 2
            while profile.id in library.ids():
                profile.id = f"{base}-{n}"
                n += 1
            profile.name += " (imported)"
            library.add(profile)
            result.kept_both.append(profile.name)
    return result
