const HTML_PAGE = "<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"UTF-8\" />\n<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />\n<title>VPNGate 节点浏览器 · OpenVPN → Mihomo</title>\n<link rel=\"icon\" href=\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%230B0F17'/%3E%3Ccircle cx='16' cy='16' r='7' fill='none' stroke='%232DD4BF' stroke-width='2.5'/%3E%3Ccircle cx='16' cy='16' r='2.5' fill='%232DD4BF'/%3E%3C/svg%3E\" />\n<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\" />\n<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin />\n<link href=\"https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap\" rel=\"stylesheet\" />\n<style>\n  :root{\n    --bg:#0B0F17;\n    --surface:#131A26;\n    --surface-2:#1B2434;\n    --surface-hover:#212C40;\n    --border:#263145;\n    --border-soft:#1B2434;\n    --text:#EAF0F7;\n    --text-muted:#8996AC;\n    --text-faint:#5C6A82;\n    --accent:#2DD4BF;\n    --accent-strong:#14B8A6;\n    --accent-soft:rgba(45,212,191,0.14);\n    --danger:#F87171;\n    --danger-soft:rgba(248,113,113,0.12);\n    --warning:#FBBF24;\n    --proto-tcp:#60A5FA;\n    --tier-fast:#4ADE80;\n    --tier-mid:#FBBF24;\n    --tier-warm:#FB923C;\n    --tier-slow:#F87171;\n    --radius:12px;\n    --radius-sm:7px;\n    --font-display:'Space Grotesk','PingFang SC','Microsoft YaHei',sans-serif;\n    --font-body:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif;\n    --font-mono:'JetBrains Mono','SFMono-Regular',Consolas,monospace;\n  }\n  *{box-sizing:border-box;}\n  html{background:var(--bg);}\n  html,body{margin:0;padding:0;}\n  body{\n    background:var(--bg);\n    color:var(--text);\n    font-family:var(--font-body);\n    font-size:14px;\n    line-height:1.5;\n    overflow-x:hidden;\n    min-height:100vh;\n    display:flex;\n    flex-direction:column;\n  }\n  a{color:var(--accent);}\n  ::selection{background:var(--accent-soft);}\n\n  /* ---------- topbar ---------- */\n  .topbar{\n    position:sticky;top:0;z-index:30;\n    display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;\n    padding:16px 24px;\n    background:rgba(11,15,23,0.94);\n    backdrop-filter:blur(10px);\n    border-bottom:1px solid var(--border);\n  }\n  .brand{display:flex;align-items:center;gap:12px;}\n  .brand-mark{width:11px;height:11px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 5px var(--accent-soft);flex-shrink:0;}\n  .brand h1{\n    font-family:var(--font-display);font-size:19px;font-weight:600;letter-spacing:-0.01em;margin:0;\n  }\n  .brand p{margin:2px 0 0;font-size:12px;color:var(--text-muted);}\n  .status-cluster{display:flex;align-items:center;gap:14px;font-family:var(--font-mono);font-size:12px;color:var(--text-muted);}\n  .status-cluster .dot-ok{color:var(--tier-fast);}\n  .status-cluster .dot-bad{color:var(--danger);}\n\n  /* ---------- toolbar ---------- */\n  .toolbar{\n    position:fixed;top:65px;left:0;right:0;z-index:29;width:100%;\n    display:flex;flex-wrap:wrap;gap:10px;align-items:center;\n    padding:12px 24px;background:var(--surface);border-bottom:1px solid var(--border);\n  }\n  .toolbar input[type=search],.toolbar select{\n    background:var(--surface-2);border:1px solid var(--border);color:var(--text);\n    padding:8px 12px;border-radius:var(--radius-sm);font-size:13px;font-family:var(--font-body);\n    min-height:34px;\n  }\n  .toolbar input[type=search]{flex:1 1 220px;min-width:160px;}\n  .toolbar select{flex:0 0 auto;}\n  .toolbar input::placeholder{color:var(--text-faint);}\n  .spacer{flex:1;}\n  .count-badge{\n    font-family:var(--font-mono);font-size:12px;color:var(--text-muted);\n    padding:6px 10px;border:1px solid var(--border);border-radius:999px;white-space:nowrap;\n  }\n\n  /* ---------- buttons ---------- */\n  button{font-family:var(--font-body);cursor:pointer;}\n  .btn{\n    background:var(--surface-2);border:1px solid var(--border);color:var(--text);\n    padding:8px 14px;border-radius:var(--radius-sm);font-size:13px;font-weight:500;\n    transition:background .15s,border-color .15s,color .15s;white-space:nowrap;\n  }\n  .btn:hover{background:var(--surface-hover);border-color:var(--accent);}\n  .btn:disabled{opacity:.4;cursor:not-allowed;}\n  .btn:disabled:hover{background:var(--surface-2);border-color:var(--border);}\n  .btn-primary{background:var(--accent);border-color:var(--accent);color:#06201C;font-weight:600;}\n  .btn-primary:hover{background:var(--accent-strong);border-color:var(--accent-strong);}\n  .btn-ghost{background:transparent;}\n  .btn-sm{padding:5px 10px;font-size:12px;}\n  button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{\n    outline:2px solid var(--accent);outline-offset:2px;\n  }\n  .icon-btn{\n    background:transparent;border:none;color:var(--text-muted);font-size:20px;line-height:1;\n    padding:4px 8px;border-radius:6px;\n  }\n  .icon-btn:hover{color:var(--text);background:var(--surface-2);}\n\n  /* ---------- main / list ---------- */\n  main{padding:117px 0 12px;max-width:1280px;margin:0 auto;width:100%;flex:1 0 auto;}\n  .banner{\n    margin:16px 24px;padding:12px 16px;border-radius:var(--radius-sm);\n    background:var(--danger-soft);border:1px solid rgba(248,113,113,.35);color:#FFD9D9;font-size:13px;\n  }\n  .empty{margin:60px 24px;text-align:center;color:var(--text-muted);font-size:14px;}\n  .loading-row{margin:24px;color:var(--text-muted);font-family:var(--font-mono);font-size:13px;}\n\n  .table-scroll{\n    overflow-x:auto;\n    width:100vw;\n    margin-left:calc(50% - 50vw);\n    margin-right:calc(50% - 50vw);\n    -webkit-overflow-scrolling:touch;\n  }\n  .table-scroll::-webkit-scrollbar{height:8px;}\n  .table-scroll::-webkit-scrollbar-thumb{background:var(--border);border-radius:4px;}\n  .table-scroll::-webkit-scrollbar-track{background:transparent;}\n\n  .table-head-fixed{\n    position:fixed;left:0;right:0;top:117px;z-index:28;\n    overflow:hidden;background:var(--surface);border-bottom:1px solid var(--border);\n  }\n\n  .row{\n    display:grid;\n    grid-template-columns:\n      minmax(28px,0fr) minmax(58px,0fr) minmax(150px,1.4fr) minmax(100px,0fr) minmax(148px,0fr)\n      minmax(70px,0fr) minmax(120px,0.6fr) minmax(65px,0fr) minmax(110px,0fr)\n      minmax(100px,0fr) minmax(85px,0fr) minmax(240px,2fr) minmax(200px,1.8fr)\n      minmax(70px,0fr) minmax(160px,0fr);\n    align-items:center;gap:0;\n    padding:11px 24px;border-bottom:1px solid var(--border-soft);\n  }\n  .row-head{\n    font-family:var(--font-mono);font-size:10.5px;text-transform:uppercase;letter-spacing:.06em;\n    color:var(--text-faint);background:var(--surface);border-bottom:none;\n  }\n  .row-head .cell{cursor:default;}\n  .row-body:hover{background:var(--surface-2);}\n  .cell{padding:3px 8px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;}\n  .cell-country{display:flex;align-items:center;gap:6px;font-family:var(--font-mono);font-size:12.5px;}\n  .cell-host{display:flex;flex-direction:column;gap:2px;min-width:0;}\n  .cell-host .ip{font-family:var(--font-mono);font-size:13px;font-weight:500;overflow:hidden;text-overflow:ellipsis;}\n  .cell-host .hostname{font-size:11px;color:var(--text-faint);overflow:hidden;text-overflow:ellipsis;}\n  .cell-ping{font-family:var(--font-mono);font-size:13px;display:flex;align-items:center;}\n  .cell-score{font-family:var(--font-mono);font-size:12.5px;color:var(--text-muted);}\n  .cell-clean{display:flex;align-items:center;min-width:0;}\n  .q-badge{display:inline-flex;align-items:baseline;gap:6px;font-family:var(--font-body);font-size:12.5px;font-weight:700;line-height:1.25;padding:4px 8px;border-radius:6px;border:1px solid currentColor;white-space:nowrap;}\n  .q-badge .q-value{font-family:var(--font-mono);font-size:14px;font-weight:800;}\n  .q-badge .q-risk{font-family:var(--font-mono);font-size:10.5px;font-weight:500;opacity:.78;}\n  .q-badge.q-good{color:var(--tier-fast);background:rgba(74,222,128,.12);}\n  .q-badge.q-mid{color:var(--tier-mid);background:rgba(251,191,36,.12);}\n  .q-badge.q-bad{color:var(--tier-slow);background:rgba(248,113,113,.12);}\n  .q-badge.q-na{color:var(--text-faint);background:transparent;}\n  .cell-sessions,.cell-uptime,.cell-users,.cell-traffic{font-family:var(--font-mono);font-size:12px;color:var(--text-muted);}\n  .cell-operator{font-size:12px;color:var(--text-muted);}\n  .cell-message{font-size:12px;color:var(--text-muted);}\n  .cell-protocol{display:flex;align-items:center;}\n  .cell-actions{display:flex;justify-content:flex-end;align-items:center;gap:6px;}\n\n  .proto-badge{\n    font-family:var(--font-mono);font-size:10px;font-weight:700;\n    padding:3px 6px;border-radius:5px;letter-spacing:.03em;flex-shrink:0;\n    border:1px solid var(--border);color:var(--text-muted);background:var(--surface-2);\n  }\n  .proto-badge.proto-udp{color:var(--warning);border-color:rgba(251,191,36,.4);background:rgba(251,191,36,.12);}\n  .proto-badge.proto-tcp{color:var(--proto-tcp);border-color:rgba(96,165,250,.4);background:rgba(96,165,250,.12);}\n\n  .tier-badge{\n    font-family:var(--font-mono);font-size:11.5px;font-weight:600;\n    padding:2px 7px;border-radius:5px;display:inline-block;border:1px solid currentColor;\n  }\n  .tier-badge.fast{color:var(--tier-fast);background:rgba(74,222,128,.12);}\n  .tier-badge.mid{color:var(--tier-mid);background:rgba(251,191,36,.12);}\n  .tier-badge.warm{color:var(--tier-warm);background:rgba(251,146,60,.12);}\n  .tier-badge.slow{color:var(--tier-slow);background:rgba(248,113,113,.12);}\n\n  .ping-dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;flex-shrink:0;}\n  .ping-dot.fast{background:var(--tier-fast);box-shadow:0 0 7px rgba(74,222,128,.7);}\n  .ping-dot.mid{background:var(--tier-mid);box-shadow:0 0 7px rgba(251,191,36,.6);}\n  .ping-dot.warm{background:var(--tier-warm);box-shadow:0 0 7px rgba(251,146,60,.6);}\n  .ping-dot.slow{background:var(--tier-slow);box-shadow:0 0 7px rgba(248,113,113,.6);}\n\n  .speed-wrap{display:flex;flex-direction:column;gap:4px;width:100%;}\n  .speed-label{font-family:var(--font-mono);font-size:12.5px;}\n  .speed-track{display:block;width:100%;height:5px;background:var(--surface-2);border-radius:3px;overflow:hidden;}\n  .speed-fill{display:block;height:100%;background:linear-gradient(90deg,var(--accent-strong),var(--accent));border-radius:3px;}\n\n  input[type=checkbox]{\n    width:16px;height:16px;accent-color:var(--accent);cursor:pointer;\n  }\n\n  /* ---------- responsive card mode ---------- */\n  @media (max-width:900px){\n    .table-scroll{width:auto;margin-left:0;margin-right:0;}\n    .table-head-fixed{display:none;}\n    .row-body{\n      display:block;margin:12px 16px;padding:14px 16px;\n      border:1px solid var(--border);border-radius:var(--radius);\n    }\n    .row-body .cell{\n      display:flex;justify-content:space-between;align-items:center;gap:12px;\n      white-space:normal;padding:7px 0;border-bottom:1px dashed var(--border-soft);\n    }\n    .row-body .cell:last-child{border-bottom:none;}\n    .row-body .cell::before{\n      content:attr(data-label);font-family:var(--font-mono);font-size:10.5px;color:var(--text-faint);\n      text-transform:uppercase;letter-spacing:.05em;flex-shrink:0;\n    }\n    .cell-checkbox::before,.cell-actions::before{content:'';}\n    .cell-actions{justify-content:flex-end;gap:8px;}\n    .cell-host{align-items:flex-end;text-align:right;}\n    .cell-sessions,.cell-uptime,.cell-users,.cell-traffic{text-align:right;}\n    .speed-wrap{align-items:flex-end;}\n  }\n  @media (max-width:480px){\n    .modal-overlay{padding:10px;}\n    .modal-header,.modal-tabs,.modal-body{padding-left:14px;padding-right:14px;}\n  }\n\n  /* ---------- modal ---------- */\n  .modal-overlay{\n    position:fixed;inset:0;background:rgba(5,8,14,.74);backdrop-filter:blur(3px);\n    display:flex;align-items:center;justify-content:center;z-index:100;padding:20px;\n  }\n  .modal-overlay[hidden]{display:none;}\n  .modal{\n    background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);\n    width:min(780px,100%);max-height:88vh;display:flex;flex-direction:column;overflow:hidden;\n    box-shadow:0 24px 70px rgba(0,0,0,.55);\n  }\n  .modal-header{\n    display:flex;justify-content:space-between;align-items:flex-start;gap:12px;\n    padding:16px 20px;border-bottom:1px solid var(--border);\n  }\n  .modal-header h2{font-family:var(--font-display);font-size:16px;margin:0;font-weight:600;}\n  .modal-header .sub{font-size:12px;color:var(--text-muted);margin-top:3px;font-family:var(--font-mono);}\n  .modal-tabs{display:flex;gap:4px;padding:12px 20px 0;}\n  .tab{background:none;border:none;color:var(--text-muted);padding:8px 14px;border-radius:7px 7px 0 0;font-size:13px;font-weight:500;}\n  .tab.active{color:var(--text);background:var(--bg);}\n  .modal-body{padding:16px 20px 20px;overflow-y:auto;flex:1;}\n  .tab-panel{display:none;}\n  .tab-panel.active{display:block;}\n  .panel-actions{display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap;}\n  textarea{\n    width:100%;min-height:380px;background:var(--bg);color:var(--text);\n    border:1px solid var(--border);border-radius:var(--radius-sm);padding:12px;\n    font-family:var(--font-mono);font-size:12.5px;line-height:1.6;resize:vertical;\n  }\n  .warnings{\n    background:rgba(251,191,36,.08);border:1px solid rgba(251,191,36,.3);color:#FDE4A6;\n    padding:10px 12px;border-radius:var(--radius-sm);font-size:12.5px;margin-bottom:10px;\n  }\n  .warnings[hidden]{display:none;}\n  .warnings ul{margin:4px 0 0;padding-left:18px;}\n\n  /* ---------- footer / toast ---------- */\n  .footer{\n    max-width:1280px;margin:0 auto;padding:16px 24px;color:var(--text-faint);font-size:12px;\n    border-top:1px solid var(--border-soft);width:100%;flex-shrink:0;\n  }\n  .toast-container{position:fixed;bottom:20px;right:20px;display:flex;flex-direction:column;gap:8px;z-index:200;max-width:320px;}\n  .toast{\n    background:var(--surface-2);border:1px solid var(--border);color:var(--text);\n    padding:10px 16px;border-radius:var(--radius-sm);font-size:13px;\n    opacity:0;transform:translateY(8px);transition:opacity .25s ease,transform .25s ease;\n    box-shadow:0 8px 26px rgba(0,0,0,.4);\n  }\n  .toast.show{opacity:1;transform:translateY(0);}\n  .toast-success{border-left:3px solid var(--accent);}\n  .toast-error{border-left:3px solid var(--danger);}\n\n  @media (prefers-reduced-motion:reduce){\n    *{animation:none!important;transition:none!important;}\n  }\n</style>\n</head>\n<body>\n\n<header class=\"topbar\">\n  <div class=\"brand\">\n    <span class=\"brand-mark\"></span>\n    <div>\n      <h1>VPNGate 节点浏览器</h1>\n      <p>OpenVPN 节点列表 · 一键转换为 Mihomo 配置段</p>\n    </div>\n  </div>\n  <div class=\"status-cluster\">\n    <span id=\"statusText\">正在连接 vpngate.net…</span>\n    <button id=\"refreshBtn\" class=\"btn btn-sm\">↻ 刷新</button>\n  </div>\n</header>\n\n<div class=\"toolbar\">\n  <input type=\"search\" id=\"searchInput\" placeholder=\"搜索 主机名 / IP / 国家 / 运营者…\" />\n  <select id=\"countrySelect\"><option value=\"\">全部国家</option></select>\n  <select id=\"sortSelect\">\n    <option value=\"score-desc\">综合评分 · 从高到低</option>\n    <option value=\"ping-asc\">延迟 Ping · 从低到高</option>\n    <option value=\"speed-desc\">速度 · 从高到低</option>\n    <option value=\"numSessions-desc\">在线人数 · 从多到少</option>\n    <option value=\"uptime-desc\">运行时长 · 从长到短</option>\n    <option value=\"clean-desc\">纯净度 · 从高到低</option>\n  </select>\n  <span class=\"spacer\"></span>\n  <span class=\"count-badge\" id=\"countBadge\">0 个节点</span>\n  <button id=\"bulkExportBtn\" class=\"btn\" disabled>批量导出 Mihomo (0)</button>\n</div>\n\n<div class=\"table-head-fixed\" id=\"tableHeadFixed\">\n  <div class=\"row row-head\" id=\"listHead\" hidden>\n    <span class=\"cell cell-checkbox\"><input type=\"checkbox\" id=\"selectAllCheckbox\" title=\"全选当前筛选结果\" /></span>\n    <span class=\"cell\">国家</span>\n    <span class=\"cell\">主机 / IP</span>\n    <span class=\"cell\">评分</span>\n    <span class=\"cell\">纯净度</span>\n    <span class=\"cell\">Ping</span>\n    <span class=\"cell\">速度</span>\n    <span class=\"cell\">在线会话</span>\n    <span class=\"cell\">运行时间</span>\n    <span class=\"cell\">累积用户数</span>\n    <span class=\"cell\">累积流量</span>\n    <span class=\"cell\">运营者</span>\n    <span class=\"cell\">说明</span>\n    <span class=\"cell\">协议</span>\n    <span class=\"cell cell-actions\">操作</span>\n  </div>\n</div>\n\n<main>\n  <div id=\"banner\" class=\"banner\" hidden></div>\n  <div id=\"loadingRow\" class=\"loading-row\">正在获取节点列表…</div>\n\n  <div class=\"table-scroll\" id=\"tableScroll\">\n    <div id=\"list\"></div>\n  </div>\n  <div id=\"emptyState\" class=\"empty\" hidden>没有匹配的节点,试试调整搜索或筛选条件。</div>\n</main>\n\n<footer class=\"footer\">\n  数据来源 <a href=\"https://www.vpngate.net\" target=\"_blank\" rel=\"noopener\">vpngate.net</a>(筑波大学 VPN Gate 学术实验项目,请遵守当地法律法规使用)\n  · Mihomo OpenVPN 字段参考 <a href=\"https://wiki.metacubex.one/config/proxies/openvpn/\" target=\"_blank\" rel=\"noopener\">wiki.metacubex.one</a>\n  · 本工具与上述项目均无官方关联,仅为第三方转换/浏览界面\n</footer>\n\n<!-- 单节点详情弹窗 -->\n<div class=\"modal-overlay\" id=\"modalOverlay\" hidden>\n  <div class=\"modal\">\n    <div class=\"modal-header\">\n      <div>\n        <h2 id=\"modalTitle\">节点详情</h2>\n        <div class=\"sub\" id=\"modalSub\"></div>\n      </div>\n      <button class=\"icon-btn\" id=\"modalClose\" aria-label=\"关闭\">×</button>\n    </div>\n    <div class=\"modal-tabs\">\n      <button class=\"tab active\" data-tab=\"ovpn\">OpenVPN 配置</button>\n      <button class=\"tab\" data-tab=\"mihomo\">Mihomo 配置段</button>\n    </div>\n    <div class=\"modal-body\">\n      <div class=\"tab-panel active\" id=\"tabOvpn\">\n        <div class=\"panel-actions\">\n          <button class=\"btn btn-primary btn-sm\" id=\"copyOvpnBtn\">复制到剪贴板</button>\n          <button class=\"btn btn-sm\" id=\"downloadOvpnBtn\">下载 .ovpn</button>\n        </div>\n        <textarea id=\"ovpnText\" readonly spellcheck=\"false\"></textarea>\n      </div>\n      <div class=\"tab-panel\" id=\"tabMihomo\">\n        <div class=\"warnings\" id=\"mihomoWarnings\" hidden></div>\n        <div class=\"panel-actions\">\n          <button class=\"btn btn-primary btn-sm\" id=\"copyMihomoBtn\">复制到剪贴板</button>\n          <button class=\"btn btn-sm\" id=\"downloadMihomoBtn\">下载 .yaml</button>\n        </div>\n        <textarea id=\"mihomoText\" spellcheck=\"false\"></textarea>\n      </div>\n    </div>\n  </div>\n</div>\n\n<!-- 批量导出弹窗 -->\n<div class=\"modal-overlay\" id=\"bulkModalOverlay\" hidden>\n  <div class=\"modal\">\n    <div class=\"modal-header\">\n      <div>\n        <h2>批量导出 Mihomo 配置</h2>\n        <div class=\"sub\" id=\"bulkSub\"></div>\n      </div>\n      <button class=\"icon-btn\" id=\"bulkModalClose\" aria-label=\"关闭\">×</button>\n    </div>\n    <div class=\"modal-body\">\n      <div class=\"warnings\" id=\"bulkWarnings\" hidden></div>\n      <div class=\"panel-actions\">\n        <button class=\"btn btn-primary btn-sm\" id=\"copyBulkBtn\">复制到剪贴板</button>\n        <button class=\"btn btn-sm\" id=\"downloadBulkBtn\">下载 .yaml</button>\n      </div>\n      <textarea id=\"bulkText\" spellcheck=\"false\"></textarea>\n    </div>\n  </div>\n</div>\n\n<div class=\"toast-container\" id=\"toastContainer\"></div>\n\n<script>\n(function () {\n  'use strict';\n\n  // ==================== 工具函数 ====================\n  function escapeHtml(str) {\n    if (str === null || str === undefined) return '';\n    return String(str)\n      .replace(/&/g, '&amp;')\n      .replace(/</g, '&lt;')\n      .replace(/>/g, '&gt;')\n      .replace(/\"/g, '&quot;')\n      .replace(/'/g, '&#39;');\n  }\n\n  function scrub(v,n){v=String(v==null?'':v);var o='';for(var i=0;i<v.length&&o.length<(n||80);i++){var c=v.charCodeAt(i);o+=(c<32||c===127)?' ':v[i];}return o.replace(/\\s+/g,' ').trim();}\n  function scrubHost(v){return String(v==null?'':v).replace(/[^A-Za-z0-9._:-]/g,'').slice(0,253);}\n  function scrubNum(v,d){var m=String(v==null?'':v).match(/\\d+/);return m?m[0]:d;}\n\n  function flagEmoji(code) {\n    if (!code) return '🌐';\n    const cc = String(code).toUpperCase();\n    if (!/^[A-Z]{2}$/.test(cc)) return '🌐';\n    const points = Array.from(cc).map((c) => 127397 + c.charCodeAt(0));\n    return String.fromCodePoint.apply(String, points);\n  }\n\n  function formatSpeed(bps) {\n    const mbps = bps / 1e6;\n    if (mbps >= 100) return mbps.toFixed(0) + ' Mbps';\n    return mbps.toFixed(1) + ' Mbps';\n  }\n\n  function formatBytes(bytes) {\n    const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];\n    let v = Number(bytes) || 0;\n    let i = 0;\n    while (v >= 1024 && i < units.length - 1) {\n      v /= 1024;\n      i++;\n    }\n    return (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + ' ' + units[i];\n  }\n\n  function formatDuration(ms) {\n    const totalMinutes = Math.floor((Number(ms) || 0) / 60000);\n    const days = Math.floor(totalMinutes / 1440);\n    const hours = Math.floor((totalMinutes % 1440) / 60);\n    const minutes = totalMinutes % 60;\n    if (days > 0) return days + ' 天 ' + hours + ' 小时';\n    if (hours > 0) return hours + ' 小时 ' + minutes + ' 分钟';\n    return minutes + ' 分钟';\n  }\n\n  function formatNumber(n) {\n    return Number(n || 0).toLocaleString('zh-CN');\n  }\n\n  function tierOf(v) {\n    const n = Number(v) || 0;\n    if (n < 50) return 'fast';\n    if (n < 100) return 'mid';\n    if (n < 150) return 'warm';\n    return 'slow';\n  }\n\n  function qualityBadge(q) {\n    var clean = q ? Number(q.clean) : NaN;\n    if (!q || !Number.isFinite(clean)) {\n      return '<span class=\"q-badge q-na\" title=\"暂无风险数据\">纯净度未知</span>';\n    }\n    var risk = Number(q.risk);\n    var cls = q.grade === 'clean' ? 'q-good' : (q.grade === 'mid' ? 'q-mid' : 'q-bad');\n    var tip = '纯净度' + clean + ' / 风险' + (Number.isFinite(risk) ? risk : '未知') + (q.proxy ? ' · 已知代理' : '') + (q.hosting ? ' · 机房' : '') + (q.mobile ? ' · 移动' : '') + ' · ' + (q.isp || '');\n    return '<span class=\"q-badge ' + cls + '\" title=\"' + escapeHtml(tip) + '\">' +\n      '<span>纯净度</span><span class=\"q-value\">' + clean + '</span>' +\n      (Number.isFinite(risk) ? '<span class=\"q-risk\">风险 ' + risk + '</span>' : '') +\n      '</span>';\n  }\n\n  function keyOf(server) {\n    return server.hostName + '|' + server.ip;\n  }\n\n  function safeDecodeBase64(b64) {\n    try {\n      const cleaned = String(b64 || '').replace(/\\s+/g, '');\n      const binary = atob(cleaned);\n      const bytes = new Uint8Array(binary.length);\n      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);\n      return new TextDecoder('utf-8').decode(bytes);\n    } catch (err) {\n      return '# 无法解码该节点的配置数据: ' + err.message;\n    }\n  }\n\n  // ==================== OpenVPN 配置解析 ====================\n  function parseOvpnConfig(raw) {\n    const lines = raw.split(/\\r\\n|\\r|\\n/);\n    const result = {\n      remoteHost: null, remotePort: null, proto: null,\n      cipher: null, auth: null, compLzo: null, dev: null,\n      ca: null, cert: null, key: null, tlsCrypt: null, tlsAuth: null,\n      keyDirection: null, authUserPass: false, mtu: null,\n      ping: null, pingRestart: null,\n    };\n\n    let block = null;\n    let blockLines = [];\n    const blockTagMap = {\n      '<ca>': 'ca', '</ca>': 'ca',\n      '<cert>': 'cert', '</cert>': 'cert',\n      '<key>': 'key', '</key>': 'key',\n      '<tls-crypt>': 'tlsCrypt', '</tls-crypt>': 'tlsCrypt',\n      '<tls-auth>': 'tlsAuth', '</tls-auth>': 'tlsAuth',\n    };\n\n    for (const rawLine of lines) {\n      const trimmed = rawLine.trim();\n\n      if (Object.prototype.hasOwnProperty.call(blockTagMap, trimmed)) {\n        const isClose = trimmed.indexOf('</') === 0;\n        const key = blockTagMap[trimmed];\n        if (!isClose) {\n          block = key;\n          blockLines = [];\n        } else {\n          result[key] = blockLines.join('\\n').trim();\n          block = null;\n        }\n        continue;\n      }\n\n      if (block) {\n        blockLines.push(rawLine.replace(/\\r$/, ''));\n        continue;\n      }\n\n      if (!trimmed || trimmed.charAt(0) === '#' || trimmed.charAt(0) === ';') continue;\n\n      const spaceIdx = trimmed.indexOf(' ');\n      const directive = (spaceIdx === -1 ? trimmed : trimmed.slice(0, spaceIdx)).toLowerCase();\n      const args = spaceIdx === -1 ? '' : trimmed.slice(spaceIdx + 1).trim();\n\n      switch (directive) {\n        case 'remote': {\n          const p = args.split(/\\s+/);\n          result.remoteHost = p[0];\n          if (p[1]) result.remotePort = p[1];\n          break;\n        }\n        case 'proto': {\n          const p = args.toLowerCase();\n          if (p.indexOf('tcp') === 0) result.proto = 'tcp';\n          else if (p.indexOf('udp') === 0) result.proto = 'udp';\n          break;\n        }\n        case 'port':\n          if (!result.remotePort) result.remotePort = args.trim();\n          break;\n        case 'cipher':\n          result.cipher = args.trim();\n          break;\n        case 'data-ciphers':\n          if (!result.cipher) result.cipher = args.split(':')[0].trim();\n          break;\n        case 'auth':\n          result.auth = args.trim();\n          break;\n        case 'comp-lzo':\n          result.compLzo = args.trim() || 'yes';\n          break;\n        case 'dev':\n        case 'dev-type': {\n          const d = args.toLowerCase();\n          if (d.indexOf('tun') === 0) result.dev = 'tun';\n          else if (d.indexOf('tap') === 0) result.dev = 'tap';\n          break;\n        }\n        case 'key-direction':\n          result.keyDirection = args.trim();\n          break;\n        case 'auth-user-pass':\n          result.authUserPass = true;\n          break;\n        case 'tun-mtu':\n        case 'link-mtu':\n          if (!result.mtu) result.mtu = args.trim();\n          break;\n        case 'ping':\n          result.ping = args.trim();\n          break;\n        case 'ping-restart':\n          result.pingRestart = args.trim();\n          break;\n        case 'keepalive': {\n          // keepalive <ping> <ping-restart> 是 ping/ping-restart 的简写指令\n          const p = args.split(/\\s+/);\n          if (p[0]) result.ping = p[0];\n          if (p[1]) result.pingRestart = p[1];\n          break;\n        }\n        default:\n          break;\n      }\n    }\n    return result;\n  }\n\n  // ==================== Mihomo openvpn 配置段生成 ====================\n  const SUPPORTED_CIPHERS = ['AES-128-GCM', 'AES-256-GCM', 'AES-128-CBC', 'AES-256-CBC', 'CHACHA20-POLY1305'];\n  const SUPPORTED_AUTH = ['MD5', 'SHA1', 'SHA256', 'SHA384', 'SHA512'];\n\n  function yamlQuote(str) {\n    return '\"' + String(str).replace(/\\\\/g, '\\\\\\\\').replace(/\"/g, '\\\\\"') + '\"';\n  }\n\n  function yamlBlock(value, indent) {\n    const pad = ' '.repeat(indent);\n    return String(value).replace(/\\r\\n/g, '\\n').split('\\n').map((l) => pad + l).join('\\n');\n  }\n\n  function buildMihomoProxySegment(server, parsed) {\n    const warnings = [];\n    const lines = [];\n    const name = `VPNGate-${scrub(server.countryShort || '??', 4)}-${scrubHost(server.ip)}`;\n\n    lines.push(`- name: ${yamlQuote(name)}`);\n    lines.push(`  type: openvpn`);\n    lines.push(`  server: ${scrubHost(parsed.remoteHost || server.ip)}`);\n    lines.push(`  port: ${scrubNum(parsed.remotePort, 1194)}`);\n\n    const proto = parsed.proto || 'udp';\n    lines.push(`  proto: ${proto}`);\n    // 注意: 这里的 udp 和上面的 proto 是两个完全不同的字段。\n    // proto 指隧道本身连接服务器所用的传输协议(对应 .ovpn 里的 proto 指令);\n    // udp 是 mihomo 所有代理类型通用的字段,表示\"是否允许 UDP 应用流量(DNS/游戏/QUIC等)通过该节点转发\"。\n    // OpenVPN 建立的是完整的 TUN 隧道,一旦连接建立,不论 proto 是 tcp 还是 udp,隧道内都能正常承载 UDP 应用流量,\n    // 因此这里恒为 true,不应跟随 proto 变化(这是早前版本的一个错误,已修正)。\n    lines.push(`  udp: true`);\n\n    if (parsed.authUserPass) {\n      lines.push(`  # 该配置需要用户名/密码认证 (auth-user-pass),请自行填写凭据`);\n      lines.push(`  # username: \"your-username\"`);\n      lines.push(`  # password: \"your-password\"`);\n    }\n\n    if (parsed.cipher) {\n      if (SUPPORTED_CIPHERS.indexOf(parsed.cipher.toUpperCase()) === -1) {\n        warnings.push(`原始 cipher \"${parsed.cipher}\" 不在 mihomo 已知支持列表(${SUPPORTED_CIPHERS.join('/')})中,请留意兼容性`);\n      }\n      lines.push(`  cipher: ${scrub(parsed.cipher, 40)}`);\n    }\n    if (parsed.auth) {\n      if (SUPPORTED_AUTH.indexOf(parsed.auth.toUpperCase()) === -1) {\n        warnings.push(`原始 auth \"${parsed.auth}\" 不在 mihomo 已知支持列表(${SUPPORTED_AUTH.join('/')})中,请留意兼容性`);\n      }\n      lines.push(`  auth: ${scrub(parsed.auth, 20)}`);\n    }\n\n    if (parsed.ca) {\n      lines.push(`  ca: |`);\n      lines.push(yamlBlock(parsed.ca, 4));\n    } else {\n      warnings.push('未在原始配置中找到 <ca> 证书块,而 mihomo 要求必须提供 ca 字段,请检查该节点配置');\n    }\n\n    if (parsed.cert) {\n      lines.push(`  cert: |`);\n      lines.push(yamlBlock(parsed.cert, 4));\n    }\n    if (parsed.key) {\n      lines.push(`  key: |`);\n      lines.push(yamlBlock(parsed.key, 4));\n    }\n    if (!parsed.cert && !parsed.key && !parsed.authUserPass) {\n      warnings.push('未找到客户端证书(cert/key),也未启用 auth-user-pass,请确认该节点的认证方式');\n    }\n\n    if (parsed.tlsCrypt) {\n      lines.push(`  tls-crypt: |`);\n      lines.push(yamlBlock(parsed.tlsCrypt, 4));\n    } else if (parsed.tlsAuth) {\n      lines.push(`  # 注意: 原配置使用的是 tls-auth(独立 HMAC 签名密钥${parsed.keyDirection ? ', key-direction ' + parsed.keyDirection : ''}),而非 tls-crypt`);\n      lines.push(`  # mihomo 文档目前只公开 tls-crypt 字段,以下为尽力映射,如连接异常请对照最新 mihomo 文档核实`);\n      lines.push(`  tls-crypt: |`);\n      lines.push(yamlBlock(parsed.tlsAuth, 4));\n      warnings.push('原始配置使用 tls-auth 而非 tls-crypt,已尽力映射,请手动确认兼容性');\n    }\n\n    if (parsed.compLzo) {\n      lines.push(`  comp-lzo: ${/^(yes|no|adaptive)$/i.test(parsed.compLzo) ? parsed.compLzo : 'yes'}`);\n    }\n\n    const dev = parsed.dev || 'tun';\n    if (dev === 'tap') {\n      warnings.push('原始配置使用 dev tap(二层网桥模式),mihomo 目前仅支持 tun,该节点可能无法通过 mihomo 使用');\n    }\n    // dev 字段不再写入配置: mihomo 只支持 tun 且这本身就是默认值,显式声明没有意义\n\n    if (parsed.mtu) lines.push(`  mtu: ${scrubNum(parsed.mtu, 1500)}`);\n    if (parsed.ping) lines.push(`  ping: ${scrubNum(parsed.ping, 10)}`);\n    if (parsed.pingRestart) lines.push(`  ping-restart: ${scrubNum(parsed.pingRestart, 60)}`);\n\n    return { yaml: lines.join('\\n'), warnings, name };\n  }\n\n  // ==================== 应用状态 ====================\n  const state = {\n    servers: [],\n    filtered: [],\n    search: '',\n    country: '',\n    sortValue: 'score-desc',\n    selected: new Set(),\n    updatedAt: null,\n  };\n\n  const el = (id) => document.getElementById(id);\n\n  // ==================== 数据获取 ====================\n  async function fetchServers(force) {\n    el('refreshBtn').disabled = true;\n    el('statusText').textContent = force ? '正在强制刷新…' : '正在连接 vpngate.net…';\n    hideBanner();\n    try {\n      let data = null;\n      let lastErr = null;\n      for (let attempt = 0; attempt < 2; attempt++) {\n        try {\n          const useRefresh = force && attempt === 0;\n          const res = await fetch('/api/servers' + (useRefresh ? '?refresh=1' : ''), {\n            cache: 'no-store',\n            credentials: 'same-origin',\n            headers: { 'Accept': 'application/json' },\n          });\n          const text = await res.text();\n          if (res.status === 401) {\n            window.location.assign('/login?next=' + encodeURIComponent(window.location.pathname));\n            return;\n          }\n          try { data = JSON.parse(text); } catch (e) {\n            throw new Error(text.slice(0, 160) || ('HTTP ' + res.status));\n          }\n          if (!res.ok || data.error) {\n            throw new Error(data.message || ('HTTP ' + res.status));\n          }\n          lastErr = null;\n          break;\n        } catch (err) {\n          lastErr = err;\n          if (attempt === 0) {\n            el('statusText').textContent = '连接较慢，正在自动重试…';\n            await new Promise((resolve) => setTimeout(resolve, 1200));\n          }\n        }\n      }\n      if (lastErr) throw lastErr;\n      state.servers = (data.servers || []).map((s) => {\n        try {\n          const raw = safeDecodeBase64(s.configDataBase64);\n          s.detectedProto = parseOvpnConfig(raw).proto || 'udp';\n        } catch (err) {\n          s.detectedProto = 'udp';\n        }\n        return s;\n      });\n      state.updatedAt = data.updatedAt;\n      state.selected.clear();\n      populateCountryOptions();\n      applyFiltersAndRender();\n      const timeStr = state.updatedAt ? new Date(state.updatedAt).toLocaleString('zh-CN') : '未知';\n      el('statusText').innerHTML = '<span class=\"dot-ok\">●</span> 已连接' + (data.stale ? '（缓存，后台更新中）' : '') + ' · 共 ' + state.servers.length + ' 个节点 · 更新于 ' + escapeHtml(timeStr);\n      if (data.stale && !window.__vpngateStaleRetry) {\n        window.__vpngateStaleRetry = true;\n        setTimeout(() => { window.__vpngateStaleRetry = false; fetchServers(false); }, 12000);\n      }\n      el('loadingRow').hidden = true;\n      el('listHead').hidden = state.servers.length === 0;\n    } catch (err) {\n      el('statusText').innerHTML = '<span class=\"dot-bad\">●</span> 连接失败';\n      el('loadingRow').hidden = true;\n      showBanner('无法获取 vpngate.net 的节点列表: ' + escapeHtml(err.message) + '。这可能是网络问题或该站点暂时无法访问,请稍后点击右上角\"刷新\"重试。');\n    } finally {\n      el('refreshBtn').disabled = false;\n      updateFixedOffsets();\n    }\n  }\n\n  function showBanner(html) {\n    const b = el('banner');\n    b.innerHTML = html;\n    b.hidden = false;\n  }\n  function hideBanner() {\n    el('banner').hidden = true;\n  }\n\n  // ==================== 筛选 / 排序 / 渲染 ====================\n  function populateCountryOptions() {\n    const counts = new Map();\n    state.servers.forEach((s) => {\n      const key = s.countryShort || '??';\n      const cur = counts.get(key) || { label: s.countryLong || key, count: 0 };\n      cur.count++;\n      counts.set(key, cur);\n    });\n    const entries = Array.from(counts.entries()).sort((a, b) => a[1].label.localeCompare(b[1].label));\n    const select = el('countrySelect');\n    const prevValue = select.value;\n    select.innerHTML = '<option value=\"\">全部国家 (' + state.servers.length + ')</option>';\n    entries.forEach(([code, info]) => {\n      const opt = document.createElement('option');\n      opt.value = code;\n      opt.textContent = flagEmoji(code) + ' ' + info.label + ' (' + info.count + ')';\n      select.appendChild(opt);\n    });\n    select.value = prevValue && counts.has(prevValue) ? prevValue : '';\n    state.country = select.value;\n  }\n\n  function applyFiltersAndRender() {\n    const q = state.search.trim().toLowerCase();\n    let list = state.servers.filter((s) => {\n      if (state.country && s.countryShort !== state.country) return false;\n      if (!q) return true;\n      return (\n        (s.hostName || '').toLowerCase().indexOf(q) !== -1 ||\n        (s.ip || '').toLowerCase().indexOf(q) !== -1 ||\n        (s.countryLong || '').toLowerCase().indexOf(q) !== -1 ||\n        (s.countryShort || '').toLowerCase().indexOf(q) !== -1 ||\n        (s.operator || '').toLowerCase().indexOf(q) !== -1\n      );\n    });\n\n    const [sortKey, sortDir] = state.sortValue.split('-');\n    const dir = sortDir === 'asc' ? 1 : -1;\n    list = list.slice().sort((a, b) => {\n      const qv=(x)=>sortKey==='clean'?(Number(x.quality&&x.quality.clean)||0):(Number(x[sortKey])||0);\n      const ka = qv(a);\n      const kb = qv(b);\n      if (ka < kb) return -1 * dir;\n      if (ka > kb) return 1 * dir;\n      return 0;\n    });\n\n    state.filtered = list;\n    renderList();\n    updateCounts();\n  }\n\n  function renderList() {\n    const html = state.filtered.map((s) => renderRow(s)).join('');\n    el('list').innerHTML = html;\n    el('emptyState').hidden = state.filtered.length !== 0;\n  }\n\n  const SPEED_BAR_MAX_MBPS = 1000; // 速度条固定刻度: 0-1000 Mbps,超过按满格显示\n  function speedBarPercent(bps) {\n    const mbps = (Number(bps) || 0) / 1e6;\n    return Math.max(2, Math.min(100, Math.round((mbps / SPEED_BAR_MAX_MBPS) * 100)));\n  }\n\n  function renderRow(s) {\n    const k = keyOf(s);\n    const checked = state.selected.has(k) ? 'checked' : '';\n    const pingTierName = tierOf(s.ping);\n    const sessionsTierName = tierOf(s.numSessions);\n    const speedPct = speedBarPercent(s.speed);\n    const hostSafe = escapeHtml(s.hostName);\n    const ipSafe = escapeHtml(s.ip);\n    const opSafe = escapeHtml(s.operator || '—');\n    const msgSafe = escapeHtml(s.message || '—');\n    const countryLabel = escapeHtml(s.countryLong || s.countryShort || '未知');\n    const proto = (s.detectedProto === 'tcp') ? 'tcp' : 'udp';\n\n    return (\n      '<div class=\"row row-body\" data-key=\"' + escapeHtml(k) + '\">' +\n        '<span class=\"cell cell-checkbox\"><input type=\"checkbox\" class=\"row-check\" data-key=\"' + escapeHtml(k) + '\" ' + checked + ' /></span>' +\n        '<span class=\"cell cell-country\" data-label=\"国家\" title=\"' + countryLabel + '\">' + flagEmoji(s.countryShort) + ' ' + escapeHtml(s.countryShort || '??') + '</span>' +\n        '<span class=\"cell cell-host\" data-label=\"主机/IP\">' +\n          '<span class=\"ip\">' + ipSafe + '</span>' +\n          '<span class=\"hostname\">' + hostSafe + '</span>' +\n        '</span>' +\n        '<span class=\"cell cell-score\" data-label=\"评分\">' + formatNumber(s.score) + '</span>' +\n        '<span class=\"cell cell-clean\" data-label=\"纯净度\">' + qualityBadge(s.quality) + '</span>' +\n        '<span class=\"cell cell-ping\" data-label=\"Ping\"><span class=\"ping-dot ' + pingTierName + '\"></span>' + formatNumber(s.ping) + ' ms</span>' +\n        '<span class=\"cell\" data-label=\"速度\">' +\n          '<span class=\"speed-wrap\">' +\n            '<span class=\"speed-label\">' + formatSpeed(s.speed) + '</span>' +\n            '<span class=\"speed-track\"><span class=\"speed-fill\" style=\"width:' + speedPct + '%\"></span></span>' +\n          '</span>' +\n        '</span>' +\n        '<span class=\"cell cell-sessions\" data-label=\"在线会话\"><span class=\"tier-badge ' + sessionsTierName + '\">' + formatNumber(s.numSessions) + '</span></span>' +\n        '<span class=\"cell cell-uptime\" data-label=\"运行时间\">' + formatDuration(s.uptime) + '</span>' +\n        '<span class=\"cell cell-users\" data-label=\"累积用户数\">' + formatNumber(s.totalUsers) + '</span>' +\n        '<span class=\"cell cell-traffic\" data-label=\"累积流量\">' + formatBytes(s.totalTraffic) + '</span>' +\n        '<span class=\"cell cell-operator\" data-label=\"运营者\" title=\"' + opSafe + '\">' + opSafe + '</span>' +\n        '<span class=\"cell cell-message\" data-label=\"说明\" title=\"' + msgSafe + '\">' + msgSafe + '</span>' +\n        '<span class=\"cell cell-protocol\" data-label=\"协议\"><span class=\"proto-badge proto-' + proto + '\">' + proto.toUpperCase() + '</span></span>' +\n        '<span class=\"cell cell-actions\" data-label=\"\">' +\n          '<button class=\"btn btn-sm view-ovpn-btn\" data-key=\"' + escapeHtml(k) + '\">OpenVPN</button>' +\n          '<button class=\"btn btn-sm view-mihomo-btn\" data-key=\"' + escapeHtml(k) + '\">Mihomo</button>' +\n        '</span>' +\n      '</div>'\n    );\n  }\n\n  function updateCounts() {\n    el('countBadge').textContent = state.filtered.length + ' 个节点' + (state.filtered.length !== state.servers.length ? ' (共 ' + state.servers.length + ')' : '');\n    const selCount = state.selected.size;\n    const bulkBtn = el('bulkExportBtn');\n    bulkBtn.textContent = '批量导出 Mihomo (' + selCount + ')';\n    bulkBtn.disabled = selCount === 0;\n\n    const allChecked = state.filtered.length > 0 && state.filtered.every((s) => state.selected.has(keyOf(s)));\n    el('selectAllCheckbox').checked = allChecked;\n  }\n\n  // ==================== 弹窗:节点详情 ====================\n  function showModal(id) {\n    el(id).hidden = false;\n  }\n  function hideModal(id) {\n    el(id).hidden = true;\n  }\n\n  function renderWarnings(targetId, warnings) {\n    const box = el(targetId);\n    if (!warnings || warnings.length === 0) {\n      box.hidden = true;\n      box.innerHTML = '';\n      return;\n    }\n    box.hidden = false;\n    box.innerHTML = '⚠️ 转换提示<ul>' + warnings.map((w) => '<li>' + escapeHtml(w) + '</li>').join('') + '</ul>';\n  }\n\n  function openDetailModal(server, initialTab) {\n    const raw = safeDecodeBase64(server.configDataBase64);\n    const parsed = parseOvpnConfig(raw);\n    const { yaml, warnings } = buildMihomoProxySegment(server, parsed);\n\n    el('modalTitle').textContent = flagEmoji(server.countryShort) + ' ' + (server.countryLong || server.countryShort || '未知地区');\n    el('modalSub').textContent = server.hostName + ' · ' + server.ip;\n\n    el('ovpnText').value = raw;\n    el('mihomoText').value = yamlBlock(yaml, 2);\n    renderWarnings('mihomoWarnings', warnings);\n\n    switchTab(initialTab || 'ovpn');\n    showModal('modalOverlay');\n  }\n\n  function switchTab(tab) {\n    document.querySelectorAll('#modalOverlay .tab').forEach((btn) => {\n      btn.classList.toggle('active', btn.getAttribute('data-tab') === tab);\n    });\n    el('tabOvpn').classList.toggle('active', tab === 'ovpn');\n    el('tabMihomo').classList.toggle('active', tab === 'mihomo');\n  }\n\n  // ==================== 每国择优(L1: 非 JP 每国各 1 个, 对齐后端 /sub?mode=merged) ====================\n  function perCountryPick() {\n    const MIN_SPEED = 2 * 1e6, MAX_PING = 300, MIN_CLEAN = 15, MAXC = 20;\n    const cand = [];\n    for (const s of state.servers) {\n      const cc = (s.countryShort || '').toUpperCase();\n      if (!cc || cc === 'JP') continue;\n      if (s.speed && s.speed < MIN_SPEED) continue;\n      if (s.ping > 0 && s.ping > MAX_PING) continue;\n      if (s.quality && s.quality.clean < MIN_CLEAN) continue;\n      let p = null;\n      try { p = parseOvpnConfig(safeDecodeBase64(s.configDataBase64)); } catch (e) { p = null; }\n      if (!p || !p.ca) continue;\n      cand.push(s);\n    }\n    const pv = (x) => (x.ping > 0 ? x.ping : 99999);\n    const cv = (x) => (x.quality ? Number(x.quality.clean) || 0 : 50);\n    cand.sort((a, b) => b.score - a.score || pv(a) - pv(b) || b.speed - a.speed || cv(b) - cv(a));\n    const byCc = new Map(), seenIp = new Set();\n    for (const s of cand) {\n      const cc = (s.countryShort || '').toUpperCase();\n      if (byCc.has(cc) || seenIp.has(s.ip)) continue;\n      byCc.set(cc, s); seenIp.add(s.ip);\n    }\n    let arr = Array.from(byCc.values());\n    arr.sort((a, b) => b.score - a.score || b.speed - a.speed || pv(a) - pv(b));\n    return arr.slice(0, MAXC);\n  }\n\n  function applyPerCountry() {\n    const pick = perCountryPick();\n    if (!pick.length) { showToast('当前没有符合 L1 宽松条件的其他国家节点', 'error'); return; }\n    state.search = ''; el('searchInput').value = '';\n    el('countrySelect').value = ''; state.country = '';\n    state.selected.clear();\n    pick.forEach((s) => state.selected.add(keyOf(s)));\n    applyFiltersAndRender();\n    showToast('已为 ' + pick.length + ' 个国家各选 1 个最优节点(L1 宽松)', 'success');\n    openBulkModal();\n  }\n\n  // ==================== 弹窗:批量导出 ====================\n  function openBulkModal() {\n    const selectedServers = state.servers.filter((s) => state.selected.has(keyOf(s)));\n    if (selectedServers.length === 0) {\n      showToast('请先勾选至少一个节点', 'error');\n      return;\n    }\n    const allWarnings = [];\n    const segments = selectedServers.map((s) => {\n      const raw = safeDecodeBase64(s.configDataBase64);\n      const parsed = parseOvpnConfig(raw);\n      const { yaml, warnings } = buildMihomoProxySegment(s, parsed);\n      warnings.forEach((w) => allWarnings.push('[' + s.countryShort + ' ' + s.ip + '] ' + w));\n      return yaml;\n    });\n    const full = 'proxies:\\n' + segments.map((seg) => yamlBlock(seg, 2)).join('\\n');\n    el('bulkSub').textContent = '已选 ' + selectedServers.length + ' 个节点';\n    el('bulkText').value = full;\n    renderWarnings('bulkWarnings', allWarnings);\n    showModal('bulkModalOverlay');\n  }\n\n  // ==================== 剪贴板 / 下载 / 提示 ====================\n  function legacyCopy(text) {\n    const ta = document.createElement('textarea');\n    ta.value = text;\n    ta.style.position = 'fixed';\n    ta.style.opacity = '0';\n    document.body.appendChild(ta);\n    ta.focus();\n    ta.select();\n    document.execCommand('copy');\n    document.body.removeChild(ta);\n  }\n\n  async function copyText(text, successMsg) {\n    try {\n      if (navigator.clipboard && window.isSecureContext) {\n        await navigator.clipboard.writeText(text);\n      } else {\n        legacyCopy(text);\n      }\n      showToast(successMsg || '已复制到剪贴板', 'success');\n    } catch (err) {\n      try {\n        legacyCopy(text);\n        showToast(successMsg || '已复制到剪贴板', 'success');\n      } catch (err2) {\n        showToast('复制失败,请手动选择文本复制', 'error');\n      }\n    }\n  }\n\n  function downloadText(filename, text) {\n    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });\n    const url = URL.createObjectURL(blob);\n    const a = document.createElement('a');\n    a.href = url;\n    a.download = filename;\n    document.body.appendChild(a);\n    a.click();\n    document.body.removeChild(a);\n    setTimeout(() => URL.revokeObjectURL(url), 1000);\n    showToast('已下载 ' + filename, 'success');\n  }\n\n  function showToast(msg, type) {\n    const container = el('toastContainer');\n    const item = document.createElement('div');\n    item.className = 'toast ' + (type === 'error' ? 'toast-error' : 'toast-success');\n    item.textContent = msg;\n    container.appendChild(item);\n    requestAnimationFrame(() => item.classList.add('show'));\n    setTimeout(() => {\n      item.classList.remove('show');\n      setTimeout(() => item.remove(), 300);\n    }, 2800);\n  }\n\n  // ==================== 事件绑定 ====================\n  function wireEvents() {\n    el('refreshBtn').addEventListener('click', () => fetchServers(true));\n\n    el('searchInput').addEventListener('input', (e) => {\n      state.search = e.target.value;\n      applyFiltersAndRender();\n    });\n    el('countrySelect').addEventListener('change', (e) => {\n      state.country = e.target.value;\n      applyFiltersAndRender();\n    });\n    el('sortSelect').addEventListener('change', (e) => {\n      state.sortValue = e.target.value;\n      applyFiltersAndRender();\n    });\n\n    el('selectAllCheckbox').addEventListener('change', (e) => {\n      if (e.target.checked) {\n        state.filtered.forEach((s) => state.selected.add(keyOf(s)));\n      } else {\n        state.filtered.forEach((s) => state.selected.delete(keyOf(s)));\n      }\n      renderList();\n      updateCounts();\n    });\n\n    (function () {\n      const btn = document.createElement('button');\n      btn.id = 'perCountryBtn';\n      btn.className = 'btn';\n      btn.title = '按 L1 宽松标准, 为除日本外每个国家各选 1 个最优节点并打开导出';\n      btn.textContent = '每国择优';\n      const bulk = el('bulkExportBtn');\n      if (bulk && bulk.parentNode) bulk.parentNode.insertBefore(btn, bulk);\n      btn.addEventListener('click', applyPerCountry);\n    })();\n    el('bulkExportBtn').addEventListener('click', openBulkModal);\n\n    // 事件委托: 行内 checkbox 与 \"查看配置\" 按钮\n    el('list').addEventListener('change', (e) => {\n      if (e.target.classList.contains('row-check')) {\n        const k = e.target.getAttribute('data-key');\n        if (e.target.checked) state.selected.add(k);\n        else state.selected.delete(k);\n        updateCounts();\n      }\n    });\n    el('list').addEventListener('click', (e) => {\n      const ovpnBtn = e.target.closest('.view-ovpn-btn');\n      const mihomoBtn = e.target.closest('.view-mihomo-btn');\n      const btn = ovpnBtn || mihomoBtn;\n      if (!btn) return;\n      const k = btn.getAttribute('data-key');\n      const server = state.servers.find((s) => keyOf(s) === k);\n      if (server) openDetailModal(server, mihomoBtn ? 'mihomo' : 'ovpn');\n    });\n\n    // 详情弹窗\n    el('modalClose').addEventListener('click', () => hideModal('modalOverlay'));\n    el('modalOverlay').addEventListener('click', (e) => {\n      if (e.target.id === 'modalOverlay') hideModal('modalOverlay');\n    });\n    document.querySelectorAll('#modalOverlay .tab').forEach((btn) => {\n      btn.addEventListener('click', () => switchTab(btn.getAttribute('data-tab')));\n    });\n    el('copyOvpnBtn').addEventListener('click', () => copyText(el('ovpnText').value, 'OpenVPN 配置已复制'));\n    el('downloadOvpnBtn').addEventListener('click', () => {\n      const name = (el('modalSub').textContent || 'vpngate').replace(/[^\\w.\\-]+/g, '_');\n      downloadText(name + '.ovpn', el('ovpnText').value);\n    });\n    el('copyMihomoBtn').addEventListener('click', () => copyText(el('mihomoText').value, 'Mihomo 配置段已复制'));\n    el('downloadMihomoBtn').addEventListener('click', () => {\n      const name = (el('modalSub').textContent || 'vpngate').replace(/[^\\w.\\-]+/g, '_');\n      downloadText(name + '.mihomo.yaml', el('mihomoText').value);\n    });\n\n    // 批量弹窗\n    el('bulkModalClose').addEventListener('click', () => hideModal('bulkModalOverlay'));\n    el('bulkModalOverlay').addEventListener('click', (e) => {\n      if (e.target.id === 'bulkModalOverlay') hideModal('bulkModalOverlay');\n    });\n    el('copyBulkBtn').addEventListener('click', () => copyText(el('bulkText').value, '已复制 ' + state.selected.size + ' 个节点的 Mihomo 配置'));\n    el('downloadBulkBtn').addEventListener('click', () => downloadText('vpngate-mihomo-proxies.yaml', el('bulkText').value));\n\n    document.addEventListener('keydown', (e) => {\n      if (e.key === 'Escape') {\n        hideModal('modalOverlay');\n        hideModal('bulkModalOverlay');\n      }\n    });\n\n    // 横向滚动同步: 固定表头随数据区域的横向滚动一起移动\n    el('tableScroll').addEventListener(\n      'scroll',\n      () => {\n        el('tableHeadFixed').scrollLeft = el('tableScroll').scrollLeft;\n      },\n      { passive: true }\n    );\n  }\n\n  // ==================== 固定定位布局: 动态测量高度,而不是写死像素值 ====================\n  function updateFixedOffsets() {\n    const topbarEl = document.querySelector('.topbar');\n    const toolbarEl = document.querySelector('.toolbar');\n    const headFixedEl = el('tableHeadFixed');\n    const mainEl = document.querySelector('main');\n    if (!topbarEl || !toolbarEl || !headFixedEl || !mainEl) return;\n\n    const topbarH = topbarEl.offsetHeight;\n    toolbarEl.style.top = topbarH + 'px';\n\n    const toolbarH = toolbarEl.offsetHeight;\n    headFixedEl.style.top = (topbarH + toolbarH) + 'px';\n\n    const headFixedVisible = getComputedStyle(headFixedEl).display !== 'none';\n    const headFixedH = headFixedVisible ? headFixedEl.offsetHeight : 0;\n\n    mainEl.style.paddingTop = (toolbarH + headFixedH) + 'px';\n  }\n\n  function setupFixedOffsetWatchers() {\n    updateFixedOffsets();\n    window.addEventListener('resize', updateFixedOffsets);\n    if (typeof ResizeObserver !== 'undefined') {\n      const ro = new ResizeObserver(() => updateFixedOffsets());\n      ro.observe(document.querySelector('.topbar'));\n      ro.observe(document.querySelector('.toolbar'));\n      ro.observe(el('listHead'));\n    }\n  }\n\n  wireEvents();\n  setupFixedOffsetWatchers();\n  fetchServers(false);\n})();\n</script>\n</body>\n</html>\n";

