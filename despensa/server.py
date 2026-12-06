# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "mcp>=1.9,<2",
#   "cookidoo-api>=0.19",
#   "python-dotenv>=1.0",
#   "uvicorn>=0.30",
#   "tzdata",
# ]
# ///
"""Despensa: inventario de cocina + recomendaciones de recetas de Cookidoo.

Servidor MCP local (stdio). Guarda todo en SQLite junto a este archivo.
Usa las mismas credenciales de Cookidoo que el conector `cookidoo`
(~/.cookidoo.env, o la ruta en COOKIDOO_ENV_FILE).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

from mcp.server.fastmcp import FastMCP

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("DESPENSA_DB", BASE / "despensa.db"))
ENV_FILE = Path(os.getenv("COOKIDOO_ENV_FILE", Path.home() / ".cookidoo.env"))

mcp = FastMCP(
    "despensa",
    instructions=(
        "Despensa de la casa. Úsala para saber qué hay en casa, registrar compras "
        "(Walmart, Costco, Uber Eats, Rappi, tienda, etc.) y recomendar recetas de "
        "Cookidoo con lo que hay. Al registrar compras, convierte cada producto a un "
        "nombre genérico de ingrediente en español (p. ej. 'Pechuga de pollo Bachoco 1 kg' "
        "-> nombre='pechuga de pollo', producto='Pechuga de pollo Bachoco 1 kg'). "
        "No agregues a la despensa artículos que no son comida (limpieza, higiene). "
        "La despensa la comparten Felipe y Amanda. Si ver_despensa dice que hay correos "
        "de compra pendientes, léelos con correos_pendientes, registra cada pedido con "
        "registrar_compra (referencia = número de pedido) y márcalos con marcar_correo. "
        "Las notas privadas de la casa (dirección, cuentas, navegadores, familia, menú de la semana) "
        "viven aquí y no en el repo público: léelas con leer_notas al empezar una tarea de cocina o "
        "compras, y guarda lo nuevo que el otro deba saber con guardar_nota."
    ),
)

# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id INTEGER PRIMARY KEY,
  nombre TEXT NOT NULL,
  clave TEXT NOT NULL UNIQUE,
  categoria TEXT,
  cantidad REAL,
  unidad TEXT,
  caducidad TEXT,
  alias TEXT,
  producto TEXT,
  origen TEXT,
  agotado INTEGER NOT NULL DEFAULT 0,
  actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS compras (
  id INTEGER PRIMARY KEY,
  tienda TEXT NOT NULL,
  fecha TEXT NOT NULL,
  total REAL,
  referencia TEXT,
  items_json TEXT NOT NULL,
  creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS basicos (
  clave TEXT PRIMARY KEY,
  nombre TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cocinadas (
  receta_id TEXT NOT NULL,
  fecha TEXT NOT NULL,
  nombre TEXT,
  origen TEXT,
  deltas_json TEXT NOT NULL,
  creado TEXT NOT NULL,
  PRIMARY KEY (receta_id, fecha)
);
CREATE TABLE IF NOT EXISTS notas (
  tema TEXT PRIMARY KEY,
  texto TEXT NOT NULL,
  autor TEXT,
  actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS correos (
  id INTEGER PRIMARY KEY,
  recibido TEXT NOT NULL,
  de TEXT,
  asunto TEXT,
  texto TEXT,
  estado TEXT NOT NULL DEFAULT 'pendiente',
  nota TEXT
);
CREATE TABLE IF NOT EXISTS recetas_cache (
  id TEXT PRIMARY KEY,
  json TEXT NOT NULL,
  obtenido TEXT NOT NULL
);
"""

BASICOS_DEFAULT = ["agua", "sal", "pimienta", "aceite", "hielo"]


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if con.execute("SELECT COUNT(*) FROM basicos").fetchone()[0] == 0:
        con.executemany(
            "INSERT OR IGNORE INTO basicos VALUES (?, ?)",
            [(clave(b), b) for b in BASICOS_DEFAULT],
        )
        con.commit()
    return con


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Normalización de nombres (español)
# ---------------------------------------------------------------------------

STOP = {
    "de", "del", "la", "el", "los", "las", "en", "y", "con", "sin", "para", "al",
    "a", "o", "u", "un", "una", "unos", "unas", "fresco", "fresca", "frescos",
    "frescas", "picado", "picada", "picados", "picadas", "entero", "entera",
    "natural", "pieza", "piezas", "pza", "pzas", "kg", "g", "gr", "ml", "l", "lt",
    "taza", "tazas", "cda", "cdita", "cucharada", "cucharadas", "cucharadita",
    "cucharaditas", "pizca", "al", "gusto", "trozos", "trozo", "rodajas",
    "cubos", "tiras", "molido", "molida", "fina", "fino", "grande", "grandes",
    "mediano", "mediana", "medianos", "medianas", "chico", "chica", "pequeno",
    "pequena", "opcional", "aprox", "mas", "extra", "virgen",
}

# Sinónimos México/España -> forma común (después de stem)
SINONIMOS = {
    "jitomat": "tomat",
    "patat": "papa",
    "pap": "papa",
    "aguacat": "aguacat",
    "palta": "aguacat",
    "elot": "maiz",
    "choclo": "maiz",
    "frijol": "judia",
    "alubia": "judia",
    "zumo": "jugo",
    "nata": "crema",
    "calabacin": "calabacita",
    "calabacit": "calabacita",
    "guisant": "chicharo",
    "chicharo": "chicharo",
    "gamba": "camaron",
    "langostino": "camaron",
    "camaron": "camaron",
    "mantequill": "mantequill",
    "cerdo": "cerdo",
    "puerco": "cerdo",
    "res": "ternera",
    "vacuno": "ternera",
    "betabel": "remolacha",
    "durazno": "melocoton",
    "pimiento": "pimiento",
    "morron": "pimiento",
    "cacahuat": "cacahuet",
    "mani": "cacahuet",
}


