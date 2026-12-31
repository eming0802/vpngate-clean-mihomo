# Custom Worker 分支

本公开 fork 跟踪 `ZJH233-tech/vpngate-clean-mihomo`。`custom`
分支在上游 `main` 之上包含已部署 Worker 的本地改动。上游历史保持完整，
上游新提交可以合并进 `custom`，而不是覆盖 Worker 代码。

## 本地改动

- 用户名/密码表单登录，HttpOnly 会话 Cookie。
- `clean-sub` 订阅路由（YAML、TXT、JSON 三种格式），由订阅 token
  保护，代理 VPS 生成的订阅文件。
- 独立的机器 token，用于 `GET /api/servers` 与 `GET /api/scam`
  （槽位候选出口的欺诈分查询）。
- `bemby-sub` 订阅路由（YAML/TXT/JSON），使用自己的 token，
  与 `clean-sub` 并存。
- s-ui 子域名根路径（`SUI_HOST`）307 跳转到私有面板路径。
- 仅短时 Cache API 缓存（API 90 秒 / 原始数据 120 秒）；不用 KV，
  无过期兜底——上游失败返回 502 与空列表。
- 节点浏览器中显式显示纯净分与风险分。
- s-ui 面板反向代理，含 Origin、Referer、Location 重写。

## 运行时配置

本仓库不存任何凭据或部署专属路径。部署 `custom` 分支前先配置以下
Worker Secret/变量：

- `AUTH_USER`、`AUTH_PASS`：节点浏览器登录账号。
- `SUB_TOKEN`：clean-sub 订阅 token。
- `BEMBY_SUB_TOKEN`：bemby-sub 订阅 token。
- `API_TOKEN`：节点列表 / 欺诈分 API 的机器 token。
- `SUI_PATH`：私有 s-ui 面板路径，含开头的斜杠。
- `SUI_HOST`：可选的 s-ui 子域名主机名；其根路径跳转到
  `SUI_PATH`。不设置则禁用跳转。
- `UPSTREAM_ORIGIN`：提供面板与订阅文件的 HTTPS 源站。
- `PUBLIC_ORIGIN`：已废弃，Worker 从不读取（它使用实际访问的
  源站）；不要设置。
- `CLEAN_SUB_PREFIX` / `BEMBY_SUB_PREFIX`：私有订阅文件路径前缀，
  不带 `.yaml`、`.txt` 或 `.json` 扩展名。

把 `SUI_PATH`、`CLEAN_SUB_PREFIX`、`BEMBY_SUB_PREFIX` 与
`UPSTREAM_ORIGIN` 当作 Secret 对待。不要提交它们的值、包含它们的
截图，或生成的订阅 URL。前缀必须以 `/` 开头、无尾随斜杠、无文件
扩展名（Worker 按 `origin + prefix + '.yaml'` 原样拼接）。注意：
设置 `SUI_HOST` 后，其根路径 307 跳转会在 `Location` 头中公开
暴露 `SUI_PATH`，且 s-ui 代理分支在 Worker 登录之前执行——面板
安全完全靠 s-ui 管理员密码。若路径必须保密，不要设置 `SUI_HOST`
或绑定该主机名。

## 从零部署（custom 分支）

custom 部署由三部分组成，三者必须互相一致：

1. **Worker**（`worker/worker.js`）——登录保护的节点浏览器、
   token 保护的 `clean-sub` / `bemby-sub` 订阅、机器 token
   API（`/api/servers`、`/api/scam`），以及私有路径下的 s-ui
   面板反向代理。
2. **VPS 订阅层**（`vps-custom/`）——每个槽位一条到纯净 VPNGate
   出口的 OpenVPN 隧道、保持槽位与国家绑定的协调器、每槽位一个
   sing-box VLESS+WS 入站，以及生成 Worker 对外提供的订阅文件。
3. **源站**——Worker 拉取内容的 HTTPS 源站（`UPSTREAM_ORIGIN`）。
   它在私有前缀下提供生成的订阅文件、在 `SUI_PATH` 下提供 s-ui
   面板。通常是到 VPS 的 Cloudflare Tunnel（或反向代理）；**不能**
   与公开 Worker 主机名相同，否则 Worker 会拉取自己。

