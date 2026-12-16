"""Editable DOCX renderer for SentinelX SOC incident reports."""

from __future__ import annotations

from io import BytesIO

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from app.services.report_pdf import (
    LABELS,
    action_label,
    ioc_values,
    pluralize,
    unique_techniques,
)
from app.services.report_types import NOT_AVAILABLE, ReportDataset, sanitize_text

NAVY = "08111F"
NAVY_2 = "111C2E"
ACCENT = "0D9488"
INK = "0F172A"
MUTED = "475569"
SUBTLE = "64748B"
LINE = "CBD5E1"
SURFACE = "F8FAFC"
WHITE = "FFFFFF"
CRITICAL = "BE123C"
HIGH = "B45309"
MEDIUM = "A16207"
LOW = "0F766E"
SEVERITY_HEX = {
    "critical": CRITICAL,
    "high": HIGH,
    "medium": MEDIUM,
    "low": LOW,
}
SEVERITY_AR = {
    "critical": "حرج",
    "high": "مرتفع",
    "medium": "متوسط",
    "low": "منخفض",
}
STATUS_AR = {
    "open": "مفتوح",
    "investigating": "قيد التحقيق",
    "pending_approval": "بانتظار الموافقة",
    "contained": "محتوى",
    "closed": "مغلق",
}
PRIORITY_AR = {
    "critical": "حرجة",
    "high": "عالية",
    "medium": "متوسطة",
    "low": "منخفضة",
}
APPROVAL_AR = {"approved": "موافق عليه", "pending": "معلّق", "rejected": "مرفوض"}

LATIN_FONT = "Calibri"
ARABIC_FONT = "Tahoma"


def _has_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" for ch in text or "")


def _rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color)


def _set_run_font(
    run,
    *,
    name: str,
    size: float,
    bold: bool = False,
    color: str = INK,
) -> None:
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)
    rfonts.set(qn("w:cs"), name)


def _set_rtl_run(run) -> None:
    rpr = run._element.get_or_add_rPr()
    rtl = OxmlElement("w:rtl")
    rpr.append(rtl)


def _set_bidi_paragraph(paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    bidi = OxmlElement("w:bidi")
    ppr.append(bidi)


def _set_keep_with_next(paragraph) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    keep = OxmlElement("w:keepNext")
    ppr.append(keep)


def _set_paragraph_bottom_border(paragraph, color: str = ACCENT, size: int = 8) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        ppr.append(pbdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    pbdr.append(bottom)


def _set_cell_shading(cell, color: str) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    shd = tcpr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcpr.append(shd)
    shd.set(qn("w:fill"), color)
    shd.set(qn("w:val"), "clear")


def _set_cell_margins(cell, top: int = 60, bottom: int = 60, left: int = 90, right: int = 90) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    tcmar = OxmlElement("w:tcMar")
    for edge, value in (("top", top), ("bottom", bottom), ("start", left), ("end", right)):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        tcmar.append(node)
    tcpr.append(tcmar)


def _set_table_borders(table, color: str = LINE, size: int = 4) -> None:
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), str(size))
        node.set(qn("w:space"), "0")
        node.set(qn("w:color"), color)
        borders.append(node)
    tblpr.append(borders)


def _set_table_fixed_layout(table) -> None:
    tblpr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblpr.append(layout)


def _repeat_table_header(row) -> None:
    trpr = row._tr.get_or_add_trPr()
    tblheader = OxmlElement("w:tblHeader")
    tblheader.set(qn("w:val"), "true")
    trpr.append(tblheader)


def _set_row_height(row, cm: float) -> None:
    trpr = row._tr.get_or_add_trPr()
    height = OxmlElement("w:trHeight")
    height.set(qn("w:val"), str(int(Cm(cm).twips)))
    height.set(qn("w:hRule"), "atLeast")
    trpr.append(height)


def _add_field(paragraph, instruction: str, placeholder: str = "1") -> None:
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    run._r.append(begin)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction} "
    run._r.append(instr)
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    run._r.append(separate)
    text = OxmlElement("w:t")
    text.text = placeholder
    run._r.append(text)
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(end)


