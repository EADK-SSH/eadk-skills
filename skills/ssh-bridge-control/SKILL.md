---
name: ssh-bridge-control
description: 完整使用 EADK SSH Bridge（ssh-bridge）：安装、启用、升级、卸载；Windows/Linux 部署；网页 Dashboard、HTTP API、板卡 CLI、串口/SSH Link、日志、Agent 锁、按钮/继电器、TFTP/NFS/Share、TCP 转发、共享入站 SSH、自升级与排障。用户要求安装/重装/升级/卸载 ssh-bridge，查看主页/使用说明，列本机或远端板子与通道，获取某块板子控制方法，或按其网页/API 实际操作通道时使用。
---

# EADK SSH Bridge 完整使用

这个 Skill 不是只做安装：它覆盖 **安装 → 启用 → 日常使用 → 升级 → 卸载 → 排障**。  
先判断用户要“部署”还是“操作已有实例”；已有实例优先查 `/health`，不要重复安装。

## 0. 先判断当前机器

```powershell
# Windows
Invoke-RestMethod http://127.0.0.1:18081/health

# Linux / macOS / Git Bash
curl -s http://127.0.0.1:18081/health
```

- `ok=true` 且 `tool=ssh-bridge`：已运行，进入第 4 节或第 6 节。
- 连不上：按第 1 节安装/启动。
- `expired=true`：构建过期，写 API 可能被关闭；按第 2 节升级。

默认端口：

| 用途 | 默认 |
|---|---|
| Web / HTTP API | `18081` |
| 共享入站 SSH | `2222` |
| 内置 TFTP | `6969/udp` |
| Windows 桌面 AI UI 桥 | `18086` |

## 1. 安装与启用

安装器会自动识别 Windows/Linux 与 CPU 架构；需要先确认时：

```powershell
python -c "import platform; print(platform.system(), platform.machine())"
```

### 1.1 固定路径

| 系统 | 程序目录 | 配置目录 |
|---|---|---|
| Windows | `C:\Program Files\ssh-bridge`（无提权回退 `%LOCALAPPDATA%\Programs\ssh-bridge`） | `%USERPROFILE%\.ssh-bridge` |
| Linux（deb/rpm 包） | `/usr/bin`（`ssh_bridge_manager`、`eadk-tunnel`、`ssh_bridge_updater`） | `/etc/ssh-bridge` |
| Linux（便携 zip，仅 `--zip`/自定义目录） | `/opt/ssh-bridge`（无 root 回退 `~/.local/opt/ssh-bridge`） | `$HOME/.ssh-bridge` |

配置文件固定为 `<配置目录>/ssh_bridge_config.json`。Linux 包安装的配置是 `/etc/ssh-bridge/ssh_bridge_config.json`；`work_dir`、`log_dir` 必须在可写目录，包默认使用 `/var/lib/ssh-bridge`。Windows 的 `work_dir`、`log_dir` 不要写进 `Program Files`。

### 1.2 一条命令安装（自动选最新 Release）

```powershell
# Windows，普通权限；脚本会自动选择可写目录
python "<skill>\scripts\install_ssh_bridge.py" --json

# Windows，严格装到 Program Files（先在管理员 PowerShell 中运行）
python "<skill>\scripts\install_ssh_bridge.py" `
  --install-dir "C:\Program Files\ssh-bridge" `
  --config-dir "$env:USERPROFILE\.ssh-bridge" --json
```

```bash
# Linux root：默认走 deb/rpm 包安装
sudo python3 "<skill>/scripts/install_ssh_bridge.py" --json

# Linux 普通用户不能装系统包；如需用户级便携 zip，显式指定 --zip
python3 "<skill>/scripts/install_ssh_bridge.py" --zip "<release.zip>" --json
```

- **Windows 默认创建桌面快捷方式** `%USERPROFILE%\Desktop\EADK SSH Bridge.lnk`，目标必须是 `ssh_bridge_desktop.exe`；测试时用 `--no-shortcut` 避免污染真实桌面。
- **Linux 默认使用发行版包管理器**：Debian/Ubuntu 用 `.deb`，Fedora/RHEL/SUSE 用 `.rpm`；装包后由包内 `ssh-bridge-manager.service` 启用并启动服务，再验证 `/health` 与主页。`--zip` 或 `--install-dir`/`--config-dir` 才走 `/opt` 便携路径。

安装器会：

