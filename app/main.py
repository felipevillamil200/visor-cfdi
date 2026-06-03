from __future__ import annotations

import csv
import io
import os
import zipfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .parser import CfdiParseError, parse_cfdi
from .storage import store


BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
MAX_UPLOAD_SIZE = 12 * 1024 * 1024
MAX_XML_SIZE = 5 * 1024 * 1024
MAX_ZIP_TOTAL_SIZE = 40 * 1024 * 1024
MAX_ZIP_XML_FILES = 250

app = FastAPI(title="Visor automatico de XML CFDI")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/documents")
def list_documents() -> dict[str, Any]:
    return {"documents": store.documents(), "errors": store.errors()}


@app.get("/api/documents/{document_id}")
def get_document(document_id: str) -> dict[str, Any]:
    document = store.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    return document


@app.delete("/api/documents")
def clear_documents() -> dict[str, int]:
    store.clear()
    return {"documents": 0, "errors": 0}


@app.post("/api/upload")
async def upload_files(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    documents: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for upload in files:
        filename = Path(upload.filename or "archivo").name
        extension = Path(filename).suffix.lower()

        if extension not in {".xml", ".zip"}:
            errors.append({"file": filename, "error": "Extension no permitida. Use XML o ZIP."})
            continue

        try:
            content = await _read_limited(upload, MAX_UPLOAD_SIZE)
            if extension == ".xml":
                _parse_xml_item(content, filename, documents, errors)
            else:
                _parse_zip_item(content, filename, documents, errors)
        except ValueError as exc:
            errors.append({"file": filename, "error": str(exc)})
        finally:
            await upload.close()

    store.add_documents(documents)
    store.add_errors(errors)

    return {
        "imported": len(documents),
        "failed": len(errors),
        "documents": documents,
        "errors": errors,
    }


@app.get("/api/export.csv")
def export_csv() -> StreamingResponse:
    output = io.StringIO()
    fieldnames = [
        "fecha",
        "emisor_nombre",
        "emisor_rfc",
        "receptor_nombre",
        "receptor_rfc",
        "serie",
        "folio",
        "uuid",
        "subtotal",
        "iva",
        "total",
        "moneda",
        "forma_pago",
        "metodo_pago",
        "pasajero",
        "pnr",
        "ruta",
        "fecha_vuelo",
        "source_name",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for document in store.documents():
        row = dict(document)
        row["ruta"] = document.get("aerolinea", {}).get("ruta", "")
        row["fecha_vuelo"] = document.get("aerolinea", {}).get("fecha_vuelo", "")
        writer.writerow(row)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=cfdi_resumen.csv"},
    )


@app.get("/api/documents/{document_id}/pdf")
def export_pdf(document_id: str) -> Response:
    document = store.get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")

    try:
        pdf_bytes = _build_pdf(document)
    except ImportError as exc:
        raise HTTPException(status_code=501, detail="Instale reportlab para exportar PDF") from exc

    filename = f"cfdi_{document.get('folio') or document.get('uuid') or document_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


async def _read_limited(upload: UploadFile, max_size: int) -> bytes:
    content = await upload.read(max_size + 1)
    if len(content) > max_size:
        raise ValueError(f"Archivo demasiado grande. Limite: {max_size // 1024 // 1024} MB.")
    return content


def _parse_xml_item(
    content: bytes,
    filename: str,
    documents: list[dict[str, Any]],
    errors: list[dict[str, str]],
) -> None:
    if len(content) > MAX_XML_SIZE:
        errors.append({"file": filename, "error": "XML demasiado grande."})
        return
    try:
        documents.append(parse_cfdi(content, filename))
    except CfdiParseError as exc:
        errors.append({"file": filename, "error": str(exc)})


def _parse_zip_item(
    content: bytes,
    filename: str,
    documents: list[dict[str, Any]],
    errors: list[dict[str, str]],
) -> None:
    total_size = 0
    xml_count = 0

    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise ValueError("ZIP invalido o corrupto.") from exc

    with archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            entry_name = Path(info.filename).name
            if not entry_name.lower().endswith(".xml"):
                continue
            xml_count += 1
            if xml_count > MAX_ZIP_XML_FILES:
                errors.append({"file": filename, "error": "El ZIP contiene demasiados XML."})
                break
            if info.file_size > MAX_XML_SIZE:
                errors.append({"file": f"{filename}/{entry_name}", "error": "XML demasiado grande."})
                continue

            total_size += info.file_size
            if total_size > MAX_ZIP_TOTAL_SIZE:
                errors.append({"file": filename, "error": "El contenido XML del ZIP supera el limite."})
                break

            try:
                xml_content = archive.read(info)
            except RuntimeError as exc:
                errors.append({"file": f"{filename}/{entry_name}", "error": f"No se pudo leer: {exc}"})
                continue
            _parse_xml_item(xml_content, f"{filename}/{entry_name}", documents, errors)

        if xml_count == 0:
            errors.append({"file": filename, "error": "El ZIP no contiene archivos XML."})


def _build_pdf(document: dict[str, Any]) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, title="Resumen CFDI")
    styles = getSampleStyleSheet()
    story: list[Any] = []

    story.append(Paragraph("Resumen CFDI", styles["Title"]))
    story.append(Paragraph(f"Proveedor: {_pdf_text(document.get('emisor_nombre'))}", styles["Normal"]))
    story.append(Paragraph(f"Cliente: {_pdf_text(document.get('receptor_nombre'))}", styles["Normal"]))
    story.append(Paragraph(f"Folio: {_pdf_text(document.get('folio_completo'))}", styles["Normal"]))
    story.append(Paragraph(f"UUID: {_pdf_text(document.get('uuid'))}", styles["Normal"]))
    story.append(Paragraph(f"Fecha: {_pdf_text(document.get('fecha'))}", styles["Normal"]))
    story.append(Paragraph(f"Total: {_pdf_text(document.get('total'))} {_pdf_text(document.get('moneda'))}", styles["Heading2"]))
    story.append(Spacer(1, 12))

    concept_rows = [["Descripcion", "Cantidad", "Valor unitario", "Importe", "Impuestos"]]
    for concept in document.get("conceptos", []):
        taxes = ", ".join(
            f"{tax.get('tipo', '')} {tax.get('importe', '')}" for tax in concept.get("impuestos", [])
        )
        concept_rows.append(
            [
                _pdf_text(concept.get("descripcion")),
                _pdf_text(concept.get("cantidad")),
                _pdf_text(concept.get("valor_unitario")),
                _pdf_text(concept.get("importe")),
                _pdf_text(taxes),
            ]
        )

    table = Table(concept_rows, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f7")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 12))
    story.append(Paragraph(f"Subtotal: {_pdf_text(document.get('subtotal'))}", styles["Normal"]))
    story.append(Paragraph(f"IVA: {_pdf_text(document.get('iva'))}", styles["Normal"]))
    story.append(Paragraph(f"Total: {_pdf_text(document.get('total'))}", styles["Normal"]))

    airline = document.get("aerolinea") or {}
    if any(airline.values()):
        story.append(Spacer(1, 12))
        story.append(Paragraph("Datos de aerolinea", styles["Heading2"]))
        for label, key in [
            ("Pasajero", "pasajero"),
            ("PNR", "pnr"),
            ("Ruta", "ruta"),
            ("Fecha de vuelo", "fecha_vuelo"),
            ("TUA", "tua"),
            ("Otros cargos", "otros_cargos"),
        ]:
            if airline.get(key):
                story.append(Paragraph(f"{label}: {_pdf_text(airline.get(key))}", styles["Normal"]))

    doc.build(story)
    return buffer.getvalue()


def _pdf_text(value: Any) -> str:
    return str(value or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

