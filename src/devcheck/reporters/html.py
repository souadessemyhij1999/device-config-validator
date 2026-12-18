"""A self-contained HTML report: summary cards, issues by code, and every file with its findings.
No external fonts, scripts or images, so it can be attached to a CI run or emailed as is."""
from __future__ import annotations

from collections import Counter
from html import escape

from ..codes import CODES
from ..issues import Report, Severity
from ._lines import issue_lines

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#14181f;--muted:#5d6675;--line:#e3e6eb;--pass:#1a9b5b;--fail:#d6453d;
--warn:#c98a00;--accent:#2563eb;--chip:#eef1f5}
@media (prefers-color-scheme:dark){:root{--bg:#0f1217;--card:#171b22;--ink:#e8ebf0;--muted:#9aa3b2;
--line:#262c36;--chip:#212732}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.5 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
header{background:linear-gradient(120deg,#14213d 0%,#1f4e8c 55%,#2a9d8f 100%);color:#fff;padding:28px 24px 64px}
header h1{margin:0;font-size:24px;letter-spacing:.2px}header p{margin:4px 0 0;opacity:.85}
main{max-width:1100px;margin:-44px auto 40px;padding:0 16px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.card .n{font-size:28px;font-weight:700}.card .l{color:var(--muted);font-size:13px}
.ring{display:flex;align-items:center;gap:14px}
.ring i{width:58px;height:58px;border-radius:50%;flex:none;
background:conic-gradient(var(--pass) calc(var(--p)*1%),var(--fail) 0);mask:radial-gradient(circle,#0000 52%,#000 53%);
-webkit-mask:radial-gradient(circle,#0000 52%,#000 53%)}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-top:14px}
h2{font-size:16px;margin:0 0 10px}
.bar{display:grid;grid-template-columns:64px 190px 1fr 36px;gap:10px;align-items:center;margin:5px 0;font-size:13px}
.bar b{font-family:ui-monospace,Menlo,Consolas,monospace}.bar span{color:var(--muted)}
.track{height:10px;background:var(--chip);border-radius:6px;overflow:hidden}
.fill{height:100%;border-radius:6px}.fill.e{background:var(--fail)}.fill.w{background:var(--warn)}
.filters{display:flex;gap:6px;margin-bottom:10px}
.filters button{border:1px solid var(--line);background:var(--chip);color:var(--ink);border-radius:20px;
padding:4px 12px;cursor:pointer;font:inherit;font-size:13px}.filters button.on{background:var(--accent);color:#fff;border-color:var(--accent)}
details{border-top:1px solid var(--line)}details:first-of-type{border-top:0}
summary{display:grid;grid-template-columns:70px 1fr 150px 130px;gap:10px;align-items:center;padding:9px 2px;
cursor:pointer;list-style:none}summary::-webkit-details-marker{display:none}
.pill{font-size:12px;font-weight:700;text-align:center;border-radius:6px;padding:2px 0;color:#fff}
.pill.PASS{background:var(--pass)}.pill.FAIL{background:var(--fail)}.pill.WARN{background:var(--warn)}
.file{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:13px;overflow-wrap:anywhere}
.dev,.cnt{color:var(--muted);font-size:13px}
.issue{display:grid;grid-template-columns:62px 230px 1fr;gap:10px;padding:6px 2px 6px 80px;font-size:13px}
.code{font-family:ui-monospace,Menlo,Consolas,monospace;font-weight:700}.code.error{color:var(--fail)}
.code.warning{color:var(--warn)}.path{font-family:ui-monospace,Menlo,Consolas,monospace;overflow-wrap:anywhere}
.hint{color:var(--muted)}
footer{color:var(--muted);text-align:center;font-size:12px;margin:24px 0}
@media (max-width:640px){summary{grid-template-columns:60px 1fr}.dev,.cnt{display:none}
.issue{grid-template-columns:1fr;padding-left:8px}.bar{grid-template-columns:54px 1fr 34px}.bar span{display:none}}
"""

JS = """
document.querySelectorAll('.filters button').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('.filters button').forEach(x=>x.classList.toggle('on',x===b));
 document.querySelectorAll('details').forEach(d=>{d.style.display=(b.dataset.f==='all'||d.dataset.s===b.dataset.f)?'':'none'});});
"""


def render(reports: list[Report], strict: bool = False, title: str = "Configuration check", **_) -> str:
    from . import summary
    s = summary(reports, strict)
    rate = round(100 * s["passed"] / s["files"]) if s["files"] else 100
    codes = Counter(i.code for r in reports for i in r.issues)
    top = max(codes.values(), default=1)

    cards = [
        f'<div class="card ring"><i style="--p:{rate}"></i><div><div class="n">{rate}%</div>'
        f'<div class="l">files passing</div></div></div>',
        _card(s["files"], "files checked"), _card(s["passed"], "passed", "var(--pass)"),
        _card(s["failed"], "failed", "var(--fail)"), _card(s["errors"], "errors"),
        _card(s["warnings"], "warnings", "var(--warn)"),
    ]
    bars = []
    for code, n in sorted(codes.items(), key=lambda kv: (-kv[1], kv[0])):
        kind = "e" if code.startswith("E") else "w"
        bars.append(f'<div class="bar"><b>{code}</b><span>{escape(CODES.get(code, ("", ""))[0])}</span>'
                    f'<div class="track"><div class="fill {kind}" style="width:{100 * n / top:.0f}%"></div></div>'
                    f'<b>{n}</b></div>')
    rows = []
    for r in reports:
        status = "FAIL" if not r.passed(strict) else ("WARN" if r.warnings else "PASS")
        cnt = ", ".join(x for x in (_plural(len(r.errors), "error"), _plural(len(r.warnings), "warning"))
                        if x) or "clean"
        issues = []
        for i, line in zip(r.sorted_issues(), issue_lines(r), strict=True):
            sev = "error" if i.severity is Severity.ERROR else "warning"
            where = escape(i.path or "(file)") + (f":{line}" if line else "")
            issues.append(f'<div class="issue"><span class="code {sev}">{i.code}</span><span class="path">{where}'
                          f'</span><span>{escape(i.message)}<br><span class="hint">{escape(i.hint)}</span></span></div>')
        rows.append(f'<details data-s="{status}"{" open" if status == "FAIL" and len(reports) <= 8 else ""}>'
                    f'<summary><span class="pill {status}">{status}</span><span class="file">{escape(r.source)}</span>'
                    f'<span class="dev">{escape(r.device_type or "-")}</span><span class="cnt">{cnt}</span></summary>'
                    + "".join(issues) + "</details>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{CSS}</style></head><body>
<header><h1>{escape(title)}</h1><p>{s['files']} appliance configuration files checked with devcheck</p></header>
<main><div class="cards">{''.join(cards)}</div>
<section><h2>Issues by code</h2>{''.join(bars) or '<p class="hint">No issues found.</p>'}</section>
<section><h2>Files</h2><div class="filters"><button class="on" data-f="all">All</button>
<button data-f="FAIL">Failed</button><button data-f="WARN">Warnings</button><button data-f="PASS">Passed</button></div>
{''.join(rows)}</section>
<footer>devcheck · run <code>devcheck explain CODE</code> for what each code means</footer></main>
<script>{JS}</script></body></html>
"""


def _plural(n: int, word: str) -> str:
    return "" if n == 0 else f"{n} {word}{'' if n == 1 else 's'}"


def _card(n, label, colour="var(--ink)") -> str:
    return f'<div class="card"><div class="n" style="color:{colour}">{n}</div><div class="l">{label}</div></div>'
