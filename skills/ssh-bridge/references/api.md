# HTTP / WebSocket 接口速查（快照）

> 版本快照：`20261212-082125`。  
> **权威清单**：目标机器 `GET /api/help`（JSON）与 `GET /operations`；本页只做分组说明，版本升级后以运行时为准。  
> 写操作必须带 `board=`（串口）或 `link=`（SSH Link），不要混用。

## 1. 元数据 / 发现

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 存活、版本、端口、`bridge_count`、`expired` |
| GET | `/status` | 全部通道；`?board=`/`?link=` 单通道；`view=agent` 精简 |
| GET | `/boards` | 已配置板卡/SSH Link |
| GET | `/api/help` | 机器可读操作表（首选） |
| GET | `/operations` | 公开操作表 |
| GET | `/agent-help` | 全局 Agent 手册 |
| GET | `/agent-help/<通道名>` | 单板/单 Link 控制页（命令已填名） |
| GET | `/help` / `/docs` | 人类可读说明（兼容） |
| GET | `/agent/scan` | 扫描板网/本机网络与登录候选 |
| GET | `/agent/state` | 通道状态；`?board=`/`?link=` |
| GET | `/agent/probe` | 探测 shell/login/uboot/disconnected |
| GET | `/serial/ports` | 枚举 COM/tty |
| GET | `/ui_settings` | 主题/语言/导航方式 |
| GET | `/share/tools/eadk_board.py` | 板卡 CLI 脚本 |

## 2. 通道 IO

| 方法 | 路径 | 参数/说明 |
|---|---|---|
| POST | `/command` | `board|link, command, session_id?, note?`；异步，通常 202 |
| POST | `/command_block` | 同上 + `timeout?`；短命令阻塞等输出 |
| POST | `/agent/exec` | 同上 + `timeout?`；Linux shell 等结束标记 |
| POST | `/write` | `board|link, data|hex|base64, encoding?, session_id?`；原样写，不自动回车 |
| POST | `/send_keys` | `board|link, char|keys, duration?, interval?`；重复按键 |
| POST | `/resize` | `board|link, cols, rows, session_id?`；终端尺寸 |
| POST | `/reconnect` | `board|link`；串口重开/SSH 重连 |
| GET | `/ws/log` | WebSocket；`?board=`/`?link=`；上行 binary 日志，下行按键 |
| POST | `/send_file` | `board|link, hex|base64, protocol?, filename?, timeout_ms?` |
| GET | `/send_file/progress` | `?board=` |

协议：`xmodem`、`ymodem`、`kermit`、`srec`、`zmodem`、`raw`。

## 3. 日志

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/log` | `board|link, lines?, chars?, since?, epoch?, full?` |
| GET | `/log/download` | 下载附件；`raw?` |
| POST | `/log/clear` | 清内存/磁盘缓存 |
| POST | `/log/disk` | `enabled` 开关磁盘日志 |
| GET | `/agent/log` | Agent 精简日志；`all=1` |
| POST | `/agent/mark` | 在日志打标记 |

`/log` 的 `since` + `epoch` 用于增量游标；响应头 `X-Log-Epoch`、`X-Log-Total`。

## 4. 串口

| 方法 | 路径 | 参数 |
|---|---|---|
| POST | `/serial/open` | `board` |
| POST | `/serial/close` | `board` |
| POST | `/serial/break` | `board` |
| POST | `/serial/configure` | `board, baudrate?, databits?, parity?, stopbits?, flowcontrol?, timestamp?, persist?` |
| POST | `/serial/lines` | `board, dtr?, rts?` |

## 5. SSH Link

| 方法 | 路径 | 参数 |
|---|---|---|
| POST | `/link/configure` | `link, target_host?, target_port?, target_username?, target_password?, port?, timestamp?` |
| POST | `/channel/configure` | `board|link, timestamp?, persist?` |
| POST | `/reload` | 按配置手术式同步；HTTP 不断 |

## 6. 通道 CRUD

| 方法 | 路径 | 参数 |
|---|---|---|
| GET/POST | `/boards` | `op=add|delete|enable|set_actions|set_relay_actions|set_buttons`, `type=serial|ssh`, `name`, `enable`, `port`, `serial_device`, `baudrate`, `actions`, `relay_actions` |
| POST | `/reload` | 应用配置变更 |

新增 SSH Link 时字段随版本可能扩展；拿不准先用网页新建。

## 7. 按钮 / 继电器 / 锁

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/actions` | `board|link, view?=agent`；`buttons` 合并视图 |
| POST | `/action` | `board|link, id`；执行按钮（测时不要求 enable） |
| GET | `/relay-actions` | 板级继电器绑定 |
| GET/POST | `/relays` | 设备列表；`op=set|delete|test` |
| POST | `/lock` | `board|link, session_id, ttl_ms?`；默认 1000ms，上限 86400000 |
| POST | `/unlock` | `board|link, session_id` |

