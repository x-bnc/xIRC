"""The mIRC-style scripting language."""
import asyncio

import pytest

from conftest import make_session
from fake_server import FakeServer
from xirc.config.settings import Config
from xirc.core import events as ev
from xirc.core.commands import CommandError, CommandProcessor, run_line
from xirc.core.events import ConnState
from xirc.core.filters import IgnoreList
from xirc.core.mscript import ScriptEngine, ScriptError, parse_script, safe_calc, split_statements, wildmatch


class M:
    def __init__(self, tmp=None):
        self.config = Config()
        self.prefs = self.config.preferences
        self.ignores = IgnoreList([])
        self.commands = CommandProcessor(self)
        self.scripts = ScriptEngine(self, tmp)

    def save_config(self):
        pass


def engine(text: str):
    m = M()
    out = []
    m.scripts.output = lambda n, k, t: out.append(t)
    errors = m.scripts.load_text(text)
    assert errors == []
    return m.scripts, out


def run(e, name, args=""):
    return e.run_alias(None, "", name, args)


def test_parse_definitions_and_errors():
    sc = parse_script("""
; comentario
/j join #$$1
alias -l privado { return secreto }
on *:TEXT:!hola*:#:{ msg $chan hola }
on *:CONNECT:{ echo -s conectado }
""")
    assert set(sc.aliases) == {"j", "privado"} and sc.aliases["privado"].local
    assert [(h.event, h.match, h.target) for h in sc.events] == [("TEXT", "!hola*", "#"), ("CONNECT", "*", "*")]
    bad = parse_script("alias roto {\n echo sin cerrar\n")
    assert bad.errors and "llave" in bad.errors[0]
    assert parse_script("on *:VOLAR:{ x }").errors


def test_variables_loops_conditions():
    e, out = engine("""
alias t {
  var %i = 1, %s
  while (%i <= 4) {
    var %s = %s $+ %i
    inc %i
  }
  echo %s
  if ($1 == hola && $2 != $null) { echo dos } elseif ($1 isnum 1-9) { echo digito } else { echo otro }
  if (!$1) echo vacio
  set %contador 7
  inc %contador 3
  echo %contador
}
""")
    run(e, "t", "hola mundo")
    run(e, "t", "5")
    run(e, "t", "")
    assert out == ["1234", "dos", "10", "1234", "digito", "10", "1234", "otro", "vacio", "10"]
    assert e.globals["%contador"] == "10"


def test_identifiers():
    e, out = engine("""
alias suma { return $calc($1 + $2) }
alias t {
  echo $suma(2,3) $calc(2^10 / 4) $upper(ñandú) $len(hola) $left(abcdef,2) $right(abcdef,3) $mid(abcdef,2,3)
  echo $gettok(a.b.c.d,2-3,46) $numtok(a b c,32) $replace(Hola Mundo,mundo,xIRC) $iif($1 == x,si,no) $chr(65)$asc(B)
  echo $1- | echo $2 | echo $0 | echo [ $+ $3 $+ ] | echo $remove(banana,a) $istok(a b c,b,32) $str(ab,3)
}
""")
    run(e, "t", "x y z")
    assert out == ["5 256 ÑANDÚ 4 ab def bcd", "b.c 3 Hola xIRC si A66", "x y z", "y", "3", "[z]", "bnn $true ababab"]


def test_required_param_halts_and_unknown_identifier():
    e, out = engine("alias t { echo antes | echo $$1 | echo nunca }\nalias u { echo $noexiste(1) }")
    run(e, "t", "")
    assert out == ["antes"]
    with pytest.raises(ScriptError):
        run(e, "u")


def test_infinite_loop_protection():
    e, _ = engine("alias loop { while (1) { noop } }")
    with pytest.raises(ScriptError):
        run(e, "loop")


def test_safe_calc():
    assert safe_calc("(2+3)*4") == "20"
    assert safe_calc("7/2") == "3.5"
    assert safe_calc("1/0") == "0"
    for bad in ("__import__('os')", "2**1000", "a+1"):
        with pytest.raises(ScriptError):
            safe_calc(bad)


