# vps-custom — VPS 订阅层（已脱敏）

custom Worker 部署的 VPS 侧本地脚本。这里不存 token、私有路径、
订阅 URL 或节点 UUID；运行时值只存在于 VPS（env 文件 / 受限 token
文件 / 状态 JSON，均不在本仓库）。整体部署顺序（Worker、主机名、
源站、s-ui）见 [`../CUSTOM.md`](../CUSTOM.md)。

## 目录布局

- `clean/` — 槽位协调器（`coordinator.py`，cron 每分钟）、订阅
  生成（`gen-clean-sub.py`）、订阅同步（`sync_subscriptions.py`，
  cron 每 5 分钟）、容器应用脚本（`entrypoint.sh`、
  `bestip_refresh.py`、`pick_strict.sh`、`watchdog.sh`、
  `ovpn-up.sh`/`ovpn-down.sh`、`build_running.sh`、`Dockerfile`）。
- `host/` — 宿主机槽位 agent（`slot-agent.sh`）、sing-box 配置
  生成（`gen-singbox.py`）、fwmark 路由规则（`setup-rules.sh`）。
- `console/` — 可选的 token 保护本地控制台（遗留：假设 Docker
  容器路径——从容器卷路径读池文件、连本地 Clash API、单元排序
  `After=docker.service`；无 Docker 的宿主机上按原样跑不起来，
  跳过即可）（`console.py`、`run.py`、`make_report.py`）；token
  从受限文件读取。
- `systemd/` — 单元文件（槽位/隧道模板、sing-box、宿主机规则、
  控制台、cloudflared argo 隧道；隧道 token 走 `--token-file`）。

VPS 上安装后的布局：

```text
/opt/vpngate-clean/     coordinator.py、gen-clean-sub.py、sync_subscriptions.py、
                        slots.json、slot-map.json、coordinator-state.json、
                        coordinator.log、app/（容器应用脚本）
/opt/vpngate-host/bin/  slot-agent.sh、gen-singbox.py、setup-rules.sh
/opt/vpngate-host/slots/<i>/   每槽位工作目录（见下）
/opt/vpngate-host/sing-box.json  生成的 sing-box 配置（600）
/opt/vpngate-console/   可选控制台 + token.txt（600）
/etc/vpngate-clean/env            运行时 env（600）
/etc/vpngate-clean/worker-api-token   Worker 机器 token（600）
/etc/cloudflared/vpngate-argo.token   隧道 token（600）
/www/wwwroot/vpngate-sub/         生成的订阅文件（经源站对外提供）
```

## 依赖

Debian 12、root。脚本假设以下确切位置；装到别处需同步调整单元/
脚本。

```bash
apt-get update
apt-get install -y openvpn python3 curl iproute2 procps \
  ca-certificates sqlite3 util-linux openssl
```

- **宿主机部署不需要 Docker**：槽位 agent 与协调器直接在宿主机
  跑脚本（协调器的 `docker_exec` 只是名字）。`clean/Dockerfile`、
  `clean/entrypoint.sh` 与 `clean/watchdog.sh` 是遗留单槽位容器
  路径（固定端口/mark，需要自备 `app/mihomo` 二进制）；宿主机
  单元不使用上述遗留容器文件。
- **OpenVPN（宿主机）** — `vpngate-tunnel@.service` 运行
  `/usr/sbin/openvpn --config /opt/vpngate-host/slots/%i/running.ovpn`。
- **sing-box** — `/usr/local/bin/sing-box` 独立二进制
  （`vpngate-singbox.service`），每槽位一个 VLESS+WS 入站，监听
  `127.0.0.1:18090+i`，各自经 fwmark `354+i` 出站。
- **cloudflared** — `/usr/bin/cloudflared`，以用户/组
  `cloudflared` 运行，token 来自
  `/etc/cloudflared/vpngate-argo.token`。需自行创建：
  `groupadd -r cloudflared && useradd -r -g cloudflared -s /usr/sbin/nologin cloudflared`，
  然后 `chown cloudflared:cloudflared /etc/cloudflared/vpngate-argo.token`
  并设 600（root 属主的 600 文件服务读不了）。ingress 必须把每
  槽位 WS 路径分发到其 sing-box 入站端口（见 `../CUSTOM.md`
  第 4 步）。
