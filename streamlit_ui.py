"""Look and motion for the Streamlit dashboard: CSS and small HTML builders.

The same visual language as the web interface: an accountant's ledger page,
an adding-machine tape that prints each check, and a highlighter on values
that do not add up. Everything is CSS: Streamlit does not run page scripts.

HTML is built on single lines on purpose: st.markdown treats indented lines
as code blocks.
"""

from __future__ import annotations

import base64
import io
import re
from html import escape

from invoiceiq.schema import HEADER_FIELDS, MONEY_FIELDS, DocumentResult

STATUS_LABELS = {"verified": "Verified", "needs_review": "Needs review", "failed": "Failed"}

CSS = """
<style>
:root{--paper:#F1F5F2;--rule:#D3E0D7;--margin:#E7A9A2;--ink:#14213D;--ink-2:#4A5672;--ink-3:#7A8499;
--sheet:#FFFFFF;--tape:#FFFEF8;--green:#1E7A4C;--green-bg:#DDF0E4;--red:#C8372D;--red-bg:#FBE6E3;
--amber:#8A5300;--amber-bg:#FFEFCC;--hl:#FFE45C;--ease:cubic-bezier(.2,.8,.2,1);
--tape-font:"Courier Prime","Courier New",ui-monospace,monospace;}

/* ---------- page ---------- */
.stApp{background-color:var(--paper);
  background-image:repeating-linear-gradient(to bottom,transparent 0 31px,rgb(211 224 215 / 55%) 31px 32px);}
[data-testid="stHeader"]{background:transparent;}
.block-container{max-width:1260px;padding-top:2rem;}
.stApp, .stApp p, .stApp li{font-variant-numeric:tabular-nums;}
h1,h2,h3{letter-spacing:-.02em;}

/* ---------- sidebar ---------- */
[data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--rule);}
[data-testid="stSidebar"] h2{font-size:1.15rem;}
.iq-keyhint{margin:.25rem 0 .5rem;padding:.7rem .85rem;border-radius:8px;background:var(--amber-bg);
  color:var(--amber);font-size:.88rem;line-height:1.45;animation:iq-fade .4s ease both;}

/* ---------- buttons, uploader, tabs, alerts ---------- */
[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-secondary"]{
  border-radius:6px;font-weight:650;transition:background-color .2s,box-shadow .2s,translate .15s,border-color .2s;}
[data-testid="stBaseButton-primary"]{background:var(--ink);border:1.5px solid var(--ink);color:#fff;}
[data-testid="stBaseButton-primary"]:hover:not(:disabled){background:#22335C;border-color:#22335C;
  box-shadow:0 6px 18px -8px rgb(20 33 61 / 60%);}
[data-testid="stBaseButton-secondary"]{background:transparent;border:1.5px solid var(--ink);color:var(--ink);}
[data-testid="stBaseButton-secondary"]:hover:not(:disabled){background:#fff;border-color:var(--ink);color:var(--ink);}
[data-testid="stBaseButton-primary"]:active,[data-testid="stBaseButton-secondary"]:active{translate:0 1px;}
[data-testid="stFileUploaderDropzone"]{background:#fff;border:1.5px dashed #9FB5A6;border-radius:10px;
  padding:1.4rem 1.2rem;transition:border-color .2s,background-color .2s,transform .25s var(--ease);}
[data-testid="stFileUploaderDropzone"]:hover{border-color:var(--ink-2);background:#FBFDFC;}
.stTabs [role="tablist"]{gap:1.6rem;}
.stTabs [data-testid="stTab"]{font-weight:600;color:var(--ink-2);transition:color .2s;}
.stTabs [data-testid="stTab"]:hover,.stTabs [data-testid="stTab"][aria-selected="true"]{color:var(--ink);}
.stTabs [role="tabpanel"]{animation:iq-fade .35s ease both;}
[data-testid="stAlert"]{border-radius:8px;animation:iq-rise .4s var(--ease) both;}
[data-testid="stExpander"] details{background:#fff;border-color:var(--rule);border-radius:8px;}

/* ---------- hero ---------- */
.iq-hero{position:relative;padding-left:1.6rem;animation:iq-rise .7s var(--ease) both;}
.iq-hero::before{content:"";position:absolute;left:0;top:.35rem;bottom:.2rem;width:5px;
  border-left:1.5px solid var(--margin);border-right:1.5px solid var(--margin);}
.iq-brand{display:inline-flex;align-items:center;gap:.55rem;font-weight:750;font-size:1.1rem;color:var(--ink);margin-bottom:1.4rem;}
.iq-mark{width:20px;height:26px;border-radius:3px;background:var(--ink);position:relative;}
.iq-mark::after{content:"";position:absolute;left:5px;right:5px;top:7px;height:8px;
  border-top:2px solid var(--paper);border-bottom:2px solid var(--hl);}
.iq-hero h1{font-size:clamp(2.2rem,4vw,3.4rem);font-weight:760;line-height:1.04;letter-spacing:-.028em;
  color:var(--ink);max-width:15ch;margin:0;padding:0;text-wrap:balance;}
.iq-hero p{margin-top:1.1rem;font-size:1.1rem;color:var(--ink-2);max-width:44ch;line-height:1.55;}

/* ---------- the sheet being read ---------- */
.iq-stage{display:grid;grid-template-columns:minmax(0,.95fr) 16.5rem;gap:1.1rem;align-items:start;
  animation:iq-rise .7s .1s var(--ease) both;}
.iq-sheet{position:relative;overflow:hidden;border-radius:4px;background:#fff;rotate:-1.2deg;
  box-shadow:0 1px 2px rgb(20 33 61 / 8%),0 12px 32px -12px rgb(20 33 61 / 25%);aspect-ratio:1240/1754;}
.iq-sheet img{width:100%;height:100%;object-fit:contain;object-position:top;display:block;animation:iq-fade .35s ease both;}
.iq-sheet.scanning{rotate:0deg;}
.iq-beam{position:absolute;left:0;right:0;top:0;height:22%;pointer-events:none;opacity:0;
  background:linear-gradient(to bottom,rgb(255 228 92 / 0%),rgb(255 228 92 / 30%) 80%,rgb(255 228 92 / 0%));
  border-bottom:2px solid rgb(232 190 20 / 85%);}
.iq-sheet.scanning .iq-beam{opacity:1;animation:iq-scan 1.5s ease-in-out infinite;}
.iq-caption{margin-top:.8rem;font-size:.84rem;color:var(--ink-3);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}

/* ---------- adding-machine tape ---------- */
.iq-tape{position:relative;padding-top:13px;}
.iq-roll{position:absolute;top:0;left:-6px;right:-6px;height:21px;border-radius:11px;z-index:2;
  background:linear-gradient(to bottom,#E9EDE9,#C9D2CB 55%,#AEB9B1);box-shadow:0 2px 4px rgb(20 33 61 / 18%);}
.iq-paper{background:var(--tape);padding:1rem .85rem 1.5rem;min-height:21rem;max-height:31rem;overflow:hidden;
  display:flex;flex-direction:column;justify-content:flex-end;
  box-shadow:0 1px 2px rgb(20 33 61 / 10%),0 10px 24px -14px rgb(20 33 61 / 35%);
  -webkit-mask:linear-gradient(#000 0 0) top/100% calc(100% - 8px) no-repeat,
    conic-gradient(from -45deg at bottom,#0000,#000 1deg 89deg,#0000 90deg) bottom/12px 8px repeat-x;
  mask:linear-gradient(#000 0 0) top/100% calc(100% - 8px) no-repeat,
    conic-gradient(from -45deg at bottom,#0000,#000 1deg 89deg,#0000 90deg) bottom/12px 8px repeat-x;}
.iq-paper.short{min-height:0;max-height:none;}
.iq-lines{list-style:none;margin:0;padding:0;font-family:var(--tape-font);font-size:.8rem;line-height:1.5;color:#2B2B33;}
.iq-lines li{display:flex;justify-content:space-between;gap:.7rem;white-space:nowrap;margin:0;}
.iq-lines li .l{overflow:hidden;text-overflow:ellipsis;}
.iq-lines li .r{flex:none;}
.iq-lines li.head{font-weight:700;}
.iq-lines li.rule{height:.7rem;border-bottom:1px dashed #B9B5A8;margin-bottom:.3rem;}
.iq-lines li.gap{height:.8rem;}
.iq-lines li.sum{border-top:1px solid #2B2B33;}
.iq-lines li.bad{color:var(--red);font-weight:700;}
.iq-lines li.stamp{justify-content:center;margin:.5rem 0 .2rem;}
.iq-lines li.stamp span{font-family:inherit;font-weight:800;font-size:.8rem;letter-spacing:.06em;
  padding:.18rem .55rem;border:2px solid currentColor;border-radius:4px;rotate:-4deg;}
.iq-lines li.stamp.ok{color:var(--green);} .iq-lines li.stamp.bad{color:var(--red);}
.iq-lines li.print{animation:iq-print .32s steps(18,end) both;animation-delay:calc(var(--d,0) * 1ms);}
.iq-lines li.stamp.print span{animation:iq-stamp .45s var(--ease) both;animation-delay:calc(var(--d,0) * 1ms);}

/* ---------- queue ---------- */
.iq-queue{list-style:none;margin:.6rem 0 0;padding:0;display:grid;gap:.32rem;max-height:17rem;overflow-y:auto;}
.iq-queue li{display:flex;align-items:center;justify-content:space-between;gap:.75rem;margin:0;
  background:#fff;border:1px solid var(--rule);border-radius:6px;padding:.42rem .7rem;font-size:.9rem;}
.iq-queue li.active{border-color:var(--ink-2);box-shadow:0 0 0 3px rgb(20 33 61 / 6%);}
.iq-queue .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;}

/* ---------- chips ---------- */
.iq-chip{flex:none;display:inline-flex;align-items:center;gap:.35rem;padding:.1rem .55rem;border-radius:999px;
  font-size:.79rem;font-weight:600;background:#EAEFF5;color:var(--ink-2);white-space:nowrap;}
.iq-chip.reading{background:#E4EAF8;color:#24418F;}
.iq-chip.reading::before{content:"";width:.55rem;height:.55rem;border-radius:50%;border:2px solid currentColor;
  border-right-color:transparent;animation:iq-spin .8s linear infinite;}
.iq-chip.verified{background:var(--green-bg);color:var(--green);}
.iq-chip.needs_review{background:var(--amber-bg);color:var(--amber);}
.iq-chip.failed{background:var(--red-bg);color:var(--red);}
.iq-chip.settle{animation:iq-settle .45s var(--ease);}

/* ---------- stats with counting numbers ---------- */
@property --iq-n{syntax:"<integer>";initial-value:0;inherits:false;}
.iq-stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));background:#fff;border:1px solid var(--rule);
  border-radius:10px;overflow:hidden;margin:1.2rem 0 .4rem;animation:iq-rise .6s var(--ease) both;}
.iq-stat{padding:1rem 1.2rem;border-left:1px solid var(--rule);}
.iq-stat:first-child{border-left:0;}
.iq-stat .k{font-size:.86rem;color:var(--ink-2);}
.iq-stat .v{font-size:2.05rem;font-weight:720;letter-spacing:-.02em;color:var(--ink);line-height:1.2;}
.iq-stat.good .v{color:var(--green);} .iq-stat.warn .v{color:var(--amber);}
.iq-count{--iq-n:var(--to);counter-reset:iq var(--iq-n);animation:iq-count 1s var(--ease) both;}
.iq-count::after{content:counter(iq);}
.iq-results-title{display:flex;align-items:end;justify-content:space-between;margin-top:1.5rem;}
.iq-results-title h2{font-size:2rem;font-weight:720;margin:0;padding:0;color:var(--ink);}

/* ---------- ledger tables ---------- */
.iq-table-wrap{overflow-x:auto;background:#fff;border:1px solid var(--rule);border-radius:10px;margin-top:.4rem;}
table.iq-ledger{width:100%;border-collapse:collapse;font-size:.9rem;margin:0;}
.iq-ledger th{text-align:left;font-weight:650;color:var(--ink-2);padding:.7rem .8rem;white-space:nowrap;
  border:0;border-bottom:3px double var(--ink);background:#fff;}
.iq-ledger td{padding:.6rem .8rem;border:0;border-bottom:1px solid #E6ECE8;white-space:nowrap;color:var(--ink);}
.iq-ledger tr:last-child td{border-bottom:0;}
.iq-ledger .num{text-align:right;}
.iq-ledger td.why{white-space:normal;min-width:10.5rem;color:var(--ink-2);}
.iq-ledger td.wrap{white-space:normal;min-width:8rem;}
.iq-ledger tbody tr{animation:iq-slot .4s var(--ease) both;animation-delay:calc(var(--i,0) * 35ms);}
.iq-ledger tbody tr:hover td{background:#F7FAF8;}
.iq-muted{color:var(--ink-3);}
.iq-cur{margin-left:.4rem;font-size:.76rem;color:var(--ink-3);}

/* highlighter stroke on values that failed a check */
.iq-hl{background-image:linear-gradient(100deg,rgb(255 228 92 / 0%) .4%,var(--hl) 2.5%,rgb(255 228 92 / 90%) 96%,rgb(255 228 92 / 0%));
  background-repeat:no-repeat;background-size:0% 78%;background-position:0 60%;padding:0 .25rem;margin:0 -.25rem;border-radius:2px;
  animation:iq-mark .6s var(--ease) forwards;animation-delay:calc(700ms + var(--k,0) * 160ms);}

/* review queue */
.iq-review{display:grid;grid-template-columns:auto 1fr auto;gap:1rem;align-items:center;background:#fff;
  border:1px solid var(--rule);border-left:4px solid var(--red);border-radius:0 6px 6px 0;padding:.85rem 1.1rem;
  margin-bottom:.55rem;animation:iq-slot .4s var(--ease) both;animation-delay:calc(var(--i,0) * 50ms);}
.iq-review.warning{border-left-color:#E0A100;}
.iq-review .f{font-weight:650;color:var(--ink);}
.iq-review .m{color:var(--ink-2);}
.iq-review .w{font-size:.84rem;color:var(--ink-3);white-space:nowrap;}
.iq-empty{background:#fff;border:1px solid var(--rule);border-radius:10px;padding:1.8rem;text-align:center;
  color:var(--green);font-weight:600;animation:iq-rise .4s var(--ease) both;}

/* document view */
.iq-docmeta{display:flex;flex-wrap:wrap;gap:.4rem .9rem;align-items:center;color:var(--ink-2);font-size:.9rem;margin-bottom:.9rem;}
.iq-fields{display:grid;grid-template-columns:auto 1fr;background:#fff;border:1px solid var(--rule);border-radius:10px;
  margin:0 0 1.1rem;animation:iq-rise .45s var(--ease) both;}
.iq-fields dt,.iq-fields dd{margin:0;padding:.5rem 1rem;border-bottom:1px solid #E6ECE8;}
.iq-fields dt{color:var(--ink-2);font-size:.9rem;font-weight:400;}
.iq-fields dd{text-align:right;font-weight:550;color:var(--ink);}
.iq-fields dt.total,.iq-fields dd.total{border-bottom:3px double var(--ink);}
.iq-fields dd.total{font-weight:750;}
.iq-fields .note{display:block;font-weight:500;font-size:.8rem;color:var(--red);margin-top:.15rem;}
.iq-shot{border-radius:4px;overflow:hidden;box-shadow:0 1px 2px rgb(20 33 61 / 8%),0 12px 32px -12px rgb(20 33 61 / 25%);
  animation:iq-rise .5s var(--ease) both;}
.iq-shot img{width:100%;display:block;}

/* ---------- keyframes ---------- */
@keyframes iq-rise{from{opacity:0;translate:0 16px;}}
@keyframes iq-fade{from{opacity:0;}}
@keyframes iq-slot{from{opacity:0;translate:0 6px;}}
@keyframes iq-scan{0%{translate:0 -100%;}100%{translate:0 480%;}}
@keyframes iq-print{from{clip-path:inset(0 100% 0 0);}to{clip-path:inset(0 0 0 0);}}
@keyframes iq-stamp{from{scale:1.6;opacity:0;}to{scale:1;opacity:1;}}
@keyframes iq-spin{to{rotate:360deg;}}
@keyframes iq-settle{0%{scale:.8;}60%{scale:1.08;}100%{scale:1;}}
@keyframes iq-count{from{--iq-n:0;}}
@keyframes iq-mark{to{background-size:100% 78%;}}

/* ---------- responsive and reduced motion ---------- */
@media (max-width:900px){
  .iq-stage{grid-template-columns:minmax(0,1fr) 15rem;}
  .iq-stats{grid-template-columns:repeat(3,minmax(0,1fr));}
  .iq-stat:nth-child(4){border-left:0;}
  .iq-stat:nth-child(n+4){border-top:1px solid var(--rule);}
}
@media (max-width:640px){
  .iq-stage{grid-template-columns:1fr;} .iq-sheet,.iq-caption{display:none;}
  .iq-stats{grid-template-columns:repeat(2,minmax(0,1fr));}
  .iq-stat{border-left:0;border-top:1px solid var(--rule);} .iq-stat:nth-child(-n+2){border-top:0;}
  .iq-stat:nth-child(even){border-left:1px solid var(--rule);}
  .iq-review{grid-template-columns:1fr;gap:.25rem;}
}
@media (prefers-reduced-motion:reduce){
  .stApp *,.stApp *::before,.stApp *::after{animation-duration:.01ms !important;animation-delay:0s !important;
    animation-iteration-count:1 !important;transition-duration:.01ms !important;}
  .iq-hl{background-size:100% 78%;}
}
</style>
"""


