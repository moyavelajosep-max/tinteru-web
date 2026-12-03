// Prueba del asistente de ayuda (src/estatico/js/ayuda.js) con los casos de casos_asistente.json.
// Uso: node pruebas/asistente.js   (sale con código 1 si algún caso falla)
const fs = require("fs"), path = require("path"), vm = require("vm");
const aqui = path.resolve(__dirname, "..");
const datos = JSON.parse(fs.readFileSync(path.join(aqui, "src", "ayuda.json"), "utf8"));
const casos = JSON.parse(fs.readFileSync(path.join(__dirname, "casos_asistente.json"), "utf8"));
const { buscar } = require(path.join(aqui, "src", "estatico", "js", "ayuda.js"));
let pasos = 0, fallos = 0;
function paso(nombre, ok, detalle) { pasos++; if (!ok) fallos++; console.log((ok ? "OK    " : "FALLO ") + nombre + (!ok && detalle ? " · " + detalle : "")); }

for (const [consulta, id] of casos.responde) {
  const r = buscar(consulta, datos);
  paso("responde «" + consulta + "» → " + id, r.entradas.length > 0 && r.entradas[0].id === id, "devuelve " + r.entradas.map(e => e.id).join(","));
}
for (const consulta of casos.ninguna) {
  const r = buscar(consulta, datos);
  paso("no inventa para «" + consulta + "»", r.entradas.length === 0, "devuelve " + r.entradas.map(e => e.id).join(","));
}
for (const consulta of casos.sensible) {
  const r = buscar(consulta, datos);
  paso("manda a una persona: «" + consulta + "»", r.sensible === true, "sensible=" + r.sensible + " entradas=" + r.entradas.map(e => e.id).join(","));
}
// Casos que DEBEN fallar: sin las claves de las entradas sensibles, el control no puede detectarlas.
const sinSensibles = datos.map(q => q.sensible ? Object.assign({}, q, { claves: ["xxxxx", "yyyyy", "zzzzz", "wwwww", "vvvvv"] }) : q);
paso("debe fallar: sin claves de pagos y bajas, «dadme de baja» ya no se detecta", buscar("dadme de baja de la lista", sinSensibles).sensible === false);
paso("debe fallar: una pregunta ajena sí se responde si se afloja el control (umbral 0)", (() => { const m = require("module"); const src = fs.readFileSync(path.join(aqui, "src", "estatico", "js", "ayuda.js"), "utf8").replace("var UMBRAL = 3;", "var UMBRAL = 0;"); const mod = new m(); mod._compile(src, "ayuda_floja.js"); return mod.exports.buscar("cuál es la capital de Francia", datos).entradas.length > 0; })());
console.log(`\n${pasos} pasos, ${fallos} fallos`);
process.exit(fallos ? 1 : 0);
