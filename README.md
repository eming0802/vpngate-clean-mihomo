# VPNGate Clean Mihomo · 20 槽严格 100 分多地区出口

把 VPNGate 志愿者节点变成一组**固定入口、自动维护**的住宅出口：
一台 VPS 上跑 20 个槽位，每槽绑定一个国家、自动挑选实测合格的
出口，对外默认提供订阅 `/sub`（YAML / TXT / JSON），也可自行增加订阅。

> **自定义入口**：槽位数、日韩配比、主槽+多地区、增加订阅，见下方「自定义」章节（目录结构之前）。

## 默认方案（可自定义）

- **20 槽全多地区**，默认没有主槽；也可自行改主槽+多地区槽（见自定义教程）。
- **单国上限 8（日韩各最多 8） 槽**；换国时多样性优先：先选未占用国家，再选占用
  最少的国家，达到上限的国家不再分配。
- **严格 100 分**：候选、挑选、健康检查、订阅同一口径——
  `clean = 100` 且 `proxy=false` 且 `hosting=false`，且实测出口国
  等于绑定国。分数缺失/异常、出口国不符、proxy/hosting 任一不满足，
  一律判不合格（fail-closed），不存在任何降分接受。
- 出口 IP 与候选 IP 不一致时，候选分数不转移：对真实出口重新评分，
  仍须恰好 100 分并通过欺诈分门（< 25）才接受。
- **默认订阅** `/sub`：只输出当下实测合格的 100 分节点，
  理想 20 个；少于 20 是正常状态（有槽尚未验证合格），生成日志会
  逐槽说明排除原因，**绝不凑数**。
- 欺诈分覆盖全部 20 槽：出口欺诈分连续两次 ≥ 25 判定为脏，
  在绑定国内严格重选。
- s-ui 面板登记全部 20 个 outbound：按 WS path 匹配，缺失补登、
  多余删除、标题顺序同步。

## 工作原理

```text
VPNGate 官方列表 ──> Cloudflare Worker(/api/servers 带纯净度画像)
                          │ 机器 token
VPS 20 槽 ─ 每槽:候选刷新(bestip_refresh) → 严格挑选(pick_strict)
          │        → OpenVPN 隧道(vpnm<槽>) → 健康检查(verify_egress)
          ├─ sing-box 20 个 VLESS+WS 入站 ─ fwmark 策略路由 ─ 各槽隧道
          ├─ 协调器(coordinator):释放/换国/多样性/欺诈分/s-ui 登记
          └─ 订阅生成(gen-clean-sub) → 源站文件
                          │
Worker /sub?token=… ──> 客户端(Mihomo / sing-box / 通用)
```

纯净度评分（Worker 与 VPS 共用同一公式）：以 ip-api 的
proxy/hosting/mobile/type/ISP 信号合成风险分，`clean = 100 - risk`；
已知欺诈分 ≥ 25 的 IP 风险至少 45（clean 至多 55），天然不合格。
只有风险为 0 的出口才是 100 分。

每槽的流量经 fwmark 路由表只走本槽隧道；隧道掉线时表里只剩
unreachable/blackhole，标记流量被拒，绝不回落主路由泄露。

## 快速开始

完整顺序见 [CUSTOM.md](./CUSTOM.md)，VPS 侧细节见
[vps-custom/README.md](./vps-custom/README.md)。概览：

1. 部署 Worker（`worker/`），设置登录、订阅 token、机器 token、
   源站与订阅前缀等 Secret（见 `worker/wrangler.toml.example`）。
2. VPS 安装 openvpn / sing-box / s-ui / cloudflared。
3. 初始化 20 槽（新部署连续编号 0–19、端口 18090–18109）：

   ```bash
   python3 vps-custom/host/init-20-slots.py \
     --worker-url https://sub.example.com/api/servers \
     --scam-url https://sub.example.com/api/scam \
     --sub-server argo.example.com
   ```

   已有部署改用迁移脚本（保留原槽号/端口/凭据，稀疏编号可用，
   先 `--dry-run` 看计划）：

   ```bash
   python3 vps-custom/host/migrate-to-20.py --dry-run
   python3 vps-custom/host/migrate-to-20.py
   ```

4. 生成 sing-box 配置、安装路由规则与 systemd 单元、加协调器 cron。
5. 默认订阅：`https://sub.example.com/sub.yaml?token=<SUB_TOKEN>`
   （`.txt` / `.json` 同理；无扩展名时按客户端 UA 自动选格式）。

节点浏览器在 Worker 根路径（登录后可见），可查看每节点纯净度并
手动转换单个 OpenVPN 配置；每国择优同样只取严格 100 分节点。

## 自定义：槽位数、日韩配比、主槽+多地区

默认方案是 **20 个多地区槽、日韩各最多 8 个**，这只是默认值，
都可以改：

