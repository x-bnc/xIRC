# Arquitectura de xIRC

[English](ARCHITECTURE.md) · **Español**

## Visión general

```
┌──────────────────────────── hilo de la interfaz (Qt) ────────────────────────────┐
│  MainWindow ─ NetworkTree ─ ChatView ─ UserList ─ InputLine ─ Diálogos           │
│      ▲  eventos (Signal en cola)                         │ órdenes (call_soon_threadsafe)
└──────┼───────────────────────────────────────────────────┼───────────────────────┘
┌──────┴──────────────────────── hilo de red (asyncio) ────▼───────────────────────┐
│  Manager ── Session (una por red) ── Connection (TCP/TLS) ── LineReader          │
│     │            │                                                               │
│     │            ├─ NetworkState (usuarios, canales, ISUPPORT)                   │
│     │            ├─ CommandProcessor (/comandos, alias)                          │
│     │            └─ IgnoreList / Highlighter / STSStore                          │
│     ├─ ChatLogger (registros) · DccManager · PluginHost                                                    │
└──────────────────────────────────────────────────────────────────────────────────┘
          protocol/ (puro, sin E/S): Message, ISupport, CTCP, formato
          config/  (JSON + almacén de contraseñas del sistema)
```

## Módulos

| Paquete | Responsabilidad | Depende de |
|---|---|---|
| `xirc.protocol` | Análisis y construcción de líneas IRC, etiquetas IRCv3, ISUPPORT, *casemapping*, modos, CTCP, códigos de formato. Sin E/S. | — |
| `xirc.core.transport` | Conexión TCP/TLS (dirección local, familia IP), troceado de líneas, control de envío. | protocol |
| `xirc.core.session` | Una conexión a una red: registro, CAP, SASL, STS, inicios de sesión (NickServ, bots de servicios, LoC, xBNC), modos de usuario, espera al inicio de sesión antes de entrar en canales, seguimiento de estado, reconexión, *keep-alive*, traducción del tráfico a eventos. | protocol, transport, state |
| `xirc.core.state` | Modelo en memoria de usuarios y canales. | protocol |
| `xirc.core.commands` | Comandos de usuario y alias (incluido `/server` como en mIRC). | session |
| `xirc.core.manager` | Hilo asyncio, conjunto de sesiones, registros, API segura entre hilos. | core, config, storage |
| `xirc.core.events` | Eventos inmutables que el núcleo emite. | — |
| `xirc.core.xbnc` | Formato de inicio de sesión de xBNC (`usuario/red@dispositivo`) y análisis de las líneas que da el panel de xBNC. | — |
| `xirc.core.filters` | Ignorados y resaltados. | config |
| `xirc.core.proxy` | Negociación SOCKS5 y HTTP CONNECT. | — |
| `xirc.core.dcc` | Transferencias y chat DCC (asyncio). | session, events |
| `xirc.core.plugins` | Carga de plugins y su API (versión, permisos). | session, commands |
| `xirc.core.script_plugins` | Plugins en Lua (lupa, aislado) y JavaScript (QJSEngine) con la misma API. | plugins |
| `xirc.core.plugin_catalog` | Catálogo de plugins: índice, sha256, comprobación de permisos. | plugins |
| `xirc.core.fish`, `fish_store` | Cifrado FiSH (Blowfish CBC/ECB, DH1080) y sus claves en el almacén seguro. | config |
| `xirc.core.upload_services` | Subida a servicios HTTP configurados por el usuario. | filehost |
| `xirc.core.update_keys` | Claves públicas Ed25519 de las versiones. | — |
| `xirc.core.mscript` | Lenguaje de scripts estilo mIRC (analizador, intérprete, eventos, temporizadores). | commands |
| `xirc.core.certs` | Huellas de certificados fijadas (TOFU). | — |
| `xirc.core.protection` | Protección anti-flood por canal. | state |
| `xirc.core.updates` | Comprobación y descarga verificada de actualizaciones. | — |
| `xirc.core.filehost` | Subida de archivos (`soju.im/FILEHOST`). | — |
| `xirc.storage.history` | Historial SQLite con FTS5, cifrado opcional (AES-256-GCM) y carga por páginas. | — |
| `xirc.i18n` | Traducciones (catálogos JSON), idioma del primer arranque. | — |
| `xirc.crash` | Informe de errores. | — |
| `xirc.tui` | Interfaz de terminal (curses). | core |
| `xirc.spell` | Corrector ortográfico (pyspellchecker), carga en segundo plano. | — |
| `xirc.config` | Configuración JSON, redes conocidas, rutas, contraseñas (keyring). | i18n |
| `xirc.storage.logs` | Registros de conversación en texto (opcionales). | — |
| `xirc.ui` | Interfaz Qt: ventana, paneles, diálogos, temas, render HTML seguro. | core (solo eventos y Manager) |

