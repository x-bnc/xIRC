# Conectar a redes IRC

[English](../NETWORKS.md) · **Español**

Esta página explica cómo se conecta xIRC directamente a una red IRC (sin xBNC): servidores y TLS, las distintas
formas de iniciar sesión que usan las redes, los modos de usuario y la lista de redes conocidas. Para xBNC, ver
[XBNC.md](XBNC.md).

## Servidores, puertos y TLS

Cada red tiene una lista de servidores (*Editar red → Servidores*). xIRC los prueba en orden y rota entre ellos
al reconectar.

- **SSL/TLS** cifra la conexión. El puerto habitual es el **6697**. El certificado se verifica **siempre**
  (nombre y cadena); no se puede desactivar.
- Un servidor con certificado **autofirmado** o que no se puede verificar no se acepta sin más: xIRC se detiene
  y muestra la huella SHA-256 del certificado. Si confías en él, xIRC fija exactamente ese certificado para ese
  servidor y puerto, y rechaza la conexión si alguna vez cambia. Para un servidor firmado por tu propia CA,
  añade la CA en *Autenticación → CA de confianza extra*.
- Sin TLS (normalmente el puerto **6667**) todo viaja sin cifrar, contraseñas incluidas; xIRC te avisa en la
  ventana del servidor. Algunas redes siguen sin TLS (ver la tabla de abajo).
- Si un servidor publica una política **STS**, xIRC la recuerda y desde entonces usa TLS con ese servidor
  aunque la entrada diga otra cosa.
- **Protocolo IP**: automático (IPv6 e IPv4, el que responda antes), solo IPv4 o solo IPv6.
- **Dirección local**: en un equipo con varias direcciones puedes elegir desde cuál conectar (*Conexión →
  Dirección local*). Solo se usa sin proxy.
- **Proxy**: SOCKS5 (el proxy resuelve el nombre del servidor; funciona con Tor) o HTTP CONNECT. TLS sigue
  siendo de extremo a extremo con el servidor IRC.

Lo mismo se puede escribir: `/server irc.example.org +6697` (el `+` significa TLS) conecta a una red guardada
con ese servidor, o crea una con tu nick.

## Iniciar sesión

*Editar red → Autenticación → Método*:

| Método | Cuándo usarlo | Qué envía xIRC |
|---|---|---|
| Ninguna | Sin cuenta, o una red sin servicios | — |
| SASL PLAIN | Redes con SASL (Libera.Chat, OFTC, hackint, tilde.chat…). La mejor opción donde existe: inicias sesión antes de entrar en la red | `AUTHENTICATE PLAIN` durante el registro |
| SASL EXTERNAL | Registraste un certificado de cliente (CertFP) en la red | `AUTHENTICATE EXTERNAL` con el certificado indicado más abajo |
| NickServ (IDENTIFY) | Redes con NickServ pero sin SASL | `PRIVMSG NickServ :IDENTIFY [cuenta] contraseña` después de conectar |
| Bot de servicios | Redes cuyos servicios son un bot con su propio comando: **Q** de QuakeNet, **X** de Undernet, **AuthServ** de GameSurge | `PRIVMSG <bot> :<mensaje>` después de conectar; en el mensaje se sustituyen `{account}` y `{password}` |
| Undernet Login on Connect | Undernet: inicia sesión con X mientras conectas, antes de que nadie vea tu IP | La contraseña de servidor `<modos> <cuenta> <contraseña>`, por ejemplo `+x! cuenta contraseña` |

Notas:

- *Bot de servicios* tiene ejemplos listos: `Q@CServe.quakenet.org` con `AUTH {account} {password}`,
  `x@channels.undernet.org` con `LOGIN {account} {password}` y `AuthServ@Services.GameSurge.net` con
  `AUTH {account} {password}`. Usa la dirección completa del bot (`nick@servidor`) para que nadie pueda hacerse
  pasar por él.
- En *Undernet Login on Connect*, los **modos LoC** indican cómo iniciar sesión: `+x` oculta tu host, `!`
  significa «no conectar si X no está disponible». `+x!` es la opción más segura.
- *Contraseña del servidor* es un campo aparte, para servidores que exigen `PASS` (servidores privados, otros
  bouncers).
- Con *Desconectar si la autenticación SASL falla*, xIRC sale en lugar de conectar sin haber iniciado sesión.
- Las contraseñas se guardan en el almacén seguro del sistema (GNOME Keyring, KWallet, Administrador de
  credenciales de Windows, Llavero de macOS), nunca en el archivo de configuración, y se ocultan en los
  registros y en el chat.

## Al conectar

*Editar red → Conexión → Al conectar*:

- **Modos de usuario**: modos que se ponen en cuanto la conexión está lista, por ejemplo `+x` (ocultar tu IP en
  las redes que lo admiten) o `+iw`.
- **Esperar al inicio de sesión (o a la IP oculta) antes de entrar en los canales**: xIRC retiene las entradas
  automáticas hasta que
  - se confirma el inicio de sesión (numérico 900, o la respuesta del bot de servicios), cuando se eligió un
    método que se ejecuta después de conectar (NickServ, bot de servicios), y
  - la red confirma el host oculto (numérico 396), cuando los modos de usuario piden `+x`.

  Así tu dirección real no aparece en los canales, y los canales que exigen cuenta te dejan entrar.
