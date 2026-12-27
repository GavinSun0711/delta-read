<div align="center">

# Delta Read

**Show Codex what changed since the last read.**

[![Windows x64](https://img.shields.io/badge/Windows-x64-0078D4)](https://github.com/GavinSun0711/delta-read/releases/latest)
[![Rust](https://img.shields.io/badge/Rust-425_KiB-b45309)](https://github.com/GavinSun0711/delta-read/tree/main/src)
[![Latest release](https://img.shields.io/github/v/release/GavinSun0711/delta-read?color=15803d)](https://github.com/GavinSun0711/delta-read/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [Download for Windows x64](https://github.com/GavinSun0711/delta-read/releases/download/v1.0.0/delta-read-1.0.0-windows-x64.zip)

</div>

Change one setting in a file that Codex has already read. On the next read, Delta can return just two lines.

```text
[Delta after line 41: remove 1, insert 1 | full: Get-Content -Raw]
timeout_ms = 5000
```

The first 41 lines stay in place. Replace line 42 with the new setting. Read it again without editing and Codex gets `[Delta unchanged | full: Get-Content -Raw]`.

In a [five-read benchmark](#benchmarks), this cut tool output from **3,185 to 747 tokens**. Delta runs locally as a single Rust executable. It needs no API key, Python runtime or background service.

## Try it in PowerShell

Extract the [release ZIP](https://github.com/GavinSun0711/delta-read/releases/latest) and open PowerShell beside this README. The following demo works before you install the plugin.

```powershell
$delta = (Resolve-Path .\plugins\delta-read\delta-read.exe).Path
$session = [guid]::NewGuid().ToString('N')
& $delta read $session README.md
& $delta read $session README.md
& $delta read $session README.md --full
& $delta stats
```

The second read should say `unchanged`. The third forces a full refresh. `stats` counts **bytes** in the current directory across sessions.

## Install for Codex

Keep the extracted folder in a permanent location. Run these commands there with a Codex CLI that supports plugins and hooks.

```powershell
codex plugin marketplace add (Get-Location).Path
codex plugin add delta-read@delta-local
```

Restart Codex. Review and trust **PreToolUse**, **SessionStart** and **PreCompact** in `/hooks`. In a new session, ask Codex to run `Get-Content README.md` twice as separate commands in this folder.

- **Read the original** with `Get-Content -Raw README.md`. This bypasses Delta. The CLI flag `--full` also refreshes the baseline.
- **Fold logs** by reading a `.log` file or running `& $delta run cargo test`. Only consecutive identical UTF-8 lines are folded. The repeat count excludes the first line. The runner passes through stderr and the child’s exit code.
- **Uninstall** with `codex plugin remove delta-read@delta-local`.

## Benchmarks

Standard output tokens measured on Windows x64 with `tiktoken 0.14.0`, `o200k_base` and [RTK 1.4.0](https://github.com/rtk-ai/rtk/releases/tag/v1.4.0).

| Input | Raw | Delta | RTK read / log | RTK aggressive |
| :-- | --: | --: | --: | --: |
| First read | 637 | 637 | 637 | **245** |
| Five reads with edits | 3,185 | **747** | 3,185 | 1,225 |
| Repeated warnings | 807 | **26** | 63 | — |
| Distinct log lines | 600 | 600 | **34** | — |

The five reads use [main.rs](src/main.rs) twice, change one constant, read the edited file twice, then restore the original. Median Delta process time was about 15 ms including startup. The log samples contain 100 identical warnings followed by one error, or 100 individually numbered events. Delta keeps all distinct lines. RTK can summarize them further.

These figures cover tool output only. End-to-end model usage and coding accuracy remain unmeasured.

<details>
<summary>Reproduce the tests</summary>

From the source checkout, use Rust 1.89+, Python 3.10+ and RTK 1.4.0 on PATH. The last two commands are only needed for the [benchmark](benchmark.py).

```powershell
cargo build --release --locked
python test_delta.py -v
python -m pip install tiktoken==0.14.0
python benchmark.py (Get-Command rtk.exe).Source
```

To test your build in Codex, copy `target/release/delta-read.exe` into `plugins/delta-read` before installation.

</details>

## When does Delta return the full file?

The hook recognizes standalone `cat`, `Get-Content` and `Get-Content -LiteralPath` commands with a single relative [supported path](src/hook.rs). Pipes, absolute paths and extra options bypass the hook.

Ordinary UTF-8 files up to 8 KiB use a per-session baseline. Delta refreshes it after four compressed reads or ten idle minutes, and sends the original whenever a diff would be longer. Logs stream separately. Lines over 64 KiB pass through.

The local `.delta-read/` directory stores path and line fingerprints, timestamps and counters. Session start and pre-compaction clear the current session’s baseline in that directory. If an earlier output was truncated or reads overlapped, request the full file. Remove the cache after use to clear the counters.

**Found a case where Delta hid something important?** [Open an issue](https://github.com/GavinSun0711/delta-read/issues/new) with the command, a small sanitized sample and the output you expected. If Delta helps your workflow, a star helps other Codex users find it.