# ---------------- helpers ----------------

def money(value: float | None) -> str:
    return "" if value is None else f"{value:,.2f}"


def image_data_uri(image, max_side: int = 900) -> str:
    image = image.copy()
    image.thumbnail((max_side, max_side))
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def chip(status: str, label: str | None = None, settle: bool = False) -> str:
    cls = f"iq-chip {status}" + (" settle" if settle else "")
    return f'<span class="{cls}">{escape(label or STATUS_LABELS.get(status, status))}</span>'


def field_name(field: str) -> str:
    match = re.fullmatch(r"line_items\[(\d+)\]\.(\w+)", field)
    if match:
        return f"Line {int(match[1]) + 1} {match[2].replace('_', ' ')}"
    return dict(HEADER_FIELDS).get(field, field)


def short_issue(result: DocumentResult) -> str:
    """One short sentence for the table; the arithmetic is in the document view."""
    if result.error:
        return "The file could not be read"
    issue = next((i for i in result.issues if i.severity == "error"), None)
    if not issue:
        return ""
    total = next((c for c in result.checks if c.label == "Total" and not c.ok), None)
    if issue.field == "total" and total:
        diff = re.search(r"difference ([+-][\d,.]+)", total.detail)
        return f"Total is off by {diff[1]}" if diff else "Total does not add up"
    if issue.field == "subtotal":
        return "Line items do not add up to the subtotal"
    if issue.field.startswith("line_items"):
        return f"{field_name(issue.field)} does not match qty x price"
    if issue.message == "Missing value":
        return f"{field_name(issue.field)} is missing"
    return issue.message


