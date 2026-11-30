# Despensa

Conector (MCP) local para Claude Desktop. Lleva el inventario de la cocina y recomienda recetas de Cookidoo con lo que hay.

- Datos: `despensa.db` (SQLite) en esta misma carpeta. No sale de tu Mac.
- Cookidoo: usa las mismas credenciales que el conector `cookidoo` (`~/.cookidoo.env`).
- Se arranca con: `~/.local/bin/uv run --script ~/Magnar/despensa/server.py`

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
faltantes_a_lista_cookidoo, cocine_receta.
