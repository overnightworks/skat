"""Tests for the merge of Vitest's lcov report and the end-to-end shards' browser coverage parts."""

import re
from typing import TYPE_CHECKING

import pytest

from scripts import merge_frontend_coverage

if TYPE_CHECKING:
    from collections.abc import Iterable
    from pathlib import Path

A_TS = "frontend/src/lib/a.ts"
B_TS = "frontend/src/lib/b.ts"


def record(
    source: str,
    hits: int = 1,
    *,
    lines: Iterable[tuple[int, int]] | None = None,
    branches: Iterable[tuple[int, int, int, int | None]] = (),
    functions: Iterable[tuple[int, str, int]] = (),
) -> str:
    lines = list(lines if lines is not None else [(1, hits)])
    branches = list(branches)
    functions = list(functions)
    taken = [str("-" if branch_taken is None else branch_taken) for *_, branch_taken in branches]
    text = ["TN:", f"SF:{source}"]
    text += [f"FN:{line},{name}" for line, name, _ in functions]
    text += [f"FNF:{len(functions)}", f"FNH:{sum(count > 0 for *_, count in functions)}"]
    text += [f"FNDA:{count},{name}" for _, name, count in functions]
    text += [
        f"BRDA:{line},{block},{branch},{branch_taken}"
        for (line, block, branch, _), branch_taken in zip(branches, taken, strict=True)
    ]
    text += [f"BRF:{len(branches)}", f"BRH:{sum(value not in ('-', '0') for value in taken)}"]
    text += [f"DA:{line},{count}" for line, count in lines]
    text += [f"LF:{len(lines)}", f"LH:{sum(count > 0 for _, count in lines)}", "end_of_record"]
    return "\n".join(text) + "\n"


def write_part(parts_directory: Path, index: int, count: int, report: str, listed: Iterable[str]) -> Path:
    part = parts_directory / f"browser-coverage-{index}-of-{count}"
    part.mkdir(parents=True)
    (part / "lcov.info").write_text(report)
    (part / "sources-with-code.txt").write_text("".join(f"{source}\n" for source in sorted(listed)))
    return part


def merge_parts(tmp_path: Path, vitest: str, parts: Path) -> tuple[int, str]:
    vitest_report, merged_report = tmp_path / "v.info", tmp_path / "m.info"
    vitest_report.write_text(vitest)
    status = merge_frontend_coverage.main([str(vitest_report), str(parts), str(merged_report)])
    return status, merged_report.read_text()


def merge_reports(tmp_path: Path, vitest: str, *browser: str, listed: Iterable[str] | None = None) -> tuple[int, str]:
    parts = tmp_path / "parts"
    parts.mkdir()
    every_source = set(listed if listed is not None else re.findall(r"^SF:(.*)$", "".join(browser), re.MULTILINE))
    for index, report in enumerate(browser):
        write_part(parts, index, len(browser), report, every_source)
    return merge_parts(tmp_path, vitest, parts)


def merged_text(tmp_path: Path, vitest: str, *browser: str) -> str:
    status, text = merge_reports(tmp_path, vitest, *browser)
    assert status == 0
    return text


def test_main_vitest_record_is_kept_byte_for_byte(tmp_path: Path) -> None:
    vitest = record("frontend/src/lib/a.ts", 4)

    assert merged_text(tmp_path, vitest, "").startswith(vitest)


def test_main_browser_record_for_a_vitest_file_is_dropped(tmp_path: Path) -> None:
    vitest = record("frontend/src/lib/a.ts", 4)

    assert merged_text(tmp_path, vitest, record("frontend/src/lib/a.ts", 2)) == vitest


def test_main_browser_record_for_another_file_is_kept(tmp_path: Path) -> None:
    vitest = record("frontend/src/lib/a.ts", 4)
    browser = record("frontend/src/lib/b.ts", 4)

    assert merged_text(tmp_path, vitest, browser) == vitest + browser


def test_main_vitest_record_of_the_worker_is_kept(tmp_path: Path) -> None:
    vitest = record("frontend/static/service-worker.js", 4)

    assert merged_text(tmp_path, vitest, "") == vitest


@pytest.mark.parametrize("foreign_report", ["vitest", "browser"])
def test_main_source_outside_frontend_src_exits_naming_the_path(tmp_path: Path, foreign_report: str) -> None:
    reports = {"vitest": record("frontend/src/lib/a.ts", 4), "browser": ""}
    reports[foreign_report] = record("src/lib/a.ts", 4)

    with pytest.raises(SystemExit, match=r"src/lib/a\.ts"):
        merged_text(tmp_path, reports["vitest"], reports["browser"])


