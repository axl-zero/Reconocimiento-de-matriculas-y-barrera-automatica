# Manual de montaje

Guía para armar el sistema desde cero: comprar, cablear, probar cada pieza y ponerlo en marcha. Los planos están en [plano/planos-y-manual.pdf](plano/planos-y-manual.pdf), en tamaño A3 y listos para imprimir.

Puedes hacer los pasos 1 y 7 sin tener todavía los componentes: el sistema arranca con una Raspberry Pi simulada.

> Este montaje mueve una maqueta. Para una barrera de verdad, el relé solo le pide abrir a una central comercial, que ya trae su motor y sus protecciones. No conectes un motor de 110 V a este circuito.

## 1. Qué necesitas

| Cantidad | Componente | Referencia | Alimentación |
|---:|---|---|---|
| 1 | Raspberry Pi 4 (1 GB o más) o Raspberry Pi 5, de 64 bits | | 5 V, 3 A por USB-C. La Pi 5 pide 5 A |
| 1 | Tarjeta microSD de 32 GB, clase A1 o mejor | De alta resistencia si va a grabar a diario | |
| 1 | Cámara USB de 720p, o Camera Module 3 | La segunda enfoca desde 10 cm: ideal para la maqueta | |
| 1 | Sensor de distancia | HC-SR04 | 5 V |
| 1 par | Fotocélula infrarroja, emisor y receptor separados, salida de colector abierto | Adafruit 2168 o equivalente. Alcance de 50 cm | Emisor a 5 V, receptor a 3,3 V |
| 1 | Servo para la maqueta | SG90. Con un brazo de más de 30 cm, MG996R | 5 V, de su propia fuente |
| 1 | Fuente para el servo | 5 V y 3 A | |
| 1 | Módulo de relé de un canal, con entrada de 3,3 V y disparo en alto | Solo si conectas una barrera comercial | 5 V |
| 1 | Parada de emergencia tipo seta, con enclavamiento y **dos contactos NC** | | |
| 1 | Pulsador normalmente abierto (NA) | | |
| 2 | LED de 5 mm, uno rojo y uno verde | Verde común, de 2,1 V. Los de alto brillo piden 3 V y casi no encienden | |
| 1 | Zumbador **activo** | | 5 V |
| 2 | Transistor NPN (Q1, Q2) | 2N2222 | |
| 1 | Diodo (D1) | 1N4148 | |
| 5 | Resistencia de 1 kΩ (R1, R3, R4, R5, R9) | 1/4 W | |
| 1 | Resistencia de 2 kΩ (R2) | 1/4 W | |
| 1 | Resistencia de 10 kΩ (R8) | 1/4 W | |
| 2 | Resistencia de 330 Ω (R6, R7) | 1/4 W | |
| 1 | Condensador electrolítico | 470 µF, 16 V | |
| 1 | Protoboard de 830 puntos y cables Dupont | | |

Precios de referencia en Colombia, abril de 2026: SG90, $9.700; MG996R, $30.000; HC-SR04, $7.300; cámara de 5 MP, $33.000.

Herramientas: multímetro, destornillador pequeño, pistola de silicona y cinta aislante.

## 2. Reglas antes de conectar

1. Arma y corrige siempre con **las dos fuentes desconectadas**.
2. Los pines de la Raspberry Pi soportan **3,3 V**. Un cable de 5 V en un GPIO daña la placa.
3. El servo **nunca** se alimenta del pin de 5 V de la Raspberry Pi. Al arrancar pide más corriente de la que ese pin puede dar, y el equipo se reinicia.
4. Las tierras van unidas: Raspberry Pi, protoboard y fuente del servo. Sin tierra común, el servo tiembla o no obedece.
5. Un LED, un zumbador o un relé no se conectan directos a un GPIO sin su resistencia o su transistor.

## 3. Los cables, uno por uno

Pon la Raspberry Pi con los puertos USB hacia abajo. El pin 1 queda arriba a la izquierda: los impares a la izquierda y los pares a la derecha, igual que en la lámina 2.