- **s-ui** — 第三方面板，**不在本仓库**；自行安装（见
  `../CUSTOM.md` 第 2 步）。协调器期望服务 `s-ui` 与数据库
  `/usr/local/s-ui/db/s-ui.db`。
- **python3** — 协调器/生成/控制台只用标准库。

当前脚本假设**共 31 个宿主机槽位**：10 个自用槽位（日本主槽 +
韩国主槽 + 8 个多地区，端口 18090–18099）与 21 个 bemby 槽位
（端口 18100–18120）。clean 订阅节点 = 10；bemby 节点 = 9
（自用减日本主槽）+ 21 = 30，再减被禁用的外部槽位。
`host/setup-rules.sh` 为槽位 0–30 安装 fwmark 策略路由表（mark
354–384、表 100–130、unreachable 默认路由）。改槽位数量需同步
修改 `setup-rules.sh`、槽位配置与 sing-box 生成。初始国家绑定在
`slot-map.json` 自行选择（协调器随时间重绑多地区槽位、保持韩国
≥4 个槽位、从不释放日本/韩国主槽）；同国家槽位用不同
`SLOT_OFFSET` 错开，`BEMBY_FALLBACK=1` 只设在允许接受 55–99 分
出口的槽位。

## 运行时配置（仅 VPS）

`/etc/vpngate-clean/env`（600，`KEY=value` 行；由
`coordinator.py` 与 `gen-clean-sub.py` 加载）：

```ini
WORKER_API_URL=https://sub.example.com/api/servers
WORKER_SCAM_URL=https://sub.example.com/api/scam
SUB_SERVER=argo.example.com
```

- `WORKER_API_URL` / `WORKER_SCAM_URL`：Worker 机器 token API
  URL（脚本默认值是 `example.com` 占位）。
- `SUB_SERVER`：订阅节点服务器主机名（默认
  `argo.example.com`）；`slots.json` 中每槽位的 `server` 可覆盖。
- 机器 token：`/etc/vpngate-clean/worker-api-token`（600，仅
  token 本身）。必须与 Worker 的 `API_TOKEN` Secret 相同。
  `bestip_refresh.py` 读 `WORKER_API_TOKEN_FILE`，其脚本默认值
  （`/opt/vpngate/data/worker-api-token`）是遗留容器绝对路径——
  在每个槽位的 `vpngate.env` 里设
  `WORKER_API_TOKEN_FILE=/etc/vpngate-clean/worker-api-token`，
  让槽位共用同一文件。
- 控制台 token：`/opt/vpngate-console/token.txt`（600），仅在运行
  可选控制台时需要。

### `slots.json`（`/opt/vpngate-clean/slots.json`，600）

每槽位的入口凭据。`slots` 是自用集（日本主槽、韩国主槽、然后
多地区，按此顺序；10 条），`bemby_slots` 是第二份订阅的额外集
（21 条）。`port` 必须是 `18090 + 槽位索引`，容器名 / `slot`
字段 / 端口必须带同一索引。下例为节选——每槽位重复该条目形状。

```json
{
  "subfile": "clean.yaml",
  "slots": [
    {"uuid": "<uuid>", "path": "/<random-ws-path>", "port": 18090},
    {"uuid": "<uuid>", "path": "/<random-ws-path>", "port": 18091,
     "server": "argo.example.com"}
  ],
  "bemby_subfile": "bemby.yaml",
  "bemby_slots": [
    {"uuid": "<uuid>", "path": "/<random-ws-path>", "port": 18100}
  ]
}
```

