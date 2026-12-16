"""Professional PDF renderer for SentinelX SOC incident reports.

Arabic text is shaped with arabic-reshaper and ordered with python-bidi. Lines are
wrapped against the measured shaped width before being handed to ReportLab, which
keeps RTL line order correct even without ReportLab's optional rlbidi package.
"""

from __future__ import annotations

import re
from functools import partial
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services.report_types import NOT_AVAILABLE, ReportDataset, sanitize_text

ACTION_LABELS = {
    "block_ip": "Block IP",
    "block_ip_address": "Block IP",
    "unblock_ip": "Unblock IP",
    "contain_host": "Contain Host",
    "isolate_host": "Isolate Host",
    "investigate_account": "Investigate Account",
    "disable_account": "Disable Account",
    "force_password_reset": "Force Password Reset",
    "reset_password": "Reset Password",
    "kill_process": "Kill Process",
    "quarantine_file": "Quarantine File",
    "close_incident": "Close Incident",
    "notify_analyst": "Notify Analyst",
    "collect_forensics": "Collect Forensics",
}


def action_label(value: str) -> str:
    """Normalize stored action types such as ``recommend_block_ip`` to ``Block IP``."""
    raw = sanitize_text(value).strip()
    key = raw.casefold()
    if key.startswith("recommend_"):
        key = key[len("recommend_") :]
    if key in ACTION_LABELS:
        return ACTION_LABELS[key]
    parts = [part for part in key.split("_") if part]
    if not parts:
        return raw or "—"
    return " ".join(
        "IP" if part in {"ip", "ips"} else ("DNS" if part == "dns" else part.capitalize()) for part in parts
    )


def pluralize(count: int, singular: str, plural: str) -> str:
    return singular if count == 1 else plural


def unique_techniques(dataset: ReportDataset) -> list[str]:
    seen: set[str] = set()
    items: list[str] = []
    for technique in dataset.techniques:
        if technique.technique_id not in seen:
            seen.add(technique.technique_id)
            items.append(f"{technique.technique_id} ({technique.technique_name})")
    return items


def ioc_values(dataset: ReportDataset) -> tuple[list[str], list[str]]:
    ips = sorted(
        {event.src_ip for event in dataset.events if event.src_ip}
        | {ip for incident in dataset.incidents for ip in incident.source_ips if ip}
    )
    users = sorted({event.username for event in dataset.events if event.username})
    return ips, users


PAGE_W, PAGE_H = A4
FRAME_MARGIN_X = 18 * mm
FRAME_MARGIN_TOP = 24 * mm
FRAME_MARGIN_BOTTOM = 20 * mm
CONTENT_W = PAGE_W - 2 * FRAME_MARGIN_X

NAVY = colors.HexColor("#08111F")
NAVY_2 = colors.HexColor("#111C2E")
ACCENT = colors.HexColor("#0D9488")
ACCENT_SOFT = colors.HexColor("#CCFBF1")
INK = colors.HexColor("#0F172A")
MUTED = colors.HexColor("#475569")
SUBTLE = colors.HexColor("#64748B")
LINE = colors.HexColor("#CBD5E1")
SURFACE = colors.HexColor("#F8FAFC")
WHITE = colors.white
CRITICAL = colors.HexColor("#BE123C")
HIGH = colors.HexColor("#B45309")
MEDIUM = colors.HexColor("#A16207")
LOW = colors.HexColor("#0F766E")
SEVERITY_COLORS = {
    "critical": CRITICAL,
    "high": HIGH,
    "medium": MEDIUM,
    "low": LOW,
}

FONT_EN = "Helvetica"
FONT_EN_BOLD = "Helvetica-Bold"
FONT_AR = "SentinelXArabic"
FONT_AR_BOLD = "SentinelXArabic-Bold"

_ASSET_FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def _register_fonts() -> None:
    registered = set(pdfmetrics.getRegisteredFontNames())
    regular = _ASSET_FONT_DIR / "Amiri-Regular.ttf"
    bold = _ASSET_FONT_DIR / "Amiri-Bold.ttf"
    if not regular.exists() or not bold.exists():
        raise RuntimeError(f"Arabic report fonts are missing. Expected bundled fonts in {_ASSET_FONT_DIR}.")
    if FONT_AR not in registered:
        pdfmetrics.registerFont(TTFont(FONT_AR, str(regular)))
    if FONT_AR_BOLD not in registered:
        pdfmetrics.registerFont(TTFont(FONT_AR_BOLD, str(bold)))
    pdfmetrics.registerFontFamily(
        FONT_AR, normal=FONT_AR, bold=FONT_AR_BOLD, italic=FONT_AR, boldItalic=FONT_AR_BOLD
    )


def _has_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" or "\ufb50" <= ch <= "\ufdff" for ch in text)


def _shape(text: str) -> str:
    if not text:
        return ""
    return get_display(arabic_reshaper.reshape(str(text)))


def _width(text: str, font: str, size: float) -> float:
    return pdfmetrics.stringWidth(text, font, size)


def _wrap_arabic(text: str, font: str, size: float, max_width: float) -> str:
    """Wrap logical Arabic text, shaping each finished line for visual ordering."""
    words = re.sub(r"\s+", " ", sanitize_text(text or "")).strip().split(" ")
    if not words or words == [""]:
        return ""
    lines: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        if current and _width(_shape(candidate), font, size) > max_width:
            lines.append(_shape(" ".join(current)))
            current = [word]
        else:
            current.append(word)
    if current:
        lines.append(_shape(" ".join(current)))
    return "<br/>".join(escape(line) for line in lines)


def _arabic_paragraph(
    text: str,
    style: ParagraphStyle,
    max_width: float,
) -> Paragraph:
    font = style.fontName or FONT_AR
    size = style.fontSize or 9
    return Paragraph(_wrap_arabic(text, font, size, max_width), style)


def _safe(value: object) -> str:
    if value is None or value == "":
        return "—"
    return escape(sanitize_text(value))


def _fmt_dt(value) -> str:
    return value.strftime("%Y-%m-%d %H:%M UTC")


def _short_id(value) -> str:
    return str(value)[:8].upper()


def _severity_label(value: str, lang: str) -> str:
    if lang == "ar":
        return {
            "critical": "حرج",
            "high": "عالٍ",
            "medium": "متوسط",
            "low": "منخفض",
        }.get(value.casefold(), value)
    return value.title()


def _status_label(value: str, lang: str) -> str:
    if lang == "ar":
        return {
            "open": "مفتوح",
            "investigating": "قيد التحقيق",
            "pending_approval": "بانتظار الموافقة",
            "contained": "محتوى",
            "closed": "مغلق",
        }.get(value.casefold(), value)
    return value.replace("_", " ").title()


