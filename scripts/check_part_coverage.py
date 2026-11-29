"""Check that the parts of each merged release write every triple of the merged profile.

A writer exporting a merged-profile graph as one file per part (CIM-Graph's write_graph_xml /
write_json_ld with profile=<part>) writes, in a part:

- a property 'DeclaringClass.attribute' of an object (named by the class of the merged hierarchy
  that declares it: 'Conductor.length', 'PowerSystemResource.Location') if the part has a class
  of that name with that field, so an abstract parent carries it for every subclass: location's
  PowerSystemResource.Location covers ACLineSegment;
- an object if the part lists its class, or if the object has one of the part's properties;
- the naming (mRID, name, description) of every object it writes.

So, per release, this reports:

- classes no part lists: their objects that have only naming are in no part file;
- serialized properties no part has: no part file writes them.

Naming is written with the object, so it is not checked; aliasName is deprecated and not
checked either.

Usage: uv run python scripts/check_part_coverage.py [release ...]   (default: every release)
Exits 1 if anything is reported.
"""
from __future__ import annotations

import importlib
import sys
from collections import defaultdict
from dataclasses import is_dataclass

from cimprofiles.build_merged_profiles import _CONFIG, _load_config
from cimprofiles.identity import Identity

NAMING_PROPERTIES = {'IdentifiedObject.mRID', 'IdentifiedObject.name', 'IdentifiedObject.description'}
UNCHECKED_PROPERTIES = {'IdentifiedObject.aliasName'}


def serialized_properties(cls: type) -> set[str]:
    """'DeclaringClass.attribute' of every serialized field of cls, named by the class of its
    hierarchy that declares it."""
    properties, seen = set(), set()
    for parent in cls.__mro__[:-1]:
        for attribute in vars(parent).get('__annotations__', {}):
            if attribute == 'identifier' or attribute in seen:
                continue
            seen.add(attribute)
            if cls.__dataclass_fields__[attribute].metadata.get('serialize'):
                properties.add(f'{parent.__name__}.{attribute}')
    return properties


def part_has(part, prop: str) -> bool:
    """Whether a part has a class named after the property's declaring class with its field."""
    class_name, attribute = prop.split('.')
    part_class = getattr(part, class_name, None)
    return attribute in getattr(part_class, '__dataclass_fields__', {})


def check_release(release: dict) -> list[str]:
    merged = importlib.import_module(release['package'])
    parts = [importlib.import_module(module.rpartition('.')[0]) for module in release['parts']]

    unlisted, missing = [], defaultdict(list)
    for name in merged.__all__:
        cls = getattr(merged, name)
        if not (is_dataclass(cls) and issubclass(cls, Identity)) or cls is Identity:
            continue
        if not any(name in part.__all__ for part in parts):
            unlisted.append(name)
        for prop in sorted(serialized_properties(cls) - NAMING_PROPERTIES - UNCHECKED_PROPERTIES):
            if not any(part_has(part, prop) for part in parts):
                missing[prop].append(name)

    report = []
    if unlisted:
        report.append(f'{len(unlisted)} classes no part lists: {", ".join(sorted(unlisted))}')
    for prop, classes in sorted(missing.items()):
        report.append(f'{prop} is in no part (merged classes: {", ".join(classes)})')
    return report


def main(names: list[str]) -> int:
    failed = False
    for release in _load_config(_CONFIG):
        if names and release['name'] not in names:
            continue
        report = check_release(release)
        print(f'{release["name"]}: {"OK" if not report else f"{len(report)} problems"}')
        for line in report:
            print(f'  {line}')
        failed |= bool(report)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
