import { boton, campo, h, mensaje, momento, pedir, placa, resultado, s, verFoto } from './comun.js';
import { bancoDePruebas } from './pruebas.js';

const BARRERA = {
  CERRADA: 'Barrera cerrada', ABRIENDO: 'Abriendo', ABIERTA: 'Barrera abierta', CERRANDO: 'Cerrando', DETENIDA: 'Barrera detenida',
};

export function porteria(usuario) {
  const esAdmin = usuario.rol === 'administrador';
  const partes = [decision(esAdmin), barrera(), camara(), carril(), ultimos()];
  const [vDecision, vBarrera, vCamara, vCarril, vUltimos] = partes;
  const lado = h('div', { class: 'lado' }, vDecision.raiz, vBarrera.raiz);
  let pruebas;
  return {
    raiz: h('div', { class: 'pagina porteria' },
      h('h1', { class: 'oculto-visual' }, 'Portería'),
      lado, h('div', { class: 'vista' }, vCamara.raiz, vCarril.raiz), vUltimos.raiz),
    actualizar(estado) {
      if (estado.simulador && !pruebas) {
        pruebas = bancoDePruebas();
        lado.append(pruebas.raiz);
      }
      pruebas?.actualizar(estado);
      partes.forEach((p) => p.actualizar(estado));
    },
    cerrar: () => vCamara.cerrar(),
  };
}

// Decisión sobre el vehículo que está delante -----------------------------------------------

function decision(esAdmin) {
  const raiz = h('section', { class: 'decision', 'aria-live': 'polite' });
  let clave = '';

  function espera(v) {
    const corregir = h('input', { name: 'placa', maxlength: 8, autocomplete: 'off', spellcheck: 'false', value: v.placa, placeholder: 'ABC123' });
    const titular = h('input', { maxlength: 80, autocomplete: 'off', placeholder: 'Apartamento, empresa o nombre' });
    const agregar = h('input', { type: 'checkbox', onchange: () => { quien.hidden = !agregar.checked; } });
    const quien = campo('¿De quién es?', titular);
    quien.hidden = true;
    const correccion = campo(v.placa ? 'Corregir la placa' : 'Placa que ves en la imagen', corregir);
    correccion.hidden = Boolean(v.placa);
    const mostrar = v.placa && h('button', { type: 'button', class: 'boton boton--texto', onclick: () => {
      correccion.hidden = false;
      mostrar.hidden = true;
      corregir.focus();
    } }, 'La placa está mal leída');
    const decidir = (que, datos, hecho) => async () => {
      await pedir('POST', `/api/espera/${v.id}/${que}`, datos?.());
      if (hecho) mensaje(hecho);
    };
    return [
      h('div', { class: 'decision__acciones' },
        boton('Dejar pasar', decidir('aprobar', () => ({ placa: correccion.hidden ? '' : corregir.value, agregar: agregar.checked, titular: titular.value })), 'boton--principal'),
        boton('No dejar pasar', decidir('rechazar', null, 'Vehículo rechazado.'))),
      correccion,
      esAdmin && h('label', { class: 'marca' }, agregar, 'Agregarla a la lista para la próxima vez'),
      esAdmin && quien, mostrar,
    ];
  }

  function dibujar(v, estadoBarrera) {
    // La parada manda sobre cualquier permiso: nunca se muestra «puede pasar» con la barrera detenida.
    if (estadoBarrera === 'DETENIDA') {
      raiz.className = 'decision decision--pare';
      raiz.replaceChildren(placa(v?.legible, 'placa--grande'), h('div', { class: 'decision__texto' },
        h('h2', null, 'Nadie debe pasar'), h('p', null, 'La barrera está detenida. Rearma el sistema cuando la zona esté despejada.')));
      return;
    }
    if (!v) {
      raiz.className = 'decision';
      raiz.replaceChildren(placa('', 'placa--grande'), h('div', { class: 'decision__texto' },
        h('h2', null, 'Sin vehículos'), h('p', { class: 'tenue' }, 'La próxima placa que lea la cámara aparecerá aquí.')));
      return;
    }
    const tono = { AUTORIZADO: 'pasa', DENEGADO: 'pare' }[v.resultado] || 'espera';
    const titulo = { AUTORIZADO: 'Puede pasar', DENEGADO: 'No puede pasar' }[v.resultado] || 'Espera tu decisión';
    raiz.className = `decision decision--${tono}`;
    raiz.replaceChildren(...[
      placa(v.legible, 'placa--grande'),
      h('div', { class: 'decision__texto' }, h('h2', null, titulo),
        v.permiso?.titular && h('p', null, h('strong', null, v.permiso.titular)),
        h('p', null, v.motivo),
        v.resultado === 'AUTORIZADO' && estadoBarrera === 'CERRANDO' && h('p', null, 'La barrera ya se está cerrando.')),
      ...(v.atendida ? [] : espera(v)),
    ].filter(Boolean));
  }

  return {
    raiz,
    actualizar({ visita, barrera: b }) {
      // Solo se redibuja si algo cambió: así no se borra lo que alguien está escribiendo.
      const nueva = JSON.stringify([visita && [visita.id, visita.legible, visita.resultado, visita.motivo, visita.atendida],
        ['DETENIDA', 'CERRANDO'].includes(b.estado) && b.estado]);
      if (nueva === clave) return;
      clave = nueva;
      dibujar(visita, b.estado);
      const espera_ = visita && !visita.atendida && b.estado !== 'DETENIDA';
      document.title = espera_ ? `${visita.legible || 'Un vehículo'} espera` : 'Acceso vehicular';
    },
  };
}

