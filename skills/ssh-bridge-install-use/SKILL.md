---
name: ssh-bridge-install-use
description: 安装、启用、升级、卸载并交付 EADK SSH Bridge（ssh-bridge）最新 Release，也能列出本机/远端主机的板子和 SSH 通道、抓取单板控制方法。用户要求在当前 Windows/Linux 机器上安装或部署 ssh-bridge、下载最新 release、放到系统安装目录、配置到用户 .ssh-bridge、开机启用、验证主页并返回访问地址/使用说明，或要求卸载 ssh-bridge、查询板子/通道、获取某块板子控制方法时使用。也用于升级/重装并跑安装后冒烟。
---

# EADK SSH Bridge 安装、启用与卸载

把最新 Release 安装到当前机器，启用为登录自启，验证 `/health` 和主页，然后把“简介 → 网页地址 → 怎么用”返回给用户。

## 固定事实（已在设计文档确认）

- 配置文件目录是 `%USERPROFILE%\.ssh-bridge`（Windows）或 `$HOME/.ssh-bridge`（Linux），不是安装目录。
- Windows 默认安装目录：`C:\Program Files\ssh-bridge`（需要管理员权限）；没有提权时脚本回退到 `%LOCALAPPDATA%\Programs\ssh-bridge`。
- Linux 默认安装目录：`/opt/ssh-bridge`（需要 root）；否则 `~/.local/opt/ssh-bridge`。
- 配置文件：`<config-dir>\ssh_bridge_config.json`；设计文档允许的查找顺序也包含 exe 同目录/当前目录，但安装时统一放用户目录。
- 包内 `work/` 是测试残留，不要复制；只在 `work_dir`/`log_dir` 为空时补到配置目录，避免 Program Files 只读。
- 最新版查询：
  - `https://raw.githubusercontent.com/EADK-SSH/ssh-bridge-releases/{platform}_{arch}/UPDATE.json`
  - Windows x86_64 当前 branch：`windows_x86_64`
  - Linux x86_64：`linux_x86_64`；aarch64：`linux_aarch64`

## 执行流程

1. 读取 `scripts/install_ssh_bridge.py` 的参数（不需要全文背下来）。
2. 先检测系统与架构：

```powershell
python -c "import platform; print(platform.system(), platform.machine())"
```

3. 运行安装器。普通权限先跑一次，脚本会自动选择可写目录并输出 JSON：

```powershell
python "<skill>/scripts/install_ssh_bridge.py" --json
```

Linux root/系统安装：

```bash
sudo python3 "<skill>/scripts/install_ssh_bridge.py" --json
```

如果 Windows 要严格装到 `C:\Program Files\ssh-bridge`，先手动以管理员身份打开 PowerShell，再执行（`Start-Process` 的数组参数不会自动给含空格路径加引号，容易拆错参数）：

```powershell
python "<skill>\scripts\install_ssh_bridge.py" --install-dir "C:\Program Files\ssh-bridge" --config-dir "$env:USERPROFILE\.ssh-bridge" --json
```

4. 读取 JSON：
   - `ok=true`：安装、启动、主页校验通过。
   - `fallback_reason` 非空：说明没有提权，实际装到了用户目录；在最终回复里明确写实际目录。
   - `health_ok=false` 或 `homepage_ok=false`：读 `log_tail`，不要谎称成功。
   - `enabled=true`：Windows 已写当前用户 Startup VBS；Linux 已 systemd enable 或 XDG autostart。
5. 可选：重装/换版本时用 `--zip` 指向已下载包；正常交付用默认证最新 Release。
6. 用户要求卸载时，直接走下面的卸载流程，不要先下载 Release。

## 卸载

默认只卸载程序、停服务、清理自启项，**保留** `%USERPROFILE%\.ssh-bridge` 下的配置、板卡、通道和日志。不要默认删配置，除非用户明确要求连配置一起清掉。

```powershell
python "<skill>\scripts\install_ssh_bridge.py" --uninstall --json
```

Windows 如果装在 `C:\Program Files\ssh-bridge`，用管理员 PowerShell 执行同一条命令。Linux 用 root 卸载系统级 systemd，普通用户卸载用户级 unit/XDG 自启：

```bash
sudo python3 "<skill>/scripts/install_ssh_bridge.py" --uninstall --json
```

指定自定义目录或连配置一起清掉：

```powershell
python "<skill>\scripts\install_ssh_bridge.py" --uninstall `
  --install-dir "C:\Program Files\ssh-bridge" `
  --config-dir "$env:USERPROFILE\.ssh-bridge" `
  --purge-config --json
