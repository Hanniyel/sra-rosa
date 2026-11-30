---
name: revisar-carrito
description: Revisa que un carrito de súper (o un pedido ya entregado) alcance para las recetas de Cookidoo, con las cantidades escaladas a las porciones y descontando la despensa. Úsala siempre antes de decirle a Felipe que un carrito está listo, y cuando diga que lo que llegó no alcanzó.
---

# Revisar carrito

Dos momentos:

## A. Antes de pagar
1. Lee el carrito en el Chrome de Felipe (Uber Eats: abre el carrito y `get_page_text`, o la
   pantalla de pago). Para cada producto anota nombre exacto, cantidad de artículos y, si es a
   granel, `peso_por_articulo_kg` (sale en la tarjeta: "Aprox. 0.25 kg por artículo").
2. Completa `caso.json` (formato en README) con las recetas, `porciones_objetivo`, despensa,
   básicos, `ya_tienes` y `carrito.items`. Pon en cada producto `para: [ingrediente de la
   receta]`; usa `para: ["extra"]` para lo que no es de receta (p. ej. huevos extra).
3. Corre:
   ```
   python -m carritos.revisor caso.json
   ```
   - `FALTA` / `NO_ESTA`: agrega lo que falta y vuelve a correr.
   - `JUSTO`: producto a granel sin margen. Sube la cantidad (+15 %) o cambia a paquete de
     peso fijo. Las tiendas surten la carne y la verdura con menos peso.
   - `SIN_VERIFICAR`: no se sabe el tamaño; míralo en la tarjeta del producto.
   - "Asignados por parecido": revisa que estén bien emparejados.
4. Solo cuando salga `ALCANZA` (los avisos que queden, explícalos) le dices a Felipe que está listo.

## B. Después de la entrega ("no me alcanzó", "llegó poquito")
1. En https://www.ubereats.com/orders abre "View receipt" del pedido y corre
   `extractores/uber_eats_recibo.js`. Pasa el texto por `carritos.uber_eats.parse_recibo` y
   guárdalo como `recibo.json` junto al `caso.json` del pedido.
2. Corre:
   ```
   python -m carritos.revisor caso.json --recibo recibo.json
   ```
3. Dile a Felipe qué falta para cada receta y qué entregó de menos la tienda (con %).
   Uber cobra el peso real, así que el dinero no se pierde, pero la comida sí falta: ofrece
   armar un carrito rápido solo con lo faltante (skill `buscar-tiendas`, modo urgente).
4. Si una tienda surte de menos seguido, anótalo en `config/tiendas.json`.

Caso de prueba real: `casos/2026-11-28-sumesa/` (bistec 290 g de 800 g, papa 700 g de 1 kg).
