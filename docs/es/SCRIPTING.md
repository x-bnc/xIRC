# Scripts en xIRC

[English](../SCRIPTING.md) · **Español**

xIRC incluye un lenguaje de scripts con alias, eventos, variables e identificadores, en el formato que usan
los scripts de IRC desde hace años, así que muchos scripts existentes funcionan con pocos cambios. Los scripts se editan en **Herramientas → Editor de scripts** (Alt+R) y se aplican al pulsar
*Guardar y aplicar*, sin reiniciar.

Los archivos están en la carpeta `scripts` de la configuración (`~/.config/xirc/scripts/` en Linux). Se cargan
todos los `.xrc` y `.mrc`. El primero, `aliases.xrc`, trae ejemplos.

## Alias

```
; alias de una línea
/j join #$$1
/op mode $chan +o $$1

; alias con bloque
alias saluda {
  if ($1 == $null) { echo -a Uso: /saluda nick | return }
  msg $chan ¡Hola $1 $+ ! Bienvenido a $chan
}

; alias como identificador: $suma(2,3) devuelve 5
alias suma { return $calc($1 + $2) }
```

- Se llaman como cualquier comando: `/saluda ana`.
- Un alias puede tener el nombre de un comando integrado y lo sustituye. Para llamar al comando original usa
  `!`: `/!join #canal`. Dentro del propio alias, su nombre siempre llama al comando integrado.
- `alias -l nombre { … }` marca un alias como local (por ahora solo documental).

## Eventos

```
on *:TEXT:!hora*:#:{ msg $chan Son las $time }
on *:TEXT:*:?:{ echo -a Privado de $nick $+ : $1- }
on *:ACTION:*baila*:#:{ describe $chan también baila }
on *:JOIN:#xirc:{ if ($nick != $me) notice $nick Bienvenido a $chan }
on *:PART:#:{ echo $chan $nick se fue }
on *:KICK:#:{ if ($knick == $me) join $chan }
on *:NICK:{ echo -a $nick ahora es $newnick }
on *:QUIT:{ echo -a $nick salió ($1-) }
on *:INVITE:#:{ echo -a $nick te invita a $chan }
on *:TOPIC:#:{ echo $chan nuevo tema: $1- }
on *:CONNECT:{ join #xirc }
on *:DISCONNECT:{ echo -s desconectado }
on *:START:{ echo -s xIRC ha arrancado }
```

Formato: `on <nivel>:<EVENTO>:<texto>:<destino>:<comandos>`.

| Parte | Valores |
|---|---|
| nivel | `*` (no se usan niveles de usuario) |
| texto | Solo en TEXT/ACTION/NOTICE: patrón con `*` y `?`, sin distinguir mayúsculas; se comparan los mensajes sin colores |
| destino | `#` cualquier canal, `?` privados, `*` todo, `#canal` o `#a,#b` |

Los eventos no saltan con tus propios mensajes. `$1-` contiene el texto del mensaje (o el motivo en
PART/KICK/QUIT).

## Instrucciones

| Instrucción | Ejemplo |
|---|---|
| `if` / `elseif` / `else` | `if ($1 isnum 1-10) { … } elseif ($1 == x) { … } else { … }` |
| `while` | `while (%i <= 5) { … }` |
| `var` (local) | `var %n = $1, %total = 0` |
| `set` / `unset` (globales, se guardan en disco) | `set %visitas 10` · `unset %temp*` |
| `inc` / `dec` | `inc %visitas` · `dec %vidas 2` |
| `return [valor]` | Termina el alias (y devuelve el valor si se usa como identificador) |
| `halt` | Detiene el script |
| `echo [-a|-s|#canal] texto` | Muestra texto local (`-a` ventana activa, `-s` ventana del servidor) |
| `timer[nombre] repeticiones segundos comando` | `timeraviso 3 60 msg #c hola` (0 repeticiones = infinito); `timeraviso off`; `timers off` |
| `noop` | Evalúa sin hacer nada |
| cualquier comando | `msg`, `notice`, `describe`, `join`, `part`, `mode`, `kick`, `topic`, `raw`… (con o sin `/`) |