def sin_acentos(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)
    )


def stem(w: str) -> str:
    w = w.rstrip("s") if len(w) > 3 else w
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return SINONIMOS.get(w, w)


def tokens(s: str) -> set[str]:
    s = sin_acentos((s or "").lower())
    s = re.sub(r"[^a-z0-9ñ ]+", " ", s)
    out = set()
    for w in s.split():
        if w in STOP or w.isdigit() or len(w) < 2:
            continue
        out.add(stem(w))
    return out


def clave(s: str) -> str:
    return " ".join(sorted(tokens(s))) or sin_acentos(s.lower()).strip()


def coincide(ingrediente: str, item_tokens_list: list[set[str]]) -> bool:
    ti = tokens(ingrediente)
    if not ti:
        return False
    for tp in item_tokens_list:
        if not tp:
            continue
        if tp <= ti or ti <= tp:
            return True
    return False


# ---------------------------------------------------------------------------
# Modelos de entrada
# ---------------------------------------------------------------------------


class ItemEntrada(BaseModel):
    nombre: str = Field(description="Ingrediente genérico en español, p. ej. 'pechuga de pollo', 'leche', 'jitomate'.")
    cantidad: Optional[float] = Field(None, description="Cantidad numérica (opcional).")
    unidad: Optional[str] = Field(None, description="Unidad: kg, g, l, ml, pzas, paquete, lata...")
    categoria: Optional[str] = Field(
        None,
        description="proteina, verdura, fruta, lacteo, cereal, legumbre, abarrote, especia, congelado, bebida, panaderia, otro",
    )
    caducidad: Optional[str] = Field(None, description="Fecha de caducidad aproximada YYYY-MM-DD (opcional).")
    alias: Optional[str] = Field(None, description="Otros nombres separados por coma, p. ej. 'tomate'.")
    producto: Optional[str] = Field(None, description="Nombre del producto tal como aparece en el ticket o la app.")


class Uso(BaseModel):
    nombre: str
    cantidad: Optional[float] = Field(None, description="Cuánto se usó. Si se omite, se marca como agotado.")


def _upsert(con: sqlite3.Connection, it: ItemEntrada, origen: str) -> str:
    k = clave(it.nombre)
    row = con.execute("SELECT * FROM items WHERE clave = ?", (k,)).fetchone()
    if row is None and it.alias:
        for a in it.alias.split(","):
            row = con.execute("SELECT * FROM items WHERE clave = ?", (clave(a),)).fetchone()
            if row:
                break
    if row:
        cantidad = row["cantidad"]
        if it.cantidad is not None:
            same_unit = (row["unidad"] or "") == (it.unidad or row["unidad"] or "")
            if row["agotado"] or cantidad is None or not same_unit:
                cantidad = it.cantidad
            else:
                cantidad = cantidad + it.cantidad
        alias = ",".join(
            sorted({a.strip() for a in ((row["alias"] or "") + "," + (it.alias or "")).split(",") if a.strip()})
        ) or None
        con.execute(
            """UPDATE items SET cantidad=?, unidad=COALESCE(?, unidad), categoria=COALESCE(?, categoria),
               caducidad=COALESCE(?, caducidad), alias=?, producto=COALESCE(?, producto),
               origen=?, agotado=0, actualizado=? WHERE id=?""",
            (cantidad, it.unidad, it.categoria, it.caducidad, alias, it.producto, origen, ahora(), row["id"]),
        )
        return f"actualizado: {row['nombre']}"
    con.execute(
        """INSERT INTO items (nombre, clave, categoria, cantidad, unidad, caducidad, alias, producto, origen, agotado, actualizado)
           VALUES (?,?,?,?,?,?,?,?,?,0,?)""",
        (it.nombre.strip().lower(), k, it.categoria, it.cantidad, it.unidad, it.caducidad, it.alias, it.producto, origen, ahora()),
    )
    return f"nuevo: {it.nombre.strip().lower()}"


def _find(con: sqlite3.Connection, nombre: str) -> Optional[sqlite3.Row]:
    k = clave(nombre)
    row = con.execute("SELECT * FROM items WHERE clave = ?", (k,)).fetchone()
    if row:
        return row
    t = tokens(nombre)
    for r in con.execute("SELECT * FROM items"):
        tl = [tokens(r["nombre"])] + [tokens(a) for a in (r["alias"] or "").split(",") if a.strip()]
        if any(x and (x <= t or t <= x) for x in tl):
            return r
    return None


def _fmt(r: sqlite3.Row) -> dict[str, Any]:
    d = {"nombre": r["nombre"]}
    if r["cantidad"] is not None:
        d["cantidad"] = r["cantidad"]
    for k in ("unidad", "categoria", "caducidad", "alias", "producto", "origen"):
        if r[k]:
            d[k] = r[k]
    if r["agotado"]:
        d["agotado"] = True
    d["actualizado"] = r["actualizado"][:10]
    return d


# ---------------------------------------------------------------------------
# Herramientas de inventario
# ---------------------------------------------------------------------------