<!-- cables:inicio -->
| Cable | Pin | Función | Color | Va a | Detalle |
|---|---:|---|---|---|---|
| C1 | 1 | 3V3 | naranja | Protoboard: Riel 3V3 | Alimenta el receptor de la fotocélula y el contacto de la parada. |
| C2 | 2 | 5V | rojo | Protoboard: Riel 5V | Alimenta el ultrasonido, el emisor de la fotocélula, el relé y el zumbador. Nunca el servo. |
| C3 | 6 | GND | negro | Protoboard: Riel GND | Tierra común con la fuente del servo. |
| C4 | 11 | GPIO17 | marrón | Relé: IN | Pulso para una barrera comercial. Módulo compatible con 3,3 V y disparo en alto. |
| C5 | 13 | GPIO27 | violeta | Parada de emergencia: NC | Contacto normalmente cerrado hacia 3V3, con R4 de 1 kΩ. Cable cortado equivale a parada. |
| C6 | 16 | GPIO23 | amarillo | Ultrasonido HC-SR04: TRIG | Pulso de 10 µs que inicia cada medida. |
| C7 | 18 | GPIO24 | verde | Ultrasonido HC-SR04: ECHO | A través del divisor R1 de 1 kΩ y R2 de 2 kΩ: baja de 5 V a 3,3 V. |
| C8 | 22 | GPIO25 | azul | Fotocélula: OUT | En alto con el paso libre. R8 de 10 kΩ a 3V3, junto al receptor: con el cable cortado se lee en bajo. |
| C9 | 32 | GPIO12 | blanco | Servo: Señal | PWM de 50 Hz. El servo se alimenta de su propia fuente. |
| C10 | 36 | GPIO16 | gris | Zumbador: Base Q1 | Con R5 de 1 kΩ a la base del transistor 2N2222. |
| C11 | 37 | GPIO26 | amarillo | Pulsador abrir: NA | Contacto normalmente abierto hacia GND, con R3 de 1 kΩ. |
| C12 | 38 | GPIO20 | verde | Semáforo verde: Ánodo | Con R6 de 330 Ω en serie. |
| C13 | 40 | GPIO21 | marrón | Semáforo rojo: Ánodo | Con R7 de 330 Ω en serie. |
| C14 | 39 | GND | negro | Protoboard: Riel GND | Segunda tierra, junto al semáforo. |
| C15 | 15 | GPIO22 | gris | Emisor de la fotocélula: Base Q2 | Con R9 de 1 kΩ. Se apaga un instante antes de cada bajada para comprobar que el receptor lo nota. |
<!-- cables:fin -->

Esta tabla la escribe el propio programa. Si cambias un pin, hazlo en `acceso/hardware/pines.py` y ejecuta `python -m acceso plano`: se actualizan el programa, los planos, esta tabla y el panel.

## 4. Montar y probar por partes

No conectes todo de una vez. Haz cada bloque, enciende, ejecuta su prueba y sigue solo si pasa.

En la Raspberry Pi, detén el servicio mientras pruebas, porque dos programas no pueden usar los mismos pines:

```bash
sudo systemctl stop acceso-vehicular
acceso probar semaforo
```

### 4.1 Alimentación

1. C1 del pin 1 al riel de 3,3 V. C2 del pin 2 al riel de 5 V. C3 y C14 al riel de tierra.
2. Usa rieles distintos para 3,3 V y 5 V, y márcalos con cinta de color.
3. Con la Raspberry Pi encendida, mide con el multímetro: 3,3 V en un riel y 5 V en el otro.

### 4.2 Semáforo: `probar semaforo`

1. C12 a R6, R6 a la patilla larga del LED verde, patilla corta a tierra.
2. C13 a R7, R7 a la patilla larga del LED rojo, patilla corta a tierra.

### 4.3 Zumbador: `probar zumbador`

1. C10 a R5, y R5 a la base de Q1.
2. Emisor de Q1 a tierra. Colector al negativo del zumbador.
3. Positivo del zumbador a 5 V.
4. D1 en paralelo con el zumbador, con la franja hacia los 5 V.

El orden de las patas del 2N2222 cambia entre fabricantes: compruébalo en la hoja de datos del tuyo.

### 4.4 Ultrasonido: `probar ultrasonido`

1. VCC a 5 V, GND a tierra, TRIG a C6.
2. ECHO entrega 5 V. Va a R1; del otro extremo de R1 salen C7 y R2, y R2 termina en tierra.
3. **Antes de conectar C7**, mide ese punto con el sensor encendido: nunca debe pasar de 3,3 V.

### 4.5 Fotocélula: `probar fotocelula`

El receptor va en el pedestal y el emisor al otro lado del carril, los dos a 25 mm del suelo y **justo debajo del brazo**. Con el haz más adelante o más atrás queda una franja sin vigilar, y el brazo podría bajar sobre un vehículo detenido ahí.

1. Receptor: V+ a 3,3 V, GND a tierra, OUT a C8.
2. R8 entre OUT y V+, **pegada al receptor** y no en la protoboard. Así, un cable C8 cortado se lee como obstáculo.
3. Emisor: V+ a 5 V, y su GND al colector de Q2.
4. C15 a R9, R9 a la base de Q2, y el emisor de Q2 a tierra.

La prueba pide tapar el haz y además apaga el emisor un instante. El sistema repite esa comprobación antes de cada bajada: si el receptor no nota que el haz se apagó, la barrera se queda arriba.

### 4.6 Parada y pulsador: `probar parada pulsador`

1. Primer contacto NC de la parada: un lado a 3,3 V, el otro a R4, y R4 a C5.
2. Segundo contacto NC: en serie con el positivo de la fuente del servo. Al pulsar, el servo queda sin corriente aunque el programa falle.
3. Pulsador: un lado a tierra, el otro a R3, y R3 a C11.

### 4.7 Servo: `probar servo`

1. Naranja o amarillo del servo a C9. Rojo al positivo de su fuente, pasando por la parada. Marrón a la tierra común.
2. El condensador va junto al servo, con la franja hacia tierra.
3. Haz la primera prueba **sin el brazo puesto**. Cuando el eje quede en la posición de cerrada, coloca el brazo horizontal y atorníllalo.

