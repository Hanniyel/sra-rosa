# Thermomix → carritos

Proyecto de la casa de Felipe y Amanda (CDMX). Cocinan con Thermomix TM7 / Cookidoo y Claude les
arma los carritos de súper y lleva la despensa. Habla en español, corto y directo.

## Antes de empezar
El repo es **público**. Lee `casa/` (reglas generales) y llama `leer_notas()` del conector de la
despensa: ahí está lo privado (dirección, cuentas y navegadores para compras, familia, menú de la
semana). Es la memoria compartida entre el Claude de Felipe y el de Amanda: **cuando aprendas algo
que el otro deba saber, guárdalo**: lo general en `casa/` (commit y push, `git pull` antes), lo
personal con `guardar_nota`. No dejes memoria solo en tu sesión.

## Reglas de la casa (detalle en `casa/preferencias.md`)
- Compras y carritos: cuenta, navegador (por deviceId) y dirección en `leer_notas("compras")`.
  No preguntes cuál navegador.
- **Nunca pagues.** Deja el carrito o la pantalla de pago abierta y di qué botón tocar.
- No pidas pasos que puedes hacer tú. Solo ellos meten contraseñas, códigos y tarjetas.
- Solo recetas compatibles con TM7. Avisa de entrada de remojos, marinados, congelar o descongelar.
- Antes de decir "listo" con un carrito, corre la skill `revisar-carrito`.
- Nunca subas datos personales, contraseñas ni la URL/token de la despensa (repo público).

## Estructura
- `casa/`: reglas generales de la casa (lo privado está en `leer_notas`).
- `carritos/`: código Python sin dependencias (revisor, elegir tienda, parsers de Uber Eats, Walmart y La Comer).
- `extractores/`: JavaScript para `javascript_tool` de Claude in Chrome, por sitio.
- `.claude/skills/`: `buscar-tiendas` y `revisar-carrito`.
- `config/tiendas.json`: tiendas cercanas y lo que se sabe de cada una.
- `casos/`: pedidos reales para pruebas (`caso.json` + `recibo.json`).
- `despensa/`: servidor MCP de la despensa compartida (Fly.io; `desplegar.sh`).

## Pruebas
`python -m pytest -q`
