"""電腦端設定頁、手機設定頁、手機網頁版的 HTML。
設計 token：奶油底、咖啡棕主色、焦糖點綴、正黑體、圓角 14 的卡片、帶圓點的狀態膠囊。
不載外部字型或 CDN；圖示都是內嵌 SVG。
"""
import html
import json

import qrcode

# 乾淨版 iPhone 範本捷徑連結（已驗證不含個人網址與金鑰，會自動在手機設定頁顯示一鍵安裝按鈕）
SHORTCUT_PULL_URL = "https://www.icloud.com/shortcuts/b16bd4d6868f41a083b4151a730e6b48"   # ① 先安裝：電腦送回 先安裝
SHORTCUT_MAIN_URL = "https://www.icloud.com/shortcuts/20a79932e239460ea190fef7e5082408"   # ② 再安裝：洛伊剪貼簿 Palahonpo.com

# ---------- QR ----------

def qr_svg(data: str) -> str:
    qr = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(data)
    qr.make(fit=True)
    m = qr.get_matrix()
    n = len(m)
    q = 4  # 安靜區
    d = []
    for y, row in enumerate(m):
        x = 0
        while x < n:
            if row[x]:
                start = x
                while x < n and row[x]:
                    x += 1
                d.append(f"M{start + q} {y + q}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    size = n + 2 * q
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
            f'shape-rendering="crispEdges" role="img" aria-label="手機設定 QR code">'
            f'<rect width="{size}" height="{size}" fill="#fff"/>'
            f'<path fill="#3B2113" d="{"".join(d)}"/></svg>')


# ---------- 共用樣式 ----------

ICON_MARK = """<svg class="mark" viewBox="0 0 40 40" aria-hidden="true">
<rect width="40" height="40" rx="11" fill="#8F4A24"/>
<rect x="8" y="10" width="11" height="19" rx="2.6" fill="none" stroke="#FFFDF9" stroke-width="2.2"/>
<path d="M12.5 26h2" stroke="#FFFDF9" stroke-width="2" stroke-linecap="round"/>
<path d="M22 19.5h8.5m-3-3.2 3.2 3.2-3.2 3.2" fill="none" stroke="#F4E4CA" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M23 27.5h9" stroke="#C48352" stroke-width="2.2" stroke-linecap="round"/>
</svg>"""

ICON_COPY = ('<svg viewBox="0 0 20 20" aria-hidden="true"><rect x="6.5" y="6.5" width="10" height="10" rx="2.2" '
             'fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M13.5 4.5v-.3A1.7 1.7 0 0 0 11.8 2.5H5.2'
             'A1.7 1.7 0 0 0 3.5 4.2v6.6a1.7 1.7 0 0 0 1.7 1.7h.3" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>')
ICON_CHECK = ('<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m4.5 10.5 3.5 3.5 7.5-8" fill="none" '
              'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')

