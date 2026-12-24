"""Merge Vitest's lcov and the end-to-end shards' browser lcov parts into the one report SonarCloud reads.

Each shard converts its own browser coverage against the page it built and uploads a part, `lcov.info` beside
`sources-with-code.txt`, the build's sources that emit code. The parts must be complete, name the same count and list
the same sources; per source, the parts holding it agree on what it finds and their hits are summed.
Vitest's record stands for every file it reports; the summed browser records supply the rest.
Both name files from the repository root (`frontend/src/...`, or `frontend/static/...` for the worker), so no path is
rewritten.
The merged report is judged at 100 %: any file with a missed line, branch or function fails the run.
"""

import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

SOURCE_PREFIXES = ("frontend/src/", "frontend/static/")
SOURCE_FILE = "SF:"
END_OF_RECORD = "end_of_record"
PART_NAME = re.compile(r"browser-coverage-(0|[1-9]\d*)-of-([1-9]\d*)")
PART_REPORT = "lcov.info"
PART_SOURCES = "sources-with-code.txt"
MISSED_HITS = ("0", "-")


@dataclass(frozen=True)
class HitKind:
    """What an lcov hit line counts: its name, the field holding the hits and the record's found and hit counters."""

    name: str
    hit_field: int
    found_key: str
    hit_key: str


HIT_KINDS = {
    "DA": HitKind("lines", 1, "LF", "LH"),
    "BRDA": HitKind("branches", 3, "BRF", "BRH"),
    "FNDA": HitKind("functions", 0, "FNF", "FNH"),
}
COUNTER_PAIRS = {kind.name: (kind.found_key, kind.hit_key) for kind in HIT_KINDS.values()}
HIT_KEYS = frozenset(kind.hit_key for kind in HIT_KINDS.values())
USAGE = "usage: merge_frontend_coverage.py <vitest lcov> <browser parts directory> <merged lcov>"

type Records = dict[str, list[str]]
type Slot = tuple[str, ...]


@dataclass(frozen=True)
class Part:
    name: str
    records: Records
    sources: frozenset[str]


def read_records(report: Path) -> Records:
    if not report.is_file():
        raise SystemExit(f"merge_frontend_coverage: {report} is missing")
    records: Records = {}
    current: list[str] = []
    for line in report.read_text().splitlines():
        current.append(line)
        if line == END_OF_RECORD:
            source = next((entry for entry in current if entry.startswith(SOURCE_FILE)), None)
            if source is None:
                raise SystemExit(f"merge_frontend_coverage: {report} has a record without an {SOURCE_FILE} line")
            source = source.removeprefix(SOURCE_FILE)
            if source in records:
                raise SystemExit(f"merge_frontend_coverage: {report} names {source} twice")
            if not source.startswith(SOURCE_PREFIXES):
                outside = " and ".join(SOURCE_PREFIXES)
                raise SystemExit(f"merge_frontend_coverage: {report} names {source}, outside {outside}")
            records[source] = current
            current = []
    if current:
        raise SystemExit(f"merge_frontend_coverage: {report} ends without {END_OF_RECORD}")
    return records


def read_sources(part: Path) -> frozenset[str]:
    listing = part / PART_SOURCES
    if not listing.is_file():
        raise SystemExit(f"merge_frontend_coverage: {listing} is missing")
    return frozenset(listing.read_text().splitlines())


def read_parts(directory: Path) -> list[Part]:
    if not directory.is_dir():
        raise SystemExit(f"merge_frontend_coverage: {directory} is missing")
    entries: dict[int, tuple[int, Path]] = {}
    for entry in sorted(directory.iterdir()):
        named = PART_NAME.fullmatch(entry.name)
        if named is None or not entry.is_dir():
            raise SystemExit(f"merge_frontend_coverage: {entry.name} is no part of {directory}")
        entries[int(named[1])] = (int(named[2]), entry)
    counts = {count for count, _ in entries.values()}
    if not counts:
        raise SystemExit(f"merge_frontend_coverage: {directory} holds no part")
    if len(counts) != 1:
        raise SystemExit(f"merge_frontend_coverage: {directory} holds parts naming different counts: {sorted(counts)}")
    (count,) = counts
    for index in range(count):
        if index not in entries:
            raise SystemExit(f"merge_frontend_coverage: {directory} lacks part {index} of {count}")
    if len(entries) != count:
        raise SystemExit(f"merge_frontend_coverage: {directory} holds a part beyond {count}")
    parts = [
        Part(entry.name, read_records(entry / PART_REPORT), read_sources(entry))
        for _, entry in (entries[index] for index in range(count))
    ]
    for part in parts[1:]:
        if part.sources != parts[0].sources:
            raise SystemExit(f"merge_frontend_coverage: {part.name} lists different sources than {parts[0].name}")
    return parts


def slots(record: list[str]) -> dict[int, Slot]:
    """The identity of each hit line of a record by its index: a function's hits belong to its line and name."""
    functions = iter(tuple(line.removeprefix("FN:").split(",", 1)) for line in record if line.startswith("FN:"))
    identities: dict[int, Slot] = {}
    for index, line in enumerate(record):
        kind, _, value = line.partition(":")
        fields = value.split(",")
        if kind == "DA":
            identities[index] = (kind, fields[0])
        elif kind == "BRDA":
            identities[index] = (kind, *fields[:3])
        elif kind == "FNDA":
            identities[index] = (kind, *next(functions))
    return identities


