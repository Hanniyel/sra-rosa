"""Parsers de Uber Eats (México): tarjetas de producto y recibos.

Las tarjetas se sacan con extractores/uber_eats_buscar.js; cada una es el innerText de
a[href*=quickView] con saltos de línea cambiados por " | ", por ejemplo:
  "$31.65 (estimado) | Fajita de res | $289.00/kg • Aprox. 0.11 kg por artículo"
  "$58.00 | Mammen Cheese · Queso azul danablu (100 g) | 100 g"
  "$240.00/kg | Bistec para asar"
"""
from __future__ import annotations

import re
from typing import Any, Optional

ETIQUETAS = {"patrocinado", "muchos en stock", "artículos que pediste antes", "pocos en stock",
             "agotado", "nuevo", "oferta", "más vendido"}

_PRECIO = re.compile(r"^\$\s*([\d,]+(?:\.\d+)?)\s*(/kg)?\s*(\(estimado\))?$", re.I)
_KG = re.compile(r"\$\s*([\d,]+(?:\.\d+)?)/kg(?:\s*•\s*Aprox\.\s*([\d.]+)\s*kg por art[ií]culo)?", re.I)


def _f(s: str) -> float:
    return float(s.replace(",", ""))


def parse_tarjeta(t: str) -> Optional[dict[str, Any]]:
    partes = [p.strip() for p in t.split("|") if p.strip()]
    partes = [p for p in partes if p.lower() != "agregar rápido" and not re.match(r"^-\s*\d+\s*%$", p) and not re.match(r"^\d+ por \$", p)]
    if partes:  # descuento: "$239.00/kg $268.00" -> se queda el primer precio (el actual)
        partes[0] = re.sub(r"^(\$[\d,.]+(?:/kg)?(?:\s*\(estimado\))?)\s+\$[\d,.]+.*$", r"\1", partes[0])
    if not partes:
        return None
    m = _PRECIO.match(partes[0])
    if not m:
        return None
    out: dict[str, Any] = {"producto": partes[1] if len(partes) > 1 else "", "etiquetas": []}
    if m.group(2):  # "$240.00/kg": se pide por kilo
        out["precio_kg"] = _f(m.group(1))
        out["por_kilo"] = True
    else:
        out["precio"] = _f(m.group(1))
        out["estimado"] = bool(m.group(3))
    for p in partes[2:]:
        k = _KG.search(p)
        if k:
            out["precio_kg"] = _f(k.group(1))
            if k.group(2):
                out["peso_por_articulo_kg"] = float(k.group(2))
        elif p.lower() in ETIQUETAS:
            out["etiquetas"].append(p)
        else:
            out.setdefault("tamano", p)
    out["agotado"] = any(e.lower() == "agotado" for e in out["etiquetas"])
    return out


def precio_para(tarjeta: dict, gramos: Optional[float] = None, piezas: Optional[float] = None
                ) -> Optional[tuple[float, float]]:
    """(cantidad de artículos a pedir, precio estimado) para cubrir gramos o piezas.
    Productos a granel: agrega 15 % porque las tiendas surten de menos."""
    import math
    if gramos and tarjeta.get("peso_por_articulo_kg"):
        n = math.ceil(gramos * 1.15 / (tarjeta["peso_por_articulo_kg"] * 1000))
        return n, n * tarjeta["precio"]
    if gramos and tarjeta.get("por_kilo"):
        kg = round(gramos * 1.15 / 1000, 2)
        return kg, kg * tarjeta["precio_kg"]
    if "precio" in tarjeta:
        n = piezas or 1
        return n, n * tarjeta["precio"]
    return None


_ITEM_RECIBO = re.compile(r"^(\d+)\n(.+?)\n(?:Peso final: ([\d.]+) kg\n)?MXN ([\d,.]+)/(pc|kg)", re.M)


def parse_recibo(texto: str) -> list[dict[str, Any]]:
    """Texto del recibo (iframe de 'View receipt') -> [{producto, cantidad, peso_final_kg?, precio}]."""
    out = []
    for m in _ITEM_RECIBO.finditer(texto.replace("\r", "")):
        d: dict[str, Any] = {"producto": m.group(2).strip(), "cantidad": int(m.group(1))}
        if m.group(3):
            d["peso_final_kg"] = float(m.group(3))
        d["precio_unitario"] = _f(m.group(4))
        d["por"] = m.group(5)
        out.append(d)
    return out
