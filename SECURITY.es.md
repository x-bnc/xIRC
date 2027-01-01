# Política de seguridad

[English](SECURITY.md) · **Español**

## Versiones con soporte

| Versión | Soporte |
|---|---|
| 1.0.x | ✔ |

## Cómo informar de una vulnerabilidad

No abras una incidencia pública. Envía un informe privado a los mantenedores del proyecto (mediante el
sistema de avisos de seguridad privados de la plataforma donde se aloje el repositorio) con:

- versión de xIRC y sistema operativo;
- descripción e impacto;
- pasos o líneas IRC que reproduzcan el problema.

Se confirmará la recepción en 7 días y se publicará una corrección y un aviso cuando esté disponible.

## Medidas de seguridad de xIRC

**Red**
- TLS 1.2 o superior, con verificación obligatoria de la cadena de certificados y del nombre del servidor.
  No existe ninguna opción para desactivarla. Los servidores con certificados propios se admiten añadiendo su
  CA en la configuración de la red o **fijando su huella** (TOFU): si el certificado no es de confianza, xIRC
  muestra su huella SHA-256 y solo si el usuario confía explícitamente se acepta exactamente ese certificado para
  ese servidor y puerto. Si cambia, la conexión se rechaza. Las huellas se pueden revisar y olvidar.
- STS (Strict Transport Security de IRCv3): las políticas se guardan y obligan a usar TLS en las conexiones
  siguientes a ese servidor. STARTTLS no se implementa (obsoleto y vulnerable a ataques de degradación).
- Aviso visible cuando una conexión no está cifrada.
- Las redes conocidas se ofrecen con TLS solo donde sus certificados se validan; si una red no tiene TLS, la
  entrada lo indica en lugar de debilitar la verificación.

**Credenciales**
- Contraseñas (SASL, NickServ, bots de servicios, Login on Connect, PASS, xBNC) en el almacén seguro del sistema
  mediante `keyring`. Nunca se guardan en
  `config.json` ni en los archivos exportados.
- Si no hay almacén seguro, las contraseñas se mantienen solo en memoria durante la sesión.
- Las líneas `PASS`, `AUTHENTICATE`, `OPER` y `NickServ IDENTIFY/REGISTER/…` se ocultan antes de llegar a
  cualquier registro, y hay un filtro adicional en el sistema de *logging*. El texto pegado desde el panel de
  xBNC se borra del formulario tras usarlo, y la vista previa de xBNC muestra siempre `YOUR_PASSWORD` en lugar
  de la contraseña.
- Lo que envías a NickServ, Q, AuthServ, X y otros servicios con una contraseña (`IDENTIFY`, `AUTH`, `LOGIN`,
  `SET PASSWORD`…) se muestra, se guarda en el historial y se escribe en los registros de texto como
  `IDENTIFY ••••••`.
- Un enlace `irc://` a un servidor que no tienes guardado pregunta antes de conectar: ese servidor vería tu
  dirección IP y tu nick.
- Tras un inicio de sesión rechazado (464, 465, bans, o cualquier `ERROR` de xBNC antes del registro) xIRC deja
  de reconectar, para que una contraseña errónea no se reintente hasta que bloqueen la cuenta o la dirección.
- A los bots de servicios se les escribe por su dirección completa (`Q@CServe.quakenet.org`,
  `x@channels.undernet.org`…) para que la contraseña no llegue a quien use el nick del bot.

**Datos recibidos**
- Cada línea se valida; las malformadas se descartan. Longitud máxima por línea (512 + 8191 bytes de
  etiquetas) y límite de búfer sin fin de línea.
- Todo el texto se escapa antes de mostrarse; los enlaces solo se crean para `http`, `https`, `ftp`, `irc`
  e `ircs`. El widget de texto no ejecuta código ni carga recursos remotos.
- Respuestas CTCP limitadas (máx. 4 cada 10 s) para evitar ser usado para *flood*.

**Datos enviados**
- Ningún parámetro puede contener CR, LF o NUL: se impide la inyección de comandos IRC.
- Solo el último parámetro puede contener espacios; el resto se valida.
- Control de envío (*token bucket*) configurable.

**DCC**
- Ninguna oferta se acepta sin confirmación, salvo que el usuario active la aceptación automática.
- Los nombres de archivo recibidos se sanean (sin rutas, `..`, caracteres de control ni nombres reservados de
  Windows) y nunca sobrescriben archivos existentes; solo se reanuda un archivo parcial si el usuario acepta.