UUID 用 `uuidgen` 生成（软件包 `uuid-runtime`，或
`python3 -c 'import uuid;print(uuid.uuid4())'`），WS 路径用不可
猜测的随机串。`subfile` / `bemby_subfile` 基名决定生成文件
（如 `/www/wwwroot/vpngate-sub/clean.{yaml,txt,json}`）；Worker 的
`CLEAN_SUB_PREFIX` / `BEMBY_SUB_PREFIX` 必须在源站映射到它们
（见 `../CUSTOM.md` 第 4 步）。

### `slot-map.json`（`/opt/vpngate-clean/slot-map.json`，600）

每槽位的国家绑定。`main` 是日本主槽，`main_kr` 是韩国主槽，
`slots` 是 8 个多地区槽位，`bemby_slots` 是 21 个第二集槽位
（下例节选，形状重复）。`container` 命名是承重的：
`vpngate-clean` 是槽位索引 0，`vpngate-clean<N>` 是索引 `N-1`，
索引选定 `/opt/vpngate-host/slots/<index>/`。

```json
{
  "main":    {"container": "vpngate-clean",  "country": "JP", "slot": 0},
  "main_kr": {"container": "vpngate-clean2", "country": "KR", "slot": 1},
  "slots": [
    {"container": "vpngate-clean3", "country": "KR", "slot": 2}
  ],
  "bemby_slots": [
    {"container": "vpngate-clean11", "country": "JP", "slot": 10}
  ]
}
```

可选每槽位字段：`name_override`（仅生成订阅中的固定节点名——
s-ui 标题同步不读它，面板标题可能不同），
`source: "vpnbook"`（外部源槽位；其槽位目录中的 `disabled` 文件
把它排除出 bemby 订阅）。协调器随时间把多地区槽位重绑到其他国家
并重写此文件——把它当状态而非静态配置，并做好备份。

### 每槽位目录（`/opt/vpngate-host/slots/<i>/`）

把宿主机路径应用脚本（`bestip_refresh.py`、`pick_strict.sh`、
`build_running.sh`、`ovpn-up.sh`、`ovpn-down.sh`）复制进每个槽位
目录（真实副本，`chmod +x`；不要把共享目录 bind-mount 到槽位
目录上——会遮蔽每槽位 env/状态）。每个槽位目录包含：

- `vpngate.env`（600）：`VPNGATE_CC=<绑定国家>`、
  `SLOT_OFFSET=<候选偏移>`、可选 `BEMBY_FALLBACK=1`、
  `VPNGATE_WORKER=https://sub.example.com/api/servers`（完整 API
  URL，不是源站）、
  `WORKER_API_TOKEN_FILE=/etc/vpngate-clean/worker-api-token`、
  `POOL=<候选数量>`。协调器在重绑时重写
  `VPNGATE_CC`/`SLOT_OFFSET`。

**必需的每槽位隧道接线（脚本缺口，需本地打补丁）：** 所带
`build_running.sh` 不把槽位的设备/mark/表注入 `running.ovpn`，
`ovpn-up.sh`/`ovpn-down.sh` 没有这些就回退到槽位 0 的 mark/表
——所有槽位会在表 100 上冲突，健康检查（找设备 `vpnm<i>`）也会
失败。给你的 `build_running.sh` 副本打补丁，让生成的
`running.ovpn` 对槽位索引 `i` 还包含：

```text
dev vpnm<i>
setenv MARK <354+i>
setenv TABLE <100+i>
```

（`MARK` 十进制等于 `setup-rules.sh` 安装的 fwmark；槽位 0 是
354/100。）同样让 `pick_strict.sh` 专门在 `vpnm<i>` 上验证出口，
而不是第一个 `tun*` 设备。此接线就绪前，只有槽位 0 按文档行为
工作。相关地，`ovpn-down.sh` 会清空槽位表**并删除 fwmark 规则**
（`ovpn-up.sh` 已用自己的优先级 101 规则替换了
`setup-rules.sh` 的优先级 1000+i 规则；down 删的是
`ovpn-up.sh` 那条 101 规则），隧道
掉线后没有任何 fwmark 规则指向该表，带标记流量经主路由泄漏。
只恢复表默认路由修不好：要真正 fail-closed，给 `ovpn-down.sh`
打补丁，重新添加 v4+v6 fwmark 规则（优先级 1000+i、表 100+i）
与 unreachable/blackhole 表默认路由——或让 down 一开始就不删
规则。
- 生成/状态文件（不要提交）：`running.ovpn`、`auth.txt`（600）、
  `candidates.tsv`、`pool-state.json`、`health-state.json`、
  `release.json`、`pick-state.json`、`egress.txt`、`exit_cc.txt`、
  `score.txt`、`current.idx`、`last-pick-attempt.ts`、`data/`
  （排除列表、重绑锁、机器 token 副本）、日志。