La interfaz **nunca** toca el estado interno del núcleo: recibe instantáneas en forma de eventos y envía
órdenes al `Manager`. Gracias a eso existe también la interfaz de terminal (`xirc --tui`), que usa el mismo
núcleo sin cambios.

### xBNC

Una red de tipo `xbnc` es una red de una cuenta de xBNC, tal como la describe el panel de xBNC: la sesión envía
`PASS usuario/red@dispositivo:contraseña` y después se comporta como una conexión IRC normal. No pide
`soju.im/bouncer-networks`, porque xBNC convierte un inicio de sesión sin red con esa capacidad en una conexión
de control. Antes del registro, cualquier `ERROR` de xBNC es un problema del inicio de sesión y detiene la
reconexión.

Solo con `bnc_all_networks` (avanzado) la entrada es una **conexión de control**: no entra en canales; pide
`BOUNCER LISTNETWORKS` y, por cada red recibida, el `Manager` crea una `NetworkConfig` hija (`bnc_parent`,
`bnc_netid`) que se conecta con `BOUNCER BIND`. Las hijas usan la contraseña de la padre y no se muestran en la
lista de redes.

## Flujo de un mensaje

1. `Connection.read()` entrega bytes → `LineReader` los separa en líneas (tolera fragmentos, `\n`, `\r\n` y `\r` suelto,
   descarta líneas de más de 8 703 bytes).
2. `decode_line` decodifica UTF-8 con alternativa configurable (cp1252 por defecto).
3. `Message.parse` valida y produce etiquetas, origen, comando y parámetros; las líneas mal formadas se
   descartan sin detener la sesión.
4. `Session._dispatch` atiende *batches* y *labels*, y llama a `_on_<comando>`.
5. El gestor actualiza `NetworkState` y emite eventos (`ChatLine`, `UserListChanged`, …).
6. `Manager._emit` escribe el registro y el historial y pasa el evento al `Bridge` Qt, que lo entrega en el hilo de
   la interfaz (`Qt.QueuedConnection`).
7. `MainWindow` convierte la línea en HTML escapado (`ui/render.py`) y la añade al `QTextDocument` del búfer.

## Decisiones técnicas (ADR)

### ADR-1: Python 3 + Qt 6 (PySide6)

Opciones evaluadas: C++/Qt, Rust (iced, Slint, egui, GTK), Tauri (Rust + web), Electron, Python/Qt.

- **Electron** se descartó por consumo de memoria.
- **Tauri** ofrece buen render de texto pero depende de WebViews distintos en cada sistema
  (WebKitGTK en Linux) y obliga a mantener dos lenguajes.
- **Rust + iced/Slint** es rápido, pero la selección de texto enriquecido en historiales largos y la
  accesibilidad (lectores de pantalla) son todavía limitadas en esas bibliotecas.
- **C++/Qt** da el mejor rendimiento, pero el análisis de datos de red no confiables en C++ exige mucho cuidado
  con la memoria.
- **Python + Qt 6** combina un widget de texto enriquecido maduro (selección, búsqueda, enlaces,
  accesibilidad), aspecto nativo en Linux/Windows/macOS, seguridad de memoria en el código propio, `asyncio` y
  `ssl` estándar con verificación correcta, y una base de código pequeña y fácil de probar. El coste es un
  consumo de memoria mayor que una aplicación C++ (unos 90 MB en reposo, medido en Linux), aceptable frente
  a las alternativas web.