// Barrera ----------------------------------------------------------------------------------------

function barrera() {
  const brazo = s('line', { x1: 78, y1: 46, x2: 8, y2: 46, class: 'pluma' });
  const nombre = h('strong');
  const motivo = h('span', { class: 'tenue' });
  const orden = (ruta, datos) => () => pedir('POST', `/api/barrera/${ruta}`, datos);
  const abrir = boton('Abrir', orden('abrir', { mantener: false }), 'boton--principal');
  const mantener = boton('Dejar abierta', orden('abrir', { mantener: true }));
  const cerrar = boton('Cerrar', orden('cerrar'));
  const parar = boton('Detener la barrera', orden('detener'), 'boton--parar ancho');
  const rearmar = boton('Rearmar', orden('rearmar'), 'boton--principal ancho');
  const consejo = h('p', { hidden: true }, 'Comprueba que no haya nadie bajo el brazo. Al rearmar, el brazo sube.');
  return {
    raiz: h('section', { class: 'barrera' },
      h('div', { class: 'barrera__estado' },
        s('svg', { viewBox: '0 0 92 68', 'aria-hidden': 'true' },
          s('rect', { x: 72, y: 38, width: 14, height: 28, rx: 2, fill: '#d86f2c' }), brazo, s('circle', { cx: 79, cy: 46, r: 5, fill: 'currentColor' })),
        h('div', { 'aria-live': 'polite' }, nombre, motivo)),
      consejo, h('div', { class: 'barrera__acciones' }, abrir, mantener, cerrar, rearmar, parar)),
    actualizar({ barrera: b, sensores, actuador }) {
      const a = (b.angulo * Math.PI) / 180;
      brazo.setAttribute('x2', 78 - 70 * Math.cos(a));
      brazo.setAttribute('y2', 46 - 44 * Math.sin(a));
      brazo.classList.toggle('pluma--abierta', b.angulo > 70);
      nombre.textContent = b.mantenida && b.estado === 'ABIERTA' ? 'Barrera abierta sin límite' : BARRERA[b.estado];
      motivo.textContent = b.motivo;
      const detenida = b.estado === 'DETENIDA';
      const abierta = b.estado === 'ABIERTA';
      abrir.hidden = detenida || abierta;
      mantener.hidden = detenida || b.mantenida;
      cerrar.hidden = !abierta || actuador === 'rele';
      parar.hidden = detenida;
      rearmar.hidden = consejo.hidden = !detenida;
      rearmar.disabled = detenida && sensores.emergencia;
      consejo.textContent = sensores.emergencia
        ? 'La parada de emergencia sigue pulsada. Suéltala para poder rearmar.'
        : 'Comprueba que no haya nadie bajo el brazo. Al rearmar, el brazo sube.';
    },
  };
}

