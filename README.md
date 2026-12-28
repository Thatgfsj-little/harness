# harness

Windows 本地编程助手。Rust CLI，内嵌 PowerShell 请求适配器和 Python 工具执行器。模型固定为 OpenCode Go 的 deepseek-v4.1-flash。

## 快速开始

需要 Windows PowerShell、Rust 1.95，以及名为 `Ubuntu` 的 WSL 发行版。请先在 Ubuntu 内安装 `bubblewrap`、`python3`、`coreutils`，确保支持非特权用户命名空间。

在 PowerShell 中构建并记录可执行文件位置：

```powershell
git clone https://github.com/Thatgfsj-little/harness.git
cd harness
cargo build --release --locked
$h = (Resolve-Path '.\target\release\harness.exe').Path
```

首次使用模型时，在当前 Windows 账户下配置 OpenCode Go 密钥。以下命令不会覆盖已有密钥：

```powershell
$dir = Join-Path $env:LOCALAPPDATA 'HarnessLocal'
$file = Join-Path $dir 'opencode-go.dpapi'
if (-not (Test-Path $file)) {
    [void][IO.Directory]::CreateDirectory($dir)
    $secret = Read-Host 'OpenCode Go API Key' -AsSecureString
    try { [IO.File]::WriteAllText($file, (ConvertFrom-SecureString $secret)) }
    finally { $secret.Dispose() }
}
```

## 在 PowerShell 中运行

先进入要交给助手的项目目录，不要在用户主目录或磁盘根目录运行。当前目录就是工作区，默认直接修改真实文件，不会自动备份。

```powershell
# 在同一 PowerShell 窗口中切换到你的项目
Set-Location 'C:\path\to\your-project'
& $h --sandbox readonly "列出当前项目结构，并解释入口"
& $h "修复失败的测试并验证"
& $h
& $h --resume '会话ID'
```

恢复时请将占位符替换为启动时显示的十六进制 ID，使用同一工作目录和沙箱模式。交互命令：`/tools`、`/context`、`/exit`。没有命令行提示词时也可从标准输入读取 UTF-8 文本。答案写到 stdout，进度写到 stderr。

## 执行与数据边界

- 只支持已配置的 Windows 环境：Windows PowerShell、WSL Ubuntu、Bubblewrap、Python 3 和 GNU timeout。三个工具每次新建离线沙箱，不继承终端状态。/usr 只读；当前项目挂载到 /work。隔离后端不可用时报错，不切换到宿主执行。
- `workspace` 允许 shell 在项目中直接增删改文件；`readonly` 禁止写项目。沙箱不是虚拟机，不用于运行不可信的恶意程序。选定目录内的隐藏文件和密钥不会自动过滤。
- `edit` 创建文件或替换唯一文本；保留原换行，匹配不唯一则失败。`read` 支持目录及不超过 2 MiB 的 UTF-8 文件。`exec` 使用 /bin/sh，45 秒，stdout 和 stderr 各保留前 2 MiB。较长结果按约 8 KiB 生成 result://编号/字节偏移 引用。
- 只有宿主模型适配器访问官方 Go 推理端点。沿用当前 Windows 账户预先配置的 DPAPI 密钥。模型请求包括提示词、历史消息和工具结果。会话及较大结果以未加密文件保存在 `%LOCALAPPDATA%\HarnessLocal\sessions`，不自动清理。
- 中断时未返回的调用标记为结果未知，不自动重放。每轮用户输入最多 16 次模型请求；尚无自动上下文压缩、回滚、联网安装依赖或后台任务。

## 开发与验证

在工程目录使用 Rust 1.95 构建：

```text
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo test
cargo build --release
```

不使用模型即可运行 `--tool read|edit|exec`，参数为 JSON 对象。示例（Git Bash）：

```bash
./target/release/harness.exe --sandbox readonly --tool exec '{"command":"pwd"}'
```

工具调试模式下进程状态表示工具是否运行成功，命令本身的退出码在 `exit=` 字段中。

## 本机对照测试

[测试结果与限制](bench/RESULTS.md) · [原始计量记录](bench/evidence.jsonl) · [验收题库](bench/cases.py)

6 道单文件 Python 题，每题三次。双方都通过 18/18。使用的是统一沙箱适配的 Pi 1.12.0 SDK，不是默认 Pi CLI。

在 Windows 下运行 `python -B bench/cases.py` 可用构建出的程序离线校准题库。`bench/verify.py` 还会严格核对当时可执行文件的 SHA-256；仓库没有收录二进制文件，其他机器重新构建后哈希可能不同。

## 许可证

[MIT](LICENSE)
