# EADK SSH Bridge 完整使用手册

> 适用版本：`20261212-082125`（Windows）与同代 Linux 构建。  
> 接口以目标机器实时 `GET /api/help` 为准；不同版本可能有增减。  
> 本文不写真实密码、Token 或设备私钥；示例中的 `<...>` 必须替换。

## 1. 入口与三套 SSH

| 项 | 默认值 | 说明 |
|---|---|---|
| Web / HTTP API | `http://<host>:18081/` | 网页 Dashboard 与 Agent API 同一端口 |
| 共享入站 SSH | `<host>:2222` | 用户名 = 通道名；不是板子自己的 `sshd:22` |
| 内置 TFTP | `6969/udp` | 可在 `/tftp` 或配置里改 |
| 桌面 AI UI 桥 | `18086` | 仅 Windows 桌面端，自动化用 |
| Tunnel 公网 HTTP | 18xxx | 仅网页手工启用，不写进 Agent Skill |
| Tunnel 公网 SSH | 28xxx | 仅网页手工启用；映射共享入站口 |

Linux 的 deb/rpm 安装是 `/usr/bin/ssh_bridge_manager` + `/etc/ssh-bridge/ssh_bridge_config.json` + `ssh-bridge-manager.service`；zip 便携安装才是 `/opt/ssh-bridge` + `$HOME/.ssh-bridge`。Windows zip 安装默认在 `C:\Program Files\ssh-bridge`，桌面快捷方式目标为 `ssh_bridge_desktop.exe`。

三套“SSH”不要混：

1. **共享入站 SSH**：`ssh -p 2222 <通道名>@<host>`，进入的是通道 ring（串口或 SSH-Link 的 PTY）。
2. **板子自己的 sshd**：板端 `22`，要经 `tcp_forward` 或用户自己的 `ssh -L` 才能到。
3. **Tunnel 映射的入站 SSH**：公网 `28xxx`，只是把第 1 种映射出去。

通道参数键：

- 串口板：`board=<板名>`
- SSH Link：`link=<Link名>`
- 两者互斥；写操作必须带对键，否则 404 或控错通道。

## 2. 网页 Dashboard

打开 `http://<host>:<http_port>/`。

### 2.1 通道页

- 左侧列出串口板与 SSH Link，显示 `running`、串口连接、SSH shell 连接、日志量。
- 新建/编辑通道：串口填 `serial_device`、`baudrate`、数据位/校验/停止位/流控、DTR/RTS、行尾、编码。
- SSH Link 填 `target_host`、`target_port`、`target_username`、`target_password`；这是出站登录远端 SSH 的凭据，不是入站密码。
- `enable` 控制是否启动；`discoverable` 控制是否出现在 UDP 发现列表。
- 修改后优先 `/reload` 或页面保存；保存通常写回配置并手术式热更新，HTTP 不断。

### 2.2 终端

- 支持 ANSI 颜色、回滚、选区复制/粘贴、字体缩放、查找、日志保存。
- 分屏：单窗格、左右双窗格、上下双窗格、四窗格；先点目标屏，再点左栏通道。
- 一个通道同一时间只能占一个屏；重复选择只提示，不切换。
- WebSocket `/ws/log` 负责实时输出与按键；断线时可能回退 HTTP 轮询。设备不回显时，输入看不到字符是正常的。
- 右键/发送文件支持 `xmodem`、`ymodem`、`kermit`、`srec`、`zmodem`、`raw`。
- ZMODEM 需要板端 Linux 先运行 `rz -y`；U-Boot 没有 `loadz`，不要用 ZMODEM。
- 宏指令、发送按键、清日志、下载日志、重连在通道工具栏/右键菜单。

### 2.3 文件页

- 浏览桥的 share 根目录，上传、下载、重命名、递归删除、MD5。
- 上传大文件优先用分片/断点；TFTP 默认 512 字节块，大文件容易超时，优先 NFS 或 HTTP share。
- share 根与 TFTP/NFS 共用，通常包含 `{board}/` 板目录与 `common/` 公共目录。

### 2.4 网络设备页 / 控制中心

