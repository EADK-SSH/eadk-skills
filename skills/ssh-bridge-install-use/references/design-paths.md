# 设计文档中的安装/配置事实

来源（本仓库）：

- `DESIGN.md` §6.1 配置查找：
  `cwd/ssh_bridge_config.json` → `%USERPROFILE%|$HOME/.ssh-bridge/` → 遗留 `config.json`；缺失时从 example 创建用户目录副本。
- `DESIGN.md` §6.2：
  `default.http_port` 默认 18081；`work_dir` 为空时默认可执行文件同目录 `work/`；`log_dir` 默认 `{work_dir}/logs`。
- `README.md` 第 3 节：
  Windows 配置查找顺序为桌面壳同目录 → 当前目录 → `%USERPROFILE%\.ssh-bridge\ssh_bridge_config.json` → 旧名 `config.json`。
- `docs/设计文档.md` §2.9：
  - zip 便携安装形态 install-dir = 可执行文件所在目录；
  - deb/rpm 安装形态 install-dir = `/usr/bin`，存在 unit 时走 systemd。
- `DESIGN.md` §6.2 / 升级白名单：
  Windows 白名单 `ssh_bridge_manager.exe`、`ssh_bridge_desktop.exe`、`windows_manager.exe`、`eadk-tunnel.exe`、`ssh_bridge_updater.exe`、`WebView2Loader.dll`；
  Linux 白名单 `ssh_bridge_manager`、`ssh_bridge_updater`、`eadk-tunnel`、`run.sh`。
  永不碰 config/work/logs。

## 当前安装决策

- Windows：zip 装到 `C:\Program Files\ssh-bridge`（无提权回退 `%LOCALAPPDATA%\Programs\ssh-bridge`），配置放 `%USERPROFILE%\.ssh-bridge`；安装器创建桌面快捷方式，目标 `ssh_bridge_desktop.exe`，并用 Startup VBS 实现当前用户登录自启。
- Linux 默认：优先使用发行版 `.deb`/`.rpm`，程序在 `/usr/bin`，配置在 `/etc/ssh-bridge/ssh_bridge_config.json`，work/log 在 `/var/lib/ssh-bridge`；包内 `ssh-bridge-manager.service` 由 systemd 启用并启动。
- Linux 便携 zip：仅当显式 `--zip`、`--install-dir` 或 `--config-dir` 时使用；装到 `/opt/ssh-bridge`（无 root 回退 `~/.local/opt/ssh-bridge`），配置放 `$HOME/.ssh-bridge`，由 Skill 生成 systemd/XDG 自启。
- 若把 zip 便携包放到 `C:\Program Files\ssh-bridge`，必须把 `work_dir`/`log_dir` 改到用户可写目录，否则 Program Files 下无法写日志/工作区。
- 安装器不复制 release 包中的 `work/`（当前官方 Windows 包内含测试日志 `bridge_trace.log`、`shell_trace.log`，不应进入 Program Files）。
- Windows 没有官方 MSI/EXE 安装器；本 Skill 用 zip 便携包做系统目录安装，并用当前用户 Startup VBS 实现登录自启。
- Linux 包安装使用 `/usr/bin` + systemd；便携 zip 安装到 `/opt/ssh-bridge` 时由 Skill 生成 systemd unit，等价启用。
