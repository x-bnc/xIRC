"""Every numeric reply in the Modern IRC Client Protocol (https://modern.ircdocs.horse/), with the parameters
the specification gives, goes through the session: nothing may raise, nothing may vanish without a trace,
errors are shown as errors, and each line goes to the right window."""
from __future__ import annotations

import pytest

from conftest import make_session
from xirc.core import events as ev
from xirc.core.session import SERVER
from xirc.protocol.message import Message

ME = "tester"
S = ":irc.example.net"

# code -> a line as a server sends it (parameters from the specification)
SPEC = {
    "001": f"{S} 001 {ME} :Welcome to the ExampleNet Network, {ME}",
    "002": f"{S} 002 {ME} :Your host is irc.example.net, running version solanum-1.0",
    "003": f"{S} 003 {ME} :This server was created Mon Jan 1 2024",
    "004": f"{S} 004 {ME} irc.example.net solanum-1.0 DGQRSZaghilopsuwz CFILMPQSTbcefgijklmnopqrstuvz bkloveqjfI",
    "005": f"{S} 005 {ME} CHANTYPES=# PREFIX=(ov)@+ NETWORK=ExampleNet :are supported by this server",
    "010": f"{S} 010 {ME} irc2.example.net 6697 :Please use this server",
    "212": f"{S} 212 {ME} PRIVMSG 1234 56789 0",
    "219": f"{S} 219 {ME} m :End of /STATS report",
    "221": f"{S} 221 {ME} +iw",
    "242": f"{S} 242 {ME} :Server Up 10 days 2:03:04",
    "251": f"{S} 251 {ME} :There are 10 users and 200 invisible on 3 servers",
    "252": f"{S} 252 {ME} 5 :operator(s) online",
    "253": f"{S} 253 {ME} 2 :unknown connection(s)",
    "254": f"{S} 254 {ME} 120 :channels formed",
    "255": f"{S} 255 {ME} :I have 80 clients and 1 servers",
    "256": f"{S} 256 {ME} irc.example.net :Administrative info",
    "257": f"{S} 257 {ME} :Somewhere on Earth",
    "258": f"{S} 258 {ME} :Run by volunteers",
    "259": f"{S} 259 {ME} :admin@example.net",
    "263": f"{S} 263 {ME} LIST :Please wait a while and try again.",
    "265": f"{S} 265 {ME} 80 120 :Current local users 80, max 120",
    "266": f"{S} 266 {ME} 210 300 :Current global users 210, max 300",
    "276": f"{S} 276 {ME} bob :has client certificate fingerprint abc123",
    "300": f"{S} 300 {ME} :nothing",
    "301": f"{S} 301 {ME} bob :Gone fishing",
    "302": f"{S} 302 {ME} :bob=+bob@host.example",
    "305": f"{S} 305 {ME} :You are no longer marked as being away",
    "306": f"{S} 306 {ME} :You have been marked as being away",
    "307": f"{S} 307 {ME} bob :has identified for this nick",
    "311": f"{S} 311 {ME} bob bobu host.example * :Bob Example",
    "312": f"{S} 312 {ME} bob irc.example.net :Example server",
    "313": f"{S} 313 {ME} bob :is an IRC operator",
    "314": f"{S} 314 {ME} bob bobu host.example * :Bob Example",
    "315": f"{S} 315 {ME} #xirc :End of WHO list",
    "317": f"{S} 317 {ME} bob 120 1700000000 :seconds idle, signon time",
    "318": f"{S} 318 {ME} bob :End of /WHOIS list",
    "319": f"{S} 319 {ME} bob :@#xirc +#other",
    "320": f"{S} 320 {ME} bob :is a special user",
    "321": f"{S} 321 {ME} Channel :Users  Name",
    "322": f"{S} 322 {ME} #xirc 12 :The xIRC channel",
    "323": f"{S} 323 {ME} :End of /LIST",
    "324": f"{S} 324 {ME} #xirc +nt",
    "329": f"{S} 329 {ME} #xirc 1700000000",
    "330": f"{S} 330 {ME} bob bobaccount :is logged in as",
    "331": f"{S} 331 {ME} #xirc :No topic is set",
    "332": f"{S} 332 {ME} #xirc :Welcome to #xirc",
    "333": f"{S} 333 {ME} #xirc bob!bobu@host.example 1700000000",
    "336": f"{S} 336 {ME} #secret",
    "337": f"{S} 337 {ME} :End of /INVITE list",
    "338": f"{S} 338 {ME} bob 192.0.2.7 :actually using host",
    "341": f"{S} 341 {ME} bob #xirc",
    "346": f"{S} 346 {ME} #xirc *!*@friends.example bob 1700000000",
    "347": f"{S} 347 {ME} #xirc :End of Channel Invite List",
    "348": f"{S} 348 {ME} #xirc *!*@trusted.example",
    "349": f"{S} 349 {ME} #xirc :End of Channel Exception List",
    "351": f"{S} 351 {ME} solanum-1.0 irc.example.net :TS6ow",
    "352": f"{S} 352 {ME} #xirc bobu host.example irc.example.net bob H@ :0 Bob Example",
    "353": f"{S} 353 {ME} = #xirc :@{ME} +bob alice",
    "364": f"{S} 364 {ME} irc.example.net irc.example.net :0 Example server",
    "365": f"{S} 365 {ME} * :End of /LINKS list",
    "366": f"{S} 366 {ME} #xirc :End of /NAMES list",
    "367": f"{S} 367 {ME} #xirc *!*@spam.example bob 1700000000",
    "368": f"{S} 368 {ME} #xirc :End of channel ban list",
    "369": f"{S} 369 {ME} bob :End of WHOWAS",
    "371": f"{S} 371 {ME} :This server runs solanum",
    "372": f"{S} 372 {ME} :- Welcome to the server",
    "374": f"{S} 374 {ME} :End of /INFO list",
    "375": f"{S} 375 {ME} :- irc.example.net Message of the day -",
    "376": f"{S} 376 {ME} :End of /MOTD command.",
    "378": f"{S} 378 {ME} bob :is connecting from *@host.example 192.0.2.7",
    "379": f"{S} 379 {ME} bob :is using modes +iw",
    "381": f"{S} 381 {ME} :You are now an IRC operator",
    "382": f"{S} 382 {ME} ircd.conf :Rehashing",
    "391": f"{S} 391 {ME} irc.example.net 1700000000 0 :Tuesday November 14 2023 -- 22:13 +00:00",
    "400": f"{S} 400 {ME} PRIVMSG :Something went wrong",
    "401": f"{S} 401 {ME} nobody :No such nick/channel",
    "402": f"{S} 402 {ME} irc.nowhere :No such server",
    "403": f"{S} 403 {ME} #nowhere :No such channel",
    "404": f"{S} 404 {ME} #xirc :Cannot send to channel",
    "405": f"{S} 405 {ME} #many :You have joined too many channels",
    "406": f"{S} 406 {ME} ghost :There was no such nickname",
    "409": f"{S} 409 {ME} :No origin specified",
    "411": f"{S} 411 {ME} :No recipient given (PRIVMSG)",
    "412": f"{S} 412 {ME} :No text to send",
    "417": f"{S} 417 {ME} :Input line was too long",
    "421": f"{S} 421 {ME} FOO :Unknown command",
    "422": f"{S} 422 {ME} :MOTD File is missing",
    "431": f"{S} 431 {ME} :No nickname given",
    "432": f"{S} 432 {ME} b@d :Erroneous nickname",
    "433": f"{S} 433 {ME} bob :Nickname is already in use",
    "436": f"{S} 436 {ME} bob :Nickname collision KILL from bobu@host",
    "441": f"{S} 441 {ME} carol #xirc :They aren't on that channel",
    "442": f"{S} 442 {ME} #other :You're not on that channel",
    "443": f"{S} 443 {ME} bob #xirc :is already on channel",
    "451": f"{S} 451 {ME} :You have not registered",
    "461": f"{S} 461 {ME} JOIN :Not enough parameters",
    "462": f"{S} 462 {ME} :You may not reregister",
    "464": f"{S} 464 {ME} :Password incorrect",
    "465": f"{S} 465 {ME} :You are banned from this server",
    "471": f"{S} 471 {ME} #full :Cannot join channel (+l)",
    "472": f"{S} 472 {ME} Y :is unknown mode char to me",
    "473": f"{S} 473 {ME} #invite :Cannot join channel (+i)",
    "474": f"{S} 474 {ME} #banned :Cannot join channel (+b)",
    "475": f"{S} 475 {ME} #keyed :Cannot join channel (+k)",
    "476": f"{S} 476 {ME} #bad,mask :Bad Channel Mask",
    "481": f"{S} 481 {ME} :Permission Denied- You're not an IRC operator",
    "482": f"{S} 482 {ME} #xirc :You're not channel operator",
    "483": f"{S} 483 {ME} :You cant kill a server!",
    "491": f"{S} 491 {ME} :No O-lines for your host",
    "501": f"{S} 501 {ME} :Unknown MODE flag",
    "502": f"{S} 502 {ME} :Cant change mode for other users",
    "524": f"{S} 524 {ME} nothing :No help available on this topic",
    "525": f"{S} 525 {ME} #xirc :Key is not well-formed",
    "670": f"{S} 670 {ME} :STARTTLS successful, proceed with TLS handshake",
    "671": f"{S} 671 {ME} bob :is using a secure connection",
    "691": f"{S} 691 {ME} :STARTTLS failed (Wrong moon phase)",
    "696": f"{S} 696 {ME} #xirc l abc :Invalid limit mode parameter",
    "704": f"{S} 704 {ME} index :Help topics available to users:",
    "705": f"{S} 705 {ME} index :ACCEPT  ADMIN  AWAY",
    "706": f"{S} 706 {ME} index :End of /HELP.",
    "723": f"{S} 723 {ME} kline :Insufficient oper privileges.",
    "900": f"{S} 900 {ME} {ME}!u@h acct :You are now logged in as acct",
    "901": f"{S} 901 {ME} {ME}!u@h :You are now logged out",
    "902": f"{S} 902 {ME} :You must use a nick assigned to you",
    "903": f"{S} 903 {ME} :SASL authentication successful",
    "904": f"{S} 904 {ME} :SASL authentication failed",
    "905": f"{S} 905 {ME} :SASL message too long",
    "906": f"{S} 906 {ME} :SASL authentication aborted",
    "907": f"{S} 907 {ME} :You have already authenticated using SASL",
    "908": f"{S} 908 {ME} PLAIN,EXTERNAL :are available SASL mechanisms",
}