### ADR-2: núcleo asyncio en un hilo propio

Una sola tarea asyncio por red, en un hilo separado de Qt. La interfaz nunca se bloquea por la red y el núcleo
se prueba con `pytest-asyncio` contra un servidor IRC simulado sin necesitar Qt.

### ADR-3: eventos inmutables como única interfaz núcleo→UI

Evita condiciones de carrera (la UI no comparte objetos mutables con el hilo de red salvo la configuración,
cuyas modificaciones son asignaciones atómicas de atributos).

### ADR-4: TLS siempre verificado

`ssl.create_default_context()` con `CERT_REQUIRED` y comprobación de nombre. No existe opción para
desactivarlo; los servidores con certificados propios se admiten añadiendo su CA, o confiando en la huella de
un certificado concreto. STARTTLS no se implementa:
IRCv3 lo marcó como obsoleto en favor de STS, que sí se implementa.

### ADR-5: contraseñas fuera del archivo de configuración

Se usa `keyring` (almacén del sistema). Si no hay almacén, las contraseñas viven solo en memoria y se avisa al
usuario. No hay cifrado casero con clave en disco, porque no aportaría seguridad real.

### ADR-6: HTML generado solo por xIRC

Todo el texto recibido se escapa con `html.escape`; los enlaces se generan solo para esquemas permitidos
(`http`, `https`, `ftp`, `irc`, `ircs`) y anclas internas (`xnick:`, `xchan:`). `QTextBrowser` no abre
enlaces por sí solo; los gestiona `MainWindow._link_clicked`.

### ADR-7: registros en texto plano con escapado

Una línea por evento con campos separados por tabuladores y `\t`, `\n`, `\r` escapados, de modo que un mensaje
no puede falsificar líneas de registro. Los nombres de archivo se sanean para impedir recorrer directorios.

### ADR-8: historial en SQLite

El historial de mensajes se guarda en SQLite (WAL, una conexión por hilo) con un índice FTS5 (`unicode61`,
sin acentos). `msgid` es único, así que lo que el bouncer reenvía no se duplica. Los registros de texto siguen
disponibles para quien los quiera, pero ya no son la fuente de la búsqueda ni del historial al abrir ventanas.

### ADR-9: la interfaz en el idioma del usuario, el código en un idioma de origen

Los textos de la interfaz se escriben una vez, en español, dentro de `_()` (o `N_()` cuando se definen al
importar), y se traducen con catálogos JSON; los textos con valores usan marcadores con nombre para que quien
traduce vea frases completas. Los mensajes del núcleo (errores, avisos del servidor) se traducen igual, así que la
interfaz en inglés no tiene restos en español. El primer arranque sigue el idioma del sistema.

## Rendimiento

Mediciones en [docs/PERFORMANCE.md](docs/es/PERFORMANCE.md).

- Las actualizaciones de la lista de usuarios se agrupan (50 ms) y se aplazan hasta el final de `NAMES`.
- Cada búfer tiene su propio `QTextDocument` con límite de bloques (`max_scrollback`); cambiar de ventana no
  vuelve a dibujar el historial.
- `LIST` se entrega en lotes de 250 canales.
- Los mensajes salientes pasan por un *token bucket* para evitar expulsiones por *flood*.

## Pruebas

`tests/fake_server.py` implementa un servidor IRC programable (CAP, SASL, NAMES, *echo-message*, TLS,
fragmentación byte a byte y una emulación del inicio de sesión de xBNC). Hay pruebas unitarias del protocolo, integración de la sesión real contra el
servidor simulado (TLS válido, no confiable y con nombre incorrecto, STS, SASL correcto/fallido/obligatorio,
inicios de sesión con bots de servicios, Login on Connect, inicios de sesión y errores de xBNC, reconexión, servidores sin IRCv3, UTF-8, mensajes en bloques y malformados, cambios de nick y privilegios) y
pruebas de la interfaz en modo `offscreen`. `tests/fake_proxy.py` simula proxies SOCKS5/HTTP, y las pruebas de
DCC transfieren archivos reales por sockets locales (activo, pasivo, reanudación y chat).
