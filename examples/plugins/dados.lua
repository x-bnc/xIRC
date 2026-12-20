-- Plugin de ejemplo en Lua: /dados [caras] y responde a «!dados» en los canales.
plugin = {
  name = "dados",
  version = "1.0",
  description = "Tira un dado: /dados 20 o «!dados» en un canal",
  permissions = {"commands", "read", "send"},
}

local function tirar(caras)
  caras = tonumber(caras) or 6
  if caras < 2 or caras > 1000 then caras = 6 end
  return math.random(1, caras), caras
end

function setup(xirc)
  xirc.hook_command("dados", function(ctx, args)
    local n, caras = tirar(args)
    ctx.reply("🎲 " .. n .. " (d" .. caras .. ")")
  end, "Tira un dado: /dados [caras]")

  xirc.hook_message(function(msg)
    if msg.kind == "privmsg" and not msg.self_msg and msg.buffer:sub(1, 1) == "#" then
      local caras = msg.text:match("^!dados%s*(%d*)")
      if caras then
        local n, c = tirar(caras)
        xirc.say(msg.network_id, msg.buffer, msg.nick .. " saca un " .. n .. " (d" .. c .. ")")
      end
    end
  end)
end