- **Espera máxima del inicio de sesión**: si la confirmación no llega en ese tiempo (por ejemplo, porque la
  contraseña es incorrecta), xIRC lo indica en la ventana del servidor y entra en los canales igualmente. 0
  significa sin espera.
- *Canales y comandos* tiene los canales a los que entrar (`#canal clave` para canales con clave) y los comandos
  que se ejecutan al conectar (uno por línea, por ejemplo `/mode $nick +x`).

## Contraseñas incorrectas y bans

Si el servidor rechaza la contraseña de servidor (numérico 464) o te banea (465, K-line, G-line…), xIRC deja de
reconectar: reintentar no serviría y los intentos fallidos pueden hacer que bloqueen tu dirección. Corrige la
configuración y vuelve a conectar.

## Redes conocidas

*Lista de redes → Red conocida…* y el asistente de conexión ofrecen estas 75 redes, en orden alfabético, con su
configuración ya rellenada. Las más conocidas (Libera.Chat, OFTC, Undernet, QuakeNet, DALnet, Rizon, EFnet,
IRCnet, EsperNet, Snoonet, hackint, GameSurge, tilde.chat e IRC-Hispano) se comprobaron con las páginas de cada
red en diciembre de 2026; las demás vienen de una lista de redes IRC muy usada, con TLS donde esa lista lo
activa. Las redes cambian: si un servidor deja de funcionar, consulta la web de la red. Si una red todavía envía
el texto en una codificación antigua, xIRC lo lee con la que indica *Notas*.