# replies whose effect is state, not a line: the list window, names, modes, ends of lists already reported
QUIET = {"005", "221", "321", "322", "323", "324", "331", "332", "346", "347", "348", "349", "353", "366",
         "367", "368", "315", "352", "433", "432", "436", "376"}     # 376 closes the MOTD: nothing to show
# errors (433/432/436 before registration pick another nick; 422 "no MOTD" is normal, not an error)
ERRORS = {code for code in SPEC if code[0] in "45" and code not in {"433", "432", "436", "422"}} | {
    "263", "691", "696", "723", "902", "904", "905", "906"}


def registered_session():
    session, rec = make_session(6697)
    session.server_name = "irc.example.net"
    session.registered = True
    session.state.nick = ME
    session._dispatch(Message.parse(f":{ME}!u@h JOIN #xirc"))
    session._dispatch(Message.parse(f"{S} 366 {ME} #xirc :End of /NAMES list"))
    rec.events.clear()
    return session, rec


def test_the_list_is_the_whole_specification():
    assert len(SPEC) == 130


@pytest.mark.parametrize("code", sorted(SPEC))
async def test_every_numeric_is_handled(code, monkeypatch):
    session, rec = registered_session()
    monkeypatch.setattr(session, "_after_motd", lambda: None)   # no automatic joins in this test
    session._dispatch(Message.parse(SPEC[code]))
    lines = rec.of(ev.ChatLine)
    if code not in QUIET:
        assert lines or rec.of(ev.WhoisResult), f"{code} produced nothing visible"
    if code in ERRORS:
        assert any(e.kind == "error" for e in lines), f"{code} is an error but is not shown as one"
    for e in lines:
        assert e.text.strip() or e.kind == "motd_end", f"{code} produced an empty line"


