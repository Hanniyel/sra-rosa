"""Cantidades: de recetas de Cookidoo y de productos de tienda a (número, unidad base).

Unidades base: "g", "ml", "pz". Las cantidades "pequeñas" (cdita, pizca, gotas, rama...)
no se convierten: solo se revisa que el ingrediente esté.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from .texto import sin_acentos

FRACC = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}

UNIDADES = {
    "g": ("g", 1), "gr": ("g", 1), "grs": ("g", 1), "gramo": ("g", 1), "gramos": ("g", 1),
    "kg": ("g", 1000), "kilo": ("g", 1000), "kilos": ("g", 1000),
    "ml": ("ml", 1), "l": ("ml", 1000), "lt": ("ml", 1000), "lts": ("ml", 1000),
    "litro": ("ml", 1000), "litros": ("ml", 1000),
    "pza": ("pz", 1), "pzas": ("pz", 1), "pz": ("pz", 1), "pieza": ("pz", 1), "piezas": ("pz", 1),
    "un": ("pz", 1), "und": ("pz", 1), "unidades": ("pz", 1), "pc": ("pz", 1),
    "diente": ("pz", 1), "dientes": ("pz", 1), "cubo": ("pz", 1), "cubos": ("pz", 1),
    "lata": ("pz", 1), "latas": ("pz", 1), "paquete": ("pz", 1), "paquetes": ("pz", 1),
}

PEQUENAS = {
    "cda", "cdas", "cdita", "cditas", "cucharada", "cucharadas", "cucharadita", "cucharaditas",
    "pizca", "pizcas", "taza", "tazas", "chorrito", "ramita", "ramitas", "rama", "ramas",
    "hoja", "hojas", "manojo", "gota", "gotas", "al", "c", "pellizco", "pellizcos",
}

# Gramos por pieza aproximados, para cuando la receta pide piezas y la tienda vende por peso
# (o al revés). Solo frutas/verduras comunes en CDMX.
PESO_PIEZA_G = {
    "chil serrano": 10, "serrano": 10, "chil jalapeno": 25, "jalapeno": 25,
    "tomat verd": 50, "tomat": 120, "cebolla": 250, "cebolla morada": 250,
    "papa": 250, "zanahoria": 90, "limon": 40, "aguacat": 200, "ajo": 5, "huevo": 55,
    "calabacita": 200, "pimiento": 180, "pepino": 250, "platano": 150, "manzana": 200,
}

LIQUIDOS = ("leche", "crema", "caldo", "agua", "aceite", "jugo", "vinagre", "vino", "salsa", "bebida",
            "brandy", "licor", "ron", "tequila", "cerveza")


@dataclass
class Cantidad:
    valor: float
    unidad: str  # "g" | "ml" | "pz"

    def __str__(self) -> str:
        v = self.valor
        if self.unidad in ("g", "ml") and v >= 1000:
            return f"{v / 1000:.2f} {'kg' if self.unidad == 'g' else 'L'}".replace(".00", "")
        return f"{v:g} {self.unidad}"


def _num(t: str) -> str:
    t = (t or "").strip().lower().replace(",", ".")
    for k, v in FRACC.items():
        t = t.replace(k, f" {v} ")
    return t


def parse_receta(desc: str) -> Optional[Cantidad]:
    """Cantidad de una receta de Cookidoo. '1000 g' -> 1000 g; '1' -> 1 pz;
    '3 - 4 gotas' / '1 cdita' / '1 pizca' -> None (solo presencia)."""
    t = _num(desc)
    m = re.match(
        r"^\s*(\d+(?:\.\d+)?)(?:\s*/\s*(\d+))?(?:\s*-\s*(\d+(?:\.\d+)?))?\s*([a-zA-Záéíóúñ]+)?", t
    )
    if not m:
        return None
    n = float(m.group(1))
    if m.group(2):
        n = n / float(m.group(2))
    if m.group(3):  # rango "1 - 2": usar el máximo
        n = max(n, float(m.group(3)))
    u = sin_acentos(m.group(4) or "")
    if not u:
        return Cantidad(n, "pz")
    if u in PEQUENAS:
        return None
    if u in UNIDADES:
        base, f = UNIDADES[u]
        return Cantidad(n * f, base)
    return Cantidad(n, "pz")


_PAQ = re.compile(
    r"\(\s*(?:unidad:\s*)?(\d+(?:[.,]\d+)?)\s*(?:x\s*(\d+(?:[.,]\d+)?)\s*)?([a-zA-Z]+)\b[^)]*\)",
    re.I,
)


def parse_paquete(producto: str) -> list[Cantidad]:
    """Lo que trae UNA unidad del producto según su nombre.
    'Mantequilla (225 g)' -> [225 g]; 'Leche (1 L)' -> [1000 ml];
    'Huevos (18 un)' -> [18 pz]; 'Knorr (8 x 10,5 g)' -> [8 pz, 84 g];
    'Cebolla blanca (unidad: 300 g aprox)' -> [300 g]."""
    out: list[Cantidad] = []
    for m in _PAQ.finditer(producto or ""):
        a = float(m.group(1).replace(",", "."))
        b = m.group(2)
        u = sin_acentos(m.group(3).lower())
        if u not in UNIDADES:
            continue
        base, f = UNIDADES[u]
        if b:
            out.append(Cantidad(a, "pz"))
            out.append(Cantidad(a * float(b.replace(",", ".")) * f, base))
        else:
            out.append(Cantidad(a * f, base))
    return out


def peso_pieza(clave_ing: str) -> Optional[float]:
    if clave_ing in PESO_PIEZA_G:
        return PESO_PIEZA_G[clave_ing]
    for k, v in PESO_PIEZA_G.items():
        if set(k.split()) <= set(clave_ing.split()):
            return v
    return None


def es_liquido(nombre: str) -> bool:
    n = sin_acentos(nombre.lower())
    return any(p in n for p in LIQUIDOS)


def convertir(c: Cantidad, a_unidad: str, clave_ing: str, nombre: str = "",
              peso_articulo_g: Optional[float] = None) -> Optional[float]:
    """Convierte c a a_unidad si se puede (g<->ml en líquidos, pz<->g con peso por pieza)."""
    if c.unidad == a_unidad:
        return c.valor
    pares = {c.unidad, a_unidad}
    if pares == {"g", "ml"} and (es_liquido(nombre) or es_liquido(clave_ing)):
        return c.valor  # aprox densidad 1 (así lo hace Cookidoo con leche/crema)
    if "pz" in pares and pares & {"g", "ml"}:
        pp = peso_articulo_g or peso_pieza(clave_ing)
        if not pp:
            return None
        return c.valor * pp if c.unidad == "pz" else c.valor / pp
    return None
