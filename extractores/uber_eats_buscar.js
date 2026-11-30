// Uber Eats: tarjetas de producto de la página de búsqueda de una tienda.
// Abrir primero (con navigate, solo):
//   https://www.ubereats.com/mx/store/<slug>/<id>/search?storeSearchQuery=<término>
// Luego pegar esto en javascript_tool. Devuelve JSON con ETA y tarjetas;
// cada tarjeta se parsea con carritos.uber_eats.parse_tarjeta.
// Verificado el 2026-11-29 en Sumesa Oaxaca.
await new Promise(r => setTimeout(r, 3500));
JSON.stringify({
  tienda: (document.querySelector('h1') || {}).innerText || '',
  eta: (document.body.innerText.match(/\d+\s*min/) || [''])[0],
  // Si la tienda está cerrada: "Abre a las 7:00 a.m. • Pedidos programados • Costo de envío: MXN29"
  estado: (document.body.innerText.match(/[^\n]*(Abre a las|Cerrado|Costo de env[ií]o)[^\n]*/i) || [''])[0],
  tarjetas: [...document.querySelectorAll('a[href*=quickView]')]
    .slice(0, 15)
    .map(a => a.innerText.replace(/\n+/g, ' | ')),
});
