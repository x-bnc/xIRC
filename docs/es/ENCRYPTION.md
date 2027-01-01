# Cifrado en xIRC

[English](../ENCRYPTION.md) · **Español**

xIRC cifra en tres niveles distintos. Conviene saber qué protege cada uno.

| Qué | Protege de | Cómo |
|---|---|---|
| Conexión (TLS) | Quien espíe la red entre tu equipo y el servidor | Siempre verificado; ver [SECURITY.md](../../SECURITY.es.md) |
| Mensajes (FiSH) | Los servidores IRC, el bouncer y quien lea el tráfico | Clave compartida por canal o privado |
| Historial en disco | Quien acceda a los archivos de tu equipo | AES-256-GCM con tu contraseña de bloqueo |

## Mensajes cifrados de extremo a extremo (FiSH)

FiSH es el sistema de cifrado de mensajes más extendido en IRC. xIRC usa el mismo formato de mensaje e
intercambio de claves (DH1080) que el FiSH de otros clientes IRC y el módulo `*crypt` de xBNC.

### Con una clave compartida (canales y privados)

Todos los que vayan a leer deben tener la misma clave:

```
/setkey #canal cbc:una clave larga y difícil
/setkey ana cbc:otra clave
```

- `cbc:` (recomendado) o `ecb:` (antiguo, solo si alguien usa un cliente viejo). Sin prefijo se usa CBC.
- La clave debe tener entre 4 y 56 bytes. Se guarda en el almacén de contraseñas del sistema, nunca en la
  configuración. Si tu sistema no tiene almacén, xIRC te avisa de que la clave solo dura hasta que lo cierres.
- `/key` muestra si la ventana actual está cifrada y la **huella** de la clave (para comprobar que todos
  tenéis la misma sin decirla). `/key` en la ventana del servidor lista las conversaciones cifradas.
- `/delkey #canal` desactiva el cifrado.

### Intercambio de claves en privado (DH1080)

```
/keyx ana
```

xIRC y el cliente de ana acuerdan una clave sin enviarla. Cuando termina aparece la huella de la clave:
**compárala con ana por otro medio** (teléfono, en persona). El intercambio DH1080 no está autenticado: un
administrador malicioso podría ponerse en medio, y la huella es la forma de detectarlo.

Si otra persona inicia el intercambio contigo, xIRC lo acepta (puedes desactivarlo en *Preferencias →
Avanzado*: `fish_auto_keyx`) y te muestra la huella igualmente.

### Cómo se ve

- Los mensajes cifrados llevan un candado 🔒 delante y el nombre del canal también (🔒 #canal).
- Un mensaje que no se pudo descifrar se muestra tal cual, con el aviso «no se pudo descifrar».
- El tema del canal se descifra si está cifrado (xIRC no cifra los temas que tú pones).
- **Si una conversación está marcada como cifrada pero su clave ya no está disponible**, xIRC se niega a
  enviar el mensaje en lugar de mandarlo sin cifrar.
- Los mensajes largos se dividen antes de cifrarse para que quepan en una línea IRC.

### Lo que FiSH no protege

- Quién habla con quién, cuándo, los nicks y los nombres de los canales.
- No hay secreto hacia adelante: quien consiga la clave puede leer los mensajes antiguos que haya guardado.
- Blowfish es un cifrado antiguo. Es lo que entienden todos los clientes IRC; no hay hoy un estándar mejor que
  funcione entre clientes distintos, y xIRC no inventa uno propio.
- En tu propio equipo, los mensajes descifrados se guardan en el historial. Para protegerlos, cifra el
  historial (más abajo).

La compatibilidad con otros clientes se ha comprobado contra la especificación (formato `+OK *` / `+OK`,
alfabeto de FiSH, DH1080 con el primo estándar de 1080 bits, verificado como primo seguro) y con pruebas
automáticas de ida y vuelta; no se ha probado aún en una conversación real con otro cliente.

## Historial cifrado en el disco

*Preferencias → Seguridad → Cifrar el historial guardado en el disco*. Necesita el bloqueo con contraseña.

- El texto y el nick de cada mensaje se cifran con AES-256-GCM. La clave se deriva de tu contraseña de bloqueo
  con scrypt y nunca se guarda. Cada mensaje queda ligado a su conversación.
- Los nombres de redes y canales y las fechas no se cifran (sirven para ordenar el historial).
- Al activarlo se cifra todo lo guardado, se elimina el índice de búsqueda (contenía las palabras en claro) y se
  compacta la base de datos para no dejar restos. xIRC te ofrece borrar los registros de texto antiguos, y deja
  de escribirlos mientras el cifrado esté activo.
- La búsqueda sigue funcionando: descifra y compara (sin distinguir mayúsculas ni acentos). Es más lenta que
  con el índice: unos cientos de miles de mensajes por búsqueda como máximo.
- Al cambiar la contraseña de bloqueo, el historial se vuelve a cifrar con la nueva.
- **Si olvidas la contraseña, el historial no se puede recuperar.**
- Mientras xIRC está abierto, la clave está en memoria. El bloqueo manual (Ctrl+Alt+L) oculta la ventana pero
  no borra la clave de la memoria.
