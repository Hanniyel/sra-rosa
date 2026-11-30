"""Parser de tarjetas de La Comer (ver extractores/lacomer_buscar.js).

Ejemplos (29/11/2026):
  "Bistec De Aguayon, Res, Selecto |   | 1 kg | $359.00 M.N. | Piezas | Kg"   (se pide por kg)
  "Bistec Organico De Res |   | 360 grs | $248.00 M.N. | Piezas"             (paquete fijo)
La Comer no muestra hora de entrega sin sesión: entrega programada (normalmente al día siguiente).
"""
from __future__ import annotations

import re
from typing import Any, Optional

_PRECIO = re.compile(r"\$([\d,]+(?:\.\d+)?)\s*M\.N\.", re.I)
_TAM = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(kg|grs?|g|ml|l|lt|pzas?|pz)$", re.I)


def parse_tarjeta(t: str) -> Optional[dict[str, Any]]:
    partes = [p.strip() for p in t.split("|") if p.strip()]
    m = _PRECIO.search(t)
    if not partes or not m:
        return None
    precio = float(m.group(1).replace(",", ""))
    tam = next((p for p in partes[1:] if _TAM.match(p)), None)
    marca = partes[1] if len(partes) > 1 and partes[1] != tam and not _PRECIO.search(partes[1]) else ""
    nombre = partes[0].rstrip(", ") + (f" · {marca}" if marca and marca.lower() != "especial" else "")
    out: dict[str, Any] = {"producto": nombre, "agotado": "agotado" in t.lower()}
    por_kilo = any(p.lower() == "kg" for p in partes)  # selector Piezas | Kg
    if por_kilo and tam and tam.lower().replace(" ", "") == "1kg":
        out["precio_kg"] = precio
        out["por_kilo"] = True
    else:
        out["precio"] = precio
        if tam:
            out["tamano"] = tam
            out["producto"] = f"{nombre} ({tam.replace('grs', 'g').replace('gr', 'g')})"
    return out