- Máximo de 20 ofertas pendientes y tiempos de espera en todas las conexiones.
- Una oferta no puede apuntar a este equipo (salvo que el servidor IRC esté en él) ni a direcciones de enlace
  local o reservadas, y una descarga nunca crece más allá del tamaño anunciado.

**Plugins**
- Solo se cargan desde la carpeta de plugins del usuario o desde una ruta que el usuario indique.
- Se ejecutan con los permisos del usuario: la interfaz lo advierte antes de instalar uno.
- Sus errores se capturan; no pueden sustituir comandos integrados.

**Proxies**
- SOCKS5 resuelve los nombres en el proxy (sin fugas DNS). La contraseña del proxy va al almacén seguro.
- La verificación TLS con el servidor IRC se mantiene a través del túnel.

**Archivos**
- `config.json`, la caché STS y los registros se crean con permisos `0600` y sus directorios con `0700`
  (en sistemas POSIX). Escritura atómica de la configuración; un archivo corrupto se aparta y no se pierde.
- Los nombres de archivo de registro se sanean (sin `..`, separadores ni nombres reservados de Windows).

**Aplicación**
- Bloqueo opcional con contraseña (scrypt, n=2^14, sal aleatoria). Protege la interfaz frente a otras personas
  que usen tu sesión. Opcionalmente cifra también el historial en disco (AES-256-GCM, clave derivada con
  scrypt n=2^15); detalles y límites en [docs/ENCRYPTION.md](docs/es/ENCRYPTION.md).
- Mensajes cifrados de extremo a extremo con FiSH (Blowfish CBC/ECB, DH1080), compatibles con otros clientes;
  claves en el almacén del sistema; nunca se envía en claro una conversación marcada como cifrada cuya clave
  falta. Límites del protocolo en [docs/ENCRYPTION.md](docs/es/ENCRYPTION.md).
- Los comandos con claves o contraseñas (`/setkey`, `/pass`, `/oper`, `/msg NickServ IDENTIFY`…) no se guardan
  en el historial de lo escrito.
- Actualizaciones: solo desde las versiones publicadas en GitHub por HTTPS; el paquete descargado se compara con
  `SHA256SUMS` y, si hay clave de firma configurada (`core/update_keys.py` o Preferencias), la firma Ed25519 de
  `SHA256SUMS` debe ser válida. Nunca se instala sin confirmación. Los archivos comprimidos solo se descomprimen
  si ningún archivo sale de su carpeta; la carpeta `xirc-data` de la edición portable nunca se sustituye; el
  `.deb` se instala con la petición de contraseña del propio sistema (`pkexec`).
- Actualizaciones de plugins: las mismas comprobaciones que al instalar (HTTPS, sha256, permisos declarados);
  solo se instalan solas las versiones que no piden permisos nuevos.
- Versiones: GitHub Actions construye todos los paquetes a partir del commit etiquetado, después de que hayan
  pasado las pruebas y las revisiones de seguridad (`pip-audit`, `bandit`, `gitleaks`), y cada uno se instala y
  se arranca (`xirc --self-test`) antes de publicar la versión. Mientras el repositorio sea público, GitHub firma
  la procedencia de cada archivo: compruébala con `gh attestation verify ARCHIVO --repo x-bnc/xIRC`. El
  instalador de Windows y la app de macOS todavía no van firmados con Authenticode ni notarizados por Apple.
- Informe de errores: contiene versión, sistema y traza; no incluye mensajes, configuración ni contraseñas. Se
  muestra antes de copiarlo o enviarlo y nunca se envía solo.
- Vistas previas de enlaces: por defecto se cargan solo al pulsar (cargar una URL revela tu IP al sitio). Tamaño
  máximo de descarga configurable, solo `http`/`https`, y las imágenes se decodifican con límites. Solo se
  abren direcciones públicas, también tras una redirección: nunca este equipo, la red local ni otras direcciones
  privadas.
- Plugins: declaran la versión de la API y los permisos (`read`, `send`, `commands`, `server`, `timers`); una
  llamada sin permiso falla. Los plugins en Python no están aislados (tienen los permisos de tu usuario). Los de
  Lua no tienen acceso a archivos, procesos ni al interior de Python y se detienen tras 3 s de CPU; los de
  JavaScript no tienen acceso a archivos ni red, pero un bucle infinito en ellos bloquea xIRC.
- Catálogo de plugins: HTTPS, tamaño limitado, sha256 obligatorio y permisos declarados idénticos a los del
  catálogo; la instalación siempre pide confirmación mostrando los permisos.
- Scripts: límite de pasos y de anidación, `$calc` sin evaluación de código, sin acceso a archivos.