@mcp.tool()
def ver_despensa(categoria: Optional[str] = None, incluir_agotados: bool = False) -> dict:
    """Lista lo que hay en la despensa, agrupado por categoría. Marca lo que caduca en los próximos 3 días."""
    con = db()
    q = "SELECT * FROM items WHERE 1=1"
    args: list[Any] = []
    if not incluir_agotados:
        q += " AND agotado = 0"
    if categoria:
        q += " AND categoria = ?"
        args.append(categoria)
    q += " ORDER BY categoria, nombre"
    grupos: dict[str, list] = {}
    pronto = []
    limite = (date.today() + timedelta(days=3)).isoformat()
    for r in con.execute(q, args):
        grupos.setdefault(r["categoria"] or "sin categoría", []).append(_fmt(r))
        if r["caducidad"] and r["caducidad"] <= limite and not r["agotado"]:
            pronto.append(f"{r['nombre']} ({r['caducidad']})")
    basicos = [b["nombre"] for b in con.execute("SELECT nombre FROM basicos ORDER BY nombre")]
    total = sum(len(v) for v in grupos.values())
    pend = con.execute("SELECT COUNT(*) FROM correos WHERE estado='pendiente'").fetchone()[0]
    out = {"total": total, "por_categoria": grupos, "caduca_pronto": pronto, "basicos_siempre_en_casa": basicos}
    if pend:
        out["correos_de_compra_pendientes"] = pend
    return out


@mcp.tool()
def agregar_a_despensa(items: list[ItemEntrada], origen: str = "manual") -> dict:
    """Agrega o suma artículos a la despensa (a mano). Si ya existe, suma la cantidad y lo marca como disponible."""
    con = db()
    res = [_upsert(con, it, origen) for it in items]
    con.commit()
    return {"ok": True, "cambios": res}


@mcp.tool()
def registrar_compra(
    tienda: str,
    items: list[ItemEntrada],
    fecha: Optional[str] = None,
    total: Optional[float] = None,
    referencia: Optional[str] = None,
) -> dict:
    """Registra un pedido o carrito comprado (Walmart, Costco, Uber Eats, Rappi, tienda física...)
    y suma sus productos de comida a la despensa. `items` ya debe venir con nombres genéricos de
    ingrediente; pon el nombre original del ticket en `producto`. `referencia` = número de pedido."""
    con = db()
    if referencia:
        dup = con.execute(
            "SELECT id, fecha FROM compras WHERE tienda = ? AND referencia = ?", (tienda.lower(), referencia)
        ).fetchone()
        if dup:
            return {"ok": False, "motivo": f"Ese pedido ya se registró el {dup['fecha']}. No se volvió a sumar."}
    f = fecha or date.today().isoformat()
    con.execute(
        "INSERT INTO compras (tienda, fecha, total, referencia, items_json, creado) VALUES (?,?,?,?,?,?)",
        (tienda.lower(), f, total, referencia, json.dumps([i.model_dump(exclude_none=True) for i in items], ensure_ascii=False), ahora()),
    )
    res = [_upsert(con, it, f"compra {tienda.lower()} {f}") for it in items]
    con.commit()
    return {"ok": True, "tienda": tienda, "fecha": f, "articulos": len(items), "cambios": res}


@mcp.tool()
def usar_ingredientes(usos: list[Uso]) -> dict:
    """Descuenta lo que se usó o se acabó. Sin cantidad, el artículo se marca como agotado."""
    con = db()
    res = []
    for u in usos:
        r = _find(con, u.nombre)
        if not r:
            res.append(f"no encontrado: {u.nombre}")
            continue
        if u.cantidad is None or r["cantidad"] is None or r["cantidad"] - u.cantidad <= 0:
            con.execute("UPDATE items SET agotado=1, cantidad=NULL, actualizado=? WHERE id=?", (ahora(), r["id"]))
            res.append(f"agotado: {r['nombre']}")
        else:
            nueva = r["cantidad"] - u.cantidad
            con.execute("UPDATE items SET cantidad=?, actualizado=? WHERE id=?", (nueva, ahora(), r["id"]))
            res.append(f"{r['nombre']}: quedan {nueva:g} {r['unidad'] or ''}".strip())
    con.commit()
    return {"ok": True, "cambios": res}


@mcp.tool()
def editar_item(
    nombre: str,
    cantidad: Optional[float] = None,
    unidad: Optional[str] = None,
    categoria: Optional[str] = None,
    caducidad: Optional[str] = None,
    alias: Optional[str] = None,
    nuevo_nombre: Optional[str] = None,
) -> dict:
    """Corrige un artículo (cantidad, unidad, categoría, caducidad, alias o nombre)."""
    con = db()
    r = _find(con, nombre)
    if not r:
        return {"ok": False, "motivo": f"No encontré '{nombre}' en la despensa."}
    sets, args = [], []
    for col, val in (("cantidad", cantidad), ("unidad", unidad), ("categoria", categoria), ("caducidad", caducidad), ("alias", alias)):
        if val is not None:
            sets.append(f"{col}=?")
            args.append(val)
    if cantidad is not None:
        sets.append("agotado=0")
    if nuevo_nombre:
        sets += ["nombre=?", "clave=?"]
        args += [nuevo_nombre.strip().lower(), clave(nuevo_nombre)]
    if not sets:
        return {"ok": False, "motivo": "No indicaste qué cambiar."}
    sets.append("actualizado=?")
    args += [ahora(), r["id"]]
    con.execute(f"UPDATE items SET {', '.join(sets)} WHERE id=?", args)
    con.commit()
    return {"ok": True, "item": _fmt(con.execute("SELECT * FROM items WHERE id=?", (r["id"],)).fetchone())}