Si sube al revés, intercambia `angulo_cerrada` y `angulo_abierta` en la configuración. Si no llega a la vertical, ajusta `angulo_abierta` de 5 en 5.

### 4.8 Relé, solo con barrera comercial: `probar rele`

1. VCC a 5 V, GND a tierra, IN a C4.
2. Conecta los bornes COM y NA a la entrada «abrir» de la central, que debe ser de contacto seco. No lleves ningún voltaje de la Raspberry Pi a la central.
3. En la configuración pon `actuador = "rele"`. A partir de ahí la central cierra sola y usa sus propias fotocélulas.

## 5. Armar la maqueta

Las medidas están en la lámina 3.

1. Base rígida de 600 × 400 mm, con un carril de 300 mm y la línea de detención a 60 mm del brazo.
2. Pedestal de 60 × 60 × 100 mm con el eje del servo a 85 mm de altura.
3. Brazo de balsa o cartón pluma, de 320 mm y no más de 10 g. El esfuerzo en el eje es el peso por la mitad del largo: 10 g × 16 cm son 0,16 kg·cm, y un SG90 da 1,8.
4. Ultrasonido en la cara del pedestal que mira al vehículo, girado 15° hacia la línea de detención.
5. Imprime las placas de 60 × 29 mm en papel mate. El brillante refleja y tapa letras.

## 6. Colocar la cámara

1. En la maqueta, a 80 mm de altura y mirando por debajo del brazo. En un carril real, a 2 m de altura y mirando por encima. En los dos casos, **el brazo cerrado no debe cruzarse con la placa**.
2. Desvíate menos de 30° de la placa, en horizontal y en vertical.
3. La placa debe medir al menos 70 píxeles de ancho en la imagen; apunta a 90 o más. Por debajo aparecen lecturas equivocadas que parecen seguras, y el sistema las descarta.
4. Una cámara de foco fijo no enfoca de cerca: aléjala hasta ver las letras nítidas.
5. De noche, ilumina de lado. Una luz de frente quema la placa.

## 7. Instalar el programa

Necesitas Raspberry Pi OS de **64 bits**, versión Lite. Al grabar la tarjeta con Raspberry Pi Imager, define el nombre del equipo, el usuario, el wifi y el acceso por SSH.

```bash
sudo apt install -y git
git clone https://github.com/axl-zero/Reconocimiento-de-matriculas-y-barrera-automatica.git
cd Reconocimiento-de-matriculas-y-barrera-automatica
sudo bash instalacion/instalar.sh        # con cámara de cinta: agrega --csi
```

El instalador crea el servicio, el certificado HTTPS y la copia de seguridad diaria. Al terminar muestra la dirección del panel y un código para crear el administrador.

El sistema queda en modo simulado. Cuando el cableado esté listo, edita la configuración:

```bash
sudo nano /etc/acceso-vehicular/configuracion.toml
```

```toml
modo = "real"

[camara]
fuente = "usb:0"        # o "csi", o "rtsp://usuario:clave@dirección/ruta"

[sensores]
presencia_cm = 15.0     # en la maqueta; 120 en un carril real
```

```bash
sudo systemctl restart acceso-vehicular
acceso diagnostico
```

`diagnostico` revisa cableado, disco, lector, cámara, hoja, red, pines, voltaje y hora, y dice cómo corregir lo que falle.

## 8. Lista de aceptación

No lo des por terminado hasta marcar todo:

- [ ] `acceso diagnostico` termina en «Todo listo».
- [ ] `acceso probar` pasa los ocho componentes.
- [ ] Una placa de la lista abre sola. Una que no está queda en espera.
- [ ] Con la mano bajo el brazo, la barrera no baja nunca.
- [ ] Si metes la mano mientras baja, vuelve a subir.
- [ ] Al desconectar C8, la barrera se queda arriba. Lo mismo al desconectar C15.
- [ ] La parada detiene el brazo a mitad del recorrido, y solo se sale con «Rearmar».
- [ ] Sin internet, las placas de la lista siguen entrando.
- [ ] Al desconectar y conectar la corriente, todo arranca solo.

## 9. Si algo no funciona

| Qué pasa | Qué revisar |
|---|---|
| La Raspberry Pi se reinicia cuando se mueve el brazo | El servo está tomando corriente del pin de 5 V, o falta el condensador |
| El servo tiembla | Falta la tierra común, o la fuente no da 3 A |
| La barrera abre pero nunca baja | La fotocélula: alineación, R8 junto al receptor, C8 y C15. El panel dice cuál es el fallo |
| «El ultrasonido no responde» | TRIG y ECHO cruzados, o el divisor R1 y R2 mal armado |
| «No se pueden usar los pines» | El servicio está en marcha: detenlo antes de probar |
| La placa se ve pero no se lee | Tamaño en píxeles, enfoque o reflejo. En «Portería», el recuadro sobre la placa muestra qué texto obtiene el lector |
| La barrera aparece detenida al encender | La parada está pulsada, o C5 está suelto |
| El navegador avisa de un certificado desconocido | Es el certificado propio del equipo. En una red local es lo esperado |
