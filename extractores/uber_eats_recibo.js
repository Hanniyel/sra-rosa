// Uber Eats: texto del recibo de un pedido.
// En https://www.ubereats.com/orders haz clic en "View receipt" del pedido; el recibo
// vive en un iframe. Pegar esto en javascript_tool y pasar el texto a
// carritos.uber_eats.parse_recibo. Trae "Peso final" de lo que se vende a granel.
// Verificado el 2026-11-29.
await new Promise(r => setTimeout(r, 2500));
[...document.querySelectorAll('iframe')]
  .map(f => { try { return f.contentDocument.body.innerText; } catch (e) { return ''; } })
  .join('\n');
