# 部署与配置

完整部署形态：Worker（节点浏览器 + 机器 API + 订阅 +
s-ui 反代）与 VPS 侧 20 槽多地区出口。默认方案如下，均可自定义（见文末教程）：

- 默认 20 槽全多地区、无主槽（可改主槽+多地区），单国上限 8（日韩各最多 8），多样性优先。
- 严格 100 分：`clean=100`、`proxy=false`、`hosting=false`、
  实测出口国 = 绑定国；分数缺失/异常一律不合格（fail-closed）。
- 默认订阅 `/sub`（YAML/TXT/JSON），只输出实测合格节点，
  理想 20 个，少于 20 逐槽可说明，绝不凑数；`/clean-sub`
  是兼容旧链接的别名，也可自行增加其他订阅（见下）。
- 欺诈分覆盖全部 20 槽，连续两次 ≥ 25 在绑定国内严格重选。
- s-ui 登记全部 20 个 outbound（WS path 匹配、删多余、标题顺序同步）。

## 自定义

默认 20 多地区槽、日韩各最多 8，可改槽位数
（`VPNGATE_SLOT_COUNT`）、单国上限
（`VPNGATE_MAX_PER_COUNTRY`），也可改主槽+多地区槽
（slot-map.json 给固定槽加 `"main": true`）。
操作步骤见 README「自定义」（目录结构之前）与 vps-custom/README「自定义教程」（目录布局之前）；增加订阅见下「增加订阅」。

## 运行时配置（Worker Secret）

| 名称 | 用途 |
|---|---|
| `AUTH_USER` / `AUTH_PASS` | 节点浏览器登录 |
| `SUB_TOKEN` | 默认订阅 `/sub` 的 token |
| `API_TOKEN` | 机器 token：`GET /api/servers`、`GET /api/scam` |
| `SUI_PATH` | s-ui 私有面板路径（含前导 `/`） |
| `SUB_PREFIX` | 默认订阅源站文件私有前缀（无扩展名）；旧名 `CLEAN_SUB_PREFIX` 仍兼容 |
| `SUBSCRIPTIONS_JSON`（Secret，可选） | 额外订阅配置 JSON；不设则只有默认订阅 |
| `UPSTREAM_ORIGIN` | 源站 HTTPS origin（保密，勿入仓） |
| `SUI_HOST`（变量，可选） | s-ui 子域名，根路径 307 到面板路径 |

端点：`/` 节点浏览器（登录）；`/api/servers` 实时节点 JSON
（机器 token 或登录）；`/api/scam?ip=` 欺诈分（机器 token）；
`/sub[.yaml|.txt|.json]?token=<SUB_TOKEN>` 默认订阅（`/clean-sub` 同 token 兼容别名）；额外订阅为各自配置的 `/<名称>[.yaml|.txt|.json]?token=<该订阅 token>`；
`SUI_PATH` 前缀反代到源站 s-ui 面板。其余路径一律 401/404，
不返回订阅内容。

## 从零部署

### 第 0 步——规划主机名与密钥

准备：订阅域名（如 `sub.example.com`）、可选 s-ui 子域名、
Argo/源站域名（如 `argo.example.com`）、一台 Debian 12 VPS。
所有 token/路径用随机串生成，只存 Secret 与 VPS 受限文件，
不进仓库。

### 第 1 步——部署 Worker

```bash
cd worker
cp wrangler.toml.example wrangler.toml   # 填域名路由
wrangler secret put AUTH_USER
wrangler secret put AUTH_PASS
wrangler secret put SUB_TOKEN
wrangler secret put API_TOKEN
wrangler secret put SUI_PATH
wrangler secret put SUB_PREFIX
wrangler secret put UPSTREAM_ORIGIN
wrangler deploy
```

### 第 2 步——准备 VPS

```bash
apt-get update
apt-get install -y openvpn python3 curl iproute2 procps \
  ca-certificates sqlite3 util-linux openssl
# sing-box 独立二进制 -> /usr/local/bin/sing-box
# cloudflared -> /usr/bin/cloudflared(用户 cloudflared,token 文件 600)
# s-ui 面板自行安装:服务名 s-ui,数据库 /usr/local/s-ui/db/s-ui.db
```

### 第 3 步——初始化或迁移 20 槽

新部署（连续编号 0–19，端口 18090–18109）：

```bash
python3 vps-custom/host/init-20-slots.py \
  --worker-url https://sub.example.com/api/servers \
  --scam-url https://sub.example.com/api/scam \
  --sub-server argo.example.com
```

