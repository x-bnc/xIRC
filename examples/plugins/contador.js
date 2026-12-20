// Plugin de ejemplo en JavaScript: cuenta los mensajes de cada canal y los muestra con /contador.
var plugin = {
  name: "contador",
  version: "1.0",
  description: "Cuenta los mensajes de cada canal (/contador)",
  permissions: ["commands", "read"]
};

var cuentas = {};

function setup(xirc) {
  cuentas = xirc.config().cuentas || {};
  xirc.hook_message(function (msg) {
    if (msg.kind === "privmsg" && msg.buffer.charAt(0) === "#") {
      var clave = msg.network + " " + msg.buffer;
      cuentas[clave] = (cuentas[clave] || 0) + 1;
    }
  });
  xirc.hook_command("contador", function (ctx, args) {
    var claves = Object.keys(cuentas).sort(function (a, b) { return cuentas[b] - cuentas[a]; });
    if (claves.length === 0) { ctx.reply("Todavía no hay mensajes contados."); return; }
    ctx.reply("Mensajes por canal desde que se cargó el plugin:");
    claves.slice(0, 10).forEach(function (k) { ctx.reply("  " + k + ": " + cuentas[k]); });
    xirc.save_config({ cuentas: cuentas });
  }, "Muestra cuántos mensajes hay en cada canal");
}
