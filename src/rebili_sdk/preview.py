"""离线手表预览 HTML 生成器与零依赖本地可视化预览 Studio（`http.server`）。"""

from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import ipaddress
import json
import mimetypes
from pathlib import Path
import tempfile
from typing import Any
from urllib.parse import unquote, urlparse
import webbrowser

from rebili_sdk.author_preview import DEFAULT_SCREENS, REASONS, STATES, VIEWPORTS, Fixture, analyze, sample_controls
from rebili_sdk.host_inventory import load_inventory
from rebili_sdk.contracts import HOST_PAGES
from rebili_sdk.packager import build_rebtheme, load_theme_source
from rebili_sdk.resolver import ThemeResolver
from rebili_sdk.tokens import (
    AppearanceScope,
    auto_contrast_on_color,
    hex_to_css_rgba,
)


def _render_watch_svg_or_html_card(resolved_dict: dict[str, Any], title: str, fixture: Fixture, controls: tuple[str, ...]) -> str:
    c = {k: hex_to_css_rgba(v["value"]) for k, v in resolved_dict["colors"].items()}
    s = {k: v["value"] for k, v in resolved_dict["shapes"].items()}
    t = {k: v["value"] for k, v in resolved_dict["typography"].items()}
    for key in ("cardTitleSp", "pageTitleSp"):
        t[key] = float(t[key]) * float(resolved_dict["screen"]["fontScale"])
    eff = {k: v["value"] for k, v in resolved_dict["effects"].items()}
    scr = resolved_dict["screen"]
    layout = resolved_dict["pageLayout"]
    is_round = scr["shape"] == "round"
    hidden = set(layout.get("hiddenComponents") or [])
    compact = layout.get("layoutTemplate") == "compact"
    border_radius = "50%" if is_round else "24px"
    scale = 260 / max(scr["availableWidthPx"], scr["availableHeightPx"])
    w_px, h_px = (round(scr[k] * scale) for k in ("availableWidthPx", "availableHeightPx"))
    card_r = f"{min(float(s['cardRadiusDp']), 28.0):.1f}px"
    btn_r = f"{min(float(s['buttonRadiusDp']), 999.0):.1f}px"
    stroke_w = f"{float(s['cardStrokeDp']):.1f}px"
    on_btn = hex_to_css_rgba(
        resolved_dict["colors"]["onPrimary"]["value"]
        if resolved_dict["colors"]["onPrimary"]["winner"]["sourceId"] != "host.default"
        else auto_contrast_on_color(resolved_dict["colors"]["primary"]["value"])
    )
    glass_badge = "玻璃 ON" if eff["glassEnabled"] else "玻璃 OFF"
    clock_html = "" if "topbar_clock" in hidden else f'<span style="color:{c["textSecondary"]};font-size:10px;">19:14</span>'
    pad_top = "14px" if compact else "20px"

    control_html = "".join(f'<span class="watch-btn" style="background:{c["primary"]};color:{on_btn};border-radius:{btn_r};">{html.escape(v)}</span>' for v in controls[:4])
    if len(controls) > 4:
        control_html += f'<span>＋{len(controls) - 4}</span>'

    return f"""
    <div class="watch-wrap">
      <div class="watch-caption">{html.escape(title)} · {scr['shape']} {scr['availableWidthPx']}×{scr['availableHeightPx']} ({scr['availableWidthDp']}dp) · {glass_badge}</div>
      <div class="watch-frame" style="width:{w_px}px;height:{h_px}px;border-radius:{border_radius};background:{c['background']};color:{c['textPrimary']};padding:{pad_top} 16px 16px 16px;">
        <div class="watch-topbar" style="margin-bottom:{'6px' if compact else '10px'};">
          <span style="color:{c['primary']};font-weight:700;font-size:{t['pageTitleSp']}px;">‹ {html.escape(resolved_dict['scope'])}</span>
          {clock_html}
        </div>
        <div class="watch-card" style="background:{c['card']};border-radius:{card_r};border:{stroke_w} solid {c['primary']};padding:8px 10px;">
          <div style="color:{c['textPrimary']};font-size:{t['cardTitleSp']}px;font-weight:600;line-height:{t['lineSpacingMultiplier']};">{html.escape(fixture.title)}</div>
          <div style="color:{c['textSecondary']};font-size:11px;margin-top:3px;">{html.escape(fixture.detail)}</div>
        </div>
        <div class="watch-row" style="margin-top:8px;">
          {control_html}
        </div>
        <div style="margin-top:6px;font-size:10px;color:{c['error']};">
          {html.escape('; '.join(resolved_dict.get('degradedReasons') or [])) or '无降级 · 正常渲染'}
        </div>
      </div>
    </div>
    """


