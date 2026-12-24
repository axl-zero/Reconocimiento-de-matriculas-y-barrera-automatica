# Investigación y decisiones

Qué se comparó, qué se midió y por qué el sistema quedó como está. Lo medido en este proyecto se distingue de lo que dicen las fuentes, y al final está lo que falta por comprobar.

## 1. Punto de partida

La primera versión leía con Tesseract o EasyOCR, tomaba la lista de Google Sheets y simulaba la barrera con mensajes en pantalla. Tenía ideas buenas, y se conservaron: exigir varias lecturas iguales, dejar en espera a los vehículos desconocidos hasta que decida un supervisor, y no registrar dos veces la misma placa.

Al revisarla aparecieron estos límites:

| Límite | Consecuencia | Ahora |
|---|---|---|
| Configurada con Tesseract, no leyó ninguna de las 6 imágenes que traía el proyecto | No servía con fotos reales | Un detector de placas y un lector entrenado con placas: 5 de 5 fotos correctas |
| La lista se guardaba en memoria, copiada de internet | Tras reiniciar sin conexión no entraba nadie, y los registros de ese rato no llegaban a la hoja | Base de datos local. Los registros pendientes se envían al volver la conexión |
| Con Tesseract no se medía la confianza de cada lectura | Un error repetido valía como lectura buena | Confianza mínima, tamaño mínimo y reglas para lecturas dudosas |
| La barrera se cerraba por tiempo, a los 5 segundos | Con un motor habría bajado sobre un vehículo lento | Fotocélula con prueba previa, vuelta a subir y parada de emergencia |
| La interfaz era una ventana de video con teclas | Solo se usaba en ese equipo, y sin saber quién decidió | Panel web con usuarios, para celular y computador |

## 2. Lector de placas

| Opción | Licencia | Sin internet | Valoración |
|---|---|:---:|---|
| **fast-alpr** 0.4 (YOLOv9 + CCT) | MIT | Sí | **Elegida.** Detecta la placa y lee el recorte, con modelos ya entrenados y paquetes para ARM de 64 bits |
| Tesseract | Apache 2.0 | Sí | Pensado para documentos: 0 de 6 con la configuración anterior |
| EasyOCR 1.7.2 | Apache 2.0 | Sí | Sin versiones nuevas desde 2024, y depende de PyTorch |
| PaddleOCR 3.8 | Apache 2.0 | Sí | Lector general y completo, más pesado de instalar. No se probó |
| Ultralytics YOLO + OCR propio | AGPL-3.0 | Sí | La AGPL obliga a publicar el código de lo que se construya encima, salvo que se pague su licencia comercial. Además habría que entrenar el lector |
| Servicios en la nube o Gemini | Comercial | No | Descartados como base: sin internet no habría acceso, y las fotos saldrían del equipo |

