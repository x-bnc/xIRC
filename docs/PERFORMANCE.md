# Rendimiento

Cifras medidas con `scripts/benchmark.py` en el entorno de construcción de la versión 1.0.0
(Linux, 2 núcleos virtuales, sin GPU, Python 3.13, PySide6 6.12, Qt en modo `offscreen`).
Tómalas como orden de magnitud: en un equipo de escritorio normal suelen ser mejores.

| Prueba | Resultado |
|---|---|
| Análisis de líneas IRC con etiquetas IRCv3 | ≈ 210 000 líneas/s |
| Troceado del flujo de red en líneas | ≈ 3 500 000 líneas/s |
| Guardado en el historial SQLite (con índice de texto completo) | ≈ 18 000 mensajes/s |
| Búsqueda de texto completo en 50 000 mensajes | ≈ 42 ms por búsqueda |
| Formato HTML + añadido a la ventana de chat, estilo clásico | ≈ 10 000 líneas/s |
| Formato HTML + añadido a la ventana de chat, estilo moderno (con avatares) | ≈ 2 300 líneas/s |
| Memoria máxima del proceso de la prueba (Qt + 50 000 mensajes + 20 000 líneas) | ≈ 217 MB |

Un canal muy activo recibe decenas de mensajes por segundo como mucho, y la recuperación de historial de un
bouncer suele traer unos cientos de líneas por canal; ambos casos quedan holgadamente por debajo de estas cifras.

El estilo moderno es más lento porque los avatares son imágenes dentro del documento de texto de Qt, y cada
una tiene un coste al insertarse y al descartar las líneas más antiguas. Sigue muy por encima de lo que llega en
la práctica, pero se nota al redibujar una ventana entera; por eso al cambiar el estilo o el tema solo se
redibuja la ventana visible y el resto al abrirlas. Si quieres la máxima velocidad, usa el estilo clásico o
desactiva los avatares.

## Prueba de carga

`scripts/loadtest.py` ejecuta xIRC de verdad (gestor de conexiones + ventana) contra servidores IRC locales
simulados. Resultado con 50 redes, 10 canales por red, un canal de 5 000 usuarios y una ráfaga de 3 000
mensajes repartidos entre todos los canales:

| Medida | Resultado | Límite de `--check` |
|---|---|---|
| Conectar las 50 redes y entrar en los 501 canales | 1,4 s | 90 s |
| Abrir el canal de 5 005 usuarios con su lista | 0,17 s | 3 s |
| Mensajes procesados, guardados y mostrados | ≈ 1 450 mensajes/s | 150 mensajes/s |
| Pausa más larga de la interfaz durante la ráfaga | 290 ms | 1 500 ms |
| Memoria del proceso al final | 190 MB | 1 500 MB |

GitHub Actions la ejecuta con `--check` en cada cambio, junto con el fuzzing (20 000 casos por analizador).

## Historiales largos

La ventana de chat mantiene en memoria solo las últimas `max_scrollback` líneas (5 000 por defecto). Al subir
hasta arriba, xIRC carga del historial local los 200 mensajes anteriores, manteniendo la posición de lectura, y
puede seguir hasta el primer mensaje guardado. Al volver abajo, la ventana recupera su tamaño normal. Así un
canal con cientos de miles de mensajes se puede recorrer entero sin que la ventana los tenga todos a la vez.

## Cómo se mantiene fluido

- La red va en un hilo propio (asyncio); la interfaz nunca espera a la red ni a la base de datos de red.
- Cada ventana tiene su propio documento con un máximo de líneas (`max_scrollback`, 5000 por defecto); las
  más antiguas se descartan de la pantalla pero siguen en el historial y en la búsqueda.
- Las actualizaciones de la lista de usuarios se agrupan y la lista de canales llega en lotes.
- Las vistas previas de enlaces se descargan en segundo plano con límite de tamaño.

## Límites conocidos

- La ventana de chat usa el widget de texto de Qt (`QTextDocument`) con carga por páginas, no un widget que
  dibuje solo lo visible. Mientras lees páginas antiguas, la ventana crece; subir `max_scrollback` a cientos de
  miles de líneas hará más lento el cambio de tamaño de la ventana.
- La memoria crece con el número de ventanas abiertas y con `max_scrollback`.

## Repetir las mediciones

```sh
QT_QPA_PLATFORM=offscreen python scripts/benchmark.py
QT_QPA_PLATFORM=offscreen python scripts/loadtest.py [--networks 50] [--channels 10] [--users 5000] [--check]
```