| 页面 | 用途 |
|---|---|
| `/tftp` | TFTP 启停、端口、根目录、`bind_ip`、文件列表、上传/下载 |
| `/nfs` | NFS 启停、export alias、uid/gid |
| `/tcp-forward` | 板网 TCP 端口映射到板侧 `sshd:22` |
| `/tunnel` | 公网 Tunnel（HTTP + 可选入站 SSH）；仅人工启停 |
| `/board-actions` | 板控按钮：命令、继电器、Lua/行式脚本 |
| `/relay` | 继电器设备 CRUD、测 ON/OFF/脉冲、绑板 |
| `/share` | share 目录网页浏览与多文件上传 |
| `/config` | 原始配置、基础配置、软件升级 |
| `/help` `/docs` | 人类可读/Agent 可读帮助 |

### 2.5 配置页

- `/config`：直接编辑原始 JSON；改前备份，改后 `/reload`，失败再重启。
- `default.http_port` 改端口会影响网页地址；不要和现有实例冲突。
- `work_dir`、`log_dir` 必须在可写目录；Windows `Program Files` 下不要写工作区。
- `inbound_ssh.port` 是共享入站口；同一台机器只建议一个 manager 监听。
- `/config#update` 是软件升级区，见第 8 节。

## 3. Windows 原生桌面端

`ssh_bridge_desktop.exe` 是 Win32 原生壳，不依赖 WebView2。默认安装会在桌面创建 `EADK SSH Bridge.lnk`，目标就是它；卸载时只删除指向本安装目录的快捷方式。

- 三页：通道 / 文件 / 网络设备；控制中心 8 页：继电器、TFTP、NFS、TCP 转发、隧道、板卡按钮、单路绑定、Share 文件。
- 终端：ANSI、回滚、选区、复制/粘贴、字体缩放、日志保存。
- 分屏：单/左右/上下/四窗格；绑定规则同网页。
- 托盘：显示/隐藏、开机自启、升级、退出；关窗默认隐藏到托盘。
- 发送文件：右键/发送窗，支持 xmodem、ymodem、kermit、srec、zmodem、raw。
- 远端工具主机列表：`%USERPROFILE%\.ssh-bridge\hosts.json`，格式：
  ```json
  {"hosts":[{"name":"局域网工具主机","addr":"192.168.1.50","port":18081}]}
  ```
  改完重启桌面端。
- 自检：`ssh_bridge_desktop.exe --smoke-test`；`--self-check --screenshot a.png`；`--version`。
- 单独拷一个 exe 不能跑；同目录需要后端、运行库 DLL、`lrzsz`（ZMODEM）。

## 4. 通道控制（HTTP）

先取运行时清单，不要猜名字：

```bash
BASE=http://127.0.0.1:18081
curl -s $BASE/health
curl -s "$BASE/status?view=agent"
curl -s $BASE/boards
curl -s $BASE/api/help
curl -s $BASE/agent-help/<通道名>
```

常用写操作：

```bash
# 异步：立即 202，输出用 /log 看
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","command":"uname -a"}' $BASE/command

# 阻塞：最多等 timeout 秒，短命令首选
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","command":"uname -a","timeout":3}' $BASE/command_block

# 已在 Linux shell：等结束标记，适合脚本
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","command":"uname -a","timeout":10}' $BASE/agent/exec

# 原始字节（不自动加回车）
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","data":"hello\n"}' $BASE/write

# 重复按键：Ctrl+C、空格抢 U-Boot、方向键别名
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","char":"<ctrl+c>","duration":2,"interval":0.1}' $BASE/send_keys

# 终端尺寸（TUI 程序需要）
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","cols":120,"rows":40}' $BASE/resize
```

日志：

```bash
curl -s "$BASE/log?board=<板名>&lines=200"
curl -s "$BASE/log?board=<板名>&chars=8192"
curl -s "$BASE/log?board=<板名>&since=<epoch>"
curl -s -X POST -H "Content-Type: application/json" -d '{"board":"<板名>"}' $BASE/log/clear
curl -s -OJ "$BASE/log/download?board=<板名>"
```

建议顺序：`/log/clear` → 发命令 → sleep → `/log`，避免旧输出混入。

串口专用：