@pytest.mark.parametrize(
    ("report_text", "message"),
    [
        (record("frontend/src/lib/a.ts", 4) + "TN:\nSF:frontend/src/lib/b.ts\nLF:1\n", r"v\.info ends without"),
        (record("frontend/src/lib/a.ts", 4) + record("frontend/src/lib/a.ts", 2), r"v\.info names .*a\.ts twice"),
        ("TN:\nLF:1\nend_of_record\n", r"v\.info has a record without an SF:"),
    ],
    ids=["truncated", "duplicate-source", "missing-source"],
)
def test_main_malformed_report_exits_naming_it(tmp_path: Path, report_text: str, message: str) -> None:
    with pytest.raises(SystemExit, match=message):
        merged_text(tmp_path, report_text, "")


@pytest.mark.parametrize("absent", ["vitest report", "parts directory"])
def test_main_missing_input_exits_naming_it(tmp_path: Path, absent: str) -> None:
    parts = tmp_path / "parts"
    parts.mkdir()
    vitest_report = tmp_path / "v.info"
    vitest_report.write_text("")
    (tmp_path / "gone").mkdir()
    gone = tmp_path / "gone" / "missing"
    present_and_missing = {"vitest report": (gone, parts), "parts directory": (vitest_report, gone)}[absent]

    with pytest.raises(SystemExit, match=r"gone/missing"):
        merge_frontend_coverage.main(
            [str(present_and_missing[0]), str(present_and_missing[1]), str(tmp_path / "m.info")]
        )


def test_main_prints_files_below_full_coverage_and_totals(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    uncovered = record(A_TS, lines=[(1, 0), (2, 1), (3, 1)])
    merge_reports(tmp_path, uncovered, record("frontend/src/lib/b.js", lines=[(1, 1), (2, 1), (3, 1), (4, 1)]))

    printed = capsys.readouterr().out
    assert "frontend/src/lib/a.ts: lines 2/3" in printed
    assert "b.js" not in printed
    assert "total lines: 6/7" in printed


@pytest.mark.parametrize(
    ("counted_lines", "missed"),
    [
        ("", None),
        ("DA:7,0\nLF:1\nLH:0", "line 7"),
        ("BRDA:9,0,1,0\nBRF:1\nBRH:0", "branch 9:0.1"),
        ("FN:3,onClick\nFNF:1\nFNH:0\nFNDA:0,onClick", "function onClick"),
        ("DA:7,0", "line 7"),
        ("DA:7,0\nLF:1\nLH:1", "line 7"),
    ],
    ids=["full", "missed-line", "missed-branch", "missed-function", "no-counters", "counters-claim-full"],
)
def test_main_report_below_full_coverage_exits_non_zero_naming_the_file_and_the_miss(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], counted_lines: str, missed: str | None
) -> None:
    browser = f"TN:\nSF:{A_TS}\n{counted_lines}\nend_of_record\n"

    status, _ = merge_reports(tmp_path, "", browser)

    assert status == (0 if missed is None else 1)
    if missed is not None:
        assert f"{A_TS}: missed {missed}" in capsys.readouterr().out


def test_main_parts_hits_are_summed_and_the_counters_computed_anew(tmp_path: Path) -> None:
    first = record(
        A_TS,
        lines=[(1, 2), (2, 0)],
        branches=[(3, 0, 0, 1), (3, 0, 1, None)],
        functions=[(5, "go", 1), (8, "stop", 0)],
    )
    second = record(
        A_TS,
        lines=[(1, 1), (2, 3)],
        branches=[(3, 0, 0, 2), (3, 0, 1, 0)],
        functions=[(5, "go", 4), (8, "stop", 0)],
    )

    _, merged = merge_reports(tmp_path, "", first, second)

    assert merged == (
        "TN:\nSF:frontend/src/lib/a.ts\nFN:5,go\nFN:8,stop\nFNF:2\nFNH:1\nFNDA:5,go\nFNDA:0,stop\n"
        "BRDA:3,0,0,3\nBRDA:3,0,1,0\nBRF:2\nBRH:1\nDA:1,3\nDA:2,3\nLF:2\nLH:2\nend_of_record\n"
    )


def test_main_two_functions_of_one_name_are_summed_by_their_lines(tmp_path: Path) -> None:
    first = record(A_TS, functions=[(3, "go", 1), (9, "go", 0)])
    second = record(A_TS, functions=[(3, "go", 0), (9, "go", 2)])

    merged = merged_text(tmp_path, "", first, second)

    assert "FNDA:1,go\nFNDA:2,go\n" in merged
    assert "FNH:2\n" in merged