// ============================================================
// 端点：
//   /  /index.html   节点浏览器（表格含“纯净度”列，单节点/批量转 Mihomo）
//   /api/servers     实时节点 JSON（边缘缓存；每节点附 quality 风险画像）
//   /sub /mihomo /clash /subscribe   输出完整可直接订阅的 Mihomo 配置
//       参数: n=1..30(默认8)  cc=国家码  proto=tcp|udp|any(默认tcp)
//             sort=score|speed|ping|clean(默认score)  min=最低Mbps(默认3)
//             clean=1(只留非代理/非机房且clean>=50)  maxrisk=0..100 风险上限
//             name=选择组名  refresh=1(绕过缓存)
// 质量源: ip-api.com 批量接口；画像内存缓存6h，故障自动降级为 null，不阻断出节点
// ============================================================
const VPNGATE_API_URL = 'https://www.vpngate.net/api/iphone/';
const UPSTREAM_TTL = 120; // 原始列表新鲜期 2 分钟；过期先返回 last-good 并后台刷新
const API_FRESH_TTL = 90; // 完整 API 新鲜期 90 秒
const LAST_GOOD_TTL = 24 * 3600; // Cache API / KV 中 last-good 至少保留 24 小时
const LAST_GOOD_KEYS = {
  raw: 'vpngate-clean:last-good-raw:v3',
  api: 'vpngate-clean:last-good-api:v3',
};