def generate_preview_html(
    target: str | Path,
    output_html: str | Path,
    page_id: str | None = None,
    *, state: str = "normal", screen: str | None = None, host_inventory: str | Path | None = None,
) -> dict[str, Any]:
    """生成只读、本地、无脚本的状态和兼容性报告；不访问设备或网络。"""
    if state not in STATES or (screen is not None and screen not in VIEWPORTS):
        return {"ok": False, "errors": ["未知的状态或屏幕预设"]}
    if state == "locked":
        if page_id not in (None, "player.main"):
            return {"ok": False, "errors": ["locked 仅用于 player.main"]}
        page_id = "player.main"
    try:
        inv = load_inventory(host_inventory)
    except (OSError, ValueError) as exc:
        return {"ok": False, "errors": [str(exc)]}
    if state == "provider-missing":
        if page_id not in (None, "ext.example.catalog") or "ext.example.catalog" not in inv.get("syntheticPages", []):
            return {"ok": False, "errors": ["此状态仅用于目标宿主已公开的虚构扩展示例 ext.example.catalog"]}
        page_id = "ext.example.catalog"
    if page_id and page_id not in inv.get("syntheticPages", []) and (page_id not in HOST_PAGES or HOST_PAGES[page_id].isolated_theme):
        return {"ok": False, "errors": ["所选页面没有公开的作者预览契约"]}
    report, assets = load_theme_source(target)
    if not report.ok or report.manifest is None or report.theme is None:
        return {"ok": False, "importDecision": "sdk-reject", "errors": report.errors, "warnings": report.warnings}
    scenarios = [(screen, screen, False)] if screen else list(DEFAULT_SCREENS)
    result = analyze(report.manifest, report.theme, assets, inv, page_id, state, [v[1] for v in scenarios])
    result.update({"state": state, "page": page_id, "screens": list(dict.fromkeys(v[1] for v in scenarios))})
    diag_rows = "".join(
        "<tr>" + "".join("<td>" + html.escape(str(s)) + "</td>" for s in (
            r["target"], r["control"] or "—", r["screen"] or "整包", r["result"], REASONS[r["code"]])) + "</tr>"
        for r in result["diagnostics"]
    ) or "<tr><td colspan='5'>此主题没有额外的兼容性诊断</td></tr>"
    fixture = STATES[state]

    tid = report.manifest["id"]
    resolver = ThemeResolver(extra_themes={tid: {"manifest": report.manifest, "theme": report.theme}})
    scope = AppearanceScope.page(page_id) if page_id else AppearanceScope.global_scope()

    cards_html: list[str] = []
    snapshots: dict[str, Any] = {}
    for label, preset, is_light in scenarios:
        res = resolver.resolve(
            active_theme_id=tid,
            is_light_mode=is_light,
            scope=scope,
            screen=VIEWPORTS[preset],
        )
        d = res.to_dict()
        snapshots[label] = d
        cards_html.append(_render_watch_svg_or_html_card(d, label, fixture, sample_controls(fixture, page_id, preset, result)))

    contrast_rows = "".join(
        f"<tr><td>{c['mode']}</td><td>{html.escape(c['pair'])}</td>"
        f"<td><code>{c['fg']}</code> / <code>{c['bg']}</code></td>"
        f"<td>{c['ratio']}:1 (≥{c['minRequired']})</td>"
        f"<td class=\"{'pass' if c['pass'] else 'warn'}\">{'PASS' if c['pass'] else 'LOW'}</td></tr>"
        for c in report.contrast_checks
    )
    warn_items = "".join(f"<li>{html.escape(w)}</li>" for w in report.warnings) or "<li>无告警</li>"

    primary_snap = next(iter(snapshots.values()))
    trace_rows = []
    for grp in ("colors", "shapes", "typography", "effects", "components"):
        for k, tv in primary_snap[grp].items():
            w = tv["winner"]
            trace_rows.append(
                f"<tr><td><code>{grp}.{k}</code></td><td><code>{html.escape(str(tv['value']))}</code></td>"
                f"<td>{html.escape(w['layer'])}</td><td><code>{html.escape(w['sourceId'])}</code></td>"
                f"<td>{html.escape(w['note'])}</td></tr>"
            )

    page_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'" />
  <title>RE:哔哩终端主题预览 — {html.escape(report.manifest['name'])}</title>
  <style>
    body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; background:#0d1117; color:#e6edf3; padding:24px; }}
    h1,h2 {{ margin:0 0 12px 0; }}
    .meta {{ color:#8b949e; margin-bottom:20px; font-size:14px; }}
    .grid {{ display:flex; flex-wrap:wrap; gap:20px; margin-bottom:28px; }}
    .watch-wrap {{ display:flex; flex-direction:column; align-items:center; gap:8px; background:#161b22; padding:16px; border-radius:14px; border:1px solid #30363d; }}
    .watch-caption {{ font-size:12px; color:#8b949e; }}
    .watch-frame {{ box-sizing:border-box; overflow:hidden; border:4px solid #30363d; box-shadow:0 10px 28px rgba(0,0,0,.5); display:flex; flex-direction:column; }}
    .watch-topbar {{ display:flex; justify-content:space-between; align-items:center; }}
    .watch-row {{ display:flex; flex-wrap:wrap; gap:4px; align-items:center; }}
    .watch-btn {{ padding:4px 10px; font-size:11px; font-weight:600; }}
    .watch-pill {{ padding:2px 8px; border-radius:999px; font-size:10px; font-weight:700; margin-left:auto; }}
    table {{ width:100%; border-collapse:collapse; margin-bottom:24px; font-size:13px; background:#161b22; }}
    th,td {{ border:1px solid #30363d; padding:8px 10px; text-align:left; }}
    th {{ background:#21262d; }}
    .pass {{ color:#3fb950; font-weight:700; }}
    .warn {{ color:#d29922; font-weight:700; }}
    code {{ background:#21262d; padding:2px 5px; border-radius:4px; }}
  </style>
</head>
<body>
  <h1>{html.escape(report.manifest['name'])} <small style="color:#8b949e;">({html.escape(tid)} v{html.escape(report.manifest['version'])})</small></h1>
  <div class="meta">作者：{html.escape(report.manifest['author'])} · 继承：<code>{html.escape(str(report.manifest.get('extends') or '无'))}</code> · 作用域：{html.escape(', '.join(report.manifest.get('supportedScopes') or ['global']))}</div>
  <h2>合成状态：{html.escape(fixture.label)} · {html.escape(page_id or "global")}</h2>
  <p>整包判定：<b>{result["importDecision"]}</b>。示意图非 Android 渲染，不执行主题代码；若整包被拒绝，以下令牌只是草稿参考。</p>
  <div class="grid">{''.join(cards_html)}</div>
  <h2>目标宿主兼容性</h2>
  <table><thead><tr><th>作用域/挂载点</th><th>控件/能力</th><th>视口</th><th>结果</th><th>原因</th></tr></thead><tbody>{diag_rows}</tbody></table>
  <p>省略明细：{result["omitted"]}；整包判定包含所有声明。</p>
  <h2>WCAG 可读性对比度审计</h2>
  <table><thead><tr><th>模式</th><th>色对</th><th>前景 / 背景</th><th>对比度</th><th>结论</th></tr></thead><tbody>{contrast_rows}</tbody></table>
  <h2>告警列表</h2>
  <ul>{warn_items}</ul>
  <h2>7 层解析结果与来源溯源（{html.escape(scenarios[0][0])}）</h2>
  <table><thead><tr><th>令牌</th><th>最终值</th><th>胜出层</th><th>来源</th><th>说明</th></tr></thead><tbody>{''.join(trace_rows)}</tbody></table>
</body>
</html>
"""
    out = Path(output_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page_html, encoding="utf-8")
    ok = result["importDecision"] != "reject"
    return {**result, "ok": ok, "output": str(out), "themeId": tid, "warnings": report.warnings,
            "errors": [] if ok else ["此宿主无法导入此包；报告中列出了阻断原因。"]}


_STUDIO_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>RE:哔哩终端 · 主题插件可视化 Studio</title>
  <style>
    :root { --bg:#0b0f17; --panel:#141a24; --border:#263042; --text:#e6edf3; --muted:#8b949e; --accent:#38bdf8; }
    * { box-sizing:border-box; }
    body { margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; background:var(--bg); color:var(--text); }
    header { display:flex; align-items:center; justify-content:space-between; padding:12px 20px; background:var(--panel); border-bottom:1px solid var(--border); }
    header h1 { font-size:16px; margin:0; }
    .toolbar { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
    button, select, input { background:#1e2636; color:var(--text); border:1px solid var(--border); border-radius:8px; padding:6px 10px; font-size:13px; }
    button { cursor:pointer; }
    button.primary { background:var(--accent); color:#041521; font-weight:700; border-color:transparent; }
    main { display:grid; grid-template-columns:300px 1fr 360px; gap:16px; padding:16px; min-height:calc(100vh - 58px); }
    .panel { background:var(--panel); border:1px solid var(--border); border-radius:12px; padding:14px; overflow:auto; max-height:calc(100vh - 90px); }
    .panel h2 { font-size:14px; margin:0 0 10px 0; color:#cbd5e1; border-bottom:1px solid var(--border); padding-bottom:6px; }
    .field { margin-bottom:10px; }
    .field label { display:block; font-size:12px; color:var(--muted); margin-bottom:4px; }
    .stage { display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px; }
    .watch { border:6px solid #2b3446; box-shadow:0 18px 45px rgba(0,0,0,.65); overflow:hidden; display:flex; flex-direction:column; transition:all .2s ease; position:relative; }
    .watch-topbar { display:flex; justify-content:space-between; align-items:center; }
    .watch-card { padding:10px; margin-top:8px; }
    .watch-actions { display:flex; gap:6px; margin-top:8px; align-items:center; }
    .badge { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; background:#243045; }
    .badge.ok { background:#133a24; color:#4ade80; }
    .badge.err { background:#3f1820; color:#f87171; }
    .trace-item { padding:6px 8px; border-bottom:1px solid #1f2735; font-size:12px; cursor:pointer; }
    .trace-item:hover { background:#1b2333; }
    .swatch { display:inline-block; width:12px; height:12px; border-radius:3px; vertical-align:middle; margin-right:6px; border:1px solid rgba(255,255,255,.25); }
    pre { background:#0d121b; padding:8px; border-radius:8px; font-size:11px; overflow:auto; white-space:pre-wrap; }
    @media (max-width:1100px) { main { grid-template-columns:1fr; } .panel { max-height:none; } }
  </style>
</head>
<body>
<header>
  <div>
    <h1 id="title">RE:哔哩终端 · 主题插件 Studio</h1>
    <div id="subtitle" style="font-size:12px;color:var(--muted);">加载中...</div>
  </div>
  <div class="toolbar">
    <button onclick="reloadState()">刷新源码</button>
    <button class="primary" onclick="window.location='/api/download'">编译导出 .rebtheme</button>
  </div>
</header>
<main>
  <section class="panel">
    <h2>预览环境控制</h2>
    <div class="field">
      <label>手表屏幕预设</label>
      <select id="screenSelect" onchange="resolveNow()"></select>
    </div>
    <div class="field">
      <label>公开页面作用域（不含隔离页面）</label>
      <select id="pageSelect" onchange="resolveNow()"></select>
    </div>
    <div class="field">
      <label for="authorState">合成状态（不访问真实设备/账户）</label>
      <select id="authorState" onchange="chooseState()"></select>
    </div>
    <div class="field">
      <label><input type="checkbox" id="lightToggle" onchange="resolveNow()" /> 亮色模式（Light Mode）</label>
    </div>
    <h2 style="margin-top:16px;">主题专属设置（实时 bindTarget）</h2>
    <div id="settingsArea" style="font-size:12px;color:var(--muted);">无专属设置</div>
  </section>

  <section class="panel stage">
    <div id="statusBadges"></div>
    <div id="watchCanvas" class="watch"></div>
    <details style="max-width:460px"><summary>此页 / 控件的兼容性诊断</summary><pre id="authorDiagnostics"></pre></details>
    <div id="degradedInfo" style="font-size:12px;color:#fbbf24;"></div>
    <div style="width:100%;max-width:460px;">
      <h2>选中令牌的 7 层溯源链</h2>
      <pre id="traceDetail">点击右侧任意令牌查看完整 7 层覆盖溯源...</pre>
    </div>
  </section>

  <section class="panel">
    <h2>安全校验 & WCAG 对比度</h2>
    <div id="validationArea"></div>
    <h2 style="margin-top:14px;">解析令牌表（点击查溯源）</h2>
    <div id="tokenList"></div>
  </section>
</main>
<script>
let STATE = null;
let SETTING_VALUES = {};
let latestResolve = 0;
function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}
function chooseState() {
  const name = document.getElementById('authorState').value;
  const page = document.getElementById('pageSelect');
  if (name === 'locked') page.value = 'player.main';
  if (name === 'provider-missing') page.value = 'ext.example.catalog';
  resolveNow();
}

function argbToCss(hex) {
  if (typeof hex !== 'string' || !/^#(?:[a-f0-9]{6}|[a-f0-9]{8})$/i.test(hex)) return 'transparent';
  const raw = hex.slice(1);
  if (raw.length === 6) return hex;
  if (raw.length === 8) {
    const a = parseInt(raw.slice(0,2), 16) / 255;
    const r = parseInt(raw.slice(2,4), 16);
    const g = parseInt(raw.slice(4,6), 16);
    const b = parseInt(raw.slice(6,8), 16);
    return `rgba(${r},${g},${b},${a.toFixed(3)})`;
  }
  return hex;
}

async function reloadState() {
  const res = await fetch('/api/state');
  STATE = await res.json();
  const m = STATE.manifest || {};
  document.getElementById('title').textContent = `${m.name || '未命名主题'} (${m.id || '-'})`;
  document.getElementById('subtitle').textContent = `作者: ${m.author || '-'} · 版本: ${m.version || '-'} · 继承: ${m.extends || '无'}`;

  const scrSel = document.getElementById('screenSelect');
  if (!scrSel.options.length) {
    for (const [k, v] of Object.entries(STATE.screenPresets)) {
      const opt = document.createElement('option');
      opt.value = k;
      opt.textContent = `${k} (${v.shape} ${v.availableWidthPx}×${v.availableHeightPx}, ${v.availableWidthDp}dp)`;
      scrSel.appendChild(opt);
    }
  }
  const pageSel = document.getElementById('pageSelect');
  if (!pageSel.options.length) {
    const gOpt = document.createElement('option');
    gOpt.value = '';
    gOpt.textContent = 'global（全局）';
    pageSel.appendChild(gOpt);
    for (const [pid, desc] of Object.entries(STATE.pages)) {
      const opt = document.createElement('option');
      opt.value = pid;
      opt.textContent = `${pid} — ${desc.display_name}`;
      pageSel.appendChild(opt);
    }
  }
  const states = document.getElementById('authorState');
  if (!states.options.length) {
    for (const [value, label] of Object.entries(STATE.authorStates)) states.add(new Option(label, value));
  }
  renderSettingsPanel((STATE.theme && STATE.theme.settings) || []);
  renderValidation(STATE.validation);
  await resolveNow();
}

function renderSettingsPanel(defs) {
  const area = document.getElementById('settingsArea');
  if (!defs.length) { area.textContent = '当前主题未声明专属设置项'; return; }
  area.innerHTML = '';
  for (const s of defs) {
    if (!(s.id in SETTING_VALUES)) SETTING_VALUES[s.id] = s.default;
    const div = document.createElement('div');
    div.className = 'field';
    if (s.type === 'section') {
      div.innerHTML = `<strong style="color:#93c5fd;">${esc(s.title)}</strong>`;
    } else if (s.type === 'slider' || s.type === 'number') {
      div.innerHTML = `<label>${esc(s.title)} (<span id="val_${esc(s.id)}">${esc(SETTING_VALUES[s.id])}</span>${esc(s.unit || '')})</label>
        <input type="range" min="${Number(s.min ?? 0)}" max="${Number(s.max ?? 100)}" value="${esc(SETTING_VALUES[s.id])}" style="width:100%;" />`;
      div.querySelector('input').oninput = (e) => {
        SETTING_VALUES[s.id] = e.target.value;
        document.getElementById('val_' + s.id).textContent = e.target.value;
        resolveNow();
      };
    } else if (s.type === 'color') {
      const initColor = String(SETTING_VALUES[s.id] || '#38BDF8').replace(/^#[0-9A-Fa-f]{2}([0-9A-Fa-f]{6})$/, '#$1');
      div.innerHTML = `<label>${esc(s.title)} (${esc(s.bindTarget || '无绑定')})</label><input type="color" value="${esc(initColor)}" style="width:100%;height:34px;" />`;
      div.querySelector('input').oninput = (e) => { SETTING_VALUES[s.id] = e.target.value; resolveNow(); };
    } else if (s.type === 'switch') {
      const checked = String(SETTING_VALUES[s.id]).toLowerCase() === 'true' ? 'checked' : '';
      div.innerHTML = `<label><input type="checkbox" ${checked} /> ${esc(s.title)}</label>`;
      div.querySelector('input').onchange = (e) => { SETTING_VALUES[s.id] = e.target.checked ? 'true' : 'false'; resolveNow(); };
    } else if (s.type === 'single_choice') {
      const opts = (s.options || []).map(o => `<option value="${esc(o)}" ${String(SETTING_VALUES[s.id])===String(o)?'selected':''}>${esc(o)}</option>`).join('');
      div.innerHTML = `<label>${esc(s.title)}</label><select style="width:100%;">${opts}</select>`;
      div.querySelector('select').onchange = (e) => { SETTING_VALUES[s.id] = e.target.value; resolveNow(); };
    } else {
      div.innerHTML = `<label>${esc(s.title)} (${esc(s.type)})</label><input type="text" value="${esc(SETTING_VALUES[s.id] ?? '')}" style="width:100%;" />`;
      div.querySelector('input').onchange = (e) => { SETTING_VALUES[s.id] = e.target.value; resolveNow(); };
    }
    area.appendChild(div);
  }
}

function renderValidation(v) {
  const el = document.getElementById('validationArea');
  if (!v) { el.textContent = '无数据'; return; }
  const status = v.ok ? '<span class="badge ok">校验通过</span>' : `<span class="badge err">${v.errorCount} 个阻断错误</span>`;
  const errs = (v.errors || []).map(e => `<div style="color:#f87171;font-size:12px;margin-top:4px;">✗ ${esc(e)}</div>`).join('');
  const warns = (v.warnings || []).map(w => `<div style="color:#fbbf24;font-size:12px;margin-top:4px;">⚠ ${esc(w)}</div>`).join('');
  el.innerHTML = `${status} <span class="badge">${v.warningCount} 警告</span>${errs}${warns}`;
}

async function resolveNow() {
  const ticket = ++latestResolve;
  const picker = document.getElementById('authorState');
  const selectedPage = document.getElementById('pageSelect').value;
  if ((picker.value === 'locked' && selectedPage !== 'player.main') ||
      (picker.value === 'provider-missing' && selectedPage !== 'ext.example.catalog')) picker.value = 'normal';
  const payload = {
    authorState: picker.value || 'normal',
    screenPreset: document.getElementById('screenSelect').value || 'round_466',
    pageId: document.getElementById('pageSelect').value || null,
    isLightMode: document.getElementById('lightToggle').checked,
    settingValues: SETTING_VALUES
  };
  const res = await fetch('/api/resolve', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  const data = await res.json();
  if (ticket !== latestResolve) return;
  const diagnostic = document.getElementById('authorDiagnostics');
  if (!data.ok) {
    diagnostic.textContent = (data.errors || []).join(' · ');
    document.getElementById('watchCanvas').textContent = '无法预览';
    return;
  }
  const a = data.authorPreview;
  diagnostic.textContent = [a.importDecision, ...a.diagnostics.map(r =>
    [r.target, r.control, r.screen, r.result, r.code].filter(Boolean).join(' · '))].join('\\n');
  renderWatch(data.resolved, a);
  renderTokens(data.resolved);
}

function renderWatch(r, author) {
  const c = {};
  for (const [k, tv] of Object.entries(r.colors)) c[k] = argbToCss(tv.value);
  const s = r.shapes;
  const t = r.typography;
  const scr = r.screen;
  const isRound = scr.shape === 'round';
  const layout = r.pageLayout || {};
  const hidden = new Set(layout.hiddenComponents || []);
  const compact = layout.layoutTemplate === 'compact';

  const w = document.getElementById('watchCanvas');
  const scale = 280 / Math.max(scr.availableWidthPx, scr.availableHeightPx);
  w.style.width = Math.round(scr.availableWidthPx * scale) + 'px';
  w.style.height = Math.round(scr.availableHeightPx * scale) + 'px';
  w.style.borderRadius = isRound ? '50%' : '28px';
  w.style.background = c.background;
  w.style.color = c.textPrimary;
  w.style.padding = isRound ? (compact ? '22px 26px' : '28px 28px') : (compact ? '12px 14px' : '18px 16px');

  const bgAsset = r.effects.backgroundAsset && r.effects.backgroundAsset.value;
  if (bgAsset) {
    w.style.backgroundImage = `linear-gradient(rgba(0,0,0,0.45),rgba(0,0,0,0.45)), url('/api/asset/${encodeURIComponent(bgAsset).replace(/'/g, "%27")}')`;
    w.style.backgroundSize = 'cover';
  } else {
    w.style.backgroundImage = 'none';
  }

  const cardR = Math.min(Number(s.cardRadiusDp.value), 28);
  const btnR = Math.min(Number(s.buttonRadiusDp.value), 999);
  const stroke = Number(s.cardStrokeDp.value);

  w.innerHTML = `
    <div class="watch-topbar" style="margin-bottom:${compact ? '4px' : '10px'};">
      <span style="color:${c.primary};font-weight:700;font-size:${Number(t.pageTitleSp.value) * scr.fontScale}px;">‹ ${esc(r.scope)}</span>
      ${hidden.has('topbar_clock') ? '' : `<span style="color:${c.textSecondary};font-size:11px;">19:14</span>`}
    </div>
    <div class="watch-card" style="background:${c.card};border-radius:${cardR}px;border:${stroke}px solid ${c.primary};">
      <div style="font-size:${Number(t.cardTitleSp.value) * scr.fontScale}px;font-weight:600;line-height:${Number(t.lineSpacingMultiplier.value)};color:${c.textPrimary};">${esc(author.title)}</div>
      <div style="font-size:11px;margin-top:4px;color:${c.textSecondary};">${esc(author.detail)}</div>
    </div>
    <div class="watch-actions">
      ${author.controls.slice(0, 4).map(label =>
        `<span style="background:${c.primary};color:${c.onPrimary};border-radius:${btnR}px;padding:4px;font-size:12px">${esc(label)}</span>`).join('')}

    </div>
    <div style="margin-top:8px;font-size:11px;color:${c.error};">错误色 / 警告提示示例</div>
  `;

  document.getElementById('statusBadges').innerHTML = `
    <span class="badge">${r.isLightMode ? '亮色' : '暗色'}</span>
    <span class="badge">${scr.shape} ${scr.availableWidthDp}×${scr.availableHeightDp}dp</span>
    <span class="badge">模板: ${esc(layout.layoutTemplate || 'default')}</span>
    <span class="badge">玻璃: ${esc(r.effects.glassEnabled.value ? r.effects.glassPreset.value : '关')}</span>
  `;
  document.getElementById('degradedInfo').textContent = (r.degradedReasons || []).join(' | ');
}

function renderTokens(r) {
  const list = document.getElementById('tokenList');
  list.innerHTML = '';
  for (const grp of ['colors','shapes','typography','effects','components']) {
    for (const [k, tv] of Object.entries(r[grp])) {
      const div = document.createElement('div');
      div.className = 'trace-item';
      const sw = grp === 'colors' ? `<span class="swatch" style="background:${argbToCss(tv.value)}"></span>` : '';
      div.innerHTML = `${sw}<code>${esc(grp)}.${esc(k)}</code> = <strong>${esc(tv.value)}</strong> <span style="color:var(--muted);float:right;">${esc(tv.winner.layer)}</span>`;
      div.onclick = () => {
        document.getElementById('traceDetail').textContent = JSON.stringify({token: `${grp}.${k}`, ...tv}, null, 2);
      };
      list.appendChild(div);
    }
  }
}

reloadState();
</script>
</body>
</html>
"""


def create_studio_server(target: str | Path, host: str = "127.0.0.1", port: int = 4173,
                         host_inventory: str | Path | None = None) -> ThreadingHTTPServer:
    """创建本地可视化预览 Studio HTTP 服务（零第三方依赖）。"""
    if host != "localhost" and not ipaddress.ip_address(host).is_loopback:
        raise ValueError("为避免暴露主题源码，Studio 只允许本机回环地址")
    target_path = Path(target).resolve()
    inventory = load_inventory(host_inventory)
    public_pages = {k: {"display_name": v.display_name} for k, v in HOST_PAGES.items() if not v.isolated_theme}
    for k in inventory.get("syntheticPages", []):
        public_pages[k] = {"display_name": "虚构提供方"}

    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, obj: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                body = _STUDIO_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/state":
                report, _ = load_theme_source(target_path)
                self._send_json(
                    {
                        "ok": True,
                        "manifest": report.manifest,
                        "theme": report.theme,
                        "validation": report.to_dict(),
                        "screenPresets": {k: v.to_dict() for k, v in VIEWPORTS.items()},
                        "pages": public_pages,
                        "authorStates": {k: v.label for k, v in STATES.items()
                                         if k != "provider-missing" or inventory.get("syntheticPages")},
                    }
                )
                return

            if parsed.path.startswith("/api/asset/"):
                rel = unquote(parsed.path[len("/api/asset/") :]).lstrip("/")
                report, assets = load_theme_source(target_path)
                data = assets.get(rel) if report.ok and rel.startswith("assets/") else None
                if data is None:
                    self.send_error(HTTPStatus.NOT_FOUND, "Asset not found")
                    return
                ctype = mimetypes.guess_type(rel)[0] or "application/octet-stream"
                self.send_response(HTTPStatus.OK)
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "sandbox; default-src 'none'")
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if parsed.path == "/api/download":
                if target_path.is_file():
                    raw = target_path.read_bytes()
                    fname = target_path.name
                else:
                    with tempfile.TemporaryDirectory() as tmp:
                        out_pkg = Path(tmp) / f"{target_path.name}.rebtheme"
                        res = build_rebtheme(target_path, out_pkg)
                        if not res["ok"]:
                            self._send_json(res, status=HTTPStatus.BAD_REQUEST)
                            return
                        raw = out_pkg.read_bytes()
                        fname = out_pkg.name
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{fname}"')
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/api/resolve":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 <= length <= 65536:
                        raise ValueError()
                    raw = self.rfile.read(length) if length else b"{}"
                    req = json.loads(raw.decode("utf-8"))
                    if not isinstance(req, dict) or not isinstance(req.get("settingValues", {}), dict):
                        raise ValueError()
                except Exception:
                    self._send_json({"ok": False, "errors": ["无效 JSON 请求"]}, status=HTTPStatus.BAD_REQUEST)
                    return

                report, assets = load_theme_source(target_path)
                if not report.ok or report.manifest is None or report.theme is None:
                    self._send_json({"ok": False, "errors": report.errors}, status=HTTPStatus.BAD_REQUEST)
                    return
                tid = report.manifest["id"]
                resolver = ThemeResolver(extra_themes={tid: {"manifest": report.manifest, "theme": report.theme}})
                page_id = req.get("pageId")
                preset, state = req.get("screenPreset", "round_466"), req.get("authorState", "normal")
                if (not isinstance(state, str) or state not in STATES or not isinstance(preset, str) or preset not in VIEWPORTS
                        or (page_id is not None and (not isinstance(page_id, str) or page_id not in public_pages))
                        or (state == "locked" and page_id != "player.main")
                        or (state == "provider-missing" and page_id != "ext.example.catalog")):
                    self._send_json({"ok": False, "errors": ["未知或不适用于此页的预览组合"]}, status=HTTPStatus.BAD_REQUEST)
                    return
                analysis = analyze(report.manifest, report.theme, assets, inventory, page_id, state, [preset])
                fixture = STATES[state]
                author = {**analysis, "state": state, "title": fixture.title, "detail": fixture.detail,
                          "controls": sample_controls(fixture, page_id, preset, analysis)}
                scope = AppearanceScope.page(page_id) if page_id else AppearanceScope.global_scope()
                screen = VIEWPORTS[preset]
                resolved = resolver.resolve(
                    active_theme_id=tid,
                    is_light_mode=bool(req.get("isLightMode", False)),
                    scope=scope,
                    setting_values=req.get("settingValues") or {},
                    screen=screen,
                )
                self._send_json({"ok": True, "resolved": resolved.to_dict(), "authorPreview": author})
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Not Found")

    return ThreadingHTTPServer((host, port), StudioHandler)


def run_studio_server(target: str | Path, host: str = "127.0.0.1", port: int = 4173, open_browser: bool = True,
                      host_inventory: str | Path | None = None) -> None:
    server = create_studio_server(target, host=host, port=port, host_inventory=host_inventory)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"RE:哔哩终端 主题 Studio 已启动: {url}")
    print("按 Ctrl+C 停止服务。")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
