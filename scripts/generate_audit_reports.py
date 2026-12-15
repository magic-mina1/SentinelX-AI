"""Generate real SOC report files through the running local API and validate them."""

import io
import json
import zipfile
from pathlib import Path

import httpx
from docx import Document
import pypdfium2 as pdfium

OUT = Path(r"C:\Users\Anton\SentinelX-AI\artifacts\quality-audit\reports")
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000/api/v1"
CREDS = {"email": "admin@sentinelx.local", "password": "SentinelX123!"}
BODY = {
    "start_date": "2026-11-14T00:00:00Z",
    "end_date": "2026-12-15T00:00:00Z",
    "scope": "full",
    "format": "pdf",
}

results = []
with httpx.Client(base_url=BASE, timeout=60.0) as client:
    login = client.post("/auth/login", json=CREDS)
    login.raise_for_status()
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    for name, language, fmt, scope in [
        ("sentinelx-soc-report-en.pdf", "en", "pdf", "full"),
        ("sentinelx-soc-report-ar.pdf", "ar", "pdf", "full"),
        ("sentinelx-soc-report-bilingual.pdf", "bilingual", "pdf", "technical"),
        ("sentinelx-soc-report-en.docx", "en", "docx", "full"),
        ("sentinelx-soc-report-ar.docx", "ar", "docx", "full"),
    ]:
        payload = dict(BODY, language=language, format=fmt, scope=scope)
        response = client.post("/reports/generate", json=payload, headers=headers)
        response.raise_for_status()
        target = OUT / name
        target.write_bytes(response.content)
        info = {
            "file": name,
            "bytes": len(response.content),
            "content_type": response.headers.get("content-type"),
            "content_disposition": response.headers.get("content-disposition"),
            "report_id": response.headers.get("x-report-id"),
        }
        if fmt == "pdf":
            pdf = pdfium.PdfDocument(response.content)
            info["pages"] = len(pdf)
            text = "\n".join((page.get_textpage().get_text_range() or "") for page in pdf)
            info["has_arabic_text"] = any("\u0600" <= ch <= "\u06ff" for ch in text)
            info["has_english_text"] = "SentinelX" in text or "Incident" in text
            info["has_amiri_font" ] = b"Amiri" in response.content
        else:
            doc = Document(io.BytesIO(response.content))
            info["paragraphs"] = len(doc.paragraphs)
            info["tables"] = len(doc.tables)
            with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                document_xml = archive.read("word/document.xml").decode("utf-8")
                footer_names = [n for n in archive.namelist() if n.startswith("word/footer")]
                footer_xml = archive.read(footer_names[0]).decode("utf-8") if footer_names else ""
            info["rtl_runs"] = document_xml.count("<w:rtl/>")
            info["bidi_paragraphs"] = document_xml.count("<w:bidi/>")
            info["page_fields"] = ("PAGE" in footer_xml) and ("NUMPAGES" in footer_xml)
        results.append(info)

    preview = client.post(
        "/reports/preview",
        json={"start_date": BODY["start_date"], "end_date": BODY["end_date"], "scope": "full", "language": "en"},
        headers=headers,
    )
    preview.raise_for_status()
    summary = preview.json()["summary"]
    sources = client.get("/reports/log-sources", headers=headers)
    sources.raise_for_status()
    metadata = {
        "preview": {
            "incidents": summary["incidents"],
            "events": summary["events"],
            "critical": summary["critical"],
            "high": summary["high"],
            "log_sources": summary["log_sources"],
            "techniques": summary["techniques"],
            "response_actions": summary["response_actions"],
        },
        "log_sources_endpoint": sources.json()["sources"],
        "files": results,
    }

(OUT / "report_validation.json").write_text(
    json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(json.dumps(metadata, ensure_ascii=False, indent=2))
