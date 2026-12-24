import { alEnviar, boton, campo, confirmar, h, mensaje, pedir, placa, ventana } from './comun.js';

const DIAS = ['L', 'M', 'X', 'J', 'V', 'S', 'D'];
const DIAS_LARGOS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'];
const TIPOS = ['Residente', 'Visitante', 'Proveedor', 'Personal', 'Emergencia'];
const fecha = (iso) => iso.split('-').reverse().join('/');

function vigencia(p) {
  const partes = [];
  if (p.desde && p.hasta) partes.push(`del ${fecha(p.desde)} al ${fecha(p.hasta)}`);
  else if (p.hasta) partes.push(`hasta el ${fecha(p.hasta)}`);
  else if (p.desde) partes.push(`desde el ${fecha(p.desde)}`);
  if (p.dias) partes.push([...p.dias].map((d) => DIAS_LARGOS[d]).join(', '));
  if (p.hora_inicio) partes.push(`de ${p.hora_inicio} a ${p.hora_fin}`);
  const texto = partes.join(', ');
  return texto ? texto[0].toUpperCase() + texto.slice(1) : 'Siempre';
}

export function placas(usuario) {
  const esAdmin = usuario.rol === 'administrador';
  const cuerpo = h('tbody');
  const vacio = h('div', { class: 'vacio', hidden: true });
  const cuenta = h('p', { class: 'tenue' });
  const buscar = h('input', { type: 'search', placeholder: 'Placa, titular o tipo', 'aria-label': 'Buscar en la lista' });
  let espera;
  buscar.addEventListener('input', () => { clearTimeout(espera); espera = setTimeout(cargar, 200); });

  async function cargar() {
    const lista = await pedir('GET', `/api/placas?buscar=${encodeURIComponent(buscar.value)}`);
    cuenta.textContent = `${lista.length} ${lista.length === 1 ? 'placa' : 'placas'}`;
    vacio.hidden = lista.length > 0;
    vacio.replaceChildren(h('p', null, buscar.value ? 'Ninguna placa coincide con esa búsqueda.'
      : 'La lista está vacía. Agrega la primera placa o importa un archivo CSV con una columna «placa».'));
    cuerpo.replaceChildren(...lista.map((p) => h('tr', null,
      h('td', null, placa(p.legible)),
      h('td', null, p.titular || h('span', { class: 'tenue' }, 'Sin titular')),
      h('td', null, p.tipo),
      h('td', { class: 'completa' }, p.bloqueada ? h('span', { class: 'resultado resultado--pare' }, 'Bloqueada') : vigencia(p)),
      h('td', null, p.origen === 'hoja' ? h('p', { class: 'tenue procedencia' }, 'Hoja de cálculo') : esAdmin && h('div', { class: 'grupo' },
        h('button', { type: 'button', class: 'boton', 'aria-label': `Editar ${p.placa}`, onclick: () => editar(p) }, 'Editar'),
        h('button', { type: 'button', class: 'boton', 'aria-label': `Quitar ${p.placa}`, onclick: () => confirmar(
          `¿Quitar ${p.legible.replace('·', ' ')}?`, 'La próxima vez que llegue, la barrera no se abrirá sola.', 'Quitar placa',
          async () => { await pedir('DELETE', `/api/placas/${p.placa}`); mensaje('Placa quitada.'); await cargar(); }) }, 'Quitar'))))));
  }

  function editar(p) {
    const valor = p || { placa: '', titular: '', tipo: 'Residente', dias: '' };
    const dias = DIAS.map((letra, i) => h('label', null,
      h('input', { type: 'checkbox', checked: !valor.dias || valor.dias.includes(i), 'aria-label': DIAS_LARGOS[i] }), h('span', { 'aria-hidden': 'true' }, letra)));
    const bloqueada = h('input', { type: 'checkbox', checked: Boolean(valor.bloqueada) });
    const formulario = alEnviar(h('form', { class: 'ventana' },
      h('h2', null, p ? `Editar ${valor.legible.replace('·', ' ')}` : 'Agregar una placa'),
      h('div', { class: 'dos' },
        campo('Placa', h('input', { name: 'placa', value: valor.placa, required: true, maxlength: 8, autocomplete: 'off', placeholder: 'ABC123' })),
        campo('Tipo', h('select', { name: 'tipo' }, TIPOS.map((t) => h('option', { selected: t === valor.tipo }, t))))),
      campo('Titular', h('input', { name: 'titular', value: valor.titular, maxlength: 80, autocomplete: 'off' }), 'Apartamento, empresa o nombre. Guarda solo lo necesario.'),
      h('div', { class: 'dos' },
        campo('Desde', h('input', { name: 'desde', type: 'date', value: valor.desde || '' })),
        campo('Hasta', h('input', { name: 'hasta', type: 'date', value: valor.hasta || '' })),
        campo('Hora de inicio', h('input', { name: 'hora_inicio', type: 'time', value: valor.hora_inicio || '' })),
        campo('Hora de fin', h('input', { name: 'hora_fin', type: 'time', value: valor.hora_fin || '' }))),
      h('p', { class: 'tenue' }, 'Sin fechas ni horas, puede entrar siempre.'),
      h('fieldset', { class: 'dias' }, h('legend', null, 'Días en que puede entrar'), dias),
      h('label', { class: 'marca' }, bloqueada, 'Bloquear esta placa: nunca abrirá sola'),
      h('span', { 'data-error': '' }),
      h('div', { class: 'ventana__pie' }, boton('Cancelar', async () => d.close()),
        h('button', { type: 'submit', class: 'boton boton--principal' }, p ? 'Guardar cambios' : 'Agregar placa'))),
    async (datos) => {
      const elegidos = dias.map((d, i) => (d.firstChild.checked ? i : '')).join('');
      if (!elegidos) throw new Error('Elige al menos un día.');
      const cuerpoPermiso = { ...datos, dias: elegidos.length === 7 ? '' : elegidos, bloqueada: bloqueada.checked };
      await pedir(p ? 'PUT' : 'POST', p ? `/api/placas/${p.placa}` : '/api/placas', cuerpoPermiso);
      d.close();
      mensaje(p ? 'Cambios guardados.' : 'Placa agregada.');
      await cargar();
    });
    const d = ventana(formulario);
  }

  const archivo = h('input', { type: 'file', accept: '.csv,text/csv', hidden: true, onchange: async () => {
    const elegido = archivo.files[0];
    archivo.value = '';
    if (!elegido) return;
    try {
      const r = await fetch('/api/placas/importar', { method: 'POST', headers: { 'X-Acceso': 'panel' }, body: elegido });
      const datos = await r.json();
      if (!r.ok) throw new Error(datos.detail);
      await cargar();
      if (!datos.errores.length) return mensaje(`${datos.guardadas} placas importadas.`);
      const d = ventana(h('div', { class: 'ventana' }, h('h2', null, `Se importaron ${datos.guardadas} placas`),
        h('p', null, 'Estas filas no se guardaron. Corrígelas y vuelve a importar el archivo.'),
        h('ul', null, datos.errores.slice(0, 20).map((e) => h('li', null, e))),
        h('div', { class: 'ventana__pie' }, boton('Entendido', async () => d.close(), 'boton--principal'))));
    } catch (error) {
      mensaje(error.message, true);
    }
  } });

  cargar().catch((e) => mensaje(e.message, true));
  return {
    raiz: h('div', { class: 'pagina' },
      h('div', { class: 'pagina__titulo' }, h('div', null, h('h1', null, 'Placas autorizadas'), cuenta),
        h('div', { class: 'grupo' },
          h('a', { class: 'boton', href: '/api/placas.csv', download: '' }, 'Exportar'),
          esAdmin && h('button', { class: 'boton', type: 'button', onclick: () => archivo.click() }, 'Importar CSV'), archivo,
          esAdmin && h('button', { class: 'boton boton--principal', type: 'button', onclick: () => editar(null) }, 'Agregar placa'))),
      buscar,
      h('section', { class: 'hoja' },
        h('div', { class: 'tabla' }, h('table', { class: 'apilable' },
          h('thead', null, h('tr', null, ['Placa', 'Titular', 'Tipo', 'Cuándo puede entrar', ''].map((t) => h('th', { scope: 'col' }, t)))), cuerpo)), vacio)),
    actualizar() {},
    cerrar() {},
  };
}
