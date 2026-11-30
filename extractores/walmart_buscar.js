// Walmart México (walmart.com.mx, incluye súper): resultados de búsqueda.
// Abrir primero (con navigate, solo): https://www.walmart.com.mx/search?q=<término>
// Luego pegar esto en javascript_tool. Cada tarjeta se parsea con carritos.walmart.parse_tarjeta.
// Ojo: sin sesión, Walmart usa una tienda por omisión (vista el 29/11/2026: SC Félix Cuevas, 03810);
// precios y existencias pueden variar contra la tienda de la dirección de Felipe.
// Verificado el 2026-11-29.
await new Promise(r => setTimeout(r, 4000));
JSON.stringify({
  tienda: ((document.querySelector('header') || {}).innerText || '').split('\n').filter(s => /^SC |Walmart|Bodega|Superama/.test(s))[0] || '',
  tarjetas: [...document.querySelectorAll('[data-item-id]')]
    .slice(0, 15)
    .map(t => t.innerText.replace(/\n+/g, ' | ')),
});
