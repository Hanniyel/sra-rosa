---
name: buscar-tiendas
description: Busca los ingredientes de una o varias recetas de Cookidoo en las tiendas cercanas (Uber Eats, Walmart, La Comer, Chedraui, Costco) y elige dónde comprar por costo y tiempo, en modo urgente o sin prisa. Úsala cuando Felipe pida armar un carrito, comparar tiendas o "¿dónde me sale mejor?".
---

# Buscar tiendas y elegir dónde comprar

Objetivo: dejar armado en el Chrome de Felipe el carrito de la mejor opción (sin pagar),
después de comparar varias tiendas. Las reglas de la casa están en `CLAUDE.md`.

## 0. Modo
- **Urgente** si Felipe dice "ASAP", "ya", "para hoy", "urgente" o va a cocinar en menos de 2 h.
  El tiempo pesa mucho (15 $/min) y nada de más de ~75 min.
- **Sin prisa** si dice "para mañana", "puede llegar más tarde", o no dice nada y faltan más de 4 h.
  Manda el precio; entrega programada o Básica (nunca Prioritaria).
- Si no está claro, usa urgente cuando la receta es hoy y sin prisa si no; dilo en una línea.

## 1. Lista de compras
1. Recetas: `cookidoo get_recipe_details` (o el plan con `get_meal_plan_week`). Lee porciones.
2. Escala a las porciones que pidió Felipe (`porciones_objetivo`).
3. Quita lo que ya tiene: despensa (`ver_despensa`), básicos (agua, sal, pimienta, aceite, hielo)
   y lo que diga en el mensaje ("tengo harina").
4. Escribe `caso.json` (formato en README, sección "Revisor de carrito") en una carpeta de
   trabajo, p. ej. `casos/AAAA-MM-DD-<tienda>/`.
5. Lee las recetas y avisa de entrada si alguna necesita algo antes (remojo, marinado, descongelar).

## 2. Buscar en cada tienda
Mira `config/tiendas.json` para saber qué tiendas hay y sus mañas. Para urgente busca en las
de Uber Eats con `eta_tipica` < 40; sin prisa, agrega Walmart / La Comer / Costco.

**Uber Eats** (verificado 29/11/2026):
1. `navigate` (sola, no en batch) a `<url de la tienda>/search?storeSearchQuery=<término>`.
2. Ejecuta `extractores/uber_eats_buscar.js` con `javascript_tool`. Devuelve ETA y tarjetas.
3. Parsea cada tarjeta con `carritos.uber_eats.parse_tarjeta` y elige el producto:
   - Que sea lo que pide la receta (calabaza de castilla ≠ italiana; tipo de papa; corte de carne).
   - **A granel** (tiene "Aprox. X kg por artículo"): pide la cantidad con +15 % de margen
     (`precio_para(tarjeta, gramos=...)`). Si hay versión en paquete de peso fijo
     (p. ej. "Bistec de aguayón ~1 kg"), prefiérela: no la surten de menos.
   - Evita "Patrocinado" si hay otra igual más barata.
4. Anota en `candidatos.json`: tienda, app, `eta_min`, `envio`, `cuotas` (servicio + propina
   sugerida, mira la pantalla de pago de un pedido anterior si no sale), `precios`
   (ingrediente → precio de lo que pedirías) y `sustituciones`.

**Otros sitios** (Walmart súper, La Comer, Chedraui, Costco): aún sin extractor probado.
Usa la búsqueda del sitio y `get_page_text`; anota igual en `candidatos.json`. Cuando un
sitio funcione bien, agrega su extractor a `extractores/` y sus notas a `config/tiendas.json`.

Para ahorrar tiempo: busca primero los 3-4 ingredientes más difíciles (carne, quesos
especiales, verduras raras) en todas las tiendas; los básicos (leche, azúcar, huevo) casi
siempre están y cuestan parecido.

## 3. Elegir
```
python -m carritos.elegir candidatos.json --urgente   # o --normal
```
Prueba también combinaciones de dos tiendas cuando ninguna tiene todo. Toma la primera
opción salvo que Felipe haya pedido otra cosa.

## 4. Armar el carrito
- Chrome de Felipe (ver `CLAUDE.md`), dirección de `config/local.json`.
- Para agregar: `extractores/uber_eats_agregar.js` (cambia NOMBRE y N).
- Al terminar, **corre la skill `revisar-carrito`** antes de decirle a Felipe que está listo.

## 5. Reporte a Felipe (corto, en español)
Tienda elegida y por qué (precio y minutos vs. la siguiente), total, cambios/sustituciones,
avisos del revisor. Nunca pagues: deja abierta la pantalla de pago.
