---
name: delta-read
description: Reduce tool output tokens on Windows x64 when repeatedly inspecting small files during debugging, folding repetitive logs, or checking Delta Read savings. Use for requests such as 省 Token、增量读文件、折叠重复日志 or Delta 统计.
---

# Delta Read

Run `scripts/delta-read.exe` relative to this SKILL.md. Use its absolute path in PowerShell and keep the working directory at the user's project. The bundled command works independently of Codex hooks.

## Repeated reads

Generate a fresh key once with `[guid]::NewGuid().ToString('N')`. Reuse the literal 32 hex characters across shell calls in this task. Start a new key after context compaction or loss of the previous text.

```powershell
& $delta read $key 'src/main.rs'
& $delta read $key 'src/main.rs' --full
```

Substitute the absolute executable path and key for the variables in each new shell. Read sequentially. The first call returns the file. Subsequent calls can compact UTF-8 files up to 8 KiB. For larger files prefer targeted searches or a line range.

For `after line N: remove R, insert I`, retain N lines of the prior version, replace the next R lines with the I returned lines, then retain the suffix. Treat `unchanged` as a reference to the previous read. Use `--full` to restore a missing or truncated baseline or verify exact text before relying on it.

## Logs and statistics

- Read a `.log` with the same command to fold consecutive duplicates. The marker counts additional copies. Use `--full` for exact log text.
- For requested noninteractive commands, use a direct executable and arguments, e.g. `& $delta run cargo test`. Only stdout is folded. Preserve stderr and the exit status when reporting failures.
- `& $delta stats` reports cumulative bytes for this working directory across sessions. For task-only savings, subtract starting counters from ending counters. Report byte savings as bytes. Cache and counters live in `.delta-read/`.