def _priority_label(value: str, lang: str) -> str:
    if lang == "ar":
        return {
            "low": "منخفضة",
            "medium": "متوسطة",
            "high": "عالية",
            "critical": "حرجة",
        }.get(value.casefold(), value)
    return value.title()


def _approval_label(value: str, lang: str) -> str:
    if lang == "ar":
        return {
            "pending": "معلّق",
            "approved": "موافق عليه",
            "rejected": "مرفوض",
        }.get(value.casefold(), value)
    return value.title()


LABELS = {
    "en": {
        "part": "Security Incident Report",
        "overview": "Report overview",
        "executive": "Executive summary",
        "incidents": "Incident overview",
        "landscape": "Threat landscape",
        "timeline": "Security event timeline",
        "techniques": "MITRE ATT&CK techniques",
        "actions": "Response actions",
        "recommendations": "Recommendations",
        "methodology": "Methodology and data sources",
        "incident_details": "Incident details",
        "severity": "Severity",
        "count": "Count",
        "share": "Share",
        "id": "ID",
        "title": "Title",
        "risk": "Risk score",
        "status": "Status",
        "events": "Events",
        "period": "Reporting period",
        "generated": "Generated",
        "scope": "Scope",
        "language": "Language",
        "classification": "Classification",
        "report_id": "Report ID",
        "data_sources": "Log sources",
        "top_ips": "Top source IPs",
        "top_rules": "Top detection rules",
        "rule": "Rule",
        "description": "Description",
        "src_ip": "Source IP",
        "source": "Source",
        "username": "User",
        "time": "Time (UTC)",
        "level": "Level",
        "tactic": "Tactic",
        "technique": "Technique",
        "confidence": "Confidence",
        "action": "Action",
        "priority": "Priority",
        "approval": "Approval",
        "first_seen": "First seen",
        "last_seen": "Last seen",
        "summary": "Summary",
        "event_count": "Correlated events",
        "source_ips": "Source IPs",
        "technique_ids": "Technique IDs",
        "incident_id": "Incident ID",
        "technique_id": "Technique ID",
        "timeline_order": "Timeline order: reverse chronological (newest events first).",
        "sec_severity_dist": "Severity distribution",
        "sec_evidence": "Evidence and chain of custody",
        "sec_iocs": "Indicators of compromise",
        "sec_assets": "Affected assets and identities",
        "sec_detection": "Detection coverage and gaps",
        "sec_limitations": "Limitations and appendix",
        "ioc_ips": "Source IPs",
        "ioc_users": "Usernames",
        "compromise_finding": "Likely compromise detected: risk score includes a +30 escalation bonus and host containment is recommended.",
        "no_data": "No incidents matched the selected filters. The report was generated successfully and records this outcome.",
        "no_events": "No security events were available for the selected period.",
        "no_techniques": "No MITRE ATT&CK techniques were recorded for the selected incidents.",
        "no_actions": "No response actions were recorded for the selected incidents.",
        "truncated": "Only the most recent records are shown in this report.",
        "kpi_incidents": "Incidents",
        "kpi_events": "Security events",
        "kpi_critical": "Critical",
        "kpi_high": "High",
        "kpi_open": "Open incidents",
        "kpi_avg_risk": "Average risk",
        "kpi_techniques": "Techniques",
        "kpi_actions": "Response actions",
        "recommendation_1": "Validate and contain critical and high-severity incidents first, confirming scope and affected identities before closing.",
        "recommendation_2": "Review authentication logs and the highest-volume source IPs for repeated failures, impossible travel, or unauthorized access.",
        "recommendation_3": "Keep evidence, timestamps, and response approvals linked to each incident for audit and post-incident review.",
        "recommendation_4": "Tune detection rules and automation coverage using the observed ATT&CK techniques and log sources in this report.",
        "methodology_1": "The report aggregates normalized security events, incident correlation records, AI investigation findings, and response actions stored in SentinelX AI at generation time.",
        "methodology_2": "Counts reflect the available telemetry for the selected period and filters. A missing detection does not prove that no activity occurred.",
        "methodology_3": "Reports are generated read-only and do not execute containment, blocking, or other response actions.",
        "end": "End of report",
        "bilingual_part": "Arabic version follows",
        "english_part": "English version",
    },
    "ar": {
        "part": "تقرير الحوادث الأمنية",
        "overview": "نظرة عامة على التقرير",
        "executive": "الملخص التنفيذي",
        "incidents": "نظرة عامة على الحوادث",
        "landscape": "المشهد العام للتهديدات",
        "timeline": "الجدول الزمني للأحداث الأمنية",
        "techniques": "تقنيات MITRE ATT&CK",
        "actions": "إجراءات الاستجابة",
        "recommendations": "التوصيات",
        "methodology": "المنهجية ومصادر البيانات",
        "incident_details": "تفاصيل الحادث",
        "severity": "الخطورة",
        "count": "العدد",
        "share": "النسبة",
        "id": "المعرّف",
        "title": "العنوان",
        "risk": "درجة الخطورة",
        "status": "الحالة",
        "events": "الأحداث",
        "period": "فترة التقرير",
        "generated": "تاريخ الإنشاء",
        "scope": "النطاق",
        "language": "اللغة",
        "classification": "التصنيف",
        "report_id": "معرّف التقرير",
        "data_sources": "مصادر السجلات",
        "top_ips": "أعلى عناوين IP المصدر",
        "top_rules": "أكثر قواعد الكشف تكراراً",
        "rule": "القاعدة",
        "description": "الوصف",
        "src_ip": "عنوان IP المصدر",
        "source": "المصدر",
        "username": "المستخدم",
        "time": "الوقت (UTC)",
        "level": "المستوى",
        "tactic": "التكتيك",
        "technique": "التقنية",
        "confidence": "الثقة",
        "action": "الإجراء",
        "priority": "الأولوية",
        "approval": "الموافقة",
        "first_seen": "أول ظهور",
        "last_seen": "آخر ظهور",
        "summary": "الملخص",
        "event_count": "الأحداث المرتبطة",
        "source_ips": "عناوين IP المصدر",
        "technique_ids": "معرّفات التقنيات",
        "incident_id": "معرّف الحادث",
        "technique_id": "معرّف التقنية",
        "timeline_order": "ترتيب الجدول الزمني: عكسي زمنياً (الأحدث أولاً).",
        "sec_severity_dist": "توزيع الخطورة",
        "sec_evidence": "الأدلة وسلسلة الحفظ",
        "sec_iocs": "مؤشرات الاختراق",
        "sec_assets": "الأصول والهويات المتأثرة",
        "sec_detection": "تغطية الكشف والفجوات",
        "sec_limitations": "القيود والملاحق",
        "ioc_ips": "عناوين IP المصدر",
        "ioc_users": "أسماء المستخدمين",
        "compromise_finding": "تم رصد اختراق محتمل: تتضمن درجة الخطورة زيادة تصعيدية +30 ويوصى باحتواء المضيف.",
        "no_data": "لا توجد حوادث مطابقة للفلاتر المحددة. تم إنشاء التقرير بنجاح ويسجل هذه النتيجة.",
        "no_events": "لا توجد أحداث أمنية متاحة للفترة المحددة.",
        "no_techniques": "لم يتم تسجيل تقنيات MITRE ATT&CK للحوادث المحددة.",
        "no_actions": "لم يتم تسجيل إجراءات استجابة للحوادث المحددة.",
        "truncated": "يعرض هذا التقرير أحدث السجلات فقط.",
        "kpi_incidents": "الحوادث",
        "kpi_events": "الأحداث الأمنية",
        "kpi_critical": "الحرجة",
        "kpi_high": "العالية",
        "kpi_open": "الحوادث المفتوحة",
        "kpi_avg_risk": "متوسط الخطورة",
        "kpi_techniques": "التقنيات",
        "kpi_actions": "إجراءات الاستجابة",
        "recommendation_1": "التحقق من الحوادث الحرجة والعالية واحتوائها أولاً، وتأكيد النطاق والهويات المتأثرة قبل الإغلاق.",
        "recommendation_2": "مراجعة سجلات المصادقة وأعلى عناوين IP المصدر بحثاً عن محاولات متكررة أو وصول غير مصرح به.",
        "recommendation_3": "الاحتفاظ بالأدلة والطوابع الزمنية وموافقات الاستجابة مرتبطة بكل حادث لأغراض التدقيق والمراجعة اللاحقة.",
        "recommendation_4": "ضبط قواعد الكشف وتغطية الأتمتة باستخدام تقنيات ATT&CK ومصادر السجلات الواردة في هذا التقرير.",
        "methodology_1": "يجمع التقرير الأحداث الأمنية الموحدة وسجلات ارتباط الحوادث ونتائج التحقيق بالذكاء الاصطناعي وإجراءات الاستجابة المخزنة في SentinelX AI وقت الإنشاء.",
        "methodology_2": "تعكس الأرقام البيانات المتاحة للفترة والفلاتر المحددة. غياب الكشف لا يثبت عدم حدوث النشاط.",
        "methodology_3": "يتم إنشاء التقارير للقراءة فقط ولا ينفذ التقرير أي احتواء أو حظر أو إجراء استجابة.",
        "end": "نهاية التقرير",
        "bilingual_part": "النسخة العربية",
        "english_part": "English version",
    },
}