async def test_numerics_are_readable():
    session, rec = registered_session()
    for code in ("265", "266", "391", "329", "705", "696", "482"):
        session._dispatch(Message.parse(SPEC[code]))
    text = [e.text for e in rec.of(ev.ChatLine)]
    assert "Current local users 80, max 120" in text            # no "80 120" before the sentence
    assert "Current global users 210, max 300" in text
    assert any(t.startswith("Hora en irc.example.net: Tuesday") for t in text)
    assert any(t.startswith("Canal #xirc creado el ") for t in text)
    help_line = next(e for e in rec.of(ev.ChatLine) if e.text == "ACCEPT  ADMIN  AWAY")
    assert help_line.kind == "help"                             # fixed width: server help is laid out in columns
    invalid = next(e for e in rec.of(ev.ChatLine) if "Invalid limit" in e.text)
    assert invalid.key == "#xirc" and "l abc" in invalid.text
    not_op = next(e for e in rec.of(ev.ChatLine) if "not channel operator" in e.text)
    assert not_op.key == "#xirc" and not_op.kind == "error"     # in the channel's window, not the active one


async def test_server_introduction_is_one_block(monkeypatch):
    """From connecting until xIRC joins the channels, the server's lines are one block: numerics, the MOTD,
    and the server notices that come in between or right after it (Undernet sends several)."""
    session, rec = registered_session()
    monkeypatch.setattr(session, "send", lambda *a, **k: None)
    session._intro = f"{session.id}:1"
    lines = [SPEC[c] for c in ("002", "003", "004", "251", "252", "253", "254", "255", "265", "266")]
    lines += [f"{S} NOTICE {ME} :Highest connection count: 6795 (6795 clients)", SPEC["375"], SPEC["372"],
              SPEC["376"], f"{S} NOTICE {ME} :on 1 ca 1(4) ft 10(10)"]
    monkeypatch.setattr(session, "_after_motd", session._autojoin)     # joins right after the MOTD
    for line in lines:
        session._dispatch(Message.parse(line))
    session._close_intro(f"{session.id}:1")                            # what the 2 s timer does
    intro = [e for e in rec.of(ev.ChatLine) if e.key == SERVER]
    assert intro[-1].kind == "motd_end" and {e.kind for e in intro[:-1]} == {"motd"}
    assert {e.block for e in intro} == {f"{session.id}:1"}
    session._dispatch(Message.parse(f"{S} NOTICE {ME} :a notice later on"))
    assert rec.of(ev.ChatLine)[-1].kind == "notice"                   # after the introduction: shown