@mcp.tool()
def quitar_de_despensa(nombres: list[str]) -> dict:
    """Borra artículos de la despensa por completo (no solo marcarlos como agotados)."""
    con = db()
    res = []
    for n in nombres:
        r = _find(con, n)
        if r:
            con.execute("DELETE FROM items WHERE id=?", (r["id"],))
            res.append(f"borrado: {r['nombre']}")
        else:
            res.append(f"no encontrado: {n}")
    con.commit()
    return {"ok": True, "cambios": res}


@mcp.tool()
def ver_compras(limite: int = 10) -> list[dict]:
    """Últimas compras registradas, con sus productos."""
    con = db()
    out = []
    for r in con.execute("SELECT * FROM compras ORDER BY fecha DESC, id DESC LIMIT ?", (limite,)):
        out.append(
            {"tienda": r["tienda"], "fecha": r["fecha"], "total": r["total"], "referencia": r["referencia"],
             "items": json.loads(r["items_json"])}
        )
    return out


@mcp.tool()
def basicos(agregar: Optional[list[str]] = None, quitar: Optional[list[str]] = None) -> list[str]:
    """Básicos que siempre hay en casa (sal, agua, aceite...). No cuentan como faltantes al recomendar recetas."""
    con = db()
    for b in agregar or []:
        con.execute("INSERT OR REPLACE INTO basicos VALUES (?, ?)", (clave(b), b.strip().lower()))
    for b in quitar or []:
        con.execute("DELETE FROM basicos WHERE clave = ?", (clave(b),))
    con.commit()
    return [b["nombre"] for b in con.execute("SELECT nombre FROM basicos ORDER BY nombre")]


# ---------------------------------------------------------------------------
# Cookidoo
# ---------------------------------------------------------------------------

_client = None
_session = None
_country = "mx"
_lock = asyncio.Lock()


async def cookidoo():
    global _client, _session, _country
    async with _lock:
        if _client is not None:
            return _client
        from dotenv import dotenv_values
        import aiohttp
        from cookidoo_api import Cookidoo, CookidooConfig, get_localization_options

        env = {**dotenv_values(ENV_FILE), **{k: v for k, v in os.environ.items() if k.startswith("COOKIDOO_")}}
        email, pwd = env.get("COOKIDOO_EMAIL"), env.get("COOKIDOO_PASSWORD")
        if not email or not pwd:
            raise RuntimeError(f"Faltan COOKIDOO_EMAIL / COOKIDOO_PASSWORD en {ENV_FILE}")
        country = (env.get("COOKIDOO_COUNTRY") or "mx").lower()
        _country = country
        language = env.get("COOKIDOO_LANGUAGE") or "es-MX"
        opts = await get_localization_options(country=country, language=language)
        if not opts:
            raise RuntimeError(f"Cookidoo no soporta {country}/{language}")
        _session = aiohttp.ClientSession()
        c = Cookidoo(_session, cfg=CookidooConfig(email=email, password=pwd, localization=opts[0]))
        await c.login()
        _client = c
        return c


async def _detalle(recipe_id: str) -> dict:
    con = db()
    row = con.execute("SELECT json, obtenido FROM recetas_cache WHERE id = ?", (recipe_id,)).fetchone()
    if row and row["obtenido"] >= (datetime.now() - timedelta(days=30)).isoformat():
        return json.loads(row["json"])
    c = await cookidoo()
    d = await c.get_recipe_details(recipe_id)
    data = {
        "id": d.id,
        "nombre": d.name,
        "url": d.url,
        "imagen": d.image or d.thumbnail,
        "dificultad": d.difficulty,
        "porciones": d.serving_size,
        "tiempo_total_min": round((d.total_time or 0) / 60),
        "tiempo_activo_min": round((d.active_time or 0) / 60),
        "ingredientes": [{"nombre": i.name, "descripcion": i.description} for i in d.ingredients],
    }
    con.execute(
        "INSERT OR REPLACE INTO recetas_cache VALUES (?,?,?)",
        (recipe_id, json.dumps(data, ensure_ascii=False), ahora()),
    )
    con.commit()
    return data


def _inventario(con: sqlite3.Connection):
    disponibles = []
    for r in con.execute("SELECT * FROM items WHERE agotado = 0"):
        tl = [tokens(r["nombre"])] + [tokens(a) for a in (r["alias"] or "").split(",") if a.strip()]
        disponibles.append((r, tl))
    basicos_t = [tokens(b["nombre"]) for b in con.execute("SELECT nombre FROM basicos")]
    return disponibles, basicos_t


def _cobertura(receta: dict, disponibles, basicos_t) -> dict:
    tengo, faltan, basicos_usados, usa_items = [], [], [], set()
    for ing in receta["ingredientes"]:
        n = re.sub(r"^\s*(de|del)\s+", "", ing["nombre"], flags=re.IGNORECASE)
        if coincide(n, basicos_t):
            basicos_usados.append(n)
            continue
        hit = None
        for r, tl in disponibles:
            if coincide(n, tl):
                hit = r
                break
        if hit is not None:
            tengo.append(n)
            usa_items.add(hit["id"])
        else:
            faltan.append(f"{n} ({ing['descripcion']})" if ing.get("descripcion") else n)
    necesarios = len(tengo) + len(faltan)
    pct = round(100 * len(tengo) / necesarios) if necesarios else 0
    return {"tengo": tengo, "faltan": faltan, "porcentaje": pct, "usa_items": usa_items}


PREPS_BASICAS = ("cebolla picada", "ajo picado", "rallar", "picar", "moler")

PRIORIDAD_CAT = {"proteina": 0, "verdura": 1, "fruta": 2, "lacteo": 3, "legumbre": 3, "cereal": 4}