def _labels(lang: str) -> dict[str, str]:
    return LABELS["ar" if lang == "ar" else "en"]


def _styles(lang: str) -> dict[str, ParagraphStyle]:
    ar = lang == "ar"
    body_font = FONT_AR if ar else FONT_EN
    bold_font = FONT_AR_BOLD if ar else FONT_EN_BOLD
    align = TA_RIGHT if ar else TA_LEFT
    return {
        "body": ParagraphStyle(
            "body",
            fontName=body_font,
            fontSize=9.2,
            leading=14,
            textColor=INK,
            alignment=align,
            spaceAfter=5,
        ),
        "body_small": ParagraphStyle(
            "body_small",
            fontName=body_font,
            fontSize=8,
            leading=11.5,
            textColor=MUTED,
            alignment=align,
        ),
        "h1": ParagraphStyle(
            "h1",
            fontName=bold_font,
            fontSize=17,
            leading=22,
            textColor=NAVY,
            alignment=align,
            spaceAfter=5,
        ),
        "h2": ParagraphStyle(
            "h2",
            fontName=bold_font,
            fontSize=12.5,
            leading=17,
            textColor=ACCENT,
            alignment=align,
            spaceBefore=10,
            spaceAfter=5,
        ),
        "h3": ParagraphStyle(
            "h3",
            fontName=bold_font,
            fontSize=10.2,
            leading=14,
            textColor=NAVY,
            alignment=align,
            spaceBefore=5,
            spaceAfter=3,
        ),
        "table_header": ParagraphStyle(
            "table_header",
            fontName=bold_font,
            fontSize=7.5,
            leading=10,
            textColor=WHITE,
            alignment=TA_CENTER,
        ),
        "table_cell": ParagraphStyle(
            "table_cell",
            fontName=body_font,
            fontSize=7.5,
            leading=10.5,
            textColor=INK,
            alignment=align,
        ),
        "table_cell_center": ParagraphStyle(
            "table_cell_center",
            fontName=body_font,
            fontSize=7.5,
            leading=10.5,
            textColor=INK,
            alignment=TA_CENTER,
        ),
        "table_cell_small": ParagraphStyle(
            "table_cell_small",
            fontName=body_font,
            fontSize=7,
            leading=9.5,
            textColor=MUTED,
            alignment=align,
        ),
        "kpi_value": ParagraphStyle(
            "kpi_value",
            fontName=bold_font,
            fontSize=19,
            leading=23,
            textColor=NAVY,
            alignment=TA_CENTER,
        ),
        "kpi_label": ParagraphStyle(
            "kpi_label",
            fontName=body_font,
            fontSize=7.5,
            leading=10,
            textColor=MUTED,
            alignment=TA_CENTER,
        ),
        "cover_brand": ParagraphStyle(
            "cover_brand",
            fontName=FONT_EN_BOLD,
            fontSize=12,
            leading=15,
            textColor=ACCENT,
            alignment=TA_LEFT,
        ),
        "cover_title": ParagraphStyle(
            "cover_title",
            fontName=FONT_EN_BOLD,
            fontSize=27,
            leading=33,
            textColor=WHITE,
            alignment=TA_LEFT,
            spaceAfter=8,
        ),
        "cover_ar_title": ParagraphStyle(
            "cover_ar_title",
            fontName=FONT_AR_BOLD,
            fontSize=23,
            leading=32,
            textColor=WHITE,
            alignment=TA_RIGHT,
            spaceAfter=8,
        ),
        "cover_sub": ParagraphStyle(
            "cover_sub",
            fontName=FONT_EN,
            fontSize=11,
            leading=16,
            textColor=colors.HexColor("#CBD5E1"),
            alignment=TA_LEFT,
        ),
        "cover_meta_label": ParagraphStyle(
            "cover_meta_label",
            fontName=FONT_EN,
            fontSize=7.5,
            leading=10,
            textColor=colors.HexColor("#94A3B8"),
            alignment=TA_LEFT,
        ),
        "cover_meta_value": ParagraphStyle(
            "cover_meta_value",
            fontName=FONT_EN_BOLD,
            fontSize=8.5,
            leading=12,
            textColor=WHITE,
            alignment=TA_LEFT,
        ),
        "cover_footer": ParagraphStyle(
            "cover_footer",
            fontName=FONT_EN,
            fontSize=7.5,
            leading=10,
            textColor=colors.HexColor("#94A3B8"),
            alignment=TA_LEFT,
        ),
    }


