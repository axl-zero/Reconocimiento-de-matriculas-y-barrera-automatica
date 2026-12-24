import { boton, h, mensaje, momento, pedir } from './comun.js';
import { bancoDePruebas } from './pruebas.js';

const COLORES = {
  naranja: '#e8792b', rojo: '#c62828', negro: '#15191b', 'marrón': '#7a4b2a', violeta: '#7b3fa0', amarillo: '#e0b000',
  verde: '#2e8b57', azul: '#2468b4', blanco: '#f6f6f3', gris: '#8a9297',
};
const PLANOS = [['1-bloques', 'Diagrama de bloques'], ['2-electrico', 'Plano eléctrico'], ['3-montaje', 'Plano de montaje'], ['4-hoja-y-red', 'Hoja de cálculo y red']];

const registros = (n) => (n === 1 ? '1 registro' : `${n} registros`);

export function conexiones(usuario) {
  const pines = {};
  const tablero = h('tbody');
  const detalle = h('tbody');
  const estados = h('ul', { class: 'estados' });
  const planos = h('section', { class: 'hoja' }, h('div', { class: 'hoja__titulo' }, h('h2', null, 'Planos')),
    h('ul', { class: 'estados' }, PLANOS.map(([archivo, nombre]) => h('li', null, nombre,
      h('a', { href: `/planos/${archivo}.svg`, target: '_blank', rel: 'noopener', 'aria-label': `Abrir ${nombre}` }, 'Abrir')))));
  const conector = h('div', { class: 'columna' }, h('section', { class: 'hoja' },
    h('div', { class: 'hoja__titulo' }, h('h2', null, 'Conector de la Raspberry Pi'),
      h('p', { class: 'tenue' }, 'Con los puertos USB hacia abajo. Un pin encendido está en alto.')),
    h('div', { class: 'conector' }, h('table', { 'aria-label': 'Pines del conector y cable de cada uno' }, tablero))));
  const lado = h('div', { class: 'columna' },
    h('section', { class: 'hoja' }, h('div', { class: 'hoja__titulo' }, h('h2', null, 'Estado de cada conexión')), estados), planos);
  let pruebas;
  let clave = '';

  pedir('GET', '/api/cableado').then(({ conector, cables }) => {
    const porPin = Object.fromEntries(cables.map((c) => [c.pin, c]));
    const lateral = (n, clase) => {
      const c = porPin[n];
      return h('td', { class: clase }, h('div', { class: `hilo ${c ? '' : 'hilo--libre'}`, '--cable': c && COLORES[c.color] },
        c ? h('span', { title: `Cable ${c.color}. ${c.detalle}` }, h('strong', null, c.numero), ` ${c.componente}, ${c.terminal}`) : h('span', null, conector[n]),
        c && h('span', { class: 'tenue funcion' }, conector[n])));
    };
    const pin = (n) => h('td', { class: 'pin' }, pines[n] = h('b', { title: conector[n] }, String(n)));
    tablero.replaceChildren(...Array.from({ length: 20 }, (_, i) => h('tr', null,
      lateral(2 * i + 1, 'lado-a'), pin(2 * i + 1), pin(2 * i + 2), lateral(2 * i + 2, 'lado-b'))));
    const enOrden = [...cables].sort((a, b) => a.numero.slice(1) - b.numero.slice(1));
    detalle.replaceChildren(...enOrden.map((c) => h('tr', null,
      h('td', null, h('strong', null, c.numero)),
      h('td', null, h('span', { class: 'muestra', '--cable': COLORES[c.color] }), c.color[0].toUpperCase() + c.color.slice(1)),
      h('td', { class: 'cifra' }, `${c.pin} (${c.funcion})`),
      h('td', null, `${c.componente}, ${c.terminal}`),
      h('td', { class: 'completa' }, c.detalle))));
  }).catch((e) => mensaje(e.message, true));

  function linea(nombre, bien, texto, extra) {
    const [estado, tono] = bien === null ? ['Sin configurar', 'espera'] : bien ? ['Funciona', 'pasa'] : ['Revisar', 'pare'];
    return h('li', null, h('strong', null, nombre), h('span', { class: `resultado resultado--${tono}` }, estado), h('p', null, texto), extra);
  }

  return {
    raiz: h('div', { class: 'pagina conexiones' },
      h('h1', { class: 'conexiones__ancho' }, 'Conexiones'),
      conector,
      lado,
      h('section', { class: 'hoja conexiones__ancho' },
        h('div', { class: 'hoja__titulo' }, h('h2', null, 'Cable por cable')),
        h('div', { class: 'tabla' }, h('table', { class: 'apilable' },
          h('thead', null, h('tr', null, ['Cable', 'Color', 'Pin', 'Va a', 'Para qué'].map((t) => h('th', { scope: 'col' }, t)))), detalle)))),
    actualizar(e) {
      for (const [n, nivel] of Object.entries(e.pines)) pines[n]?.classList.toggle('alto', nivel > 0);
      if (e.simulador && !pruebas) {
        pruebas = bancoDePruebas();
        lado.prepend(pruebas.raiz);
        conector.append(planos);
      }
      pruebas?.actualizar(e);
      const hj = e.hoja;
      const nueva = JSON.stringify([e.camara.funciona, e.camara.error, Math.round(e.camara.fps), e.lector.listo, e.lector.error, Math.round(e.lector.ms / 10), e.sensores.distancia_cm == null,
        Math.round((e.sensores.distancia_cm || 0) / 5), e.sensores.paso_libre, e.sensores.emergencia, hj]);
      if (nueva === clave) return;
      clave = nueva;
      const x = e.sensores;
      estados.replaceChildren(
        linea('Cámara', e.camara.funciona, e.camara.funciona ? `${Math.round(e.camara.fps)} imágenes por segundo.` : e.camara.error),
        linea('Lector de placas', e.lector.listo, e.lector.listo ? `Última lectura en ${e.lector.ms} ms, sin internet.` : e.lector.error || 'Cargando los modelos.'),
        linea('Ultrasonido', x.distancia_cm != null, x.distancia_cm != null ? `Mide ${Math.round(x.distancia_cm)} cm. Un vehículo cuenta a menos de ${x.presencia_cm} cm.` : 'No llega el eco. Revisa los cables C6 y C7.'),
        linea('Fotocélula', x.paso_libre || Boolean(e.visita), x.paso_libre ? 'Paso libre.' : 'Ve un obstáculo, o su cable C8 está suelto.'),
        linea('Parada de emergencia', !x.emergencia, x.emergencia ? 'Pulsada, o con el cable C5 suelto.' : 'Lista para usarse.'),
        linea('Hoja de cálculo', hj ? hj.conectada : null,
          !hj ? 'Funciona solo con la lista de este equipo.'
            : hj.conectada ? [hj.simulada ? 'Hoja simulada en este equipo. ' : '', 'Última sincronización: ', momento(hj.ultima), hj.sin_enviar ? `, con ${registros(hj.sin_enviar)} por enviar.` : ', con todo enviado.', hj.avisos.length ? ` ${hj.avisos.join(' ')}` : '']
              : `${hj.error} ${hj.sin_enviar ? `Al volver la conexión se enviarán ${registros(hj.sin_enviar)}.` : ''}`,
          hj && usuario.rol === 'administrador' && h('div', null, boton('Sincronizar ahora', () => pedir('POST', '/api/hoja/sincronizar')))));
    },
    cerrar() {},
  };
}
