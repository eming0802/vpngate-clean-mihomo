# Custom Worker 分支

本分支是完整部署形态：Worker（节点浏览器 + 机器 API + 唯一订阅 +
s-ui 反代）与 VPS 侧 20 槽多地区出口。默认方案如下，均可自定义（见文末教程）：

- 默认 20 槽全多地区、无主槽（可改主槽+多地区），单国上限 8（日韩各最多 8），多样性优先。
- 严格 100 分：`clean=100`、`proxy=false`、`hosting=false`、
  实测出口国 = 绑定国；分数缺失/异常一律不合格（fail-closed）。
- 唯一订阅 `/clean-sub`（YAML/TXT/JSON），只输出实测合格节点，
  理想 20 个，少于 20 逐槽可说明，绝不凑数。
- 欺诈分覆盖全部 20 槽，连续两次 ≥ 25 在绑定国内严格重选。
- s-ui 登记全部 20 个 outbound（WS path 匹配、删多余、标题顺序同步）。

## 运行时配置（Worker Secret）

| 名称 | 用途 |
|---|---|
| `AUTH_USER` / `AUTH_PASS` | 节点浏览器登录 |
| `SUB_TOKEN` | 唯一订阅 `/clean-sub` 的 token |
| `API_TOKEN` | 机器 token：`GET /api/servers`、`GET /api/scam` |
| `SUI_PATH` | s-ui 私有面板路径（含前导 `/`） |
| `CLEAN_SUB_PREFIX` | 源站订阅文件私有前缀（无扩展名） |
| `UPSTREAM_ORIGIN` | 源站 HTTPS origin（保密，勿入仓） |
| `SUI_HOST`（变量，可选） | s-ui 子域名，根路径 307 到面板路径 |

端点：`/` 节点浏览器（登录）；`/api/servers` 实时节点 JSON
（机器 token 或登录）；`/api/scam?ip=` 欺诈分（机器 token）；
`/clean-sub[.yaml|.txt|.json]?token=` 唯一订阅；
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
wrangler secret put CLEAN_SUB_PREFIX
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

- 订阅文件三件套：`CLEAN_SUB_PREFIX` + `.yaml/.txt/.json`
  映射到 VPS 上 `gen-clean-sub.py` 生成的文件
  （`/www/wwwroot/vpngate-sub/<subfile 基名>.*`）。
- s-ui 面板：`SUI_PATH` 前缀反代到本机 s-ui。
- Argo ingress：每槽 WS path 分发到其 sing-box 入站端口
  （新部署 18090–18109；迁移部署用 `slots.json` 里各自的 `port`）。

### 第 5 步——端到端验证

- 20 个 `vpngate-slot@<i>` active，每槽 `health-state.json` 为
  `ok:1` 且 `score.txt` 为 100（未合格槽订阅里自然缺席）。
- `GET /clean-sub.yaml?token=<SUB_TOKEN>` 返回 200，节点数 ≤ 20，
  与生成日志的合格数一致；错误 token 返回 401。
- s-ui 面板里恰好 20 个 outbound，标题与实测出口国一致。
- 客户端经订阅节点实测出口国 = 节点名国家。

## 跟随上游更新

Worker 的节点抓取/浏览器部分源自上游；合并上游时保留本分支的
鉴权、唯一订阅、严格 100 分画像与 s-ui 反代逻辑，合并后按第 5 步
重新验证。VPS 侧脚本与 Worker 的评分公式必须同步修改。

## 自定义

默认 20 多地区槽、日韩各最多 8，可改槽位数
（`VPNGATE_SLOT_COUNT`）、单国上限
（`VPNGATE_MAX_PER_COUNTRY`），也可改主槽+多地区槽
（slot-map.json 给固定槽加 `"main": true`）。
操作步骤见 README「自定义」与 vps-custom/README「自定义教程」。
