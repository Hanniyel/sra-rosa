"""Elige dónde comprar: compara tiendas/apps por costo total y tiempo de entrega.

Uso:
    python -m carritos.elegir candidatos.json            # usa el "modo" del archivo
    python -m carritos.elegir candidatos.json --urgente  # el tiempo pesa mucho
    python -m carritos.elegir candidatos.json --normal   # manda el precio
    python -m carritos.elegir candidatos.json --json

candidatos.json (lo llena el agente que buscó en cada sitio, ver skill buscar-tiendas):
{
  "modo": "urgente" | "normal",
  "lista": ["papa", "bistec de res", "queso azul", ...],      # lo que hay que comprar
  "candidatos": [
    {
      "tienda": "Sumesa Oaxaca", "app": "uber-eats",
      "eta_min": 17,                       # minutos hasta que llega (o hasta la hora programada)
      "espera_min": 0,                     # si está cerrada: minutos hasta que abre
      "envio": 0, "cuotas": 0,             # envío y cuotas fijas
      "cuota_pct": 0.12, "propina": 25,    # servicio en % del subtotal (Uber) y propina
      "minimo": 0,                         # compra mínima, si la hay
      "precios": {"papa": 49.9, "bistec de res": 287.2, ...},  # solo lo que SÍ tiene
      "sustituciones": ["queso azul -> gorgonzola"]             # opcional
    }
  ]
}
Lo que no está en "precios" se considera que esa tienda no lo tiene. También prueba
combinaciones de 2 tiendas (dos pedidos) cuando ninguna sola tiene todo.
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
from typing import Any, Optional

# Cuánto "vale" cada minuto de espera, en pesos, según el modo.
VALOR_MINUTO = {"urgente": 15.0, "normal": 0.3}
# En urgente, más de esto ya no sirve (salvo que no haya otra cosa).
ETA_MAX_URGENTE = 75
# Cada producto que no se consigue en ninguna opción elegida.
PENALIZA_FALTANTE = {"urgente": 400.0, "normal": 250.0}
PENALIZA_SUSTITUCION = 40.0
# Un segundo pedido es otra entrega que recibir.
PENALIZA_PEDIDO_EXTRA = 30.0


def _opcion(cands: list[dict], lista: list[str], modo: str) -> dict[str, Any]:
    asignacion: dict[str, str] = {}
    productos = 0.0
    for item in lista:
        mejores = [(c["precios"][item], c["tienda"]) for c in cands if item in c.get("precios", {})]
        if mejores:
            p, t = min(mejores)
            asignacion[item] = t
            productos += p
    usadas = [c for c in cands if c["tienda"] in asignacion.values()] or cands[:1]
    fees = 0.0
    for c in usadas:
        sub_c = sum(c["precios"][i] for i, t in asignacion.items() if t == c["tienda"])
        # "cuota_pct" (servicio de Uber ~12 %) y "propina" se calculan sobre lo que de verdad
        # se compra en esa tienda; "cuotas" es un fijo.
        fees += (float(c.get("envio", 0)) + float(c.get("cuotas", 0))
                 + float(c.get("cuota_pct", 0)) * sub_c + float(c.get("propina", 0)))
    # compra mínima: si no se llega, se paga la diferencia (aprox) para no quedar corto
    for c in usadas:
        sub = sum(c["precios"][i] for i, t in asignacion.items() if t == c["tienda"])
        if c.get("minimo") and sub < c["minimo"]:
            fees += c["minimo"] - sub
    # "espera_min": minutos hasta que abre la tienda (Uber: "Abre a las 7:00 a.m.")
    eta = max(float(c.get("eta_min", 60)) + float(c.get("espera_min", 0)) for c in usadas)
    faltan = [i for i in lista if i not in asignacion]
    sust = [s for c in usadas for s in c.get("sustituciones", [])]
    costo = productos + fees
    puntaje = (costo + VALOR_MINUTO[modo] * eta + PENALIZA_FALTANTE[modo] * len(faltan)
               + PENALIZA_SUSTITUCION * len(sust) + PENALIZA_PEDIDO_EXTRA * (len(usadas) - 1))
    if modo == "urgente" and eta > ETA_MAX_URGENTE:
        puntaje += 10_000
    return {
        "tiendas": [f"{c['tienda']} ({c.get('app', '?')})" for c in usadas],
        "pedidos": len(usadas),
        "costo_total": round(costo, 2),
        "productos": round(productos, 2),
        "envio_y_cuotas": round(fees, 2),
        "eta_min": round(eta),
        "faltan": faltan,
        "sustituciones": sust,
        "donde_va_cada_cosa": asignacion if len(usadas) > 1 else None,
        "puntaje": round(puntaje, 1),
    }


def elegir(datos: dict, modo: Optional[str] = None) -> dict[str, Any]:
    modo = modo or datos.get("modo", "normal")
    cands = datos["candidatos"]
    lista = datos.get("lista") or sorted({i for c in cands for i in c.get("precios", {})})
    opciones = [_opcion([c], lista, modo) for c in cands]
    completas = [o for o in opciones if not o["faltan"]]
    if not completas or modo == "normal":
        for a, b in itertools.combinations(cands, 2):
            o = _opcion([a, b], lista, modo)
            if o["pedidos"] == 2:
                opciones.append(o)
    opciones.sort(key=lambda o: o["puntaje"])
    mejor = opciones[0] if opciones else None
    return {"modo": modo, "lista": lista, "mejor": mejor, "opciones": opciones[:6],
            "por_que": _por_que(mejor, opciones, modo) if mejor else "No hay candidatos."}


def _por_que(m: dict, ops: list[dict], modo: str) -> str:
    partes = [f"{' + '.join(m['tiendas'])}: ${m['costo_total']:,.2f} en total, llega en ~{m['eta_min']} min"]
    if m["faltan"]:
        partes.append(f"no consigue: {', '.join(m['faltan'])}")
    otras = [o for o in ops[1:] if o["tiendas"] != m["tiendas"]]
    if otras:
        o = otras[0]
        dif = o["costo_total"] - m["costo_total"]
        dt = o["eta_min"] - m["eta_min"]
        partes.append(
            f"la siguiente ({' + '.join(o['tiendas'])}) cuesta {'$%.0f más' % dif if dif >= 0 else '$%.0f menos' % -dif}"
            f" y tarda {'%d min más' % dt if dt >= 0 else '%d min menos' % -dt}"
        )
    pref = "Urgente: pesa más el tiempo." if modo == "urgente" else "Sin prisa: pesa más el precio."
    return pref + " " + "; ".join(partes) + "."


def texto(r: dict) -> str:
    lin = [r["por_que"], ""]
    for i, o in enumerate(r["opciones"], 1):
        falt = f" | faltan: {', '.join(o['faltan'])}" if o["faltan"] else ""
        lin.append(f"{i}. {' + '.join(o['tiendas'])}: ${o['costo_total']:,.2f} "
                   f"(productos ${o['productos']:,.2f} + envío/cuotas ${o['envio_y_cuotas']:,.2f}), "
                   f"~{o['eta_min']} min{falt}")
    return "\n".join(lin)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidatos")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--urgente", action="store_const", dest="modo", const="urgente")
    g.add_argument("--normal", action="store_const", dest="modo", const="normal")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.candidatos, encoding="utf-8") as fh:
        datos = json.load(fh)
    r = elegir(datos, a.modo)
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else texto(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
