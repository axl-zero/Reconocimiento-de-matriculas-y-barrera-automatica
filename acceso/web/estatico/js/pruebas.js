import { alEnviar, boton, h, mensaje, pedir } from './comun.js';

const AVERIAS = [
  ['obstaculo', 'Algo queda bajo la barrera'],
  ['parada', 'Alguien pulsa la parada de emergencia'],
  ['camara', 'Se desconecta la cámara'],
  ['ultrasonido', 'Falla el ultrasonido'],
  ['fotocelula', 'Se suelta el cable de la fotocélula'],
  ['fotocelula_trabada', 'La fotocélula se queda marcando «libre»'],
  ['internet', 'Se cae internet'],
];

/** Controles del modo simulado: envían vehículos y provocan averías. */
export function bancoDePruebas() {
  const marcas = {};
  const fotos = h('select', { 'aria-label': 'Foto de prueba' }, h('option', { value: '' }, 'O envía una foto de prueba'));
  pedir('GET', '/api/simulador/fotos').then((lista) => {
    fotos.append(...lista.map((f) => h('option', { value: f }, f.replace(/\.\w+$/, '').replace(/[-_]/g, ' '))));
    fotos.hidden = !lista.length;
  }).catch(() => { fotos.hidden = true; });
  fotos.addEventListener('change', async () => {
    if (!fotos.value) return;
    try {
      await pedir('POST', '/api/simulador/llegar', { foto: fotos.value });
    } catch (error) {
      mensaje(error.message, true);
    }
    fotos.value = '';
  });

  const formulario = alEnviar(h('form', null,
    h('label', { class: 'campo' }, h('span', null, 'Placa del vehículo'),
      h('input', { name: 'placa', value: 'ABC123', maxlength: 8, autocomplete: 'off', spellcheck: 'false', required: true })),
    h('button', { type: 'submit', class: 'boton boton--principal' }, 'Enviar vehículo'),
    h('span', { 'data-error': '' })), (datos) => pedir('POST', '/api/simulador/llegar', datos));

  const cola = h('p', { class: 'tenue' });
  const raiz = h('section', { class: 'pruebas' },
    h('div', null, h('h2', null, 'Banco de pruebas'),
      h('p', { class: 'tenue' }, 'Los pines, los sensores y el carril son virtuales. El programa que decide es el mismo que usará la Raspberry Pi.')),
    formulario, fotos, cola,
    h('div', { class: 'grupo' },
      boton('Retirar el vehículo', () => pedir('POST', '/api/simulador/retirar')),
      boton('Pulsar el botón de abrir', () => pedir('POST', '/api/simulador/pulsador'))),
    h('fieldset', null, h('legend', null, 'Provocar una avería'),
      AVERIAS.map(([nombre, texto]) => {
        marcas[nombre] = h('input', { type: 'checkbox', onchange: async (e) => {
          try {
            await pedir('POST', '/api/simulador/probar', { nombre, activa: e.target.checked });
          } catch (error) {
            mensaje(error.message, true);
          }
        } });
        return h('label', { class: 'marca' }, marcas[nombre], texto);
      })));

  return {
    raiz,
    actualizar({ simulador }) {
      const { vehiculo, cola: fila, fallas, obstaculo, parada } = simulador;
      for (const [nombre, marca] of Object.entries(marcas)) {
        if (marca !== document.activeElement) marca.checked = { obstaculo, parada, ...fallas }[nombre];
      }
      cola.textContent = !vehiculo ? 'No hay vehículos en el carril.'
        : `${vehiculo.placa || 'Vehículo de la foto'} ${vehiculo.cruzando ? 'está cruzando' : `a ${vehiculo.delante_cm} cm del sensor`}`
          + (fila.length ? `. En fila: ${fila.map((p) => p || 'foto').join(', ')}.` : '.');
    },
  };
}
