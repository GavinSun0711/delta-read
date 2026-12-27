<div align="center">

# Delta Read

**让 Codex 再次读文件时，只看改动的部分。**

[![Windows x64](https://img.shields.io/badge/Windows-x64-0078D4)](https://github.com/GavinSun0711/delta-read/releases/latest)
[![Rust](https://img.shields.io/badge/Rust-425_KiB-b45309)](https://github.com/GavinSun0711/delta-read/tree/main/src)
[![Latest release](https://img.shields.io/github/v/release/GavinSun0711/delta-read?color=15803d)](https://github.com/GavinSun0711/delta-read/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [下载 Windows x64 版](https://github.com/GavinSun0711/delta-read/releases/download/v1.0.0/delta-read-1.0.0-windows-x64.zip)

</div>

假设 Codex 已经读过一份配置文件，你刚改了第 42 行的超时时间。再次读取时，Delta 只需返回两行。

```text
[Delta after line 41: remove 1, insert 1 | full: Get-Content -Raw]
timeout_ms = 5000
```

第一行告诉 Codex 保留前 41 行，用下面的内容替换第 42 行。如果接下来文件没有变化，再读一次就只会收到 `[Delta unchanged | full: Get-Content -Raw]`。

在[五次读改测试](#对照测试)中，工具输出从 **3,185 个 Token 降至 747 个**。Delta 是一个 425 KiB 的 Rust 可执行文件，完全在本地运行，无需 API 密钥、Python 环境或后台服务。

## 先试用

解压 [Windows 安装包](https://github.com/GavinSun0711/delta-read/releases/latest)，在 README 所在目录打开 PowerShell。安装插件前就可以运行下面的演示。

```powershell
$delta = (Resolve-Path .\plugins\delta-read\delta-read.exe).Path
$session = [guid]::NewGuid().ToString('N')
& $delta read $session README.md
& $delta read $session README.md
& $delta read $session README.md --full
& $delta stats
```

第二次读取应显示 `unchanged`，第三次强制读取全文并刷新缓存。`stats` 按当前目录跨会话累计，单位是**字节**。

## 接入 Codex

把解压后的文件夹放在固定位置。使用支持插件和钩子的 Codex CLI，在该目录执行以下命令。

```powershell
codex plugin marketplace add (Get-Location).Path
codex plugin add delta-read@delta-local
```

重启 Codex，在 `/hooks` 中检查并信任 **PreToolUse**、**SessionStart** 和 **PreCompact**。新开一个会话，让 Codex 在此目录分两次单独执行 `Get-Content README.md`，观察第二次的输出。

- **查看原文**时用 `Get-Content -Raw README.md` 绕过插件。直接调用 Delta 的 `--full` 还会刷新差异基准。
- **折叠日志**时直接读取 `.log` 文件，或运行 `& $delta run cargo test`。只合并连续且完全相同的 UTF-8 整行，重复次数从第二行算起。命令的标准错误和退出码会保留。
- **卸载插件**时运行 `codex plugin remove delta-read@delta-local`。

## 对照测试

测试环境为 Windows x64、`tiktoken 0.14.0`、`o200k_base` 和 [RTK 1.4.0](https://github.com/rtk-ai/rtk/releases/tag/v1.4.0)。表中数字为标准输出的 Token 数。

| 场景 | 原文 | Delta | RTK read 或 log | RTK 激进模式 |
| :-- | --: | --: | --: | --: |
| 首次读取代码 | 637 | 637 | 637 | **245** |
| 五次读改 | 3,185 | **747** | 3,185 | 1,225 |
| 重复警告 | 807 | **26** | 63 | — |
| 编号不同的日志 | 600 | 600 | **34** | — |

五次读改使用 [main.rs](src/main.rs)，先读原文两次，改一个常量后再读两次，最后恢复原文再读一次。Delta 进程耗时中位数约 15 毫秒，包含启动时间。日志样本分别为 100 条相同警告加一条不同错误，以及 100 条编号不同的记录。Delta 会保留每个不同编号，RTK 可以进一步摘要。

测试只统计工具输出。整场对话的模型用量和编程成功率仍待实测。

<details>
<summary>复现测试</summary>

在源码目录中使用 Rust 1.89+、Python 3.10+，并将 RTK 1.4.0 加入 PATH。最后两条命令用于[对照测试](benchmark.py)。

```powershell
cargo build --release --locked
python test_delta.py -v
python -m pip install tiktoken==0.14.0
python benchmark.py (Get-Command rtk.exe).Source
```

如需在 Codex 中试用自行编译的版本，安装前将 `target/release/delta-read.exe` 复制到 `plugins/delta-read`。

</details>

## 什么时候返回全文？

钩子匹配独立的 `cat`、`Get-Content` 和 `Get-Content -LiteralPath`，仅支持单个相对路径。[查看支持的扩展名](src/hook.rs)。绝对路径、管道和其他参数会绕过插件。

普通 UTF-8 文件在 8 KiB 以内时使用会话缓存。连续压缩四次、间隔十分钟或差异比原文更长时，Delta 会重新给出全文。日志单独流式处理，超过 64 KiB 的单行直接透传。

当前目录的 `.delta-read/` 存放路径与行的指纹、时间和计数。会话启动及上下文压缩前，插件会清空当前目录内该会话的基准。若上次输出被截断，或同一文件被并发读取，请强制读取全文。停用后可删除缓存目录清零统计。

**遇到关键信息丢失的情况？** 欢迎附上命令、脱敏的小样本和预期输出，[提交 Issue](https://github.com/GavinSun0711/delta-read/issues/new)。如果 Delta 帮你节省了上下文，欢迎点个 Star，让更多 Codex 用户找到它。