```

卸载器行为：

- 只删除带 `ssh_bridge_manager.exe` / `ssh_bridge_manager` / `VERSION.txt` 标记的目录，拒绝把任意路径当安装目录删。
- 先停该安装目录下的 manager/desktop 进程，再删程序目录。
- Windows 删除指向该目录的 Startup VBS，以及 HKCU Run 中同路径的 `EADK SSH Bridge` 值；不碰其他自启项。
- Linux `systemctl disable --now ssh-bridge.service`，删除 system/user unit；再清理 XDG autostart。
- 默认保留配置；`--purge-config` 只删除 `ssh_bridge_config.json`、`.tmp` 和 `*.bak-install-*`，不删 `hosts.json`、`work/`、`logs/` 或整个 `.ssh-bridge` 目录。
- 返回 JSON 中的 `stopped_pids`、`autostart_removed`、`config_preserved`、`errors` 用于核对结果；删不掉时不要谎称成功。

卸载后回复用户时，按“已停止的进程 → 已删除的程序目录 → 已清理的自启项 → 配置是否保留 → 残留错误”说明；没有错误再报“卸载完成”。

## 查板子 / 通道 / 单板控制方法

安装或连接成功后，优先用 API 查询，不要猜通道名：

```powershell
# 本机：列出串口板子和 SSH 通道
python "<skill>\scripts\list_bridges.py"

# 远端：通过 SSH 在其本机 localhost 查询（需要已配置免密 SSH）
python "<skill>\scripts\list_bridges.py" --ssh yanggan@10.168.21.168

# 也可以直接访问远端 HTTP
python "<skill>\scripts\list_bridges.py" --base-url http://10.168.21.168:18081

# 取某块板子的控制方法，保存为 Markdown
python "<skill>\scripts\fetch_board_help.py" --board ok3568 --out ".\ok3568-控制方法.md"
```

- `list_bridges.py` 合并 `/status` 和 `/boards`，同时显示已启用但未运行的通道；输出可直接给用户看，`--json` 便于程序处理。
- `fetch_board_help.py` 读取 `/agent-help/<board>`；旧版本没有该接口时会返回 404，此时先用 `/help` 或升级到最新 Release。
- 远端查询优先用 `--ssh`：不要求远端 HTTP 端口对公网开放，只要 SSH 可达；`--base-url` 适合局域网直连。
- 没有对应板子时如实说“未发现”，不要用别的通道名代替，也不要猜 `power_on`/`reboot` 等按钮 id。

## 安装器做的事

- 下载并校验 release zip（manifest version == zip `VERSION.txt`）。
- 复制可执行文件/运行库/文档，跳过包内 `work/` 和 `*.log`。
- 不覆盖已有配置；只补空白的 `default.http_port`、`work_dir`、`log_dir`、`inbound_ssh.port`，并先备份为 `*.bak-install-<时间>`。
- Windows：启动 `ssh_bridge_manager.exe`（无窗口），写
  `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\EADK SSH Bridge.vbs`
  实现当前用户登录自启。
- Linux：写 systemd unit（root 为 system，否则 user）并 `enable --now`；systemd 不可用时回退 XDG autostart + 后台进程。
- 验证 `GET /health`（`tool=ssh-bridge`）和 `GET /`（HTTP 200 且是 HTML）。

## 返回给用户的格式（简介必须在前）

按以下顺序，不要先甩链接：

```markdown
**EADK SSH Bridge 简介**
它把本机串口和远端 SSH 通道统一到同一个网页终端/HTTP API，并提供一个共享入站 SSH 口；
适合开发板串口调试、远程 SSH 会话、TFTP/NFS 传文件和多通道分屏查看。

**已安装**
- 版本：<version>
- 程序目录：<install_dir>
- 配置：<config_path>
- 开机启用：<enable_kind 或 否>
- 主页自检：通过 / 不通过

**打开网页**
<url>
（局域网：<lan_url>，如果有）

**怎么用**
1. 打开网页，在“通道”里新增串口或 SSH Link。
2. 进入终端即可收发；入站 SSH 用 `ssh -p <inbound_port> <通道名>@<host>`。
3. 文件传输用 TFTP/Share 页；详细 API 见网页 `/docs`。
4. 配置和日志在 `<config_path>` 所在目录，升级用网页“配置 → 软件升级”。
```

## 常见失败

- Windows `Program Files` 拒绝访问：必须提权，或接受 `%LOCALAPPDATA%\Programs\ssh-bridge` 回退；不要假装已装到 Program Files。
- GitHub 直连慢/被重置：安装器会自动尝试 `https://gh-proxy.com/` 镜像；也可用 `--zip` 指向已下载的官方包。
- 端口被旧实例占用：先查 `/health`；若是同产品旧实例，先停再装，不要盲目换端口。
- Linux 最新 zip 里的二进制要求 `GLIBC_2.34`；Ubuntu 21.04（glibc 2.33）会报 `GLIBC_2.34 not found`，安装器返回 `ok=false` 且 `log_tail` 有该错误。此时改用发行版 `.deb`/`.rpm`，或在目标系统上从源码构建；不要谎称升级成功。
- Linux 运行库：zip 不自带 `libssh.so.4` / `libcjson.so.1`；最小化 Ubuntu 先 `sudo apt-get install -y libssh-4 libcjson1`，否则会报 `error while loading shared libraries`。
- 主页 200 但 `homepage_ok=false`：通常是拿到错误页面/空页，读 `log_tail`。

## 参考

- `references/design-paths.md`：设计文档中的配置查找、安装形态、升级白名单。
- `scripts/install_ssh_bridge.py`：唯一安装入口；不要手写一套 Shell 复制逻辑绕过它。