`s-ui` 本身是第三方项目，**不在本仓库中**；需要自己安装（第 2 步）
——本仓库不生成它的 outbound 配置——协调器只同步你手工预建的
outbound 的标题/顺序（第 2 步）——Worker 只代理它的面板。

### 第 0 步——规划主机名与密钥

在 Cloudflare 托管的域名上选四个主机名（下文均为占位示例）：

| 主机名 | 用途 |
|---|---|
| `sub.example.com` | 公开 Worker 主机名（登录、订阅、API） |
| `sui.example.com` | 可选 s-ui 主机名（`SUI_HOST`）；根路径 307 跳转到私有面板路径 |
| `argo.example.com` | 订阅节点服务器（`SUB_SERVER`）；Cloudflare Tunnel 到 VPS sing-box 入站 |
| `origin.example.com` | `UPSTREAM_ORIGIN`；隧道/反向代理到 VPS 静态订阅文件 + s-ui 面板。保持不可猜测且不要公开 |

所有 token/密码自行生成，例如 token、私有路径/前缀与 WS 路径用
`openssl rand -hex 32`（至少 32 个十六进制字符；WS 路径只用
`[A-Za-z0-9_-]`，以便隧道路径规则精确匹配），`AUTH_PASS` 用长
随机密码。源站主机名可通过 DNS/证书透明度日志枚举——真正的屏障是
前缀/路径的熵，不是主机名。需要准备：
`AUTH_USER` / `AUTH_PASS`、`SUB_TOKEN`、`BEMBY_SUB_TOKEN`、`API_TOKEN`，
外加私有 `SUI_PATH`（如 `/panel-<random>`）与私有订阅前缀
`CLEAN_SUB_PREFIX` / `BEMBY_SUB_PREFIX`
（如 `/sub-<random>/clean`、`/sub-<random>/bemby`，无文件扩展名）。
把路径/前缀值当作 Secret：Worker 拉取
`UPSTREAM_ORIGIN + <prefix>.yaml|.txt|.json` 时不再做其他鉴权，
任何人只要同时知道源站主机名**和**某个前缀，就能读到该订阅文件。
切勿提交真实值。

### 第 1 步——先部署 Worker

VPS 层需要 Worker 的机器 token API，所以先部署 Worker 再建 VPS
槽位；源站建成前订阅返回 500/502，此阶段属预期。

```bash
cd worker
cp wrangler.toml.example wrangler.toml   # 填 name、routes、[vars]
wrangler login
# Secret（切勿写进 wrangler.toml）：
wrangler secret put AUTH_USER
wrangler secret put AUTH_PASS
wrangler secret put SUB_TOKEN
wrangler secret put BEMBY_SUB_TOKEN
wrangler secret put API_TOKEN
wrangler secret put SUI_PATH
wrangler secret put CLEAN_SUB_PREFIX
wrangler secret put BEMBY_SUB_PREFIX
wrangler secret put UPSTREAM_ORIGIN
wrangler deploy
```

只有 `SUI_HOST`（公开主机名）写进 `wrangler.toml` 的 `[vars]`
（见 `wrangler.toml.example`）；`UPSTREAM_ORIGIN` 用 Secret，
这样提交的 `wrangler.toml` 不会泄漏源站。`PUBLIC_ORIGIN` 已废弃
——Worker 从不读取。把公开主机名绑定到同一个 Worker：可在
`wrangler.toml` 里用 `custom_domain` 路由，或在控制台绑定
（Workers → 你的 Worker → Domains & Routes）；自定义域名的 DNS
记录由 Cloudflare 创建并代理。验证：`https://sub.example.com/`
显示登录表单，密码错误返回 401，
`curl -H "X-API-Token: <API_TOKEN>" https://sub.example.com/api/servers`
返回 JSON（不带该头返回 401）。

### 第 2 步——准备 VPS 并自行安装 s-ui

假设 Debian 12、root 权限。安装依赖与 s-ui（第三方，不在本仓库）：

```bash
apt-get update
apt-get install -y openvpn python3 curl iproute2 procps \
  ca-certificates sqlite3 util-linux openssl
# sing-box（独立二进制；单元期望 /usr/local/bin/sing-box）
# 与 cloudflared：从官方发布/软件包安装。
# s-ui 面板（内嵌 sing-box + Web 界面）：
curl -Ls https://raw.githubusercontent.com/alireza0/s-ui/master/install.sh -o /tmp/sui.sh
bash /tmp/sui.sh   # 交互式安装：在终端里运行，按提示设置强管理员登录
```