@mcp.tool()
async def recomendar_recetas(
    antojo: Optional[str] = None,
    max_resultados: int = 6,
    max_faltantes: Optional[int] = None,
    tiempo_max_min: Optional[int] = None,
    buscar_por: Optional[list[str]] = None,
) -> dict:
    """Busca recetas en Cookidoo y las ordena por cuánto puedes hacer con lo que hay en la despensa.

    - antojo: texto libre para buscar (p. ej. 'pasta', 'cena ligera', 'sopa'). Opcional.
    - buscar_por: ingredientes de la despensa a usar como punto de partida. Si se omite, usa
      primero lo que caduca pronto y luego proteínas y verduras.
    - max_faltantes: descarta recetas a las que les falten más ingredientes que esto.
    - tiempo_max_min: tiempo total máximo en minutos.
    Devuelve cada receta con % de ingredientes que ya tienes, lo que falta y el enlace a Cookidoo.
    """
    con = db()
    disponibles, basicos_t = _inventario(con)
    if not disponibles and not antojo:
        return {"recetas": [], "nota": "La despensa está vacía. Registra una compra o agrega artículos primero."}

    if buscar_por:
        semillas = buscar_por
    else:
        hoy = date.today().isoformat()
        orden = sorted(
            (r for r, _ in disponibles),
            key=lambda r: (
                0 if r["caducidad"] and r["caducidad"] <= (date.today() + timedelta(days=4)).isoformat() and r["caducidad"] >= hoy else 1,
                PRIORIDAD_CAT.get((r["categoria"] or "").lower(), 9),
            ),
        )
        semillas = [r["nombre"] for r in orden[:5]]

    consultas: list[str] = []
    if antojo:
        consultas.append(antojo)
        consultas += [f"{antojo} {s}" for s in semillas[:3]]
    else:
        consultas += semillas
    c = await cookidoo()

    hits: dict[str, str] = {}

    async def buscar(q: str):
        try:
            res = await c.search_recipes(q, page_size=15, countries=_country)
            for h in res.recipes:
                hits.setdefault(h.id, q)
        except Exception as e:  # noqa: BLE001
            errores.append(f"búsqueda '{q}': {e}")

    errores: list[str] = []
    await asyncio.gather(*(buscar(q) for q in consultas))

    sem = asyncio.Semaphore(6)

    async def cargar(rid: str):
        async with sem:
            try:
                return await _detalle(rid)
            except Exception as e:  # noqa: BLE001
                errores.append(f"receta {rid}: {e}")
                return None

    detalles = [d for d in await asyncio.gather(*(cargar(r) for r in list(hits)[:45])) if d]

    caduca = {
        r["id"] for r, _ in disponibles
        if r["caducidad"] and r["caducidad"] <= (date.today() + timedelta(days=4)).isoformat()
    }
    ranking = []
    for d in detalles:
        cob = _cobertura(d, disponibles, basicos_t)
        if max_faltantes is not None and len(cob["faltan"]) > max_faltantes:
            continue
        if tiempo_max_min and d["tiempo_total_min"] and d["tiempo_total_min"] > tiempo_max_min:
            continue
        if not cob["tengo"]:
            continue
        if len(cob["tengo"]) + len(cob["faltan"]) < 3:
            continue
        if sin_acentos(d["nombre"].lower()).startswith(PREPS_BASICAS):
            continue
        bonus = 10 * len(cob["usa_items"] & caduca)
        score = cob["porcentaje"] + bonus + min(len(cob["tengo"]), 6) * 2 - len(cob["faltan"]) * 3
        ranking.append((score, d, cob))
    ranking.sort(key=lambda x: -x[0])

    out = []
    for score, d, cob in ranking[:max_resultados]:
        out.append(
            {
                "id": d["id"],
                "receta": d["nombre"],
                "url": d["url"],
                "tienes_pct": cob["porcentaje"],
                "tienes": cob["tengo"],
                "te_falta": cob["faltan"],
                "tiempo_total_min": d["tiempo_total_min"],
                "dificultad": d["dificultad"],
                "porciones": None if (d["porciones"] or 0) > 20 else d["porciones"],
            }
        )
    return {
        "busquedas": consultas,
        "recetas_revisadas": len(detalles),
        "recetas": out,
        **({"errores": errores[:5]} if errores else {}),
    }


@mcp.tool()
async def revisar_receta(receta_id: str) -> dict:
    """Compara una receta de Cookidoo (id tipo 'r123456') con la despensa: qué tienes y qué falta."""
    con = db()
    disponibles, basicos_t = _inventario(con)
    d = await _detalle(receta_id)
    cob = _cobertura(d, disponibles, basicos_t)
    cob.pop("usa_items")
    return {"receta": d["nombre"], "url": d["url"], "tiempo_total_min": d["tiempo_total_min"], **cob}


@mcp.tool()
async def faltantes_a_lista_cookidoo(receta_ids: list[str]) -> dict:
    """Agrega las recetas a la lista de compras de Cookidoo y marca como 'ya lo tengo' lo que hay en la despensa,
    para que la lista solo muestre lo que falta comprar."""
    con = db()
    disponibles, basicos_t = _inventario(con)
    c = await cookidoo()
    added = await c.add_ingredient_items_for_recipes(receta_ids)
    marcar = []
    for it in added:
        if coincide(it.name, basicos_t) or any(coincide(it.name, tl) for _, tl in disponibles):
            it.is_owned = True
            marcar.append(it)
    if marcar:
        await c.edit_ingredient_items_ownership(marcar)
    faltan = [f"{i.name} ({i.description})" if i.description else i.name for i in added if not i.is_owned]
    return {"ok": True, "agregados": len(added), "marcados_como_en_casa": [i.name for i in marcar], "por_comprar": faltan}