def test_main_a_source_held_by_some_parts_only_is_merged_from_those(tmp_path: Path) -> None:
    only_second = record(B_TS, 3)

    merged = merged_text(tmp_path, "", record(A_TS, 1), record(A_TS, 1) + only_second)

    assert merged == record(A_TS, 2) + only_second


@pytest.mark.parametrize(
    ("first", "second", "found"),
    [
        (record(A_TS, lines=[(1, 1), (2, 1)]), record(A_TS, lines=[(1, 1)]), "lines"),
        (record(A_TS, branches=[(3, 0, 0, 1)]), record(A_TS, branches=[(3, 0, 1, 1)]), "branches"),
        (record(A_TS, functions=[(3, "go", 1)]), record(A_TS, functions=[(4, "go", 1)]), "functions"),
    ],
    ids=["lines", "branches", "functions"],
)
def test_main_parts_disagreeing_on_what_a_source_holds_exit_naming_it(
    tmp_path: Path, first: str, second: str, found: str
) -> None:
    with pytest.raises(SystemExit, match=rf"{A_TS}.*disagree.*{found}"):
        merge_reports(tmp_path, "", first, second)


@pytest.mark.parametrize(
    ("vitest", "browser", "unrecorded"),
    [
        ("", record(A_TS), B_TS),
        (record(A_TS), record(B_TS), A_TS),
    ],
    ids=["listed-source-no-part-holds", "listed-source-only-vitest-holds"],
)
def test_main_a_listed_source_with_no_browser_record_exits_naming_it(
    tmp_path: Path, vitest: str, browser: str, unrecorded: str
) -> None:
    with pytest.raises(SystemExit, match=rf"(?s)no browser coverage record.*{unrecorded}"):
        merge_reports(tmp_path, vitest, browser, listed=[A_TS, B_TS])


@pytest.mark.parametrize(
    ("present", "message"),
    [
        ([(0, 3), (2, 3)], r"part 1 of 3"),
        ([(0, 2), (1, 3)], r"different counts"),
        ([(0, 1), (1, 1)], r"beyond 1"),
        ([], r"no part"),
    ],
    ids=["missing-part", "different-counts", "part-beyond-the-count", "no-parts"],
)
def test_main_parts_that_are_no_complete_set_exit(tmp_path: Path, present: list[tuple[int, int]], message: str) -> None:
    parts = tmp_path / "parts"
    parts.mkdir()
    for index, count in present:
        write_part(parts, index, count, record(A_TS), [A_TS])

    with pytest.raises(SystemExit, match=message):
        merge_parts(tmp_path, "", parts)


@pytest.mark.parametrize("stray", ["notes.txt", "browser-coverage-raw-0", "frontend-coverage"])
def test_main_an_entry_that_is_no_part_exits_naming_it(tmp_path: Path, stray: str) -> None:
    parts = tmp_path / "parts"
    write_part(parts, 0, 1, record(A_TS), [A_TS])
    (parts / stray).write_text("")

    with pytest.raises(SystemExit, match=rf"{stray} is no part"):
        merge_parts(tmp_path, "", parts)


def test_main_a_zero_padded_part_directory_beside_the_real_part_exits_naming_it(tmp_path: Path) -> None:
    parts = tmp_path / "parts"
    write_part(parts, 0, 1, record(A_TS), [A_TS])
    (parts / "browser-coverage-00-of-1").mkdir()

    with pytest.raises(SystemExit, match=r"browser-coverage-00-of-1 is no part"):
        merge_parts(tmp_path, "", parts)


def test_main_parts_listing_different_sources_exit_naming_the_part(tmp_path: Path) -> None:
    parts = tmp_path / "parts"
    write_part(parts, 0, 2, record(A_TS), [A_TS])
    write_part(parts, 1, 2, record(A_TS), [A_TS, B_TS])

    with pytest.raises(SystemExit, match=r"browser-coverage-1-of-2.*different sources"):
        merge_parts(tmp_path, "", parts)


def test_main_a_part_without_its_source_list_exits_naming_it(tmp_path: Path) -> None:
    parts = tmp_path / "parts"
    part = write_part(parts, 0, 1, record(A_TS), [A_TS])
    (part / "sources-with-code.txt").unlink()

    with pytest.raises(SystemExit, match=r"sources-with-code\.txt is missing"):
        merge_parts(tmp_path, "", parts)
