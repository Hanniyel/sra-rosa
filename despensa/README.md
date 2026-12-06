# Despensa

Conector (MCP) de la casa, compartido por Felipe y Amanda. Lleva el inventario de la cocina y recomienda recetas de Cookidoo con lo que hay.

- En la nube: Fly.io (`fly.toml`, `Dockerfile`), datos en un volumen (`/data/despensa.db`).
  Se despliega con `./desplegar.sh` desde la Mac de Felipe. Ver `casa/despensa.md`.
- Con `DESPENSA_TOKEN` corre por HTTP (`/<token>/mcp`, correo entrante en `/<token>/correo`) y
  descuenta el plan de Cookidoo a las 22:30. Sin él, corre local por stdio como antes
  (`~/.local/bin/uv run --script server.py`).
- Cookidoo: `COOKIDOO_EMAIL` / `COOKIDOO_PASSWORD` (secretos en Fly, o `~/.cookidoo.env` local).

## Qué le puedes pedir a Claude
- "Agrega a la despensa: 2 kg de arroz, 1 litro de crema y cilantro"
- "Registra mi pedido de Walmart" (pega el correo o una captura del pedido)
- "¿Qué hay en la despensa?" / "¿Qué caduca pronto?"
- "¿Qué cocino hoy con lo que tengo?" / "Algo rápido de menos de 30 min con pollo"
- "Ya cociné la receta X" / "Se acabaron los huevos"
- "Pon los faltantes de esas recetas en mi lista de Cookidoo"

## Herramientas
ver_despensa, agregar_a_despensa, registrar_compra, usar_ingredientes, editar_item,
quitar_de_despensa, ver_compras, basicos, recomendar_recetas, revisar_receta,
faltantes_a_lista_cookidoo, cocine_receta, no_cocine, ver_cocinadas,
descontar_plan_de_hoy, correos_pendientes, marcar_correo, leer_notas, guardar_nota.