def _heading(text: str, style: ParagraphStyle, lang: str) -> Paragraph:
    text = sanitize_text(text)
    if lang == "ar" and _has_arabic(text):
        return _arabic_paragraph(text, style, CONTENT_W)
    return Paragraph(escape(text), style)


def _body(text: str, style: ParagraphStyle, lang: str) -> Paragraph:
    text = sanitize_text(text)
    if lang == "ar" and _has_arabic(text):
        return _arabic_paragraph(text, style, CONTENT_W)
    return Paragraph(escape(text), style)


def _cell(
    value: object,
    style: ParagraphStyle,
    lang: str,
    width: float,
) -> Paragraph:
    text = sanitize_text(value) if value is not None and value != "" else "—"
    if lang == "ar" and _has_arabic(text):
        return _arabic_paragraph(text, style, max(10, width - 10))
    if lang == "ar":
        # Arabic section: keep Latin telemetry readable but use the Arabic font.
        return Paragraph(escape(text), style)
    return Paragraph(escape(text), style)


def _table_style(header_bg: colors.Color = NAVY_2) -> TableStyle:
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), header_bg),
            ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
            ("FONTNAME", (0, 0), (-1, 0), FONT_EN_BOLD),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), 0.35, LINE),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, SURFACE]),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
    )


def _table(
    header: list[str],
    rows: list[list[object]],
    widths: list[float],
    lang: str,
    *,
    styles: dict[str, ParagraphStyle],
    repeat: bool = True,
    header_bg: colors.Color = NAVY_2,
) -> LongTable:
    header_cells = [
        _cell(item, styles["table_header"], lang, widths[index]) for index, item in enumerate(header)
    ]
    data: list[list[object]] = [header_cells]
    for row in rows:
        cells = []
        for index, value in enumerate(row):
            cell_style = styles["table_cell"]
            if isinstance(value, Paragraph):
                cells.append(value)
                continue
            cells.append(_cell(value, cell_style, lang, widths[index]))
        data.append(cells)
    table = LongTable(data, colWidths=widths, repeatRows=1 if repeat else 0, hAlign="LEFT")
    table.setStyle(_table_style(header_bg))
    return table


def _section_heading(number: str, label: str, lang: str, styles: dict[str, ParagraphStyle]) -> KeepTogether:
    text = f"{number}. {label}"
    return KeepTogether(
        [
            _heading(text, styles["h2"], lang),
            HRFlowable(width="100%", thickness=0.6, color=LINE, spaceBefore=0, spaceAfter=6),
        ]
    )


def _summary_narrative(dataset: ReportDataset, lang: str) -> str:
    s = dataset.summary
    techs = unique_techniques(dataset)
    tech_word = pluralize(s.techniques, "Technique", "Techniques")
    tech_detail = f" — {', '.join(techs)}" if techs else ""
    actions_total = len(dataset.actions)
    approved = sum(1 for a in dataset.actions if a.approval_status.casefold() == "approved")
    pending = sum(1 for a in dataset.actions if a.approval_status.casefold() == "pending")
    rejected = sum(1 for a in dataset.actions if a.approval_status.casefold() == "rejected")
    compromised = [item for item in dataset.incidents if item.likely_compromise]
    if lang == "ar":
        if s.incidents == 0:
            base = f"خلال فترة التقرير، حللت المنصة {s.events} حدثاً أمنياً. لم تطابق أي حادثة الفلاتر المحددة."
        else:
            base = (
                f"خلال فترة التقرير، حللت المنصة {s.events} حدثاً أمنياً وربطت {s.incidents} حادثة. "
                f"توزيع الخطورة: {s.critical} حرجة، {s.high} عالية، {s.medium} متوسطة، {s.low} منخفضة. "
                f"متوسط درجة الخطورة {s.avg_risk_score}، ولا يزال {s.open_incidents} حادثة مفتوحة."
            )
        extra = (
            f" تغطية التقنيات: {s.techniques} {tech_word}{tech_detail}."
            f" إجراءات الاستجابة: {actions_total} إجراء ({approved} موافق عليه، {pending} معلّق، {rejected} مرفوض)."
            " الإجراءات المعتمدة فقط مصرّح بتنفيذها؛ الإجراءات المعلّقة تتطلب موافقة محلل."
        )
        if compromised:
            extra += f" تم رصد اختراق محتمل في {len(compromised)} حادثة مع زيادة تصعيدية +30 في درجة الخطورة."
        return base + extra
    event_word = pluralize(s.events, "security event", "security events")
    incident_word = pluralize(s.incidents, "incident", "incidents")
    if s.incidents == 0:
        base = (
            f"Between {_fmt_dt(dataset.period_start)} and {_fmt_dt(dataset.period_end)}, "
            f"SentinelX AI analyzed {s.events} {event_word}. No incidents matched the selected filters."
        )
    else:
        base = (
            f"Between {_fmt_dt(dataset.period_start)} and {_fmt_dt(dataset.period_end)}, "
            f"SentinelX AI analyzed {s.events} {event_word} and correlated them into {s.incidents} {incident_word}. "
            f"Severity distribution: {s.critical} critical, {s.high} high, {s.medium} medium, {s.low} low. "
            f"The average risk score is {s.avg_risk_score}, and {s.open_incidents} "
            f"{pluralize(s.open_incidents, 'incident remains', 'incidents remain')} open."
        )
    action_word = pluralize(actions_total, "response action", "response actions")
    extra = (
        f" Technique coverage: {s.techniques} {tech_word}{tech_detail}."
        f" Response actions: {actions_total} {action_word} recorded "
        f"({approved} approved, {pending} pending, {rejected} rejected). "
        "Only approved actions are authorized for execution; pending actions require analyst approval."
    )
    if compromised:
        extra += (
            f" Likely compromise detected in {len(compromised)} "
            f"{pluralize(len(compromised), 'incident', 'incidents')} with a +30 risk score escalation bonus."
        )
    return base + extra


