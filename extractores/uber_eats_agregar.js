// Uber Eats: agrega al carrito la tarjeta cuyo nombre contiene NOMBRE, N veces.
// Usar en la página de búsqueda de la tienda (ver uber_eats_buscar.js).
// Cambiar NOMBRE y N antes de ejecutar. Mismo método que se usó el 2026-11-28 en Sumesa;
// si Uber cambia las etiquetas de los botones, revisa con find "Agregar rápido".
const NOMBRE = 'Papa russet', N = 1;
const a = [...document.querySelectorAll('a[href*=quickView]')].find(x => x.innerText.includes(NOMBRE));
if (!a) { 'NO ENCONTRADO: ' + NOMBRE; } else {
  const btn = [...a.querySelectorAll('button')].find(b => /Agregar rápido|Quick add/i.test(b.getAttribute('aria-label') || b.innerText));
  btn && btn.click();
  await new Promise(r => setTimeout(r, 1200));
  for (let i = 1; i < N; i++) {
    const inc = [...a.querySelectorAll('button')].find(b => /Incremento|Increment/i.test(b.getAttribute('aria-label') || ''));
    if (!inc) break;
    inc.click();
    await new Promise(r => setTimeout(r, 700));
  }
  'OK ' + NOMBRE + ' x' + N;
}
