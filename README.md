<div align="center">

# Delta Read · Lightweight Token Saver for Codex

[![Windows x64](https://img.shields.io/badge/Windows-x64-0078D4)](https://github.com/GavinSun0711/delta-read/releases/latest)
[![Rust](https://img.shields.io/badge/Rust-425_KiB-b45309)](https://github.com/GavinSun0711/delta-read/tree/main/src)
[![Latest release](https://img.shields.io/github/v/release/GavinSun0711/delta-read?color=15803d)](https://github.com/GavinSun0711/delta-read/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [Download for Windows x64](https://github.com/GavinSun0711/delta-read/releases/download/v1.0.0/delta-read-1.0.0-windows-x64.zip)

</div>

Delta Read is a **local Windows plugin for OpenAI Codex**. It cuts down the text sent back to the model when Codex rereads code or encounters repeated log lines. Once installed, it works automatically while you debug and edit files.

| What Codex reads | What Delta returns |
| --- | --- |
| A source file for the first time | The full file |
| The same file after a one-line edit | The line position and replacement text |
| The same file again with no edits | A short “unchanged” message |
| 100 identical warnings followed by a new error | One warning, a count of 99 repeats, and the full error |

## How many tokens does it save?

Each cell shows **tool output tokens** before and after Delta, followed by the percentage saved. We counted the same text with each model family's tokenizer.

| Model | Five reads with a one-line edit and revert | 100 identical warnings + one error |
| --- | ---: | ---: |
| GPT-6.3 Astra | 3,185 → 747 (**76.5%**) | 807 → 26 (**96.8%**) |
| GPT-5 | 3,185 → 747 (**76.5%**) | 807 → 26 (**96.8%**) |
| DeepSeek V3 | 3,375 → 785 (**76.7%**) | 907 → 27 (**97.0%**) |

[OpenAI’s tokenizer](https://developers.openai.com/api/docs/tokenizer) groups GPT-6.x and GPT-5.x together. Both rows use `o200k_base`. The DeepSeek row uses the [official V3 tokenizer](https://huggingface.co/deepseek-ai/DeepSeek-V3/blob/main/tokenizer.json) offline. [See the samples and reproduce the counts](#benchmarks).

## What does Codex see after an edit?

Suppose you change the timeout on line 42 to five seconds. The next time Codex runs `Get-Content config.toml`, Delta can return just these two lines.

```text
[Delta after line 41: remove 1, insert 1 | full: Get-Content -Raw]
timeout_ms = 5000
```

The first line tells Codex where the change belongs. The second shows the new value. Delta only transforms the read output.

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

<details>
<summary>Reproduce the tests</summary>

Run these commands in the source checkout with Rust 1.89+ and Python 3.10+. The optional last command compares Delta with RTK 1.4.0 on PATH.

```powershell
cargo build --release --locked
python test_delta.py -v
python -m pip install tiktoken==0.14.0 tokenizers==0.22.2
Invoke-WebRequest https://huggingface.co/deepseek-ai/DeepSeek-V3/resolve/main/tokenizer.json -OutFile target/deepseek-v3.json
python benchmark.py --deepseek target/deepseek-v3.json
python benchmark.py (Get-Command rtk.exe).Source
```

To test your build in Codex, copy `target/release/delta-read.exe` into `plugins/delta-read` before installation.

</details>

## When does Delta return the full file?

The hook recognizes standalone `cat`, `Get-Content` and `Get-Content -LiteralPath` commands with a single relative [supported path](src/hook.rs). Pipes, absolute paths and extra options bypass the hook.

Ordinary UTF-8 files up to 8 KiB use a per-session baseline. Delta refreshes it after four compressed reads or ten idle minutes, and sends the original whenever a diff would be longer. Logs stream separately. Lines over 64 KiB pass through.

The local `.delta-read/` directory stores path and line fingerprints, timestamps and counters. Session start and pre-compaction clear the current session’s baseline in that directory. If an earlier output was truncated or reads overlapped, request the full file. Remove the cache after use to clear the counters.

**Want Delta to support another command?** [Open an issue](https://github.com/GavinSun0711/delta-read/issues/new) with the command, a small sanitized sample and the output you expected. If Delta helps your workflow, a star helps other Codex users find it.