```bash
curl -s $BASE/serial/ports
curl -s -X POST -H "Content-Type: application/json" -d '{"board":"<板名>"}' $BASE/serial/open
curl -s -X POST -H "Content-Type: application/json" -d '{"board":"<板名>"}' $BASE/serial/close
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","baudrate":115200,"persist":true}' $BASE/serial/configure
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","dtr":true,"rts":true}' $BASE/serial/lines
curl -s -X POST -H "Content-Type: application/json" -d '{"board":"<板名>"}' $BASE/serial/break
```

SSH Link：

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"link":"<Link名>","target_host":"192.168.1.10","target_port":22,"target_username":"root","target_password":"<密码>"}' \
  $BASE/link/configure
curl -s -X POST -H "Content-Type: application/json" -d '{"link":"<Link名>"}' $BASE/reconnect
```

通道 CRUD/热加载：

```bash
# 新增串口板
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"op":"add","type":"serial","name":"<板名>","enable":true,"serial_device":"COM5","baudrate":115200}' \
  $BASE/boards

# 启停
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"op":"enable","type":"serial","name":"<板名>","enable":true}' $BASE/boards

# 按配置手术式同步（HTTP 不断）
curl -s -X POST -H "Content-Type: application/json" -d '{}' $BASE/reload
```

> `/boards` 的 add/link 字段随版本可能扩展；拿不准时用网页新建，或先读 `/api/help`/当前配置。

## 5. 板卡 CLI：`eadk_board.py`

产品自带 Python3 标准库 CLI，Win/Linux 同一脚本。**控板优先用 CLI**；没有 Python、CLI 无对应子命令或执行失败时，才用前面章节的 curl/HTTP 兜底。

允许 Python 时，`fetch_board_help.py` 会默认把 `eadk_board.py` 和 `eadk_board.md` 下载到当前工程目录；也可以手动下载：

```bash
curl.exe -s -OJ "http://<host>:<port>/share/tools/eadk_board.py"
curl.exe -s -OJ "http://<host>:<port>/share/tools/eadk_board.md"
```

或在桥的 `/share/tools/` 下载。端口按实例替换，例如 `18100`；默认 `18081`。

常用流程：

```bash
python eadk_board.py discover
python eadk_board.py -B http://<host>:18081 scan
python eadk_board.py -B http://<host>:18081 -b <板名> list
python eadk_board.py -B http://<host>:18081 -b <板名> state
python eadk_board.py -B http://<host>:18081 -b <板名> probe
python eadk_board.py -B http://<host>:18081 -b <板名> ensure
python eadk_board.py -B http://<host>:18081 -b <板名> agent_exec 'uname -a'
python eadk_board.py -B http://<host>:18081 -b <板名> log -n 200
python eadk_board.py -B http://<host>:18081 -b <板名> log_clear
python eadk_board.py -B http://<host>:18081 -b <板名> send_keys '<ctrl+c>'
python eadk_board.py -B http://<host>:18081 -b <板名> action <id>
python eadk_board.py -B http://<host>:18081 -b <板名> bootlog -t 120
```

大文件上传到 share：

```bash
python eadk_board.py -B http://<host>:18081 put ./rootfs.ext4 <板名>/rootfs.ext4
python eadk_board.py -B http://<host>:18081 -t 7200 put ./rootfs.ext4 <板名>/rootfs.ext4 16777216
```

`put` 会分片、算 MD5、失败重传；默认总超时 3600s。板上再用 TFTP/NFS/wget 拉。

注意：

- `command` 异步；`command_block` 短阻塞；`agent_exec` 用于已在 Linux shell 的场景，等结束标记。
- 不要在 shell 里发 `exit`，会退回 `login:`。
- 已删除别名：`send`/`cmd`/`run`/`keys`/`ctrlc`/`clear`；不要用。
- 按钮 id 只能来自 `/actions?board=` 或单板 `/agent-help/<name>`；不要猜 `power_on`/`reboot`/`upgrade`。

## 6. 文件传输

### 6.1 Share / HTTP

- 网页 `/share` 浏览、上传；`POST /share/upload` 多文件。
- 板子侧：`wget http://<host>:18081/share/<路径>`。
- 根目录与 TFTP/NFS 共用；常见 `{board}/`、`common/`。

### 6.2 TFTP