然后收紧 s-ui 并与 Worker 对齐：

- 先在面板仍可达时，把管理员用户名/密码改成强口令。（锁定到回环
  后，通过 SSH 隧道访问：`ssh -L 2095:127.0.0.1:2095 root@<vps>`。）
- 再把面板**和**订阅服务都绑定回环，并把 Web 路径设为你的私有
  `SUI_PATH`（s-ui 的 `webPath` 通常带尾随斜杠，如
  `/panel-<random>/`，Worker 的 `SUI_PATH` 是不带尾随斜杠的
  `/panel-<random>`——保持两者对应）：
  `sqlite3 /usr/local/s-ui/db/s-ui.db "INSERT OR REPLACE INTO settings(key,value) VALUES('webListen','127.0.0.1'),('subListen','127.0.0.1'),('webPath','<SUI_PATH>/');"`
  然后 `systemctl restart s-ui`，用 `ss -lntp` 验证面板端口
  （默认 2095）与订阅端口（默认 2096）只监听回环。协调器期望
  数据库在 `/usr/local/s-ui/db/s-ui.db`、服务名为 `s-ui`。
- `slots.json` 就绪后（第 3 步），按槽位顺序为每个自用槽位创建
  一个 VLESS+WS **outbound**，填该槽位的 `uuid`、WS `path`、
  服务器 `argo.example.com`、端口 443、开启 TLS，WS `Host` 头与
  TLS SNI 都设为 `argo.example.com`（与生成的订阅节点一致，否则
  隧道主机名路由可能拒绝）。协调器**按 WS path** 把 outbound 与
  槽位匹配，在数据库中重写其标题/顺序（槽位之后的额外 outbound
  不动）。把 s-ui BLOB 列（`links`/`inbounds`）写成 TEXT 会让其
  订阅 API 返回 400——手工编辑时要转成 BLOB。

### 第 3 步——配置槽位与 VPS 层

文件布局、依赖细节、`slots.json` / `slot-map.json` 格式、
env/token/状态文件、systemd/cron 设置见 `vps-custom/README.md`。
简言之：把 `clean/` 复制到 `/opt/vpngate-clean/`、`host/` 复制到
`/opt/vpngate-host/bin/`，创建槽位目录与配置文件（600），生成
sing-box 配置，安装 systemd 单元，启用槽位实例（不要启用隧道
实例——由槽位 agent 启动）以及协调器与订阅同步 cron 任务。注意
当前脚本假设 10 个自用槽位（日本主槽、韩国主槽、8 个多地区）加
21 个 bemby 槽位，共 31 个宿主机槽位
（`host/setup-rules.sh` 为槽位 0–30 安装 fwmark 路由表）；
改槽位数量需同步修改这些脚本。宿主机路径不需要 Docker。一个需先
在本地打补丁的脚本缺口：把每槽位的 `dev vpnm<i>` /
`setenv MARK/TABLE` 注入 `running.ovpn`（见
`vps-custom/README.md`）——没有它只有槽位 0 的路由与健康检查正确。

### 第 4 步——搭建源站

源站必须通过 HTTPS 提供 Worker 拉取的全部内容：

- `UPSTREAM_ORIGIN + CLEAN_SUB_PREFIX + .yaml|.txt|.json` 与
  `BEMBY_SUB_PREFIX` 对应文件——即 `gen-clean-sub.py` 生成到
  `/www/wwwroot/vpngate-sub/` 的文件（文件基名来自 `slots.json`
  的 `subfile` / `bemby_subfile`）。用静态服务器/隧道 ingress
  重写把所选前缀映射到该目录，如前缀 `/sub-<random>/clean` →
  `/www/wwwroot/vpngate-sub/clean.yaml` 等。
- `UPSTREAM_ORIGIN + SUI_PATH + ...` → `127.0.0.1:<webPort>` 的
  s-ui 面板，路径保持不变（面板 `webPath` 即同一 `SUI_PATH`）。

