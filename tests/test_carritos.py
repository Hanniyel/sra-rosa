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


def test_tarjetas_walmart():
    from datetime import datetime
    from carritos.walmart import eta_minutos, parse_tarjeta as pw
    t = pw("Bistec de Res por kg peso Aproximado por charola 700 a 800 g | Destacado | Agregar | $25600/kg | "
           "precio actual $256.00/kg | El precio final puede cambiar según el peso | x | Envío, llega mañana 7am | Pickup")
    assert t["precio_kg"] == 256 and t["peso_por_articulo_kg"] == 0.75 and t["entrega"] == "mañana 7am"
    m = pw("Bistec De Res Marketside Marinado 500 G | Agregar | $13600 | precio actual $136.00 | Envío, llega mañana 7am")
    assert m["precio"] == 136
    e = pw("En el carrito de 50+ personas | Yogurt Oikos 150g | Agregar | $31.00 | precio actual $31.00 | Yogurt Oikos 150g | 5 de 5")
    assert e["producto"] == "Yogurt Oikos 150g"
    assert eta_minutos("mañana 7am", datetime(2026, 11, 29, 21, 40)) == 560


def test_tarjetas_lacomer():
    from carritos.lacomer import parse_tarjeta as pl
    a = pl("Bistec De Aguayon, Res, Selecto |   | 1 kg | $359.00 M.N. | Piezas | Kg")
    assert a["por_kilo"] and a["precio_kg"] == 359
    b = pl("Bistec Organico De Res |   | 360 grs | $248.00 M.N. | Piezas")
    assert b["precio"] == 248 and b["producto"].endswith("(360 g)")


def test_tarjeta_uber_con_descuento():
    t = parse_tarjeta("- 11% | $239.00/kg $268.00 | Milanesa pulpa negra res (a granel)")
    assert t["precio_kg"] == 239 and t["producto"].startswith("Milanesa")
    p = parse_tarjeta("2 por $85 | $45.00 | Nature's Heart · Bebida vegetal de avena sin azúcar (946 ml) | 946 ml")
    assert p["precio"] == 45 and p["producto"].startswith("Nature")


def test_lacomer_marca():
    from carritos.lacomer import parse_tarjeta as pl
    q = pl("Queso Tipo Azul Porcionado, Dinamarca, | Danablu  | 100 grs | $58.00 M.N. | Piezas")
    assert q["producto"] == "Queso Tipo Azul Porcionado, Dinamarca · Danablu (100 g)" and q["precio"] == 58


def test_comparacion_real_29_11():
    d = json.loads((CASO.parent / "2026-11-29-comparacion" / "candidatos.json").read_text())
    urg = elegir(d, "urgente")["mejor"]
    nor = elegir(d, "normal")["mejor"]
    assert "uber-eats" in urg["tiendas"][0] and urg["eta_min"] <= 30
    assert nor["costo_total"] <= urg["costo_total"]


def test_frescura_semana():
    from carritos.frescura import planear
    d = json.loads((CASO.parent / "2026-11-30-semana" / "semana.json").read_text())
    r = planear(d)
    jueves = [i["nombre"] for i in r["entregas"]["2026-12-03"]]
    assert "filete de res" in jueves and "baguette" in jueves
    lunes = [i["nombre"] for i in r["entregas"]["2026-11-30"]]
    assert "arroz carnaroli o arborio" in lunes and "queso gruyère" in lunes
    # con una sola entrega, el filete llega 5 días antes: aviso de congelar
    d["entregas"] = ["2026-11-30"]
    r = planear(d)
    assert any("filete" in a and "congél" in a for a in r["avisos"])


def test_carrito_lunes_semana():
    caso = json.loads((CASO.parent / "2026-11-30-semana" / "caso-lunes.json").read_text())
    res = revisar(caso)
    assert res["alcanza"]
    assert _fila(res, "filete")["estado"] == "OTRO_PEDIDO"
    assert _fila(res, "bebida")["estado"] == "OK"  # 946 ml de avena cubre 50 g de "bebida de soja"