def _write_run(
    paragraph,
    text: str,
    *,
    lang: str,
    size: float = 10,
    bold: bool = False,
    color: str = INK,
    font: str | None = None,
    rtl: bool | None = None,
) -> None:
    text = sanitize_text(text)
    is_ar = _has_arabic(text) if rtl is None else rtl
    run = paragraph.add_run(text)
    _set_run_font(
        run,
        name=font or (ARABIC_FONT if is_ar else LATIN_FONT),
        size=size,
        bold=bold,
        color=color,
    )
    if is_ar:
        _set_rtl_run(run)


def _paragraph(
    doc_or_cell,
    text: str,
    *,
    lang: str,
    size: float = 10,
    bold: bool = False,
    color: str = INK,
    align=None,
    space_after: float = 4,
    space_before: float = 0,
    rtl: bool | None = None,
):
    paragraph = doc_or_cell.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(space_after)
    paragraph.paragraph_format.space_before = Pt(space_before)
    paragraph.paragraph_format.line_spacing = 1.18
    text = sanitize_text(text)
    is_ar = _has_arabic(text) if rtl is None else rtl
    if is_ar:
        _set_bidi_paragraph(paragraph)
        paragraph.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.RIGHT
    elif align is not None:
        paragraph.alignment = align
    _write_run(paragraph, text, lang=lang, size=size, bold=bold, color=color, rtl=is_ar)
    return paragraph


def _heading(doc, number: str, text: str, lang: str):
    paragraph = _paragraph(
        doc,
        f"{number}. {text}",
        lang=lang,
        size=13,
        bold=True,
        color=NAVY if lang == "en" else ACCENT,
        space_before=10,
        space_after=5,
    )
    _set_keep_with_next(paragraph)
    _set_paragraph_bottom_border(paragraph, ACCENT, 8)
    return paragraph


def _header_cell(cell, text: str, lang: str) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_after = Pt(0)
    if _has_arabic(text):
        _set_bidi_paragraph(paragraph)
    _write_run(paragraph, text, lang=lang, size=7.5, bold=True, color=WHITE)
    _set_cell_shading(cell, NAVY_2)
    _set_cell_margins(cell)


def _data_cell(cell, text: str, lang: str, *, align=None, size: float = 7.8, color: str = INK) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.05
    is_ar = _has_arabic(text)
    if is_ar:
        _set_bidi_paragraph(paragraph)
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    else:
        paragraph.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.LEFT
    _write_run(paragraph, text, lang=lang, size=size, color=color, rtl=is_ar)
    _set_cell_margins(cell)


def _make_table(
    doc,
    headers: list[str],
    rows: list[list[str]],
    widths: list[float],
    lang: str,
    *,
    align_columns: dict[int, object] | None = None,
):
    align_columns = align_columns or {}
    has_header = bool(headers)
    column_count = len(headers) if has_header else (len(rows[0]) if rows else 0)
    table = doc.add_table(rows=1 if has_header else 0, cols=column_count)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_fixed_layout(table)
    _set_table_borders(table)
    if has_header:
        header_row = table.rows[0]
        _repeat_table_header(header_row)
        for index, header in enumerate(headers):
            _header_cell(table.cell(0, index), header, lang)
            table.cell(0, index).width = Cm(widths[index])
    for row_index, row_values in enumerate(rows):
        row = table.add_row()
        for index, value in enumerate(row_values):
            cell = row.cells[index]
            cell.width = Cm(widths[index])
            _data_cell(
                cell,
                str(value),
                lang,
                align=align_columns.get(index),
            )
            if row_index % 2 == 1:
                _set_cell_shading(cell, SURFACE)
    return table