已有部署迁移（保留原槽号/端口/UUID/WS path，稀疏编号可迁移；
多样性优先选 20 个、单国上限 8（日韩各最多 8）；先看计划再执行，旧文件自动备份）：

```bash
python3 vps-custom/host/migrate-to-20.py --dry-run
python3 vps-custom/host/migrate-to-20.py \
  --scam-url https://sub.example.com/api/scam
```

然后按 [vps-custom/README.md](./vps-custom/README.md) 安装脚本、
生成 sing-box 配置、装 systemd 单元与 cron。入口凭据只在
`slots.json["slots"]`，国家绑定只在 `slot-map.json["slots"]`。

### 第 4 步——源站

源站（`UPSTREAM_ORIGIN`）需提供：

- 默认订阅文件三件套：`SUB_PREFIX`（或旧名 `CLEAN_SUB_PREFIX`）
  + `.yaml/.txt/.json`
  映射到 VPS 上 `gen-clean-sub.py` 生成的文件
  （`/www/wwwroot/vpngate-sub/<subfile 基名>.*`）。
- s-ui 面板：`SUI_PATH` 前缀反代到本机 s-ui。
- Argo ingress：每槽 WS path 分发到其 sing-box 入站端口
  （新部署 18090–18109；迁移部署用 `slots.json` 里各自的 `port`）。

### 第 5 步——端到端验证

- 20 个 `vpngate-slot@<i>` active，每槽 `health-state.json` 为
  `ok:1` 且 `score.txt` 为 100（未合格槽订阅里自然缺席）。
- `GET /sub.yaml?token=<SUB_TOKEN>` 返回 200，节点数 ≤ 20，
  与生成日志的合格数一致；错误 token 返回 401。
- s-ui 面板里恰好 20 个 outbound，标题与实测出口国一致。
- 客户端经订阅节点实测出口国 = 节点名国家。

## 增加订阅（默认 `/sub`，可自行增加）

默认订阅是 `/sub`：token 用 `SUB_TOKEN`，源站文件前缀用
`SUB_PREFIX`（旧部署的 `CLEAN_SUB_PREFIX` 仍兼容，二选一即可，
`SUB_PREFIX` 优先）。`/clean-sub` 是同一订阅的兼容别名，
旧链接不用改；新链接一律用 `/sub`。

增加一条订阅不用改代码，给 Worker 加一个 Secret
`SUBSCRIPTIONS_JSON`（含 token，必须用 Secret，不要写进
wrangler.toml 或仓库），值是 JSON 数组，每条一个订阅：

```bash
wrangler secret put SUBSCRIPTIONS_JSON
```

```json
[
  {"path": "/family", "token": "<随机token>", "prefix": "/private/family"},
  {"path": "/work", "token_env": "WORK_SUB_TOKEN", "prefix_env": "WORK_SUB_PREFIX"}
]
```

- `path`：公开路径，单段，只允许字母/数字/`-`/`_`，长度 ≤ 64；
  不能是 `/sub`、`/clean-sub`、`/login`、`/logout`、`/api` 等
  保留路径，也不能重复。访问形式与默认订阅相同：
  `/family.yaml?token=...`、`.txt`、`.json`，或无扩展名按 UA 选格式。
- `token`：该订阅自己的 token，与默认订阅互不通用；
  也可用 `token_env` 指向另一个 Secret 的名字。
- `prefix`：源站私有文件前缀（无扩展名），Worker 会回源拉
  `<UPSTREAM_ORIGIN><prefix>.yaml/.txt/.json`；也可用
  `prefix_env` 指向另一个 Secret。源站三件套文件由你自己的
  生成脚本维护（例如再跑一份订阅生成、或筛选/合并其他节点），
  并确保源站只允许 Worker 回源访问、不能被公网直读。
- 最多读取 32 条；JSON 写错、路径/token/前缀无效的条目会被
  忽略（该路径不返回订阅），不影响默认订阅。改完 Secret 后
  无需重新部署代码，验证：正确 token 返回 200、错误 token 401、
  默认 `/sub` 仍正常。删除某条订阅就是从 JSON 里删掉它。

## 跟随上游更新

Worker 的节点抓取/浏览器部分源自上游；合并上游时保留本分支的
鉴权、订阅路由、严格 100 分画像与 s-ui 反代逻辑，合并后按第 5 步
重新验证。VPS 侧脚本与 Worker 的评分公式必须同步修改。