协调器状态（`coordinator-state.json`、`coordinator.log`）与生成
的订阅文件也只留在 VPS。

## s-ui 数据库对接

s-ui 本身单独安装（见 `../CUSTOM.md` 第 2 步）。协调器只同步
`/usr/local/s-ui/db/s-ui.db` 中 outbound 的**标题/顺序**：

- 按槽位顺序预建每自用槽位一个 VLESS+WS outbound，填该槽位
  `uuid`/`path`、服务器 `SUB_SERVER`、端口 443、TLS。
- 同步按 outbound `options` JSON 中的 WS `path` 把 outbound 与
  槽位匹配，整份 options 连同标题一起移动，仅在有变化时重启
  `s-ui`。槽位之后的额外 outbound 不动。
- 数量或路径不匹配时跳过同步并记日志——首次运行后查
  `coordinator.log`。
- s-ui BLOB 列（`links`/`inbounds`）必须保持 BLOB；写 TEXT 会让
  其订阅 API 返回 400（用 `CAST(... AS BLOB)`）。

## Cron（示例）

```cron
* * * * * python3 /opt/vpngate-clean/coordinator.py >/dev/null 2>&1
*/5 * * * * python3 /opt/vpngate-clean/sync_subscriptions.py >/dev/null 2>&1
```

## 部署梗概

1. 安装依赖与 s-ui（上文 + `../CUSTOM.md` 第 2 步）。
2. 把 `clean/` 复制到 `/opt/vpngate-clean/`（应用脚本也复制到每
   槽位目录 / `app/`），`host/` 到 `/opt/vpngate-host/bin/`，
   `console/` 到 `/opt/vpngate-console/`。复制的每个 `.sh`/`.py`
   都 `chmod +x`——宿主机单元直接 exec
   `setup-rules.sh`/`slot-agent.sh`，丢执行位会以 203/EXEC 失败。
   创建槽位目录 `0..30`。
3. 创建 `/etc/vpngate-clean/env`、token 文件、`slots.json`、
   `slot-map.json`、每槽位 `vpngate.env`（全部 600），以及
   `/www/wwwroot/vpngate-sub/`。
4. 生成 sing-box 配置：
   `python3 /opt/vpngate-host/bin/gen-singbox.py`（写
   `/opt/vpngate-host/sing-box.json`，600），启动前先
   `/usr/local/bin/sing-box check -c /opt/vpngate-host/sing-box.json`。
5. 安装 `systemd/*.service`，`systemctl daemon-reload`，启用
   `vpngate-host-rules`、`vpngate-singbox`、你用到的
   `vpngate-slot@<i>` 实例、`cloudflared-vpngate-argo`，可选
   `vpngate-console`。不要开机启用 `vpngate-tunnel@<i>`
   （`running.ovpn` 可能还不存在；槽位 agent 刷新候选后启动它）。
   宿主机规则必须先于 sing-box/槽位就绪（单元已排好顺序）。
6. 添加 cron 行。手工跑一次 `sync_subscriptions.py`，确认订阅
   文件出现在 `/www/wwwroot/vpngate-sub/`。
7. 验证槽位 agent 处于 active、每槽位 `health-state.json` 显示
   `ok:1` 且国家为绑定国家、Worker clean/bemby 订阅返回预期节点
   数、客户端确实经槽位国家出口。
