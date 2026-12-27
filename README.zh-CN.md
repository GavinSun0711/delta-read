<div align="center">

# Delta Read · 轻量级 Codex Token 节省工具

[![Windows x64](https://img.shields.io/badge/Windows-x64-0078D4)](https://github.com/GavinSun0711/delta-read/releases/latest)
[![Rust](https://img.shields.io/badge/Rust-425_KiB-b45309)](https://github.com/GavinSun0711/delta-read/tree/main/src)
[![Latest release](https://img.shields.io/github/v/release/GavinSun0711/delta-read?color=15803d)](https://github.com/GavinSun0711/delta-read/releases/latest)

[English](README.md) · [简体中文](README.zh-CN.md) · [下载 Windows x64 版](https://github.com/GavinSun0711/delta-read/releases/download/v1.0.0/delta-read-1.0.0-windows-x64.zip)

</div>

Delta Read 是给 **Windows 上用 Codex 写代码、调 Bug 的人**做的本地插件。它自动精简 Codex 读到的文件和日志，减少重复内容占用的上下文。装好后，照常让 Codex 查代码、改文件、跑测试就行。

| Codex 在做什么 | Delta 让它看到什么 |
| --- | --- |
| 第一次读一份代码 | 完整文件 |
| 刚改了一行，又读同一份代码 | 改动位置和新的那一行 |
| 文件没变，又读了一次 | 一条“文件未变化”的提示 |
| 读到连续 100 条相同警告，最后出现一个新错误 | 第一条警告、重复 99 次的计数和完整的新错误 |

## 能省多少 Token？

下表按各模型的分词器统计**工具返回给模型的文本**。每格依次是原始 Token 数、使用 Delta 后的 Token 数和节省比例。

| 模型 | 同一文件读 5 次，期间修改并恢复一行 | 100 条相同警告 + 1 条新错误 |
| --- | ---: | ---: |
| GPT-6.3 Astra | 3,185 → 747（**76.5%**） | 807 → 26（**96.8%**） |
| GPT-5 | 3,185 → 747（**76.5%**） | 807 → 26（**96.8%**） |
| DeepSeek V3 | 3,375 → 785（**76.7%**） | 907 → 27（**97.0%**） |

GPT-6.x 和 GPT-5.x 在 [OpenAI 分词工具](https://developers.openai.com/api/docs/tokenizer) 中属于同一组，这里统一用 `o200k_base` 计数。DeepSeek 一行使用 [DeepSeek V3 官方分词器](https://huggingface.co/deepseek-ai/DeepSeek-V3/blob/main/tokenizer.json) 对相同文本离线计数。[查看样本和复测步骤](#对照测试)

## 改一行代码，Codex 会看到什么？

比如把配置文件第 42 行的超时时间改为 5 秒。Codex 再次执行 `Get-Content config.toml` 时，Delta 可以只返回这两行。

```text
[Delta after line 41: remove 1, insert 1 | full: Get-Content -Raw]
timeout_ms = 5000
```

意思是保留前 41 行，用下面的新值替换第 42 行。这个过程只改变发给 Codex 的读取结果，文件内容由你和 Codex 的编辑操作决定。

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

<details>
<summary>复现测试</summary>

在源码目录中使用 Rust 1.89+ 和 Python 3.10+。先运行双分词器测试。最后一条命令可选，用于和已加入 PATH 的 RTK 1.4.0 对比。

```powershell
cargo build --release --locked
python test_delta.py -v
python -m pip install tiktoken==0.14.0 tokenizers==0.22.2
Invoke-WebRequest https://huggingface.co/deepseek-ai/DeepSeek-V3/resolve/main/tokenizer.json -OutFile target/deepseek-v3.json
python benchmark.py --deepseek target/deepseek-v3.json
python benchmark.py (Get-Command rtk.exe).Source
```

如需在 Codex 中试用自行编译的版本，安装前将 `target/release/delta-read.exe` 复制到 `plugins/delta-read`。

</details>

## 什么时候返回全文？

钩子匹配独立的 `cat`、`Get-Content` 和 `Get-Content -LiteralPath`，仅支持单个相对路径。[查看支持的扩展名](src/hook.rs)。绝对路径、管道和其他参数会绕过插件。

普通 UTF-8 文件在 8 KiB 以内时使用会话缓存。连续压缩四次、间隔十分钟或差异比原文更长时，Delta 会重新给出全文。日志单独流式处理，超过 64 KiB 的单行直接透传。

当前目录的 `.delta-read/` 存放路径与行的指纹、时间和计数。会话启动及上下文压缩前，插件会清空当前目录内该会话的基准。若上次输出被截断，或同一文件被并发读取，请强制读取全文。停用后可删除缓存目录清零统计。

**想让 Delta 支持更多命令？** 欢迎附上命令、脱敏样本和预期输出，[提交 Issue](https://github.com/GavinSun0711/delta-read/issues/new)。如果 Delta 帮你节省了上下文，欢迎点个 Star，让更多 Codex 用户找到它。
