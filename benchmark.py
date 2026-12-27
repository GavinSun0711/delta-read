"""Run with tiktoken and the path to an RTK binary. No model calls."""
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

import tiktoken

ROOT = Path(__file__).resolve().parent
DELTA = ROOT / "target/release" / ("delta-read.exe" if os.name == "nt" else "delta-read")
RTK = Path(sys.argv[1]).resolve()
ENC = tiktoken.get_encoding("o200k_base")


def measure(folder, name, versions, session):
    path = folder / name
    is_log = path.suffix == ".log"
    commands = [[DELTA, "read", session, name], [RTK, "log" if is_log else "read", name]]
    if not is_log:
        commands.append([RTK, "read", "--level", "aggressive", name])
    totals = [0] * (len(commands) + 1)
    timings = [[] for _ in commands]
    for version in versions:
        path.write_bytes(version)
        outputs = [version]
        for index, command in enumerate(commands):
            start = time.perf_counter()
            output = subprocess.check_output(command, cwd=folder)
            timings[index].append((time.perf_counter() - start) * 1000)
            outputs.append(output)
        for index, data in enumerate(outputs):
            totals[index] += len(ENC.encode_ordinary(data.decode()))
    print(name, "tokens", totals, "median ms", [round(statistics.median(t), 2) for t in timings])


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    os.environ.update(RTK_TELEMETRY_DISABLED="1", RTK_TRACKING_DISABLED="1",
                      XDG_DATA_HOME=tmp, APPDATA=tmp, LOCALAPPDATA=tmp)
    print(subprocess.check_output([RTK, "--version"], cwd=folder).decode().strip())
    print("Columns: raw, Delta, RTK default, RTK aggressive (code only)")
    base = (ROOT / "src/main.rs").read_bytes()
    assert len(base) <= 8192
    edit = base.replace(b"8192", b"4096", 1)
    assert base != edit
    measure(folder, "first.rs", [base], "1"*32)
    measure(folder, "edits.rs", [base, base, edit, edit, base], "2"*32)
    measure(folder, "retry.log", [b"WARNING: retrying worker 3\n"*100 + b"ERROR: worker 4 failed\n"], "3"*32)
    measure(folder, "unique.log", [b"".join(f"INFO task {i} complete\n".encode() for i in range(100))], "4"*32)
