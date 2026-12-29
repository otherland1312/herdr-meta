"""From each requirement to its tests and its code. Fails when something that is built has no code, no test case, or no test and no written manual check.
A test names its requirements: behind "def test_...".
A source file names them in a line near its top: "Requirements: R-..., R-...".
python3 tests/trace.py               check
python3 tests/trace.py write         check, and write docs/requirements/TESTS.md
python3 tests/trace.py links FILE    write a copy of the requirements with links to tests and code, for the pages of StrictDoc"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "requirements"
IDS = r"R-[A-Z]+-\d+(?:, (?:R-[A-Z]+-)?\d+)*"


def ids(text):
    for m in re.findall(IDS, text):
        for x in m.split(", "):
            group = x.rsplit("-", 1)[0] if "-" in x else group      # noqa: F821
            yield f"{group}-{x.rsplit('-', 1)[-1]}"


def requirements():
    out = {}
    for block in blocks("herdr-meta.sdoc"):
        if block.startswith("[REQUIREMENT]"):
            f = dict(re.findall(r"^(UID|STATUS|RELEASE|TITLE): (.*)$", block, re.M))
            out[f["UID"]] = f | {"tests": [], "manual": [], "code": [], "places": [], "case": None}
    return out


def blocks(name):
    return re.split(r"\n(?=\[)", (DOCS / name).read_text())


def cases():
    """Test cases with the requirement that they check."""
    for block in blocks("test-cases.sdoc"):
        if block.startswith("[TEST_CASE]"):
            f = dict(re.findall(r"^(UID|TITLE|KIND|  VALUE): (.*)$", block, re.M))
            yield f["UID"], f["TITLE"], f["KIND"], f["  VALUE"]


def tests():
    """File, name of the test, its requirements, and its first and last line."""
    for f in sorted((ROOT / "tests").glob("test_*.py")):
        t = f.read_text()
        for m in re.finditer(rf"^def (test_\w+)\(.*?#.*?({IDS}).*\n(?:(?:[ \t].*)?\n)*", t, re.M):
            first = t.count("\n", 0, m.start()) + 1
            yield f.name, m[1][5:].replace("_", " "), ids(m[2]), (first, first + m[0].rstrip().count("\n"))


def code():
    """Source files and the requirements that they name."""
    for d in ("herdr_meta", "home", "scripts", "tests"):
        for f in sorted((ROOT / d).rglob("*")):
            if f.suffix in (".py", ".sh", ".md") and "__pycache__" not in f.parts and (m := re.search(rf"^(?:#|<!--) Requirements: ({IDS})", f.read_text(), re.M)):
                yield str(f.relative_to(ROOT)), ids(m[1])


def linked_cases(need):
    """The test cases with a relation to each automated test."""
    out = []
    for block in blocks("test-cases.sdoc"):
        if block.startswith("[TEST_CASE]"):
            block = block.rstrip("\n")
            for path, lines in need[re.search(r"^  VALUE: (.*)$", block, re.M)[1]]["places"]:
                if path.startswith("tests/") and lines:
                    block += f"\n- TYPE: File\n  VALUE: {path}\n  LINE_RANGE: {lines[0]}, {lines[1]}"
            block += "\n"
        out.append(block)
    return "\n".join(out)


def linked(need):
    """The requirements with a relation to each place. Only for the pages: written by hand they would soon be wrong."""
    out = []
    for block in blocks("herdr-meta.sdoc"):
        if block.startswith("[REQUIREMENT]") and (f := need.get(re.search(r"^UID: (.*)$", block, re.M)[1])):
            block = block.rstrip("\n") + ("" if "\nRELATIONS:" in block else "\nRELATIONS:")
            for path, lines in dict.fromkeys(f["places"]):
                block += f"\n- TYPE: File\n  VALUE: {path}" + (f"\n  LINE_RANGE: {lines[0]}, {lines[1]}" if lines else "")
            block += "\n"
        out.append(block)
    return re.sub(r"(- TAG: REQUIREMENT\n(?:.*\n)*?  RELATIONS:\n)", r"\1  - TYPE: File\n", "\n".join(out), count=1)


def main(write, copy):
    need, wrong = requirements(), []
    for file, name, tags, lines in tests():
        for r in tags:
            if r in need:
                need[r]["tests"].append(f"[{file}](../../tests/{file}) {name}")
                need[r]["places"].append((f"tests/{file}", lines))
            else:
                wrong.append(f"{r} in {file} ({name}) does not exist")
    for file, tags in code():
        for r in tags:
            if r in need:
                need[r]["code"].append(f"[{file.removeprefix('herdr_meta/')}](../../{file})")
                need[r]["places"].append((file, None))
            else:
                wrong.append(f"{r} in {file} does not exist")
    for r, what, when, result in re.findall(r"^\| (R-[A-Z]+-\d+) \| (.+?) \| (.+?) \| (.+?) \|$", (DOCS / "manual-checks.md").read_text(), re.M):
        if r in need:
            need[r]["manual"].append(f"{what} {when}: {result}")
        else:
            wrong.append(f"{r} in manual-checks.md does not exist")
    for uid, title, kind, r in cases():
        if r not in need or uid != "TC" + r[1:]:
            wrong.append(f"{uid} does not fit to a requirement")
            continue
        need[r]["case"] = f"{uid} {title}"
        if "utomated" in kind and not need[r]["tests"]:
            wrong.append(f"{uid} says it is automated, but no test names {r}")
        if "hand" in kind and not need[r]["manual"]:
            wrong.append(f"{uid} is done by hand, but manual-checks.md has no result for {r}")
    built = {r: f for r, f in need.items() if f["STATUS"] != "Draft"}
    wrong += [f"{r} ({f['TITLE']}) has no test and no manual check" for r, f in built.items() if not f["tests"] and not f["manual"]]
    wrong += [f"{r} ({f['TITLE']}) has no test case" for r, f in built.items() if not f["case"]]
    wrong += [f"{r} ({f['TITLE']}) is named in no source file" for r, f in built.items() if not f["code"]]
    versions = re.search(r"TITLE: RELEASE\n    TYPE: SingleChoice\((.*)\)", (DOCS / "herdr-meta.sdoc").read_text())[1].split(", ")
    wrong += [f"{r} has the release {f['RELEASE']}, which is missing in the list at the top of herdr-meta.sdoc" for r, f in need.items() if f["RELEASE"] not in versions]
    auto = sum(bool(f["tests"]) for f in built.values())
    line = f"{len(built)} requirements are built. {auto} have an automated test, {len(built) - auto} only a manual check. {len(need) - len(built)} are drafts, not built yet."
    rows = [f"| {r} | {f['TITLE']} | {f['case']} | {'<br>'.join(f['code'])} | {'<br>'.join(f['tests']) or 'none'} | {'<br>'.join(f['manual'])} |" for r, f in built.items()]
    page = ("# From each requirement to its code and tests\n\nWritten by `tests/trace.py write`. Do not edit. The requirements are in [herdr-meta.sdoc](herdr-meta.sdoc), the test cases with their steps in [test-cases.sdoc](test-cases.sdoc), the manual checks in [manual-checks.md](manual-checks.md).\n\n"
            + line + "\n\n| Requirement | Title | Test case | Code | Automated tests | Manual checks |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n" + (f"\nNot built yet: {', '.join(drafts)}.\n" if (drafts := [r for r in need if r not in built]) else ""))
    if write:
        (DOCS / "TESTS.md").write_text(page)
    elif (DOCS / "TESTS.md").read_text() != page:
        wrong.append("TESTS.md is old: run python3 tests/trace.py write")
    if copy:
        Path(copy).write_text(linked(need))
        Path(copy).with_name("test-cases.sdoc").write_text(linked_cases(need))
    print(line, *wrong, sep="\n")
    return bool(wrong)


sys.exit(main("write" in sys.argv[1:], sys.argv[2] if sys.argv[1:2] == ["links"] else None))
