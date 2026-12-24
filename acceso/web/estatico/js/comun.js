// Piezas compartidas por todas las páginas.

const SVG = 'http://www.w3.org/2000/svg';

function completar(el, props, hijos) {
  for (const [nombre, valor] of Object.entries(props || {})) {
    if (valor == null || valor === false) continue;
    if (nombre.startsWith('on')) el.addEventListener(nombre.slice(2), valor);
    else if (nombre.startsWith('--')) el.style.setProperty(nombre, valor);
    else if (typeof valor === 'boolean') el[nombre] = valor;
    else el.setAttribute(nombre, valor);
  }
  // append() trata el texto como texto: nada de lo que escriba una persona se interpreta como HTML.
  el.append(...hijos.flat().filter((hijo) => hijo != null && hijo !== false));
  return el;
}

export const h = (tag, props, ...hijos) => completar(document.createElement(tag), props, hijos);
export const s = (tag, props, ...hijos) => completar(document.createElementNS(SVG, tag), props, hijos);

export async function pedir(metodo, ruta, cuerpo) {
  const opciones = { method: metodo, headers: { 'X-Acceso': 'panel' } };
  if (typeof cuerpo === 'string') opciones.body = cuerpo;
  else if (cuerpo) {
    opciones.body = JSON.stringify(cuerpo);
    opciones.headers['Content-Type'] = 'application/json';
  }
  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch {
    throw new Error('No hay conexión con el equipo de la portería.');
  }
  const datos = await respuesta.json().catch(() => ({}));
  if (respuesta.status === 401 && ruta !== '/api/sesion') document.dispatchEvent(new Event('sesion-vencida'));
  if (!respuesta.ok) throw new Error(typeof datos.detail === 'string' ? datos.detail : 'Hay un dato que no es válido. Revísalo.');
  return datos;
}

export function mensaje(texto, mal = false) {
  const p = h('p', { class: mal ? 'mal' : '' }, texto);
  const zona = document.getElementById('mensajes');
  zona.append(p);
  while (zona.children.length > 3) zona.firstChild.remove();
  setTimeout(() => p.remove(), mal ? 8000 : 4000);
}

/** Botón que ejecuta una acción, se bloquea mientras dura y cuenta el error si falla. */
export function boton(texto, accion, clase = '') {
  const el = h('button', { type: 'button', class: `boton ${clase}` }, texto);
  el.addEventListener('click', async () => {
    el.disabled = true;
    try {
      await accion();
    } catch (error) {
      mensaje(error.message, true);
    } finally {
      el.disabled = false;
    }
  });
  return el;
}

export function placa(legible, clase = '') {
  if (!legible) return h('span', { class: `placa placa--vacia ${clase}`, 'aria-hidden': 'true' }, '– – –');
  const [izquierda, ...resto] = legible.split('·');
  return h('span', { class: `placa ${clase}`, 'aria-label': `Placa ${legible.replace('·', ' ')}`, role: 'img' },
    h('span', { 'aria-hidden': 'true' }, izquierda, resto.length ? h('i', null, '·') : null, ...resto));
}

export const RESULTADOS = {
  AUTORIZADO: ['Autorizado', 'pasa'],
  'EN ESPERA': ['En espera', 'espera'],
  DENEGADO: ['Rechazado', 'pare'],
  PARADA: ['Parada', 'pare'],
  REARME: ['Rearme', 'espera'],
  REVISAR: ['Revisar', 'pare'],
};

export function resultado(valor) {
  const [texto, tono] = RESULTADOS[valor] || [valor, 'espera'];
  return h('span', { class: `resultado resultado--${tono}` }, texto);
}

const HORA = new Intl.DateTimeFormat('es-CO', { hour: 'numeric', minute: '2-digit' });
const DIA = new Intl.DateTimeFormat('es-CO', { day: 'numeric', month: 'short' });
export function momento(iso) {
  const fecha = new Date(iso);
  const hoy = fecha.toDateString() === new Date().toDateString();
  return h('time', { datetime: iso, class: 'cifra' }, hoy ? HORA.format(fecha) : `${DIA.format(fecha)}, ${HORA.format(fecha)}`);
}

/** Abre una ventana y la retira del documento al cerrarla. */
export function ventana(contenido, clase = '') {
  const dialogo = h('dialog', { class: clase }, contenido);
  dialogo.addEventListener('close', () => dialogo.remove());
  dialogo.addEventListener('click', (e) => e.target === dialogo && dialogo.close());
  document.body.append(dialogo);
  dialogo.showModal();
  return dialogo;
}

export function confirmar(titulo, texto, si, accion) {
  const d = ventana(h('div', { class: 'ventana' }, h('h2', null, titulo), h('p', null, texto),
    h('div', { class: 'ventana__pie' },
      boton('Cancelar', async () => d.close()),
      boton(si, async () => { await accion(); d.close(); }, 'boton--parar'))));
}

export function verFoto(registro) {
  const d = ventana(h('div', { class: 'ventana' },
    h('img', { src: `/api/fotos/${registro.foto}`, alt: `Imagen de la cámara al registrar ${registro.legible || 'el vehículo'}` }),
    h('div', { class: 'grupo' }, registro.legible && placa(registro.legible), resultado(registro.resultado), momento(registro.momento)),
    h('p', null, registro.motivo),
    h('div', { class: 'ventana__pie' }, boton('Cerrar', async () => d.close()))), 'foto');
}

export const campo = (texto, control, ayuda) =>
  h('label', { class: 'campo' }, h('span', null, texto), control, ayuda && h('small', null, ayuda));

/** Envía un formulario y muestra el error dentro de él, junto a los datos por corregir. */
export function alEnviar(formulario, accion) {
  const error = h('p', { class: 'error', role: 'alert', hidden: true });
  formulario.querySelector('[data-error]').replaceWith(error);
  formulario.addEventListener('submit', async (evento) => {
    evento.preventDefault();
    const enviar = formulario.querySelector('[type=submit]');
    enviar.disabled = true;
    error.hidden = true;
    try {
      await accion(Object.fromEntries(new FormData(formulario)));
    } catch (fallo) {
      error.textContent = fallo.message;
      error.hidden = false;
    } finally {
      enviar.disabled = false;
    }
  });
  return formulario;
}