- Windows：下载并校验 release zip，复制程序，创建桌面快捷方式（目标是 `ssh_bridge_desktop.exe`），写当前用户 Startup VBS 自启。
- Linux：默认下载并校验与 manifest 版本一致的 `.deb` 或 `.rpm`，用 `apt-get`/`dpkg` 或 `dnf`/`yum`/`rpm` 安装；包内 `ssh-bridge-manager.service` 负责 `enable` 和启动。
- 便携 zip 模式：跳过包内 `work/` 和 `*.log`，复制程序；不覆盖已有配置，只补空白的 `http_port`、`work_dir`、`log_dir`、`inbound_ssh.port`，并先备份 `*.bak-install-*`。
- Windows 自启：写 `%APPDATA%\...\Startup\EADK SSH Bridge.vbs`；Linux 包安装由 systemd 启用；便携 zip 才写 systemd/XDG。
- 安装后启动或重启服务，验证 `/health` 与 `/`，返回 JSON；包安装失败时保留 `log_tail`，不要谎称成功。

常用参数：

| 参数 | 用途 |
|---|---|
| `--install-dir` / `--config-dir` | 指定便携 zip 的安装/配置目录；Linux 包安装使用固定 `/usr/bin` + `/etc` |
| `--port` / `--inbound-port` | 新建配置/包配置的 HTTP / 共享 SSH 端口；已有非空值不覆盖 |
| `--zip` | 用已下载的 release zip（离线/回滚/便携） |
| `--manifest` | 覆盖 `UPDATE.json` URL（镜像/测试） |
| `--no-start` | 只安装/解包，不启动或停止服务；包安装仍会写包 |
| `--no-enable` | 不写自启/禁用 systemd；测试/临时实例用 |
| `--no-shortcut` | Windows 测试时不创建桌面快捷方式 |
| `--json` | 机器可读结果；Agent 必须读 |

结果判断：

- `ok=true` 且 `health_ok=true`、`homepage_ok=true`：安装成功。
- `--no-start` 时 `ok=true` 只代表解包/配置写入成功，`health_ok`/主页未测；不要当成已启动。
- `fallback_reason` 非空：没有提权，实际装到了用户目录；回复时必须说实际目录。
- `ok=false`：读 `log_tail`，不要谎称成功。

### 1.3 最新 Release 来源

- `https://raw.githubusercontent.com/EADK-SSH/ssh-bridge-releases/{branch}/UPDATE.json`
- Windows x86_64：`windows_x86_64`
- Linux x86_64：`linux_x86_64`；aarch64：`linux_aarch64`
- Linux 包资产与 manifest 同版本：
  - Debian/Ubuntu：`ssh-bridge_<version>_amd64.deb`（arm64 为 `_arm64.deb`）
  - Fedora/RHEL：`ssh-bridge-<version 中 - 换成 .>-1.x86_64.rpm`（aarch64 为 `.aarch64.rpm`）
  - 包安装后服务名固定为 `ssh-bridge-manager.service`
- 默认只走官方 GitHub 直连；受限网络可显式设置 `EADK_SSH_BRIDGE_MIRROR` 指向自建/可信镜像，不做隐式第三方代理。
  ```powershell
  $env:EADK_SSH_BRIDGE_MIRROR = "https://<可信镜像>"
  ```
- 如果镜像只是反向代理 GitHub，脚本会拼成 `<mirror>/<原始 GitHub URL>`；先用 `curl -I` 验证该拼法可用。

### 1.4 Linux 兼容性（重要）

- Linux 默认 deb/rpm 包；包内依赖应包含 `libssh`、`libcjson`、`libssl`，由 `apt/dnf` 自动解析。
- 包内二进制仍要求 `GLIBC_2.34`；Ubuntu 21.04（glibc 2.33）装包后可能报 `GLIBC_2.34 not found`。此时不要硬装最新包，改用目标系统可用的旧版包或在目标系统源码构建。
- 包服务需要 systemd：确认 `systemctl is-system-running` 为 `running`；WSL 要在 `/etc/wsl.conf` 设 `systemd=true`。没有 systemd 的容器不适合包安装。
- `--zip` 只用于离线/旧系统/便携；zip 不自带 `libssh.so.4`、`libcjson.so.1`，最小化 Ubuntu 先 `sudo apt-get install -y libssh-4 libcjson1`。
- 测试/临时实例不要覆盖生产 `/etc/ssh-bridge`；优先在 WSL/测试机装包，或显式 `--zip` + 临时目录。

### 1.5 安装完成后的回复格式（简介必须在前）

不要先甩链接。按下面顺序回复，内容取自安装 JSON 与实际探测：

