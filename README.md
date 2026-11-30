# sra-rosa

De recetas de Cookidoo (Thermomix) a carritos de súper en CDMX, con Claude.

- **buscar-tiendas** (skill): busca los ingredientes en varias tiendas y elige dónde comprar
  por costo y tiempo, en modo **urgente** (manda el tiempo) o **sin prisa** (manda el precio).
- **revisar-carrito** (skill): antes de pagar, revisa que el carrito alcance para las recetas
  escaladas a las porciones y descontando la despensa; después de la entrega, compara el
  recibo con lo pedido y dice qué entregó de menos la tienda.
- **despensa/**: servidor MCP local con el inventario de la cocina (ver `despensa/README.md`).

## Uso rápido
```
python -m carritos.revisor casos/2026-11-28-sumesa/caso.json
python -m carritos.revisor casos/2026-11-28-sumesa/caso.json --recibo casos/2026-11-28-sumesa/recibo.json
python -m carritos.elegir candidatos.json --urgente
python -m pytest -q
```
Python 3.11+, sin dependencias (pytest solo para pruebas).

## Revisor de carrito: formato de `caso.json`
```json
{
  "recetas": [
    {"id": "r54447", "nombre": "Puré de papas", "porciones": 4, "porciones_objetivo": 6,
     "ingredientes": [{"nombre": "de papas harinosas", "cantidad": "1000 g"}, ...]}
  ],
  "carrito": {"app": "uber-eats", "tienda": "Sumesa Oaxaca", "items": [
    {"producto": "Papa russet imp.", "cantidad": 4, "peso_por_articulo_kg": 0.25, "para": ["papas harinosas"]},
    {"producto": "Lala · Mantequilla sin sal (225 g)", "cantidad": 1, "para": ["mantequilla sin sal", "mantequilla"]},
    {"producto": "San Juan · Huevos (18 un)", "cantidad": 1, "para": ["extra"]}
  ]},
  "despensa": [{"nombre": "arroz", "cantidad": 1, "unidad": "kg"}],
  "basicos": ["aceite", "pimienta", "agua"],
  "ya_tienes": ["harina de trigo"]
}
```
- Los ingredientes y cantidades salen tal cual de Cookidoo (`get_recipe_details`).
- El tamaño de cada producto se lee del nombre ("(225 g)", "(1 L)", "(18 un)", "(8 x 10,5 g)")
  o de `peso_por_articulo_kg` en lo que se vende a granel.
- `para` dice a qué ingrediente va cada producto. Si falta, se empareja por parecido de nombre
  y el reporte lo marca para revisar.

Estados: `OK`, `JUSTO` (a granel sin 15 % de margen), `FALTA`, `NO_ESTA`, `SIN_VERIFICAR`,
`BASICO`, `YA_TIENES`. Sale con código 1 si algo falta.

`recibo.json`: `{"items": [{"producto": "...", "cantidad": 1, "peso_final_kg": 0.29}]}`
(lo arma `carritos.uber_eats.parse_recibo` con el texto del recibo de Uber Eats).

## Lo que pasó el 28/11/2026 (caso de prueba)
El carrito de Sumesa para puré, carne en su jugo y galletas pedía exactamente lo de las
recetas, pero Sumesa surtió la carne y la papa con mucho menos peso: bistec 290 g de 800 g
(36 %), papa 700 g de 1 kg (70 %), tomate verde 360 g de 400 g. Uber cobró solo el peso
real, pero la comida no alcanzó. Por eso el revisor exige 15 % de margen en lo que va a granel
y compara el recibo con lo pedido.