// Cámara --------------------------------------------------------------------------------------------

function camara() {
  const imagen = h('img', { alt: 'Imagen en vivo de la entrada' });
  const marcas = s('svg', { 'aria-hidden': 'true' });
  const detalle = h('span');
  const falla = h('div', { class: 'camara__falla', hidden: true }, h('strong', null, 'Sin imagen'), detalle);
  // Con la pestaña oculta se corta el video: ahorra red y procesador en la Raspberry Pi.
  const encender = () => { imagen.src = document.hidden ? 'data:,' : `/api/video?t=${Date.now()}`; };
  document.addEventListener('visibilitychange', encender);
  encender();
  let funcionaba = true;
  return {
    raiz: h('figure', { class: 'camara' }, imagen, marcas, falla),
    actualizar({ camara: c, cajas, cuadro }) {
      if (c.funciona && !funcionaba) encender();
      funcionaba = c.funciona;
      falla.hidden = c.funciona;
      detalle.textContent = c.error || 'La cámara no envía imagen.';
      if (!cuadro) return;
      marcas.setAttribute('viewBox', `0 0 ${cuadro[0]} ${cuadro[1]}`);
      marcas.replaceChildren(...(c.funciona ? cajas : []).map(({ caja: [x1, y1, x2, y2] }) =>
        s('rect', { x: x1 - 6, y: y1 - 6, width: x2 - x1 + 12, height: y2 - y1 + 12, rx: 6 })));
    },
    cerrar() {
      document.removeEventListener('visibilitychange', encender);
      imagen.src = 'data:,';
    },
  };
}

// Carril visto desde arriba: una unidad del dibujo es un centímetro -----------------------------------

const SENSOR = 545;
const BRAZO = SENSOR + 60;

