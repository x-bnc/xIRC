# xIRC con xBNC

[English](../XBNC.md) · **Español**

[xBNC](https://xbnc.org) es un bouncer IRC: se queda conectado a tus redes día y noche, guarda el historial y
te deja leerlo desde cualquier dispositivo. xIRC es su cliente de escritorio.

## Cómo se conecta xIRC a xBNC

xIRC se conecta exactamente como el panel de xBNC indica a cualquier cliente (*Redes → tu red → Conecta tu
cliente IRC*), y exactamente como la línea `/server` que te da el panel:

```
/server bnc.example.com +6697 alice/ExampleNet@xirc:YOUR_PASSWORD
```

| Parte | Significado |
|---|---|
| `bnc.example.com` | Tu servidor xBNC (dominio o IP) |
| `+6697` | El puerto IRC con SSL/TLS que muestra tu panel. El `+` significa TLS. Valores habituales: 6697 (puertos separados), 8443 (panel e IRC en un solo puerto) o el que haya elegido tu administrador |
| `alice` | Tu usuario de xBNC (el mismo del panel web) |
| `/ExampleNet` | La red: su nombre corto en el panel |
| `@xirc` | El dispositivo. Cada dispositivo (`@portatil`, `@movil`, `@trabajo`) tiene su propio historial pendiente. Si lo dejas vacío, xIRC usa `xirc-<equipo>` |
| `YOUR_PASSWORD` | La contraseña del panel |

Así que la **contraseña de servidor** que envía xIRC (`PASS`) es `usuario/red@dispositivo:contraseña`. Una
conexión es una red: para dos redes tienes dos entradas (`alice/ExampleNet@…` y `alice/SecondNet@…`). xBNC
acepta también el orden `usuario@dispositivo/red`, pero xIRC usa el orden del panel.

## Añadir tu xBNC

### Con la línea del panel (recomendado)

1. En el panel de xBNC abre *Redes → tu red → Conecta tu cliente IRC* y copia la línea `/server`.
2. En xIRC pulsa *Usar mi xBNC* en la página de inicio (la pestaña **Mi xBNC**), o *xBNC → Mis xBNC… →
   Añadir…* o *Lista de redes → Añadir xBNC…*.
3. Pega la línea en **Línea del panel** y pulsa **Rellenar**. Se rellenan servidor, puerto, TLS, usuario, red y
   dispositivo. Si la línea todavía dice `YOUR_PASSWORD`, la casilla de contraseña queda vacía: escribe ahí tu
   contraseña (la línea pegada se borra para que no quede ninguna contraseña a la vista).
4. Para añadir más redes de la misma cuenta, escríbelas en **Redes** separadas por comas
   (`ExampleNet, SecondNet, ThirdNet`): xIRC crea una entrada por cada una, todas con la misma contraseña.
5. En **Más opciones**, **Así conectará** muestra la contraseña de servidor y la línea `/server` antes de guardar, y
   **Copiar la línea /server** la copia, para configurar otro programa con los mismos datos.

También puedes pegar solo la contraseña de servidor (`alice/ExampleNet@xirc:contraseña`) o `servidor:puerto`
seguido de ella.

### Escribiendo `/server`

En cualquier ventana:

```
/server bnc.example.com +6697 alice/ExampleNet@xirc:tu-contraseña
```

xIRC crea la entrada *ExampleNet (xBNC)* con tu nick actual (o la reutiliza si ya existe), guarda la contraseña en
el almacén seguro del sistema y conecta. Ver [COMMANDS.md](COMMANDS.md#conectar-con-server).

La contraseña se toma como inicio de sesión de xBNC solo cuando tiene la forma de xBNC (`usuario/red`, con
`@dispositivo` si quieres); cualquier otra, como `usuario:contraseña`, se envía como una contraseña de servidor
normal. Un inicio de sesión sin red se rechaza con un mensaje que la pide: `/server` nunca conecta por su cuenta
todas las redes de una cuenta (esa es la opción explícita que se describe en
[Todas tus redes en una sola conexión](#todas-tus-redes-en-una-sola-conexión-avanzado)).

### A mano

*Lista de redes → Añadir* y después *Tipo de conexión: Red a través de xBNC (bouncer)*. Rellena usuario de xBNC,
contraseña, red y dispositivo, y pon el servidor y el puerto en *Servidores*. La casilla **Línea del panel** y
la vista previa **Así conectará** también están ahí.

## Campos

| Campo | Qué poner |
|---|---|
| Servidor xBNC | Tu dominio o IP (`sudo xbncd info` en el servidor lo muestra) |
| Puerto / SSL/TLS | El puerto IRC con SSL de tu panel. Sin SSL (6667) xBNC solo acepta conexiones desde tu red local |
| Usuario y contraseña | Los mismos del panel web |
| Redes | El nombre corto de cada red en el panel (por ejemplo `ExampleNet`) |
| Dispositivo | Un nombre para este equipo; cada dispositivo tiene su propio punto de lectura e historial pendiente |
| Tu nick | El nick que xIRC muestra para ti hasta que xBNC envía el real |
| Panel web | Opcional: la dirección que abre *xBNC → Abrir el panel web*. Vacío: xIRC la busca solo (abajo) |

Las contraseñas se guardan en el almacén seguro del sistema, nunca en archivos, y nunca se muestran en el chat
ni en los registros.

## Cuando xBNC rechaza el inicio de sesión

xBNC explica el problema en la ventana del servidor y xIRC **deja de reconectar** (xBNC bloquea una dirección
tras varios inicios de sesión fallidos, y un cliente que reintenta con una contraseña errónea también cuenta).
Los mensajes habituales:

| Mensaje de xBNC | Qué hacer |
|---|---|
| `Wrong user or password (user "…")` | Usa el mismo usuario y contraseña del panel |
| `There is no network called "…" in your account. Your networks: …` | Usa uno de los nombres de la lista (el nombre corto del panel) |
| `Say which network to use in the server password…` | Tu cuenta tiene varias redes: escribe la red en la entrada |
| `"YOUR_PASSWORD" is the example…` | Escribe tu contraseña en lugar del texto de ejemplo |
| `Closing link: this port uses SSL/TLS…` | Marca SSL/TLS para ese servidor |
| `Closing link: this port only accepts connections from the local network…` | Usa el puerto con SSL desde fuera de tu red |
| `Too many failed logins from your address…` | Corrige la contraseña y espera, o pide a un administrador que desbloquee la dirección |

(xBNC muestra estos mensajes en el idioma configurado en el servidor.) Después de corregirlo, conecta otra vez
(*Conversación → Conectar*).

## Certificados autofirmados

Si instalaste xBNC con una IP, su certificado es autofirmado. xIRC nunca desactiva la verificación: te muestra
la **huella SHA-256** del certificado. Compárala con la del servidor (`sudo xbncd info` o el panel) y, si
coincide, pulsa *Confiar en este certificado*. Desde ese momento xIRC acepta exactamente ese certificado para
ese servidor y puerto, y se niega a conectar si cambia. Puedes olvidar la huella en *Editar red →
Autenticación*.

Desde tu propia red, el certificado del dominio no coincide con la IP local: conecta con el dominio, o confía
en la huella del certificado de la misma forma.

## Inicio de sesión en las redes IRC (X, Q, NickServ…)

Con xBNC, el inicio de sesión en cada red IRC (SASL, X de Undernet, Q de QuakeNet, NickServ, ocultar tu IP con
`+x`) lo hace el propio xBNC, configurado en su panel. En la pestaña *Autenticación* de xIRC no hace falta nada.

## Varios servidores, usuarios y redes: Mis xBNC

Cada conexión de xBNC es una línea del panel, `/server servidor +puerto usuario/red@dispositivo:contraseña`: un
usuario en un servidor, una red, desde un dispositivo. Puedes tener todas las que necesites —varios servidores de
xBNC, varios usuarios y varias redes en cada uno— y *xBNC → Mis xBNC…* (Ctrl+Shift+B) las muestra todas:

- Agrupadas por **cuenta**: un usuario en un servidor. Sus conexiones son las redes de ese usuario y comparten su
  contraseña (la del panel). **Contraseña…** la cambia una sola vez para todas.
- **Pegar líneas…**: pega una línea por conexión, todas las
  que tengas, mezclando servidores y usuarios. Cada línea se comprueba antes de añadir nada —hacen falta un
  servidor, una red y la contraseña— y las que tienen errores salen primero. Una línea de una conexión que ya
  existe (mismo servidor, usuario y red) la actualiza (puerto, TLS, dispositivo y contraseña) en lugar de añadir
  otra.
- **Añadir…**: el formulario de arriba, para una cuenta y sus redes.
- **Conectar**, **Desconectar**, **Editar…**, **Otra red…** (la misma cuenta, otra de sus redes),
  **Eliminar** (solo la entrada de xIRC; tu xBNC no cambia), **Estado…** y **Panel web**.

Cada entrada se llama como su red, `ExampleNet (xBNC)`. Cuando dos servidores tienen una red con el mismo nombre, la
segunda se llama como su servidor, `ExampleNet (bnc.example.org)`, para que no haya dos entradas iguales. En el
panel de redes, las entradas de xBNC muestran su nombre con una pequeña etiqueta **xBNC** en lugar del sufijo
`(xBNC)`.

El **dispositivo** es este equipo: xBNC recuerda hasta dónde ha leído cada dispositivo. No es un inicio de sesión
propio ni tiene contraseña; xIRC usa el nombre del equipo salvo que escribas otro.

### El estado de una cuenta

**Estado…** muestra la cuenta seleccionada tal como la ve tu xBNC, sin abrir el navegador: la versión de xBNC,
cuánto tiempo lleva en marcha, cuántas de sus redes están conectadas y, de cada red, su estado, el nick, los
canales, cuántos dispositivos hay conectados y su último error.

Lee el panel con un **token de API de solo lectura**: en el panel de xBNC abre *Tu cuenta → Tokens de API*, crea
uno con el alcance `read` y pégalo en *Token de API*. xIRC lo guarda en el almacén de contraseñas del sistema, uno
por cuenta, y solo puede leer: no puede cambiar nada de tu xBNC. La dirección del panel es la que xIRC encontró
(o escribiste) para *Panel web*; tiene que ser `https://`, y su certificado se verifica como cualquier otro —uno
autofirmado solo se acepta si confiaste en él para ese servidor—. **Actualizar** vuelve a leerlo.

## Todas tus redes en una sola conexión (avanzado)

Los clientes con `soju.im/bouncer-networks` pueden mostrar todas las redes de la cuenta con un solo inicio de
sesión. xIRC también: marca *Todas mis redes en una sola conexión (avanzado)* en lugar de escribir redes.
Entonces xIRC:

1. abre una conexión de control sin red y pide la lista (`BOUNCER LISTNETWORKS`);
2. abre una conexión por red, enlazada con `BOUNCER BIND` antes de terminar el registro;
3. añade o quita redes en el panel izquierdo cuando cambian en xBNC (`soju.im/bouncer-networks-notify`).

Solo en este modo pide xIRC `soju.im/bouncer-networks` al servidor; una entrada normal nunca lo pide, porque
para xBNC un inicio de sesión sin red con esa capacidad es una conexión de control.

## Historial sin duplicados

- Al entrar en un canal, xIRC pide con `CHATHISTORY AFTER` solo los mensajes posteriores al último que tiene
  guardado (o `LATEST` la primera vez).
- Al conectar pregunta con `CHATHISTORY TARGETS` qué privados tienen mensajes nuevos y los abre.
- Con `draft/event-playback` también recupera entradas, salidas, cambios de nick, temas y modos.
- Cada mensaje con `msgid` se guarda una sola vez en el historial local (SQLite), aunque xBNC lo vuelva a enviar.
- *xBNC → Recuperar historial de esta ventana…* pide más mensajes (o usa `/history 200`).

## Leído en un sitio, leído en todos

Con `draft/read-marker`, cuando lees una ventana xIRC envía `MARKREAD` con la hora del último mensaje. Si lo
lees en otro dispositivo (por ejemplo en Goguma o en el panel web), xBNC avisa a xIRC y el contador de no
leídos se pone a cero.

## El menú xBNC

| Opción | Qué hace |
|---|---|
| Estado de la conexión | `/msg *status status` |
| Mis redes | `/msg *status networks` |
| Clientes conectados | `/msg *status clients` |
| Ayuda de *status | `/msg *status help` |
| Añadir una red… | Crea una red en tu xBNC (`*status addnetwork`, o `BOUNCER ADDNETWORK` en el modo de todas las redes) y añade su entrada en xIRC |
| Recuperar historial de esta ventana… | `CHATHISTORY` o `*status playbuffer` |
| Abrir el panel web | Abre el panel en el navegador. La primera vez, si su dirección está vacía, xIRC la busca en tu servidor de xBNC: HTTPS en el puerto 443, en el 8443 (el puerto propio del panel) y en el puerto de IRC, y se queda con la primera que responde como un panel de xBNC (`/api/v1/health`), con su certificado verificado. Si ninguna responde, te pide la dirección y la recuerda |
| Wiki de xBNC | <https://xbnc.org/wiki/> |
| Mis xBNC… (Ctrl+Shift+B) | Todas tus conexiones de xBNC agrupadas por cuenta ([Mis xBNC](#varios-servidores-usuarios-y-redes-mis-xbnc)) |

Las respuestas de `*status` aparecen en su propia ventana privada.

## Subida de archivos

Si el servidor anuncia un servicio de subida (`soju.im/FILEHOST`), aparece el botón 📎 junto al campo de
escritura: sube el archivo con tu cuenta y pega el enlace en el mensaje. Si tu servidor no lo anuncia, el
botón no aparece (puedes usar DCC).

## Versiones anteriores de xIRC 1.0.0

Las compilaciones anteriores de la 1.0.0 enviaban el inicio de sesión como `usuario@dispositivo/red` y, con la
red vacía, usaban el modo de todas las redes. Ahora cada entrada necesita su red: si conectas una entrada antigua
sin red, xIRC lo indica en la ventana del servidor; escribe la red en *Editar red → General → xBNC*, o marca la
opción de todas las redes para mantener el comportamiento anterior.