Las instrucciones se separan con saltos de línea o con ` | `. Un punto delante (`.msg`) se acepta por
compatibilidad.

## Condiciones

`==` y `!=` (sin distinguir mayúsculas), `===` (distinguiendo), `<` `>` `<=` `>=` (números o texto),
`isin`, `isincs`, `iswm` (comodines), `isnum [a-b]`, `isletter`, `ison`, `isop`, `isvoice` y sus negaciones
(`!isin`…), `&&`, `||`, `!` y paréntesis. Un valor solo es falso si está vacío, es `0`, `$false` o `$null`.

## Identificadores

| Identificador | Valor |
|---|---|
| `$1` … `$N`, `$2-`, `$1-3`, `$0`, `$*` | Parámetros (`$0` = cuántos hay) |
| `$$1` | Como `$1`, pero detiene el alias si falta |
| `$nick`, `$address`, `$fulladdress`, `$host` | Quién generó el evento |
| `$chan`, `$target`, `$active` | Canal / destino / ventana actual |
| `$knick`, `$newnick` | En KICK y NICK |
| `$me`, `$network`, `$server`, `$status`, `$lag` | Tu conexión |
| `$time`, `$date`, `$ctime`, `$ticks`, `$timestamp`, `$duration(s)` | Fecha y hora |
| `$calc(expr)`, `$int`, `$abs`, `$round(n,d)`, `$sqrt`, `$rand(a,b)` | Números |
| `$len`, `$upper`, `$lower`, `$left(t,n)`, `$right(t,n)`, `$mid(t,i,n)`, `$pos(t,s)`, `$str(t,n)` | Texto |
| `$replace(t,a,b,…)`, `$remove(t,a,…)`, `$strip(t)` | Sustituir, quitar, quitar colores |
| `$gettok(t,n,c)`, `$numtok(t,c)`, `$addtok`, `$deltok`, `$istok`, `$findtok` | Tokens (`c` = código ASCII del separador, p. ej. 32 espacio, 44 coma, 46 punto) |
| `$iif(cond,sí,no)` | Condicional |
| `$chr(n)`, `$asc(c)` | Caracteres |
| `$nick(#canal,N)` / `$nick(#canal,0)` | N-ésimo usuario del canal / cuántos hay |
| `$chan(N)` / `$chan(0)` / `$chan(N).topic` | Tus canales |
| `$ison(nick,#c)`, `$isop(nick,#c)`, `$isvoice(nick,#c)` | `$true`/`$false` |
| `$var(%x)`, `$isnum(x)`, `$version`, `$null`, `$true`, `$false` | Varios |
| `$mialias(a,b)` | Llama a un alias tuyo y usa lo que devuelva con `return` |

`$+` une lo que tiene a ambos lados: `[ $+ $nick $+ ]` → `[ana]`.

## Límites y seguridad

- Cada evento o alias puede ejecutar hasta 200 000 operaciones; los bucles infinitos se detienen con un error.
- La anidación de alias está limitada a 40 niveles.
- `$calc` solo admite aritmética (no ejecuta código).
- Los mensajes que envía un script pasan por el mismo control anti-flood que los tuyos.
- Los errores se muestran en la ventana correspondiente con el archivo y la línea.

## Lo que no está disponible

Todavía no existen: niveles de usuario, ventanas personalizadas (`@ventana`), diálogos, sockets, `$read`/`write`
a archivos, hash tables ni `goto`. Para tareas que necesiten eso, usa un [plugin en Python](PLUGINS.md).

## Alias de una línea en Preferencias

*Preferencias → Alias* sigue admitiendo el formato sencillo `nombre = expansión` (con `$1`, `$1-`, `$*`,
`$nick`, `$chan`); internamente se ejecutan con el mismo motor.