通常形态是 Cloudflare Tunnel 到本地反向代理
（nginx/Caddy/OpenResty）做这两组映射。**切勿把
`/www/wwwroot/vpngate-sub/` 作为文档根目录对外提供**——生成文件是
固定名（`clean.yaml` 等），会在 `origin/clean.yaml` 被直接读到，
绕过私有前缀。只放行精确前缀路径，其余全部 404，如 nginx：

```nginx
server {
    listen 127.0.0.1:18080;   # 只监听回环；隧道连到这里
    server_name origin.example.com;
location = /sub-<random>/clean.yaml { alias /www/wwwroot/vpngate-sub/clean.yaml; }
location = /sub-<random>/clean.txt  { alias /www/wwwroot/vpngate-sub/clean.txt; }
location = /sub-<random>/clean.json { alias /www/wwwroot/vpngate-sub/clean.json; }
# bemby 前缀同理三条；然后：
location <SUI_PATH>/ { proxy_pass http://127.0.0.1:2095; }
location / { return 404; }
}
```

一条隧道可承载两个主机名（`argo.example.com` 走节点流量、
`origin.example.com` 走反向代理）作为两个公开主机名，也可用两条
隧道（那需自写第二个单元 + token 文件；仓库只带一条）。所带单元的
`--token-file` 形式是**远程管理隧道**：ingress 规则在 Cloudflare
控制台配置（Zero Trust → Networks → Tunnels → 你的隧道 → Public
Hostnames）；本地 `config.yml` 的 ingress 段不起作用。在控制台
添加：主机名 `origin.example.com` → `http://127.0.0.1:18080`
（上面的 nginx）；`argo.example.com` 每槽位一条规则——主机名
`argo.example.com`、路径 `^/<ws-path-i>$` →
`http://127.0.0.1:18090+i`——外加一条 `argo.example.com` 兜底
规则 → `http_status:404`。控制台流程会自动创建被代理的 CNAME
DNS 记录。隧道 token 放在受限文件中，切勿进本仓库。

### 第 5 步——端到端验证

1. Worker 登录可用；密码错误 401。
2. 订阅（token 是查询参数；URL 保密）：
   `https://sub.example.com/clean-sub.yaml?token=<SUB_TOKEN>` 与
   `https://sub.example.com/bemby-sub.yaml?token=<BEMBY_SUB_TOKEN>`
   （`.txt` / `.json` 变体同理）。无 token 返回 401；带 token
   返回 200 且节点数符合预期（clean = 自用槽位数；bemby =
   自用槽位数 − 1 + bemby 槽位数，再减去被禁用的外部槽位）。
   源站建成前这些返回 500/502——第 4 步前属预期。
3. `/api/servers` 与 `/api/scam` 带机器 token 返回 200，不带 401。
4. 若启用了 sui 主机名：`https://sui.example.com/` 307 跳转到
   私有面板路径，面板经 Worker 正常加载。
5. 使用订阅的客户端确实经槽位国家出口（逐节点查出口 IP/国家），
   VPS 上槽位健康文件显示 `ok:1`。

## 跟随上游更新

1. 把 fork 的 `main` 与上游 `main` 同步。
2. 把 `main` 合并进 `custom`；冲突时保留上文所列本地改动。
3. 扫描 diff 中的凭据、私有路径与部署域名。
4. 导出并备份当前已部署的 Worker 代码。
5. 确认每个运行时 Secret/变量都存在（无需 KV 绑定）。任一必需值
   缺失则在部署前停止。
6. 部署 `worker/worker.js`，保留已有 Secret 绑定。
7. 验证：登录表单返回 200；密码错误返回 401；订阅 token 缺失或
   错误返回 401；有效 clean/bemby 订阅返回 200 且节点数符合预期；
   机器 token API 返回 200、token 缺失/错误返回 401；s-ui 面板经
   私有路径可达且 `SUI_HOST` 根路径跳转到它。
8. 任一检查失败，立即重新部署备份的 Worker 代码。

## VPS 侧

`vps-custom/` 包含脱敏的 VPS 订阅层脚本（协调器、订阅生成、宿主机
槽位 agent、TG 控制台、systemd 单元）。见 `vps-custom/README.md`。
其中不存 token、私有路径或订阅 URL；运行时值只来自 VPS 上的
env/文件。