- **改槽位数**：环境变量 `VPNGATE_SLOT_COUNT`（coordinator、
  gen-clean-sub、gen-singbox 共用，cron 环境里统一设置）。
  改大要先按新部署流程补槽位目录、入口凭据（slots.json）、
  sing-box 入站与隧道 ingress；改小要退役多余槽并同步
  slots.json / slot-map.json 到新数量，三处数量必须一致，
  否则脚本 fail-closed 报错不生成。
- **改日韩配比**：环境变量 `VPNGATE_MAX_PER_COUNTRY`
  （单国上限，默认 8）。想日韩各 6 就设 6；上限只影响
  换国分配与多样性再平衡，存量超限槽会被逐步迁出，
  不会一次全换。注意 100 分候选以日韩为主，上限压太低
  可能凑不满槽位、订阅节点变少。
- **改主槽+多地区槽**：在 `slot-map.json` 给要固定的槽
  加 `"main": true` 并写好 `country`（如日本主槽、韩国主槽
  各一，其余槽不加标记即多地区槽）。主槽国家锁定：
  出口失效/欺诈判脏时只在本国内严格重选，永不换国、
  不参与多样性迁移；多地区槽照常多样性优先换国。
  去掉 `"main": true` 即恢复为普通多地区槽。
  例：`{"slot": 0, "country": "JP", "main": true, "offset": 0}`。

### 增加订阅

默认只有一条订阅 `/sub`（`/clean-sub` 是兼容旧链接的别名，
同一 token、同一份节点）。想再加一条独立订阅（独立路径、
独立 token、独立源站文件），不用改代码：在 Worker 上设置
Secret `SUBSCRIPTIONS_JSON`，例如增加 `/family`：

```bash
wrangler secret put SUBSCRIPTIONS_JSON
# 粘贴一行 JSON（token/prefix 换成自己的随机值）：
# [{"path":"/family","token":"<随机token>","prefix":"/private/family"}]
```

然后在源站放好该前缀的三件套文件
（`/private/family.yaml/.txt/.json`，由你自己的生成脚本维护），
客户端用 `https://sub.example.com/family.yaml?token=<该token>`
即可；无扩展名时同样按 UA 自动选格式。也可以把 token/前缀
分别存成独立 Secret，配置里写
`{"path":"/family","token_env":"FAMILY_TOKEN","prefix_env":"FAMILY_PREFIX"}`。
路径只能是单段字母/数字/`-`/`_`，不能占用 `/sub`、`/clean-sub`、
`/login` 等保留路径；配置无效的条目会被忽略（不影响默认订阅）。
完整说明见 [CUSTOM.md](./CUSTOM.md)。

## 目录结构

```text
worker/                 Cloudflare Worker(节点浏览器/API/订阅/s-ui 反代)
vps-custom/
  clean/                协调器、候选刷新、严格挑选、出口验证、订阅生成
  host/                 槽位 agent、sing-box 生成、路由规则、初始化/迁移脚本
  systemd/              槽位/隧道/sing-box/路由/cloudflared 单元
extras/tgbot/           Telegram 掌上控制台(20 槽)
CUSTOM.md               部署顺序与订阅配置
```

## 🙏 致谢

- **[RememberOurPromise/OpenVPNGate4Mihomo](https://github.com/RememberOurPromise/OpenVPNGate4Mihomo)** —— 本项目的起点。
  其 Worker 抓取解析、OpenVPN→Mihomo 字段映射思路与节点浏览器前端在本项目中被沿用与扩展（原项目采用 The Unlicense / 公共领域）。
- **[VPN Gate Academic Experiment](https://www.vpngate.net)**，日本筑波大学（University of Tsukuba）的公益公共 VPN 学术项目，由全球志愿者提供节点。
- **[Mihomo（Clash.Meta）](https://github.com/MetaCubeX/mihomo)** 及其 [OpenVPN 配置文档](https://wiki.metacubex.one/config/proxies/openvpn/)。
- IP 画像数据来自 [ip-api.com](https://ip-api.com)。

## 👥 Authors
本项目由 [**@ZJH233-tech**](https://github.com/ZJH233-tech) 与 **Doubao AI** 共同设计、开发与调试完成。

## ⚠️ 免责声明
- VPN Gate 是大学学术实验项目，公共节点由第三方志愿者提供，**可用性、速度、纯净度随时波动**，请自行承担使用风险。
- “纯净度/风险分”仅依据公开可查的 IP 类型信号做启发式评估，**不构成对节点安全性、合法性或匿名性的保证**；
  即使评分干净，也**不要**通过公共中继登录支付、银行等敏感账号。
- 请遵守你所在国家 / 地区及出口节点所在地的法律法规，本项目仅供学习与网络研究使用。
- 本项目与 VPN Gate、Cloudflare、ip-api、Mihomo 均无官方关联。

## 📄 License
[MIT](./LICENSE)。衍生自 Unlicense（公共领域）的原项目，衍生部分以 MIT 发布。
