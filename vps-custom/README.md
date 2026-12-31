# vps-custom — VPS 侧 20 槽订阅层（已脱敏）

20 个多地区槽位、严格 100 分、默认订阅的 VPS 侧脚本。仓库不存
token、私有路径、订阅 URL 或节点 UUID；运行时值只存在于 VPS。
整体部署顺序见 [`../CUSTOM.md`](../CUSTOM.md)。

## 默认方案（可自定义）

- 默认 20 槽全多地区、无主槽（可自定义）；单国上限 8（日韩各最多 8），
  换国多样性优先（未占用国家 > 占用最少国家）。
- 严格 100 分同一口径：候选/挑选/健康/订阅都要求 `clean=100`、
  `proxy=false`、`hosting=false`、实测出口国 = 绑定国；分数
  缺失/异常、出口国不符一律不合格（fail-closed），无降分接受。
  `VPNGATE_CC` 缺失不默认任何国家，该槽直接判不健康。
- 出口与候选 IP 不一致时对真实出口重算：仍须 100 分且欺诈分
  < 25 才接受，否则拒绝该候选继续试下一个。
- 默认订阅只输出实测合格节点，理想 20，少于 20 逐槽说明原因。
- 欺诈分覆盖全部 20 槽，连续两次 ≥ 25 在绑定国内严格重选。
- s-ui 登记全部 20 个 outbound：WS path 匹配、缺失补登、多余
  删除、标题顺序同步、options 以 BLOB 写入。

## 自定义教程

- 槽位数：`VPNGATE_SLOT_COUNT`（默认 20）。增槽先补槽位
  目录/入口凭据/入站/ingress，减槽先退役并同步
  slots.json 与 slot-map.json；数量三处一致才生成订阅。
- 单国上限（日韩配比）：`VPNGATE_MAX_PER_COUNTRY`
  （默认 8，即 20 槽日韩各最多 8）。改后存量超限逐步迁出。
- 主槽+多地区：slot-map.json 中给固定槽加 `"main": true`
  并指定 country；主槽只在本国内重选、不换国、不参与
  多样性迁移，其余槽为多地区槽。删标记即恢复多地区。
- 增加订阅：Worker 默认 `/sub`；额外订阅在 Worker 用 Secret
  `SUBSCRIPTIONS_JSON` 配置（见 `../CUSTOM.md`「增加订阅」），
  VPS 侧只需为每条额外订阅准备源站三件套文件
  （`<prefix>.yaml/.txt/.json`），生成方式自定。

## 目录布局

- `clean/` — 协调器 `coordinator.py`（cron 每分钟）、候选刷新
  `bestip_refresh.py`、严格挑选 `pick_strict.sh`、出口验证
  `verify_egress.py`、隧道接线 `build_running.sh` /
  `ovpn-up.sh` / `ovpn-down.sh`、订阅生成 `gen-clean-sub.py` /
  `sync_subscriptions.py`（cron 每 5 分钟）。
- `host/` — 槽位 agent `slot-agent.sh`、sing-box 生成
  `gen-singbox.py`、fwmark 路由 `setup-rules.sh`、新部署初始化
  `init-20-slots.py`、存量迁移 `migrate-to-20.py`。
- `systemd/` — 槽位/隧道模板、sing-box、宿主机规则、cloudflared。

安装后布局：

```text
/opt/vpngate-clean/     coordinator.py、gen-clean-sub.py、sync_subscriptions.py、
                        slots.json、slot-map.json、coordinator-state.json、log
/opt/vpngate-host/bin/  slot-agent.sh、gen-singbox.py、setup-rules.sh、
                        init-20-slots.py、migrate-to-20.py
/opt/vpngate-host/slots/<i>/   每槽工作目录(应用脚本副本 + 状态)
/opt/vpngate-host/sing-box.json  生成配置(600)
/etc/vpngate-clean/env            运行时 env(600)
/etc/vpngate-clean/worker-api-token   Worker 机器 token(600)
/etc/cloudflared/vpngate-argo.token   隧道 token(600)
/www/wwwroot/vpngate-sub/         生成的订阅文件(经源站提供)
```

## 依赖

Debian 12、root，宿主机直跑（不需要 Docker）：

```bash
apt-get install -y openvpn python3 curl iproute2 procps \
  ca-certificates sqlite3 util-linux openssl
```

- sing-box：`/usr/local/bin/sing-box`，20 个 VLESS+WS 入站，
  每槽监听 `slots.json` 里的 `port`（新部署 18090–18109），
  出站 fwmark `354+槽号`，路由表 `100+槽号`。
- cloudflared：`/usr/bin/cloudflared`，用户 `cloudflared`，
  token 文件属主同名且 600；ingress 把每槽 WS path 分发到其端口。
- s-ui：第三方单独安装，服务 `s-ui`，库 `/usr/local/s-ui/db/s-ui.db`；
  协调器负责登记恰好 20 个 outbound，无需手工预建。
- python3 只用标准库。

槽号与端口互不假设：新部署连续 0–19 / 18090–18109；迁移部署保留
原稀疏槽号与原端口，`gen-singbox.py`、`setup-rules.sh`、协调器、
订阅生成都按 `slots.json` / `slot-map.json` 里的显式值工作。

