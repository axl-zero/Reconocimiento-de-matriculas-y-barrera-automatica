import { alEnviar, boton, campo, confirmar, h, mensaje, pedir, ventana } from './comun.js';
import { conexiones } from './conexiones.js';
import { entrada } from './entrada.js';
import { placas } from './placas.js';
import { porteria } from './porteria.js';
import { registros } from './registros.js';

const PAGINAS = { porteria: ['Portería', porteria], placas: ['Placas', placas], registros: ['Registros', registros], conexiones: ['Conexiones', conexiones] };
const aplicacion = document.getElementById('aplicacion');
let flujo;
let pagina;
let ultimo;

async function arrancar() {
  flujo?.close();
  pagina?.cerrar();
  pagina = ultimo = undefined;
  document.body.classList.remove('desconectado');
  let sesion;
  try {
    sesion = await pedir('GET', '/api/sesion');
  } catch (error) {
    aplicacion.replaceChildren(h('main', { class: 'entrada' }, h('h1', null, error.message), boton('Reintentar', arrancar, 'boton--principal')));
    return;
  }
  document.title = 'Acceso vehicular';
  if (sesion.usuario) panel(sesion);
  else aplicacion.replaceChildren(entrada(sesion, arrancar));
}

function panel(sesion) {
  const { usuario } = sesion;
  const enlaces = Object.entries(PAGINAS).map(([clave, [nombre]]) => h('a', { href: `#/${clave}`, 'data-pagina': clave }, nombre));
  const avisos = h('ul', { class: 'avisos', 'aria-live': 'assertive' });
  const contenido = h('main', { id: 'contenido', tabindex: '-1' });
  const menu = h('details', { class: 'cuenta' }, h('summary', null, usuario.nombre), h('div', { class: 'cuenta__menu' },
    usuario.rol === 'administrador' && h('button', { type: 'button', onclick: personas }, 'Personas con acceso'),
    h('button', { type: 'button', onclick: cambiarTema }, 'Cambiar entre día y noche'),
    h('button', { type: 'button', onclick: async () => { await pedir('DELETE', '/api/sesion'); arrancar(); } }, 'Salir')));
  document.addEventListener('click', (e) => { if (!menu.contains(e.target)) menu.open = false; });
  aplicacion.replaceChildren(
    h('header', { class: 'cabecera' },
      h('div', { class: 'cabecera__nombre' }, sesion.nombre, sesion.modo === 'simulado' && h('span', { class: 'cabecera__modo' }, 'Simulado')),
      h('nav', { class: 'navegacion', 'aria-label': 'Secciones' }, enlaces), menu),
    avisos, contenido);

  function mostrar() {
    const clave = PAGINAS[location.hash.slice(2)] ? location.hash.slice(2) : 'porteria';
    pagina?.cerrar();
    pagina = PAGINAS[clave][1](usuario);
    contenido.replaceChildren(pagina.raiz);
    enlaces.forEach((a) => (a.dataset.pagina === clave ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
    if (ultimo) pagina.actualizar(ultimo);
  }
  window.onhashchange = () => { mostrar(); contenido.focus({ preventScroll: true }); scrollTo(0, 0); };
  mostrar();

  let textoAvisos = '';
  let cortada = false;
  const pintarAvisos = () => {
    const lista = cortada ? [{ nivel: 'alto', texto: 'Se perdió la conexión con el equipo. Lo que ves puede estar desactualizado.' }] : ultimo?.avisos || [];
    const nuevo = JSON.stringify(lista);
    if (nuevo === textoAvisos) return;
    textoAvisos = nuevo;
    avisos.replaceChildren(...lista.map((a) => h('li', { class: a.nivel }, a.texto)));
  };
  const conectar = () => {
    flujo?.close();
    if (document.hidden) return;
    flujo = new EventSource('/api/flujo');
    flujo.onmessage = (e) => {
      cortada = false;
      document.body.classList.remove('desconectado');
      ultimo = JSON.parse(e.data);
      pagina.actualizar(ultimo);
      pintarAvisos();
    };
    flujo.addEventListener('salir', arrancar);
    flujo.onerror = () => {
      cortada = true;
      document.body.classList.add('desconectado');
      pintarAvisos();
      // El navegador solo reintenta los cortes de red; un rechazo del servidor hay que consultarlo.
      if (flujo.readyState === EventSource.CLOSED) setTimeout(() => pedir('GET', '/api/estado').then(conectar, () => setTimeout(conectar, 3000)), 1500);
    };
  };
  document.onvisibilitychange = conectar;
  conectar();
}

function cambiarTema() {
  const noche = getComputedStyle(document.documentElement).colorScheme.includes('dark');
  document.documentElement.dataset.tema = noche ? 'dia' : 'noche';
  localStorage.setItem('tema', noche ? 'dia' : 'noche');
}

async function personas() {
  const lista = h('tbody');
  const pintar = (gente) => lista.replaceChildren(...gente.map((p) => h('tr', null, h('td', null, h('strong', null, p.nombre)),
    h('td', null, p.rol === 'administrador' ? 'Administrador' : 'Operador'),
    h('td', null, h('button', { type: 'button', class: 'boton', 'aria-label': `Quitar a ${p.nombre}`, onclick: () => confirmar(`¿Quitar a ${p.nombre}?`, 'Dejará de poder entrar en este panel ahora mismo.',
      'Quitar persona', async () => pintar(await pedir('DELETE', `/api/usuarios/${encodeURIComponent(p.nombre)}`))) }, 'Quitar')))));
  try {
    pintar(await pedir('GET', '/api/usuarios'));
  } catch (error) {
    mensaje(error.message, true);
    return;
  }
  const formulario = alEnviar(h('form', { class: 'ventana' }, h('h2', null, 'Personas con acceso'), h('table', null, lista),
    h('div', { class: 'dos' },
      campo('Usuario nuevo', h('input', { name: 'usuario', required: true, minlength: 3, maxlength: 40, autocomplete: 'off' })),
      campo('Contraseña', h('input', { name: 'clave', type: 'password', required: true, minlength: 10, autocomplete: 'new-password' }), 'Diez caracteres o más.')),
    campo('Puede', h('select', { name: 'rol' }, h('option', { value: 'operador' }, 'Manejar la barrera y ver los registros'), h('option', { value: 'administrador' }, 'Todo, incluida la lista de placas'))),
    h('span', { 'data-error': '' }),
    h('div', { class: 'ventana__pie' }, boton('Cerrar', async () => d.close()), h('button', { type: 'submit', class: 'boton boton--principal' }, 'Agregar persona'))),
  async (datos) => {
    pintar(await pedir('POST', '/api/usuarios', datos));
    formulario.reset();
    mensaje(`${datos.usuario} ya puede entrar.`);
  });
  const d = ventana(formulario);
}

document.addEventListener('sesion-vencida', arrancar);
arrancar();