# ---------------------------------------------------------------------------
# Descuento por cantidades
# ---------------------------------------------------------------------------

FRACC = {"½": 0.5, "¼": 0.25, "¾": 0.75, "⅓": 1 / 3, "⅔": 2 / 3}
UNIDADES = {
    "g": ("g", 1), "gr": ("g", 1), "gramo": ("g", 1), "gramos": ("g", 1),
    "kg": ("g", 1000), "kilo": ("g", 1000), "kilos": ("g", 1000),
    "ml": ("ml", 1), "l": ("ml", 1000), "lt": ("ml", 1000), "litro": ("ml", 1000), "litros": ("ml", 1000),
    "pza": ("pz", 1), "pzas": ("pz", 1), "pz": ("pz", 1), "pieza": ("pz", 1), "piezas": ("pz", 1),
    "diente": ("pz", 1), "dientes": ("pz", 1), "lata": ("lata", 1), "latas": ("lata", 1),
    "paquete": ("paquete", 1), "paquetes": ("paquete", 1),
}
PEQUENAS = {"cda", "cdas", "cdita", "cditas", "cucharada", "cucharadas", "cucharadita", "cucharaditas",
            "pizca", "pizcas", "taza", "tazas", "chorrito", "ramita", "ramitas", "hoja", "hojas", "manojo"}


def parse_cantidad(desc: str) -> Optional[tuple[float, str]]:
    """'500 g' -> (500,'g'); '1 kg' -> (1000,'g'); '2' -> (2,'pz'); '1 cda' -> None."""
    t = (desc or "").strip().lower().replace(",", ".")
    for k, v in FRACC.items():
        t = t.replace(k, f" {v} ")
    m = re.match(r"^\s*(\d+(?:\.\d+)?)(?:\s*/\s*(\d+))?(?:\s*-\s*\d+(?:\.\d+)?)?\s*([a-záéíóúñ]+)?", t)
    if not m:
        return None
    n = float(m.group(1))
    if m.group(2):
        n = n / float(m.group(2))
    u = sin_acentos(m.group(3) or "")
    if not u:
        return n, "pz"
    if u in PEQUENAS:
        return None
    if u in UNIDADES:
        base, f = UNIDADES[u]
        return n * f, base
    return n, "pz"  # p. ej. "2 jitomates": el número son piezas


def unidad_item(u: Optional[str]) -> Optional[tuple[str, float]]:
    u = sin_acentos((u or "").strip().lower())
    if not u:
        return None
    return UNIDADES.get(u) or UNIDADES.get(u.rstrip("s"))


def _descontar_receta(con, d: dict, fecha: str, factor: float, origen: str) -> dict:
    disponibles, basicos_t = _inventario(con)
    cambios, revisar, deltas = [], [], []
    for ing in d["ingredientes"]:
        n = re.sub(r"^(del?)\s+", "", (ing["nombre"] or "").strip(), flags=re.I)
        if coincide(n, basicos_t):
            continue
        hit = next((r for r, tl in disponibles if coincide(n, tl)), None)
        if hit is None:
            continue
        hit = con.execute("SELECT * FROM items WHERE id=?", (hit["id"],)).fetchone()
        q = parse_cantidad(ing.get("descripcion") or "")
        ui = unidad_item(hit["unidad"])
        antes = (hit["cantidad"], hit["agotado"])
        if q is None:
            revisar.append(f"{hit['nombre']}: la receta usa '{ing.get('descripcion')}', no lo descuento")
            continue
        cant, base = q
        cant *= factor
        if hit["cantidad"] is None or ui is None or ui[0] != base:
            if hit["cantidad"] is None and (hit["categoria"] or "") in ("proteina", "verdura", "fruta", "lacteo"):
                con.execute("UPDATE items SET agotado=1, actualizado=? WHERE id=?", (ahora(), hit["id"]))
                cambios.append(f"{hit['nombre']}: marcado como agotado (no tenía cantidad)")
                deltas.append({"id": hit["id"], "cantidad": antes[0], "agotado": antes[1]})
            else:
                revisar.append(f"{hit['nombre']}: receta pide {ing.get('descripcion')}, en despensa está en {hit['unidad'] or 'sin unidad'}")
            continue
        restar = cant / ui[1]
        nueva = round(hit["cantidad"] - restar, 3)
        deltas.append({"id": hit["id"], "cantidad": antes[0], "agotado": antes[1]})
        if nueva <= 0:
            con.execute("UPDATE items SET cantidad=0, agotado=1, actualizado=? WHERE id=?", (ahora(), hit["id"]))
            cambios.append(f"{hit['nombre']}: se acabó")
        else:
            con.execute("UPDATE items SET cantidad=?, actualizado=? WHERE id=?", (nueva, ahora(), hit["id"]))
            cambios.append(f"{hit['nombre']}: -{restar:g} {hit['unidad']}, quedan {nueva:g}")
    con.execute(
        "INSERT OR REPLACE INTO cocinadas (receta_id, fecha, nombre, origen, deltas_json, creado) VALUES (?,?,?,?,?,?)",
        (d["id"], fecha, d["nombre"], origen, json.dumps(deltas), ahora()),
    )
    con.commit()
    return {"receta": d["nombre"], "fecha": fecha, "descontado": cambios, "revisar": revisar}