// ============================================================
// 合并订阅(?mode=merged)专用：自建「日本承载IP落地」VLESS-Reality 节点
//   该节点落在 VPS 本机出口 IP(承载IP)，不经过 VPNGate tun0 住宅落地
// ⚠️ 私有参数请自行填写后再部署,切勿把真实 IP/UUID/密钥提交到公开仓库
// ============================================================
const SELF_JP_NODE = {
  name: '日本-自建承载落地',
  server: 'YOUR_SERVER_IP',
  port: 443,
  uuid: 'YOUR_UUID',
  network: 'tcp',
  flow: 'xtls-rprx-vision',
  sni: 'www.ibm.com',
  pbk: 'YOUR_REALITY_PUBLIC_KEY',
  sid: 'YOUR_REALITY_SHORT_ID',
  fp: 'chrome',
};
const PER_COUNTRY_MAX = 20;   // 非日本国家最多各取 1 个的国家数上限
const L1_MIN_CLEAN = 15;      // L1 宽松: 仅当“有画像且 clean<15(极脏)”才剔除; 无画像保留
const OTHER_MIN_SPEED = 2;    // 其他国家默认最低速度 Mbps
const OTHER_MAX_PING = 300;   // 其他国家默认最大延迟 ms


// ------------------------------------------------------------
// 页面登录：网页表单 + 签名 cookie（兼容 Basic Auth 给程序调用）
// cookie 用 AUTH_PASS 派生 HMAC 签名，改密码后旧 cookie 自动失效
// ------------------------------------------------------------
const SESSION_COOKIE = 'gw_session';
const SESSION_TTL_MS = 7 * 24 * 3600 * 1000;