def errors_by_field(result: DocumentResult) -> set[str]:
    return {i.field for i in result.issues if i.severity == "error"}


# ---------------- tape ----------------

def tape_lines(result: DocumentResult) -> list[dict]:
    inv = result.invoice
    lines: list[dict] = [{"cls": "rule"}]
    if inv is None:
        return lines + [{"l": result.source.upper(), "cls": "head"}, {"l": "COULD NOT READ", "cls": "bad"},
                        {"stamp": "FAILED", "cls": "bad"}]
    checks = {c.label: c for c in result.checks}
    lines.append({"l": (inv.vendor_name or result.source).upper(), "cls": "head"})
    lines.append({"l": inv.invoice_number or "NO NUMBER", "r": inv.invoice_date or ""})
    lines.append({"cls": "gap"})
    if inv.line_items:
        math = checks.get("Line math")
        n = len(inv.line_items)
        lines.append({"l": f"{n} LINE{'' if n == 1 else 'S'}",
                      "r": "" if not math else ("MATH OK" if math.ok else "MATH ERROR"),
                      "cls": "bad" if math and not math.ok else ""})
    amounts = [i.amount for i in inv.line_items]
    base = inv.subtotal if inv.subtotal is not None else (
        round(sum(amounts), 2) if amounts and None not in amounts else None)
    if base is not None:
        sub = checks.get("Lines = subtotal")
        lines.append({"l": "SUBTOTAL", "r": money(base), "cls": "bad" if sub and not sub.ok else ""})
        expected = base
        for field, label, sign in (("tax", "+ TAX", 1), ("shipping", "+ SHIPPING", 1), ("discount", "- DISCOUNT", -1)):
            value = getattr(inv, field)
            if value:
                lines.append({"l": label, "r": money(value)})
                expected += sign * value
        expected = round(expected, 2)
        lines.append({"l": "= EXPECTED", "r": money(expected), "cls": "sum"})
        if inv.total is None:
            lines.append({"l": "PRINTED", "r": "MISSING", "cls": "bad"})
        else:
            lines.append({"l": "PRINTED", "r": money(inv.total)})
            total = checks.get("Total")
            if total and not total.ok:
                diff = inv.total - expected
                lines.append({"l": "DIFFERENCE", "r": f"{'+' if diff > 0 else '-'}{money(abs(diff))}", "cls": "bad"})
    ok = result.status == "verified"
    lines.append({"stamp": "VERIFIED" if ok else "NEEDS REVIEW", "cls": "ok" if ok else "bad"})
    return lines