BASE_CSS = """
:root{
  --bg:#FBF6EF; --card:#FFFDF9; --hero:#F4E4CA; --muted-bg:#F5ECE2; --input:#FAF4EC;
  --border:#E6D6C4; --border-strong:#D4BCA3;
  --primary:#8F4A24; --primary-hover:#7A3C1A; --primary-press:#622E12; --caramel:#C48352; --pill:#EFE2D2;
  --ink:#3B2113; --ink-2:#6B4C3B; --ink-3:#806250;
  --ok:#2D6E4E; --ok-bg:#E8F5EE; --warn:#A65B0A; --warn-bg:#FEF3DC; --bad:#B91C1C; --bad-bg:#FDECEC;
  --r-card:14px; --r-btn:11px; --r-pill:8px;
  --ease:cubic-bezier(.2,.8,.2,1);
  --font:"Microsoft JhengHei UI","Microsoft JhengHei","PingFang TC","Noto Sans TC",system-ui,sans-serif;
  --mono:"Cascadia Mono",Consolas,ui-monospace,"SF Mono",Menlo,monospace;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 var(--font);
  -webkit-font-smoothing:antialiased}
h1,h2,h3{margin:0;line-height:1.3;color:var(--ink)}
h1{font-size:22px;font-weight:700;letter-spacing:.01em}
h2{font-size:17px;font-weight:700}
p{margin:0}
.mark{width:40px;height:40px;flex:none;display:block}
.card{background:var(--card);border:1px solid var(--border);border-radius:var(--r-card);
  padding:20px 20px 22px;box-shadow:0 3px 16px rgba(110,68,36,.06)}
.card > h2{margin-bottom:12px}
.sub{color:var(--ink-2)}
.small{font-size:14px;color:var(--ink-3)}
.mono{font-family:var(--mono);font-size:15px;word-break:break-all}
.pill{display:inline-flex;align-items:center;gap:7px;padding:4px 11px;border-radius:var(--r-pill);
  font-size:14px;font-weight:700;background:var(--pill);color:var(--ink-2);white-space:nowrap}
.pill::before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor;flex:none}
.pill.ok{background:var(--ok-bg);color:var(--ok)}
.pill.warn{background:var(--warn-bg);color:var(--warn)}
.pill.bad{background:var(--bad-bg);color:var(--bad)}
.btn{appearance:none;font:inherit;font-size:15px;font-weight:700;display:inline-flex;align-items:center;
  justify-content:center;gap:7px;min-height:44px;padding:9px 18px;border-radius:var(--r-btn);cursor:pointer;
  border:1px solid transparent;text-decoration:none;
  transition:transform 150ms var(--ease),background-color 150ms var(--ease),border-color 150ms var(--ease),color 150ms var(--ease)}
.btn svg{width:18px;height:18px;flex:none}
.btn-primary{background:var(--primary);color:#FFFDF9;box-shadow:0 3px 10px rgba(94,45,19,.22)}
.btn-secondary{background:var(--muted-bg);color:var(--ink);border-color:var(--border-strong)}
.btn-danger{background:var(--bad);color:#fff}
.btn:active{transform:translateY(1px) scale(.985);transition-duration:90ms}
.btn-primary:active{background:var(--primary-press)}
.btn-secondary:active{background:#DFCCB7}
.btn[disabled]{opacity:.52;cursor:default;transform:none}
@media (hover:hover) and (pointer:fine){
  .btn-primary:hover{background:var(--primary-hover);transform:translateY(-1px)}
  .btn-secondary:hover{background:#EADBC9;border-color:var(--caramel);transform:translateY(-1px)}
  .btn-danger:hover{background:#9B1717;transform:translateY(-1px)}
  .btn:active{transform:translateY(1px) scale(.985)}
}
.btn:focus-visible,a:focus-visible{outline:2.5px solid var(--primary);outline-offset:3px}
.btn.done{background:var(--ok-bg);color:var(--ok);border-color:#BFDCCB;box-shadow:none}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""

# ---------- 電腦端設定頁 ----------

PC_CSS = """
[hidden]{display:none!important}
.page{max-width:1020px;margin:0 auto;padding:24px 24px 44px}
header{display:flex;align-items:center;gap:14px;margin-bottom:20px;flex-wrap:wrap}
header .titles{flex:1;min-width:240px}
header .sub{font-size:15px}
.brand-tag{font-size:13px;font-weight:700;color:var(--primary);margin-top:2px}
.brand-tag a{color:inherit;text-decoration:none;border-bottom:1px dashed var(--caramel)}
.brand-tag a:hover{color:var(--primary-hover)}
.stack-main{display:grid;gap:18px}
.grid{display:grid;grid-template-columns:minmax(0,1.08fr) minmax(0,1fr);gap:18px;align-items:start}
.col{display:grid;gap:18px}
.mode-intro{font-size:14.5px;color:var(--ink-2);margin:-4px 0 14px}
.modes{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.mcard{appearance:none;text-align:left;font:inherit;color:var(--ink);background:var(--input);
  border:2px solid var(--border);border-radius:13px;padding:14px 15px;cursor:pointer;display:grid;
  align-content:start;gap:6px;transition:border-color 150ms var(--ease),background-color 150ms var(--ease),transform 150ms var(--ease)}
.mcard:hover{border-color:var(--caramel);transform:translateY(-1px)}
.mcard.active{background:#FFF9F0;border-color:var(--primary);box-shadow:0 4px 14px rgba(143,74,36,.12)}
.mcard[disabled]{opacity:.6;cursor:wait;transform:none}
.mcard .mhead{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.mcard .mtitle{font-size:16px;font-weight:700;color:var(--ink)}
.mcard .mbadge{font-size:12px;font-weight:700;padding:2px 8px;border-radius:6px;background:var(--pill);color:var(--primary)}
.mcard.active .mbadge{background:var(--primary);color:#FFFDF9}
.mcard .mwho{font-size:13.5px;font-weight:700;color:var(--ink-2)}
.mcard .mdesc{font-size:13.5px;color:var(--ink-3);line-height:1.5}
.mode-panel{margin-top:14px;padding:14px 16px;border-radius:12px;background:var(--muted-bg);border:1px solid var(--border);
  display:grid;gap:10px;font-size:14.5px}
.mode-panel .row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.mode-panel input,.mode-panel select{font:inherit;font-size:15px;padding:9px 12px;border-radius:10px;
  border:1px solid var(--border-strong);background:#fff;color:var(--ink);min-height:44px;flex:1;min-width:220px}
.mode-panel input:focus,.mode-panel select:focus{outline:2px solid var(--primary);border-color:var(--primary)}
.mode-msg{font-size:14.5px;font-weight:600;color:var(--ink-2);line-height:1.5}
.mode-msg.ok{color:var(--ok)}
.mode-msg.bad{color:var(--bad)}
.mode-msg a{color:var(--primary);word-break:break-all}
.qr-wrap{display:grid;grid-template-columns:auto minmax(0,1fr);gap:20px;align-items:start}
.qr{position:relative;width:212px;height:212px;border-radius:12px;border:1px solid var(--border);
  background:#fff;padding:6px;overflow:hidden}
.qr svg{display:block;width:100%;height:100%}
.qr .veil{position:absolute;inset:0;display:none;place-items:center;text-align:center;padding:16px;
  background:rgba(255,253,249,.95);font-weight:700;font-size:14.5px;line-height:1.5;color:var(--ink-2)}
.qr.expired .veil{display:grid}
.qr.loading svg{opacity:.25}
.countdown{font-variant-numeric:tabular-nums}
.steps{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.steps li{display:grid;grid-template-columns:28px minmax(0,1fr);gap:10px;align-items:start;font-size:15px;color:var(--ink-2)}
.steps .n{width:28px;height:28px;border-radius:50%;display:grid;place-items:center;font-size:14px;font-weight:700;
  background:var(--pill);color:var(--ink-2);transition:background-color 200ms var(--ease),color 200ms var(--ease)}
.steps .n svg{width:16px;height:16px;display:none}
.steps li.done{color:var(--ink)}
.steps li.done .n{background:var(--ok);color:#fff}
.steps li.done .n span{display:none}
.steps li.done .n svg{display:block}
.qr-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:16px}
.mode-tip{margin-top:14px;padding:11px 13px;border-radius:10px;background:var(--input);border:1px solid var(--border);
  font-size:14px;color:var(--ink-2);line-height:1.55}
dl{margin:0;display:grid;grid-template-columns:auto minmax(0,1fr);gap:9px 16px;font-size:15px}
dt{color:var(--ink-3)}
dd{margin:0;color:var(--ink);font-weight:600;min-width:0}
.toggles{margin-top:16px;padding-top:14px;border-top:1px solid var(--border);display:grid;gap:10px}
.tog{display:flex;align-items:center;gap:10px;font-size:15px;color:var(--ink);cursor:pointer;user-select:none}
.tog input{width:18px;height:18px;accent-color:var(--primary);cursor:pointer;flex:none}
.confirm{display:none;margin-top:14px;padding:14px;border-radius:12px;background:var(--bad-bg);color:#7F1414;font-size:15px}
.confirm.show{display:block}
.confirm .row{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
.note{margin-top:12px;font-size:15px;color:var(--ok);font-weight:600;min-height:0}
.offline{display:none;margin-bottom:18px;padding:12px 16px;border-radius:12px;background:var(--bad-bg);color:#7F1414;font-weight:600}
.offline.show{display:block}
.trust-foot{text-align:center;font-size:13.5px;color:var(--ink-3);margin-top:22px;line-height:1.7;
  padding:14px 16px;border-radius:14px;background:var(--surface);border:1px solid var(--border)}
.trust-foot a{color:var(--primary);text-decoration:none;border-bottom:1px dashed var(--caramel);font-weight:700}
.trust-foot .anti-sell{display:block;margin-top:6px;color:var(--bad);font-weight:700;font-size:13px}
.brand-badge{display:inline-flex;align-items:center;gap:6px;margin-left:6px;padding:2px 9px;border-radius:999px;
  font-size:12px;font-weight:700;color:var(--primary);background:var(--pill)}
@media (max-width:860px){.grid,.modes{grid-template-columns:1fr}}
@media (max-width:520px){.page{padding:18px 14px 32px}.qr-wrap{grid-template-columns:1fr}.qr{margin:0 auto}}
"""

PC_HTML = """<!doctype html>
<html lang="zh-Hant-TW"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><meta name="theme-color" content="#FBF6EF">
<title>洛伊手機剪貼簿同步・啪啦本舖 Palahonpo.com</title>
<style>__BASE____PC__</style></head>
<body><div class="page">
<header>
  __MARK__
  <div class="titles"><h1>洛伊手機剪貼簿同步</h1>
    <p class="sub">手機複製文字或圖片按一下就進電腦剪貼簿，電腦複製的也能拿回手機，方向由電腦自動判斷。</p>
    <p class="brand-tag">啪啦本舖洛伊製作 · <a href="https://palahonpo.com/clip/" target="_blank" rel="noopener">Palahonpo.com/clip</a><span class="brand-badge">免費工具・嚴禁轉賣</span></p></div>
  <span id="tunnel" class="pill" role="status" aria-live="polite">正在檢查連線…</span>
</header>
<div id="offline" class="offline" role="alert">同步程式目前沒在執行。請點兩下桌面圖示（或程式資料夾裡的 clip-bridge.exe / start.bat）重新啟動。</div>

<div class="stack-main">
  <section class="card" aria-labelledby="h-mode">
    <h2 id="h-mode">第一步：選擇連線方式（哪一種最好用？）</h2>
    <p class="mode-intro">不知道怎麼選的話，直接用第一個「免費臨時連線」就好，什麼都不用設定，掃條碼就能傳！</p>
    <div class="modes" role="radiogroup" aria-label="連線方式">
      <button type="button" class="mcard" data-mode="quick" aria-pressed="false">
        <div class="mhead"><span class="mtitle">免費臨時連線</span><span class="mbadge">新手推薦・免設定</span></div>
        <div class="mwho">最適合：純新手、Android、不想設定的人</div>
        <div class="mdesc">不用買網址、不用辦帳號，家裡跟出門用 4G/5G 都能傳。重開電腦後會換新條碼，手機重掃一下就好。</div>
      </button>
      <button type="button" class="mcard" data-mode="lan" aria-pressed="false">
        <div class="mhead"><span class="mtitle">家裡同 Wi-Fi</span><span class="mbadge">免費固定・iPhone 推薦</span></div>
        <div class="mwho">最適合：沒買網址、想綁 iPhone 側邊鍵的人</div>
        <div class="mdesc">免費而且重開電腦網址不會換，設好一次 iPhone 捷徑就能一直按。手機跟電腦要連同一個 Wi-Fi。</div>
      </button>
      <button type="button" class="mcard" data-mode="custom" aria-pressed="false">
        <div class="mhead"><span class="mtitle">綁定自己的網址</span><span class="mbadge">進階最完美</span></div>
        <div class="mwho">最適合：自己有買網址放在 Cloudflare 的人</div>
        <div class="mdesc">網址永久固定、永遠不用重掃，出門用行動網路也能按 iPhone 側邊鍵一鍵同步，所有功能滿血全通！</div>
      </button>
    </div>

    <div id="panel-lan" class="mode-panel" hidden>
      <div><b>同 Wi-Fi 位址選擇</b>（如果連不上，換另一個位址試試；第一次切換若跳出 Windows 防火牆請按「允許存取」）</div>
      <div class="row">
        <select id="lan-select" aria-label="區網位址"></select>
        <button id="lan-apply" class="btn btn-secondary" type="button">套用這個位址</button>
      </div>
    </div>

    <div id="panel-custom" class="mode-panel" hidden>
      <div><b>一鍵綁定自己的網址</b>（網域需要先放在 Cloudflare，按下後會自動開瀏覽器讓你登入，不用開指令視窗）</div>
      <div class="row">
        <input id="custom-host" type="text" placeholder="例如：clip.example.com" autocomplete="off">
        <button id="custom-go" class="btn btn-primary" type="button">一鍵設定並綁定</button>
      </div>
      <div id="custom-msg" class="mode-msg" role="status" aria-live="polite"></div>
    </div>
    <div id="mode-err" class="mode-msg bad" role="alert" style="margin-top:8px" hidden></div>
  </section>

  <div class="grid">
    <section class="card" aria-labelledby="h-pair">
      <h2 id="h-pair">第二步：用手機相機掃這個條碼</h2>
      <div class="qr-wrap">
        <div id="qr" class="qr loading"><div class="veil"><span>正在準備連線…<br>幾秒後條碼會自動出現</span></div></div>
        <ol class="steps" aria-label="設定進度">
          <li id="s1"><span class="n"><span>1</span>__CHECK__</span><span>用手機相機掃左邊的條碼，打開手機設定頁<span id="s1-test" class="small" hidden><br>手機測試文字已送到</span></span></li>
          <li id="s2"><span class="n"><span>2</span>__CHECK__</span><span>點「改用網頁版」（最簡單），或照步驟裝好 iPhone 捷徑</span></li>
          <li id="s3"><span class="n"><span>3</span>__CHECK__</span><span>在手機複製文字或圖片按一下同步，這裡就會打勾！</span></li>
        </ol>
      </div>
      <div class="qr-actions">
        <button id="repair" class="btn btn-secondary" type="button">重新產生條碼</button>
        <span class="small"><span id="countdown" class="countdown">—</span></span>
      </div>
      <div id="auth-err" class="mode-msg bad" role="alert" style="margin-top:10px" hidden></div>
      <div id="mode-tip" class="mode-tip">正在準備免費臨時連線（約 5～10 秒），條碼出現後直接用手機相機掃描即可。</div>
    </section>

    <div class="col">
      <section class="card" aria-labelledby="h-status">
        <h2 id="h-status">同步狀態與快捷開關</h2>
        <dl>
          <dt>目前同步網址</dt><dd class="mono" id="host">__INITHOST__</dd>
          <dt>手機 → 電腦</dt><dd id="last">還沒有</dd>
          <dt>電腦 → 手機</dt><dd id="lastpull">還沒有</dd>
          <dt>一鍵同步</dt><dd id="auto">—</dd>
          <dt>這次開機</dt><dd id="count">0 次</dd>
        </dl>
        <div class="toggles" aria-label="快捷開關">
          <label class="tog"><input id="t-autostart" type="checkbox"><span>開機自動啟動（默默縮在右下角，免每次手動開）</span></label>
          <label class="tog"><input id="t-notify" type="checkbox"><span>傳送成功時在右下角跳通知</span></label>
          <label class="tog"><input id="t-pull" type="checkbox"><span>允許把電腦剪貼簿傳到手機</span></label>
          <label class="tog"><input id="t-album" type="checkbox"><span>電腦圖片直接存進手機相簿（iPhone 捷徑用）</span></label>
        </div>
      </section>

      <section class="card" aria-labelledby="h-key">
        <h2 id="h-key">金鑰安全管理</h2>
        <p class="sub" style="font-size:15px">金鑰只存在你的手機和這台電腦。手機遺失或擔心別人拿到舊連結時按這裡更換，舊的會立刻失效。</p>
        <div style="margin-top:14px"><button id="rotate" class="btn btn-secondary" type="button">更換金鑰</button></div>
        <div id="confirm" class="confirm" role="alertdialog" aria-labelledby="c-text">
          <p id="c-text">換了之後，手機上的捷徑或網頁版要重新掃條碼、換上新金鑰才能用。確定要換？</p>
          <div class="row">
            <button id="rotate-yes" class="btn btn-danger" type="button">確定更換</button>
            <button id="rotate-no" class="btn btn-secondary" type="button">先不要</button>
          </div>
        </div>
        <p id="note" class="note" role="status" aria-live="polite"></p>
      </section>
    </div>
  </div>
</div>

<p class="trust-foot">
  啪啦本舖洛伊製作 · 官方唯一網站：<a href="https://palahonpo.com/clip/" target="_blank" rel="noopener">Palahonpo.com/clip</a><br>
  剪貼簿內容只在你的手機與這台電腦之間傳送，不經過開發者伺服器、也不寫進紀錄檔。關掉這個網頁程式還會在右下角運作，再點桌面圖示就能叫回來。
  <span class="anti-sell">本工具為完全免費開源軟體，嚴禁商業販售、打包轉賣或冒名收費！若你是花錢買來的代表遇到盜賣商，請立即要求退款並認明官網 palahonpo.com。</span>
</p>
</div>
<script>
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = id => document.getElementById(id);
  let expiresAt = 0, pairedBase = '', switching = false;

  const MODE_TIPS = {
    quick: '免費臨時連線：免買網址、免註冊，4G/5G 跟 Wi-Fi 都能連，用手機網頁版最順手。重開電腦後會換新條碼，手機重掃一下就好。',
    lan: '家裡同 Wi-Fi 模式：網址固定不會換，最適合綁定 iPhone 動作按鈕／背面輕點捷徑！電腦和手機需連同一個 Wi-Fi；若電腦跳出防火牆詢問請按「允許存取」。',
    custom: '自有網域模式：網址永久不變、4G/5G 與 Wi-Fi 全通，網頁版跟 iPhone 捷徑都能直接用！'
  };

  async function postJson(path, body) {
    const r = await fetch(base + path, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body || {})
    });
    const j = await r.json().catch(() => ({}));
    return {ok: r.ok, status: r.status, data: j};
  }

  function showVeil(msg) {
    $('qr').classList.add('expired');
    $('qr').classList.remove('loading');
    $('qr').querySelector('.veil span').innerHTML = msg;
    expiresAt = 0;
    $('countdown').textContent = '—';
  }

  async function pair() {
    $('qr').classList.add('loading'); $('qr').classList.remove('expired');
    try {
      const r = await fetch(base + 'pair', {method: 'POST'});
      const j = await r.json();
      if (!r.ok) {
        showVeil((j.error || '連線還沒就緒').replace(/</g, '&lt;'));
        return;
      }
      $('qr').querySelector('svg')?.remove();
      $('qr').insertAdjacentHTML('afterbegin', j.svg);
      expiresAt = Date.now() + j.seconds * 1000;
      ['s1','s2','s3'].forEach(id => $(id).classList.remove('done'));
      $('auth-err').hidden = true;
    } catch (e) { setOffline(true); }
    $('qr').classList.remove('loading');
    tick();
  }

  function tick() {
    if (!expiresAt) return;
    const left = Math.max(0, Math.round((expiresAt - Date.now()) / 1000));
    if (left === 0) { showVeil('條碼已失效<br>按下方按鈕重新產生'); return; }
    const m = Math.floor(left / 60), s = String(left % 60).padStart(2, '0');
    $('countdown').textContent = m + ':' + s + ' 後失效';
  }

  function setOffline(on) {
    $('offline').classList.toggle('show', on);
    if (on) { $('tunnel').className = 'pill bad'; $('tunnel').textContent = '程式沒在執行'; }
  }

  const fmt = t => new Date(t * 1000).toLocaleTimeString('zh-TW', {hour12: false});
  let lastCandKey = '';

  function syncLanSelect(cands, curHost) {
    const key = JSON.stringify(cands) + '|' + curHost;
    if (key === lastCandKey) return;
    lastCandKey = key;
    const sel = $('lan-select');
    sel.replaceChildren();
    if (!cands || !cands.length) {
      const opt = document.createElement('option');
      opt.value = ''; opt.textContent = '偵測不到 Wi-Fi／區網位址，請確認電腦已連上網路';
      sel.appendChild(opt);
      return;
    }
    for (const c of cands) {
      const opt = document.createElement('option');
      opt.value = c.host; opt.textContent = c.label;
      if (c.host === curHost) opt.selected = true;
      sel.appendChild(opt);
    }
  }

  async function poll() {
    let s;
    try { s = await (await fetch(base + 'status', {cache: 'no-store'})).json(); }
    catch (e) { setOffline(true); return; }
    setOffline(false);

    const mode = s.connection_mode || 'quick';
    document.querySelectorAll('.mcard').forEach(btn => {
      const active = btn.dataset.mode === mode;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
      btn.disabled = switching;
    });
    $('panel-lan').hidden = mode !== 'lan';
    $('panel-custom').hidden = mode !== 'custom';
    $('mode-tip').textContent = MODE_TIPS[mode] || '';
    if (mode === 'lan') syncLanSelect(s.lan_candidates || [], s.lan_host || '');
    if (mode === 'custom' && s.hostname && !$('custom-host').value && document.activeElement !== $('custom-host')) {
      $('custom-host').value = s.hostname;
    }

    const cs = s.custom_setup || {};
    $('custom-go').disabled = !!cs.running;
    const cm = $('custom-msg');
    if (cs.error) {
      cm.className = 'mode-msg bad'; cm.textContent = cs.error;
    } else if (cs.running || cs.step) {
      cm.className = cs.running ? 'mode-msg' : 'mode-msg ok';
      cm.replaceChildren(document.createTextNode(cs.step || '處理中…'));
      if (cs.auth_url) {
        cm.appendChild(document.createElement('br'));
        const a = document.createElement('a');
        a.href = cs.auth_url; a.target = '_blank'; a.rel = 'noopener';
        a.textContent = '瀏覽器沒自動彈出？點這裡開啟 Cloudflare 登入頁';
        cm.appendChild(a);
      }
    } else {
      cm.textContent = '';
    }

    const t = s.tunnel || {};
    const pill = $('tunnel');
    if (t.state === 'up') { pill.className = 'pill ok'; pill.textContent = '已連線，手機可以掃條碼'; }
    else if (t.state === 'lan') { pill.className = 'pill ok'; pill.textContent = '同 Wi-Fi 模式已就緒'; }
    else if (t.state === 'connecting') { pill.className = 'pill warn'; pill.textContent = '正在建立連線（約 5～10 秒）…'; }
    else if (t.state === 'downloading') { pill.className = 'pill warn'; pill.textContent = '正在自動下載連線元件…'; }
    else if (t.state === 'unrouted') { pill.className = 'pill warn'; pill.textContent = '網址還沒生效，請稍候或檢查網域'; }
    else if (t.state === 'unset') { pill.className = 'pill warn'; pill.textContent = '請在上方輸入你的網址並點一鍵設定'; }
    else if (t.state === 'off') { pill.className = 'pill warn'; pill.textContent = '只在本機測試'; }
    else if (t.state === 'no_cf') { pill.className = 'pill bad'; pill.textContent = '缺少連線元件（cloudflared.exe）'; }
    else { pill.className = 'pill bad'; pill.textContent = '連線中斷，正在重試…'; }

    const pub = s.public_base || '';
    $('host').textContent = pub ? (pub + '/sync') : (mode === 'custom' ? '尚未綁定網址' : '正在取得連線網址…');

    if (pub && pub !== pairedBase) {
      pairedBase = pub;
      await pair();
    } else if (!pub) {
      pairedBase = '';
      if (mode === 'custom') showVeil('請在上方輸入你的網址<br>按「一鍵設定並綁定」');
      else if (t.state === 'no_cf') showVeil('找不到 cloudflared.exe<br>或改用「家裡同 Wi-Fi 模式」');
      else showVeil('正在準備免費連線…<br>約 5～10 秒條碼會自動出現');
    }

    $('count').textContent = s.count + ' 次';
    $('last').textContent = s.last_clip ? '上次 ' + fmt(s.last_clip.at) + '・' + (s.last_clip.summary || s.last_clip.chars + ' 字') : '還沒有';
    $('lastpull').textContent = s.last_pull ? '上次 ' + fmt(s.last_pull.at) + '・' + s.last_pull.summary : '還沒有';
    const MODES = {auto: '自動判斷', send: '固定 手機 → 電腦', pull: '固定 電腦 → 手機'};
    const DIRS = {send: '手機 → 電腦', pull: '電腦 → 手機', same: '沒有傳', none: '沒有傳',
                  'pull-album': '電腦 → 手機相簿', 'flip-pull-album': '改方向，電腦 → 手機相簿',
                  'flip-pull': '改方向，電腦 → 手機', 'flip-send': '改方向，手機 → 電腦', 'flip-fail': '沒辦法改方向'};
    $('auto').textContent = (MODES[s.auto_mode] || '自動判斷') +
      (s.last_auto ? '・上次 ' + fmt(s.last_auto.at) + ' ' + (DIRS[s.last_auto.dir] || s.last_auto.dir) : '・還沒按過');

    $('t-autostart').checked = !!s.autostart;
    $('t-notify').checked = !!s.notify;
    $('t-pull').checked = !!s.pull_enabled;
    $('t-album').checked = !!s.image_to_album;

    const synced = !!s.pair_synced;
    $('s1').classList.toggle('done', !!(s.pair_opened || synced));
    $('s2').classList.toggle('done', synced);
    $('s3').classList.toggle('done', synced);
    $('s1-test').hidden = !s.setup_test_ok;

    const ae = s.last_auth_error;
    if (ae && !synced) {
      $('auth-err').textContent = '剛剛收到手機連線但失敗（' + fmt(ae.at) + '・' + ae.reason + '）— 請確認手機兩支捷徑的標頭 key 都貼上最新金鑰，或重掃條碼。';
      $('auth-err').hidden = false;
    } else {
      $('auth-err').hidden = true;
    }
  }

  document.querySelectorAll('.mcard').forEach(btn => {
    btn.addEventListener('click', async () => {
      if (switching) return;
      switching = true;
      $('mode-err').hidden = true;
      const mode = btn.dataset.mode;
      const r = await postJson('mode', {mode});
      switching = false;
      if (!r.ok) { $('mode-err').textContent = r.data.error || '切換失敗'; $('mode-err').hidden = false; }
      else { pairedBase = ''; }
      await poll();
    });
  });

  $('lan-apply').addEventListener('click', async () => {
    $('mode-err').hidden = true;
    const host = $('lan-select').value;
    const r = await postJson('mode', {mode: 'lan', lan_host: host});
    if (!r.ok) { $('mode-err').textContent = r.data.error || '套用失敗'; $('mode-err').hidden = false; }
    else { pairedBase = ''; }
    await poll();
  });

  $('custom-go').addEventListener('click', async () => {
    const h = $('custom-host').value.trim();
    if (!h) { $('custom-msg').className = 'mode-msg bad'; $('custom-msg').textContent = '請先輸入你的網址，例如 clip.example.com'; return; }
    $('custom-go').disabled = true;
    const r = await postJson('setup-custom', {hostname: h});
    if (!r.ok) {
      $('custom-msg').className = 'mode-msg bad';
      $('custom-msg').textContent = r.data.error || '設定失敗';
      $('custom-go').disabled = false;
    }
    await poll();
  });

  $('t-autostart').addEventListener('change', async (e) => { await postJson('autostart', {enabled: e.target.checked}); await poll(); });
  $('t-notify').addEventListener('change', async (e) => { await postJson('toggle', {key: 'notify', value: e.target.checked}); });
  $('t-pull').addEventListener('change', async (e) => { await postJson('toggle', {key: 'pull_enabled', value: e.target.checked}); });
  $('t-album').addEventListener('change', async (e) => { await postJson('toggle', {key: 'image_to_album', value: e.target.checked}); });

  $('repair').addEventListener('click', pair);
  $('rotate').addEventListener('click', () => { $('confirm').classList.add('show'); $('rotate-no').focus(); });
  $('rotate-no').addEventListener('click', () => { $('confirm').classList.remove('show'); $('rotate').focus(); });
  $('rotate-yes').addEventListener('click', async () => {
    $('rotate-yes').disabled = true;
    try {
      await fetch(base + 'rotate', {method: 'POST'});
      $('confirm').classList.remove('show');
      $('note').textContent = '已換成新金鑰。用手機掃新的條碼，把捷徑或網頁版裡的金鑰換掉。';
      await pair();
    } catch (e) { setOffline(true); }
    $('rotate-yes').disabled = false;
  });

  poll();
  setInterval(poll, 2000);
  setInterval(tick, 1000);
})();
</script>
</body></html>"""


def pc_setup(public_base: str = "") -> str:
    init_host = (public_base.rstrip("/") + "/sync") if public_base else "正在取得連線網址…"
    return (PC_HTML.replace("__BASE__", BASE_CSS).replace("__PC__", PC_CSS)
            .replace("__MARK__", ICON_MARK).replace("__CHECK__", ICON_CHECK)
            .replace("__INITHOST__", html.escape(init_host)))


# ---------- 手機設定頁 ----------

PHONE_CSS = """
.page{max-width:560px;margin:0 auto;padding:max(20px,env(safe-area-inset-top)) 16px max(28px,env(safe-area-inset-bottom))}
header{display:flex;gap:12px;align-items:center;margin-bottom:8px}
.lead{color:var(--ink-2);margin:4px 0 18px}
.stack{display:grid;gap:14px}
.vals{display:grid;gap:12px}
.val{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:12px;align-items:center;
  padding:12px 12px 12px 14px;border-radius:12px;background:var(--input);border:1px solid #ECE0D2}
.val .k{font-size:14px;color:var(--ink-3);font-weight:600}
.val .v{font-family:var(--mono);font-size:14.5px;color:var(--ink);overflow-wrap:anywhere;line-height:1.45}
.val .btn{min-width:88px;padding:9px 14px}
ol.how{margin:0;padding:0;list-style:none;counter-reset:s;display:grid;gap:12px}
ol.how li{counter-increment:s;display:grid;grid-template-columns:28px minmax(0,1fr);gap:10px;align-items:start}
ol.how li::before{content:counter(s);width:28px;height:28px;border-radius:50%;display:grid;place-items:center;
  background:var(--primary);color:#FFFDF9;font-size:14px;font-weight:700;margin-top:1px}
ol.how b{color:var(--ink);font-weight:700}
.code{font-family:var(--mono);background:var(--pill);border-radius:6px;padding:1px 6px;font-size:15px;white-space:nowrap}
.opt{color:var(--ink-3)}
.test{display:grid;gap:10px}
.test .btn{width:100%}
.result{font-weight:600}
.test .result:empty{display:none}
.result.ok{color:var(--ok)} .result.bad{color:var(--bad)}
.peek{font-family:var(--mono);font-size:14px;line-height:1.5;color:var(--ink-2);background:var(--input);
  border:1px solid #ECE0D2;border-radius:10px;padding:8px 10px;white-space:pre-wrap;overflow-wrap:anywhere;
  max-height:7.8em;overflow:hidden}
.peek:empty{display:none}
.peek-img{display:block;max-width:100%;max-height:220px;border-radius:10px;border:1px solid var(--border);background:#fff}
.head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px}
.tag{font-size:13px;font-weight:700;color:var(--primary);background:var(--pill);border-radius:var(--r-pill);padding:2px 9px}
.note{font-size:14px;color:var(--ink-3);margin-top:12px}
details.card{padding:0}
details.card > summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:minmax(0,1fr) auto;
  align-items:center;gap:12px;min-height:60px;padding:16px 20px;border-radius:var(--r-card)}
details.card > summary::-webkit-details-marker{display:none}
details.card > summary::after{content:"";width:9px;height:9px;border-right:2px solid var(--ink-3);
  border-bottom:2px solid var(--ink-3);transform:translateY(-3px) rotate(45deg);margin-right:4px;
  transition:transform 180ms var(--ease)}
details.card[open] > summary::after{transform:translateY(2px) rotate(-135deg)}
details.card > summary:focus-visible{outline:2.5px solid var(--primary);outline-offset:3px}
details.card .sum-title{font-size:17px;font-weight:700;color:var(--ink);line-height:1.3}
details.card .sum-note{display:block;font-size:14px;color:var(--ink-3);margin-top:3px}
details.card .inner{padding:0 20px 22px}
.foot{font-size:14px;color:var(--ink-3);margin-top:18px}
"""

PHONE_HTML = """<!doctype html>
<html lang="zh-Hant-TW"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex"><meta name="theme-color" content="#FBF6EF">
<meta name="format-detection" content="telephone=no">
<title>設定手機｜洛伊手機剪貼簿同步 · Palahonpo.com</title>
<style>__BASE____PHONE__
.choice{display:grid;gap:12px}
.choice .opt-row{display:grid;gap:4px;padding:14px;border-radius:12px;background:var(--input);border:1px solid #ECE0D2}
.choice .opt-row b{font-size:16px}
.choice .btn{width:100%;margin-top:8px}
.pbrand{display:block;font-size:12.5px;font-weight:700;color:var(--primary);margin-top:2px}
.pbrand a{color:var(--primary);text-decoration:none;border-bottom:1px dashed var(--caramel)}
.anti-foot{margin-top:10px;padding:10px 12px;border-radius:10px;background:var(--surface);border:1px solid var(--border);
  font-size:12.5px;color:var(--ink-2);line-height:1.6}
.anti-foot a{color:var(--primary);font-weight:700;text-decoration:none;border-bottom:1px dashed var(--caramel)}
.anti-foot b{color:var(--bad)}
.step-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px}
.step-badge{display:inline-flex;align-items:center;padding:3px 10px;border-radius:999px;font-size:12.5px;font-weight:700;
  color:#FFFDF9;background:var(--primary);letter-spacing:.02em;flex:none}
.step-head h2{margin:0;font-size:18px;line-height:1.3}
.step-action{margin:10px 0 14px}
.step-action .btn{width:100%}
.val .where{display:inline-block;margin-bottom:4px;font-size:12.5px;font-weight:700;color:var(--primary);
  background:var(--pill);padding:2px 8px;border-radius:6px}
.hint-box{padding:10px 12px;border-radius:10px;background:#F6ECE0;border:1px solid #E5D4BF;
  font-size:13.5px;color:var(--ink-2);line-height:1.6;margin:10px 0 12px}
.trig{display:grid;gap:12px}
.trig h3{font-size:15px;font-weight:700;color:var(--ink);margin:0 0 4px}
.trig p{margin:0;font-size:14.5px;color:var(--ink-2);line-height:1.6}
.toast{position:fixed;left:50%;bottom:max(18px,env(safe-area-inset-bottom));transform:translate(-50%,16px);
  background:var(--ink);color:#FFFDF9;padding:10px 16px;border-radius:999px;font-size:14px;font-weight:600;
  box-shadow:0 12px 30px rgba(42,27,18,.32);opacity:0;pointer-events:none;z-index:99;max-width:90vw;text-align:center;
  transition:opacity 180ms var(--ease),transform 180ms var(--ease)}
.toast.show{opacity:1;transform:translate(-50%,0)}
</style></head>
<body><div class="page">
<header>__MARK__<div><h1>設定手機</h1><span class="pbrand">啪啦本舖洛伊製作 · <a href="https://palahonpo.com/clip/" target="_blank" rel="noopener">Palahonpo.com</a>（免費禁止轉賣）</span></div></header>
<p class="lead">設好之後按一下就雙向同步：電腦會自動判斷這次是「手機 → 電腦」還是「電腦 → 手機」，傳反了 1 分鐘內再按一次就反轉。</p>
<div class="stack">
  <section class="card" aria-labelledby="h-way">
    <h2 id="h-way">先選一種用法</h2>
    <div class="choice">
      <div class="opt-row"><b>Android，或不想設捷徑：用網頁版 __WEB_BADGE__</b>
        <span class="small">最省事！按下方按鈕會自動存好金鑰，之後打開網頁按一下就同步，下面步驟 1～4 通通不用做。__LAN_WEB_NOTE__</span>
        <button id="web" class="btn btn-primary" type="button">這支手機改用網頁版</button></div>
      <div class="opt-row"><b>iPhone 推薦：安裝「洛伊剪貼簿」捷徑 __SC_BADGE__</b>
        <span class="small">可以綁在動作按鈕、背面輕點或主畫面，按一下就同步，電腦圖片還能直接存進手機相簿。</span>
        <a class="btn btn-secondary" href="#step-1">開始照步驟 1 → 4 設定捷徑 ↓</a></div>
    </div>
  </section>

  <section class="card" id="step-1" aria-labelledby="h-s1">
    <div class="step-head"><span class="step-badge">步驟 1 / 4</span><h2 id="h-s1">安裝並設定「電腦送回 先安裝」</h2></div>
    <p class="small" style="margin:-4px 0 12px">這支捷徑負責幫你把電腦的內容抓回手機，裝好填完兩格放著就好。</p>
    <ol class="how">
      <li><span>點下方按鈕加入第一個捷徑：
        <div class="step-action"><a class="btn btn-primary" href="__PULL_SC_URL__" target="_blank" rel="noopener">加入捷徑 ①「電腦送回 先安裝」</a></div>
      </span></li>
      <li><span>打開 iPhone「<b>捷徑</b>」App，點這張卡片右上角的 <b>⋯</b> 進入編輯，找到第 1 格「<b>取得 URL 的內容</b>」，點開它右邊的箭頭 <b>&gt;</b>。</span></li>
      <li><span>方法（GET）跟標頭左邊的 <span class="code">key</span> <b>已經幫你填好了不用改</b>！只要按下面兩顆「複製」，分別貼到指定位置，再點右上角「<b>完成</b>」：</span></li>
    </ol>
    <div class="vals" style="margin-top:12px">
      <div class="val"><div><span class="where">貼到藍色「URL」空白格</span><div class="k">拿回網址（/clip）</div><div class="v">__CLIPWRAP__</div></div>
        <button class="btn btn-secondary copy" type="button" data-copy="__CLIP__" data-name="拿回網址" data-where="藍色 URL 空白格" aria-label="複製拿回網址">__COPY__<span>複製</span></button></div>
      <div class="val"><div><span class="where">貼到「標頭 → key」右邊的文字格</span><div class="k">專屬金鑰</div><div class="v">__KEYMASK__</div></div>
        <button class="btn btn-primary copy" type="button" data-copy="__KEY__" data-name="金鑰" data-where="標頭 key 右邊的文字格" aria-label="複製金鑰">__COPY__<span>複製</span></button></div>
    </div>
  </section>

  <section class="card" id="step-2" aria-labelledby="h-s2">
    <div class="step-head"><span class="step-badge">步驟 2 / 4</span><h2 id="h-s2">安裝並設定主捷徑「洛伊剪貼簿」</h2></div>
    <p class="small" style="margin:-4px 0 12px">平常要同步就是點這一支！一樣只要填兩格就全部收工。</p>
    <ol class="how">
      <li><span>點下方按鈕加入主捷徑：
        <div class="step-action"><a class="btn btn-primary" href="__MAIN_SC_URL__" target="_blank" rel="noopener">加入捷徑 ②「洛伊剪貼簿 Palahonpo.com」</a></div>
      </span></li>
      <li><span>打開「<b>捷徑</b>」App，點這張卡片右上角的 <b>⋯</b> 進入編輯，找到第 2 格「<b>取得 URL 的內容</b>」（在「取得剪貼板」下面），點開它右邊的箭頭 <b>&gt;</b>。</span></li>
      <li><span>方法（POST）、標頭左邊的 <span class="code">key</span>、要求本文<b>都已經填好了不用改</b>！只要按下面兩顆「複製」，分別貼到指定位置，再點右上角「<b>完成</b>」：</span></li>
    </ol>
    <div class="vals" style="margin-top:12px">
      <div class="val"><div><span class="where">貼到藍色「URL」空白格</span><div class="k">同步網址（/sync）</div><div class="v">__SYNCWRAP__</div></div>
        <button class="btn btn-secondary copy" type="button" data-copy="__SYNC__" data-name="同步網址" data-where="藍色 URL 空白格" aria-label="複製同步網址">__COPY__<span>複製</span></button></div>
      <div class="val"><div><span class="where">貼到「標頭 → key」右邊的文字格</span><div class="k">專屬金鑰（跟步驟 1 同一組）</div><div class="v">__KEYMASK__</div></div>
        <button class="btn btn-primary copy" type="button" data-copy="__KEY__" data-name="金鑰" data-where="標頭 key 右邊的文字格" aria-label="複製金鑰">__COPY__<span>複製</span></button></div>
    </div>
    <div class="hint-box">檢查一下：步驟 1 貼的是結尾 <b>/clip</b> 的網址，步驟 2 貼的是結尾 <b>/sync</b> 的網址，兩邊的金鑰是同一組喔！</div>
  </section>

  <section class="card" id="step-3" aria-labelledby="h-s3">
    <div class="step-head"><span class="step-badge">步驟 3 / 4</span><h2 id="h-s3">把捷徑綁成一鍵觸發（選用）</h2></div>
    <p class="small" style="margin:-4px 0 12px">綁定對象記得選主捷徑「<b>洛伊剪貼簿 Palahonpo.com</b>」：</p>
    <div class="trig">
      <div><h3>有動作按鈕的 iPhone（15 Pro 以上）</h3>
        <p>打開「<b>設定</b>」→「<b>動作按鈕</b>」→ 滑到「<b>捷徑</b>」→ 選「<b>洛伊剪貼簿 Palahonpo.com</b>」。</p></div>
      <div><h3>所有 iPhone 都可用：背面輕點兩下</h3>
        <p>打開「<b>設定</b>」→「<b>輔助使用</b>」→「<b>觸控</b>」→「<b>背面輕點</b>」→「<b>點兩下</b>」→ 滑到底下選「<b>洛伊剪貼簿 Palahonpo.com</b>」。</p></div>
      <div><h3>放進控制中心或主畫面</h3>
        <p>主畫面：在「捷徑」App 長按「<b>洛伊剪貼簿 Palahonpo.com</b>」→「<b>分享</b>」→「<b>加入主畫面</b>」。</p></div>
    </div>
  </section>

  <section class="card test" id="step-4" aria-labelledby="h-s4">
    <div class="step-head"><span class="step-badge">步驟 4 / 4</span><h2 id="h-s4">測試連線＆第一次執行權限</h2></div>
    <ol class="how" style="margin-bottom:6px">
      <li><span>第一次執行捷徑連到 <b>__HOST__</b> 時會跳詢問框：點「<b>永遠允許</b>」。</span></li>
      <li><span>跳出「允許貼上」或「儲存到照片」詢問框時：點「<b>允許</b>」。如果每次都問，到「設定」→「App」→「捷徑」→「從其他 App 貼上」改成「<b>允許</b>」。</span></li>
    </ol>
    <p class="small" style="margin:2px 0 4px">也可以先點下面兩顆按鈕，直接測試這支手機連不連得到電腦：</p>
    <button id="test" class="btn btn-secondary" type="button">測試 手機 → 電腦</button>
    <button id="pull" class="btn btn-secondary" type="button">測試 電腦 → 手機</button>
    <p id="result" class="result" role="status" aria-live="polite"></p>
    <div id="peek" class="peek"></div>
  </section>

  <details class="card">
    <summary>
      <div><span class="sum-title">進階：想自己從零手動建立捷徑？</span>
        <span class="sum-note">已經照上方步驟 1～4 裝好現成捷徑的話，這裡完全不用打開</span></div>
    </summary>
    <div class="inner">
      <div class="vals" style="margin-bottom:16px">
        <div class="val"><div><div class="k">同步網址（POST）</div><div class="v">__SYNCWRAP__</div></div>
          <button class="btn btn-secondary copy" type="button" data-copy="__SYNC__" data-name="同步網址" data-where="POST 的 URL 欄" aria-label="複製同步網址">__COPY__<span>複製</span></button></div>
        <div class="val"><div><div class="k">拿回網址（GET）</div><div class="v">__CLIPWRAP__</div></div>
          <button class="btn btn-secondary copy" type="button" data-copy="__CLIP__" data-name="拿回網址" data-where="GET 的 URL 欄" aria-label="複製拿回網址">__COPY__<span>複製</span></button></div>
        <div class="val"><div><div class="k">標頭名稱（鍵）</div><div class="v">key</div></div>
          <button class="btn btn-secondary copy" type="button" data-copy="key" data-name="標頭名稱" data-where="標頭的鍵欄" aria-label="複製標頭名稱">__COPY__<span>複製</span></button></div>
        <div class="val"><div><div class="k">金鑰（值）</div><div class="v">__KEYMASK__</div></div>
          <button class="btn btn-secondary copy" type="button" data-copy="__KEY__" data-name="金鑰" data-where="標頭 key 右邊的值" aria-label="複製金鑰">__COPY__<span>複製</span></button></div>
      </div>
      <ol class="how">
        <li><span>打開<b>「捷徑」</b>App，點右上角的 <b>＋</b>。</span></li>
        <li><span>搜尋 <span class="code">剪貼</span>，點<b>「取得剪貼板」</b>。</span></li>
        <li><span>搜尋 <span class="code">URL</span>，點<b>「取得 URL 的內容」</b>，點藍色的<b>「URL」</b>貼上同步網址。</span></li>
        <li><span>點動作右邊的 <b>&gt;</b> 展開，把<b>「方法」</b>改成 <b>POST</b>。</span></li>
        <li><span>在<b>「標頭」</b>點<b>「加入新標頭」</b>：鍵填 <span class="code">key</span>，文字貼上金鑰。</span></li>
        <li><span><b>「要求本文」</b>選<b>「檔案」</b>，再點<b>「檔案」</b>那格選<b>「剪貼板」</b>。</span></li>
        <li><span class="opt"><b>（建議）</b>搜尋 <span class="code">通知</span> 加入<b>「顯示通知」</b>，內容維持<b>「URL 的內容」</b>。</span></li>
        <li><span>搜尋 <span class="code">如果</span> 並點<b>「如果」</b>，輸入類型設為<b>「文字」</b>，條件選<b>「包含」</b>，文字輸入 <span class="code">放進手機</span>。</span></li>
        <li><span>加入第二個<b>「取得 URL 的內容」</b>拖到<b>「如果」</b>和<b>「否則」</b>中間，URL 貼拿回網址，標頭加入 <span class="code">key</span> 和金鑰，方法維持 <b>GET</b>。</span></li>
        <li><span>在下面加入內層<b>「如果」</b>，輸入設為第二個「URL 的內容」的<b>「名稱」</b>，條件選<b>「包含」</b>，輸入 <span class="code">album</span>。</span></li>
        <li><span>在內層「如果」和「否則」中間放<b>「儲存到相簿」</b>；在「否則」和「結束如果」中間放<b>「拷貝至剪貼板」</b>。</span></li>
      </ol>
    </div>
  </details>
</div>
<p class="foot">這個頁面 10 分鐘後失效。電腦要開著、右下角的同步程式要在執行，手機才連得到。</p>
<div class="anti-foot">啪啦本舖洛伊製作 · 官網 <a href="https://palahonpo.com/clip/" target="_blank" rel="noopener">Palahonpo.com/clip</a><br>本工具<b>完全免費、嚴禁商業轉賣或收費</b>；花錢買的都是盜賣，請認明官方網站！</div>
</div>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
<script>
(() => {
  const live = document.getElementById('result');
  const peek = document.getElementById('peek');
  const toast = document.getElementById('toast');
  let toastTimer = null;
  const COPY_LABEL = '複製', DONE_LABEL = '已複製';
  const OFFLINE = '連不到電腦：電腦可能關機、睡眠，或同步程式沒開。';
  const say = (cls, text) => { live.className = 'result ' + cls; live.textContent = text; };
  function showToast(msg) {
    toast.textContent = msg;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
  }
  async function copyText(t) {
    try { await navigator.clipboard.writeText(t); return true; }
    catch (e) {
      const ta = document.createElement('textarea');
      ta.value = t; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select(); ta.setSelectionRange(0, t.length);
      let ok = false; try { ok = document.execCommand('copy'); } catch (_) {}
      ta.remove(); return ok;
    }
  }
  document.querySelectorAll('.copy').forEach(btn => {
    btn.addEventListener('click', async () => {
      const ok = await copyText(btn.dataset.copy);
      const label = btn.querySelector('span');
      if (!ok) { label.textContent = '請長按複製'; return; }
      document.querySelectorAll('.copy.done').forEach(b => { b.classList.remove('done'); b.querySelector('span').textContent = COPY_LABEL; });
      btn.classList.add('done'); label.textContent = DONE_LABEL;
      const where = btn.dataset.where ? '，貼到「' + btn.dataset.where + '」' : '';
      showToast('已複製' + btn.dataset.name + where);
    });
  });
  const key = document.querySelector('[data-name="金鑰"]').dataset.copy;

  document.getElementById('web').addEventListener('click', () => {
    try { localStorage.setItem('clip-bridge.key', key); }
    catch (e) { say('bad', '這個瀏覽器不讓網頁存資料（可能開了無痕模式），請換一般模式再掃一次 QR。'); showToast('無痕模式無法存金鑰，請換一般瀏覽器'); return; }
    location.href = '/app';
  });

  document.getElementById('test').addEventListener('click', async (ev) => {
    const b = ev.currentTarget; b.disabled = true; peek.replaceChildren(); say('', '傳送中…');
    try {
      const now = new Date().toLocaleTimeString('zh-TW', {hour12: false});
      const r = await fetch('/clip', {method: 'POST', headers: {'key': key, 'X-Clip-Source': 'setup-test', 'Content-Type': 'text/plain; charset=utf-8'},
        body: '手機剪貼簿同步測試 ' + now});
      const t = await r.text();
      say(r.ok ? 'ok' : 'bad', r.ok ? '手機 → 電腦連得到，去電腦按 Ctrl+V 看看。' : t);
    } catch (e) { say('bad', OFFLINE); }
    b.disabled = false;
  });

  document.getElementById('pull').addEventListener('click', async (ev) => {
    const b = ev.currentTarget; b.disabled = true; peek.replaceChildren(); say('', '讀取中…');
    try {
      const r = await fetch('/clip', {headers: {'key': key, 'X-Clip-Source': 'setup-test'}, cache: 'no-store'});
      if (!r.ok) { say('bad', await r.text()); }
      else if (r.headers.get('X-Clip-Kind') === 'image') {
        const blob = await r.blob();
        const src = await new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.onerror = rej; fr.readAsDataURL(blob); });
        const img = new Image();
        img.className = 'peek-img'; img.alt = '電腦剪貼簿裡的圖片';
        img.onload = () => say('ok', '電腦 → 手機連得到。電腦剪貼簿是一張 ' + img.naturalWidth + '×' + img.naturalHeight + ' 的圖片：');
        img.src = src;
        peek.replaceChildren(img);
        peek.style.cssText = 'background:none;border:0;padding:0;max-height:none';
        say('ok', '電腦 → 手機連得到。電腦剪貼簿是一張圖片：');
      } else {
        const t = await r.text();
        peek.style.cssText = '';
        say('ok', '電腦 → 手機連得到。電腦剪貼簿是 ' + [...t].length + ' 字：');
        peek.textContent = t.length > 400 ? t.slice(0, 400) + '…' : t;
      }
    } catch (e) { say('bad', OFFLINE); }
    b.disabled = false;
  });
})();
</script>
</body></html>"""

EXPIRED_HTML = """<!doctype html>
<html lang="zh-Hant-TW"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex"><meta name="theme-color" content="#FBF6EF">
<title>設定連結已失效</title>
<style>__BASE__
.page{max-width:560px;margin:0 auto;padding:max(24px,env(safe-area-inset-top)) 16px 32px}
header{display:flex;gap:12px;align-items:center;margin-bottom:14px}
ol{margin:12px 0 0;padding-left:1.3em;color:var(--ink-2)} li{margin:4px 0}
</style></head>
<body><div class="page">
<header>__MARK__<h1>這個設定連結已失效</h1></header>
<div class="card">
  <p class="sub">連結只有 10 分鐘有效，或電腦上已經產生了新的 QR。</p>
  <ol><li>在電腦右下角找到剪貼簿同步的圖示，點兩下打開設定頁。</li>
  <li>按「重新產生 QR」，再用手機相機掃一次。</li></ol>
</div>
<p class="foot" style="text-align:center;margin-top:16px;font-size:13px;color:var(--ink-3)">啪啦本舖洛伊製作 · <a href="https://palahonpo.com/clip/" style="color:var(--primary)">Palahonpo.com/clip</a>（免費開源・嚴禁轉賣）</p>
</div></body></html>"""


def _mask(key: str) -> str:
    return key[:4] + "•" * 8 + key[-4:]


def phone_setup(base_url: str, key: str) -> str:
    """base_url 可為 https://網域 或 http://區網位址:port（不含結尾路徑）。"""
    clean_base = base_url.rstrip("/")
    scheme, _, rest = clean_base.partition("://")
    if not rest:
        scheme, host = "https", clean_base
        clean_base = f"https://{host}"
    else:
        host = rest.split("/", 1)[0]
    is_http = scheme.lower() == "http"

    def wrap(path):  # 只在 // 後和路徑前換行，不要把網域切成兩半
        return f"{html.escape(scheme)}://<wbr>{html.escape(host)}<wbr>{html.escape(path)}"

    sc_badge = '<span class="tag">此模式推薦</span>' if is_http else ""
    web_badge = "" if is_http else '<span class="tag">最簡單・30 秒上手</span>'
    lan_web_note = (
        '<br><b>小提醒：</b>同 Wi-Fi 模式使用一般區網連線，手機瀏覽器會限制網頁自動讀剪貼簿，'
        '進網頁版請改用底下的「貼上框」傳送；若想一鍵按網頁同步，在電腦切回「免費臨時連線」即可。'
        if is_http else ""
    )
    return (PHONE_HTML.replace("__BASE__", BASE_CSS).replace("__PHONE__", PHONE_CSS)
            .replace("__SC_BADGE__", sc_badge).replace("__WEB_BADGE__", web_badge)
            .replace("__LAN_WEB_NOTE__", lan_web_note)
            .replace("__PULL_SC_URL__", html.escape(SHORTCUT_PULL_URL, quote=True))
            .replace("__MAIN_SC_URL__", html.escape(SHORTCUT_MAIN_URL, quote=True))
            .replace("__SYNCWRAP__", wrap("/sync")).replace("__CLIPWRAP__", wrap("/clip"))
            .replace("__MARK__", ICON_MARK).replace("__COPY__", ICON_COPY)
            .replace("__SYNC__", html.escape(clean_base + "/sync", quote=True))
            .replace("__CLIP__", html.escape(clean_base + "/clip", quote=True))
            .replace("__HOST__", html.escape(host))
            .replace("__KEYMASK__", html.escape(_mask(key))).replace("__KEY__", html.escape(key, quote=True)))


def phone_expired() -> str:
    return EXPIRED_HTML.replace("__BASE__", BASE_CSS).replace("__MARK__", ICON_MARK)


# ---------- 手機網頁版 ----------

APP_CSS = """
[hidden]{display:none!important}
.page{max-width:520px;margin:0 auto;min-height:100vh;min-height:100dvh;display:flex;flex-direction:column;
  padding:max(16px,env(safe-area-inset-top)) 16px max(20px,env(safe-area-inset-bottom))}
.bar{display:flex;align-items:center;gap:12px;margin-bottom:18px}
.bar h1{flex:1;min-width:0;font-size:20px}
.stack{display:grid;gap:14px}
.sync{appearance:none;width:100%;min-height:148px;border:0;border-radius:20px;cursor:pointer;font:inherit;
  display:grid;place-items:center;align-content:center;gap:6px;padding:22px 18px;color:#FFFDF9;
  background:var(--primary);box-shadow:0 10px 28px rgba(94,45,19,.26);
  transition:transform 150ms var(--ease),background-color 150ms var(--ease),box-shadow 150ms var(--ease)}
.sync svg{width:34px;height:34px}
.sync .t{font-size:22px;font-weight:700;letter-spacing:.02em}
.sync .s{font-size:14px;color:#F4E4CA}
.sync:active{transform:translateY(1px) scale(.985);background:var(--primary-press);box-shadow:0 4px 12px rgba(94,45,19,.22)}
.sync:focus-visible{outline:3px solid var(--caramel);outline-offset:3px}
.sync[aria-busy="true"]{background:var(--primary-hover)}
.sync[aria-busy="true"] svg{animation:spin 1.1s linear infinite}
.sync[disabled]{cursor:default}
@keyframes spin{to{transform:rotate(360deg)}}
@media (hover:hover) and (pointer:fine){.sync:hover{background:var(--primary-hover);transform:translateY(-1px)}}
.dirs{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.dirs .btn{width:100%;min-height:52px}
.out{display:grid;gap:6px}
.out .dir{font-size:21px;font-weight:700;line-height:1.3;color:var(--ink)}
.out.bad .dir{color:var(--bad)}
.out .prev{font-size:16px;color:var(--ink);overflow-wrap:anywhere}
.out .prev:empty{display:none}
.out .notes{font-size:14.5px;color:var(--ink-3);display:grid;gap:2px}
.out img{display:block;max-width:100%;max-height:240px;border-radius:12px;border:1px solid var(--border);background:#fff;margin-top:6px}
.out .btn{margin-top:10px;width:100%}
details.card > summary .sum-title{font-size:16px}
.paste textarea{width:100%;min-height:96px;resize:vertical;font:inherit;font-size:16px;color:var(--ink);
  background:var(--input);border:1px solid var(--border-strong);border-radius:12px;padding:10px 12px}
.paste textarea:focus{outline:2.5px solid var(--primary);outline-offset:1px}
.paste .row{display:flex;gap:10px;align-items:center;margin-top:10px;flex-wrap:wrap}
.paste .got{font-size:14px;color:var(--ink-3)}
.keyrow{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px;margin-top:10px}
.keyrow input{min-width:0;min-height:48px;font:inherit;font-size:16px;color:var(--ink);background:var(--input);
  border:1px solid var(--border-strong);border-radius:var(--r-btn);padding:8px 12px}
.keyrow input:focus{outline:2.5px solid var(--primary);outline-offset:1px}
.keyerr{color:var(--bad);font-size:14px;font-weight:600;margin-top:8px}
.keyerr:empty{display:none}
.foot{margin-top:auto;padding-top:22px;display:grid;gap:10px;font-size:14px;color:var(--ink-3)}
.foot label{display:flex;align-items:center;gap:10px;min-height:44px;color:var(--ink-2);font-weight:600}
.foot input[type=checkbox]{width:20px;height:20px;accent-color:var(--primary)}
.link{appearance:none;border:0;background:none;padding:10px 0;font:inherit;font-size:14px;color:var(--ink-3);
  text-decoration:underline;text-underline-offset:3px;cursor:pointer;justify-self:start;min-height:44px}
.link:focus-visible{outline:2.5px solid var(--primary);outline-offset:3px}
"""

ICON_SYNC = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 7.5h11m0 0-3.5-3.5M18 7.5 14.5 11M17 16.5H6m0 0'
             ' 3.5-3.5M6 16.5 9.5 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
             'stroke-linejoin="round"/></svg>')

WEB_APP_HTML = """<!doctype html>
<html lang="zh-Hant-TW"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex"><meta name="theme-color" content="#FBF6EF">
<meta name="format-detection" content="telephone=no">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="洛伊剪貼簿">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<link rel="manifest" href="/app.webmanifest">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<title>洛伊手機剪貼簿同步 · Palahonpo.com</title>
<style>__BASE____PHONE____APP__
.brand-sub{display:block;font-size:12px;font-weight:700;color:var(--primary)}
.brand-sub a{color:var(--primary);text-decoration:none}
.anti-mini{font-size:12.5px;color:var(--ink-3);line-height:1.6;padding-top:8px;border-top:1px solid var(--border)}
.anti-mini a{color:var(--primary);font-weight:700;text-decoration:none}
</style></head>
<body><div class="page">
<header class="bar">__MARK__<div style="flex:1;min-width:0"><h1>洛伊剪貼簿同步</h1><span class="brand-sub">啪啦本舖洛伊製作 · <a href="https://palahonpo.com/clip/" target="_blank" rel="noopener">Palahonpo.com</a></span></div><span id="net" class="pill" role="status" aria-live="polite">檢查連線</span></header>

<div id="paired" class="stack" hidden>
  <button id="sync" class="sync" type="button" aria-describedby="sync-s">__SYNC__
    <span class="t">同步剪貼簿</span><span id="sync-s" class="s">電腦會判斷這次往哪邊傳</span></button>
  <div class="dirs">
    <button id="send" class="btn btn-secondary" type="button">手機 → 電腦</button>
    <button id="pull" class="btn btn-secondary" type="button">電腦 → 手機</button>
  </div>
  <section id="out" class="card out" aria-live="polite" hidden>
    <p id="out-dir" class="dir"></p>
    <p id="out-prev" class="prev"></p>
    <img id="out-img" alt="電腦剪貼簿裡的圖片" hidden>
    <div id="out-notes" class="notes"></div>
    <button id="place" class="btn btn-primary" type="button" hidden>放進手機剪貼簿</button>
    <button id="save-img" class="btn btn-secondary" type="button" hidden>儲存圖片</button>
  </section>
  <details id="paste" class="card paste">
    <summary><span><span class="sum-title">讀不到剪貼簿時：貼在這裡再送</span>
      <span class="sum-note">長按框框選「貼上」，文字或圖片都可以</span></span></summary>
    <div class="inner">
      <label class="sr" for="paste-in">要送到電腦的內容</label>
      <textarea id="paste-in" placeholder="長按這裡，選「貼上」"></textarea>
      <div class="row"><button id="paste-send" class="btn btn-primary" type="button">送到電腦</button>
        <span id="paste-got" class="got"></span></div>
    </div>
  </details>
</div>

<section id="unpaired" class="card" aria-labelledby="h-pair" hidden>
  <h2 id="h-pair">這支手機還沒配對</h2>
  <ol class="how" style="margin-top:12px">
    <li><span>在電腦右下角圖示的選單打開<b>「手機設定」</b>，用手機相機掃 QR。</span></li>
    <li><span>在手機打開的頁面按<b>「這支手機改用網頁版」</b>。</span></li>
  </ol>
  <p class="small" style="margin-top:16px">已經從設定頁複製了金鑰，也可以貼在這裡：</p>
  <div class="keyrow">
    <label class="sr" for="key-in">金鑰</label>
    <input id="key-in" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="金鑰">
    <button id="key-save" class="btn btn-primary" type="button">儲存</button>
  </div>
  <p id="key-err" class="keyerr" role="alert"></p>
</section>

<footer class="foot">
  <label id="auto-wrap" hidden><input id="auto" type="checkbox">打開這頁就自動同步</label>
  <p>加到主畫面：iPhone 用 Safari 的「分享」→「加入主畫面」；Android 用 Chrome 選單的「加到主畫面」。</p>
  <button id="unpair" class="link" type="button" hidden>解除這支手機的配對</button>
  <p class="anti-mini">啪啦本舖洛伊製作 · <a href="https://palahonpo.com/clip/" target="_blank" rel="noopener">Palahonpo.com/clip</a><br>完全免費開源工具・嚴禁轉賣或冒名收費，花錢買的都是盜賣。</p>
</footer>
</div>
<script>
(() => {
  const KEY = 'clip-bridge.key', AUTO = 'clip-bridge.auto', MARK = '放進手機';
  const PHONE_TO_PC = '手機 → 電腦', PC_TO_PHONE = '電腦 → 手機', NOTHING = '沒有傳';
  const OFFLINE = '連不到電腦：電腦可能關機、睡眠，或同步程式沒開。';
  const $ = id => document.getElementById(id);
  const store = {
    get(k) { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } },
    set(k, v) { try { localStorage.setItem(k, v); return true; } catch (e) { return false; } },
    del(k) { try { localStorage.removeItem(k); } catch (e) {} },
  };
  let key = store.get(KEY);
  let busy = false, pending = null, pasted = null, lastRun = 0, imgUrl = null, imgBlob = null, autoReady = false;

  // ---------- 畫面 ----------
  function showPaired() {
    const ok = !!key;
    $('paired').hidden = !ok; $('unpaired').hidden = ok; $('unpair').hidden = !ok;
    $('auto-wrap').hidden = !(ok && autoReady);
  }
  function render(view) {
    const out = $('out');
    out.hidden = false;
    out.className = 'card out' + (view.tone === 'bad' ? ' bad' : '');
    $('out-dir').textContent = view.dir || '';
    $('out-prev').textContent = view.prev || '';
    $('out-notes').replaceChildren(...(view.notes || []).map(t => { const p = document.createElement('p'); p.textContent = t; return p; }));
    $('place').hidden = true;
    const img = $('out-img');
    if (imgUrl) { URL.revokeObjectURL(imgUrl); imgUrl = null; }
    imgBlob = null; $('save-img').hidden = true;
    img.hidden = true; img.removeAttribute('src');
  }
  function showImage(blob) {
    imgUrl = URL.createObjectURL(blob);
    const img = $('out-img'); img.src = imgUrl; img.hidden = false;
  }
  function addNote(t) {
    const p = document.createElement('p'); p.textContent = t; $('out-notes').append(p);
  }
  // 伺服器回的幾行字：第一行方向、第二行內容預覽、之後是說明
  function fromServer(text, ok) {
    const lines = text.split('\\n').map(s => s.trim()).filter(Boolean);
    if (!ok && lines.length === 1) return {dir: NOTHING, notes: lines, tone: 'bad'};
    return {dir: lines[0] || '', prev: lines[1] || '', notes: lines.slice(2), tone: ok ? 'ok' : 'bad'};
  }
  function setBusy(on, label) {
    busy = on;
    const b = $('sync');
    b.setAttribute('aria-busy', on ? 'true' : 'false');
    ['sync', 'send', 'pull', 'paste-send'].forEach(id => { $(id).disabled = on; });
    $('sync-s').textContent = on ? (label || '處理中…') : '電腦會判斷這次往哪邊傳';
  }
  function buzz() { try { navigator.vibrate && navigator.vibrate(12); } catch (e) {} }

  // ---------- 和電腦連線 ----------
  async function checkNet() {
    const pill = $('net');
    try {
      const r = await fetch('/health', {cache: 'no-store'});
      pill.className = 'pill ' + (r.ok ? 'ok' : 'bad');
      pill.textContent = r.ok ? '電腦在線' : '連不到電腦';
    } catch (e) { pill.className = 'pill bad'; pill.textContent = '連不到電腦'; }
  }
  async function api(path, opts = {}) {
    const headers = Object.assign({}, opts.headers || {}, {key, 'X-Clip-Client': 'web'});
    const r = await fetch(path, Object.assign({}, opts, {headers, cache: 'no-store'}));
    if (r.status === 401) setTimeout(() => $('unpair').focus(), 0);
    return r;
  }

  // ---------- 手機剪貼簿 ----------
  async function readPhone() {
    const cb = navigator.clipboard;
    if (!cb || (!cb.read && !cb.readText)) { const e = new Error('noapi'); e.name = 'NoApi'; throw e; }
    if (cb.read) {
      try {
        const parts = [];
        for (const item of await cb.read()) {
          for (const t of item.types) {
            if (t === 'text/plain' || t === 'text/html' || t.startsWith('image/')) parts.push(await item.getType(t));
          }
        }
        return parts;
      } catch (e) {
        if (e.name === 'NotAllowedError' || e.name === 'SecurityError' || !cb.readText) throw e;
      }
    }
    const t = await cb.readText();
    return t ? [new Blob([t], {type: 'text/plain'})] : [];
  }
  function toBody(blobs) {
    if (!blobs.length) return {method: 'POST', headers: {'Content-Type': 'text/plain; charset=utf-8'}, body: ''};
    const fd = new FormData();
    blobs.forEach((b, i) => {
      const t = (b.type || 'text/plain').split(';')[0];
      const ext = t === 'text/html' ? 'html' : t.startsWith('image/') ? (t.split('/')[1] || 'png') : 'txt';
      const part = t.startsWith('text/') ? new Blob([b], {type: t + ';charset=utf-8'}) : b;
      fd.append('clip' + i, part, 'clip.' + ext);
    });
    return {method: 'POST', body: fd};
  }
  function readFailed(e) {
    const why = e.name === 'NoApi'
      ? '這個瀏覽器不讓網頁讀剪貼簿。'
      : '沒有允許這頁讀剪貼簿：iPhone 要點跳出來的「貼上」，Android 要在網址列左邊的設定允許「剪貼簿」。';
    render({dir: NOTHING, notes: [why, '也可以貼在下面的框框再送。'], tone: 'bad'});
    $('paste').open = true;
  }
  async function toPng(blob) {
    const bmp = await createImageBitmap(blob);
    const c = document.createElement('canvas'); c.width = bmp.width; c.height = bmp.height;
    c.getContext('2d').drawImage(bmp, 0, 0);
    return await new Promise((res, rej) => c.toBlob(b => b ? res(b) : rej(new Error('png')), 'image/png'));
  }
  async function fetchPC() {
    const r = await api('/clip');
    if (!r.ok) return {error: await r.text()};
    if (r.headers.get('X-Clip-Kind') === 'image') {
      let blob = await r.blob();
      if (blob.type !== 'image/png') blob = await toPng(blob);
      return {image: blob};
    }
    return {text: await r.text()};
  }
  async function writePhone(data) {
    if (data.image) await navigator.clipboard.write([new ClipboardItem({'image/png': data.image})]);
    else await navigator.clipboard.writeText(data.text);
  }
  // 拿電腦剪貼簿放進手機；瀏覽器要求再點一下時，留一顆按鈕
  async function deliver(data) {
    if (data.image) { showImage(data.image); imgBlob = data.image; $('save-img').hidden = false; }
    try { await writePhone(data); buzz(); return true; }
    catch (e) {
      pending = data;
      addNote('瀏覽器要你再點一下才能放進剪貼簿。');
      $('place').hidden = false; $('place').focus();
      return false;
    }
  }

  // ---------- 預覽（和電腦端通知同一套規則） ----------
  function looksSecret(s) {
    if (s.length < 8 || s.length > 200 || /\\s/.test(s) || /[^\\x21-\\x7e]/.test(s) || /^https?:/i.test(s)) return false;
    return [/[a-z]/, /[A-Z]/, /[0-9]/, /[^A-Za-z0-9]/].filter(r => r.test(s)).length >= 3;
  }
  function preview(s) {
    const t = s.trim();
    if (!t) return '空白';
    if (looksSecret(t)) return [...t].length + ' 字，看起來像密碼，不顯示內容';
    const line = (t.split('\\n').find(l => l.trim()) || '').replace(/\\s+/g, ' ').trim();
    let w = 0, outS = '';
    for (const ch of line) {
      const cw = /[\\u1100-\\u115f\\u2e80-\\ua4cf\\uac00-\\ud7a3\\uf900-\\ufaff\\ufe30-\\ufe4f\\uff00-\\uff60\\uffe0-\\uffe6]/.test(ch) ? 2 : 1;
      if (w + cw > 32) return '「' + outS + '…」';
      w += cw; outS += ch;
    }
    return '「' + outS + (line.length < t.replace(/\\s+/g, ' ').length ? '…' : '') + '」';
  }

  // ---------- 三個動作 ----------
  async function doSync() {
    if (busy || !key) return;
    lastRun = Date.now();
    setBusy(true, '讀取手機剪貼簿…');
    try {
      let blobs;
      try { blobs = await readPhone(); } catch (e) { readFailed(e); return; }
      setBusy(true, '問電腦這次往哪邊傳…');
      const r = await api('/sync', toBody(blobs));
      const text = await r.text();
      render(fromServer(text, r.ok));
      if (r.ok && text.includes(MARK)) {
        setBusy(true, '放進手機…');
        const data = await fetchPC();
        if (data.error) render({dir: NOTHING, notes: [data.error], tone: 'bad'});
        else await deliver(data);
      } else if (r.ok) buzz();
    } catch (e) {
      render({dir: NOTHING, notes: [OFFLINE], tone: 'bad'});
    } finally { setBusy(false); checkNet(); }
  }
  async function doSend(blobs) {
    if (busy || !key) return false;
    setBusy(true, '傳送中…');
    try {
      if (!blobs) {
        try { blobs = await readPhone(); } catch (e) { readFailed(e); return false; }
      }
      if (!blobs.length) { render({dir: NOTHING, notes: ['手機剪貼簿是空的，先複製文字或圖片。'], tone: 'bad'}); return false; }
      const r = await api('/clip', toBody(blobs));
      render(fromServer(await r.text(), r.ok));
      if (r.ok) buzz();
      return r.ok;
    } catch (e) {
      render({dir: NOTHING, notes: [OFFLINE], tone: 'bad'});
      return false;
    } finally { setBusy(false); checkNet(); }
  }
  async function doPull() {
    if (busy || !key) return;
    setBusy(true, '讀取電腦剪貼簿…');
    try {
      const data = await fetchPC();
      if (data.error) { render({dir: NOTHING, notes: [data.error], tone: 'bad'}); return; }
      if (data.image) {
        const bmp = await createImageBitmap(data.image);
        render({dir: PC_TO_PHONE, prev: '圖片 ' + bmp.width + '×' + bmp.height, notes: ['放進手機剪貼簿']});
      } else {
        render({dir: PC_TO_PHONE, prev: preview(data.text), notes: ['放進手機剪貼簿']});
      }
      await deliver(data);
    } catch (e) {
      render({dir: NOTHING, notes: [OFFLINE], tone: 'bad'});
    } finally { setBusy(false); checkNet(); }
  }

  $('sync').addEventListener('click', doSync);
  $('send').addEventListener('click', () => doSend());
  $('pull').addEventListener('click', doPull);
  // 存到照片：能分享檔案就開分享選單（iPhone 選「儲存影像」），不能就下載
  $('save-img').addEventListener('click', async () => {
    if (!imgBlob) return;
    const file = new File([imgBlob], 'clipboard.png', {type: 'image/png'});
    if (navigator.canShare && navigator.canShare({files: [file]})) {
      try { await navigator.share({files: [file]}); } catch (e) { /* 關掉分享選單 */ }
      return;
    }
    const a = document.createElement('a');
    a.href = imgUrl; a.download = 'clipboard.png';
    document.body.append(a); a.click(); a.remove();
    addNote('已下載這張圖片。');
  });

  $('place').addEventListener('click', async () => {
    if (!pending) return;
    try {
      await writePhone(pending);
      pending = null; $('place').hidden = true; addNote('已放進手機剪貼簿。'); buzz();
    } catch (e) { addNote('還是放不進去：這個瀏覽器不讓網頁寫剪貼簿。'); }
  });

  // 貼上框：用 paste 事件拿內容，不需要剪貼簿權限，圖片也拿得到。
  // 貼上後沒再改字，就連格式一起送；改過就只送框裡的純文字。
  const pin = $('paste-in');
  let pastedPlain = '', pastedImage = false;
  pin.addEventListener('paste', (ev) => {
    const dt = ev.clipboardData;
    if (!dt) return;
    const parts = [];
    for (const f of dt.files || []) if (f.type.startsWith('image/')) parts.push(f);
    pastedImage = parts.length > 0;
    const html = dt.getData('text/html'), plain = dt.getData('text/plain');
    if (!pastedImage) {
      if (plain) parts.push(new Blob([plain], {type: 'text/plain'}));
      if (html) parts.push(new Blob([html], {type: 'text/html'}));
    }
    pasted = parts.length ? parts : null;
    pastedPlain = plain || '';
    if (pastedImage) {
      ev.preventDefault();
      pin.value = '';
      $('paste-got').textContent = '已貼上一張圖片';
    } else { $('paste-got').textContent = ''; }
  });
  $('paste-send').addEventListener('click', async () => {
    let blobs;
    if (pasted && (pastedImage || pin.value.trim() === pastedPlain.trim())) blobs = pasted;
    else blobs = pin.value ? [new Blob([pin.value], {type: 'text/plain'})] : [];
    if (await doSend(blobs)) { pin.value = ''; pasted = null; pastedImage = false; $('paste-got').textContent = ''; }
  });

  // 配對
  $('key-save').addEventListener('click', () => {
    const v = $('key-in').value.trim();
    if (v.length < 16 || /\\s/.test(v)) { $('key-err').textContent = '這不像金鑰，請回設定頁按金鑰旁邊的「複製」再貼上。'; return; }
    if (!store.set(KEY, v)) { $('key-err').textContent = '這個瀏覽器不讓網頁存資料（可能開了無痕模式）。'; return; }
    key = v; $('key-in').value = ''; $('key-err').textContent = ''; showPaired(); setupAuto().then(showPaired);
  });
  $('unpair').addEventListener('click', () => {
    if (!confirm('解除後要重新掃 QR 才能用。確定解除這支手機的配對？')) return;
    store.del(KEY); store.del(AUTO); key = ''; $('auto').checked = false; $('out').hidden = true; showPaired();
  });

  // 打開就自動同步：只有能先授權讀剪貼簿的瀏覽器（Chrome 系）才顯示
  async function setupAuto() {
    if (autoReady || !key || !navigator.permissions) return;
    let st;
    try { st = await navigator.permissions.query({name: 'clipboard-read'}); } catch (e) { return; }
    autoReady = true;
    showPaired();
    const box = $('auto');
    box.checked = store.get(AUTO) === '1';
    box.addEventListener('change', async () => {
      if (!box.checked) { store.del(AUTO); return; }
      store.set(AUTO, '1');
      // 只是先讓瀏覽器問一次權限，讀到的內容不送出
      if (st.state !== 'granted') { try { await navigator.clipboard.readText(); } catch (e) {} }
    });
    const maybeRun = () => {
      if (store.get(AUTO) === '1' && st.state === 'granted' && document.visibilityState === 'visible' && Date.now() - lastRun > 3000) doSync();
    };
    document.addEventListener('visibilitychange', maybeRun);
    maybeRun();
  }

  showPaired();
  checkNet();
  setupAuto();
})();
</script>
</body></html>"""

MANIFEST = {
    "name": "洛伊手機剪貼簿同步 · Palahonpo.com",
    "short_name": "洛伊剪貼簿",
    "lang": "zh-Hant-TW",
    "start_url": "/app?from=home",
    "scope": "/app",
    "display": "standalone",
    "background_color": "#FBF6EF",
    "theme_color": "#FBF6EF",
    "icons": [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
    ],
}


def web_app() -> str:
    """不含金鑰：金鑰由設定頁存進手機瀏覽器（localStorage）。"""
    return (WEB_APP_HTML.replace("__BASE__", BASE_CSS).replace("__PHONE__", PHONE_CSS).replace("__APP__", APP_CSS)
            .replace("__MARK__", ICON_MARK).replace("__SYNC__", ICON_SYNC))


def web_manifest() -> str:
    return json.dumps(MANIFEST, ensure_ascii=False, indent=2)