function b64urlEncode(bytes) {
  let s = '';
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
function b64urlDecode(str) {
  const s = str.replace(/-/g, '+').replace(/_/g, '/');
  const bin = atob(s + '='.repeat((4 - (s.length % 4)) % 4));
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
function safeEqual(a, b) {
  const ea = new TextEncoder().encode(String(a));
  const eb = new TextEncoder().encode(String(b));
  if (ea.length !== eb.length) return false;
  if (crypto.subtle && crypto.subtle.timingSafeEqual) return crypto.subtle.timingSafeEqual(ea, eb);
  let diff = 0;
  for (let i = 0; i < ea.length; i++) diff |= ea[i] ^ eb[i];
  return diff === 0;
}
async function sessionKey(env) {
  return crypto.subtle.importKey('raw', new TextEncoder().encode(env.AUTH_PASS || ''),
    { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
}
async function makeSessionCookie(env) {
  const exp = Date.now() + SESSION_TTL_MS;
  const payload = b64urlEncode(new TextEncoder().encode(exp + '|' + (env.AUTH_USER || '')));
  const sig = await crypto.subtle.sign('HMAC', await sessionKey(env), new TextEncoder().encode(payload));
  const value = payload + '.' + b64urlEncode(new Uint8Array(sig));
  return SESSION_COOKIE + '=' + value + '; Path=/; Max-Age=' + Math.floor(SESSION_TTL_MS / 1000) +
    '; HttpOnly; Secure; SameSite=Lax';
}
async function hasValidSession(request, env) {
  if (!env.AUTH_PASS) return false;
  const cookie = request.headers.get('Cookie') || '';
  let value = '';
  for (const part of cookie.split(';')) {
    const i = part.indexOf('=');
    if (i > 0 && part.slice(0, i).trim() === SESSION_COOKIE) value = part.slice(i + 1).trim();
  }
  const dot = value.lastIndexOf('.');
  if (dot <= 0) return false;
  const payload = value.slice(0, dot);
  try {
    const ok = await crypto.subtle.verify('HMAC', await sessionKey(env),
      b64urlDecode(value.slice(dot + 1)), new TextEncoder().encode(payload));
    if (!ok) return false;
    const text = new TextDecoder().decode(b64urlDecode(payload));
    const sep = text.indexOf('|');
    const exp = Number(text.slice(0, sep));
    const user = text.slice(sep + 1);
    return Number.isFinite(exp) && exp > Date.now() && safeEqual(user, env.AUTH_USER || '');
  } catch (e) { return false; }
}
function hasValidBasicAuth(request, env) {
  if (!env.AUTH_PASS) return false;
  const auth = request.headers.get('Authorization') || '';
  if (!auth.startsWith('Basic ')) return false;
  try {
    const bin = atob(auth.slice(6).trim());
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const decoded = new TextDecoder().decode(bytes);
    return safeEqual(decoded, (env.AUTH_USER || '') + ':' + env.AUTH_PASS);
  } catch (e) { return false; }
}
// 机器 token:仅供槽位容器刷新候选池,只放行 GET /api/servers 与 GET /api/scam,
// 与页面登录(AUTH_USER/AUTH_PASS)、订阅(SUB_TOKEN)完全独立。
async function hasValidApiToken(request, env) {
  if (!env.API_TOKEN) return false;
  const given = request.headers.get('x-api-token') || '';
  if (!given) return false;
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([
    crypto.subtle.digest('SHA-256', enc.encode(given)),
    crypto.subtle.digest('SHA-256', enc.encode(env.API_TOKEN)),
  ]);
  const ea = new Uint8Array(a), eb = new Uint8Array(b);
  if (crypto.subtle.timingSafeEqual) return crypto.subtle.timingSafeEqual(ea, eb);
  let diff = 0;
  for (let i = 0; i < ea.length; i++) diff |= ea[i] ^ eb[i];
  return diff === 0;
}
function loginPage(error, next) {
  const err = error ? '<p class="err">' + error + '</p>' : '';
  const nextField = next ? '<input type="hidden" name="next" value="' + next.replace(/"/g, '&quot;') + '">' : '';
  return '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1.0">' +
    '<title>登录 · VPNGate 节点浏览器</title><style>' +
    'body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0B0F17;color:#EAF0F7;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;padding:20px;box-sizing:border-box}' +
    '.card{width:100%;max-width:340px;background:#131A26;border:1px solid #263145;border-radius:12px;padding:28px 24px;box-sizing:border-box}' +
    'h1{font-size:18px;margin:0 0 4px}p.sub{margin:0 0 20px;color:#8996AC;font-size:13px}' +
    'label{display:block;font-size:13px;color:#8996AC;margin:14px 0 6px}' +
    'input[type=text],input[type=password]{width:100%;box-sizing:border-box;background:#1B2434;border:1px solid #263145;border-radius:7px;color:#EAF0F7;padding:11px 12px;font-size:16px}' +
    'button{width:100%;margin-top:22px;background:#2DD4BF;color:#06231E;border:0;border-radius:7px;padding:12px;font-size:15px;font-weight:600;cursor:pointer}' +
    '.err{background:rgba(248,113,113,.12);color:#F87171;border-radius:7px;padding:10px 12px;font-size:13px;margin:0 0 6px}' +
    '</style></head><body><form class="card" method="post" action="/login">' +
    '<h1>VPNGate 节点浏览器</h1><p class="sub">登录后继续</p>' + err +
    '<label for="username">用户名</label>' +
    '<input id="username" name="username" type="text" autocomplete="username" autocapitalize="none" required>' +
    '<label for="password">密码</label>' +
    '<input id="password" name="password" type="password" autocomplete="current-password" required>' +
    nextField + '<button type="submit">登录</button></form></body></html>';
}
function safeNext(v) {
  return (typeof v === 'string' && v.startsWith('/') && !v.startsWith('//') && !v.startsWith('/login')) ? v : '/';
}
async function handleLogin(request, env, url) {
  if (request.method === 'POST') {
    let user = '', pass = '', next = '/';
    try {
      const form = await request.formData();
      user = String(form.get('username') || '');
      pass = String(form.get('password') || '');
      next = safeNext(String(form.get('next') || '/'));
    } catch (e) {}
    if (env.AUTH_PASS && safeEqual(user, env.AUTH_USER || '') && safeEqual(pass, env.AUTH_PASS)) {
      return new Response(null, { status: 303, headers: { 'Location': next, 'Set-Cookie': await makeSessionCookie(env), 'cache-control': 'no-store' } });
    }
    return new Response(loginPage('账号或密码不正确', next === '/' ? '' : next),
      { status: 401, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' } });
  }
  if (await hasValidSession(request, env) || hasValidBasicAuth(request, env)) {
    return new Response(null, { status: 303, headers: { 'Location': safeNext(url.searchParams.get('next') || '/') } });
  }
  const next = safeNext(url.searchParams.get('next') || '/');
  return new Response(loginPage('', next === '/' ? '' : next),
    { status: 200, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' } });
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const p = url.pathname.replace(/\/+$/, '') || '/';
    const suiPath = (env.SUI_PATH || '').replace(/\/+$/, '');
    const upstreamOrigin = (env.UPSTREAM_ORIGIN || '').replace(/\/+$/, '');
    const publicOrigin = (env.PUBLIC_ORIGIN || '').replace(/\/+$/, '');
    const cleanSubPrefix = env.CLEAN_SUB_PREFIX || '';
    const bembySubPrefix = env.BEMBY_SUB_PREFIX || '';
    if (suiPath && upstreamOrigin && (url.pathname === suiPath || url.pathname.startsWith(suiPath + '/'))) {
      const upUrl = upstreamOrigin + url.pathname + url.search;
      const headers = new Headers(request.headers);
      headers.delete('host');
      headers.delete('authorization');
      headers.delete('x-api-token');
      const origin = headers.get('origin');
      if (origin && publicOrigin) headers.set('origin', origin.replace(publicOrigin, upstreamOrigin));
      const referer = headers.get('referer');
      if (referer && publicOrigin) headers.set('referer', referer.replace(publicOrigin, upstreamOrigin));
      const up = await fetch(upUrl, {
        method: request.method,
        headers,
        body: (request.method === 'GET' || request.method === 'HEAD') ? undefined : request.body,
        redirect: 'manual',
        cf: { cacheTtl: 0, cacheEverything: false },
      });
      const respHeaders = new Headers(up.headers);
      respHeaders.delete('content-encoding');
      respHeaders.delete('content-length');
      const loc = respHeaders.get('location');
      if (loc && publicOrigin) respHeaders.set('location', loc.replace(upstreamOrigin, publicOrigin));
      return new Response(up.body, { status: up.status, statusText: up.statusText, headers: respHeaders });
    }
    if (p === '/api/scam' && request.method === 'GET') {
      if (!(await hasValidApiToken(request, env))) {
        return new Response('Unauthorized', { status: 401, headers: { 'cache-control': 'no-store' } });
      }
      try { return await handleScamApi(url, ctx); }
      catch (err) { return new Response('score=unknown\n', { headers: { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' } }); }
    }
    if (p === '/api/servers' && request.method === 'GET' && (await hasValidApiToken(request, env))) {
      try { return await handleServersApi(request, ctx, env); }
      catch (err) { return new Response('Worker error', { status: 500, headers: { 'cache-control': 'no-store' } }); }
    }
    const isCleanSub = p === '/clean-sub' || p.startsWith('/clean-sub.');
    const isBembySub = p === '/bemby-sub' || p.startsWith('/bemby-sub.');
    if (isCleanSub || isBembySub) {
      const want = isBembySub ? env.BEMBY_SUB_TOKEN : env.SUB_TOKEN;
      const tokenOk = want && url.searchParams.get('token') === want;
      if (!tokenOk) return new Response('Unauthorized', { status: 401, headers: { 'cache-control': 'no-store' } });
    } else if (p === '/login') {
      return await handleLogin(request, env, url);
    } else if (p === '/logout') {
      return new Response(null, { status: 303, headers: { 'Location': '/login', 'Set-Cookie': SESSION_COOKIE + '=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax' } });
    } else if (!hasValidBasicAuth(request, env) && !(await hasValidSession(request, env))) {
      const accept = request.headers.get('Accept') || '';
      if (request.method === 'GET' && (p === '/' || p === '/index.html' || accept.includes('text/html'))) {
        const next = (p === '/' || p === '/index.html') ? '' : p + url.search;
        return new Response(loginPage('', next), { status: 200, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store' } });
      }
      return new Response('Unauthorized', { status: 401, headers: { 'cache-control': 'no-store' } });
    }
    try {
      let cleanSub = {'/clean-sub.yaml':['yaml','text/yaml; charset=utf-8'],'/clean-sub.txt':['txt','text/plain; charset=utf-8'],'/clean-sub.json':['json','application/json; charset=utf-8']}[p];
      if (!cleanSub && isBembySub) cleanSub = {'/bemby-sub.yaml':['yaml','text/yaml; charset=utf-8'],'/bemby-sub.txt':['txt','text/plain; charset=utf-8'],'/bemby-sub.json':['json','application/json; charset=utf-8']}[p];
      if (p === '/clean-sub' || p === '/bemby-sub') { const ua = (request.headers.get('User-Agent')||'').toLowerCase(); cleanSub = /clash|mihomo|meta|flclash|stash/.test(ua) ? ['yaml','text/yaml; charset=utf-8'] : /sing-box|singbox|sfa|sfi|sfm/.test(ua) ? ['json','application/json; charset=utf-8'] : ['txt','text/plain; charset=utf-8']; }
      if (cleanSub) { const subPrefix = isBembySub ? bembySubPrefix : cleanSubPrefix; if (!upstreamOrigin || !subPrefix) return new Response('clean subscription upstream not configured', {status:500}); const up = await fetch(upstreamOrigin + subPrefix + '.' + cleanSub[0], {cf:{cacheTtl:0,cacheEverything:false}}); if (!up.ok) return new Response('upstream ' + up.status, {status:502}); return new Response(await up.text(), {headers:{'content-type':cleanSub[1],'cache-control':'no-cache'}}); }
      if (p === '/api/servers') return await handleServersApi(request, ctx, env);
      if (p === '/sub' || p === '/mihomo' || p === '/clash' || p === '/subscribe') {
        return await handleSubscription(url, ctx, env);
      }
      if (p === '/' || p === '/index.html') {
        return new Response(HTML_PAGE, {
          headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-cache' },
        });
      }
      return new Response('Not Found', { status: 404 });
    } catch (err) {
      return new Response('Worker error: ' + (err && err.message ? err.message : String(err)), {
        status: 500,
        headers: { 'content-type': 'text/plain; charset=utf-8' },
      });
    }
  },
};

// ------------------------------------------------------------
// 上游 VPNGate CSV 拉取 + 边缘缓存
// ------------------------------------------------------------
function lastGoodCacheRequest(kind) {
  return new Request('https://vpngate-cache.internal/' + kind + '?v=4');
}

async function readLastGood(kind, env) {
  const hasCache = typeof caches !== 'undefined' && caches.default;
  if (hasCache) {
    try {
      const hit = await caches.default.match(lastGoodCacheRequest(kind));
      if (hit) {
        const body = await hit.text();
        const storedAt = Number(hit.headers.get('x-vpngate-stored-at')) || 0;
        if (body && storedAt) return { body, storedAt, source: 'cache' };
      }
    } catch (e) {}
  }
  const kv = env && env.VPNGATE_CACHE;
  if (kv && kv.getWithMetadata) {
    try {
      const got = await kv.getWithMetadata(LAST_GOOD_KEYS[kind], { type: 'text', cacheTtl: 60 });
      const storedAt = Number(got && got.metadata && got.metadata.storedAt) || 0;
      if (got && got.value && storedAt) {
        const item = { body: got.value, storedAt, source: 'kv' };
        // Backfill this colo so subsequent browser requests do not depend on KV latency.
        if (hasCache) {
          try {
            await caches.default.put(lastGoodCacheRequest(kind), new Response(item.body, {
              headers: {
                'content-type': kind === 'api' ? 'application/json; charset=utf-8' : 'text/plain; charset=utf-8',
                'cache-control': 'public, max-age=' + LAST_GOOD_TTL,
                'x-vpngate-stored-at': String(storedAt),
              },
            }));
          } catch (e) {}
        }
        return item;
      }
    } catch (e) {}
  }
  return null;
}

async function writeLastGood(kind, body, storedAt, env, ctx, awaitWrite) {
  const jobs = [];
  if (typeof caches !== 'undefined' && caches.default) {
    jobs.push(caches.default.put(lastGoodCacheRequest(kind), new Response(body, {
      headers: {
        'content-type': kind === 'api' ? 'application/json; charset=utf-8' : 'text/plain; charset=utf-8',
        'cache-control': 'public, max-age=' + LAST_GOOD_TTL,
        'x-vpngate-stored-at': String(storedAt),
      },
    })).catch(() => {}));
  }
  const kv = env && env.VPNGATE_CACHE;
  if (kv && kv.put) {
    // KV is the cross-colo last-good copy. Cache API alone is colo-local and can be evicted.
    jobs.push(kv.put(LAST_GOOD_KEYS[kind], body, {
      expirationTtl: LAST_GOOD_TTL,
      metadata: { storedAt },
    }).catch(() => {}));
  }
  if (!jobs.length) return;
  const all = Promise.all(jobs);
  if (awaitWrite) await all;
  else if (ctx && ctx.waitUntil) ctx.waitUntil(all);
}

async function fetchUpstreamCsvOnce(url, timeoutMs, controller) {
  const timer = setTimeout(() => controller.abort(new Error('timeout')), timeoutMs);
  try {
    const upstream = await fetch(url, {
      headers: { 'User-Agent': 'Mozilla/5.0 (compatible; VPNGateSubWorker/2.1)', Accept: 'text/plain,*/*' },
      signal: controller.signal,
      cf: { cacheTtl: 0, cacheEverything: false },
    });
    if (!upstream.ok) throw new Error('HTTP ' + upstream.status);
    const text = await upstream.text();
    const parsed = parseVpnGateCsv(text);
    if (parsed.length < 10) throw new Error('empty-or-truncated:' + parsed.length);
    return { text, parsed };
  } finally {
    clearTimeout(timer);
  }
}

async function fetchUpstreamCsv(simulateTimeout, background) {
  if (simulateTimeout) throw new Error('simulated upstream timeout');
  const attempts = background ? [
    ['https://www.vpngate.net/api/iphone/', 12000],
    ['http://www.vpngate.net/api/iphone/', 20000],
  ] : [
    ['https://www.vpngate.net/api/iphone/', 25000],
    ['http://www.vpngate.net/api/iphone/', 45000],
  ];
  const controllers = attempts.map(() => new AbortController());
  try {
    const got = await Promise.any(attempts.map(([url, ms], i) =>
      fetchUpstreamCsvOnce(url, ms, controllers[i])));
    controllers.forEach((c) => { try { c.abort(new Error('superseded')); } catch (e) {} });
    return got;
  } catch (firstErr) {
    if (background) throw firstErr;
    // One clean HTTPS retry for transient disconnects. Cold-start callers may wait,
    // but any existing last-good is returned before this path is reached.
    try {
      return await fetchUpstreamCsvOnce('https://www.vpngate.net/api/iphone/', 25000, new AbortController());
    } catch (retryErr) {
      const detail = retryErr && retryErr.message ? retryErr.message : String(retryErr);
      throw new Error('vpngate.net 拉取失败(' + detail + ')');
    }
  }
}

async function getServers(ctx, opts) {
  const force = !!(opts && opts.force);
  const refreshOnly = !!(opts && opts.refreshOnly);
  const env = opts && opts.env;
  const last = await readLastGood('raw', env);
  const ageSec = last ? Math.max(0, Math.floor((Date.now() - last.storedAt) / 1000)) : null;
  if (last && !force && !refreshOnly && ageSec <= UPSTREAM_TTL) {
    return { servers: parseVpnGateCsv(last.body), cached: true, stale: false, storedAt: last.storedAt, ageSec };
  }
  if (last && !refreshOnly) {
    // Stale-while-revalidate: never make the page wait for a slow upstream when
    // a validated last-good list exists, including on explicit refresh.
    if (ctx && ctx.waitUntil && !(opts && opts.simulateTimeout)) {
      ctx.waitUntil(getServers(ctx, { refreshOnly: true, background: true, env }).catch(() => {}));
    }
    return { servers: parseVpnGateCsv(last.body), cached: true, stale: true, storedAt: last.storedAt, ageSec };
  }
  try {
    const { text, parsed } = await fetchUpstreamCsv(!!(opts && opts.simulateTimeout), !!(opts && opts.background));
    const storedAt = Date.now();
    await writeLastGood('raw', text, storedAt, env, ctx, !last);
    return { servers: parsed, cached: false, stale: false, storedAt, ageSec: 0 };
  } catch (err) {
    if (last) {
      return { servers: parseVpnGateCsv(last.body), cached: true, stale: true, storedAt: last.storedAt, ageSec };
    }
    throw new Error((err && err.message ? err.message : String(err)) + '且无可用缓存');
  }
}

async function buildServersApiPayload(ctx, env, opts) {
  const got = await getServers(ctx, {
    force: !!(opts && opts.force),
    refreshOnly: !!(opts && opts.refreshOnly),
    simulateTimeout: !!(opts && opts.simulateTimeout),
    background: !!(opts && opts.background),
    env,
  });
  const servers = got.servers;
  // 附带 IP 纯净度/风险画像(一次批量 + 长缓存; 质量源故障时自动降级为 null, 不影响列表)
  try { await enrichQuality(servers, ctx, !!(opts && opts.background)); } catch (e) {}
  const out = servers.map((s) => {
    const o = Object.assign({}, s);
    o.quality = s._q || null;
    delete o._q;
    return o;
  });
  const storedAt = got.storedAt || Date.now();
  const body = JSON.stringify({
    error: false,
    updatedAt: new Date(storedAt).toISOString(),
    cached: got.cached,
    stale: !!got.stale,
    cacheAgeSec: got.ageSec || 0,
    count: out.length,
    servers: out,
  });
  return {
    body,
    storedAt,
    stale: !!got.stale,
    count: out.length,
    qualityCount: out.filter((s) => s.quality && Number.isFinite(s.quality.clean)).length,
  };
}

function markPayloadStale(body, ageSec) {
  return body
    .replace('"stale":false', '"stale":true')
    .replace(/"cacheAgeSec":\d+/, '"cacheAgeSec":' + Math.max(0, ageSec || 0));
}

function serversApiResponse(body, cacheState, ageSec, stale, source) {
  return new Response(body, {
    status: 200,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'access-control-allow-origin': '*',
      'cache-control': 'no-store',
      'x-vpngate-cache': cacheState,
      'x-vpngate-cache-age': String(Math.max(0, ageSec || 0)),
      'x-vpngate-stale': stale ? '1' : '0',
      'x-vpngate-cache-source': source || 'origin',
    },
  });
}

async function refreshServersApi(ctx, env) {
  const fresh = await buildServersApiPayload(ctx, env, { refreshOnly: true, background: true });
  // Do not let an upstream/quality failure replace a good payload with stale or
  // quality-less data. A brand-new payload must have nodes and usable purity data.
  if (!fresh.stale && fresh.count >= 10 && fresh.qualityCount >= Math.ceil(fresh.count / 2)) {
    await writeLastGood('api', fresh.body, fresh.storedAt, env, ctx, true);
  }
  return fresh;
}

async function handleServersApi(request, ctx, env) {
  const u = new URL(request.url);
  const force = u.searchParams.get('refresh') === '1';
  const simulateTimeout = request.headers.get('x-vpngate-test') === 'upstream-timeout';
  const last = await readLastGood('api', env);
  if (last) {
    const ageSec = Math.max(0, Math.floor((Date.now() - last.storedAt) / 1000));
    const fresh = ageSec <= API_FRESH_TTL && !force && !simulateTimeout;
    if (!fresh && !simulateTimeout && ctx && ctx.waitUntil) {
      ctx.waitUntil(refreshServersApi(ctx, env).catch(() => {}));
    }
    const stale = !fresh;
    return serversApiResponse(
      stale ? markPayloadStale(last.body, ageSec) : last.body.replace(/"cacheAgeSec":\d+/, '"cacheAgeSec":' + ageSec),
      simulateTimeout ? 'stale-simulated-timeout' : (fresh ? 'hit' : (force ? 'stale-refresh' : 'stale')),
      ageSec,
      stale,
      last.source,
    );
  }
  // Cold colo + cold KV: build once with official HTTPS/HTTP race + retry, then
  // await the global KV seed before responding so the next colo is not cold.
  const fresh = await buildServersApiPayload(ctx, env, { force, simulateTimeout });
  if (fresh.count < 10) throw new Error('vpngate.net 返回节点过少且无可用缓存');
  await writeLastGood('api', fresh.body, fresh.storedAt, env, ctx, true);
  return serversApiResponse(fresh.body, 'miss-seeded', 0, false);
}

// ------------------------------------------------------------
// IP 纯净度 / 风险(欺诈)画像
//   主源 ip-api.com 批量接口(免 key): proxy/hosting/mobile/isp/asn/type
//   risk 0-100 越高越"脏", clean=100-risk 即纯净度; grade: clean/mid/risk
//   Scamalytics 有 Cloudflare 反爬, 云端无法稳定自动抓取,
//   故用业界通用的代理/机房/ASN 多信号合成可解释的风险(欺诈)分, 并长缓存
// ------------------------------------------------------------
const QUALITY_TTL_MS = 6 * 3600 * 1000; // IP 风险属性变化慢, 缓存 6 小时
const qualityMem = new Map();           // isolate 级内存缓存 ip -> {t, q}
const HOSTING_KEYWORDS = /(vpn|proxy|softether|hosting|datacenter|data.?center|cloud|vps|colocation|m247|digitalocean|ovh|hetzner|choopa|vultr|linode|amazon|aws|google|microsoft|azure|oracle|alibaba|tencent|quadranet|reliablesite|psychz|netcup|contabo|leaseweb|nforce|server|servers?)/i;

function assessQuality(r) {
  if (!r) return null;
  const proxy = r.proxy === true;
  const hosting = r.hosting === true;
  const mobile = r.mobile === true;
  const kind = String(r.type || '').toLowerCase();
  const orgText = [r.isp, r.org, r.as, r.asname, r.type].filter(Boolean).join(' ');
  let risk = 0;
  if (proxy) risk += 45;                 // 已知匿名代理/VPN 出口 —— 风险主因
  if (hosting) risk += 25;               // 机房/数据中心
  if (kind === 'business') risk += 6;
  if (HOSTING_KEYWORDS.test(orgText)) risk += 15; // ASN/ISP 命中托管或 VPN 关键词
  if (mobile) risk = Math.max(0, risk - 20);      // 蜂窝网络更接近住宅, 减分
  // 运营商住宅带宽(isp)且未被标代理/机房, 天然低风险, 封顶 10
  if (kind === 'isp' && !proxy && !hosting) risk = Math.min(risk, 10);
  risk = Math.max(0, Math.min(100, risk));
  const clean = 100 - risk;
  let grade = 'clean';
  if (clean < 50) grade = 'risk';
  else if (clean < 80) grade = 'mid';
  return { proxy, hosting, mobile, kind: kind || 'unknown', isp: r.isp || r.org || r.as || '', risk, clean, grade };
}

async function batchIpaQuality(ips) {
  // ip-api 批量接口一次最多 100 个; 免费版仅 http(Worker 可发起 http 子请求), 15 次/分
  const out = new Map();
  for (let i = 0; i < ips.length; i += 100) {
    const chunk = ips.slice(i, i + 100);
    try {
      const resp = await fetch('http://ip-api.com/batch?fields=query,countryCode,isp,org,as,asname,type,mobile,proxy,hosting', {
        method: 'POST',
        headers: { 'content-type': 'application/json', 'User-Agent': 'VPNGateSub/2.1' },
        body: JSON.stringify(chunk.map((ip) => ({ query: ip }))),
        signal: AbortSignal.timeout(5000),
      });
      if (!resp.ok) continue;
      const rows = await resp.json();
      for (const r of rows) if (r && r.query) out.set(r.query, assessQuality(r));
    } catch (e) { /* 单批失败忽略, 该批质量降级为 null */ }
  }
  return out;
}

async function enrichQuality(servers, ctx) {
  const now = Date.now();
  const need = [];
  for (const s of servers) {
    const c = qualityMem.get(s.ip);
    if (!c || now - c.t > QUALITY_TTL_MS) need.push(s.ip);
  }
  if (need.length) {
    const got = await batchIpaQuality([...new Set(need)]);
    for (const ip of need) qualityMem.set(ip, { t: now, q: got.get(ip) || null });
  }
  for (const s of servers) s._q = (qualityMem.get(s.ip) || {}).q || null;
  try { await loadScamCache(); await enrichScam(servers, ctx); } catch (e) {}
  return servers;
}

// ------------------------------------------------------------
// Scamalytics 欺诈分(2026-09-10 实测 Worker 直连可达,无403):
//   仅对 ip-api 预筛后的头部候选做增量抓取,单请求子请求预算内(免费版50,留余量),
//   isolate 内存 + 边缘缓存 24h;score>=75 一票否决,50-74 重罚,25-49 中罚
// ------------------------------------------------------------
const SCAM_TTL_MS = 24 * 3600 * 1000;
const SCAM_FETCH_BATCH = 7;   // 并发
const SCAM_MAX_NEW = 28;      // 单次请求最多新抓的 IP 数
const scamMem = new Map();    // ip -> {t, score|null}

async function fetchScamScore(ip) {
  try {
    const r = await fetch('https://scamalytics.com/ip/' + ip, {
      headers: { 'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36' },
      signal: AbortSignal.timeout(3000),
    });
    if (!r.ok) return null;
    const t = await r.text();
    const m = t.match(/Fraud Score[^0-9]{0,40}([0-9]{1,3})/);
    const v = m ? parseInt(m[1], 10) : null;
    return v === null || isNaN(v) ? null : Math.min(100, v);
  } catch (e) { return null; }
}

// 出口欺诈分查询(官方 watchdog 格式 score=<n>):仅机器 token,
// 复用 fetchScamScore + scamMem/边缘 24h 缓存;查不到 score=unknown,
// 调用方不得因 unknown 判脏轮换。
async function handleScamApi(url, ctx) {
  const ip = (url.searchParams.get('ip') || '').trim();
  const parts = ip.split('.');
  const valid = parts.length === 4 && parts.every((x) => /^\d{1,3}$/.test(x) && Number(x) <= 255 && String(Number(x)) === x.replace(/^0+(?=\d)/, ''));
  const reply = (v) => new Response('score=' + v + '\n', {
    headers: { 'content-type': 'text/plain; charset=utf-8', 'cache-control': 'no-store' },
  });
  if (!valid) return reply('unknown');
  await loadScamCache();
  const now = Date.now();
  const c = scamMem.get(ip);
  if (c && now - c.t < SCAM_TTL_MS) return reply(c.score === null || c.score === undefined ? 'unknown' : c.score);
  const score = await fetchScamScore(ip);
  scamMem.set(ip, score === null ? { t: now - SCAM_TTL_MS / 2, score: null } : { t: now, score });
  if (ctx && typeof caches !== 'undefined' && caches.default) {
    const dump = {};
    for (const [k, v] of scamMem) dump[k] = v;
    ctx.waitUntil(caches.default.put(
      new Request('https://vpngate-cache.internal/scam?v=1'),
      new Response(JSON.stringify(dump), { headers: { 'cache-control': 'public, max-age=86400' } })
    ));
  }
  return reply(score === null ? 'unknown' : score);
}

async function enrichScam(servers, ctx) {
  const now = Date.now();
  const cands = servers
    .filter((s) => s._q && s._q.risk < 90)
    .sort((a, b) => a._q.risk - b._q.risk)
    .slice(0, 30);
  const need = [];
  for (const s of cands) {
    const c = scamMem.get(s.ip);
    if (!c || now - c.t > SCAM_TTL_MS) need.push(s.ip);
  }
  const budget = need.slice(0, SCAM_MAX_NEW);
  const scamDeadline = Date.now() + 7000;
  for (let i = 0; i < budget.length; i += SCAM_FETCH_BATCH) {
    if (Date.now() > scamDeadline) break; // 质量源慢时先返回已有画像，避免页面 Failed to fetch
    const chunk = budget.slice(i, i + SCAM_FETCH_BATCH);
    const rs = await Promise.all(chunk.map((ip) => fetchScamScore(ip)));
    for (let j = 0; j < chunk.length; j++) {
      if (rs[j] !== null) scamMem.set(chunk[j], { t: now, score: rs[j] });
      else scamMem.set(chunk[j], { t: now - SCAM_TTL_MS / 2, score: null }); // 失败半期后重试
    }
  }
  for (const s of servers) {
    const c = scamMem.get(s.ip);
    if (!c || c.score === null || c.score === undefined || !s._q) continue;
    const scam = c.score;
    s._q.scam = scam;
    let risk = s._q.risk;
    if (scam >= 75) risk = Math.max(risk, 90);
    else if (scam >= 50) risk = Math.max(risk, 65);
    else if (scam >= 25) risk = Math.max(risk, 45);
    s._q.risk = Math.max(0, Math.min(100, risk));
    s._q.clean = 100 - s._q.risk;
    s._q.grade = s._q.clean < 50 ? 'risk' : s._q.clean < 80 ? 'mid' : 'clean';
  }
  if (ctx && typeof caches !== 'undefined' && caches.default && budget.length) {
    try {
      const dump = {};
      for (const [ip, c] of scamMem) dump[ip] = c;
      ctx.waitUntil(caches.default.put(
        new Request('https://vpngate-cache.internal/scam?v=1'),
        new Response(JSON.stringify(dump), { headers: { 'cache-control': 'public, max-age=86400' } })
      ));
    } catch (e) {}
  }
}

async function loadScamCache() {
  if (typeof caches === 'undefined' || !caches.default) return;
  try {
    const hit = await caches.default.match(new Request('https://vpngate-cache.internal/scam?v=1'));
    if (hit) {
      const dump = await hit.json();
      const now = Date.now();
      for (const ip of Object.keys(dump)) {
        const c = dump[ip];
        if (c && c.t && now - c.t < SCAM_TTL_MS && !scamMem.has(ip)) scamMem.set(ip, c);
      }
    }
  } catch (e) {}
}
const qRisk = (s) => (s && s._q ? s._q.risk : 999); // 无质量数据的排最后
const qGradeCN = (g) => (g === 'clean' ? '干净' : g === 'mid' ? '中等' : '高风险');

// ------------------------------------------------------------
// 自动优选订阅
// ------------------------------------------------------------
async function handleSubscription(url, ctx, env) {
  const q = url.searchParams;
  const mode = (q.get('mode') || '').trim().toLowerCase();
  if (mode === 'merged' || q.get('merge') === '1') return await handleMergedSubscription(q, ctx, false, env);
  if (mode === 'self') return await handleMergedSubscription(q, ctx, true, env);
  const opts = {
    n: clampInt(q.get('n'), 1, 30, 8),
    cc: (q.get('cc') || '').trim().toUpperCase(),
    proto: (q.get('proto') || 'tcp').trim().toLowerCase(), // 默认 tcp，更稳；udp / any
    sort: (q.get('sort') || 'score').trim().toLowerCase(),
    minSpeed: clampInt(q.get('min'), 0, 100000, 3) * 1e6, // 默认 ≥3Mbps
    group: q.get('name') || 'VPNGate',
    clean: q.get('clean') === '1',                        // 纯净模式: 只留非代理/非机房低风险 IP
    maxRisk: (() => { const v = clampInt(q.get('maxrisk'), 0, 100, -1); return v; })(),
  };
  const { servers, cached } = await getServers(ctx, { force: q.get('refresh') === '1', env });
  await enrichQuality(servers, ctx);
  const picked = pickBest(servers, opts);
  if (!picked.length) {
    return new Response('# 当前没有符合条件的 VPNGate 节点，请稍后重试或放宽参数（如 ?proto=any&min=0，纯净模式无节点时去掉 clean=1）', {
      status: 502,
      headers: yamlHeaders(0),
    });
  }
  const yaml = buildMihomoSubscription(picked, opts);
  const qualityDesc = opts.clean
    ? `纯净模式=开(仅非代理/非机房/clean≥50${opts.maxRisk >= 0 ? ' 且 risk≤' + opts.maxRisk : ''})`
    : (opts.maxRisk >= 0 ? `风险上限=risk≤${opts.maxRisk}` : '纯净模式=关(速度优先,标注风险)');
  const headerNote =
    `# VPNGate 实时优选订阅（Cloudflare Worker 生成）\n` +
    `# 生成时间(UTC): ${new Date().toISOString()}  上游缓存: ${cached ? '命中' : '最新拉取'}\n` +
    `# 筛选: 国家=${opts.cc || '全球'} 协议=${opts.proto} 数量=${opts.n} 排序=${opts.sort} 最低=${opts.minSpeed / 1e6}Mbps  ${qualityDesc}\n` +
    `# 纯净度=100-风险分(代理/机房/ASN多信号合成); 想要更干净的出口加 clean=1\n` +
    `# 入选 ${picked.length} 个节点；客户端(Mihomo/ClashMeta内核)会在其中自动测速选最快\n\n`;
  return new Response(headerNote + yaml, { status: 200, headers: yamlHeaders(120) });
}

function yamlHeaders(ttl) {
  return {
    'content-type': 'text/yaml; charset=utf-8',
    'cache-control': 'public, max-age=' + ttl,
    'profile-update-interval': '12',
    'content-disposition': "attachment; filename*=utf-8''vpngate.yaml",
    'access-control-allow-origin': '*',
  };
}

// 综合优选：质量过滤 -> 过滤 -> 解析校验 -> 排序 -> IP 去重 -> 取前 N
function pickBest(servers, opts) {
  const ok = [];
  for (const s of servers) {
    if (opts.cc && (s.countryShort || '').toUpperCase() !== opts.cc) continue;
    if (s.speed && s.speed < opts.minSpeed) continue;
    // 纯净度/风险过滤
    const q = s._q;
    if (opts.clean) {
      // 纯净模式: 质量数据缺失时保守跳过; 必须非代理、非机房、clean≥50
      if (!q || q.proxy || q.hosting || q.clean < 50) continue;
    }
    if (opts.maxRisk >= 0) {
      if (!q || q.risk > opts.maxRisk) continue;
    }
    let parsed;
    try {
      parsed = parseOvpnConfig(b64Utf8(s.configDataBase64));
    } catch (e) {
      continue;
    }
    if (!parsed.ca) continue; // mihomo openvpn 必须有 CA
    const proto = parsed.proto || 'udp';
    if (opts.proto !== 'any' && proto !== opts.proto) continue;
    s._p = parsed;
    ok.push(s);
  }
  const pingV = (x) => (x.ping && x.ping > 0 ? x.ping : 99999);
  ok.sort((a, b) => {
    // 纯净优先: 风险升序, 同分再比综合分/延迟/速度
    if (opts.sort === 'clean') {
      return qRisk(a) - qRisk(b) || b.score - a.score || pingV(a) - pingV(b) || b.speed - a.speed;
    }
    if (opts.sort === 'speed') return b.speed - a.speed || qRisk(a) - qRisk(b) || pingV(a) - pingV(b) || b.score - a.score;
    if (opts.sort === 'ping') return pingV(a) - pingV(b) || qRisk(a) - qRisk(b) || b.score - a.score;
    // 默认 score 综合分; 同档时风险更低者优先
    return b.score - a.score || qRisk(a) - qRisk(b) || pingV(a) - pingV(b) || b.speed - a.speed;
  });
  const seen = new Set();
  const out = [];
  for (const s of ok) {
    if (seen.has(s.ip)) continue;
    seen.add(s.ip);
    out.push(s);
    if (out.length >= opts.n) break;
  }
  return out;
}

// ------------------------------------------------------------
// 合并订阅: 1 个自建日本承载落地(VLESS) + 非 JP 每个国家各 1 个 L1 宽松优选
// ------------------------------------------------------------
async function handleMergedSubscription(q, ctx, selfOnly, env) {
  const opts = {
    proto: (q.get('proto') || 'tcp').trim().toLowerCase(), // 其他国家优先协议, 默认 tcp; any=不限
    minSpeed: clampInt(q.get('min'), 0, 100000, OTHER_MIN_SPEED) * 1e6,
    maxPing: clampInt(q.get('maxping'), 0, 100000, OTHER_MAX_PING),
    group: q.get('name') || 'VPNGate',
  };
  let others = [], cached = false, ccList = '';
  if (!selfOnly) {
    // merged: 日本自建 + 非 JP 每国 L1 优选
    const got = await getServers(ctx, { force: q.get('refresh') === '1', env });
    cached = got.cached;
    await enrichQuality(got.servers, ctx);
    others = pickPerCountry(got.servers, opts);
    if (!others.length) {
      return new Response('# 当前没有符合条件的非日本 VPNGate 节点，请稍后重试，或放宽参数（如 ?proto=any&min=0&maxping=500）', {
        status: 502,
        headers: yamlHeaders(0),
      });
    }
    ccList = others.map((s) => s._cc).join(',');
  }
  // selfOnly: 仅日本自建 VLESS, 不依赖 vpngate 上游, 最稳、兼容性最好
  const yaml = buildMergedSubscription(SELF_JP_NODE, others, opts);
  const headerNote = selfOnly
    ? `# VPNGate 日本自建承载落地订阅（Cloudflare Worker 生成）\n` +
      `# 生成时间(UTC): ${new Date().toISOString()}\n` +
      `# 仅含 1 个自建 VLESS-Reality 节点(出口=VPS 本机承载 IP), 不依赖公共节点池, 用于最稳接入/客户端导入自检\n\n`
    : `# VPNGate 全球合并优选订阅（Cloudflare Worker 生成）\n` +
      `# 生成时间(UTC): ${new Date().toISOString()}  上游缓存: ${cached ? '命中' : '最新拉取'}\n` +
      `# 结构: 日本=1 个自建 VLESS 承载落地(VPS 本机 IP 出口); 其余 ${others.length} 国各 1 个 L1 宽松优选\n` +
      `# L1 宽松口径: 允许机房/已知代理、画像缺失不剔除, 仅剔除有画像且 clean<${L1_MIN_CLEAN} 的极脏节点; 国内按 综合分→延迟→速度→风险 择优, 优先 ${opts.proto === 'any' ? '任意' : opts.proto} 协议(无则回退)\n` +
      `# 其他国家(${others.length}): ${ccList}\n` +
      `# 客户端在 VPNGate-Auto 组内自动测速选最快; 也可在选择组手动固定「日本自建」或某个国家\n\n`;
  return new Response(headerNote + yaml, { status: 200, headers: yamlHeaders(selfOnly ? 300 : 120) });
}

// 非 JP 每国择优(L1): 硬门槛(速度/延迟/配置完整/极脏) -> 全局择优排序 -> 每国取 1(优先指定协议) -> 国家排序截断
function pickPerCountry(servers, opts) {
  const pingV = (x) => (x.ping && x.ping > 0 ? x.ping : 99999);
  const riskV = (x) => (x._q ? x._q.risk : 50); // 无画像按中性风险, 不因其缺失而被歧视
  const ok = [];
  for (const s of servers) {
    const cc = (s.countryShort || '').toUpperCase();
    if (!cc || cc === 'JP') continue;                 // 日本走自建节点, 不取公共池
    if (s.speed && s.speed < opts.minSpeed) continue; // 速度门槛
    if (s.ping && s.ping > 0 && s.ping > opts.maxPing) continue; // 延迟门槛
    let parsed;
    try { parsed = parseOvpnConfig(b64Utf8(s.configDataBase64)); } catch (e) { continue; }
    if (!parsed.ca) continue;                         // mihomo openvpn 必须有 CA
    const q = s._q;
    if (q && q.clean < L1_MIN_CLEAN) continue;        // L1: 仅踢极脏; 无画像/机房/代理均保留
    s._p = parsed;
    s._cc = cc;
    ok.push(s);
  }
  // 全局择优: 综合分↓ -> 延迟↑ -> 速度↓ -> 风险↑(同档更干净者优先)
  ok.sort((a, b) => b.score - a.score || pingV(a) - pingV(b) || b.speed - a.speed || riskV(a) - riskV(b));
  const preferred = new Map(); // cc -> 协议匹配的最优
  const fallback = new Map();  // cc -> 任意协议兜底
  const seenIp = new Set();
  for (const s of ok) {
    if (seenIp.has(s.ip)) continue;
    const cc = s._cc;
    const proto = s._p.proto || 'udp';
    if (!fallback.has(cc)) { fallback.set(cc, s); seenIp.add(s.ip); }
    if ((opts.proto === 'any' || proto === opts.proto) && !preferred.has(cc)) preferred.set(cc, s);
  }
  const chosen = [];
  for (const [cc, fb] of fallback) chosen.push(preferred.get(cc) || fb);
  // 国家之间排序: 选中节点综合分↓ -> 速度↓ -> 延迟↑
  chosen.sort((a, b) => b.score - a.score || b.speed - a.speed || pingV(a) - pingV(b));
  return chosen.slice(0, PER_COUNTRY_MAX);
}

// 自建日本承载落地节点的 Mihomo VLESS-Reality 段
function selfVlessYaml(n) {
  const L = [];
  L.push(`  - name: ${yq(n.name)}`);
  L.push(`    type: vless`);
  L.push(`    server: ${scrubHost(n.server)}`);
  L.push(`    port: ${scrubNum(n.port, 443)}`);
  L.push(`    uuid: ${scrub(n.uuid, 64)}`);
  L.push(`    network: ${scrub(n.network || 'tcp', 8)}`);
  L.push(`    tls: true`);
  L.push(`    udp: true`);
  L.push(`    flow: ${scrub(n.flow, 40)}`);
  L.push(`    servername: ${scrub(n.sni, 80)}`);
  L.push(`    reality-opts:`);
  L.push(`      public-key: ${scrub(n.pbk, 64)}`);
  L.push(`      short-id: ${scrub(n.sid, 32)}`);
  L.push(`    client-fingerprint: ${scrub(n.fp || 'chrome', 16)}`);
  return L.join('\n');
}

// 合并订阅完整 Mihomo 配置: proxies=[自建日本 VLESS, ...每国 OpenVPN], Auto 自动测速 + 手动选择组
function buildMergedSubscription(self, others, opts) {
  const g = scrub(opts.group || 'VPNGate', 40) || 'VPNGate';
  const auto = 'VPNGate-Auto';
  const proxies = [selfVlessYaml(self), ...others.map(proxyYaml)].join('\n');
  const allNames = [self.name, ...others.map(nodeName)];
  const nameList = allNames.map(yq).join(', ');
  return [
    'mixed-port: 7890',
    'allow-lan: false',
    'bind-address: "*"',
    'mode: rule',
    'log-level: info',
    'ipv6: false',
    'unified-delay: true',
    'tcp-concurrent: true',
    'find-process-mode: off',
    'proxies:',
    proxies,
    'proxy-groups:',
    `  - name: ${yq(auto)}`,
    '    type: url-test',
    '    url: http://www.gstatic.com/generate_204',
    '    interval: 300',
    '    tolerance: 120',
    `    proxies: [${nameList}]`,
    `  - name: ${yq(g)}`,
    '    type: select',
    `    proxies: [${yq(auto)}, ${nameList}, "DIRECT"]`,
    'rules:',
    '  - GEOIP,LAN,DIRECT,no-resolve',
    '  - GEOIP,CN,DIRECT',
    `  - MATCH,${g}`,
    '',
  ].join('\n');
}

// ------------------------------------------------------------
// Mihomo(Clash Meta) 完整订阅生成，type: openvpn
// ------------------------------------------------------------
function nodeName(s, i) {
  return `VG-${s.countryShort || 'UN'}-${s.ip}`;
}
function yq(str) {
  return '"' + String(str == null ? '' : str).replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';
}
// 清洗来自第三方(VPNGate/ip-api/用户参数)的自由文本：去控制字符(含换行)、折叠空白、限长，防止 YAML 断行注入
function scrub(v, n = 80) {
  return String(v == null ? '' : v).replace(/[\x00-]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, n);
}
// 仅保留主机名/IP 合法字符
function scrubHost(v) {
  return String(v == null ? '' : v).replace(/[^A-Za-z0-9._:\-]/g, '').slice(0, 253);
}
// 仅保留数字（端口/数值类指令），非法时回退默认值
function scrubNum(v, d) {
  const m = String(v == null ? '' : v).match(/\d+/);
  return m ? m[0] : d;
}
function block(value, indent) {
  const pad = ' '.repeat(indent);
  return String(value).replace(/\r\n/g, '\n').split('\n').map((l) => pad + l).join('\n');
}
function proxyYaml(s) {
  const p = s._p;
  const L = [];
  const q = s._q;
  const qNote = q
    ? ` 纯净度${q.clean}/风险${q.risk}(${qGradeCN(q.grade)}${q.proxy ? ',代理' : ''}${q.hosting ? ',机房' : ''}${q.mobile ? ',移动' : ''}; ${scrub(q.isp, 60)})`
    : ' 纯净度未知';
  L.push(`  - name: ${yq(nodeName(s))}`);
  L.push(`    type: openvpn`);
  L.push(`    server: ${scrubHost(p.remoteHost || s.ip)}`);
  L.push(`    port: ${scrubNum(p.remotePort, 1194)}`);
  L.push(`    proto: ${p.proto === 'tcp' ? 'tcp' : 'udp'}`);
  L.push(`    udp: true`);
  L.push(`    # score=${s.score} ping=${s.ping}ms speed=${(s.speed / 1e6).toFixed(1)}Mbps uptime_min=${Math.round(s.uptime / 60000)} country=${s.countryShort};${qNote}`);
  if (p.cipher) L.push(`    cipher: ${scrub(p.cipher, 40)}`);
  if (p.auth) L.push(`    auth: ${scrub(p.auth, 20)}`);
  if (p.ca) {
    L.push(`    ca: |`);
    L.push(block(p.ca, 6));
  }
  if (p.cert) {
    L.push(`    cert: |`);
    L.push(block(p.cert, 6));
  }
  if (p.key) {
    L.push(`    key: |`);
    L.push(block(p.key, 6));
  }
  if (p.tlsCrypt) {
    L.push(`    tls-crypt: |`);
    L.push(block(p.tlsCrypt, 6));
  } else if (p.tlsAuth) {
    L.push(`    tls-crypt: |`);
    L.push(block(p.tlsAuth, 6));
  }
  if (p.compLzo) L.push(`    comp-lzo: ${/^(yes|no|adaptive)$/i.test(p.compLzo) ? scrub(p.compLzo,10) : 'yes'}`);
  if (p.mtu) L.push(`    mtu: ${scrubNum(p.mtu, 1500)}`);
  if (p.ping) L.push(`    ping: ${scrubNum(p.ping, 10)}`);
  if (p.pingRestart) L.push(`    ping-restart: ${scrubNum(p.pingRestart, 60)}`);
  return L.join('\n');
}
function buildMihomoSubscription(list, opts) {
  const names = list.map(nodeName);
  const auto = 'VPNGate-Auto';
  const g = scrub(opts.group || 'VPNGate', 40) || 'VPNGate';
  const sel = yq(g);
  const proxies = list.map(proxyYaml).join('\n');
  const nameList = names.map(yq).join(', ');
  return [
    'mixed-port: 7890',
    'allow-lan: false',
    'bind-address: "*"',
    'mode: rule',
    'log-level: info',
    'ipv6: false',
    'unified-delay: true',
    'tcp-concurrent: true',
    'find-process-mode: off',
    'proxies:',
    proxies,
    'proxy-groups:',
    `  - name: ${yq(auto)}`,
    '    type: url-test',
    '    url: http://www.gstatic.com/generate_204',
    '    interval: 300',
    '    tolerance: 120',
    `    proxies: [${nameList}]`,
    `  - name: ${sel}`,
    '    type: select',
    `    proxies: [${yq(auto)}, ${nameList}, "DIRECT"]`,
    'rules:',
    '  - GEOIP,LAN,DIRECT,no-resolve',
    '  - GEOIP,CN,DIRECT',
    `  - MATCH,${g}`,
    '',
  ].join('\n');
}

// ------------------------------------------------------------
// OpenVPN 配置解析（移植自原项目 page.html，Worker 端可用）
// ------------------------------------------------------------
function parseOvpnConfig(raw) {
  const lines = raw.split(/\r\n|\r|\n/);
  const r = {
    remoteHost: null, remotePort: null, proto: null,
    cipher: null, auth: null, compLzo: null, dev: null,
    ca: null, cert: null, key: null, tlsCrypt: null, tlsAuth: null,
    keyDirection: null, authUserPass: false, mtu: null, ping: null, pingRestart: null,
  };
  let block = null;
  let blockLines = [];
  const tagMap = {
    '<ca>': 'ca', '</ca>': 'ca',
    '<cert>': 'cert', '</cert>': 'cert',
    '<key>': 'key', '</key>': 'key',
    '<tls-crypt>': 'tlsCrypt', '</tls-crypt>': 'tlsCrypt',
    '<tls-auth>': 'tlsAuth', '</tls-auth>': 'tlsAuth',
  };
  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    if (Object.prototype.hasOwnProperty.call(tagMap, trimmed)) {
      const close = trimmed.indexOf('</') === 0;
      const k = tagMap[trimmed];
      if (!close) { block = k; blockLines = []; }
      else { r[k] = blockLines.join('\n').trim(); block = null; }
      continue;
    }
    if (block) { blockLines.push(rawLine.replace(/\r$/, '')); continue; }
    if (!trimmed || trimmed.charAt(0) === '#' || trimmed.charAt(0) === ';') continue;
    const si = trimmed.indexOf(' ');
    const dir = (si === -1 ? trimmed : trimmed.slice(0, si)).toLowerCase();
    const args = si === -1 ? '' : trimmed.slice(si + 1).trim();
    switch (dir) {
      case 'remote': {
        const p = args.split(/\s+/);
        r.remoteHost = p[0];
        if (p[1]) r.remotePort = p[1];
        break;
      }
      case 'proto':
        if (args.toLowerCase().indexOf('tcp') === 0) r.proto = 'tcp';
        else if (args.toLowerCase().indexOf('udp') === 0) r.proto = 'udp';
        break;
      case 'port':
        if (!r.remotePort) r.remotePort = args.trim();
        break;
      case 'cipher': r.cipher = args.trim(); break;
      case 'data-ciphers': if (!r.cipher) r.cipher = args.split(':')[0].trim(); break;
      case 'auth': r.auth = args.trim(); break;
      case 'comp-lzo': r.compLzo = args.trim() || 'yes'; break;
      case 'dev':
      case 'dev-type':
        if (args.toLowerCase().indexOf('tun') === 0) r.dev = 'tun';
        else if (args.toLowerCase().indexOf('tap') === 0) r.dev = 'tap';
        break;
      case 'key-direction': r.keyDirection = args.trim(); break;
      case 'auth-user-pass': r.authUserPass = true; break;
      case 'tun-mtu':
      case 'link-mtu': if (!r.mtu) r.mtu = args.trim(); break;
      case 'ping': r.ping = args.trim(); break;
      case 'ping-restart': r.pingRestart = args.trim(); break;
      case 'keepalive': {
        const p = args.split(/\s+/);
        if (p[0]) r.ping = p[0];
        if (p[1]) r.pingRestart = p[1];
        break;
      }
      default: break;
    }
  }
  return r;
}

// ------------------------------------------------------------
// VPNGate CSV 解析（沿用原项目稳健策略：前13固定 + 末尾base64）
// ------------------------------------------------------------
function parseVpnGateCsv(text) {
  const out = [];
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.charAt(0) === '*' || line.charAt(0) === '#') continue;
    const parts = rawLine.split(',');
    if (parts.length < 15) continue;
    const num = (x) => Number(x) || 0;
    out.push({
      hostName: parts[0],
      ip: parts[1],
      score: num(parts[2]),
      ping: num(parts[3]),
      speed: num(parts[4]),
      countryLong: parts[5],
      countryShort: parts[6],
      numSessions: num(parts[7]),
      uptime: num(parts[8]),
      totalUsers: num(parts[9]),
      totalTraffic: num(parts[10]),
      logType: parts[11],
      operator: parts[12],
      message: parts.slice(13, parts.length - 1).join(','),
      configDataBase64: parts[parts.length - 1].trim(),
    });
  }
  return out;
}

// base64 -> UTF-8 字符串（Worker 运行时）
function b64Utf8(b64) {
  const clean = String(b64).replace(/\s+/g, '');
  const bin = atob(clean);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder('utf-8').decode(bytes);
}
function clampInt(v, lo, hi, dft) {
  const n = parseInt(v, 10);
  if (isNaN(n)) return dft;
  return Math.max(lo, Math.min(hi, n));
}
function jsonResponse(obj, status, ttl) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'access-control-allow-origin': '*',
      'cache-control': ttl ? 'public, max-age=' + ttl : 'no-store',
    },
  });
}