def tape_items(lines: list[dict], animate: bool, start_ms: int = 0, step_ms: int = 85) -> str:
    out, delay = [], start_ms
    for spec in lines:
        cls = spec.get("cls", "")
        if animate:
            cls += " print"
        style = f' style="--d:{delay}"' if animate else ""
        if "stamp" in spec:
            out.append(f'<li class="stamp {cls}"{style}><span>{escape(spec["stamp"])}</span></li>')
        else:
            left = f'<span class="l">{escape(spec["l"])}</span>' if "l" in spec else ""
            right = f'<span class="r">{escape(spec["r"])}</span>' if "r" in spec else ""
            out.append(f'<li class="{cls.strip()}"{style}>{left}{right}</li>')
        if animate:
            delay += 25 if spec.get("cls") in ("rule", "gap") else step_ms
    return "".join(out)


def tape(items_html: str, short: bool = False) -> str:
    paper = "iq-paper short" if short else "iq-paper"
    return (f'<div class="iq-tape" role="img" aria-label="Verification tape">'
            f'<div class="iq-roll"></div><div class="{paper}"><ol class="iq-lines">{items_html}</ol></div></div>')


# ---------------- page blocks ----------------

HERO = (
    '<div class="iq-hero"><div class="iq-brand"><span class="iq-mark"></span>InvoiceIQ</div>'
    "<h1>Every invoice checked before it reaches your spreadsheet.</h1>"
    "<p>Drop PDFs, scans or phone photos. InvoiceIQ reads each one, does the math, "
    "and hands you an Excel file with every doubtful number marked.</p></div>"
)