Fuentes: [fast-alpr](https://pypi.org/project/fast-alpr/), [EasyOCR](https://pypi.org/project/easyocr/), [PaddleOCR](https://pypi.org/project/paddleocr/), [Ultralytics](https://pypi.org/project/ultralytics/).

### Resultados medidos

28 imágenes. Los aciertos fueron los mismos en Windows y en Linux ARM de 64 bits. Se repite con `python -m acceso evaluar`.

| Grupo | Aciertos | Errores que podrían abrir |
|---|---:|---:|
| Fotos reales | 4 de 4 | 0 |
| Distancia, hasta 4,5 m delante de la barrera | 6 de 6 | 0 |
| Noche y contraluz | 4 de 4 | 0 |
| Desenfoque por movimiento | 1 de 3 | 0 |
| Placa inclinada | 3 de 3 | 0 |
| Lluvia | 2 de 2 | 0 |
| Motocicletas | 2 de 2 | 0 |
| Casos que no deben abrir | 3 de 4 | 1 |

Los dos fallos por movimiento tuvieron confianza de 0,53 a 0,70, por debajo del mínimo de 0,80: esos vehículos pasan a la portería.

El caso restante es un letrero amarillo con la palabra «SALIDA» dibujado como una placa: el lector ve `SAL10A` con total seguridad. No abre, porque esa placa no está en la lista, pero muestra un límite del sistema: **una placa falsa bien impresa se lee como una verdadera**. Reconocer la placa no prueba quién conduce.

Solo 4 de las 28 fotos son reales. Las demás están dibujadas y no tienen barro, golpes ni reflejos, así que estas cifras no predicen el acierto en la calle.

### Velocidad y memoria

Medido el 24 de diciembre de 2026 con el sistema instalado y funcionando en modo simulado:

| | Windows, Ryzen 5 6600H | Linux ARM de 64 bits, servidor de GitHub |
|---|---:|---:|
| Una lectura | 25 a 45 ms | 46 a 49 ms |
| Memoria máxima de todo el sistema | 516 MB | 223 MB |
| Desde que se envía el vehículo hasta que la barrera queda abierta | | 3,5 s |

El tiempo de apertura incluye que el vehículo simulado se acerque y que el brazo suba. Con 223 MB cabe en una Raspberry Pi de 1 GB. La lectura será más lenta en una Raspberry Pi, porque su procesador es más modesto que el del servidor.

### Tamaño mínimo de la placa

Diez placas, reducidas hasta cada ancho:

| Ancho en la imagen | Correctas | Dudosas | Mal leídas con confianza alta |
|---:|---:|---:|---:|
| 40 px | 9 | 0 | **1** |
| 50 px | 8 | 1 | **1** |
| 60 px | 9 | 1 | 0 |
| 70 px o más | 10 | 0 | 0 |

Los errores con confianza alta son los peligrosos. Por eso el sistema descarta las placas de menos de 70 píxeles, y el manual recomienda 90.

## 3. Raspberry Pi y pines

- **Biblioteca.** gpiozero sobre lgpio. La documentación de gpiozero indica que lgpio es la única opción que funciona en la Raspberry Pi 5, y que incluye pines simulados: así el mismo programa corre en un computador ([gpiozero, pines](https://gpiozero.readthedocs.io/en/stable/api_pins.html)).
- **Voltaje.** Los GPIO trabajan a 3,3 V y no toleran 5 V; como máximo 16 mA por pin y 50 mA en total ([documentación de Raspberry Pi](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html)). De ahí el divisor del ECHO y los transistores del zumbador y del emisor.
- **Divisor del HC-SR04.** gpiozero propone 330 Ω y 470 Ω. Aquí se usan 1 kΩ y 2 kΩ: 5 V × 2/3 = 3,33 V, con menos consumo ([gpiozero, DistanceSensor](https://gpiozero.readthedocs.io/en/stable/api_input.html#distancesensor-hc-sr04)).
- **Servo.** En el GPIO12, uno de los cuatro con PWM por hardware. Hoy lgpio genera la señal por programa, con algo de temblor posible: por eso se corta cuando el brazo está quieto. El SG90 da 1,8 kg·cm a 4,8 V y pide entre 0,5 y 2 A ([Tower Pro](https://towerpro.com.tw/product/sg90-7/)). Para el MG996R, la cifra más repetida es 9,4 kg·cm a 4,8 V, pero hay copias de calidad muy distinta ([hoja de datos](https://people.ece.cornell.edu/land/courses/ece4760/FinalProjects/f2017/kmv48_rp625/kmv48_rp625/kmv48_rp625/MG996RTowerPro.pdf)).
- **Arranque.** Las salidas usan solo GPIO 9 a 27, que encienden con resistencia a tierra; los GPIO 0 a 8 encienden en alto y podrían activar algo ([resumen de la hoja de datos del BCM2835](https://quorten.github.io/quorten-blog1/blog/2020/10/26/rpi-gpio-boot-errata)).
- **Sistema.** Raspberry Pi OS se basa hoy en Debian Trixie ([documentación](https://www.raspberrypi.com/documentation/computers/os.html)). lgpio y picamera2 se instalan desde el sistema, porque dependen de su versión de Python.

## 4. Seguridad de la barrera

Una barrera es una máquina que puede golpear a alguien. Se revisaron estas referencias para tomar sus principios, sin pretender certificar el montaje:

- **EN 12453** trata la seguridad en el uso de puertas motorizadas e incluye las barreras ([ficha de la norma](https://www.evs.ee/en/evs-en-12453-2017-a1-2021-consolidated)).
- **UL 325** pide dos protecciones independientes contra atrapamiento ([ejemplo en un manual de Nice](https://www.manualslib.com/manual/3289705/Nice-1551.html?page=12)).
- **HSE**, la autoridad británica, advierte que las fotocélulas no suelen ser dispositivos de alta integridad por sí solas ([HSE](https://www.hse.gov.uk/work-equipment-machinery/powered-gates/safety.htm)).
- Las centrales comerciales hacen un **fototest**: comprueban la fotocélula y, si falla, no hay movimiento ([manual de la Nice Mindy A100F](https://manualslib.es/manual/281602/Nice-Mindy-A100F.html?page=7)).

Qué se tomó de ahí:

| Principio | Cómo se aplica |
|---|---|
| Un fallo debe dejar la máquina en estado seguro | Un cable cortado se lee como obstáculo, y la parada usa un contacto normalmente cerrado |
| No confiar en un sensor sin comprobarlo | Antes de cada bajada se apaga el emisor 0,15 s como máximo: si el receptor no lo nota, la barrera no baja |
| Vigilar justo donde está el peligro | El haz va en el mismo plano en que baja el brazo, sin franjas ciegas delante ni detrás |
| La parada no depende del programa | Su segundo contacto corta la corriente del servo |
| Tras una parada, nada se mueve solo | Hay que rearmar, y el primer movimiento es hacia arriba |
| Dar tiempo a reaccionar | El brazo baja en 1,2 s y los sensores se leen 20 veces por segundo |

La fotocélula de esta maqueta tiene salida de colector abierto ([Adafruit](https://learn.adafruit.com/ir-breakbeam-sensors.md)). Eso trae una trampa: si la resistencia R8 se pone del lado de la Raspberry Pi, un cable cortado se lee como «paso libre». Por eso va junto al receptor, y por eso existe la prueba del emisor, que además descubre una salida trabada.

**Para una barrera real**, este sistema solo decide y pide abrir. Las protecciones mecánicas deben ser las de una barrera comercial instalada por alguien competente.

## 5. Datos

- **SQLite en el equipo** guarda placas, registros y usuarios. No necesita servidor y resiste cortes de luz.
- **Google Sheets** queda como copia y como forma cómoda de editar. Su límite es de 300 consultas por minuto por proyecto y 60 por usuario, y ante un exceso hay que esperar cada vez más ([cuotas](https://developers.google.com/workspace/sheets/api/limits)).
- **Formatos de placa.** Automóvil `ABC123`, motocicleta `ABC12D`, motocarro `123ABC`, remolque `R12345`, diplomático `CD1234` ([resumen](https://es.wikipedia.org/wiki/Matr%C3%ADculas_automovil%C3%ADsticas_de_Colombia)). `ABC12` y `T1234` pueden ser una lectura incompleta de otra placa: nunca abren sin una persona.

## 6. Datos personales

La [Ley 1581 de 2012](https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=49981) protege los datos que identifican a una persona. Según [un análisis para propiedad horizontal](https://www.gerencie.com/camaras-biometria-y-datos-personales-en-la-propiedad-horizontal.html), la SIC considera dato personal la placa de un vehículo; el artículo cita sus conceptos 23-281341 y 23-133938, que no se consultaron directamente. Sobre cámaras en conjuntos residenciales hay además un [concepto de enero de 2026](https://camacol.co/sites/default/files/descargables/SuperIndustria-Concepto-2026-N0584456_20260116.pdf).

Por eso las fotos no salen del equipo, se borran por plazo, y verlas exige un usuario. Esto no es asesoría legal.

## 7. Qué falta por comprobar

1. **En una Raspberry Pi física.** Las pruebas automáticas instalan y ejecutan el sistema en un Linux ARM de 64 bits, la misma arquitectura, pero con otro procesador. No hay medidas de velocidad ni de temperatura en una Raspberry Pi. Como referencia externa, Ultralytics publica 7,8 imágenes por segundo para un modelo parecido en una Raspberry Pi 5 ([guía](https://docs.ultralytics.com/guides/raspberry-pi)); aquí bastan tres lecturas en 2,5 segundos.
2. **Con sensores y servo reales.** El simulador reproduce los tiempos del ultrasonido, el servo y la fotocélula, no el ruido eléctrico.
3. **Con más fotos propias**, sobre todo de noche y con lluvia. Con 100 fotos del sitio se podría dar un porcentaje de acierto fiable.

## 8. Por dónde seguir

- Iluminación infrarroja y cámara sin filtro IR para la noche.
- Dos cámaras, entrada y salida, para saber qué vehículos están dentro.
- Segundo factor en sitios sensibles: tarjeta o control remoto además de la placa.