function carril() {
  const cono = s('path', { class: 'cono' });
  const haz = s('line', { x1: BRAZO, x2: BRAZO, y1: 26, y2: 274, class: 'haz' });
  const pluma = s('line', { x1: BRAZO, x2: BRAZO, y1: 282, y2: 22, class: 'pluma', 'stroke-width': 9 });
  const carro = s('g', { hidden: true },
    s('rect', { x: -380, y: 62, width: 380, height: 176, rx: 42, class: 'carro' }),
    s('path', { d: 'M-128 78 Q-92 150 -128 222 L-176 208 Q-160 150 -176 92Z', class: 'vidrio' }),
    s('path', { d: 'M-318 86 Q-336 150 -318 214 L-290 204 Q-300 150 -290 96Z', class: 'vidrio' }));
  const distancia = s('text', { x: 24, y: 294 });
  const fotocelula = s('text', { x: BRAZO + 22, y: 294 });
  return {
    raiz: s('svg', { class: 'carril', viewBox: '0 0 1000 300', role: 'img', 'aria-label': 'Carril visto desde arriba' },
      s('rect', { x: 0, y: 26, width: 1000, height: 248, class: 'via' }),
      s('line', { x1: 0, x2: 1000, y1: 27, y2: 27, class: 'borde' }), s('line', { x1: 0, x2: 1000, y1: 273, y2: 273, class: 'borde' }),
      s('line', { x1: 0, x2: 1000, y1: 150, y2: 150, class: 'guia' }),
      cono, carro, haz,
      s('rect', { x: SENSOR - 7, y: 136, width: 16, height: 28, rx: 3, class: 'equipo' }),
      s('rect', { x: BRAZO - 8, y: 12, width: 16, height: 14, rx: 2, class: 'equipo' }),
      s('rect', { x: BRAZO - 8, y: 264, width: 16, height: 12, rx: 2, class: 'equipo' }),
      s('rect', { x: BRAZO - 13, y: 271, width: 26, height: 28, rx: 3, class: 'poste' }), pluma, distancia, fotocelula),
    actualizar({ sensores: x, barrera: b, simulador }) {
      const presente = x.distancia_cm != null && x.distancia_cm < 399;
      const delante = simulador ? simulador.vehiculo?.delante_cm : presente ? x.distancia_cm : x.paso_libre ? null : -180;
      carro.toggleAttribute('hidden', delante == null);
      if (delante != null) carro.setAttribute('transform', `translate(${SENSOR - delante} 0)`);
      const largo = Math.min(x.distancia_cm ?? 0, 400);
      cono.setAttribute('d', `M${SENSOR - 6} 150 L${SENSOR - largo} ${150 - largo * 0.13} L${SENSOR - largo} ${150 + largo * 0.13}Z`);
      cono.classList.toggle('cono--activo', presente);
      haz.classList.toggle('haz--tapado', !x.paso_libre);
      // Desde arriba, el brazo se ve más corto cuanto más sube.
      pluma.setAttribute('y2', 282 - 260 * Math.max(0.03, Math.cos((b.angulo * Math.PI) / 180)));
      pluma.classList.toggle('pluma--abierta', b.angulo > 70);
      distancia.textContent = x.distancia_cm == null ? 'Ultrasonido sin respuesta'
        : presente ? `Vehículo a ${Math.round(x.distancia_cm)} cm` : 'Nada delante del sensor';
      fotocelula.textContent = x.paso_libre ? 'Paso libre bajo el brazo' : 'Hay algo bajo el brazo';
    },
  };
}

// Últimos registros --------------------------------------------------------------------------------------

function ultimos() {
  const cuerpo = h('tbody');
  const hoy = h('p', { class: 'tenue' });
  const vacio = h('div', { class: 'vacio', hidden: true }, h('p', null, 'Todavía no ha entrado nadie. Cada vehículo quedará aquí con su foto y su hora.'));
  let clave = '';

  async function cargar() {
    const { filas, hoy: cuenta } = await pedir('GET', '/api/registros?limite=8');
    vacio.hidden = filas.length > 0;
    const autorizados = cuenta.AUTORIZADO || 0;
    const rechazados = cuenta.DENEGADO || 0;
    hoy.textContent = `Hoy: ${autorizados} ${autorizados === 1 ? 'autorizado' : 'autorizados'} y ${rechazados} ${rechazados === 1 ? 'rechazado' : 'rechazados'}`;
    cuerpo.replaceChildren(...filas.map((f) => h('tr', null,
      h('td', null, momento(f.momento)),
      h('td', null, f.legible ? placa(f.legible) : h('span', { class: 'tenue' }, 'Sin placa')),
      h('td', null, resultado(f.resultado)),
      h('td', { class: 'completa' }, f.motivo),
      h('td', null, f.foto && h('button', { class: 'boton', type: 'button', onclick: () => verFoto(f) }, 'Ver foto')))));
  }

  return {
    raiz: h('section', { class: 'hoja historia' },
      h('div', { class: 'hoja__titulo' }, h('h2', null, 'Últimos ingresos'), hoy),
      h('div', { class: 'tabla' }, h('table', { class: 'apilable' }, cuerpo)), vacio),
    actualizar({ visita, barrera: b }) {
      const nueva = JSON.stringify([visita?.id, visita?.resultado, b.estado]);
      if (nueva === clave) return;
      clave = nueva;
      cargar().catch(() => {});
    },
  };
}