def stage(image_uri: str | None, caption: str, tape_html: str, scanning: bool = False) -> str:
    sheet = ""
    if image_uri:
        sheet = (f'<div><div class="iq-sheet{" scanning" if scanning else ""}"><img src="{image_uri}" alt="">'
                 f'<div class="iq-beam"></div></div><div class="iq-caption">{escape(caption)}</div></div>')
    return f'<div class="iq-stage">{sheet}{tape_html}</div>'


def queue(names: list[str], states: list[str], just_settled: int | None = None) -> str:
    rows = []
    for i, (name, state) in enumerate(zip(names, states, strict=True)):
        label = {"waiting": "Waiting", "reading": "Reading"}.get(state)
        active = ' class="active"' if state == "reading" else ""
        rows.append(f'<li{active}><span class="n">{escape(name)}</span>'
                    f"{chip(state, label, settle=i == just_settled)}</li>")
    return f'<ul class="iq-queue" aria-live="polite">{"".join(rows)}</ul>'


def stats(results: list[DocumentResult]) -> str:
    verified = sum(r.status == "verified" for r in results)
    items = sum(len(r.invoice.line_items) for r in results if r.invoice)
    seconds = sum(r.elapsed_s for r in results)

    def stat(label: str, value: int, cls: str = "") -> str:
        return (f'<div class="iq-stat {cls}"><div class="k">{label}</div>'
                f'<div class="v iq-count" style="--to:{value}" aria-label="{value}"></div></div>')

    return ('<div class="iq-stats">' + stat("Documents", len(results)) + stat("Verified", verified, "good")
            + stat("Need review", len(results) - verified, "warn") + stat("Line items", items)
            + f'<div class="iq-stat"><div class="k">Seconds</div><div class="v">{seconds:.1f}</div></div></div>')