def test_helpers():
    assert wildmatch("*hola*", "Dijo HOLA a todos")
    assert not wildmatch("!cmd", "!cmd2")
    assert split_statements("echo a | echo b\nif (x) { echo c | echo d }") == ["echo a", "echo b", "if (x) { echo c | echo d }"]


def test_variables_persist(tmp_path):
    m = M(tmp_path)
    m.scripts.load_text("alias t { set %visitas $calc(%visitas + 1) }")
    m.scripts.run_alias(None, "", "t", "")
    m.scripts.run_alias(None, "", "t", "")
    again = ScriptEngine(M(), tmp_path)
    assert again.globals["%visitas"] == "2"


async def test_aliases_and_events_on_a_real_session(tmp_path):
    srv = await FakeServer(caps={"echo-message": "", "multi-prefix": ""}).start()
    s, rec = make_session(srv.port, autojoin=["#s"])
    m = M(tmp_path)
    s.raw_hooks.append(m.scripts.on_raw)
    s.command_runner = lambda sess, key, line: run_line(m.commands, sess, key, line)
    errors = m.scripts.load_text("""
alias saluda {
  if ($1 == $null) { echo -a Uso: /saluda nick | return }
  msg $chan ¡Hola $1 $+ !
}
alias j join #$$1
on *:TEXT:!hora*:#:{ msg $chan Son las $time }
on *:TEXT:*:?:{ notice $nick recibido: $1- }
on *:JOIN:#s:{ if ($nick != $me) msg $chan Bienvenido $nick }
""")
    assert errors == []
    s.start()
    await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED)
    await rec.wait(lambda e: isinstance(e, ev.UserListChanged) and e.users)
    m.commands.execute(s, "#s", "/saluda ana")
    await srv.wait_for("PRIVMSG #s :¡Hola ana!")
    m.commands.execute(s, "#s", "/j otro")
    await srv.wait_for("JOIN #otro")
    m.commands.execute(s, "#s", "/saluda")
    assert any("Uso: /saluda nick" in l.text for l in rec.lines())
    await srv.send(":pepe!p@h PRIVMSG #s :!hora por favor")
    await srv.wait_for("PRIVMSG #s :Son las")
    await srv.send(":pepe!p@h PRIVMSG tester :hola privado")
    await srv.wait_for("NOTICE pepe :recibido: hola privado")
    await srv.send(":nuevo!n@h JOIN #s")
    await srv.wait_for("PRIVMSG #s :Bienvenido nuevo")
    # !command forces the built-in even when an alias with the same name exists
    m.scripts.load_text("alias part { echo no salgo }")
    m.commands.execute(s, "#s", "/!part #s")
    await srv.wait_for("PART #s")
    await s.disconnect()
    await srv.stop()


async def test_script_timer(tmp_path):
    srv = await FakeServer(caps=None).start()
    s, rec = make_session(srv.port)
    m = M(tmp_path)
    s.start()
    await rec.wait(lambda e: isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTED)
    m.scripts.load_text("alias t { timerpin 2 0.1 raw PING :tick }")
    m.scripts.run_alias(s, "", "t", "")
    await srv.wait_for("PING tick")
    await asyncio.sleep(0.35)
    assert srv.count("PING tick") == 2 and "pin" not in m.scripts.timers
    await s.disconnect()
    await srv.stop()


def test_default_script_is_valid(tmp_path):
    m = M(tmp_path / "scripts")
    m.scripts.ensure_default()
    assert m.scripts.reload() == []
    assert {"j", "saluda", "suma"} <= set(m.scripts.aliases)
    assert m.scripts.run_alias(None, "", "suma", "2 40", isid=True) == "42"


def test_alias_command_errors_are_reported():
    m = M()
    m.scripts.load_text("alias t { echo $bad( }")
    with pytest.raises(CommandError):
        s, _ = make_session(1)
        m.commands.execute(s, "", "/t")
