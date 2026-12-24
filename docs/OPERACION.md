# Uso y mantenimiento

## En la portería

La pantalla **Portería** muestra qué hacer en cada momento:

| Dice | Qué significa | Qué haces |
|---|---|---|
| Sin vehículos | No hay nadie delante | Nada |
| Puede pasar | Placa autorizada, barrera abierta | Nada: se cierra sola cuando el paso queda libre |
| Espera tu decisión | No está en la lista, venció, está fuera de horario o no se pudo leer | Compara la foto con el vehículo y elige «Dejar pasar» o «No dejar pasar». Si la placa está mal leída, puedes corregirla |
| No puede pasar | Está bloqueada | Avisa a la administración |
| Nadie debe pasar | La barrera está detenida | Comprueba que no haya nadie debajo y pulsa «Rearmar» |

Si el sistema propone una placa parecida («Se parece a ABC·123»), es una pista. Mira la foto antes de abrir.

El pulsador de la portería abre aunque el panel no cargue o la cámara falle. La seta roja detiene todo.

## Quién puede hacer qué

| | Operador | Administrador |
|---|:---:|:---:|
| Abrir, cerrar, detener y rearmar | Sí | Sí |
| Aprobar o rechazar un vehículo | Sí | Sí |
| Ver placas, registros y fotos | Sí | Sí |
| Cambiar la lista, importar CSV | No | Sí |
| Crear y borrar usuarios | No | Sí |

Crea un usuario por persona: cada registro guarda quién decidió. Tras cinco contraseñas malas, ese equipo espera antes de volver a intentarlo.

## Reglas que el sistema siempre cumple

- Una sola lectura no abre. Hacen falta tres iguales, con confianza de 80 % o más, en 2,5 segundos.
- Una lectura incompleta, corregida o dudosa pasa a la portería.
- La barrera no baja si la fotocélula ve algo, si tiene un cable suelto o si no supera la prueba previa.
- Si aparece algo mientras baja, vuelve a subir.
- Tras una parada, el único movimiento posible es hacia arriba, y lo tiene que pedir una persona.
- Si la fotocélula se tapa más de una vez en una sola apertura, queda un registro «REVISAR» con foto: puede ser alguien que entró pegado al anterior.

## Mantenimiento

| Cada | Tarea |
|---|---|
| Semana | Limpiar el lente y las dos partes de la fotocélula |
| Mes | Pulsar la parada, tapar la fotocélula mientras baja y confirmar que reacciona. Ejecutar `acceso diagnostico` |
| Seis meses | Restaurar una copia de seguridad en otro equipo, para saber que sirve |

### Comandos en la Raspberry Pi

```bash
systemctl status acceso-vehicular            # ¿está funcionando?
journalctl -u acceso-vehicular -n 100        # últimos mensajes
sudo systemctl restart acceso-vehicular
acceso usuario crear ana --rol operador
acceso usuario clave ana                     # olvidó la contraseña
```

### Copias de seguridad

Cada noche a las 3:30 se guarda una copia en `/var/lib/acceso-vehicular/respaldos`, y se conservan 30 días. Están en la misma tarjeta: llévate una de vez en cuando a otro equipo.

```bash
acceso respaldo                              # copia inmediata
```

Para restaurar:

```bash
sudo systemctl stop acceso-vehicular
sudo rm -f /var/lib/acceso-vehicular/acceso.db-wal /var/lib/acceso-vehicular/acceso.db-shm
sudo install -m 640 -o acceso -g acceso /var/lib/acceso-vehicular/respaldos/acceso-FECHA.db /var/lib/acceso-vehicular/acceso.db
sudo systemctl start acceso-vehicular
```

### Actualizar

```bash
cd Reconocimiento-de-matriculas-y-barrera-automatica && git pull && sudo bash instalacion/instalar.sh
```

Conserva la configuración, los usuarios y los registros.

## Red

- No abras puertos del router hacia este equipo. Para entrar desde fuera, usa una red privada (VPN).
- Reserva una IP fija en el router para que la dirección no cambie.
- La Raspberry Pi necesita la hora correcta. Si se queda sin internet a menudo, agrégale un módulo de reloj.

## Datos personales

Una placa ligada a su titular identifica a una persona, así que se aplica la Ley 1581 de 2012. Antes de usarlo con vehículos reales:

1. Pon un aviso visible en la entrada: quién graba, para qué y cómo reclamar.
2. Guarda solo lo necesario. En `titular` basta «Apartamento 402», sin nombre ni documento.
3. Ajusta los plazos en `[retencion]`. De fábrica son 30 días para las fotos y 365 para los registros. Son un punto de partida, no un plazo legal: defínelo con quien responda por los datos.
4. Si alguien pide que se borren sus datos, quita su placa de la lista y de la hoja.

Las fotos se guardan solo en el equipo, y verlas exige iniciar sesión.