def summary_table(results: list[DocumentResult]) -> str:
    rows, k = [], 0
    for i, r in enumerate(results):
        inv = r.invoice
        flags = errors_by_field(r)

        def td(value, field: str | None = None, *, num: bool = False, flags: set[str] = flags) -> str:
            nonlocal k
            text = escape(str(value)) if value not in (None, "") else ""
            cls = ' class="num"' if num else ""
            if not text:
                return f'<td{cls}><span class="iq-muted">—</span></td>'
            if field and field in flags:
                k += 1
                text = f'<span class="iq-hl" style="--k:{k}">{text}</span>'
            return f"<td{cls}>{text}</td>"

        total = money(inv.total) if inv else ""
        total_cell = td(total, "total", num=True)
        if inv and inv.currency and total:
            total_cell = total_cell.replace("</td>", f'<span class="iq-cur">{escape(inv.currency)}</span></td>')
        why = short_issue(r)
        rows.append(
            f'<tr style="--i:{min(i, 15)}"><td>{escape(r.source)}</td><td>{chip(r.status)}</td>'
            + td(inv.vendor_name if inv else None, "vendor_name").replace("<td>", '<td class="wrap">', 1)
            + td(inv.invoice_number if inv else None, "invoice_number")
            + td(inv.invoice_date if inv else None, "invoice_date")
            + total_cell
            + (f'<td class="why">{escape(why)}</td>' if why else '<td class="why"><span class="iq-muted">—</span></td>')
            + "</tr>"
        )
    head = ("<tr><th>File</th><th>Status</th><th>Vendor</th><th>Invoice number</th><th>Date</th>"
            '<th class="num">Total</th><th>What to check</th></tr>')
    return f'<div class="iq-table-wrap"><table class="iq-ledger"><thead>{head}</thead><tbody>{"".join(rows)}</tbody></table></div>'