def _kpi_table(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> Table:
    s = dataset.summary
    labels = _labels(lang)
    values = [
        (s.incidents, labels["kpi_incidents"]),
        (s.events, labels["kpi_events"]),
        (s.critical, labels["kpi_critical"]),
        (s.high, labels["kpi_high"]),
        (s.open_incidents, labels["kpi_open"]),
        (s.avg_risk_score, labels["kpi_avg_risk"]),
        (s.techniques, labels["kpi_techniques"]),
        (s.response_actions, labels["kpi_actions"]),
    ]
    top = [Paragraph(escape(str(value)), styles["kpi_value"]) for value, _ in values]
    bottom = [_cell(label, styles["kpi_label"], lang, CONTENT_W / 4) for _, label in values]
    rows = [top[:4], bottom[:4], top[4:], bottom[4:]]
    table = Table(rows, colWidths=[CONTENT_W / 4] * 4, hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), SURFACE),
                ("BOX", (0, 0), (-1, -1), 0.5, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _severity_table(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> Table:
    s = dataset.summary
    labels = _labels(lang)
    total = max(1, s.incidents)
    rows = []
    for key in ("critical", "high", "medium", "low"):
        count = getattr(s, key)
        rows.append(
            [
                _cell(_severity_label(key, lang), styles["table_cell"], lang, 55 * mm),
                _cell(str(count), styles["table_cell_center"], lang, 25 * mm),
                _cell(f"{round(count / total * 100)}%", styles["table_cell_center"], lang, 25 * mm),
            ]
        )
    table = _table(
        [labels["severity"], labels["count"], labels["share"]],
        rows,
        [75 * mm, 35 * mm, CONTENT_W - 110 * mm],
        lang,
        styles=styles,
    )
    for index, key in enumerate(("critical", "high", "medium", "low"), start=1):
        table.setStyle(TableStyle([("TEXTCOLOR", (0, index), (0, index), SEVERITY_COLORS[key])]))
    return table


def _incident_table(
    dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]
) -> LongTable | Paragraph:
    labels = _labels(lang)
    if not dataset.incidents:
        return _body(labels["no_data"], styles["body"], lang)
    rows = []
    for incident in dataset.incidents:
        rows.append(
            [
                _cell(_short_id(incident.id), styles["table_cell_center"], lang, 20 * mm),
                _cell(incident.title, styles["table_cell"], lang, 78 * mm),
                _cell(_severity_label(incident.severity, lang), styles["table_cell_center"], lang, 22 * mm),
                _cell(str(incident.risk_score), styles["table_cell_center"], lang, 18 * mm),
                _cell(_status_label(incident.status, lang), styles["table_cell"], lang, 22 * mm),
                _cell(str(incident.event_count), styles["table_cell_center"], lang, 14 * mm),
            ]
        )
    return _table(
        [
            labels["id"],
            labels["title"],
            labels["severity"],
            labels["risk"],
            labels["status"],
            labels["events"],
        ],
        rows,
        [20 * mm, 78 * mm, 22 * mm, 18 * mm, 22 * mm, 14 * mm],
        lang,
        styles=styles,
    )


def _incident_details(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> list:
    labels = _labels(lang)
    story: list = []
    for incident in dataset.incidents[:12]:
        story.append(
            _heading(
                f"{labels['incident_details']} — {_short_id(incident.id)}",
                styles["h3"],
                lang,
            )
        )
        meta_rows = [
            [
                _cell(labels["severity"], styles["table_cell_small"], lang, 43 * mm),
                _cell(_severity_label(incident.severity, lang), styles["table_cell"], lang, 43 * mm),
                _cell(labels["risk"], styles["table_cell_small"], lang, 43 * mm),
                _cell(str(incident.risk_score), styles["table_cell"], lang, 43 * mm),
            ],
            [
                _cell(labels["status"], styles["table_cell_small"], lang, 43 * mm),
                _cell(_status_label(incident.status, lang), styles["table_cell"], lang, 43 * mm),
                _cell(labels["confidence"], styles["table_cell_small"], lang, 43 * mm),
                _cell(f"{incident.confidence_score:.0%}", styles["table_cell"], lang, 43 * mm),
            ],
            [
                _cell(labels["first_seen"], styles["table_cell_small"], lang, 43 * mm),
                _cell(_fmt_dt(incident.first_seen_at), styles["table_cell"], lang, 43 * mm),
                _cell(labels["last_seen"], styles["table_cell_small"], lang, 43 * mm),
                _cell(_fmt_dt(incident.last_seen_at), styles["table_cell"], lang, 43 * mm),
            ],
            [
                _cell(labels["source_ips"], styles["table_cell_small"], lang, 43 * mm),
                _cell(", ".join(incident.source_ips) or "—", styles["table_cell"], lang, 43 * mm),
                _cell(labels["technique_ids"], styles["table_cell_small"], lang, 43 * mm),
                _cell(", ".join(incident.techniques) or "—", styles["table_cell"], lang, 43 * mm),
            ],
        ]
        meta = Table(meta_rows, colWidths=[CONTENT_W / 4] * 4, hAlign="LEFT")
        meta.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), SURFACE),
                    ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                    ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E8F0")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.extend([meta, Spacer(1, 3)])
        if incident.summary:
            story.append(_body(incident.summary, styles["body_small"], lang))
        story.append(Spacer(1, 4))
    if len(dataset.incidents) > 12:
        story.append(_body(labels["truncated"], styles["body_small"], lang))
    return story