@mcp.tool()
async def cocine_receta(receta_id: str, porciones: Optional[int] = None, fecha: Optional[str] = None) -> dict:
    """Descuenta de la despensa las cantidades que usa una receta de Cookidoo que ya se cocinó.
    porciones: cuántas porciones se hicieron, si fueron distintas a las de la receta.
    No descuenta dos veces la misma receta el mismo día."""
    con = db()
    f = fecha or date.today().isoformat()
    if con.execute("SELECT 1 FROM cocinadas WHERE receta_id=? AND fecha=?", (receta_id, f)).fetchone():
        return {"ok": False, "motivo": "Esa receta ya se descontó ese día."}
    d = await _detalle(receta_id)
    factor = (porciones / d["porciones"]) if porciones and d.get("porciones") and d["porciones"] <= 20 else 1.0
    return {"ok": True, **_descontar_receta(con, d, f, factor, "manual")}


@mcp.tool()
def no_cocine(receta_id: Optional[str] = None, fecha: Optional[str] = None) -> dict:
    """Deshace un descuento: devuelve a la despensa lo que se descontó por una receta que al final no se cocinó.
    Sin receta_id, deshace todas las de esa fecha (por defecto hoy)."""
    con = db()
    f = fecha or date.today().isoformat()
    q = "SELECT * FROM cocinadas WHERE fecha=?"
    args: list[Any] = [f]
    if receta_id:
        q += " AND receta_id=?"
        args.append(receta_id)
    res = []
    for c in con.execute(q, args).fetchall():
        for dl in reversed(json.loads(c["deltas_json"])):
            con.execute("UPDATE items SET cantidad=?, agotado=?, actualizado=? WHERE id=?", (dl["cantidad"], dl["agotado"], ahora(), dl["id"]))
        con.execute("DELETE FROM cocinadas WHERE receta_id=? AND fecha=?", (c["receta_id"], f))
        res.append(c["nombre"])
    con.commit()
    return {"ok": True, "deshecho": res}


@mcp.tool()
def ver_cocinadas(limite: int = 14) -> list[dict]:
    """Recetas que se han descontado de la despensa (manual o por el plan de Cookidoo)."""
    con = db()
    return [
        {"fecha": r["fecha"], "receta": r["nombre"], "id": r["receta_id"], "origen": r["origen"]}
        for r in con.execute("SELECT * FROM cocinadas ORDER BY fecha DESC, creado DESC LIMIT ?", (limite,))
    ]


# ---------------------------------------------------------------------------
# Automático: bandeja de compras y plan de Cookidoo
# ---------------------------------------------------------------------------

BANDEJA = BASE / "bandeja"


def importar_bandeja() -> list[str]:
    """Registra cada JSON de compra que haya en ./bandeja y lo mueve a ./bandeja/procesados."""
    BANDEJA.mkdir(exist_ok=True)
    (BANDEJA / "procesados").mkdir(exist_ok=True)
    out = []
    for f in sorted(BANDEJA.glob("*.json")):
        try:
            data = json.loads(f.read_text())
            items = [ItemEntrada(**i) for i in data.get("items", [])]
            r = registrar_compra(data["tienda"], items, data.get("fecha"), data.get("total"), data.get("referencia"))
            out.append(f"{f.name}: {r.get('articulos', 0)} artículos" if r.get("ok") else f"{f.name}: {r.get('motivo')}")
            f.rename(BANDEJA / "procesados" / f.name)
        except Exception as e:  # noqa: BLE001
            out.append(f"{f.name}: error {e}")
    return out


async def descontar_plan(dia: date) -> list[dict]:
    """Descuenta las recetas del plan de Cookidoo de ese día que aún no se hayan descontado."""
    c = await cookidoo()
    semana = await c.get_recipes_in_calendar_week(dia, resolve_custom_recipes=False)
    con = db()
    out = []
    for d in semana:
        if d.id != dia.isoformat():
            continue
        for r in d.recipes:
            if con.execute("SELECT 1 FROM cocinadas WHERE receta_id=? AND fecha=?", (r.id, d.id)).fetchone():
                continue
            det = await _detalle(r.id)
            out.append(_descontar_receta(con, det, d.id, 1.0, "plan cookidoo"))
    return out


@mcp.tool()
async def descontar_plan_de_hoy(fecha: Optional[str] = None) -> dict:
    """Descuenta las recetas del plan de Cookidoo del día (por defecto hoy). Lo corre solo la tarea nocturna."""
    dia = date.fromisoformat(fecha) if fecha else date.today()
    return {"bandeja": importar_bandeja(), "plan": await descontar_plan(dia)}


# ---------------------------------------------------------------------------
# Notas privadas de la casa (lo que no va en el repo público)
# ---------------------------------------------------------------------------


@mcp.tool()
def leer_notas(tema: Optional[str] = None) -> dict:
    """Notas privadas de la casa, compartidas entre el Claude de Felipe y el de Amanda
    (dirección, cuentas y navegadores para compras, familia, tiendas, menú de la semana).
    Sin tema devuelve todas."""
    con = db()
    if tema:
        r = con.execute("SELECT * FROM notas WHERE tema=?", (tema,)).fetchone()
        return dict(r) if r else {"ok": False, "temas": [x[0] for x in con.execute("SELECT tema FROM notas")]}
    return {r["tema"]: {"texto": r["texto"], "actualizado": r["actualizado"], "autor": r["autor"]}
            for r in con.execute("SELECT * FROM notas ORDER BY tema")}


