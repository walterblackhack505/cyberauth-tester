"""PDF rendering of assessment reports (ReportLab)."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#0B0F19")
ACCENT = colors.HexColor("#0891B2")
MUTED = colors.HexColor("#64748B")
LINE = colors.HexColor("#E2E8F0")
SEV_COLORS = {
    "critical": colors.HexColor("#B91C1C"), "high": colors.HexColor("#EF4444"),
    "medium": colors.HexColor("#F59E0B"), "low": colors.HexColor("#0EA5E9"), "info": colors.HexColor("#64748B"),
}
MECHANISM_LABELS = {
    "rate_limiting": "Rate limiting", "account_lockout": "Account lockout", "captcha": "CAPTCHA", "mfa": "MFA",
    "throttling": "Login throttling", "error_handling": "Error handling", "session_hardening": "Session hardening",
    "security_headers": "Security headers",
}
STATUS_COLORS = {"passed": colors.HexColor("#16A34A"), "failed": colors.HexColor("#DC2626"),
                 "warning": colors.HexColor("#D97706"), "error": colors.HexColor("#DC2626"),
                 "skipped": MUTED}


def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=ss["Normal"], fontName="Helvetica", fontSize=9.5, leading=13.5,
                          textColor=INK, alignment=TA_LEFT)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=11, textColor=MUTED),
        "title": ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=22, leading=26),
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=14, leading=18,
                             spaceBefore=10, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=11.5, leading=15, spaceAfter=3),
        "label": ParagraphStyle("label", parent=base, fontName="Helvetica-Bold", fontSize=8, leading=10,
                                textColor=MUTED, spaceBefore=5),
        "mono": ParagraphStyle("mono", parent=base, fontName="Courier", fontSize=8, leading=10.5),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.5, leading=11),
    }


def _p(text, style):
    return Paragraph(escape(str(text)), style)


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "CyberAuth Tester · Local lab assessment report · Synthetic data only")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.setStrokeColor(ACCENT)
    canvas.setLineWidth(2)
    canvas.line(18 * mm, A4[1] - 12 * mm, A4[0] - 18 * mm, A4[1] - 12 * mm)
    canvas.restoreState()


def render_pdf(report: dict) -> bytes:
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"CyberAuth report #{report['assessment']['id']}", author="CyberAuth Tester")
    a, s = report["assessment"], report["summary"]
    el: list = []

    el.append(Paragraph("<font color='#0891B2'>CYBERAUTH TESTER</font>", st["label"]))
    el.append(_p("Authentication Security Assessment", st["title"]))
    el.append(Spacer(1, 4))
    el.append(_p(a["name"], st["h2"]))
    el.append(_p(report["scope"]["target"] + ". " + report["scope"]["note"], st["small"]))
    el.append(Spacer(1, 10))

    score = "—" if s["security_score"] is None else f"{s['security_score']}/100"
    meta = [
        ["Security score", score, "Rating", s["rating"]],
        ["Status", a["status"].title(), "Findings", str(s["total_findings"])],
        ["Started", (a["started_at"] or "—")[:19].replace("T", " ") + " UTC", "Duration",
         f"{a['duration_seconds']} s" if a["duration_seconds"] is not None else "—"],
        ["Requests", str(a["total_requests"]), "Avg response",
         f"{a['avg_response_ms']} ms" if a["avg_response_ms"] is not None else "—"],
    ]
    t = Table([[_p(c, st["cell"]) for c in row] for row in meta], colWidths=[30 * mm, 50 * mm, 30 * mm, 64 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    el += [t, Spacer(1, 10)]

    sev_row = [[_p(k.upper(), st["label"]) for k in s["by_severity"]],
               [Paragraph(f"<font size=14><b>{v}</b></font>", st["base"]) for v in s["by_severity"].values()]]
    st_tbl = Table(sev_row, colWidths=[34.8 * mm] * 5)
    style = [("GRID", (0, 0), (-1, -1), 0.5, LINE), ("ALIGN", (0, 0), (-1, -1), "CENTER")]
    for i, k in enumerate(s["by_severity"]):
        style.append(("LINEABOVE", (i, 0), (i, 0), 3, SEV_COLORS[k]))
    st_tbl.setStyle(TableStyle(style))
    el += [_p("Severity breakdown", st["h1"]), st_tbl, Spacer(1, 8)]

    mech = a["profile"]["mechanisms"]
    el.append(_p(f"Lab profile: {a['profile']['name']}", st["h1"]))
    mrows = [[_p(MECHANISM_LABELS.get(k, k.replace("_", " ").title()), st["cell"]),
              Paragraph(f"<font color='{'#16A34A' if v else '#DC2626'}'><b>{'Enabled' if v else 'Disabled'}</b></font>",
                        st["cell"])] for k, v in mech.items()]
    mt = Table(mrows, colWidths=[60 * mm, 30 * mm], hAlign="LEFT")
    mt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, LINE), ("TOPPADDING", (0, 0), (-1, -1), 3),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    el.append(mt)

    el.append(_p("Checks executed", st["h1"]))
    rows = [[_p("Check", st["label"]), _p("Result", st["label"]), _p("Summary", st["label"]), _p("Req.", st["label"])]]
    for c in report["checks"]:
        color = STATUS_COLORS.get(c["status"], MUTED).hexval()[2:]
        rows.append([_p(c["name"], st["cell"]),
                     Paragraph(f"<font color='#{color}'><b>{c['status'].upper()}</b></font>", st["cell"]),
                     _p(c["summary"], st["cell"]), _p(c["requests"], st["cell"])])
    ct = Table(rows, colWidths=[42 * mm, 20 * mm, 100 * mm, 12 * mm], repeatRows=1)
    ct.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9"))]))
    el.append(ct)

    vulns = report["vulnerabilities"]
    if vulns:
        el.append(PageBreak())
        el.append(_p("Vulnerability details", st["h1"]))
    else:
        el.append(_p("No vulnerabilities were identified in this assessment.", st["h2"]))
    for v in vulns:
        sev_c = SEV_COLORS[v["severity"]].hexval()[2:]
        head = Table([[Paragraph(f"<b>{escape(v['id'])} · {escape(v['name'])}</b>", st["h2"]),
                       Paragraph(f"<font color='#{sev_c}'><b>{v['severity'].upper()}</b></font>", st["base"])]],
                     colWidths=[148 * mm, 26 * mm])
        head.setStyle(TableStyle([("LINEBEFORE", (0, 0), (0, 0), 3, SEV_COLORS[v["severity"]]),
                                  ("LEFTPADDING", (0, 0), (0, 0), 6), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        block = [head,
                 Paragraph(f"<b>{escape(v['cwe'])}</b> · {escape(v['owasp'])}", st["small"]),
                 _p("DESCRIPTION", st["label"]), _p(v["description"], st["base"]),
                 _p("EVIDENCE", st["label"])]
        block += [_p(f"• {e}", st["mono"]) for e in v["evidence"]]
        block += [_p("IMPACT", st["label"]), _p(v["impact"], st["base"]),
                  _p("REMEDIATION", st["label"]), _p(v["remediation"], st["base"]), Spacer(1, 12)]
        el.append(KeepTogether(block))

    doc.build(el, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