def items_table(results: list[DocumentResult]) -> str:
    rows, n, k = [], 0, 0
    for r in results:
        if not r.invoice:
            continue
        flags = errors_by_field(r)
        for j, item in enumerate(r.invoice.line_items):
            amount = escape(money(item.amount))
            if f"line_items[{j}].amount" in flags:
                k += 1
                amount = f'<span class="iq-hl" style="--k:{k}">{amount}</span>'
            qty = "" if item.quantity is None else f"{item.quantity:g}"
            rows.append(
                f'<tr style="--i:{min(n, 20)}"><td>{escape(r.source)}</td><td>{escape(r.invoice.invoice_number or "")}</td>'
                f'<td class="num">{j + 1}</td><td>{escape(item.description)}</td><td class="num">{qty}</td>'
                f'<td class="num">{money(item.unit_price)}</td><td class="num">{amount}</td></tr>'
            )
            n += 1
    head = ('<tr><th>File</th><th>Invoice number</th><th class="num">Line</th><th>Description</th>'
            '<th class="num">Qty</th><th class="num">Unit price</th><th class="num">Amount</th></tr>')
    return f'<div class="iq-table-wrap"><table class="iq-ledger"><thead>{head}</thead><tbody>{"".join(rows)}</tbody></table></div>'


def review_list(results: list[DocumentResult]) -> str:
    entries = []
    for r in results:
        if r.error:
            entries.append((r.source, "error", r.error, "File"))
        for issue in r.issues:
            entries.append((r.source, issue.severity, issue.message, field_name(issue.field)))
    if not entries:
        return '<div class="iq-empty">Every document passed every check. Nothing to review.</div>'
    entries.sort(key=lambda e: e[1] != "error")
    return "".join(
        f'<div class="iq-review {sev}" style="--i:{min(i, 15)}"><span class="f">{escape(src)}</span>'
        f'<span class="m">{escape(msg)}</span><span class="w">{escape(field)}</span></div>'
        for i, (src, sev, msg, field) in enumerate(entries)
    )