def _kpi_table(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    s = dataset.summary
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
    table = doc.add_table(rows=4, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_borders(table, "E2E8F0", 4)
    _set_table_fixed_layout(table)
    for index, (value, label) in enumerate(values):
        row = (index // 4) * 2
        col = index % 4
        value_cell = table.cell(row, col)
        label_cell = table.cell(row + 1, col)
        value_cell.text = ""
        p = value_cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        _write_run(p, str(value), lang=lang, size=19, bold=True, color=NAVY)
        _set_cell_shading(value_cell, SURFACE)
        _set_cell_margins(value_cell, top=100, bottom=30)
        label_cell.text = ""
        p = label_cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        is_ar = _has_arabic(label)
        if is_ar:
            _set_bidi_paragraph(p)
        _write_run(p, label, lang=lang, size=7.5, color=MUTED, rtl=is_ar)
        _set_cell_shading(label_cell, SURFACE)
        _set_cell_margins(label_cell, top=20, bottom=100)


def _severity_label(value: str, lang: str) -> str:
    if lang == "ar":
        return SEVERITY_AR.get(value.casefold(), value)
    return value.title()


def _status_label(value: str, lang: str) -> str:
    if lang == "ar":
        return STATUS_AR.get(value.casefold(), value)
    return value.replace("_", " ").title()


def _priority_label(value: str, lang: str) -> str:
    if lang == "ar":
        return PRIORITY_AR.get(value.casefold(), value)
    return value.title()


def _approval_label(value: str, lang: str) -> str:
    if lang == "ar":
        return APPROVAL_AR.get(value.casefold(), value)
    return value.title()


def _fmt_dt(value) -> str:
    return value.strftime("%Y-%m-%d %H:%M UTC")


def _short_id(value) -> str:
    return str(value)[:8].upper()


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
                f"توزيع الخطورة: {s.critical} حرجة، {s.high} مرتفعة، {s.medium} متوسطة، {s.low} منخفضة. "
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


def _add_header_footer(doc, dataset: ReportDataset) -> None:
    section = doc.sections[0]
    section.different_first_page_header_footer = True
    width = section.page_width - section.left_margin - section.right_margin
    header = section.header
    paragraph = header.paragraphs[0]
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    _write_run(paragraph, "SENTINELX AI", lang="en", size=7.5, bold=True, color=NAVY)
    _write_run(paragraph, "  |  SOC SECURITY INCIDENT REPORT", lang="en", size=7.5, color=SUBTLE)
    _write_run(paragraph, "\t", lang="en", size=7.5)
    _write_run(paragraph, "CONFIDENTIAL — SOC INTERNAL", lang="en", size=7.5, bold=True, color=CRITICAL)
    _set_paragraph_bottom_border(paragraph, LINE, 4)
    if dataset.language in {"ar", "bilingual"}:
        ar_para = header.add_paragraph()
        ar_para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        ar_para.paragraph_format.space_before = Pt(1)
        ar_para.paragraph_format.space_after = Pt(0)
        _set_bidi_paragraph(ar_para)
        _write_run(
            ar_para, "سري — للاستخدام الداخلي", lang="ar", size=7.5, bold=True, color=CRITICAL, rtl=True
        )

    footer = section.footer
    footer_para = footer.paragraphs[0]
    footer_para.paragraph_format.space_after = Pt(0)
    footer_para.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
    _write_run(
        footer_para,
        f"Report {_short_id(dataset.report_id)}  •  Generated {_fmt_dt(dataset.generated_at)}  •  SentinelX AI",
        lang="en",
        size=7,
        color=SUBTLE,
    )
    _write_run(footer_para, "\tPage ", lang="en", size=7, color=SUBTLE)
    _add_field(footer_para, "PAGE", "1")
    _write_run(footer_para, " of ", lang="en", size=7, color=SUBTLE)
    _add_field(footer_para, "NUMPAGES", "1")
    _set_paragraph_bottom_border(footer_para, "FFFFFF", 2)


def _cover(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    section = doc.sections[0]
    width_cm = (section.page_width - section.left_margin - section.right_margin) / 360000
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _set_table_fixed_layout(table)
    _set_table_borders(table, NAVY, 4)
    cell = table.cell(0, 0)
    cell.width = Cm(width_cm)
    _set_cell_shading(cell, NAVY)
    _set_cell_margins(cell, top=360, bottom=360, left=420, right=420)
    _set_row_height(table.rows[0], 8.6)
    first = cell.paragraphs[0]
    first.paragraph_format.space_after = Pt(2)
    _write_run(first, "SENTINELX AI", lang="en", size=11, bold=True, color="5EEAD4")
    p = cell.add_paragraph()
    p.paragraph_format.space_after = Pt(20)
    _write_run(p, "SECURITY OPERATIONS CENTER", lang="en", size=7.5, bold=True, color="5EEAD4")

    title = dataset.title
    p = cell.add_paragraph()
    p.paragraph_format.space_after = Pt(8)
    if _has_arabic(title):
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _set_bidi_paragraph(p)
        _write_run(p, title, lang=lang, size=23, bold=True, color=WHITE, font=ARABIC_FONT, rtl=True)
    else:
        _write_run(p, title, lang=lang, size=24, bold=True, color=WHITE)
    p = cell.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    if lang == "ar":
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _set_bidi_paragraph(p)
        _write_run(
            p,
            "بيانات الحوادث ونتائج التحقيق وحالة الاستجابة",
            lang="ar",
            size=10.5,
            color="CBD5E1",
            rtl=True,
        )
    else:
        _write_run(
            p,
            "Incident telemetry, investigation findings and response posture",
            lang="en",
            size=10.5,
            color="CBD5E1",
        )
    if dataset.language == "bilingual":
        p = cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p.paragraph_format.space_after = Pt(2)
        _set_bidi_paragraph(p)
        _write_run(
            p, "تقرير الحوادث الأمنية — النسخة العربية مرفقة", lang="ar", size=11, color="CBD5E1", rtl=True
        )
    p = cell.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(0)
    _write_run(
        p,
        dataset.classification_ar if lang == "ar" else dataset.classification,
        lang=lang,
        size=8.5,
        bold=True,
        color="FDA4AF",
        rtl=lang == "ar",
    )

    doc.add_paragraph()
    meta = doc.add_table(rows=0, cols=2)
    meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta.autofit = False
    _set_table_fixed_layout(meta)
    _set_table_borders(meta, LINE, 4)
    meta_rows = [
        (labels["report_id"], str(dataset.report_id)),
        (labels["generated"], _fmt_dt(dataset.generated_at)),
        (labels["period"], f"{_fmt_dt(dataset.period_start)} — {_fmt_dt(dataset.period_end)}"),
        (labels["scope"], dataset.scope.title()),
        (labels["classification"], dataset.classification_ar if lang == "ar" else dataset.classification),
        (labels["data_sources"], ", ".join(dataset.summary.log_sources) or "—"),
    ]
    for index, (label, value) in enumerate(meta_rows):
        row = meta.add_row()
        row.cells[0].width = Cm(4.2)
        row.cells[1].width = Cm(width_cm - 4.2)
        _data_cell(row.cells[0], label, lang, size=8, color=MUTED)
        _data_cell(row.cells[1], value, lang, size=8.5, color=INK)
        _set_cell_shading(row.cells[0], SURFACE)
    _paragraph(
        doc,
        "Automatically generated by SentinelX AI. Contains sensitive security telemetry. "
        "Handle according to your organization's classification policy.",
        lang="en",
        size=7.5,
        color=SUBTLE,
        space_before=18,
    )
    doc.add_page_break()


def _incident_table(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    if not dataset.incidents:
        _paragraph(doc, labels["no_data"], lang=lang, size=9.5, color=MUTED)
        return
    rows = [
        [
            _short_id(item.id),
            item.title,
            _severity_label(item.severity, lang),
            str(item.risk_score),
            _status_label(item.status, lang),
            str(item.event_count),
        ]
        for item in dataset.incidents
    ]
    _make_table(
        doc,
        [
            labels["id"],
            labels["title"],
            labels["severity"],
            labels["risk"],
            labels["status"],
            labels["events"],
        ],
        rows,
        [2.0, 8.0, 2.3, 1.7, 2.5, 1.6],
        lang,
        align_columns={
            2: WD_ALIGN_PARAGRAPH.CENTER,
            3: WD_ALIGN_PARAGRAPH.CENTER,
            5: WD_ALIGN_PARAGRAPH.CENTER,
        },
    )


def _incident_details(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    for incident in dataset.incidents[:12]:
        paragraph = _paragraph(
            doc,
            f"{labels['incident_details']} — {_short_id(incident.id)}",
            lang=lang,
            size=10,
            bold=True,
            color=NAVY if lang == "en" else ACCENT,
            space_before=6,
            space_after=3,
        )
        _set_keep_with_next(paragraph)
        rows = [
            [
                labels["severity"],
                _severity_label(incident.severity, lang),
                labels["risk"],
                str(incident.risk_score),
            ],
            [
                labels["status"],
                _status_label(incident.status, lang),
                labels["confidence"],
                f"{incident.confidence_score:.0%}",
            ],
            [
                labels["first_seen"],
                _fmt_dt(incident.first_seen_at),
                labels["last_seen"],
                _fmt_dt(incident.last_seen_at),
            ],
            [
                labels["source_ips"],
                ", ".join(incident.source_ips) or "—",
                labels["technique_ids"],
                ", ".join(incident.techniques) or "—",
            ],
        ]
        _make_table(doc, [], rows, [3.1, 5.2, 3.1, 5.4], lang)
        if incident.summary:
            _paragraph(doc, incident.summary, lang=lang, size=8.5, color=MUTED, space_after=5)


def _landscape(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    _paragraph(doc, ", ".join(dataset.summary.log_sources) or "—", lang=lang, size=8.5, color=MUTED)
    paragraph = _paragraph(
        doc, labels["top_ips"], lang=lang, size=9.5, bold=True, color=NAVY, space_before=4, space_after=3
    )
    _set_keep_with_next(paragraph)
    if dataset.summary.top_source_ips:
        _make_table(
            doc,
            [labels["src_ip"], labels["count"]],
            [[ip, str(count)] for ip, count in dataset.summary.top_source_ips],
            [6.0, 3.0],
            lang,
        )
    paragraph = _paragraph(
        doc, labels["top_rules"], lang=lang, size=9.5, bold=True, color=NAVY, space_before=8, space_after=3
    )
    _set_keep_with_next(paragraph)
    if dataset.summary.top_rules:
        _make_table(
            doc,
            [labels["rule"], labels["description"], labels["count"]],
            [[rule_id, description, str(count)] for rule_id, description, count in dataset.summary.top_rules],
            [2.6, 11.8, 2.2],
            lang,
            align_columns={0: WD_ALIGN_PARAGRAPH.CENTER, 2: WD_ALIGN_PARAGRAPH.CENTER},
        )


def _timeline(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    if not dataset.events:
        _paragraph(doc, labels["no_events"], lang=lang, size=9.5, color=MUTED)
        return
    rows = [
        [
            _fmt_dt(event.occurred_at)[:16],
            event.rule_id,
            event.description,
            event.source,
            event.src_ip or "—",
            event.username or "—",
        ]
        for event in dataset.events[:100]
    ]
    _paragraph(doc, labels["timeline_order"], lang=lang, size=8.2, color=MUTED, space_after=3)
    _make_table(
        doc,
        [
            labels["time"],
            labels["rule"],
            labels["description"],
            labels["source"],
            labels["src_ip"],
            labels["username"],
        ],
        rows,
        [3.0, 1.6, 7.5, 2.0, 2.7, 2.0],
        lang,
        align_columns={1: WD_ALIGN_PARAGRAPH.CENTER},
    )
    if len(dataset.events) > 100:
        _paragraph(doc, labels["truncated"], lang=lang, size=8, color=SUBTLE)


def _techniques(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    if not dataset.techniques:
        _paragraph(doc, labels["no_techniques"], lang=lang, size=9.5, color=MUTED)
        return
    rows = [
        [
            _short_id(item.incident_id),
            item.tactic,
            item.technique_name,
            item.technique_id,
            f"{item.confidence:.0%}",
        ]
        for item in dataset.techniques[:80]
    ]
    _make_table(
        doc,
        [
            labels["incident_id"],
            labels["tactic"],
            labels["technique"],
            labels["technique_id"],
            labels["confidence"],
        ],
        rows,
        [2.2, 3.8, 7.4, 2.6, 2.0],
        lang,
        align_columns={
            0: WD_ALIGN_PARAGRAPH.CENTER,
            3: WD_ALIGN_PARAGRAPH.CENTER,
            4: WD_ALIGN_PARAGRAPH.CENTER,
        },
    )


def _actions(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    if not dataset.actions:
        _paragraph(doc, labels["no_actions"], lang=lang, size=9.5, color=MUTED)
        return
    rows = [
        [
            action_label(item.action_type),
            _priority_label(item.priority, lang),
            _approval_label(item.approval_status, lang),
            item.description,
        ]
        for item in dataset.actions[:80]
    ]
    _make_table(
        doc,
        [labels["action"], labels["priority"], labels["approval"], labels["description"]],
        rows,
        [3.5, 2.2, 2.7, 10.3],
        lang,
        align_columns={1: WD_ALIGN_PARAGRAPH.CENTER, 2: WD_ALIGN_PARAGRAPH.CENTER},
    )


def _recommendations(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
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
    for index, text in enumerate(recommendations, start=1):
        _paragraph(doc, f"{index}. {text}", lang=lang, size=9.2, color=INK, space_after=3)


def _methodology(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    rows = [
        [labels["report_id"], str(dataset.report_id)],
        [labels["generated"], _fmt_dt(dataset.generated_at)],
        [labels["period"], f"{_fmt_dt(dataset.period_start)} — {_fmt_dt(dataset.period_end)}"],
        [labels["scope"], dataset.scope.title()],
        [labels["data_sources"], ", ".join(dataset.summary.log_sources) or "—"],
        [labels["classification"], dataset.classification_ar if lang == "ar" else dataset.classification],
    ]
    _make_table(doc, [], rows, [4.2, 12.4], lang)
    for key in ("methodology_1", "methodology_2", "methodology_3"):
        _paragraph(doc, labels[key], lang=lang, size=8.2, color=MUTED, space_after=3)


def _build_language(doc, dataset: ReportDataset, lang: str) -> None:
    labels = LABELS[lang if lang == "ar" else "en"]
    title = _paragraph(
        doc,
        labels["part"],
        lang=lang,
        size=20,
        bold=True,
        color=ACCENT if lang == "ar" else NAVY,
        align=WD_ALIGN_PARAGRAPH.RIGHT if lang == "ar" else WD_ALIGN_PARAGRAPH.LEFT,
        space_after=4,
    )
    _set_paragraph_bottom_border(title, ACCENT, 12)
    meta = [
        [labels["generated"], _fmt_dt(dataset.generated_at)],
        [labels["period"], f"{_fmt_dt(dataset.period_start)} — {_fmt_dt(dataset.period_end)}"],
        [labels["scope"], dataset.scope.title()],
        [labels["data_sources"], ", ".join(dataset.summary.log_sources) or "—"],
    ]
    _make_table(doc, [], meta, [3.4, 13.2], lang)

    def _missing() -> None:
        _paragraph(doc, NOT_AVAILABLE, lang=lang, size=9.2, color=MUTED, space_after=3)

    # A. Executive summary
    _heading(doc, "A", labels["executive"], lang)
    _paragraph(doc, _summary_narrative(dataset, lang), lang=lang, size=9.5, color=INK, space_after=6)
    if any(item.likely_compromise for item in dataset.incidents):
        _paragraph(
            doc, labels["compromise_finding"], lang=lang, size=9, bold=True, color=CRITICAL, space_after=5
        )
    _kpi_table(doc, dataset, lang)

    # B. Incident overview
    _heading(doc, "B", labels["incidents"], lang)
    if dataset.incidents:
        _incident_table(doc, dataset, lang)
    else:
        _missing()

    # C. Incident details
    _heading(doc, "C", labels["incident_details"], lang)
    if dataset.incidents:
        _incident_details(doc, dataset, lang)
    else:
        _missing()

    # D. Severity distribution
    _heading(doc, "D", labels["sec_severity_dist"], lang)
    if dataset.incidents:
        s = dataset.summary
        total = max(1, s.incidents)
        rows = [
            [
                _severity_label(key, lang),
                str(getattr(s, key)),
                f"{round(getattr(s, key) / total * 100)}%",
            ]
            for key in ("critical", "high", "medium", "low")
        ]
        _make_table(
            doc,
            [labels["severity"], labels["count"], labels["share"]],
            rows,
            [7.0, 3.5, 3.5],
            lang,
            align_columns={1: WD_ALIGN_PARAGRAPH.CENTER, 2: WD_ALIGN_PARAGRAPH.CENTER},
        )
    else:
        _missing()

    # E. Security event timeline
    _heading(doc, "E", labels["timeline"], lang)
    if dataset.scope in {"technical", "full"} and dataset.events:
        _timeline(doc, dataset, lang)
    else:
        _missing()

    # F. MITRE ATT&CK techniques
    _heading(doc, "F", labels["techniques"], lang)
    if dataset.techniques:
        _techniques(doc, dataset, lang)
    else:
        _missing()

    # G. Threat landscape and log sources
    _heading(doc, "G", labels["landscape"], lang)
    if dataset.summary.log_sources or dataset.summary.top_source_ips or dataset.summary.top_rules:
        _landscape(doc, dataset, lang)
    else:
        _missing()

    # H. Response actions
    _heading(doc, "H", labels["actions"], lang)
    if dataset.actions:
        _actions(doc, dataset, lang)
    else:
        _missing()

    # I. Evidence and chain of custody
    _heading(doc, "I", labels["sec_evidence"], lang)
    _missing()

    # J. Indicators of compromise
    _heading(doc, "J", labels["sec_iocs"], lang)
    iocs, users = ioc_values(dataset)
    if iocs:
        _paragraph(
            doc, f"{labels['ioc_ips']}: {', '.join(iocs)}", lang=lang, size=8.6, color=INK, space_after=2
        )
    if users:
        _paragraph(
            doc, f"{labels['ioc_users']}: {', '.join(users)}", lang=lang, size=8.6, color=INK, space_after=2
        )
    if not iocs and not users:
        _missing()

    # K. Affected assets and identities
    _heading(doc, "K", labels["sec_assets"], lang)
    if users:
        _paragraph(
            doc, f"{labels['ioc_users']}: {', '.join(users)}", lang=lang, size=8.6, color=INK, space_after=2
        )
    else:
        _missing()

    # L. Detection coverage and gaps
    _heading(doc, "L", labels["sec_detection"], lang)
    _missing()

    # M. Recommendations
    _heading(doc, "M", labels["recommendations"], lang)
    _recommendations(doc, dataset, lang)

    # N. Methodology and data sources
    _heading(doc, "N", labels["methodology"], lang)
    _methodology(doc, dataset, lang)

    # O. Limitations and appendix
    _heading(doc, "O", labels["sec_limitations"], lang)
    _missing()
    if dataset.events_truncated:
        _paragraph(doc, labels["truncated"], lang=lang, size=8, color=SUBTLE)

    _paragraph(
        doc,
        f"— {labels['end']} —",
        lang=lang,
        size=8,
        color=SUBTLE,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_before=12,
    )


def render_docx(dataset: ReportDataset) -> bytes:
    """Render an editable DOCX report and return its bytes."""
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.3)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    normal.font.name = LATIN_FONT
    normal.font.size = Pt(10)
    normal.font.color.rgb = _rgb(INK)
    normal.paragraph_format.space_after = Pt(4)

    doc.core_properties.title = dataset.title
    doc.core_properties.subject = "SOC security incident report"
    doc.core_properties.author = "SentinelX AI"
    doc.core_properties.category = "Security Operations"
    doc.core_properties.comments = (
        f"Automatically generated from SentinelX AI security telemetry. Report ID {dataset.report_id}."
    )
    doc.core_properties.language = "ar" if dataset.language == "ar" else "en"

    _add_header_footer(doc, dataset)
    _cover(doc, dataset, "ar" if dataset.language == "ar" else "en")
    _build_language(doc, dataset, "ar" if dataset.language == "ar" else "en")
    if dataset.language == "bilingual":
        doc.add_page_break()
        _build_language(doc, dataset, "ar")

    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
