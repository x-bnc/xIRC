# Rendimiento

[English](../PERFORMANCE.md) · **Español**

Cifras medidas con `scripts/benchmark.py` en el entorno de construcción de la versión 1.0.0
(Linux, 2 núcleos virtuales, sin GPU, Python 3.13, PySide6 6.12, Qt en modo `offscreen`).
Tómalas como orden de magnitud: en un equipo de escritorio normal suelen ser mejores.

| Prueba | Resultado |
|---|---|
| Análisis de líneas IRC con etiquetas IRCv3 | ≈ 230 000 líneas/s |
| Troceado del flujo de red en líneas | ≈ 1 900 000 líneas/s |
| Guardado en el historial SQLite (con índice de texto completo) | ≈ 18 000 mensajes/s |
| Búsqueda de texto completo en 50 000 mensajes | ≈ 42 ms por búsqueda |
| Formato HTML + añadido a la ventana de chat, estilo compacto (el predeterminado) | ≈ 10 000 líneas/s |
| Formato HTML + añadido a la ventana de chat, estilo clásico | ≈ 9 400 líneas/s |
| Formato HTML + añadido a la ventana de chat, estilo moderno | ≈ 9 900 líneas/s |
| Formato HTML + añadido a la ventana de chat, estilo moderno con fotos de perfil | ≈ 2 300 líneas/s |
| Memoria máxima del proceso de la prueba (Qt + 50 000 mensajes + 68 000 líneas) | ≈ 218 MB |

Un canal muy activo recibe decenas de mensajes por segundo como mucho, y la recuperación de historial de un
bouncer suele traer unos cientos de líneas por canal; ambos casos quedan holgadamente por debajo de estas cifras.

Las fotos de perfil (opcionales y desactivadas por defecto) son más lentas porque cada una es una imagen dentro
del documento de texto de Qt, con un coste al insertarse y al descartar las líneas más antiguas. Siguen muy por
encima de lo que llega en la práctica, pero se nota al redibujar una ventana entera; por eso al cambiar el estilo
o el tema solo se redibuja la ventana visible y el resto al abrirlas.

## Prueba de carga

`scripts/loadtest.py` ejecuta xIRC de verdad (gestor de conexiones + ventana) contra servidores IRC locales
simulados. Resultados de tres pruebas: muchas redes; seis redes detrás de un bouncer, como en una instalación
normal de xBNC; y lo mismo con una ráfaga diez veces más larga, como un bouncer que repite horas de historial en
todas las redes al conectar.

| Medida | 50 redes × 10 canales, 5 000 usuarios, 3 000 mensajes | 6 redes × 30 canales, 3 000 usuarios, 3 000 mensajes | 6 × 30, 30 000 mensajes | Límite de `--check` |
|---|---|---|---|---|
| Conectar todas las redes y entrar en todos los canales | 1,4 s (501 canales) | 0,5 s (181 canales) | 0,5 s | 90 s |
| Abrir el canal más grande con su lista de usuarios | 0,18 s | 0,10 s | 0,10 s | 3 s |
| Mensajes procesados, guardados y mostrados | ≈ 1 350 mensajes/s | ≈ 1 800 mensajes/s | ≈ 1 600 mensajes/s | 150 mensajes/s |
| Pausa más larga de la interfaz durante la ráfaga | 163 ms | 80 ms | 88 ms | 1 500 ms |
| Memoria del proceso al final | 189 MB | 170 MB | 254 MB | 1 500 MB |

GitHub Actions la ejecuta con `--check` en cada cambio, junto con el fuzzing (20 000 casos por analizador).

## Historiales largos

La ventana de chat mantiene en memoria solo las últimas `max_scrollback` líneas (5 000 por defecto). Al subir
hasta arriba, xIRC carga del historial local los 200 mensajes anteriores, manteniendo la posición de lectura, y
puede seguir hasta el primer mensaje guardado. Al volver abajo, la ventana recupera su tamaño normal. Así un
canal con cientos de miles de mensajes se puede recorrer entero sin que la ventana los tenga todos a la vez.

## Cómo se mantiene fluido

- La red va en un hilo propio (asyncio); la interfaz nunca espera a la red.
- Los eventos llegan a la interfaz por una cola que atiende en tramos de 30 ms como máximo, dejando que la
  ventana se dibuje y lea el teclado entre tramos; una ráfaga larga nunca la congela y se mantiene el orden.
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
QT_QPA_PLATFORM=offscreen python scripts/loadtest.py [--networks 50] [--channels 10] [--users 5000] [--messages 3000] [--check]
```