```bash
curl -s $BASE/tftp/status
curl -s $BASE/tftp/ips
curl -s "$BASE/tftp/files?path=."
curl -s -X POST -H "Content-Type: application/json" -d '{"path":"<板名>"}' $BASE/tftp/mkdir
curl -s -X POST --data-binary @./uImage "$BASE/tftp/upload?path=<板名>/uImage"
curl -s "$BASE/tftp/md5?path=<板名>/uImage"
```

板/U-Boot 侧：

```text
setenv serverip <tftp.bind_ip>
setenv ipaddr <同网段未占用 IP>
tftp 0x48000000 <板名>/uImage
```

要点：

- `bind_ip` 空时自动回退 `board_net.host_ip`；`/tftp/status` 的 `bind_ip` 就是板侧 `serverip`。
- 板子 IP 必须与 `bind_ip` 同网段；否则先修网络。
- TFTP 默认块小，大文件优先 NFS/HTTP；`/tftp/status` 有 `blksize_default`、`max_bytes_default_blksize`、`limit_hint`。
- `POST /tftp/upload` 支持 `offset` 分片和 `md5` 校验。

### 6.3 NFS

```bash
curl -s $BASE/nfs/status
curl -s -X POST -H "Content-Type: application/json" -d '{"enable":true,"export_alias":"/share"}' $BASE/nfs/config
```

板端按 `nfs/status` 的 `mount_hint` 挂载；NFS 与 TFTP/share 同根。

### 6.4 `send_file` 协议

```bash
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"board":"<板名>","protocol":"xmodem","filename":"uImage","base64":"<...>"}' \
  $BASE/send_file
curl -s "$BASE/send_file/progress?board=<板名>"
```

协议：`xmodem`、`ymodem`、`kermit`、`srec`、`zmodem`、`raw`。ZMODEM 需板端先 `rz -y`；U-Boot 无 `loadz`。

## 7. 远程访问

### 7.1 局域网

- 网页：`http://<host>:<http_port>/`
- 入站 SSH：`ssh -p <inbound_ssh.port> <通道名>@<host>`
- 用户名固定为通道名；密码取该通道 `password`，否则 `default.password`；空=免密。
- 共享口只有一个，没有每板独立端口。

### 7.2 TCP 转发到板侧 sshd

```bash
curl -s $BASE/tcp_forward/status
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"enable":true,"port_base":22000,"target_port":22}' $BASE/tcp_forward/config
curl -s "$BASE/tcp_forward/map?ip=192.168.137.100"
```

本机 `port_base + 末字节` → 板 `22`；只用 `board_net.cidr`。若已有系统 `ssh -L`，不要重复。

### 7.3 Tunnel（人工）

网页 `/tunnel` 配置并启停；HTTP 公网 18xxx，入站 SSH 公网 28xxx。Agent Skill 不主动启停 Tunnel；需要公网访问时让用户在网页操作。

## 8. 升级

### 8.1 产品自升级（推荐）

网页 `/config#update` → 检查并升级；或：

```bash
curl -s $BASE/system/update/status
curl -s -X POST -H "Content-Type: application/json" -d '{}' $BASE/system/update
# 轮询
curl -s $BASE/system/update/status
curl -s $BASE/health
```

`phase`：`idle|checking|download|extract|starting_updater|restarting|done|error|latest`。  
`percent` 只在 download 阶段有意义；`latest` 表示已是最新，不要硬说升级成功。  
升级完成后验证 `/health` 版本、主页 200、`/status`、`/boards`，并抽一个通道执行只读命令。  
升级白名单只覆盖程序文件，**不碰** `config`、`work/`、`logs/`；仍建议先备份配置。

Linux CLI：`ssh_bridge_manager update`。`.deb/.rpm` 安装也可用 `apt/dnf` 升级，但不要和 zip 覆盖混用。

### 8.2 用本 Skill 重装/升级

同一安装目录、同一配置目录重新跑安装器即可下载最新包、停旧进程、覆盖程序、保留配置：

```powershell
python "<skill>\scripts\install_ssh_bridge.py" --install-dir "<原安装目录>" --config-dir "<原配置目录>" --json
```

离线/指定版本用 `--zip`；测试用 `--no-enable` 避免改自启。升级后必须验证：