async def test_no_cap_end_to_a_server_without_ircv3(monkeypatch):
    """ircu (Undernet) never answers CAP LS: a CAP END after registering only earns "421 CAP Unknown command"."""
    session, rec = registered_session()
    written = []
    monkeypatch.setattr(session, "_write_now", lambda line: written.append(line))
    session.registered = False
    session._cap_negotiating = True
    session._cap_answered = False
    session._dispatch(Message.parse(SPEC["001"]))
    assert not any(w.startswith("CAP END") for w in written)
    assert not [e for e in rec.of(ev.ChatLine) if e.kind == "error"]
    # and a server that does answer 421 to CAP: not an error either
    session._dispatch(Message.parse(f"{S} 421 {ME} CAP :Unknown command"))
    assert not [e for e in rec.of(ev.ChatLine) if e.kind == "error"]


async def test_hidden_host_is_awaited_only_when_logging_in(monkeypatch):
    """+x hides the address only of users logged in (X on Undernet, Q on QuakeNet): without a login there is
    nothing to wait for, and xIRC joins the channels at once."""
    session, rec = registered_session()
    monkeypatch.setattr(session, "send", lambda *a, **k: None)
    joined = []
    monkeypatch.setattr(session, "_autojoin", lambda: joined.append(True))
    session.config.user_modes = "+x"
    session.config.wait_for_login = True
    session.config.auth_method = "none"
    session._post_connect_done = False
    session._after_motd()
    assert joined and not session._wait_host
    assert not [e for e in rec.of(ev.ChatLine) if "IP oculta" in e.text]


