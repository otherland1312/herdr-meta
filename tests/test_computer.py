import json
import os
import subprocess
import sys
import time

from herdr_meta import computer, sessions


def test_says_how_the_computer_is(herdr, capsys):
    """@relation(R-SHOW-3, TC-SHOW-3, scope=function)"""
    (herdr.folder / "home" / "state").mkdir(parents=True)
    sessions.main(["computer"])
    out = capsys.readouterr().out
    for word in ("Memory: ", "free", "Swap: ", "Processor: ", "Disk /: ", "Most memory", "Most processor"):
        assert word in out
    (used, total), _ = computer.memory()
    assert 0 < used < total
    assert not herdr.calls()      # it needs no session


def test_finds_the_program_that_works_and_hides_its_arguments():
    """@relation(R-SHOW-3, TC-SHOW-3, scope=function)"""
    code = "import time; e = time.time() + 20\nwhile time.time() < e: pass"
    busy = subprocess.Popen([sys.executable, "-c", code, "--password=secret"])
    try:
        time.sleep(1)
        name = subprocess.run(["ps", "-o", "comm=", "-p", str(busy.pid)], capture_output=True, text=True).stdout.strip()
        _, cpu = computer.programs()
        assert cpu[os.path.basename(name)] > 20
        assert "secret" not in computer.state()
    finally:
        busy.kill()
        busy.wait()


def test_meta_may_ask_without_a_question(herdr):
    """@relation(R-SHOW-3, R-PRIV-2, TC-SHOW-3, TC-PRIV-2, scope=function)"""
    from herdr_meta.start import prepare
    rights = json.loads((prepare() / ".claude" / "settings.json").read_text())["permissions"]["allow"]
    assert "Bash(bin/meta computer:*)" in rights
