# EADK Skills

EADK 的 Agent Skills 集合，支持通过 `npx skills add` 一键安装，也提供不依赖 Node.js/npx 的 Python 安装器。仓库采用多 Skill 目录：每个 Skill 一个独立文件夹，可以单独安装，也可以用 `--all` 安装全部。

## Skills

| Skill | 说明 |
|-------|------|
| [ssh-bridge-control](skills/ssh-bridge-control/) | EADK SSH Bridge 完整使用：安装、启用、升级、卸载；网页/HTTP/CLI 控板、串口/SSH Link、日志、锁、按钮/继电器、TFTP/NFS/Share、TCP 转发、入站 SSH、自升级与排障 |

## 安装（不依赖 npx）

仓库根目录的 `install_skill.py` 是 stdlib-only 安装器，不需要 Node.js、npm 或 npx；只需要 Python 3.8+。

Linux / macOS 下载并安装：

```bash
curl -fsSL https://raw.githubusercontent.com/EADK-SSH/eadk-skills/main/install_skill.py -o /tmp/install_skill.py
python3 /tmp/install_skill.py --skill ssh-bridge-control
```

Windows PowerShell：

```powershell
Invoke-WebRequest https://raw.githubusercontent.com/EADK-SSH/eadk-skills/main/install_skill.py -OutFile "$env:TEMP\install_skill.py"
python "$env:TEMP\install_skill.py" --skill ssh-bridge-control
```

已经从 Git 仓库取得源码时，直接运行本地文件，不需要联网下载 Skill：

```bash
git clone https://github.com/EADK-SSH/eadk-skills.git
python eadk-skills/install_skill.py --skill ssh-bridge-control
```

默认安装到当前用户的 `~/.agents/skills`。如果 Agent 使用自定义目录：

```bash
python install_skill.py --skill ssh-bridge-control --dest "/path/to/agent/skills"
python install_skill.py --all
python install_skill.py --list
```

网络受限时可显式指定镜像前缀：

```bash
EADK_SKILLS_MIRROR="https://gh-proxy.com" python3 install_skill.py --skill ssh-bridge-control
```

## 安装（有 npx 时）

先列出仓库里可用的 Skill：

```bash
npx skills add EADK-SSH/eadk-skills --list
```

安装指定 Skill 到当前用户：

```bash
npx skills add EADK-SSH/eadk-skills --skill ssh-bridge-control -g
```

也可以使用 `@skill` 简写：

```bash
npx skills add EADK-SSH/eadk-skills@ssh-bridge-control -g
```

安装仓库内全部 Skill：

```bash
npx skills add EADK-SSH/eadk-skills --all -g
```

安装到当前项目而不是用户目录时，去掉 `-g`。

## 目录结构

```text
eadk-skills/
├── README.md
├── LICENSE
├── .gitignore
├── install_skill.py
└── skills/
    └── ssh-bridge-control/
        ├── SKILL.md
        ├── references/
        │   ├── design-paths.md
        │   ├── usage.md
        │   └── api.md
        └── scripts/
            ├── install_ssh_bridge.py
            ├── list_bridges.py
            └── fetch_board_help.py
```

新增 Skill 时，在 `skills/<skill-name>/SKILL.md` 下创建入口；`SKILL.md` 的 `name` 必须与目录名一致。脚本、参考文档分别放在同级的 `scripts/`、`references/` 下。

## ssh-bridge 能做什么

- 自动识别 Windows / Linux 与 CPU 架构。
- 查询并下载 EADK SSH Bridge 最新 Release，校验版本。
- 下载默认官方 GitHub 直连；受限网络通过 `EADK_SSH_BRIDGE_MIRROR` 显式指定可信镜像，不使用隐式第三方代理。
- Windows 默认安装到 `C:\Program Files\ssh-bridge`，配置放到 `%USERPROFILE%\.ssh-bridge`，并创建桌面快捷方式（目标 `ssh_bridge_desktop.exe`）。
- Linux 默认使用 `.deb`/`.rpm` 包：程序在 `/usr/bin`，配置在 `/etc/ssh-bridge`，服务为 `ssh-bridge-manager.service`；只有显式 `--zip`/自定义目录才装到 `/opt` + `$HOME/.ssh-bridge`。
- Windows 写当前用户登录自启；Linux 包由 systemd 启用并启动，便携 zip 才写 systemd/XDG autostart。
- 安装后检查服务 active、`/health` 和主页，返回可访问地址。
- 列出本机或远端主机的板子/SSH 通道；获取单板控制方法时先读 `/agent-help`、自动列板校验，保存为 `<板子>-控制方法.md`，并下载 `eadk_board.py/.md`；控板优先 CLI，curl 兜底。
- 覆盖网页 Dashboard、HTTP API、板卡 CLI、日志、Agent 锁、按钮/继电器、TFTP/NFS/Share、TCP 转发、共享入站 SSH。
- 升级支持产品自升级、Release 重装/回滚；Linux 包用 deb/rpm 升级；卸载默认保留用户配置，支持 `--purge-config`。
- 附带 Linux glibc/运行库兼容性、Windows 提权、端口冲突、ZMODEM 等排障说明。

## 安全约定

- 仓库只放可复用的 Skill 文件，不提交真实配置、密码、Token、日志或设备私钥。
- 示例配置中的主机名、端口和路径应使用占位符。
- Windows/便携 zip 的安装/卸载脚本只操作带 EADK SSH Bridge 标记的目录，并在删除前校验目标路径；Linux deb/rpm 通过系统包管理器安装/卸载。

## License

MIT