async def test_account_follows_logged_in_and_out():
    session, rec = registered_session()
    session._dispatch(Message.parse(SPEC["900"]))
    assert session.state.account == "acct"
    session._dispatch(Message.parse(SPEC["901"]))
    assert session.state.account is None


def _version_reply(session, monkeypatch):
    sent = []
    monkeypatch.setattr(session, "send", lambda *args, **kw: sent.append(args))
    session._dispatch(Message.parse(f":bob!b@host.example PRIVMSG {ME} :\x01VERSION\x01"))
    return next(a[-1] for a in sent if a[0] == "NOTICE")


async def test_version_alone_shows_xircs_site(monkeypatch):
    from xirc import WEBSITE
    session, _rec = registered_session()
    session.behind_xbnc = False
    assert _version_reply(session, monkeypatch).endswith(f" - {WEBSITE}\x01")


async def test_version_through_xbnc_leaves_the_site_to_xbnc(monkeypatch):
    session, _rec = registered_session()
    session.behind_xbnc = False
    # any entry, even a plain one: xBNC is recognised by its own messages (*status!xbnc@…)
    session._dispatch(Message.parse(f":*status!xbnc@bnc.example.com NOTICE {ME} :xBNC v9.8.7 - https://bnc.example"))
    reply = _version_reply(session, monkeypatch)
    # xIRC's site is left out; xBNC's version and site are the ones xBNC announced (nothing written in xIRC)
    assert reply.startswith("\x01VERSION xIRC ") and reply.endswith(" via xBNC 9.8.7 - https://bnc.example\x01")
    from xirc import WEBSITE
    assert WEBSITE not in reply


async def test_version_through_an_xbnc_that_did_not_introduce_itself(monkeypatch):
    session, _rec = registered_session()
    session.behind_xbnc, session.xbnc_brand = True, None
    reply = _version_reply(session, monkeypatch)
    assert "http" not in reply and "via" not in reply


async def test_profile_pictures_follow_metadata(monkeypatch):
    """IRCv3 metadata "avatar": METADATA, 761 and 766 set and remove it, it follows nick changes, and only
    https pictures are kept."""
    session, rec = registered_session()
    session._dispatch(Message.parse(f"{S} METADATA ana avatar * :https://pics.example/ana.png"))
    session._dispatch(Message.parse(f"{S} 761 {ME} bob avatar * :https://pics.example/{{size}}/bob.png"))
    session._dispatch(Message.parse(f"{S} METADATA eve avatar * :http://plain.example/eve.png"))
    assert session.avatars == {"ana": "https://pics.example/ana.png", "bob": "https://pics.example/{size}/bob.png"}
    session._dispatch(Message.parse(":ana!u@h NICK anabel"))
    assert session.avatars.get("anabel") == "https://pics.example/ana.png" and "ana" not in session.avatars
    session._dispatch(Message.parse(f"{S} 766 {ME} bob avatar :key not set"))
    assert "bob" not in session.avatars
    changes = [(e.nick, e.url) for e in rec.of(ev.AvatarChanged)]
    assert ("anabel", "https://pics.example/ana.png") in changes and ("bob", "") in changes
    assert not any(n == "eve" and u for n, u in changes)


async def test_own_picture_is_published_only_where_shared(monkeypatch):
    session, _rec = registered_session()
    sent = []
    monkeypatch.setattr(session, "send", lambda *a, **k: sent.append(a))
    session.prefs.avatar_url = "https://pics.example/me.png"
    session.caps_enabled.discard("draft/metadata-2")
    session.publish_avatar()
    assert not sent                                       # the network does not share pictures
    session.caps_enabled.add("draft/metadata-2")
    session.publish_avatar()
    assert sent == [("METADATA", "*", "SET", "avatar", "https://pics.example/me.png")]
    session.prefs.avatar_url = ""
    session.publish_avatar()
    assert sent[-1] == ("METADATA", "*", "SET", "avatar")  # removed
