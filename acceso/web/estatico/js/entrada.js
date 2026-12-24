import { alEnviar, campo, h, pedir, placa } from './comun.js';

/** Pantalla de entrada, o de creación del primer administrador si el sistema es nuevo. */
export function entrada(sesion, alEntrar) {
  const nueva = sesion.configurar;
  const formulario = alEnviar(h('form', null,
    campo('Usuario', h('input', { name: 'usuario', autocomplete: 'username', required: true, autofocus: true, maxlength: 40 })),
    campo('Contraseña', h('input', { name: 'clave', type: 'password', required: true, autocomplete: nueva ? 'new-password' : 'current-password', minlength: nueva ? 10 : 1 }),
      nueva && 'Diez caracteres o más. Una frase corta funciona bien.'),
    nueva && !sesion.local && campo('Código del equipo', h('input', { name: 'codigo', required: true, autocomplete: 'off' }),
      'Aparece en la consola del equipo donde corre el programa.'),
    h('span', { 'data-error': '' }),
    h('button', { type: 'submit', class: 'boton boton--principal' }, nueva ? 'Crear administrador' : 'Entrar')),
  async (datos) => alEntrar(await pedir('POST', nueva ? '/api/configurar' : '/api/sesion', datos)));

  return h('main', { class: 'entrada', id: 'contenido' },
    placa('ABC·123', 'placa--grande'),
    h('div', null,
      h('h1', null, nueva ? 'Crea el administrador' : sesion.nombre),
      h('p', { class: 'tenue' }, nueva
        ? 'Este sistema es nuevo. La primera cuenta podrá autorizar placas y agregar a las demás personas.'
        : 'Entra para ver la cámara y manejar la barrera.')),
    formulario);
}