- `/health` 的 `version` 变为目标版本；
- `/` 返回 200；
- `/status` 的通道数和 `running` 正常；
- `/boards` 名字未丢；
- 选一个安全通道执行 `uname -a` 或读日志。

### 8.3 回滚

保留上一版 Windows zip 或 Linux deb/rpm 和配置备份。Windows/便携用 `--zip` 指向旧包、同一目录重装；Linux 包用 `apt-get install -y ./*.deb` 或 `dnf downgrade`/安装旧 rpm。跨大版本配置可能不兼容，先备份 `ssh_bridge_config.json`。不要用旧包覆盖 `.deb/.rpm` 的 `/usr/bin` 安装。

### 8.4 Linux deb/rpm 安装与升级

默认 `sudo python3 install_ssh_bridge.py --json` 会按发行版选择 `.deb` 或 `.rpm`，包内路径固定：

- 程序：`/usr/bin/ssh_bridge_manager`、`/usr/bin/eadk-tunnel`、`/usr/bin/ssh_bridge_updater`
- 配置：`/etc/ssh-bridge/ssh_bridge_config.json`
- 服务：`ssh-bridge-manager.service`
- 工作/日志：`/var/lib/ssh-bridge`

升级时重新运行安装器，或用包管理器安装同版本/新版本包；升级后必须验证 `systemctl is-active/is-enabled ssh-bridge-manager.service`、`/health` 和主页。旧 Ubuntu 21.04 的 glibc 2.33 不适合最新包，需用旧包或在目标系统源码构建。

## 9. 常见失败

| 现象 | 优先检查 |
|---|---|
| `/health` 连不上 | 服务未启动、端口不是 18081、防火墙、配置路径不对 |
| `/health` `expired=true` | 构建超过有效期，写 API 可能被关闭；升级 |
| 404 通道不存在 | 板名/Link 名写错，或 `board=`/`link=` 用错；先 `/boards` |
| 423 | 通道被其它 Agent 锁；`/status` 看 `agent_lock`，用同一 session `/unlock` |
| 串口打不开 | 设备名、波特率、COM 被占用；Linux 用户是否在 `dialout` |
| 命令没输出 | `command` 是异步，要 `/log`；可能停在 `login:`/U-Boot；用 `probe`/`ensure` |
| 中文乱码 | 通道 `encoding` 与设备一致；终端主题/字体 |
| TFTP 超时 | `bind_ip`/`serverip` 不同网段、防火墙、板 IP；看 `/tftp/status` |
| ZMODEM 失败 | 板端未 `rz -y`；Windows 缺 `lrzsz/msys-2.0.dll`（退出码 3221225781） |
| 网页升级无反应 | 看 `/system/update/status` 的 `phase/message`；查 `config.html` 是否加载 |
| Linux 包安装失败 | 需要 root + systemd；看 `apt/dnf` 依赖/日志；`/etc/ssh-bridge` 是否可写 |
| 服务 active 但网页打不开 | 核对 `/etc/ssh-bridge/ssh_bridge_config.json` 的 `http_port`、端口占用、`journalctl -u ssh-bridge-manager` |
| Windows 桌面快捷方式未创建 | 确认 `ssh_bridge_desktop.exe` 在安装目录；默认 `%USERPROFILE%\Desktop`；测试不要加 `--no-shortcut` |
| Linux 启动报 GLIBC/共享库 | 包也要求 GLIBC≥2.34；Ubuntu 21.04 用旧包/源码构建 |
| 桌面端双击没反应 | 同目录缺后端/DLL；不要单独拷 exe |

## 10. 安全边界

- 不猜按钮 id；先 `GET /actions?board=` 或单板 `/agent-help/<name>`。
- 不在未确认时执行 `power_off`、`reboot`、`upgrade`、`enter_uboot`、删除文件、改端口。
- 改配置前备份；改后先 `/reload`，失败再重启。
- 不把 `default.password`、`target_password`、Tunnel token 写进回复或仓库。
- 长任务先 `/lock`，结束 `/unlock`；不要抢别人的通道。
- 远端生产实例与测试实例分开：测试用临时目录、临时配置、非 18081 端口。
