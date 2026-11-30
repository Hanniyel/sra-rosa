"""Revisor de carrito: ¿lo que hay en el carrito (o lo que llegó) alcanza para las recetas?

Uso:
    python -m carritos.revisor caso.json                 # antes de pagar
    python -m carritos.revisor caso.json --recibo r.json # después de la entrega
    python -m carritos.revisor caso.json --json          # salida JSON para otro agente

Formato de caso.json: ver README.md (sección "Revisor de carrito").
Sale con código 1 si algo falta, para poder usarlo como "semáforo" antes de pagar.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from typing import Any, Optional

from .cantidades import Cantidad, convertir, parse_paquete, parse_receta
from .texto import clave, parecido, sin_acentos

# Las tiendas surten a granel (carne, verdura) con menos peso del pedido. Pide este margen.
MARGEN_GRANEL = 0.15
# Tolerancia para no marcar faltante por 2-3 %.
TOLERANCIA = 0.03
UMBRAL_PARECIDO = 0.35

OK, JUSTO, FALTA, NO_ESTA, SIN_VERIFICAR, BASICO, YA_TIENES, OTRO_PEDIDO = (
    "OK", "JUSTO", "FALTA", "NO_ESTA", "SIN_VERIFICAR", "BASICO", "YA_TIENES", "OTRO_PEDIDO",
)


def _limpia(nombre: str) -> str:
    n = (nombre or "").strip()
    for p in ("de ", "del "):
        if n.lower().startswith(p):
            n = n[len(p):]
    return n


@dataclass
class Necesidad:
    clave: str
    nombre: str
    recetas: list[str] = field(default_factory=list)
    cantidad: Optional[Cantidad] = None  # None = solo revisar que esté
    textos: list[str] = field(default_factory=list)


@dataclass
class Aporte:
    origen: str  # "carrito" | "despensa" | "basico" | "ya_tienes"
    descripcion: str
    cantidades: list[Cantidad]  # vacío = no se sabe cuánto
    a_granel: bool = False
    peso_articulo_g: Optional[float] = None
    por_parecido: bool = False


def necesidades(recetas: list[dict]) -> dict[str, Necesidad]:
    out: dict[str, Necesidad] = {}
    for r in recetas:
        base = float(r.get("porciones") or 1)
        obj = float(r.get("porciones_objetivo") or base)
        factor = obj / base
        rn = r.get("nombre") or r.get("id") or "receta"
        for ing in r.get("ingredientes", []):
            nombre = _limpia(ing["nombre"])
            k = ing.get("clave") or clave(nombre)
            c = parse_receta(str(ing.get("cantidad", "")))
            if c:
                c = Cantidad(c.valor * factor, c.unidad)
            n = out.get(k)
            if n is None:
                n = out[k] = Necesidad(k, nombre)
            if rn not in n.recetas:
                n.recetas.append(rn)
            n.textos.append(f"{ing.get('cantidad', '')} ({rn})")
            if c:
                if n.cantidad is None:
                    n.cantidad = c
                else:
                    v = convertir(c, n.cantidad.unidad, k, nombre)
                    if v is not None:
                        n.cantidad = Cantidad(n.cantidad.valor + v, n.cantidad.unidad)
    return out


def _asignar(producto: str, para: Optional[list[str]], nec: dict[str, Necesidad]) -> tuple[list[str], bool]:
    """A qué necesidades va un producto. Devuelve (claves, por_parecido)."""
    if para:
        if any(sin_acentos(p.lower()) in ("extra", "otro", "aparte") for p in para):
            return [], False
        ks = []
        for p in para:
            kp = clave(_limpia(p))
            if kp in nec:
                ks.append(kp)
            else:  # el agente escribió el ingrediente con otras palabras
                mejor = max(nec.values(), key=lambda n: parecido(p, n.nombre), default=None)
                if mejor and parecido(p, mejor.nombre) >= UMBRAL_PARECIDO:
                    ks.append(mejor.clave)
        return ks, False
    puntajes = sorted(((parecido(n.nombre, producto), n.clave) for n in nec.values()), reverse=True)
    if puntajes and puntajes[0][0] >= UMBRAL_PARECIDO:
        return [puntajes[0][1]], True
    return [], True


def _cantidades_item(it: dict, entregado: Optional[dict]) -> tuple[list[Cantidad], bool, Optional[float]]:
    n = float(it.get("cantidad", 1) or 1)
    peso_art = it.get("peso_por_articulo_kg")
    peso_art_g = float(peso_art) * 1000 if peso_art else None
    a_granel = peso_art_g is not None or it.get("a_granel", False)
    if entregado is not None:
        if entregado.get("no_llego"):
            return [Cantidad(0, "g"), Cantidad(0, "pz")], a_granel, peso_art_g
        pf = entregado.get("peso_final_kg")
        if pf is not None:
            g = float(pf) * 1000
            cs = [Cantidad(g, "g")]
            if peso_art_g:
                cs.append(Cantidad(g / peso_art_g, "pz"))
            return cs, a_granel, peso_art_g
        n = float(entregado.get("cantidad", n) or n)
    if peso_art_g:
        return [Cantidad(n * peso_art_g, "g"), Cantidad(n, "pz")], True, peso_art_g
    paq = parse_paquete(it.get("producto", ""))
    if paq:
        return [Cantidad(c.valor * n, c.unidad) for c in paq], a_granel, None
    # Sin tamaño en el nombre ("Malla de ajo", "Manojo de cilantro"): cuenta como n piezas
    # como mínimo, que basta cuando la receta pide 1 diente o 1 rama.
    return [Cantidad(n, "pz")], a_granel, None


def _empata_recibo(carrito: list[dict], recibo: list[dict]) -> list[Optional[dict]]:
    usados: set[int] = set()
    out: list[Optional[dict]] = []
    for it in carrito:
        best, bi = 0.0, -1
        for i, r in enumerate(recibo):
            if i in usados:
                continue
            if r["producto"].strip().lower() == it["producto"].strip().lower():
                best, bi = 1.0, i
                break
            p = parecido(it["producto"], r["producto"])
            if p > best:
                best, bi = p, i
        if bi >= 0 and best >= 0.6:
            usados.add(bi)
            out.append(recibo[bi])
        else:
            out.append({"producto": it["producto"], "no_llego": True})
    return out


def _fusionar(nec: dict[str, Necesidad], grupos: list[list[str]]) -> dict[str, str]:
    """Si un mismo producto cubre varias necesidades (p. ej. 'mantequilla sin sal' del puré y
    'mantequilla' de las galletas), se suman en una sola. Devuelve clave vieja -> clave nueva."""
    destino = {k: k for k in nec}

    def raiz(k: str) -> str:
        while destino[k] != k:
            k = destino[k]
        return k

    for g in grupos:
        g = [raiz(k) for k in g if k in nec]
        if len(g) < 2:
            continue
        base = g[0]
        for k in g[1:]:
            if k == base:
                continue
            a, b = nec[base], nec[k]
            if b.cantidad is not None:
                if a.cantidad is None:
                    a.cantidad = b.cantidad
                else:
                    v = convertir(b.cantidad, a.cantidad.unidad, a.clave, a.nombre)
                    if v is not None:
                        a.cantidad = Cantidad(a.cantidad.valor + v, a.cantidad.unidad)
            if b.nombre.lower() not in a.nombre.lower():
                a.nombre = f"{a.nombre} + {b.nombre}"
            a.recetas += [r for r in b.recetas if r not in a.recetas]
            a.textos += b.textos
            destino[k] = base
            del nec[k]
    return {k: raiz(k) for k in destino}


def revisar(caso: dict, recibo: Optional[list[dict]] = None) -> dict[str, Any]:
    nec = necesidades(caso.get("recetas", []))
    sin_receta: list[str] = []
    por_parecido: list[str] = []
    entregas: list[dict] = []

    carrito = (caso.get("carrito") or {}).get("items", [])
    asignaciones = [_asignar(it["producto"], it.get("para"), nec) for it in carrito]
    mapa = _fusionar(nec, [ks for ks, _ in asignaciones if len(ks) > 1])
    aportes: dict[str, list[Aporte]] = {k: [] for k in nec}

    for b in caso.get("basicos", []):
        for k, n in nec.items():
            if parecido(b, n.nombre) >= 0.6:
                aportes[k].append(Aporte("basico", b, []))
    for t in caso.get("ya_tienes", []):
        for k, n in nec.items():
            if parecido(t, n.nombre) >= 0.6:
                aportes[k].append(Aporte("ya_tienes", t, []))
    for t in caso.get("otro_pedido", []):  # va en otra entrega (p. ej. lo fresco del jueves)
        for k, n in nec.items():
            if parecido(t, n.nombre) >= 0.6:
                aportes[k].append(Aporte("otro_pedido", t, []))
    for d in caso.get("despensa", []):
        cs = []
        if d.get("cantidad") is not None:
            c = parse_receta(f"{d['cantidad']} {d.get('unidad') or ''}")
            if c:
                cs = [c]
        for k, n in nec.items():
            if parecido(d["nombre"], n.nombre) >= 0.6:
                aportes[k].append(Aporte("despensa", d["nombre"], cs))

    recibo_items = _empata_recibo(carrito, recibo) if recibo is not None else [None] * len(carrito)
    for it, ent, (ks, fuzzy) in zip(carrito, recibo_items, asignaciones):
        ks = list(dict.fromkeys(mapa[k] for k in ks))
        cs, granel, peso_art_g = _cantidades_item(it, ent)
        if ent is not None:
            pedido, _, _ = _cantidades_item(it, None)
            entregas.append(_comparar_entrega(it, pedido, cs, ent))
        if not ks:
            if not (it.get("para") and any(sin_acentos(p.lower()) == "extra" for p in it["para"])):
                sin_receta.append(it["producto"])
            continue
        if fuzzy:
            por_parecido.append(f"{it['producto']} → {nec[ks[0]].nombre}")
        cant = it.get("cantidad", 1)
        desc = f"{cant:g} × {it['producto']}" if isinstance(cant, (int, float)) else it["producto"]
        for k in ks:
            aportes[k].append(Aporte("carrito", desc, cs, granel, peso_art_g, fuzzy))

    filas = []
    for k, n in nec.items():
        filas.append(_evaluar(n, aportes[k], despues=recibo is not None))
    orden = {NO_ESTA: 0, FALTA: 1, SIN_VERIFICAR: 2, JUSTO: 3, OK: 4, OTRO_PEDIDO: 5, YA_TIENES: 6, BASICO: 7}
    filas.sort(key=lambda f: (orden.get(f["estado"], 9), f["ingrediente"]))
    problemas = [f for f in filas if f["estado"] in (NO_ESTA, FALTA)]
    return {
        "modo": "entrega" if recibo is not None else "carrito",
        "tienda": (caso.get("carrito") or {}).get("tienda"),
        "alcanza": not problemas,
        "filas": filas,
        "productos_sin_receta": sin_receta,
        "asignados_por_parecido": por_parecido,
        "entrega_vs_pedido": [e for e in entregas if e["estado"] != "completo"],
    }


def _comparar_entrega(it: dict, pedido: list[Cantidad], llego: list[Cantidad], ent: dict) -> dict:
    if ent.get("no_llego"):
        return {"producto": it["producto"], "estado": "no llegó", "pedido": _fmt(pedido), "llegó": "nada"}
    for cp in pedido:
        for cl in llego:
            if cp.unidad == cl.unidad and cp.valor > 0:
                pct = cl.valor / cp.valor
                if pct < 0.92:
                    return {"producto": it["producto"], "estado": "llegó menos", "pedido": str(cp),
                            "llegó": str(cl), "porcentaje": round(pct * 100)}
                return {"producto": it["producto"], "estado": "completo"}
    return {"producto": it["producto"], "estado": "completo"}


def _fmt(cs: list[Cantidad]) -> str:
    return " / ".join(str(c) for c in cs) or "?"


def _evaluar(n: Necesidad, aps: list[Aporte], despues: bool) -> dict[str, Any]:
    fila: dict[str, Any] = {
        "ingrediente": n.nombre,
        "recetas": n.recetas,
        "necesitas": str(n.cantidad) if n.cantidad else "un poco",
        "cubre": [a.descripcion + (f" [{a.origen}]" if a.origen != "carrito" else "") for a in aps],
    }
    if not aps:
        fila.update(estado=NO_ESTA, nota="No está en el carrito ni en la despensa.")
        return fila
    if all(a.origen == "otro_pedido" for a in aps):
        fila.update(estado=OTRO_PEDIDO, nota="Va en otro pedido.")
        return fila
    aps = [a for a in aps if a.origen != "otro_pedido"] or aps
    if n.cantidad is None:
        origenes = {a.origen for a in aps}
        fila["estado"] = BASICO if origenes == {"basico"} else YA_TIENES if origenes <= {"ya_tienes", "basico", "despensa"} else OK
        return fila
    if all(a.origen in ("basico", "ya_tienes") for a in aps):
        fila["estado"] = BASICO if aps[0].origen == "basico" else YA_TIENES
        fila["nota"] = "Revisa que te alcance: la receta pide " + str(n.cantidad)
        return fila

    total, desconocido, granel = 0.0, False, False
    for a in aps:
        if a.origen in ("basico", "ya_tienes"):
            desconocido = True
            continue
        v = None
        for c in a.cantidades:
            v = convertir(c, n.cantidad.unidad, n.clave, n.nombre, a.peso_articulo_g)
            if v is not None:
                break
        if v is None:
            desconocido = True
        else:
            total += v
            granel = granel or a.a_granel
    need = n.cantidad.valor
    u = n.cantidad.unidad
    fila["tienes"] = str(Cantidad(round(total, 1), u))
    if total >= need * (1 - TOLERANCIA):
        extra = need * (1 + MARGEN_GRANEL) - total
        if u == "pz":
            extra = round(extra)  # medio chalote de margen no cuenta
        if granel and not despues and extra >= 1:
            fila["estado"] = JUSTO
            fila["nota"] = (f"Producto a granel sin margen: las tiendas suelen surtir menos peso. "
                            f"Agrega ~{Cantidad(round(extra), u)}.")
        else:
            fila["estado"] = OK
    elif desconocido:
        fila["estado"] = SIN_VERIFICAR
        fila["nota"] = "Hay producto pero no sé cuánto trae; revisa el tamaño."
    else:
        fila["estado"] = FALTA
        fila["faltan"] = str(Cantidad(round(need - total, 1), u))
        fila["nota"] = f"Faltan {fila['faltan']}."
    return fila


ICONO = {OTRO_PEDIDO: "📦", OK: "✅", JUSTO: "⚠️", FALTA: "❌", NO_ESTA: "❌", SIN_VERIFICAR: "❓", BASICO: "🧂", YA_TIENES: "🏠"}


def texto(res: dict[str, Any]) -> str:
    lin = []
    avisos = sum(1 for f in res["filas"] if f["estado"] in (JUSTO, SIN_VERIFICAR))
    titulo = "Lo que llegó" if res["modo"] == "entrega" else "Carrito"
    lin.append(f"{titulo} de {res.get('tienda') or 'la tienda'}: "
               + ("NO ALCANZA ❌" if not res["alcanza"] else
                  f"ALCANZA, con {avisos} aviso(s) ⚠️" if avisos else "ALCANZA ✅"))
    for f in res["filas"]:
        extra = f" — {f['nota']}" if f.get("nota") else ""
        tiene = f" | tienes {f['tienes']}" if "tienes" in f else ""
        lin.append(f"{ICONO.get(f['estado'], '·')} {f['estado']:<13} {f['ingrediente']}: "
                   f"necesitas {f['necesitas']}{tiene}{extra}")
    if res["entrega_vs_pedido"]:
        lin.append("\nLa tienda entregó menos de lo pedido:")
        for e in res["entrega_vs_pedido"]:
            pct = f" ({e['porcentaje']} %)" if "porcentaje" in e else ""
            lin.append(f"  • {e['producto']}: pediste {e['pedido']}, llegó {e['llegó']}{pct}")
    if res["productos_sin_receta"]:
        lin.append("\nEn el carrito pero no son de ninguna receta: " + ", ".join(res["productos_sin_receta"]))
    if res["asignados_por_parecido"]:
        lin.append("\nAsignados por parecido de nombre (verifica): " + "; ".join(res["asignados_por_parecido"]))
    return "\n".join(lin)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("caso")
    ap.add_argument("--recibo", help="JSON con lo que llegó (lista de items o {items: [...]})")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.caso, encoding="utf-8") as fh:
        caso = json.load(fh)
    recibo = None
    if a.recibo:
        with open(a.recibo, encoding="utf-8") as fh:
            r = json.load(fh)
        recibo = r["items"] if isinstance(r, dict) else r
    res = revisar(caso, recibo)
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else texto(res))
    return 0 if res["alcanza"] else 1


if __name__ == "__main__":
    sys.exit(main())