def _landscape(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> list:
    labels = _labels(lang)
    story: list = []
    story.append(_body(", ".join(dataset.summary.log_sources) or "—", styles["body_small"], lang))
    story.append(Spacer(1, 4))
    story.append(_heading(labels["top_ips"], styles["h3"], lang))
    if dataset.summary.top_source_ips:
        story.append(
            _table(
                [labels["src_ip"], labels["count"]],
                [
                    [_cell(ip, styles["table_cell"], lang, 55 * mm), str(count)]
                    for ip, count in dataset.summary.top_source_ips
                ],
                [65 * mm, 25 * mm],
                lang,
                styles=styles,
            )
        )
    else:
        story.append(_body("—", styles["body_small"], lang))
    story.append(Spacer(1, 6))
    story.append(_heading(labels["top_rules"], styles["h3"], lang))
    if dataset.summary.top_rules:
        story.append(
            _table(
                [labels["rule"], labels["description"], labels["count"]],
                [
                    [
                        _cell(rule_id, styles["table_cell_center"], lang, 22 * mm),
                        _cell(description, styles["table_cell"], lang, 118 * mm),
                        _cell(str(count), styles["table_cell_center"], lang, 16 * mm),
                    ]
                    for rule_id, description, count in dataset.summary.top_rules
                ],
                [22 * mm, 130 * mm, 22 * mm],
                lang,
                styles=styles,
            )
        )
    else:
        story.append(_body("—", styles["body_small"], lang))
    return story


def _timeline(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> list:
    labels = _labels(lang)
    if not dataset.events:
        return [_body(labels["no_events"], styles["body"], lang)]
    rows = []
    for event in dataset.events[:80]:
        rows.append(
            [
                _cell(_fmt_dt(event.occurred_at)[:16], styles["table_cell_small"], lang, 27 * mm),
                _cell(_short_id(event.rule_id), styles["table_cell_center"], lang, 14 * mm),
                _cell(event.description, styles["table_cell"], lang, 71 * mm),
                _cell(event.source, styles["table_cell"], lang, 20 * mm),
                _cell(event.src_ip or "—", styles["table_cell"], lang, 25 * mm),
                _cell(event.username or "—", styles["table_cell"], lang, 17 * mm),
            ]
        )
    story: list = [
        _body(labels["timeline_order"], styles["body_small"], lang),
        Spacer(1, 3),
        _table(
            [
                labels["time"],
                labels["rule"],
                labels["description"],
                labels["source"],
                labels["src_ip"],
                labels["username"],
            ],
            rows,
            [27 * mm, 14 * mm, 71 * mm, 20 * mm, 25 * mm, 17 * mm],
            lang,
            styles=styles,
        ),
    ]
    if len(dataset.events) > 80:
        story.append(Spacer(1, 4))
        story.append(_body(labels["truncated"], styles["body_small"], lang))
    return story


def _techniques(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> list:
    labels = _labels(lang)
    if not dataset.techniques:
        return [_body(labels["no_techniques"], styles["body"], lang)]
    rows = [
        [
            _cell(_short_id(item.incident_id), styles["table_cell_center"], lang, 18 * mm),
            _cell(item.tactic, styles["table_cell"], lang, 35 * mm),
            _cell(item.technique_name, styles["table_cell"], lang, 65 * mm),
            _cell(item.technique_id, styles["table_cell_center"], lang, 20 * mm),
            _cell(f"{item.confidence:.0%}", styles["table_cell_center"], lang, 18 * mm),
        ]
        for item in dataset.techniques[:60]
    ]
    return [
        _table(
            [
                labels["incident_id"],
                labels["tactic"],
                labels["technique"],
                labels["technique_id"],
                labels["confidence"],
            ],
            rows,
            [20 * mm, 32 * mm, 76 * mm, 26 * mm, 20 * mm],
            lang,
            styles=styles,
        )
    ]


def _actions(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> list:
    labels = _labels(lang)
    if not dataset.actions:
        return [_body(labels["no_actions"], styles["body"], lang)]
    rows = [
        [
            _cell(action_label(item.action_type), styles["table_cell"], lang, 34 * mm),
            _cell(_priority_label(item.priority, lang), styles["table_cell_center"], lang, 22 * mm),
            _cell(_approval_label(item.approval_status, lang), styles["table_cell_center"], lang, 26 * mm),
            _cell(item.description, styles["table_cell"], lang, 92 * mm),
        ]
        for item in dataset.actions[:60]
    ]
    return [
        _table(
            [labels["action"], labels["priority"], labels["approval"], labels["description"]],
            rows,
            [34 * mm, 22 * mm, 26 * mm, 92 * mm],
            lang,
            styles=styles,
        )
    ]


def _recommendations(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> list:
    labels = _labels(lang)
    recommendations = [
        labels["recommendation_1"],
        labels["recommendation_2"],
        labels["recommendation_3"],
        labels["recommendation_4"],
    ]
    if dataset.summary.critical + dataset.summary.high == 0 and dataset.summary.incidents:
        recommendations[0] = (
            "Continue monitoring the selected scope and validate that existing detections remain effective."
            if lang == "en"
            else "استمر في مراقبة النطاق المحدد وتحقق من استمرار فعالية قواعد الكشف الحالية."
        )
    story: list = []
    for index, text in enumerate(recommendations, start=1):
        prefix = f"{index}. "
        paragraph_text = prefix + text
        if lang == "ar":
            story.append(_arabic_paragraph(paragraph_text, styles["body"], CONTENT_W))
        else:
            story.append(Paragraph(escape(paragraph_text), styles["body"]))
    return story


def _methodology(dataset: ReportDataset, lang: str, styles: dict[str, ParagraphStyle]) -> list:
    labels = _labels(lang)
    sources = ", ".join(dataset.summary.log_sources) or "—"
    rows = [
        [
            _cell(labels["report_id"], styles["table_cell_small"], lang, 44 * mm),
            _cell(str(dataset.report_id), styles["table_cell"], lang, 130 * mm),
        ],
        [
            _cell(labels["generated"], styles["table_cell_small"], lang, 44 * mm),
            _cell(_fmt_dt(dataset.generated_at), styles["table_cell"], lang, 130 * mm),
        ],
        [
            _cell(labels["period"], styles["table_cell_small"], lang, 44 * mm),
            _cell(
                f"{_fmt_dt(dataset.period_start)} — {_fmt_dt(dataset.period_end)}",
                styles["table_cell"],
                lang,
                130 * mm,
            ),
        ],
        [
            _cell(labels["scope"], styles["table_cell_small"], lang, 44 * mm),
            _cell(dataset.scope.title(), styles["table_cell"], lang, 130 * mm),
        ],
        [
            _cell(labels["data_sources"], styles["table_cell_small"], lang, 44 * mm),
            _cell(sources, styles["table_cell"], lang, 130 * mm),
        ],
        [
            _cell(labels["classification"], styles["table_cell_small"], lang, 44 * mm),
            _cell(
                dataset.classification_ar if lang == "ar" else dataset.classification,
                styles["table_cell"],
                lang,
                130 * mm,
            ),
        ],
    ]
    meta = Table(rows, colWidths=[44 * mm, CONTENT_W - 44 * mm], hAlign="LEFT")
    meta.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), SURFACE),
                ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story: list = [meta, Spacer(1, 8)]
    for key in ("methodology_1", "methodology_2", "methodology_3"):
        story.append(_body(labels[key], styles["body_small"], lang))
    return story


def _build_language_sections(
    dataset: ReportDataset,
    lang: str,
    styles: dict[str, ParagraphStyle],
) -> list:
    labels = _labels(lang)
    story: list = []
    if lang == "ar":
        story.append(_arabic_paragraph(labels["part"], styles["h1"], CONTENT_W))
        story.append(HRFlowable(width="100%", thickness=1.2, color=ACCENT, spaceBefore=2, spaceAfter=8))
    else:
        story.append(_heading(labels["part"], styles["h1"], lang))
        story.append(HRFlowable(width="100%", thickness=1.2, color=ACCENT, spaceBefore=2, spaceAfter=8))
    meta_rows = [
        [
            _cell(labels["generated"], styles["table_cell_small"], lang, 32 * mm),
            _cell(_fmt_dt(dataset.generated_at), styles["table_cell"], lang, CONTENT_W - 32 * mm),
        ],
        [
            _cell(labels["period"], styles["table_cell_small"], lang, 32 * mm),
            _cell(
                f"{_fmt_dt(dataset.period_start)} — {_fmt_dt(dataset.period_end)}",
                styles["table_cell"],
                lang,
                CONTENT_W - 32 * mm,
            ),
        ],
        [
            _cell(labels["scope"], styles["table_cell_small"], lang, 32 * mm),
            _cell(dataset.scope.title(), styles["table_cell"], lang, CONTENT_W - 32 * mm),
        ],
        [
            _cell(labels["data_sources"], styles["table_cell_small"], lang, 32 * mm),
            _cell(
                ", ".join(dataset.summary.log_sources) or "—", styles["table_cell"], lang, CONTENT_W - 32 * mm
            ),
        ],
    ]
    overview_meta = Table(meta_rows, colWidths=[32 * mm, CONTENT_W - 32 * mm], hAlign="LEFT")
    overview_meta.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), SURFACE),
                ("BOX", (0, 0), (-1, -1), 0.4, LINE),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E8F0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(overview_meta)
    story.append(Spacer(1, 8))

    def _missing() -> list:
        return [_body(NOT_AVAILABLE, styles["body"], lang)]

    def _section(letter: str, label: str) -> None:
        story.append(_section_heading(letter, label, lang, styles))

    # A. Executive summary
    _section("A", labels["executive"])
    story.append(_body(_summary_narrative(dataset, lang), styles["body"], lang))
    if any(item.likely_compromise for item in dataset.incidents):
        story.append(_body(labels["compromise_finding"], styles["body"], lang))
    story.append(Spacer(1, 6))
    story.append(_kpi_table(dataset, lang, styles))

    # B. Incident overview
    _section("B", labels["incidents"])
    story.append(
        _incident_table(dataset, lang, styles)
        if dataset.incidents
        else _body(NOT_AVAILABLE, styles["body"], lang)
    )

    # C. Incident details
    _section("C", labels["incident_details"])
    if dataset.incidents:
        story.extend(_incident_details(dataset, lang, styles))
    else:
        story.extend(_missing())

    # D. Severity distribution
    _section("D", labels["sec_severity_dist"])
    story.append(
        _severity_table(dataset, lang, styles)
        if dataset.incidents
        else _body(NOT_AVAILABLE, styles["body"], lang)
    )

    # E. Security event timeline
    _section("E", labels["timeline"])
    if dataset.scope in {"technical", "full"} and dataset.events:
        story.extend(_timeline(dataset, lang, styles))
    else:
        story.extend(_missing())

    # F. MITRE ATT&CK techniques
    _section("F", labels["techniques"])
    if dataset.techniques:
        story.extend(_techniques(dataset, lang, styles))
    else:
        story.extend(_missing())

    # G. Threat landscape and log sources
    _section("G", labels["landscape"])
    if dataset.summary.log_sources or dataset.summary.top_source_ips or dataset.summary.top_rules:
        story.extend(_landscape(dataset, lang, styles))
    else:
        story.extend(_missing())

    # H. Response actions
    _section("H", labels["actions"])
    if dataset.actions:
        story.extend(_actions(dataset, lang, styles))
    else:
        story.extend(_missing())

    # I. Evidence and chain of custody
    _section("I", labels["sec_evidence"])
    story.extend(_missing())

    # J. Indicators of compromise
    _section("J", labels["sec_iocs"])
    iocs, users = ioc_values(dataset)
    if iocs:
        story.append(_body(f"{labels['ioc_ips']}: {', '.join(iocs)}", styles["body_small"], lang))
    if users:
        story.append(_body(f"{labels['ioc_users']}: {', '.join(users)}", styles["body_small"], lang))
    if not iocs and not users:
        story.extend(_missing())

    # K. Affected assets and identities
    _section("K", labels["sec_assets"])
    if users:
        story.append(_body(f"{labels['ioc_users']}: {', '.join(users)}", styles["body_small"], lang))
    else:
        story.extend(_missing())

    # L. Detection coverage and gaps
    _section("L", labels["sec_detection"])
    story.extend(_missing())

    # M. Recommendations
    _section("M", labels["recommendations"])
    story.extend(_recommendations(dataset, lang, styles))

    # N. Methodology and data sources
    _section("N", labels["methodology"])
    story.extend(_methodology(dataset, lang, styles))

    # O. Limitations and appendix
    _section("O", labels["sec_limitations"])
    story.append(_body(NOT_AVAILABLE, styles["body"], lang))
    if dataset.events_truncated:
        story.append(_body(labels["truncated"], styles["body_small"], lang))

    story.append(Spacer(1, 16))
    story.append(
        _body(
            f"— {labels['end']} —",
            ParagraphStyle(
                "end",
                parent=styles["body_small"],
                alignment=TA_CENTER,
                textColor=SUBTLE,
            ),
            lang,
        )
    )
    return story


def _cover_story(dataset: ReportDataset, styles: dict[str, ParagraphStyle]) -> list:
    story: list = [Spacer(1, 54)]
    story.append(Paragraph("SENTINELX AI", styles["cover_brand"]))
    story.append(Spacer(1, 6))
    story.append(
        Paragraph(
            "SECURITY OPERATIONS CENTER",
            ParagraphStyle(
                "cover_kicker",
                fontName=FONT_EN_BOLD,
                fontSize=8,
                leading=10,
                textColor=colors.HexColor("#5EEAD4"),
                alignment=TA_LEFT,
            ),
        )
    )
    story.append(Spacer(1, 48))
    title = sanitize_text(dataset.title)
    if _has_arabic(title):
        story.append(_arabic_paragraph(title, styles["cover_ar_title"], CONTENT_W))
    else:
        story.append(Paragraph(escape(sanitize_text(title)), styles["cover_title"]))
    story.append(
        Paragraph(
            "Incident telemetry, investigation findings and response posture",
            styles["cover_sub"],
        )
    )
    if dataset.language == "bilingual":
        story.append(Spacer(1, 10))
        story.append(
            _arabic_paragraph(
                "تقرير الحوادث الأمنية — النسخة العربية مرفقة",
                ParagraphStyle(
                    "cover_ar_sub",
                    fontName=FONT_AR,
                    fontSize=13,
                    leading=19,
                    textColor=colors.HexColor("#CBD5E1"),
                    alignment=TA_RIGHT,
                ),
                CONTENT_W,
            )
        )
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=1.5, color=ACCENT, spaceBefore=0, spaceAfter=18))
    if dataset.language in {"ar", "bilingual"}:
        story.append(
            _arabic_paragraph(
                dataset.classification_ar,
                ParagraphStyle(
                    "cover_class_ar",
                    fontName=FONT_AR_BOLD,
                    fontSize=10,
                    leading=14,
                    textColor=colors.HexColor("#FDA4AF"),
                    alignment=TA_RIGHT,
                ),
                CONTENT_W,
            )
        )
    if dataset.language != "ar":
        story.append(
            Paragraph(
                escape(dataset.classification),
                ParagraphStyle(
                    "cover_class",
                    fontName=FONT_EN_BOLD,
                    fontSize=9,
                    leading=12,
                    textColor=colors.HexColor("#FDA4AF"),
                    alignment=TA_LEFT,
                ),
            )
        )
    story.append(Spacer(1, 36))

    meta_rows = [
        ("REPORT ID", str(dataset.report_id)),
        ("GENERATED", _fmt_dt(dataset.generated_at)),
        ("PERIOD", f"{_fmt_dt(dataset.period_start)} — {_fmt_dt(dataset.period_end)}"),
        ("SCOPE", dataset.scope.title()),
        ("LANGUAGE", dataset.language.upper()),
        ("CLASSIFICATION", dataset.classification),
    ]
    cover_table_rows = [
        [
            Paragraph(label, styles["cover_meta_label"]),
            Paragraph(escape(value), styles["cover_meta_value"]),
        ]
        for label, value in meta_rows
    ]
    cover_table = Table(cover_table_rows, colWidths=[35 * mm, CONTENT_W - 35 * mm], hAlign="LEFT")
    cover_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LINEBELOW", (0, 0), (-1, -2), 0.3, colors.HexColor("#253247")),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(cover_table)
    story.append(Spacer(1, 40))
    story.append(
        Paragraph(
            "Automatically generated by SentinelX AI. Contains sensitive security telemetry. "
            "Handle according to your organization's classification policy.",
            styles["cover_footer"],
        )
    )
    return story


