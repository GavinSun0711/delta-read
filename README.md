# Delta Read 1.0.0

Windows x64 的 Codex 本地插件。一个 425 KiB 的 Rust 可执行文件，运行时无需 Python、网络、后台服务或 API 密钥。

## 安装与卸载

将 ZIP 解压到固定位置，在包含本文件和 .agents 的目录中打开 PowerShell。安装会为当前用户注册本地插件目录。

```powershell
codex plugin marketplace add (Get-Location).Path
codex plugin add delta-read@delta-local
```

重启 Codex，在 /hooks 检查并信任 Delta Read 的 PreToolUse、SessionStart 和 PreCompact 三个钩子，再开新会话。卸载用 `codex plugin remove delta-read@delta-local`。

## 快速验证

让 Codex 在本目录依次单独运行两次 `Get-Content README.md`。第一次返回全文，第二次应出现 Delta unchanged。普通 PowerShell 终端里的 Get-Content 不受影响。

也可在 PowerShell 直接试用。以下会话键仅供演示，重复读取时使用相同的 32 位十六进制字符串。

```powershell
$delta = (Resolve-Path .\plugins\delta-read\delta-read.exe).Path
$session = 'a' * 32
& $delta read $session README.md
& $delta read $session README.md
& $delta read $session README.md --full
& $delta stats
```

在目标项目内运行 `& $delta stats` 查看当前目录累计的调用次数、输入、输出和节省字节数。用 `& $delta run cargo test` 折叠非交互式命令的标准输出。标准错误直接透传，程序退出码保留。

## 读取规则

- Windows PowerShell 下仅匹配独立的 cat、Get-Content 或 Get-Content -LiteralPath 及单个相对路径。支持常见代码和文本扩展名。绝对路径、管道、组合命令及其他参数会绕过插件。
- 普通文件限制为 8 KiB 以内的 UTF-8 文本。第一次输出全文。此后用公共前后缀定位变更，after line N 表示保留前 N 行，再删除指定行数并插入后附行。差异不比原文短时输出全文。连续压缩四次或间隔十分钟后重新给出全文。
- .log 文件流式处理，合并连续且完全相同的 UTF-8 整行，标记数字表示首行以外的次数。超过 64 KiB 的单行直接透传。需要精确原文时使用 `Get-Content -Raw README.md` 或直接调用 read 加 --full。
- 差异基于同一目录和会话上一次经 Delta 读取的文件。-Raw 绕过缓存，--full 会更新基准。并发读取同一文件、输出截断或切换目录后，若缺失历史内容请强制读取全文。
- 当前目录 .delta-read 保存路径与行的指纹、时间和计数。SessionStart 和 PreCompact 清空当前目录该会话的基准。stats.json 跨会话累计，可在停用后删除。缓存不可写时普通读文件回退到全文。

## 对照测试

Windows x64，RTK 1.4.0，tiktoken 0.14.0，o200k_base。表中为标准输出 Token 数。代码样本为本项目 src/main.rs，五次读取顺序为原文、原文、修改一个常量、保持修改、恢复原文。日志分别用 100 条重复警告加一条不同错误、100 条编号不同的记录。

| 场景 | 原文 | Delta | RTK read 或 log | RTK read aggressive |
| --- | ---: | ---: | ---: | ---: |
| 首次读取 | 637 | 637 | 637 | 245 |
| 五次读改 | 3185 | 747 | 3185 | 1225 |
| 重复警告 | 807 | 26 | 63 | — |
| 不同编号 | 600 | 600 | 34 | — |

RTK 激进读取和日志摘要会改变保留的信息量。Delta 首次提供完整代码，保留不同编号的各行。五次读改测试中 Delta 进程耗时中位数约 15 ms，包含启动时间。测试未覆盖整场模型消耗和编程成功率。

## 从源码复测

源码目录使用 Rust 1.89+。运行 `cargo build --release --locked` 后，将 target/release/delta-read.exe 复制到 plugins/delta-read。运行 `python test_delta.py -v` 执行回归测试。对照测试另需 tiktoken 和 RTK，运行 `python benchmark.py 路径\rtk.exe`。
