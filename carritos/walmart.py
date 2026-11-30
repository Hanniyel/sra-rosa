"""Parser de tarjetas de Walmart México (ver extractores/walmart_buscar.js).

Ejemplos (29/11/2026):
  "Bistec de Res por kg peso Aproximado por charola 700 a 800 g | Destacado | Agregar | $25600/kg |
   precio actual $256.00/kg | El precio final puede cambiar según el peso | ... | Envío, llega mañana 7am | ..."
  "Bistec De Res Marketside Marinado 500 G | ... | precio actual $136.00 | ... | Envío, llega mañana 7am"
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Optional

_PRECIO = re.compile(r"precio actual \$([\d,]+(?:\.\d+)?)(/kg)?", re.I)
_CHAROLA = re.compile(r"(\d+(?:[.,]\d+)?)\s*a\s*(\d+(?:[.,]\d+)?)\s*(g|kg)\b", re.I)
_ENVIO = re.compile(r"Env[ií]o, llega ([^|]+)", re.I)


def _f(s: str) -> float:
    return float(s.replace(",", ""))


def parse_tarjeta(t: str) -> Optional[dict[str, Any]]:
    partes = [p.strip() for p in t.split("|") if p.strip()]
    m = _PRECIO.search(t)
    if not partes or not m:
        return None
    # El nombre aparece dos veces en la tarjeta; lo primero puede ser una etiqueta
    # ("En el carrito de 200+ personas", "Destacado").
    repetidas = [p for p in partes if partes.count(p) > 1 and len(p) > 8]
    nombre = repetidas[0] if repetidas else partes[0]
    out: dict[str, Any] = {"producto": nombre, "agotado": "agotado" in t.lower(),
                           "patrocinado": "Patrocinado" in partes}
    if m.group(2):
        out["precio_kg"] = _f(m.group(1))
        out["por_kilo"] = True
        c = _CHAROLA.search(nombre)
        if c:  # "charola 700 a 800 g": cada artículo pesa ~el promedio
            f = 1000 if c.group(3).lower() == "kg" else 1
            prom = (_f(c.group(1)) + _f(c.group(2))) / 2 * f / 1000
            out["peso_por_articulo_kg"] = round(prom, 3)
            out["precio"] = round(prom * out["precio_kg"], 2)
            out["estimado"] = True
    else:
        out["precio"] = _f(m.group(1))
    e = _ENVIO.search(t)
    if e:
        out["entrega"] = e.group(1).strip()
    return out


def eta_minutos(entrega: str, ahora: Optional[datetime] = None) -> Optional[int]:
    """'mañana 7am' / 'hoy 3pm' / 'hoy' -> minutos desde ahora (aprox)."""
    ahora = ahora or datetime.now()
    t = entrega.lower().strip()
    dia = ahora.date()
    if t.startswith("mañana") or t.startswith("manana"):
        dia = dia + timedelta(days=1)
    elif not t.startswith("hoy"):
        return None
    h = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not h:
        return 180 if t.startswith("hoy") else int((datetime.combine(dia, datetime.min.time()) + timedelta(hours=10) - ahora).total_seconds() // 60)
    hora = int(h.group(1)) % 12 + (12 if h.group(3) == "pm" else 0)
    cuando = datetime.combine(dia, datetime.min.time()) + timedelta(hours=hora, minutes=int(h.group(2) or 0))
    return max(0, int((cuando - ahora).total_seconds() // 60))
