"""Frescura: qué comprar en cada entrega para que nada se eche a perder.

Uso:
    python -m carritos.frescura semana.json

semana.json:
{
  "hoy": "2026-11-29",
  "entregas": ["2026-11-30", "2026-12-03"],     # días en que puede llegar un pedido
  "items": [
    {"nombre": "filete de res", "cocinar": "2026-12-04"},
    {"nombre": "perejil fresco", "cocinar": "2026-12-02"},
    {"nombre": "arroz carnaroli", "cocinar": "2026-12-02"},
    {"nombre": "baguette", "cocinar": "2026-12-05", "dias_max": 2}   # opcional: forzar vida útil
  ]
}
Regla: cada cosa va en la ÚLTIMA entrega que llega a tiempo, salvo que dure lo suficiente
para ir en la primera (así se juntan pedidos). Si dura menos que la espera, se marca
"compra el mismo día" o "congela".
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Any, Optional

from .texto import parecido

# Días que aguanta en casa (refri si aplica) en buen estado. Conservador.
VIDA_UTIL = {
    # carnes y pescados frescos
    "filete res": 2, "bistec res": 2, "carne molida": 1, "pollo": 2, "pechuga pollo": 2,
    "pescado": 1, "salmon": 1, "camaron": 1, "cerdo": 2, "chuleta": 2,
    # embutidos y quesos
    "jamon serrano": 21, "tocino": 7, "chorizo": 10, "jamon": 5,
    "queso gruyere": 21, "queso parmesano": 60, "parmesano": 60, "queso crema": 14,
    "queso fresco": 5, "queso panela": 5, "queso azul": 14, "queso cabra": 10, "queso manchego": 21,
    # lácteos y huevo
    "leche": 7, "crema": 10, "mantequilla": 30, "huevo": 21, "yogur": 10,
    "bebida avena": 7,
    # panadería
    "baguette": 2, "pan": 4, "bolillo": 1, "pan molde": 7,
    # hierbas y hojas
    "perejil": 5, "cilantro": 4, "albahaca": 3, "hierbabuena": 4, "menta": 4,
    "lechuga": 4, "espinaca": 3, "arugula": 3,
    # verduras y frutas
    "platano": 4, "fresa": 2, "frutos rojos": 2, "aguacat": 3, "tomat": 6, "jitomat": 6,
    "pimiento": 7, "calabacita": 5, "champinon": 4, "boletus fresco": 3, "chalota": 21,
    "cebolla": 21, "ajo": 30, "papa": 21, "zanahoria": 14, "limon": 14, "manzana": 21,
    "chil serrano": 10,
}
# Lo que no está en la tabla se considera de despensa (dura semanas).
DEFAULT_DIAS = 60
CONGELABLES = ("filete", "bistec", "carne", "pollo", "pechuga", "pescado", "salmon", "camaron",
               "cerdo", "chuleta", "baguette", "pan", "mantequilla")


def vida_util(nombre: str) -> tuple[int, bool]:
    """(días, conocido)."""
    mejor, dias = 0.0, None
    for k, v in VIDA_UTIL.items():
        p = parecido(k, nombre)
        if p > mejor:
            mejor, dias = p, v
    if dias is not None and mejor >= 0.6:
        return dias, True
    return DEFAULT_DIAS, False


def planear(datos: dict) -> dict[str, Any]:
    entregas = sorted(date.fromisoformat(d) for d in datos["entregas"])
    por_entrega: dict[str, list[dict]] = {d.isoformat(): [] for d in entregas}
    avisos = []
    for it in datos["items"]:
        cocinar = date.fromisoformat(it["cocinar"])
        dias, conocido = (it["dias_max"], True) if it.get("dias_max") else vida_util(it["nombre"])
        a_tiempo = [d for d in entregas if d <= cocinar]
        if not a_tiempo:
            avisos.append(f"{it['nombre']}: ninguna entrega llega antes del {cocinar.isoformat()}.")
            continue
        # la primera entrega en la que todavía llega fresco
        validas = [d for d in a_tiempo if (cocinar - d).days <= dias]
        fila = {**it, "vida_util_dias": dias}
        if validas:
            elegida = validas[0]  # la más temprana que aguanta: junta pedidos
        else:
            elegida = a_tiempo[-1]
            espera = (cocinar - elegida).days
            sug = "congélalo al llegar" if any(c in it["nombre"].lower() for c in CONGELABLES) else \
                "cómpralo más cerca del día"
            fila["aviso"] = f"dura ~{dias} días y llega {espera} días antes: {sug}"
            avisos.append(f"{it['nombre']}: {fila['aviso']}")
        fila["dias_en_casa"] = (cocinar - elegida).days
        por_entrega[elegida.isoformat()].append(fila)
    return {"entregas": {d: v for d, v in por_entrega.items() if v}, "avisos": avisos}


def texto(r: dict) -> str:
    lin = []
    for d, items in r["entregas"].items():
        lin.append(f"Entrega {d}:")
        for i in items:
            av = f" ⚠️ {i['aviso']}" if i.get("aviso") else ""
            lin.append(f"  • {i['nombre']} (para el {i['cocinar']}, {i['dias_en_casa']} días en casa){av}")
    if r["avisos"]:
        lin.append("\nAvisos:\n  " + "\n  ".join(r["avisos"]))
    return "\n".join(lin)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("semana")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.semana, encoding="utf-8") as fh:
        r = planear(json.load(fh))
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else texto(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
