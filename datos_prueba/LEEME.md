# Imágenes de prueba

28 imágenes para medir el lector. `etiquetas.csv` dice qué placa debe leerse en cada una; vacía significa que no debe aceptarse ninguna.

| Archivos | Qué son |
|---|---|
| `real-*.jpg` (4) | Fotos públicas de internet que venían con la primera versión del proyecto. No quedó anotado su autor ni su licencia: cámbialas por fotos propias si vas a publicar resultados con ellas. |
| `generada-*.jpg` (24) | Dibujadas por `generar.py`: distancia, noche, contraluz, movimiento, ángulo, lluvia, motocicletas y casos que no deben abrir. Las placas son inventadas. |

```bash
python -m acceso evaluar --detalle     # mide el lector
python datos_prueba/generar.py         # vuelve a crear las generadas y las etiquetas
```

## Agregar tus fotos

Es lo que más vale la pena: un dibujo no tiene barro, reflejos ni sombras. Guarda la foto en `fotos/` como `real-<número>-<placa>.jpg` y ejecuta `generar.py`. Pide permiso al dueño del vehículo, o tapa la placa si la vas a publicar.