def doc_meta(r: DocumentResult) -> str:
    parts = [chip(r.status), f"<span>{r.pages} page{'' if r.pages == 1 else 's'}</span>",
             f"<span>{r.elapsed_s} s</span>", f"<span>engine: {escape(r.extractor or 'n/a')}</span>"]
    if r.ocr_confidence is not None:
        parts.append(f"<span>OCR confidence {round(r.ocr_confidence)}%</span>")
    return f'<div class="iq-docmeta">{"".join(parts)}</div>'


def fields_list(r: DocumentResult) -> str:
    inv = r.invoice
    notes: dict[str, list[str]] = {}
    for issue in r.issues:
        notes.setdefault(issue.field, []).append(issue.message)
    flags = errors_by_field(r)
    out = []
    for field, label in HEADER_FIELDS:
        raw = getattr(inv, field) if inv else None
        value = money(raw) if field in MONEY_FIELDS else raw
        cls = ' class="total"' if field == "total" else ""
        if value in (None, ""):
            shown = '<span class="iq-muted">—</span>'
        elif field in flags:
            shown = f'<span class="iq-hl">{escape(str(value))}</span>'
        else:
            shown = escape(str(value))
        note = f'<span class="note">{escape(" ".join(notes[field]))}</span>' if field in notes else ""
        out.append(f"<dt{cls}>{label}</dt><dd{cls}>{shown}{note}</dd>")
    return f'<dl class="iq-fields">{"".join(out)}</dl>'


def key_hint(engine_label: str) -> str:
    return (f'<div class="iq-keyhint">{escape(engine_label)} needs an API key. Paste it above, '
            "or choose <b>Rule-based</b> to try InvoiceIQ without one.</div>")

# st.markdown would end the <style> block at the first blank line: send it as one line.
CSS = re.sub(r"\s*\n\s*", " ", CSS).strip()
