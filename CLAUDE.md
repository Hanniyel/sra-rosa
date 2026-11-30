# Thermomix → carritos

Proyecto personal de Felipe (CDMX). Cocina con Thermomix / Cookidoo y Claude le arma los
carritos de súper. Habla con él en español, corto y directo.

## Reglas de la casa
- Compras y carritos: siempre en la Mac de Felipe y su **Chrome de diario** (el que tiene
  WhatsApp Web abierto). Con Claude in Chrome, ese navegador es el `chrome_device_id` de
  `config/local.json` (el nombre "Browser N" cambia). No le preguntes cuál.
- **Nunca pagues.** Deja el carrito o la pantalla de pago abierta y dile qué botón tocar.
- No le pidas hacer pasos que puedes hacer tú. Solo él mete contraseñas y códigos.
- Dirección de entrega: `direccion` en `config/local.json` (en Uber web a veces sale otra
  dirección guardada: revísala). Ese archivo no se sube (el repo es público); copia
  `config/local.example.json` y llénalo, o búscalo en la memoria del proyecto.
- Al recomendar una receta, avisa de entrada si necesita algo antes (remojo, marinado,
  descongelar) y cuánto tiempo.
- Antes de decir "listo", corre la skill `revisar-carrito`.

## Estructura
- `carritos/`: código Python sin dependencias (revisor, elegir tienda, parsers de Uber Eats, Walmart y La Comer).
- `extractores/`: JavaScript para `javascript_tool` de Claude in Chrome, por sitio.
- `.claude/skills/`: `buscar-tiendas` y `revisar-carrito`.
- `config/tiendas.json`: tiendas cercanas y lo que se sabe de cada una.
- `casos/`: pedidos reales para pruebas (`caso.json` + `recibo.json`).
- `despensa/`: servidor MCP de la despensa (vive en `~/Magnar/despensa` en la Mac).

## Pruebas
`python -m pytest -q`
