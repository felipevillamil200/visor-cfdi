from __future__ import annotations

import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any
from xml.etree import ElementTree as ET


CFDI_NS = "http://www.sat.gob.mx/cfd/4"
TFD_NS = "http://www.sat.gob.mx/TimbreFiscalDigital"
AEROLINEAS_NS = "http://www.sat.gob.mx/aerolineas"


class CfdiParseError(ValueError):
    """Raised when an XML file cannot be read as a CFDI document."""


def parse_cfdi(xml_bytes: bytes, source_name: str = "") -> dict[str, Any]:
    """Parse a CFDI 4.0 XML document into a UI-friendly dictionary."""
    if b"<!DOCTYPE" in xml_bytes[:2048].upper():
        raise CfdiParseError("El XML contiene DOCTYPE y fue rechazado por seguridad.")

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise CfdiParseError(f"XML mal formado: {exc}") from exc

    if _local_name(root.tag) != "Comprobante":
        raise CfdiParseError("El archivo no parece ser un CFDI: falta Comprobante.")

    version = _attr(root, "Version")
    if version and not version.startswith("4."):
        raise CfdiParseError(f"Version CFDI no soportada: {version}.")

    emisor = _first_child(root, "Emisor")
    receptor = _first_child(root, "Receptor")
    if emisor is None or receptor is None:
        raise CfdiParseError("El CFDI no contiene Emisor o Receptor.")

    uuid_value = _extract_uuid(root)
    concepts = _extract_concepts(root)
    airline = _extract_airline(root)
    subtotal = _money(_attr(root, "SubTotal"))
    iva = _extract_iva(root)
    total = _money(_attr(root, "Total"))

    doc = {
        "id": str(uuid.uuid4()),
        "source_name": source_name,
        "version": version or "",
        "serie": _attr(root, "Serie"),
        "folio": _attr(root, "Folio"),
        "fecha": _attr(root, "Fecha"),
        "uuid": uuid_value,
        "emisor_rfc": _attr(emisor, "Rfc", "RFC"),
        "emisor_nombre": _attr(emisor, "Nombre"),
        "receptor_rfc": _attr(receptor, "Rfc", "RFC"),
        "receptor_nombre": _attr(receptor, "Nombre"),
        "subtotal": subtotal,
        "iva": iva,
        "total": total,
        "moneda": _attr(root, "Moneda"),
        "forma_pago": _attr(root, "FormaPago"),
        "metodo_pago": _attr(root, "MetodoPago"),
        "conceptos": concepts,
        "aerolinea": airline,
    }
    doc["folio_completo"] = " ".join(x for x in [doc["serie"], doc["folio"]] if x)
    doc["pasajero"] = airline.get("pasajero", "")
    doc["pnr"] = airline.get("pnr", "")
    return doc


def _extract_uuid(root: ET.Element) -> str:
    timbre = _first_descendant(root, "TimbreFiscalDigital")
    if timbre is None:
        return ""
    return _attr(timbre, "UUID")


def _extract_concepts(root: ET.Element) -> list[dict[str, Any]]:
    conceptos_parent = _first_child(root, "Conceptos")
    if conceptos_parent is None:
        return []

    conceptos: list[dict[str, Any]] = []
    for concepto in _children(conceptos_parent, "Concepto"):
        conceptos.append(
            {
                "descripcion": _attr(concepto, "Descripcion"),
                "cantidad": _number(_attr(concepto, "Cantidad")),
                "valor_unitario": _money(_attr(concepto, "ValorUnitario")),
                "importe": _money(_attr(concepto, "Importe")),
                "impuestos": _extract_taxes(concepto),
            }
        )
    return conceptos


def _extract_taxes(concepto: ET.Element) -> list[dict[str, Any]]:
    taxes: list[dict[str, Any]] = []
    impuestos = _first_child(concepto, "Impuestos")
    if impuestos is None:
        return taxes

    for traslado in _descendants(impuestos, "Traslado"):
        tasa = _attr(traslado, "TasaOCuota")
        taxes.append(
            {
                "tipo": _tax_name(_attr(traslado, "Impuesto")),
                "base": _money(_attr(traslado, "Base")),
                "tasa": _number(tasa),
                "importe": _money(_attr(traslado, "Importe")),
            }
        )
    for retencion in _descendants(impuestos, "Retencion"):
        taxes.append(
            {
                "tipo": f"Retencion {_tax_name(_attr(retencion, 'Impuesto'))}",
                "base": _money(_attr(retencion, "Base")),
                "tasa": _number(_attr(retencion, "TasaOCuota")),
                "importe": _money(_attr(retencion, "Importe")),
            }
        )
    return taxes


