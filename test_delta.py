import json
from concurrent.futures import ThreadPoolExecutor
import os
import random
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).parent.resolve() / "target/release" / ("delta-read.exe" if os.name == "nt" else "delta-read")
BASE = b"".join(f"row_{i:03} = {i:03}\n".encode() for i in range(300))


class ReadTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)
        self.path = self.cwd / "sample.py"
        self.path.write_bytes(BASE)

    def run_delta(self, *args, event=None):
        return subprocess.check_output(
            [str(SCRIPT), *args],
            input=json.dumps(event).encode(), cwd=self.cwd)

    def read(self, data, session="a"*32):
        self.path.write_bytes(data)
        return self.run_delta("read", session, self.path.name)

    def test_sequence(self):
        edit = BASE.replace(b"row_120", b"updated")
        samples = [BASE, BASE, edit, edit, edit[14:]]
        results = [self.read(data) for data in samples]
        self.assertEqual(results[0], BASE)
        self.assertIn(b"unchanged", results[1])
        self.assertIn(b"after line 120: remove 1, insert 1", results[2])
        self.assertTrue(results[2].endswith(b"updated = 120\n"))
        self.assertIn(b"unchanged", results[3])
        self.assertIn(b"after line 0: remove 1, insert 0", results[4])
        print("UTF-8 bytes:", sum(map(len, samples)), "->", sum(map(len, results)))
        self.assertEqual(self.read(samples[-1]), samples[-1])

    def test_fallback(self):
        for data in (b"a"*8193, b"\xff", b"\0", b"", b"tiny"):
            self.assertEqual(self.read(BASE), BASE)
            self.assertEqual(self.read(data), data)
        self.assertEqual(self.read(BASE, "b"*32), BASE)

    def test_logs_and_stats(self):
        self.assertIn(b"0.0%", self.run_delta("stats"))
        line = b"ERROR failed to load file A\r\n"
        other = b"ERROR failed to load file B\r\n"
        log = self.cwd / "case.log"
        log.write_bytes(line * 500 + other + line + b"end")
        result = self.run_delta("read", "a"*32, log.name)
        self.assertEqual(result, line + b"[Delta: previous line repeated 499 more times]\n"
                         + other + line + b"end")
        self.read(BASE)
        self.run_delta("reset", event={"session_id": "demo"})
        total = self.run_delta("stats").splitlines()[-1].split()
        self.assertEqual(list(map(int, total[1:4])),
                         [2, log.stat().st_size + len(BASE), len(result) + len(BASE)])

    def test_log_boundaries(self):
        log = self.cwd / "case.log"
        for raw in (b"ok\n"*3, b"\xff\n"*100, b"\x00\n"*100,
                    (b"x"*65536 + b"\n")*3, b"no newline", b""):
            log.write_bytes(raw)
            self.assertEqual(self.run_delta("read", "a"*32, log.name), raw)

    def test_run(self):
        code = "import sys; print('retry\\n'*50, end=''); print('fatal', file=sys.stderr); sys.exit(7)"
        result = subprocess.run([str(SCRIPT), "run",
                                 sys.executable, "-c", code], cwd=self.cwd, capture_output=True)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stderr.strip(), b"fatal")
        self.assertIn(b"49 more times", result.stdout)

    def test_roundtrip(self):
        rng = random.Random(42)
        lines = BASE.splitlines(keepends=True)
        reconstructed = []
        for i in range(100):
            position = rng.randrange(len(lines) + 1)
            replacement = [f"修改 {i}\r\n".encode()] * rng.randrange(4)
            lines[position:position+rng.randrange(4)] = replacement
            expected = b"".join(lines)
            result = self.read(expected)
            header, _, body = result.partition(b"\n")
            match = re.match(rb"\[Delta after line (\d+): remove (\d+), insert (\d+)", header)
            if match:
                start, remove, insert = map(int, match.groups())
                changed = body.splitlines(keepends=True)
                self.assertEqual(len(changed), insert)
                reconstructed[start:start+remove] = changed
            elif not result.startswith(b"[Delta unchanged"):
                reconstructed = result.splitlines(keepends=True)
            self.assertEqual(b"".join(reconstructed), expected)

    def test_full_and_corruption(self):
        self.read(BASE)
        self.assertEqual(self.run_delta("read", "a"*32, self.path.name, "--full"), BASE)
        (self.cwd / ".delta-read" / ("a"*32 + ".json")).write_bytes(b"bad")
        self.assertEqual(self.read(BASE), BASE)

    def test_concurrent_counters(self):
        def read_once(index):
            return self.run_delta("read", f"{index:032x}", self.path.name)
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(list(pool.map(read_once, range(12))), [BASE] * 12)
        row = self.run_delta("stats").splitlines()[-1].split()
        self.assertEqual(int(row[1]), 12)
        self.assertEqual(int(row[2]), 12 * len(BASE))

    def test_alias_and_ttl(self):
        self.read(BASE)
        result = self.run_delta("read", "a"*32, "./sample.py")
        self.assertIn(b"unchanged", result)
        cache = self.cwd / ".delta-read" / ("a"*32 + ".json")
        entries = json.loads(cache.read_bytes())
        for entry in entries.values():
            entry["time"] = 0
        cache.write_text(json.dumps(entries))
        self.assertEqual(self.read(BASE), BASE)

    def test_hook(self):
        event = dict(session_id="demo", tool_name="Bash", tool_input={})
        for cmd in ("cat a.py | more", "cat a.py b.py", "cat ../a.py",
                    "Get-Content -Raw sample.py", "cat a.py; echo x", "cat .env"):
            event["tool_input"]["command"] = cmd
            self.assertFalse(self.run_delta("hook", event=event))
        event["tool_input"]["command"] = "cat sample.py"
        output = json.loads(self.run_delta("hook", event=event))
        command = output["hookSpecificOutput"]["updatedInput"]["command"]
        shell = ["powershell", "-NoProfile", "-Command"] if sys.platform == "win32" else ["sh", "-c"]
        def execute():
            return subprocess.check_output([*shell, command], cwd=self.cwd).replace(b"\r\n", b"\n")
        self.assertEqual(execute(), BASE)
        self.assertIn(b"unchanged", execute())
        self.run_delta("reset", event=event)
        self.assertEqual(execute(), BASE)


if __name__ == "__main__":
    unittest.main()
