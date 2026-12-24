import { RESULTADOS, boton, h, mensaje, momento, pedir, placa, resultado, verFoto } from './comun.js';

const POR_PAGINA = 25;
const METODOS = { 'automático': 'Cámara', simulado: 'Cámara simulada', operador: 'Panel', pulsador: 'Pulsador' };

export function registros() {
  const buscar = h('input', { type: 'search', placeholder: 'Buscar una placa', 'aria-label': 'Buscar una placa' });
  const cual = h('select', { 'aria-label': 'Resultado' }, h('option', { value: '' }, 'Todos los resultados'),
    Object.entries(RESULTADOS).map(([valor, [texto]]) => h('option', { value: valor }, texto)));
  const desde = h('input', { type: 'date', 'aria-label': 'Desde' });
  const hasta = h('input', { type: 'date', 'aria-label': 'Hasta' });
  const cuerpo = h('tbody');
  const vacio = h('div', { class: 'vacio', hidden: true }, h('p', null, 'No hay registros con esos filtros.'));
  const cuenta = h('span', { class: 'cifra' });
  const exportar = h('a', { class: 'boton', download: '' }, 'Exportar CSV');
  let salto = 0;
  const anterior = boton('Anteriores', () => { salto = Math.max(0, salto - POR_PAGINA); return cargar(); });
  const siguiente = boton('Siguientes', () => { salto += POR_PAGINA; return cargar(); });

  const filtros = () => new URLSearchParams({ buscar: buscar.value, resultado: cual.value, desde: desde.value, hasta: hasta.value });

  async function cargar() {
    const consulta = filtros();
    exportar.href = `/api/registros.csv?${consulta}`;
    consulta.set('limite', POR_PAGINA);
    consulta.set('salto', salto);
    const { filas, total } = await pedir('GET', `/api/registros?${consulta}`);
    vacio.hidden = total > 0;
    cuenta.textContent = total ? `${salto + 1} a ${Math.min(salto + POR_PAGINA, total)} de ${total}` : '';
    // boton() vuelve a activarlos al terminar, así que el límite se marca ocultándolos.
    anterior.hidden = salto === 0;
    siguiente.hidden = salto + POR_PAGINA >= total;
    cuerpo.replaceChildren(...filas.map((f) => h('tr', null,
      h('td', null, f.foto ? h('button', { type: 'button', class: 'miniatura', 'aria-label': 'Ver la foto', onclick: () => verFoto(f) },
        h('img', { src: `/api/fotos/${f.foto}`, alt: '', loading: 'lazy' })) : null),
      h('td', null, momento(f.momento)),
      h('td', null, f.legible ? placa(f.legible) : null),
      h('td', null, resultado(f.resultado)),
      h('td', { class: 'completa' }, f.motivo),
      h('td', null, METODOS[f.metodo] || f.metodo, f.usuario && `, ${f.usuario}`),
      h('td', { class: 'cifra' }, f.confianza == null ? null : `${Math.round(f.confianza * 100)} %`))));
  }

  let espera;
  const cambiar = () => { salto = 0; clearTimeout(espera); espera = setTimeout(() => cargar().catch((e) => mensaje(e.message, true)), 200); };
  [buscar, cual, desde, hasta].forEach((c) => c.addEventListener('input', cambiar));
  cambiar();

  return {
    raiz: h('div', { class: 'pagina' },
      h('div', { class: 'pagina__titulo' }, h('h1', null, 'Registros'), exportar),
      h('div', { class: 'filtros' }, buscar, cual, desde, hasta),
      h('section', { class: 'hoja' },
        h('div', { class: 'tabla' }, h('table', { class: 'apilable' },
          h('thead', null, h('tr', null, ['Foto', 'Cuándo', 'Placa', 'Resultado', 'Motivo', 'Quién', 'Confianza'].map((t) => h('th', { scope: 'col' }, t)))), cuerpo)),
        vacio, h('div', { class: 'paginas' }, cuenta, h('div', { class: 'grupo' }, anterior, siguiente)))),
    actualizar() {},
    cerrar() {},
  };
}