def _extract_iva(root: ET.Element) -> str:
    global_impuestos = [
        child for child in _children(root, "Impuestos") if _attr(child, "TotalImpuestosTrasladados")
    ]
    if global_impuestos:
        iva_total = Decimal("0")
        for traslado in _descendants(global_impuestos[-1], "Traslado"):
            if _attr(traslado, "Impuesto") == "002":
                iva_total += _decimal(_attr(traslado, "Importe"))
        if iva_total:
            return _format_decimal(iva_total)
        return _money(_attr(global_impuestos[-1], "TotalImpuestosTrasladados"))

    total = Decimal("0")
    for traslado in _descendants(root, "Traslado"):
        if _attr(traslado, "Impuesto") == "002":
            total += _decimal(_attr(traslado, "Importe"))
    return _format_decimal(total)


def _extract_airline(root: ET.Element) -> dict[str, str]:
    data = {
        "pasajero": "",
        "pnr": "",
        "ruta": "",
        "fecha_vuelo": "",
        "tua": "",
        "otros_cargos": "",
    }

    aerolineas = _first_descendant(root, "Aerolineas")
    if aerolineas is not None:
        data["tua"] = _money(_attr(aerolineas, "TUA"))
        otros_cargos = _first_child(aerolineas, "OtrosCargos")
        if otros_cargos is not None:
            data["otros_cargos"] = _money(_attr(otros_cargos, "TotalCargos"))

    pnr = _first_descendant_text(root, "PNR")
    passenger = _first_descendant_text(root, "PassengerName") or _first_descendant_text(root, "Pasajero")
    comments = " ".join(
        text for text in [_first_descendant_text(root, "Comment"), _first_descendant_text(root, "Comentario")] if text
    )

    data["pnr"] = pnr
    data["pasajero"] = passenger
    data["ruta"] = _regex_value(comments, r"RUTA:\s*([^/]+)")
    data["fecha_vuelo"] = _regex_value(comments, r"FECHA\s+DE\s+VUELO:\s*([^/]+)")
    return data


def _regex_value(value: str, pattern: str) -> str:
    match = re.search(pattern, value, flags=re.IGNORECASE)
    if not match:
        return ""
    return match.group(1).strip(" |")


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1]
    return tag


def _attr(element: ET.Element | None, *names: str) -> str:
    if element is None:
        return ""
    for name in names:
        if name in element.attrib:
            return element.attrib[name].strip()
    lower_lookup = {key.lower(): value for key, value in element.attrib.items()}
    for name in names:
        value = lower_lookup.get(name.lower())
        if value is not None:
            return value.strip()
    return ""


def _children(element: ET.Element, local_name: str) -> list[ET.Element]:
    return [child for child in list(element) if _local_name(child.tag) == local_name]


def _first_child(element: ET.Element, local_name: str) -> ET.Element | None:
    for child in list(element):
        if _local_name(child.tag) == local_name:
            return child
    return None


def _descendants(element: ET.Element, local_name: str) -> list[ET.Element]:
    return [node for node in element.iter() if _local_name(node.tag) == local_name]


def _first_descendant(element: ET.Element, local_name: str) -> ET.Element | None:
    for node in element.iter():
        if _local_name(node.tag) == local_name:
            return node
    return None


def _first_descendant_text(element: ET.Element, local_name: str) -> str:
    node = _first_descendant(element, local_name)
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def _decimal(value: str) -> Decimal:
    if not value:
        return Decimal("0")
    try:
        return Decimal(value)
    except InvalidOperation:
        return Decimal("0")


def _format_decimal(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))}"


def _money(value: str) -> str:
    if not value:
        return ""
    return _format_decimal(_decimal(value))


def _number(value: str) -> str:
    if not value:
        return ""
    normalized = _decimal(value).normalize()
    return format(normalized, "f")


def _tax_name(code: str) -> str:
    return {"001": "ISR", "002": "IVA", "003": "IEPS"}.get(code, code)
