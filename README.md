<div align="center">

# Delta Read · Lightweight Token Saver for Codex

[![Windows x64](https://img.shields.io/badge/Windows-x64-0078D4)](https://github.com/GavinSun0711/delta-read/releases/latest)
[![Rust](https://img.shields.io/badge/Rust-425_KiB-b45309)](https://github.com/GavinSun0711/delta-read/tree/main/src)
[![Latest release](https://img.shields.io/github/v/release/GavinSun0711/delta-read?color=15803d)](https://github.com/GavinSun0711/delta-read/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [Plugin ZIP](https://github.com/GavinSun0711/delta-read/releases/download/v1.0.0/delta-read-1.0.0-windows-x64.zip) · [Skill ZIP](https://github.com/GavinSun0711/delta-read/releases/download/v1.0.0/delta-read-skill-windows-x64.zip)

</div>

Delta Read is a **local Windows plugin for OpenAI Codex**. It cuts down the text sent back to the model when Codex rereads code or encounters repeated log lines. Once installed, it works automatically while you debug and edit files.

| What Codex reads | What Delta returns |
| --- | --- |
| A source file for the first time | The full file |
| The same file after a one-line edit | The line position and replacement text |
| The same file again with no edits | A short “unchanged” message |
| 100 identical warnings followed by a new error | One warning, a count of 99 repeats, and the full error |

## How many tokens does it save?

**Five reads with a one-line edit and revert saved 76.4–76.7% of tool output tokens.** For GPT-5, that’s 3,185 tokens down to 747, saving 2,438. Mixed logs showed a wider spread of 42.1–57.3%.

We tokenized the same outputs locally for each model. Models in a family with matching percentages share a row. [All 176 raw counts](model-results.csv)

| Model | Edit & revert | Edit each time | Chinese code | Repeated warnings | Mixed logs |
| :-- | --: | --: | --: | --: | --: |
| GPT-6.3 Astra / GPT-5 / GPT-OSS 120B | 76.5% | 74.6% | 77.1% | 96.8% | 51.8% |
| Gemini 3.5 Flash / 3.1 Pro Preview | 76.7% | 74.7% | 76.9% | 96.5% | 43.0% |
| Gemini 2.5 Pro / Flash | 76.7% | 74.7% | 76.9% | 96.5% | 43.0% |
| DeepSeek V4.1 Flash / V4 Pro / V3.2 / V3 / R1 | 76.7% | 74.9% | 76.9% | 97.0% | 53.2% |
| Qwen3.6 35B-A3B / Qwen3.5 27B | 76.6% | 74.6% | 76.9% | 96.5% | 42.1% |
| Qwen3 32B / Coder 30B-A3B / Coder Next | 76.4% | 74.2% | 77.1% | 96.7% | 53.7% |
| GLM 5.2 / 5.1 / 5 / 4.7 | 76.5% | 74.5% | 76.8% | 96.8% | 51.8% |
| Kimi K2.5 | 76.5% | 74.6% | 76.9% | 96.8% | 48.1% |
| MiniMax M3 MXFP8 / M2.5 | 76.5% | 74.6% | 76.8% | 96.8% | 45.7% |
| Devstral Small 2 24B | 76.5% | 74.5% | 77.3% | 96.7% | 57.3% |

The first three columns cover five reads each, including the initial full file. We edit and restore a Rust constant, change it on each subsequent read, then run a separate test editing Python with Chinese identifiers and comments. Repeated warnings use 100 identical lines and one new error. Mixed logs use 20 batches of five identical warnings and a numbered completion line.

Delta returned the full text (0% saved) on first reads, edits spanning both ends of a file, and logs with 100 distinct lines.

[OpenAI’s tokenizer](https://developers.openai.com/api/docs/tokenizer) groups GPT-6.x and GPT-5.x together. Both use `o200k_base` here. Gemini follows the [Google SDK local mapping](https://github.com/googleapis/python-genai/blob/v3.12.0/google/genai/_local_tokenizer_loader.py). [Pinned vocabularies and fixtures](model_benchmark.py)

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

## Install the Codex Skill

Extract the Skill ZIP into `%USERPROFILE%\.codex\skills` so [SKILL.md](skills/delta-read/SKILL.md) sits inside `delta-read`. Start a new chat and try “Use $delta-read to debug this test and report bytes saved.” The Skill works independently of hooks.

## Install the automatic plugin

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

Use Rust 1.89+ and Python 3.10+ in the source checkout. The first run downloads vocabularies. The optional last command compares Delta with RTK 1.4.0 on PATH.

```powershell
cargo build --release --locked
python test_delta.py -v
python -m pip install tiktoken==0.14.0 tokenizers==0.22.2 sentencepiece==0.2.3
python model_benchmark.py
python benchmark.py (Get-Command rtk.exe).Source
```

To test your build in Codex, copy `target/release/delta-read.exe` into `plugins/delta-read` before installation.

</details>

## When does Delta return the full file?

The hook recognizes standalone `cat`, `Get-Content` and `Get-Content -LiteralPath` commands with a single relative [supported path](src/hook.rs). Pipes, absolute paths and extra options bypass the hook.

Ordinary UTF-8 files up to 8 KiB use a per-session baseline. Delta refreshes it after four compressed reads or ten idle minutes, and sends the original whenever a diff would be longer. Logs stream separately. Lines over 64 KiB pass through.

The local `.delta-read/` directory stores path and line fingerprints, timestamps and counters. Session start and pre-compaction clear the current session’s baseline in that directory. If an earlier output was truncated or reads overlapped, request the full file. Remove the cache after use to clear the counters.

**Want Delta to support another command?** [Open an issue](https://github.com/GavinSun0711/delta-read/issues/new) with the command, a small sanitized sample and the output you expected. If Delta helps your workflow, a star helps other Codex users find it.