写请求可带 `X-Agent-Session: <session_id>`；被其它 session 占用返回 423 `agent_lock`。

## 8. 文件 / TFTP / Share / NFS

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/tftp/status` | `bind_ip`、`root`、`running`、块大小/限制 |
| GET | `/tftp/ips` | 本机 IPv4 |
| GET/POST | `/tftp/config` | `enable?, port?, root?, bind_ip?, create_board_dirs?, allow_write?` |
| GET | `/tftp/files?path=` | 列目录 |
| GET | `/tftp/abspath?path=` | 绝对路径 |
| POST | `/tftp/mkdir` | `path` |
| POST | `/tftp/upload` | `path, offset?, md5?`；body=原始字节 |
| GET | `/tftp/download` | `path` |
| GET | `/tftp/md5` | `path` |
| POST | `/tftp/delete` | `path, recursive?` |
| POST | `/tftp/rename` | `path, new_name` |
| GET | `/share` | share 页面 |
| POST | `/share/upload` | multipart；`dir?` |
| GET | `/share/<path>` | 下载 share 文件 |
| GET | `/nfs/status` | NFS 状态与挂载提示 |
| GET/POST | `/nfs/config` | `enable?, export_alias?, uid?, gid?` |
| GET | `/tcp_forward/status` | 板网转发状态 |
| GET/POST | `/tcp_forward/config` | `enable?, listen_ip?, port_base?, target_port?, board_net.cidr?, board_net.host_ip?` |
| GET | `/tcp_forward/map?ip=` | 单板映射 |

## 9. 配置 / 系统 / 升级

| 方法 | 路径 | 说明 |
|---|---|---|
| GET/POST | `/config/basic` | `work_dir?, log_dir?, http_port?, inbound_ssh?, nav_open?` |
| GET/POST | `/config/full` | 完整配置 |
| GET/POST | `/ui_settings` | `theme?, lang?, nav_open?` |
| GET | `/system/update/status` | `phase/percent/message/current/latest/platform/arch/branch` |
| POST | `/system/update` | 开始自升级；会替换程序并重启 |
| POST | `/feedback` | `text, kind?, contact?` |

## 10. 常用错误

| 状态 | 含义 | 处理 |
|---|---|---|
| 202 | 已入队（`/command`） | 用 `/log` 取输出 |
| 400 | 参数缺失/JSON 错 | 对照 `/api/help` |
| 404 | 通道/路径不存在 | 核对 `board`/`link` 与名字 |
| 409 | 升级已在跑 | 轮询 status |
| 423 | 通道被锁 | 同 session `/unlock`，或等租约 |
| 500 | 内部错误 | 看日志、配置、设备连接 |

## 11. 示例

```bash
BASE=http://127.0.0.1:18081
BOARD=ok3568
SID=$(uuidgen)

curl -s "$BASE/status?view=agent"
curl -s "$BASE/agent-help/$BOARD"

curl -s -X POST -H "Content-Type: application/json" \
  -H "X-Agent-Session: $SID" \
  -d "{\"board\":\"$BOARD\",\"session_id\":\"$SID\",\"ttl_ms\":3600000}" \
  "$BASE/lock"

curl -s -X POST -H "Content-Type: application/json" \
  -H "X-Agent-Session: $SID" \
  -d "{\"board\":\"$BOARD\",\"command\":\"uname -a\",\"timeout\":3}" \
  "$BASE/command_block"

curl -s -X POST -H "Content-Type: application/json" \
  -H "X-Agent-Session: $SID" \
  -d "{\"board\":\"$BOARD\",\"session_id\":\"$SID\"}" \
  "$BASE/unlock"
```
