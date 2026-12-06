# Despensa compartida

El inventario de la cocina vive en un servidor MCP en la nube (Fly.io, código en `despensa/`).
Felipe y Amanda lo agregan a su Claude como conector y ven lo mismo.

- Conectar: claude.ai → Customize → Connectors → Add custom connector, con la URL que da
  `despensa/desplegar.sh` (lleva un token secreto: **nunca la subas al repo**).
- Notas privadas de la casa: `leer_notas` / `guardar_nota` (no van en este repo público).
- Cada noche a las 22:30 (CDMX) descuenta las recetas del plan de Cookidoo de ese día
  (supone que lo planeado se cocinó; `no_cocine` lo deshace).
- Compras: los correos de pedido se reenvían al buzón de la despensa y quedan como "correos
  pendientes". Cuando `ver_despensa` diga que hay, léelos con `correos_pendientes`, regístralos con
  `registrar_compra` y márcalos con `marcar_correo`.
- Desplegar cambios del código: `despensa/desplegar.sh` en la Mac de Felipe.