@mcp.tool()
def guardar_nota(tema: str, texto: str, autor: Optional[str] = None) -> dict:
    """Crea o reemplaza una nota privada de la casa (texto completo del tema). Lee la nota antes
    para no perder lo que ya decía. Temas de ejemplo: casa, compras, menu-semana, tiendas."""
    con = db()
    con.execute(
        "INSERT INTO notas VALUES (?, ?, ?, ?) ON CONFLICT(tema) DO UPDATE SET texto=excluded.texto, "
        "autor=excluded.autor, actualizado=excluded.actualizado",
        (tema.strip().lower(), texto, autor, ahora()),
    )
    con.commit()
    return {"ok": True, "tema": tema.strip().lower()}


# ---------------------------------------------------------------------------
# Correos de compra (pedidos reenviados al buzón de la despensa)
# ---------------------------------------------------------------------------


def _texto_correo(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d|table)>", "\n", html)
    html = re.sub(r"(?i)</t[dh]>", " \t ", html)
    txt = re.sub(r"<[^>]+>", " ", html)
    import html as _h
    txt = _h.unescape(txt)
    txt = re.sub(r"[ \t ‌]+", " ", txt)
    return re.sub(r"\n\s*\n+", "\n", txt).strip()


def guardar_correo(de: str, asunto: str, texto: str, html: str = "") -> int:
    cuerpo = texto.strip() if texto and len(texto.strip()) > 200 else _texto_correo(html or texto or "")
    con = db()
    cur = con.execute(
        "INSERT INTO correos (recibido, de, asunto, texto) VALUES (?, ?, ?, ?)",
        (ahora(), de, asunto, cuerpo[:60000]),
    )
    con.commit()
    return cur.lastrowid


@mcp.tool()
def correos_pendientes(limite: int = 5) -> list[dict]:
    """Correos de pedidos (Uber Eats, Walmart, etc.) que llegaron al buzón de la despensa y aún no se registran.
    Para cada uno: extrae tienda, fecha, número de pedido, total y artículos de comida, llama a
    registrar_compra y luego marcar_correo(id, 'registrado'). Si no es un pedido de comida, márcalo 'ignorado'.
    Si es un código de verificación (p. ej. de reenvío de Gmail), dáselo a la persona."""
    con = db()
    rows = con.execute(
        "SELECT id, recibido, de, asunto, texto FROM correos WHERE estado='pendiente' ORDER BY id LIMIT ?",
        (limite,),
    ).fetchall()
    return [dict(r) for r in rows]


@mcp.tool()
def marcar_correo(id: int, estado: str = "registrado", nota: Optional[str] = None) -> dict:
    """Marca un correo de compra como 'registrado', 'ignorado' o 'pendiente'."""
    con = db()
    n = con.execute("UPDATE correos SET estado=?, nota=? WHERE id=?", (estado, nota, id)).rowcount
    con.commit()
    return {"ok": bool(n)}


# ---------------------------------------------------------------------------
# Modo nube (HTTP): un solo servidor que usan Felipe y Amanda desde Claude
# ---------------------------------------------------------------------------
# DESPENSA_TOKEN: secreto que va en la URL del conector: https://<app>/<token>/mcp
# Correo entrante (webhook de Postmark): POST https://<app>/<token>/correo


def _tarea_nocturna() -> None:
    """Hilo: a las 22:30 hora de CDMX corre auto.py (bandeja + descontar plan de Cookidoo)."""
    import subprocess
    import sys
    import threading
    import time
    from zoneinfo import ZoneInfo

    tz = ZoneInfo(os.getenv("DESPENSA_TZ", "America/Mexico_City"))
    hh, mm = (int(x) for x in os.getenv("DESPENSA_HORA_NOCHE", "22:30").split(":"))

    def bucle():
        while True:
            now = datetime.now(tz)
            nxt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if nxt <= now:
                nxt += timedelta(days=1)
            time.sleep((nxt - now).total_seconds())
            try:
                r = subprocess.run(
                    [sys.executable, str(BASE / "auto.py"), datetime.now(tz).date().isoformat()],
                    capture_output=True, text=True, timeout=600,
                )
                print("tarea nocturna:", r.stdout.strip(), r.stderr.strip()[-2000:], flush=True)
            except Exception as e:  # noqa: BLE001
                print("tarea nocturna falló:", e, flush=True)

    threading.Thread(target=bucle, daemon=True).start()


def app_nube():
    from starlette.requests import Request
    from starlette.responses import JSONResponse, PlainTextResponse

    token = os.environ["DESPENSA_TOKEN"]
    semilla = BASE / "semilla.db"
    if not DB_PATH.exists() and semilla.exists():
        import shutil

        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(semilla, DB_PATH)
    mcp.settings.streamable_http_path = f"/{token}/mcp"
    mcp.settings.host = "0.0.0.0"
    from mcp.server.transport_security import TransportSecuritySettings

    # Es un servidor público: lo protege el token secreto en la ruta, no el Host.
    mcp.settings.transport_security = TransportSecuritySettings(enable_dns_rebinding_protection=False)

    @mcp.custom_route(f"/{token}/correo", methods=["POST"])
    async def correo(request: Request):
        d = await request.json()
        i = guardar_correo(d.get("From", ""), d.get("Subject", ""), d.get("TextBody", ""), d.get("HtmlBody", ""))
        return JSONResponse({"ok": True, "id": i})

    @mcp.custom_route("/salud", methods=["GET"])
    async def salud(_: Request):
        return PlainTextResponse("ok")

    return mcp.streamable_http_app()


if __name__ == "__main__":
    if os.getenv("DESPENSA_TOKEN"):
        import uvicorn

        _tarea_nocturna()
        uvicorn.run(app_nube(), host="0.0.0.0", port=int(os.getenv("PORT", "8080")), proxy_headers=True,
                    forwarded_allow_ips="*")
    else:
        mcp.run()