def _draw_cover_background(canv: canvas.Canvas, doc, dataset: ReportDataset) -> None:
    canv.saveState()
    canv.setFillColor(NAVY)
    canv.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
    canv.setFillColor(ACCENT)
    canv.rect(0, PAGE_H - 6, PAGE_W, 6, fill=1, stroke=0)
    canv.setFillColor(colors.HexColor("#0F2A38"))
    canv.circle(PAGE_W - 24 * mm, PAGE_H - 62 * mm, 42 * mm, fill=1, stroke=0)
    canv.setFillColor(colors.HexColor("#123B4A"))
    canv.circle(PAGE_W - 12 * mm, PAGE_H - 36 * mm, 24 * mm, fill=1, stroke=0)
    canv.setFillColor(ACCENT)
    canv.rect(FRAME_MARGIN_X, PAGE_H - 30 * mm, 18 * mm, 2, fill=1, stroke=0)
    canv.setTitle(sanitize_text(dataset.title))
    canv.setAuthor("SentinelX AI")
    canv.setSubject("SOC security incident report")
    canv.setCreator("SentinelX AI report engine")
    canv.restoreState()


def _draw_page_frame(canv: canvas.Canvas, page_number: int, total_pages: int, dataset: ReportDataset) -> None:
    if page_number == 1:
        return
    canv.saveState()
    canv.setStrokeColor(LINE)
    canv.setLineWidth(0.5)
    canv.line(FRAME_MARGIN_X, PAGE_H - 16 * mm, PAGE_W - FRAME_MARGIN_X, PAGE_H - 16 * mm)
    canv.line(FRAME_MARGIN_X, 14 * mm, PAGE_W - FRAME_MARGIN_X, 14 * mm)

    canv.setFillColor(NAVY)
    canv.setFont(FONT_EN_BOLD, 7.5)
    canv.drawString(FRAME_MARGIN_X, PAGE_H - 13 * mm, "SENTINELX AI")
    canv.setFillColor(SUBTLE)
    canv.setFont(FONT_EN, 7.5)
    canv.drawString(FRAME_MARGIN_X + 24 * mm, PAGE_H - 13 * mm, "|  SOC SECURITY INCIDENT REPORT")
    classification = (
        "سري — للاستخدام الداخلي" if dataset.language in {"ar", "bilingual"} else dataset.classification
    )
    canv.setFillColor(CRITICAL)
    if dataset.language in {"ar", "bilingual"}:
        canv.setFont(FONT_AR_BOLD, 7.5)
        canv.drawRightString(PAGE_W - FRAME_MARGIN_X, PAGE_H - 13 * mm, _shape(classification))
    else:
        canv.setFont(FONT_EN_BOLD, 7.5)
        canv.drawRightString(PAGE_W - FRAME_MARGIN_X, PAGE_H - 13 * mm, classification)

    canv.setFillColor(SUBTLE)
    canv.setFont(FONT_EN, 7)
    canv.drawString(
        FRAME_MARGIN_X,
        9 * mm,
        f"Report {_short_id(dataset.report_id)}  •  Generated {_fmt_dt(dataset.generated_at)}  •  SentinelX AI",
    )
    canv.setFont(FONT_EN_BOLD, 7)
    canv.setFillColor(NAVY)
    canv.drawRightString(
        PAGE_W - FRAME_MARGIN_X,
        9 * mm,
        f"Page {page_number} of {total_pages}",
    )
    canv.restoreState()


