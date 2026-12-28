#!/bin/bash
# The quick checks: a few seconds. Usage: tests/check.sh
cd "$(dirname "$0")/.."; bad=0
say() { if "${@:2}" > /tmp/check.$$ 2>&1; then echo "ok    $1"; else echo "WRONG $1"; cat /tmp/check.$$; bad=1; fi; rm -f /tmp/check.$$; }
scripts() { for f in $(git ls-files -co --exclude-standard '*.sh' bin); do bash -n "$f" || return 1; done; }
version() {      # the same number in the manifest, the program, its lock file and at the top of the list of changes
  v=$(sed -n 's/^version = "\(.*\)"/\1/p' herdr-plugin.toml)
  grep -qx "version = \"$v\"" pyproject.toml || { echo "pyproject.toml has another version than $v"; return 1; }
  grep -m1 '^## ' CHANGELOG.md | grep -q "^## $v, " || { echo "CHANGELOG.md does not start with $v"; return 1; }
  uv lock --check
}
links() {        # every file that a page points to exists
  r=0; for p in README.md docs/*.md docs/requirements/*.md; do
    for l in $(grep -oE '\]\([^)#: ]+' "$p" | cut -c3- | sort -u) $(grep -oE 'src(set)?="[^":]+"' "$p" | cut -d'"' -f2 | sort -u); do
      case $l in ../../actions/*|../../releases|http*) ;; *) [ -e "$(dirname "$p")/$l" ] || { echo "$p: $l does not exist"; r=1; } ;; esac; done; done; return $r
}
say "Python: names, style, known security mistakes" uvx -q ruff@0.15.0 check .
say "shell scripts" scripts
say "one version everywhere" version
say "links in the documentation" links
say "requirements have code and tests" python3 tests/trace.py
exit $bad
