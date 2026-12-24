# Control de acceso vehicular por matrícula

Lee la placa de cada vehículo, la compara con una lista y mueve una barrera. Está hecho para una Raspberry Pi, no depende de internet y trae un simulador para usarlo en cualquier computador.

![Panel de la portería con un vehículo autorizado](evidencias/porteria.png)

## Pruébalo en tu computador

Necesitas Python 3.11 o más reciente. La primera vez descarga los modelos de lectura.

```bash
git clone https://github.com/axl-zero/Reconocimiento-de-matriculas-y-barrera-automatica.git
cd Reconocimiento-de-matriculas-y-barrera-automatica
python -m venv .venv
.venv\Scripts\activate            # en Linux o macOS: source .venv/bin/activate
pip install -e .
python -m acceso iniciar
```

Abre <http://localhost:8080> y crea tu usuario. En el **Banco de pruebas** puedes hacer llegar vehículos, enviar fotos y provocar averías: cortar el cable de un sensor, quitar internet o pulsar la parada.

Para usar tu cámara web, copia `configuracion.ejemplo.toml` como `configuracion.toml` y pon `fuente = "usb:0"`. Muéstrale la foto de una placa.

## Cómo decide

1. El ultrasonido o la cámara detectan un vehículo.
2. El lector localiza la placa y la lee. Exige tres lecturas iguales y seguras.
3. Si está en la lista, vigente y en su horario, la barrera abre. Si no, decide la portería con la foto delante.
4. La barrera baja cuando la fotocélula confirma que no hay nada debajo, después de comprobar que la propia fotocélula funciona.

Una lectura dudosa nunca abre sola, y un cable suelto cuenta como obstáculo.

## Móntalo de verdad

| Documento | Para qué |
|---|---|
| [Planos y manual en PDF](docs/plano/planos-y-manual.pdf) | Las cuatro láminas y el manual, listos para imprimir |
| [Manual de montaje](docs/MANUAL-DE-MONTAJE.md) | Materiales, cable por cable, pruebas de cada pieza y solución de fallos |
| [Conectar Google Sheets](docs/GOOGLE-SHEETS.md) | Cuenta de servicio, columnas y mensajes de error |
| [Uso y mantenimiento](docs/OPERACION.md) | Portería, copias de seguridad, red y datos personales |
| [Investigación](docs/INVESTIGACION.md) | Tecnologías comparadas, mediciones, fuentes y límites |

[![Plano eléctrico](docs/plano/2-electrico.svg)](docs/plano/2-electrico.svg)

## Qué está comprobado y qué no

- **Lector:** 4 de 4 fotos reales y 18 de 20 placas dibujadas en condiciones difíciles. Ninguna placa mal leída podría haber abierto. Solo hay cuatro fotos reales, así que no es un porcentaje de acierto en la calle.
- **Sistema:** más de 110 pruebas automáticas del programa, los sensores simulados, la hoja y el panel, en Windows y en Linux ARM de 64 bits.
- **Instalación:** se ejecuta completa en cada cambio, incluido el reinicio automático si el programa se congela.
- **Falta** probarlo en una Raspberry Pi física, con sus sensores y su servo. El [manual](docs/MANUAL-DE-MONTAJE.md#8-lista-de-aceptación) tiene la lista para hacerlo.

La maqueta usa un servo. Para una barrera real, el sistema acciona un relé y las protecciones son las de una barrera comercial.

## Comandos

| Comando | Qué hace |
|---|---|
| `python -m acceso iniciar` | Arranca el sistema y el panel |
| `python -m acceso diagnostico` | Revisa cámara, lector, hoja, red y equipo |
| `python -m acceso probar [componente]` | Prueba guiada de cada pieza del montaje |
| `python -m acceso evaluar` | Mide el lector con las fotos etiquetadas |
| `python -m acceso plano` | Vuelve a dibujar los planos a partir del cableado |
| `python -m acceso respaldo` | Copia la base de datos |
| `python -m acceso usuario crear ana` | Crea un usuario del panel |

## Carpetas

| Carpeta | Contenido |
|---|---|
| `acceso/dominio` | Reglas: placas, acuerdo entre lecturas, decisión y barrera. Sin dependencias de hardware |
| `acceso/hardware` | Cableado, sensores, servo y Raspberry Pi simulada |
| `acceso/vision` | Cámara, lector y evaluación |
| `acceso/datos` | Base de datos, hoja de cálculo y sincronización |
| `acceso/web` | Panel y su seguridad |
| `acceso/planos` | Generador de los planos |
| `datos_prueba` | Fotos etiquetadas para medir el lector |
| `instalacion` | Instalador y servicios para la Raspberry Pi |
| `evidencias` | Capturas del sistema funcionando |
| `tests` | Pruebas automáticas |

## Desarrollo

```bash
pip install -e .[desarrollo,planos]
pytest -n 4 --dist worksteal
ruff check . && ruff format --check .
```

El lector es [fast-alpr](https://github.com/ankandrew/fast-alpr) (MIT). La letra del panel es [Barlow](https://github.com/jpt/barlow), con licencia SIL Open Font.