def hits_by_slot(record: list[str]) -> dict[Slot, str]:
    return {
        slot: record[index].partition(":")[2].split(",")[HIT_KINDS[slot[0]].hit_field]
        for index, slot in slots(record).items()
    }


def sum_hits(hits: list[str]) -> str:
    taken = [int(count) for count in hits if count != "-"]
    return str(sum(taken)) if taken else "-"


def with_hits(line: str, total: str) -> str:
    kind, _, value = line.partition(":")
    fields = value.split(",")
    fields[HIT_KINDS[kind].hit_field] = total
    return f"{kind}:{','.join(fields)}"


def recount(record: list[str]) -> list[str]:
    hit_lines = Counter(
        HIT_KINDS[kind].hit_key
        for kind, _, value in (line.partition(":") for line in record)
        if kind in HIT_KINDS and value.split(",")[HIT_KINDS[kind].hit_field] not in MISSED_HITS
    )
    return [f"{key}:{hit_lines[key]}" if (key := line.partition(":")[0]) in HIT_KEYS else line for line in record]


def sum_records(source: str, held: list[tuple[str, list[str]]]) -> list[str]:
    """One record from the parts holding `source`, which must agree on the lines, branches and functions it finds."""
    (first_part, first), *others = held
    hits = [hits_by_slot(record) for _, record in held]
    for (part, _), other in zip(others, hits[1:], strict=True):
        for kind, hit_kind in HIT_KINDS.items():
            if sorted(slot for slot in hits[0] if slot[0] == kind) != sorted(slot for slot in other if slot[0] == kind):
                raise SystemExit(
                    f"merge_frontend_coverage: {source}: {first_part} and {part} disagree on the {hit_kind.name} found"
                )
    totals = {slot: sum_hits([part_hits[slot] for part_hits in hits]) for slot in hits[0]}
    identities = slots(first)
    return recount(
        [
            with_hits(line, totals[identities[index]]) if index in identities else line
            for index, line in enumerate(first)
        ]
    )


def merge_parts(parts: list[Part]) -> Records:
    held: dict[str, list[tuple[str, list[str]]]] = {}
    for part in parts:
        for source, record in part.records.items():
            held.setdefault(source, []).append((part.name, record))
    unrecorded = sorted(parts[0].sources - held.keys())
    if unrecorded:
        raise SystemExit(
            "merge_frontend_coverage: sources with code and no browser coverage record:\n  " + "\n  ".join(unrecorded)
        )
    return {source: sum_records(source, held[source]) for source in sorted(held)}


def merge(vitest: Records, browser: Records) -> Records:
    return vitest | {source: record for source, record in browser.items() if source not in vitest}


def counters(record: list[str]) -> dict[str, int]:
    return {key: int(value) for key, _, value in (line.partition(":") for line in record) if value.isdigit()}


def misses(record: list[str]) -> list[str]:
    missed: list[str] = []
    for line in record:
        kind, _, value = line.partition(":")
        fields = value.split(",")
        if kind not in HIT_KINDS or fields[HIT_KINDS[kind].hit_field] not in MISSED_HITS:
            continue
        if kind == "DA":
            missed.append(f"line {fields[0]}")
        elif kind == "BRDA":
            missed.append(f"branch {fields[0]}:{fields[1]}.{fields[2]}")
        else:
            missed.append(f"function {fields[1]}")
    return missed


def describe(merged: Records) -> tuple[list[str], bool]:
    found = {"lines": [0, 0], "branches": [0, 0], "functions": [0, 0]}
    below_full: list[str] = []
    for source, record in merged.items():
        values = counters(record)
        source_shortfalls: list[str] = []
        for kind, (total_key, hit_key) in COUNTER_PAIRS.items():
            found[kind][0] += values.get(total_key, 0)
            found[kind][1] += values.get(hit_key, 0)
            if values.get(hit_key, 0) < values.get(total_key, 0):
                source_shortfalls.append(f"{source}: {kind} {values.get(hit_key, 0)}/{values.get(total_key, 0)}")
        if missed := misses(record):
            below_full += [*source_shortfalls, f"{source}: missed {', '.join(missed)}"]
    totals = [f"total {kind}: {hit}/{total}" for kind, (total, hit) in found.items()]
    return [*below_full, *totals], not below_full


def main(arguments: list[str]) -> int:
    if len(arguments) != len(("vitest", "browser", "merged")):
        raise SystemExit(USAGE)
    vitest_report, parts_directory, merged_report = (Path(argument) for argument in arguments)
    merged = merge(read_records(vitest_report), merge_parts(read_parts(parts_directory)))
    merged_report.write_text("".join(f"{line}\n" for record in merged.values() for line in record))
    report, is_complete = describe(merged)
    sys.stdout.write("\n".join(report) + "\n")
    return 0 if is_complete else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
