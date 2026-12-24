# Conectar la hoja de cálculo

La hoja es opcional. El sistema decide con su propia base de datos, y la hoja sirve para dos cosas: que otras personas editen la lista de placas sin entrar al panel, y tener una copia de los registros en la nube.

Si ya tenías la hoja de la primera versión, sirve la misma: se conservan sus columnas `placa`, `fecha` y `estado`, y se agregan las nuevas a la derecha.

## Preparar Google

1. Entra en [console.cloud.google.com](https://console.cloud.google.com/) y crea un proyecto.
2. En **APIs y servicios > Biblioteca**, busca **Google Sheets API** y actívala.
3. En **IAM y administración > Cuentas de servicio**, crea una. No le asignes ningún rol: no lo necesita.
4. Abre la cuenta, pestaña **Claves**, **Agregar clave > Crear clave nueva > JSON**. Se descarga un archivo.
5. Abre tu hoja, pulsa **Compartir** y agrega el correo de la cuenta de servicio como **Editor**. Termina en `iam.gserviceaccount.com`.

Ese archivo JSON es una contraseña. No lo subas a GitHub ni lo envíes por correo. Si se filtra, bórralo en la pestaña Claves y crea otro.

## Conectar el sistema

En un computador, guarda el archivo como `credenciales-google.json` en la carpeta del proyecto. En la Raspberry Pi, cópialo así:

```bash
sudo install -m 640 -g acceso credenciales-google.json /etc/acceso-vehicular/
```

En la configuración, indica el ID de la hoja: lo que aparece entre `/d/` y `/edit` en su dirección.

```toml
[hoja]
activa = true
id = "1AbC…"
```

```bash
acceso preparar       # crea las pestañas y columnas que falten; no borra nada
acceso diagnostico    # confirma la conexión y cuenta las placas
```

En un computador se usa `python -m acceso` en lugar de `acceso`.

## Pestaña `placas_autorizadas`

La escribe una persona. Solo `placa` es obligatoria, y las columnas pueden ir en cualquier orden.

| Columna | Ejemplo | Si la dejas vacía |
|---|---|---|
| `placa` | `ABC123`, `abc 123` o `ABC-123` | La fila se ignora |
| `titular` | Apartamento 402 | |
| `tipo` | Residente | |
| `desde`, `hasta` | 31/12/2026 | Sin límite de fechas |
| `dias` | `01234`: de 0, lunes, a 6, domingo | Todos los días |
| `hora_inicio`, `hora_fin` | 18:00 y 06:00: puede cruzar la medianoche | Todo el día |
| `bloqueada` | sí | No está bloqueada |

## Pestaña `registros`

La escribe el sistema: `fecha`, `placa`, `estado`, `motivo`, `metodo`, `confianza`, `operador` e `id`. No borres la columna `id`: evita filas repetidas cuando se corta internet a mitad de un envío.

## Cómo se sincroniza

- Cada 60 segundos envía los registros pendientes y vuelve a leer la lista. Un administrador también puede pulsar «Sincronizar ahora» en **Conexiones**.
- Sin internet, todo sigue funcionando. Los registros se guardan y se envían al volver.
- Si alguien borra el encabezado o vacía la pestaña, se conserva la última lista buena y el panel lo avisa.
- Google permite 60 consultas por minuto y usuario. Si pide bajar el ritmo, el sistema espera cada vez más, hasta 15 minutos.
- Las fotos nunca se envían.

## Mensajes y qué hacer

| Mensaje | Solución |
|---|---|
| «Falta el archivo de la cuenta de servicio» | El nombre o la carpeta del JSON no coinciden con `hoja.credenciales` |
| «La hoja no está compartida con …» | Compártela con ese correo, como editor |
| «No existe ninguna hoja con ese ID» | Copia de nuevo el ID desde la dirección |
| «La API de Google Sheets está desactivada» | Paso 2 |
| «La clave … fue borrada o desactivada» | Crea otra en el paso 4 |
| «El reloj del equipo está desajustado» | `sudo timedatectl set-ntp true` |