| Red | Servidor | Puerto | TLS | Inicio de sesión | Notas |
|---|---|---|---|---|---|
| 2600net | irc.2600.net | 6667 | no | — |  |
| AfterNET | irc.afternet.org | 6697 | sí | SASL PLAIN |  |
| Aitvaras | irc.data.lt | 6668 | sí | — | Más servidores: irc.omicron.lt, irc.vub.lt |
| Anthrochat | irc.anthrochat.net | 6697 | sí | — |  |
| ARCNet | arcnet-irc.org | 6667 | no | — |  |
| AustNet | irc.austnet.org | 6667 | no | — |  |
| AzzurraNet | irc.azzurra.org | 6667 | no | — |  |
| Canternet | irc.canternet.org | 6697 | sí | SASL PLAIN |  |
| Chat4all | irc.chat4all.org | 6697 | sí | — |  |
| ChatJunkies | irc.chatjunkies.org | 6667 | no | — |  |
| chatpat | irc.unibg.net | 6667 | no | NickServ | Texto en cirílico (Windows-1251). Más servidores: irc.chatpat.bg |
| ChatSpike | irc.chatspike.net | 6667 | no | SASL PLAIN |  |
| DaIRC | irc.dairc.net | 6667 | no | — |  |
| DALnet | irc.dal.net | 6697 | sí | NickServ |  |
| Dark-Tou-Net | irc.d-t-net.de | 6667 | no | — |  |
| DarkMyst | irc.darkmyst.org | 6697 | sí | SASL PLAIN |  |
| darkscience | irc.darkscience.net | 6697 | sí | SASL PLAIN | Más servidores: irc.drk.sc, irc.darkscience.ws |
| DigitalIRC | irc.digitalirc.org | 6697 | sí | SASL PLAIN |  |
| DosersNET | irc.dosers.net | 6697 | sí | SASL PLAIN |  |
| EFnet | irc.efnet.org | 6667 | no | — | EFnet indica 6697 para SSL, pero sus servidores han usado certificados autofirmados: puedes pasar a 6697 con TLS y confirmar la huella |
| EnterTheGame | irc.enterthegame.com | 6667 | no | — |  |
| EntropyNet | irc.entropynet.net | 6697 | sí | SASL PLAIN |  |
| EsperNet | irc.esper.net | 6697 | sí | NickServ |  |
| EUIrc | irc.euirc.net | 6667 | no | — |  |
| EuropNet | irc.europnet.org | 6667 | no | — |  |
| FDFNet | irc.fdfnet.net | 6667 | no | — |  |
| GameSurge | irc.gamesurge.net | 6667 | no | AuthServ (`AUTH cuenta contraseña`) | Modos de usuario `+x` |
| GeekShed | irc.geekshed.net | 6697 | sí | — |  |
| German-Elite | irc.german-elite.net | 6667 | no | — | Texto de Europa occidental (Windows-1252) |
| GIMPNet | irc.gimp.org | 6667 | no | — | Más servidores: irc.gnome.org |
| GlobalGamers | irc.globalgamers.net | 6660 | sí | — |  |
| hackint | irc.hackint.org | 6697 | sí | SASL PLAIN |  |
| Hashmark | irc.hashmark.net | 6667 | no | — |  |
| ICQ-Chat | irc.icq-chat.com | 6697 | sí | SASL PLAIN |  |
| Interlinked | irc.interlinked.me | 6697 | sí | SASL PLAIN |  |
| IRC-Hispano | irc.irc-hispano.org | 6667 | no | NickServ |  |
| Irc-Nerds | irc.irc-nerds.net | 6697 | sí | SASL PLAIN |  |
| IRC4Fun | irc.irc4fun.net | 6697 | sí | SASL PLAIN |  |
| IRCnet | irc.ircnet.com | 6667 | no | — | Sin servicios de cuentas |
| IRCtoo | irc.irctoo.net | 6667 | no | — |  |
| Keyboard-Failure | irc.kbfail.net | 6667 | no | — |  |
| Libera.Chat | irc.libera.chat | 6697 | sí | SASL PLAIN |  |
| LibertaCasa | irc.liberta.casa | 6697 | sí | SASL PLAIN |  |
| LibraIRC | irc.librairc.net | 6667 | no | — |  |
| LinkNet | irc.link-net.org | 7000 | sí | — |  |
| MindForge | irc.mindforge.org | 6667 | no | SASL PLAIN |  |
| MIXXnet | irc.mixxnet.net | 6667 | no | — |  |
| Oceanius | irc.oceanius.com | 6667 | no | SASL PLAIN |  |
| OFTC | irc.oftc.net | 6697 | sí | NickServ |  |
| OtherNet | irc.othernet.org | 6667 | no | — |  |
| OzOrg | irc.oz.org | 6667 | no | — |  |
| PIK | irc.krstarica.com | 6667 | no | — |  |
| pirc.pl | irc.pirc.pl | 6697 | sí | — |  |
| PTNet | irc.ptnet.org | 6667 | no | — | Más servidores: uevora.ptnet.org, claranet.ptnet.org, sonaquela.ptnet.org, uc.ptnet.org, ipg.ptnet.org |
| QuakeNet | irc.quakenet.org | 6667 | no | Q (`AUTH cuenta contraseña`) | QuakeNet no tiene TLS. Modos de usuario `+x` |
| Rizon | irc.rizon.net | 6697 | sí | NickServ |  |
| RusNet | irc.tomsk.net | 6667 | no | — | Texto en cirílico (KOI8-R). Más servidores: irc.run.net, irc.ru, irc.lucky.net |
| Serenity-IRC | irc.serenity-irc.net | 6667 | no | — |  |
| SimosNap | irc.simosnap.com | 6697 | sí | SASL PLAIN |  |
| SlashNET | irc.slashnet.org | 6667 | no | — |  |
| Snoonet | irc.snoonet.org | 6697 | sí | NickServ |  |
| Sohbet.Net | irc.sohbet.net | 6667 | no | — | Texto en turco (Windows-1254) |
| SorceryNet | irc.sorcery.net | 6667 | no | SASL PLAIN |  |
| SpotChat | irc.spotchat.org | 6697 | sí | SASL PLAIN |  |
| Station51 | irc.station51.net | 6667 | no | — |  |
| StormBit | irc.stormbit.net | 6697 | sí | SASL PLAIN |  |
| SwiftIRC | irc.swiftirc.net | 6667 | no | — |  |
| synIRC | irc.synirc.net | 6667 | no | — |  |
| TechNet | irc.technet.chat | 6697 | sí | SASL PLAIN |  |
| Techtronix | irc.techtronix.net | 6697 | sí | SASL PLAIN |  |
| tilde.chat | irc.tilde.chat | 6697 | sí | SASL PLAIN |  |
| TripSit | irc.tripsit.me | 6697 | sí | SASL PLAIN | Más servidores: newirc.tripsit.me, coconut.tripsit.me, innsbruck.tripsit.me |
| TURLINet | irc.servx.org | 6697 | sí | — | Más servidores: i.valware.uk |
| Undernet | irc.undernet.org | 6667 | no | Login on Connect (X) | La lista de servidores de Undernet ofrece los puertos 6660–6669 y 7000 y no menciona TLS. Modos de usuario `+x` |
| Xertion | irc.xertion.org | 6697 | sí | SASL PLAIN |  |

El método de inicio de sesión de una red conocida se sugiere en *Autenticación*; solo se usa cuando lo eliges y
escribes tu contraseña. El registro del nick desde el asistente solo se ofrece en las redes con NickServ; en las
demás (Undernet, QuakeNet, GameSurge) el registro se hace en la web de la red.

Fuentes: [Libera.Chat](https://libera.chat/guides/connect), [servidores de Undernet](https://www.undernet.org/servers.php),
[Login on Connect de Undernet](https://undernet.org/loc), [ayuda de QuakeNet](https://www.quakenet.org/help),
[SSL en DALnet](https://www.dal.net/news/shownews.php?id=67), [EFnet](https://efnet.org/),
[servidores de IRCnet](https://www.ircnet.com/servers), [FAQ de EsperNet](https://esper.net/faq.php),
[nuevos usuarios de GameSurge](https://gamesurge.net/newuser/), [RFC 7194 (puerto 6697)](https://www.rfc-editor.org/rfc/rfc7194).