class _NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, dataset: ReportDataset, **kwargs) -> None:
        self._dataset = dataset
        self._saved_page_states: list[dict] = []
        super().__init__(*args, **kwargs)

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            _draw_page_frame(self, self._pageNumber, total_pages, self._dataset)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)


def render_pdf(dataset: ReportDataset) -> bytes:
    """Render a complete PDF report and return its bytes."""
    _register_fonts()
    styles = _styles(dataset.language if dataset.language != "bilingual" else "en")
    styles_ar = _styles("ar")
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=FRAME_MARGIN_X,
        rightMargin=FRAME_MARGIN_X,
        topMargin=FRAME_MARGIN_TOP,
        bottomMargin=FRAME_MARGIN_BOTTOM,
        title=sanitize_text(dataset.title),
        author="SentinelX AI",
        subject="SOC security incident report",
    )
    story = _cover_story(dataset, styles)
    story.append(PageBreak())
    story.extend(_build_language_sections(dataset, "en" if dataset.language != "ar" else "ar", styles))
    if dataset.language == "bilingual":
        story.append(PageBreak())
        story.extend(_build_language_sections(dataset, "ar", styles_ar))
    doc.build(
        story,
        onFirstPage=partial(_draw_cover_background, dataset=dataset),
        canvasmaker=partial(_NumberedCanvas, dataset=dataset),
    )
    return buffer.getvalue()