## 运行时配置（仅 VPS）

`/etc/vpngate-clean/env`（600）：

```ini
WORKER_API_URL=https://sub.example.com/api/servers
WORKER_SCAM_URL=https://sub.example.com/api/scam
SUB_SERVER=argo.example.com
```

机器 token 在 `/etc/vpngate-clean/worker-api-token`（600），与
Worker `API_TOKEN` 相同；每槽 `vpngate.env` 用
`WORKER_API_TOKEN_FILE` 指向它。

### `slots.json`（600）

入口凭据，只有 `slots` 一组，恰好 20 条：

```json
{
  "subfile": "clean.yaml",
  "slots": [
    {"slot": 0, "port": 18090, "uuid": "<uuid>",
     "path": "/<random-ws-path>", "server": "argo.example.com"}
  ]
}
```

`subfile` 基名决定生成文件（`/www/wwwroot/vpngate-sub/clean.*`），
Worker `SUB_PREFIX`（旧名 `CLEAN_SUB_PREFIX` 兼容）在源站映射到它。

### `slot-map.json`（600）

国家绑定，只有 `slots` 一组，恰好 20 条，槽号与 `slots.json` 对应：

```json
{
  "slots": [
    {"slot": 0, "country": "JP", "offset": 0, "state": "bound"}
  ]
}
```

协调器随时间重绑国家并重写此文件，把它当状态并做好备份。
可选 `name_override` 固定订阅节点名（s-ui 标题仍按实测国生成）。

### 每槽目录 `/opt/vpngate-host/slots/<i>/`

应用脚本真实副本（`bestip_refresh.py`、`pick_strict.sh`、
`build_running.sh`、`ovpn-up.sh`、`ovpn-down.sh`、
`verify_egress.py`，均可执行）加：

- `vpngate.env`（600）：`VPNGATE_CC=<绑定国>`（必填，无默认）、
  `SLOT_OFFSET`、`SLOT_INDEX`、`VPNGATE_WORKER=<Worker API URL>`、
  `WORKER_SCAM_URL=<欺诈分 API URL>`、`WORKER_API_TOKEN_FILE`、`POOL`。
- 状态文件：`candidates.tsv`（只含严格 100 分候选）、
  `pool-state.json`、`health-state.json`、`release.json`、
  `egress.txt`、`exit_cc.txt`、`score.txt`（100 或 0）、
  `running.ovpn`（含本槽 `dev vpnm<i>` 与 mark/table 注入）、
  `data/`（排除列表、重绑锁）、日志。

`build_running.sh` 按目录名注入槽号对应的设备/mark/表；
`ovpn-down.sh` 恢复 unreachable/blackhole + fwmark 规则，
隧道掉线 fail-closed，不泄露主路由。

## 初始化与迁移

新部署：

```bash
python3 host/init-20-slots.py \
  --worker-url https://sub.example.com/api/servers \
  --scam-url https://sub.example.com/api/scam \
  --sub-server argo.example.com
```

存量迁移（先 `--dry-run`；多样性优先保留 20 个入口、单国上限 8（日韩各最多 8），
保留原槽号/端口/凭据，不足 20 自动新建，旧文件备份）：

```bash
python3 host/migrate-to-20.py --dry-run
python3 host/migrate-to-20.py --scam-url https://sub.example.com/api/scam
# 或指定保留: --keep 0,1,2,...(恰好 20 个槽号)
```

迁移后停掉被丢弃槽号的 agent/隧道，重启保留槽号的 agent，
重跑 `gen-singbox.py` 与 `setup-rules.sh`。

## s-ui 对接

协调器每轮同步：按 WS path 匹配现有 outbound，缺失的槽补登、
多余/重复的删除，最终恰好 20 个；标题按实测出口国生成
（国旗+国名+家宽+同国编号），顺序按国家分组；`options` 以
BLOB 写入（写 TEXT 会让 s-ui 订阅 API 返回 400）。有变化才重启
s-ui。首次运行后查 `coordinator.log` 的同步记录。

## Cron（示例）

```cron
* * * * * python3 /opt/vpngate-clean/coordinator.py >/dev/null 2>&1
*/5 * * * * python3 /opt/vpngate-clean/sync_subscriptions.py >/dev/null 2>&1
```

## 部署梗概

1. 装依赖、sing-box、cloudflared、s-ui（见 `../CUSTOM.md`）。
2. `clean/` 协调器与订阅脚本复制到 `/opt/vpngate-clean/`，
   `host/` 到 `/opt/vpngate-host/bin/`，全部 `chmod +x`。
3. 跑初始化或迁移脚本生成 20 槽配置与槽目录。
4. 写 `/etc/vpngate-clean/env` 与机器 token（600），建订阅目录。
5. `gen-singbox.py` 生成配置并 `sing-box check` 验证。
6. 装 systemd 单元，启用 `vpngate-host-rules`、`vpngate-singbox`、
   20 个 `vpngate-slot@<i>`、`cloudflared-vpngate-argo`；
   不要开机启用 `vpngate-tunnel@<i>`（agent 刷新后拉起）。
7. 加 cron；手工跑一次 `sync_subscriptions.py`，确认订阅文件与
   逐槽合格/排除说明；验证 Worker `/sub` 节点数与之一致。
