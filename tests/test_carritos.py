import json
from pathlib import Path

from carritos import cantidades as C
from carritos.elegir import elegir
from carritos.revisor import revisar
from carritos.uber_eats import parse_recibo, parse_tarjeta, precio_para

CASO = Path(__file__).resolve().parent.parent / "casos" / "2026-11-28-sumesa"


def _caso():
    return json.loads((CASO / "caso.json").read_text())


def _fila(res, ingrediente):
    return next(f for f in res["filas"] if f["ingrediente"].startswith(ingrediente))


def test_parse_receta():
    assert C.parse_receta("1000 g").valor == 1000
    assert C.parse_receta("1 kg").valor == 1000
    assert C.parse_receta("1").unidad == "pz"
    assert C.parse_receta("1 cdita") is None
    assert C.parse_receta("3 - 4 gotas") is None
    assert C.parse_receta("1 rama") is None


def test_parse_paquete():
    assert [(c.valor, c.unidad) for c in C.parse_paquete("Lala · Mantequilla sin sal (225 g)")] == [(225, "g")]
    assert [(c.valor, c.unidad) for c in C.parse_paquete("Santa Clara · Leche entera (1 L)")] == [(1000, "ml")]
    assert [(c.valor, c.unidad) for c in C.parse_paquete("Huevos (18 un)")] == [(18, "pz")]
    knorr = C.parse_paquete("Knorr · Caldo de vegetales, res (8 x 10,5 g)")
    assert (knorr[0].valor, knorr[0].unidad) == (8, "pz")
    assert C.parse_paquete("Cebolla blanca (unidad: 300 g aprox)")[0].valor == 300


def test_carrito_del_28_alcanzaba_pero_sin_margen():
    """El carrito pedía justo lo de la receta: el revisor debe avisar en lo que va a granel."""
    res = revisar(_caso())
    assert res["alcanza"]
    for ing in ("bistec", "papas", "tomate verde"):
        assert _fila(res, ing)["estado"] == "JUSTO", ing
    assert _fila(res, "mantequilla")["necesitas"] == "110 g"  # 30 del puré + 80 de las galletas
    assert _fila(res, "leche")["estado"] == "OK"
    assert _fila(res, "harina")["estado"] == "YA_TIENES"


def test_lo_que_llego_el_28_no_alcanzaba():
    recibo = json.loads((CASO / "recibo.json").read_text())["items"]
    res = revisar(_caso(), recibo)
    assert not res["alcanza"]
    assert _fila(res, "bistec")["faltan"] == "510 g"
    assert _fila(res, "papas")["faltan"] == "300 g"
    cortos = {e["producto"]: e for e in res["entrega_vs_pedido"]}
    assert cortos["Bistec de aguayón selecto"]["porcentaje"] == 36
    assert cortos["Papa russet imp."]["porcentaje"] == 70


def test_porciones_escalan():
    caso = _caso()
    caso["recetas"][1]["porciones_objetivo"] = 9  # carne en su jugo de 6 a 9
    res = revisar(caso)
    f = _fila(res, "bistec")
    assert f["necesitas"] == "1.20 kg"
    assert f["estado"] == "FALTA"


def test_falta_ingrediente():
    caso = _caso()
    caso["carrito"]["items"] = [i for i in caso["carrito"]["items"] if "Tocino" not in i["producto"]]
    res = revisar(caso)
    assert not res["alcanza"]
    assert _fila(res, "tocino")["estado"] == "NO_ESTA"


def test_tarjetas_uber():
    t = parse_tarjeta("$71.80 (estimado) | Bistec de aguayón selecto | $359.00/kg • Aprox. 0.2 kg por artículo | Artículos que pediste antes")
    assert t["precio"] == 71.8 and t["peso_por_articulo_kg"] == 0.2 and t["estimado"]
    assert precio_para(t, gramos=800)[0] == 5  # 800 g + 15 % = 920 g -> 5 artículos de 200 g
    q = parse_tarjeta("$58.00 | Mammen Cheese · Queso azul danablu (100 g) | 100 g")
    assert q["precio"] == 58 and q["producto"].startswith("Mammen")
    k = parse_tarjeta("$240.00/kg | Bistec para asar")
    assert k["por_kilo"] and k["precio_kg"] == 240


def test_recibo_uber():
    txt = "1\nBistec de aguayón selecto\nPeso final: 0.29 kg\nMXN 359.00/kg\n1\nSanta Clara · Leche entera (1 L)\nMXN 33.00/pc\n"
    r = parse_recibo(txt)
    assert r[0]["peso_final_kg"] == 0.29 and r[1]["precio_unitario"] == 33


def _cands():
    lista = ["papa", "bistec", "queso azul"]
    return {
        "lista": lista,
        "candidatos": [
            {"tienda": "Rápida", "app": "uber-eats", "eta_min": 15, "envio": 29, "cuotas": 60,
             "precios": {"papa": 60, "bistec": 400, "queso azul": 90}},
            {"tienda": "Barata", "app": "walmart", "eta_min": 180, "envio": 49, "cuotas": 0,
             "precios": {"papa": 40, "bistec": 300, "queso azul": 70}},
        ],
    }


def test_elegir_urgente_vs_normal():
    assert elegir(_cands(), "urgente")["mejor"]["tiendas"][0].startswith("Rápida")
    assert elegir(_cands(), "normal")["mejor"]["tiendas"][0].startswith("Barata")


def test_elegir_combina_dos_tiendas_si_falta_algo():
    d = _cands()
    del d["candidatos"][0]["precios"]["queso azul"]
    d["candidatos"][1]["eta_min"] = 20
    d["candidatos"][1]["precios"] = {"queso azul": 70}
    r = elegir(d, "urgente")
    assert r["mejor"]["pedidos"] == 2 and not r["mejor"]["faltan"]
