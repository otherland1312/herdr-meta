"""From each requirement to its tests and its code. Fails when something that is built has no code, no test case, or no test and no written manual check.
Code and tests name their requirements with the markers of StrictDoc: @relation(R-SES-1, scope=function) in the docstring of the function, scope=class
in the one of a class, scope=file in the first comment of a file. A test names the test case too. StrictDoc makes the links from the same markers.
python3 tests/trace.py               check
python3 tests/trace.py write         check, and write docs/requirements/TESTS.md
python3 tests/trace.py pages FOLDER  is each marker a link on the finished pages? StrictDoc leaves out what it does not know, and says nothing"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "requirements"
MARK = re.compile(r"@relation\(([^()]*), scope=(\w+)\)")
OLD = re.compile(r"#.*\bR-[A-Z]+-\d+")      # a comment that only looks like a link


def requirements():
    out = {}
    for block in blocks("herdr-meta.sdoc"):
        if block.startswith("[REQUIREMENT]"):
            f = dict(re.findall(r"^(UID|STATUS|RELEASE|TITLE): (.*)$", block, re.M))
            out[f["UID"]] = f | {"tests": [], "manual": [], "code": [], "case": None}
    return out


def blocks(name):
    return re.split(r"\n(?=\[)", (DOCS / name).read_text())


def cases():
    """Test cases with the requirement that they check."""
    for block in blocks("test-cases.sdoc"):
        if block.startswith("[TEST_CASE]"):
            f = dict(re.findall(r"^(UID|TITLE|KIND|  VALUE): (.*)$", block, re.M))
            yield f["UID"], f["TITLE"], f["KIND"], f["  VALUE"]


def docstrings(path):
    """Place, scope that a marker must have there, and text, for each docstring. In a shell script the comment at its top."""
    text = path.read_text()
    if path.suffix != ".py":
        yield "", "file", re.match(r"(?:#.*\n)*", text)[0]
        return
    todo = [("", ast.parse(text))]
    while todo:
        name, node = todo.pop(0)
        scope = {ast.Module: "file", ast.ClassDef: "class"}.get(type(node), "function")
        yield name, scope, ast.get_docstring(node) or ""
        todo += [(f"{name}.{n.name}".lstrip("."), n) for n in node.body if isinstance(n, ast.FunctionDef | ast.ClassDef)]


def markers(wrong):
    """Every marker: file, place in it, and the IDs. What StrictDoc would not see goes to wrong."""
    for f in sorted(f for d in ("herdr_meta", "scripts", "tests") for f in (ROOT / d).rglob("*") if f.suffix in (".py", ".sh")):
        name, count = str(f.relative_to(ROOT)), 0
        if f == Path(__file__).resolve():
            continue
        for place, right, text in docstrings(f):
            for ids, scope in MARK.findall(text):
                count += 1
                if scope != right:
                    wrong.append(f"{name} {place}: scope={scope} must be scope={right}")
                yield name, place, ids.split(", ")
        text = f.read_text()
        if count != text.count("@relation"):
            wrong.append(f"{name}: a @relation is not in a docstring, or is written wrongly")
        wrong += [f"{name}: a comment names a requirement, use @relation: {x.strip()[:80]}" for x in OLD.findall(text) if "@relation" not in x]


def main(write):
    need, wrong = requirements(), []
    known = {uid for uid, *_ in cases()}
    for file, place, ids in markers(wrong):
        test = Path(file).name.startswith("test_") or file == "tests/smoke.py"
        wrong += [f"{x} in {file} {place} does not exist" for x in ids if x not in need and x not in known]
        mine = [x for x in ids if x in need]
        if test and {"TC" + r[1:] for r in mine} != set(ids) - set(mine):
            wrong.append(f"{file} {place}: the test cases do not fit to the requirements")
        for r in mine:
            label = place.removeprefix("test_").replace("_", " ") if test else f"{file.removeprefix('herdr_meta/')} {place}".strip()
            need[r]["tests" if test else "code"].append(f"[{Path(file).name}](../../{file}) {label}" if test else f"[{label}](../../{file})")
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
    print(line, *wrong, sep="\n")
    return bool(wrong)


def pages(folder):
    html = "".join(p.read_text() for p in Path(folder).rglob("*.sdoc.html"))
    there = re.findall(r'_source_files/([^"#]+?)\.html#([^#"]+)#\d+#\d+"', html)
    lost = [f"{file} {place}: {x} is no link on the pages" for file, place, ids in markers([]) for x in ids if (file, x) not in there]
    print(f"{len(set(there))} files and requirements are linked.", *lost, sep="\n")
    return bool(lost) or not there


sys.exit(pages(sys.argv[2]) if sys.argv[1:2] == ["pages"] else main("write" in sys.argv[1:]))
