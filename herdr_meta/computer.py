"""The state of this computer: memory, processor, disks, graphics card and the programs that use the most.

Only the names of programs are given, never their arguments, because a password can stand there."""
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

PROC = Path("/proc")
MOMENT = 0.5      # seconds in which the work of the processor is measured
MOST = 5


def run(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def gb(n):
    return f"{n / 1e9:.1f} GB"


def part(used, total):
    return f"{gb(used)} of {gb(total)} used ({used / total:.0%})" if total else "none"


def memory():
    """(used, total), and the same for swap."""
    if sys.platform == "darwin":
        total, text = int(run("sysctl", "-n", "hw.memsize") or 0), run("vm_stat")
        size = int((re.search(r"page size of (\d+)", text) or [0, 4096])[1])
        pages = {k: int(v) for k, v in re.findall(r"^(.+?):\s+(\d+)\.", text, re.M)}
        free = sum(pages.get(f"Pages {k}", 0) for k in ("free", "inactive", "speculative")) * size
        swap = [float(x) * 2**20 for x in re.findall(r"(?:total|used) = ([\d.]+)M", run("sysctl", "-n", "vm.swapusage"))]
        return (total - free, total), (swap[1], swap[0]) if len(swap) == 2 else (0, 0)
    m = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+)", (PROC / "meminfo").read_text(), re.M)}
    return (m["MemTotal"] - m["MemAvailable"], m["MemTotal"]), (m["SwapTotal"] - m["SwapFree"], m["SwapTotal"])


def ticks():
    """Linux: the work that each program has done until now, {process: (name, ticks)}."""
    out = {}
    for path in PROC.glob("[0-9]*/stat"):
        try:
            name, rest = re.fullmatch(r"\d+ \((.*)\) (.*)", path.read_text(errors="replace").strip(), re.S).groups()
            out[path.parent.name] = (name, sum(map(int, rest.split()[11:13])))
        except (OSError, AttributeError):      # it has just ended
            pass
    return out


def programs():
    """What the programs use, all processes of one name together: (memory in bytes, processor in percent of one core).

    @relation(R-SHOW-3, scope=function)
    """
    ram, cpu = Counter(), Counter()
    before, began = ({}, 0) if sys.platform == "darwin" else (ticks(), time.monotonic())
    for line in run("ps", "-axo", "rss=,pcpu=,comm=").splitlines():
        size, share, name = line.split(None, 2)
        ram[Path(name).name] += int(size) * 1024
        cpu[Path(name).name] += float(share.replace(",", ".")) if not before else 0
    if before:      # the number of ps is the mean since the start of the program, which says nothing about now
        time.sleep(max(0, MOMENT - (time.monotonic() - began)))
        after, passed = ticks(), time.monotonic() - began
        for pid, (name, n) in after.items():
            cpu[name] += 100 * (n - before.get(pid, (name, n))[1]) / os.sysconf("SC_CLK_TCK") / passed
    return ram, cpu


def disks():
    seen, out = set(), []
    for path in ("/", str(Path.home()), "/tmp"):      # noqa: S108
        d, which = shutil.disk_usage(path), os.stat(path).st_dev
        if (d.total, d.free) not in seen and which not in seen:
            out.append(f"Disk {path}: {part(d.used, d.total)}, {gb(d.free)} free")
        seen |= {(d.total, d.free), which}
    return out


def cards():
    ask = "--query-gpu=name,memory.used,memory.total,utilization.gpu"
    for line in run("nvidia-smi", ask, "--format=csv,noheader,nounits").splitlines():
        name, used, total, load = [x.strip() for x in line.split(",")]
        if used.isdigit() and total.isdigit():
            yield f"Graphics card {name}: {part(int(used) * 2**20, int(total) * 2**20)}, working at {load}%"


def state():
    """@relation(R-SHOW-3, scope=function)"""
    (used, total), (swapped, swap) = memory()
    ram, cpu = programs()
    cores = os.cpu_count() or 1
    busy = [(n, v) for n, v in cpu.most_common(MOST) if v >= 1]
    return "\n".join([
        f"Memory: {part(used, total)}, {gb(total - used)} free", f"Swap: {part(swapped, swap)}",
        f"Processor: about {min(100, sum(cpu.values()) / cores):.0f}% of {cores} cores in use", *disks(), *cards(),
        "Most memory (about, shared parts count twice): " + ", ".join(f"{n} {gb(v)}" for n, v in ram.most_common(MOST)),
        "Most processor (100% is one core): " + (", ".join(f"{n} {v:.0f}%" for n, v in busy) or "nothing")])