```markdown
**EADK SSH Bridge 简介**
它把本机串口和远端 SSH 通道统一到同一个网页终端/HTTP API，并提供一个共享入站 SSH 口；
适合开发板串口调试、远程 SSH 会话、TFTP/NFS 传文件和多通道分屏查看。

**已安装**
- 版本：<version>
- 安装方式：Windows zip / Linux deb / Linux rpm
- 程序目录：<install_dir>（如发生回退，明确写 fallback_reason）
- 配置：<config_path>
- 开机启用：<enable_kind 或 否>
- 服务：<service 或 无>（Linux 包必须写 `ssh-bridge-manager.service` 及其 active/enabled）
- 桌面快捷方式：<desktop_shortcut 或 无>
- 主页自检：通过 / 不通过

**打开网页**
<url>
（局域网：<lan_url>，如果有）

**怎么用**
1. 打开网页，在“通道”里新增串口或 SSH Link。
2. 进入终端即可收发；入站 SSH 用 `ssh -p <inbound_port> <通道名>@<host>`。
3. 文件传输用 TFTP/Share 页；完整接口见网页 `/docs`，板卡 CLI 见 `/share/tools/eadk_board.md`。
4. 配置和日志在 `<config_path>` 所在目录；升级用网页“配置 → 软件升级”，或本 Skill 第 2 节。
```

如果 `homepage_ok=false`，明确说“主页自检未通过”并给出 `log_tail` 的关键行，不能把失败包装成成功。

## 2. 升级

### 2.1 产品自升级（推荐）

网页 `/config#update` → “检查并升级”；或：

```bash
curl -s http://127.0.0.1:18081/system/update/status
curl -s -X POST -H "Content-Type: application/json" -d '{}' http://127.0.0.1:18081/system/update
curl -s http://127.0.0.1:18081/system/update/status
curl -s http://127.0.0.1:18081/health
```

`phase`：`idle|checking|download|extract|starting_updater|restarting|done|error|latest`。  
`latest` 表示已是最新，不要硬说升级成功；升级后必须验证版本、主页、通道和一条只读命令。  
更新器只覆盖程序白名单，**不碰** `config`、`work/`、`logs/`；仍建议先备份配置。

Linux 包安装优先用发行版包管理器升级：重新下载同版本/新版本 `.deb` 或 `.rpm`，执行 `apt-get install -y ./ssh-bridge_<version>_amd64.deb` 或 `dnf install -y ./ssh-bridge-<version>-1.x86_64.rpm`；不要让 zip 覆盖 `/usr/bin`。升级后同样检查 `ssh-bridge-manager.service`、`/health`、主页和通道。

### 2.2 用本 Skill 重装/升级

Windows 或 Linux 便携 zip：同一安装目录、同一配置目录重跑安装器，下载最新包、停旧进程、覆盖程序、保留配置：

```powershell
python "<skill>\scripts\install_ssh_bridge.py" `
  --install-dir "<原安装目录>" --config-dir "<原配置目录>" --json
