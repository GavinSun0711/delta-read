"""Count tool output locally, optionally including RTK and DeepSeek V3."""
import argparse
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

import tiktoken

ROOT = Path(__file__).resolve().parent
DELTA = ROOT / "target/release" / ("delta-read.exe" if os.name == "nt" else "delta-read")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("rtk", nargs="?", type=Path)
parser.add_argument("--deepseek", type=Path, help="DeepSeek V3 tokenizer.json")
args = parser.parse_args()
RTK = args.rtk.resolve() if args.rtk else None
ENC = tiktoken.get_encoding("o200k_base")
if args.deepseek:
    from tokenizers import Tokenizer
    deepseek = Tokenizer.from_file(str(args.deepseek))


def measure(folder, name, versions, session):
    path = folder / name
    is_log = path.suffix == ".log"
    commands = [[DELTA, "read", session, name]]
    if RTK:
        commands.append([RTK, "log" if is_log else "read", name])
        if not is_log:
            commands.append([RTK, "read", "--level", "aggressive", name])
    totals = [0] * (len(commands) + 1)
    deepseek_totals = [0] * len(totals)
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
            text = data.decode()
            totals[index] += len(ENC.encode_ordinary(text))
            if args.deepseek:
                deepseek_totals[index] += len(deepseek.encode(text, add_special_tokens=False).ids)
    print(name, "o200k_base", totals, "median ms", [round(statistics.median(t), 2) for t in timings])
    if args.deepseek:
        print(name, "DeepSeek V3", deepseek_totals)


with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    os.environ.update(RTK_TELEMETRY_DISABLED="1", RTK_TRACKING_DISABLED="1",
                      XDG_DATA_HOME=tmp, APPDATA=tmp, LOCALAPPDATA=tmp)
    if RTK:
        print(subprocess.check_output([RTK, "--version"], cwd=folder).decode().strip())
    print("Columns: raw, Delta" + (", RTK default, RTK aggressive (code only)" if RTK else ""))
    base = (ROOT / "src/main.rs").read_bytes().replace(b"\r\n", b"\n")
    assert len(base) <= 8192
    edit = base.replace(b"8192", b"4096", 1)
    assert base != edit
    measure(folder, "first.rs", [base], "1"*32)
    measure(folder, "edits.rs", [base, base, edit, edit, base], "2"*32)
    measure(folder, "retry.log", [b"WARNING: retrying worker 3\n"*100 + b"ERROR: worker 4 failed\n"], "3"*32)
    measure(folder, "unique.log", [b"".join(f"INFO task {i} complete\n".encode() for i in range(100))], "4"*32)
