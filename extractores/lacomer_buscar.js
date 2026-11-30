// La Comer (lacomer.com.mx): resultados de búsqueda.
// Abrir primero (con navigate, solo):
//   https://www.lacomer.com.mx/lacomer/#!/item-search/400/<término>/false?p=1&t=0&succId=400&succFmt=100
// (400 = sucursal Lago Alberto). Si redirige a "Registro", abre https://www.lacomer.com.mx,
// escribe en "Busca uno o más productos" y Enter: después la URL de arriba ya funciona.
// Cada tarjeta se parsea con carritos.lacomer.parse_tarjeta. Verificado el 2026-11-29.
await new Promise(r => setTimeout(r, 4000));
JSON.stringify({
  tarjetas: [...document.querySelectorAll('.li_prod_picture')]
    .slice(0, 15)
    .map(c => c.innerText.replace(/\n+/g, ' | ').replace(/EN [A-ZÁÉÍÓÚ]+ TE BONIFICAMOS[^|]*\| /g, '')),
});