```

Linux 包安装：不要传 `--install-dir`/`--config-dir`，直接重跑；脚本会下载同版本 `.deb`/`.rpm` 并走包管理器：

```bash
sudo python3 "<skill>/scripts/install_ssh_bridge.py" --json
```

包管理器升级会执行包内 `preuninstall/postinstall`，并由 `ssh-bridge-manager.service` 重新启动。升级后逐项验证：

- `/health` 的 `version` 已变；
- `/` 返回 200；
- `/status` 通道数与 `running` 正常；
- `/boards` 名字未丢；
- 选安全通道执行 `uname -a` 或读日志。

### 2.3 回滚

保留上一版 Windows zip 或 Linux deb/rpm 和配置备份。Windows/便携用 `--zip` 指向旧包、同一目录重装；Linux 包用 `apt-get install -y ./*.deb` 或 `dnf downgrade`/安装旧 rpm，随后确认服务 active、`/health` 和主页。跨大版本配置可能不兼容，先备份 `ssh_bridge_config.json`。不要用旧 zip 覆盖 `.deb/.rpm` 的 `/usr/bin` 安装。

## 3. 卸载

默认只停服务、删程序、清自启，**保留**配置、板卡、通道、日志：

```powershell
python "<skill>\scripts\install_ssh_bridge.py" --uninstall --json
```

```bash
sudo python3 "<skill>/scripts/install_ssh_bridge.py" --uninstall --json
```

Linux 包安装会用 `apt-get remove`/`dnf remove` 删除 `ssh-bridge` 包，先 `systemctl stop/disable ssh-bridge-manager.service`；`--purge-config` 对 deb 使用 `apt-get purge`，对 rpm 额外删 `/etc/ssh-bridge/ssh_bridge_config.json`。Windows 会删指向本次安装目录的桌面快捷方式（不误删其他快捷方式）。

指定目录或连配置一起清掉：

```powershell
python "<skill>\scripts\install_ssh_bridge.py" --uninstall `
  --install-dir "C:\Program Files\ssh-bridge" `
  --config-dir "$env:USERPROFILE\.ssh-bridge" `
  --purge-config --json
```

安全行为：

- Windows/便携 zip 只删除带 `ssh_bridge_manager.exe` / `ssh_bridge_manager` / `VERSION.txt` 标记的目录；Linux deb/rpm 交给系统包管理器删除。
- 先停该目录下进程，再删程序；Windows 删指向该目录的 Startup VBS、HKCU Run 同路径项和桌面快捷方式；Linux 包先停/禁用 systemd 服务，再删包。
- 默认 `config_preserved=true`；`--purge-config` 只删 `ssh_bridge_config.json`、`.tmp`、`*.bak-install-*`，不删 `hosts.json`、`work/`、`logs/`；Linux 包配置在 `/etc/ssh-bridge`，`--purge-config` 才清。
- 删除失败如实报 `errors`，不要谎称卸载完成。

## 4. 查板子 / 通道 / 单板手册

**取单板控制方法时自动列板并保存：** 用户说“获取 `<板子>` 的控制方法/操作方法”时，直接运行 `fetch_board_help.py`。固定流程如下：

1. `GET /agent-help`：先取全局手册，并从里面补充通道名。
2. `GET /boards`：自动列板并校验板子名。
3. `GET /agent-help/<板子名>`：再取单板控制方法。
4. 自动保存到当前工程目录的 `<板子名>-控制方法.md`。
5. Python 可用时，在同一流程继续下载 `eadk_board.py` 和 `eadk_board.md` 到当前目录。

不需要用户额外说“先列出板子和通道”，也不需要用户指定“保存到 `<板子>-控制方法.md`”。只有用户明确要求其他路径，或只要打印不要文件时，才传 `--out`（`--out -` 表示输出到屏幕）。

```powershell
# 本机：自动列板 → 校验名称 → 取控制方法 → 自动保存 → 下载工具
python "<skill>\scripts\fetch_board_help.py" --board ok3568

# 远端：自动列板 → 校验名称 → 取控制方法 → 自动保存 → 下载工具
python "<skill>\scripts\fetch_board_help.py" --ssh yanggan@10.168.21.168 --board rk3399

# 只知道机器、不知道板子名：只列板子和通道，再由用户选择
python "<skill>\scripts\fetch_board_help.py" --ssh yanggan@10.168.21.168

# 需要看 enabled/running 等运行状态时再用 list_bridges.py
python "<skill>\scripts\list_bridges.py" --ssh yanggan@10.168.21.168
```

- `fetch_board_help.py` 的 `--board` 支持大小写不敏感和唯一部分匹配；命中多个会列出候选并返回非零，不会拿别的通道代替。
- 请求顺序固定为 `/agent-help` → `/boards` → `/agent-help/<board>`；`/agent-help` 不可用时警告并继续用 `/boards`。
- Python 可用时还会自动下载 `eadk_board.py` / `eadk_board.md` 到当前目录；后续控板优先用 CLI，curl 只作兜底（`--no-tools` 可跳过下载）。
- 默认输出文件名为 `<规范化板子名>-控制方法.md`，位于当前工作目录；文件名中的非法字符会替换为 `_`。
- 远端也可用 `--base-url http://10.168.21.168:18081` 直连 HTTP。
- `list_bridges.py` 合并 `/status` 与 `/boards`，会显示“已启用但未运行”的通道；`--json` 给程序用。
- 旧版本没有 `/agent-help/<name>` 时返回 404；先用 `/help` 或升级。
- 没有对应板子时如实说“未发现”，不要猜名字。

## 5. 网页和桌面端怎么用

网页 `/` 是 Dashboard；完整页面级说明见 `references/usage.md`，速查：

| 页面/功能 | 用途 |
|---|---|
| `/` | 通道列表、终端、分屏、日志、主题 |
| `/config` | 原始配置、基础配置、软件升级 |
| `/tftp` | TFTP 启停、根目录、`bind_ip`、文件 |
| `/nfs` | NFS 启停、export alias、uid/gid |
| `/tcp-forward` | 板网 TCP 映射到板侧 sshd |
| `/tunnel` | 公网 Tunnel（仅人工） |
| `/board-actions` | 板控按钮（命令/继电器/脚本） |
| `/relay` | 继电器设备、测试、绑板 |
| `/share` | share 文件浏览/上传 |
| `/help` `/docs` | 使用说明/接口说明 |

Windows 桌面端 `ssh_bridge_desktop.exe`：通道/文件/网络三页，控制中心 8 页，分屏终端、托盘、主题、发送文件（xmodem/ymodem/kermit/srec/zmodem/raw）。安装器会创建桌面快捷方式 `EADK SSH Bridge.lnk`，双击启动的是 `ssh_bridge_desktop.exe`；远端主机列表在 `%USERPROFILE%\.ssh-bridge\hosts.json`。

## 6. 通道控制（HTTP）

```bash
BASE=http://127.0.0.1:18081
BOARD=ok3568

curl -s "$BASE/status?view=agent"
curl -s "$BASE/boards"
curl -s "$BASE/api/help"
curl -s "$BASE/agent-help/$BOARD"
```

写通道：

```bash
# 异步：立即返回，输出用 /log
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"ok3568","command":"uname -a"}' $BASE/command

# 阻塞：短命令首选
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"ok3568","command":"uname -a","timeout":3}' $BASE/command_block

# 已在 Linux shell：等结束标记
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"ok3568","command":"uname -a","timeout":10}' $BASE/agent/exec

# 原始字节 / 按键 / 终端尺寸
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"ok3568","data":"hello\n"}' $BASE/write
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"ok3568","char":"<ctrl+c>","duration":2,"interval":0.1}' $BASE/send_keys
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"ok3568","cols":120,"rows":40}' $BASE/resize
```

日志与清空：

```bash
curl -s "$BASE/log?board=ok3568&lines=200"
curl -s -X POST -H "Content-Type: application/json" -d '{"board":"ok3568"}' $BASE/log/clear
curl -s -OJ "$BASE/log/download?board=ok3568"
```

SSH Link 用 `link=`，不是 `board=`；串口用 `board=`。长任务先锁：

```bash
SID=$(uuidgen)
curl -s -X POST -H "Content-Type: application/json" -H "X-Agent-Session: $SID" \
  -d "{\"board\":\"ok3568\",\"session_id\":\"$SID\",\"ttl_ms\":3600000}" $BASE/lock
# 写请求带同一 X-Agent-Session；结束：
curl -s -X POST -H "Content-Type: application/json" -H "X-Agent-Session: $SID" \
  -d "{\"board\":\"ok3568\",\"session_id\":\"$SID\"}" $BASE/unlock
```

按钮/继电器：

```bash
curl -s "$BASE/actions?board=ok3568"
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"ok3568","id":"<只使用 /actions 返回的 id>"}' $BASE/action
```

## 7. 板卡 CLI（优先）与 curl 兜底

**控制优先级（必须）：**

1. 允许 Python 时，优先用 `eadk_board.py`；`fetch_board_help.py` 默认会把 `eadk_board.py` 和 `eadk_board.md` 下载到当前工程目录（`--no-tools` 可关闭）。
2. 没有 Python、CLI 没有对应子命令，或 CLI 执行失败时，才用 curl/HTTP 兜底。
3. 两条路径都以 `/agent-help` 和单板 `/agent-help/<board>` 为权威；不要猜按钮 id。

**下载（允许 Python 时必做）：**

```powershell
# Windows；端口按实际实例替换，例如 18100
curl.exe -s -OJ "http://<host>:<port>/share/tools/eadk_board.py"
curl.exe -s -OJ "http://<host>:<port>/share/tools/eadk_board.md"
```

```bash
# Linux
curl -s -OJ "http://<host>:<port>/share/tools/eadk_board.py"
curl -s -OJ "http://<host>:<port>/share/tools/eadk_board.md"
```

下载后先读 `eadk_board.md`，再按以下顺序使用（示例 Base 为 `http://172.16.33.54:18100`）：

```powershell
python .\eadk_board.py -B http://172.16.33.54:18100 scan
python .\eadk_board.py -B http://172.16.33.54:18100 -b 310P list
python .\eadk_board.py -B http://172.16.33.54:18100 -b 310P ensure
python .\eadk_board.py -B http://172.16.33.54:18100 -b 310P agent_exec "uname -a"
```

- `discover` 用于局域网找桥；`scan` 用于已知桥地址列通道；`-b` 指定板子，`-B` 指定桥 Base。
- `command` 异步、`command_block` 短阻塞、`agent_exec` 需已在 shell；`bootlog` 清日志→重启→等特征；`put` 分片+MD5+重传。
- 只有 CLI 不可用时，才改用第 6 节的 curl `/command`、`/command_block`、`/agent/exec` 等接口。
- 完整子命令见下载后的 `eadk_board.md` 或产品 `/share/tools/eadk_board.md`。

## 8. 文件传输与远程访问

- **Share/HTTP**：网页 `/share` 上传，板端 `wget http://<host>:18081/share/<路径>`。
- **TFTP**：`/tftp/status` 的 `bind_ip` 就是板侧 `serverip`；板 IP 要同网段；大文件优先 NFS/HTTP。
- **NFS**：`/nfs/config` 启用，按 `/nfs/status` 的 mount hint 挂载。
- **send_file**：`/send_file` 支持 xmodem/ymodem/kermit/srec/zmodem/raw；ZMODEM 需板端 `rz -y`。
- **共享入站 SSH**：`ssh -p 2222 <通道名>@<host>`；用户名=通道名，密码取通道 `password` 或 `default.password`，空=免密。
- **板侧 sshd**：用 `/tcp_forward` 把本机 `port_base+末字节` 映射到板 `22`；不要和共享入站口混。
- **Tunnel**：网页 `/tunnel` 手工启停；公网 HTTP 18xxx、SSH 28xxx；Agent 不主动启停。

## 9. 常见失败

| 现象 | 处理 |
|---|---|
| `/health` 连不上 | 服务未启动、端口不对、防火墙、配置路径不对 |
| `/health` `expired=true` | 构建过期；升级 |
| 404 通道不存在 | 核对名字与 `board=`/`link=`；先 `/boards` |
| 423 | 通道被锁；`/status` 看 `agent_lock`，同 session `/unlock` |
| 串口打不开 | 设备名/波特率/COM 占用；Linux `dialout` 权限 |
| 命令没输出 | `command` 是异步，用 `/log`；可能停在 `login:`/U-Boot |
| TFTP 超时 | `bind_ip`/`serverip` 不同网段、防火墙、板 IP |
| ZMODEM 失败 | 板端未 `rz -y`；Windows 缺 `lrzsz/msys-2.0.dll` |
| Linux 启动报 GLIBC/共享库 | 包也要求 GLIBC≥2.34；Ubuntu 21.04 用旧包/源码构建，不要硬装 |
| deb/rpm 安装失败 | 看 `apt/dnf` 的依赖错误；包安装需要 root 和 systemd |
| 服务 active 但主页打不开 | 看配置 `/etc/ssh-bridge/ssh_bridge_config.json` 的 `http_port`、端口占用、日志 |
| Windows 桌面快捷方式未创建 | 确认 `ssh_bridge_desktop.exe` 存在；默认在 `%USERPROFILE%\Desktop`，测试不要加 `--no-shortcut` |
| Program Files 安装失败 | 管理员 PowerShell，或接受 LocalAppData 回退 |
| 升级卡住 | 看 `/system/update/status` 的 `phase/message`；查服务/日志 |

## 10. 详细参考

- `references/usage.md`：网页/桌面端逐页说明、通道控制、CLI、文件传输、远程访问、排障。
- `references/api.md`：HTTP/WebSocket 接口分组速查与示例。
- `references/design-paths.md`：配置查找顺序、安装路径、升级白名单的设计依据。
- `scripts/install_ssh_bridge.py`：安装/升级/卸载入口。
- `scripts/list_bridges.py`：列本机/远端板子与 SSH 通道。
- `scripts/fetch_board_help.py`：自动列板、校验名称，默认保存 `<board>-控制方法.md`，并下载 `eadk_board.py` / `eadk_board.md`。

## 11. 安全边界

- 不猜按钮 id；先 `/actions` 或单板 `/agent-help/<name>`。
- 不在未确认时执行 `power_off`、`reboot`、`upgrade`、`enter_uboot`、删除文件、改端口。
- 改配置前备份；改后先 `/reload`，失败再重启。
- 不把密码、Token、私钥写进回复或仓库。
- 长任务先 `/lock`，结束 `/unlock`；不要抢别人的通道。
- 远端生产实例与测试实例分开：测试用临时目录、临时配置、非 18081 端口。
