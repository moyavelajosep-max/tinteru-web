/* Tinteru · único script. No guarda nada en el navegador ni llama a ningún servidor.
   Copia en el campo oculto «origen» el utm_source del enlace por el que has llegado, si lo hay. */
(function () {
  try {
    var p = new URLSearchParams(window.location.search);
    var origen = [p.get("utm_source"), p.get("utm_medium"), p.get("utm_campaign")].filter(Boolean).join("|").slice(0, 80);
    if (!origen) return;
    document.querySelectorAll("input[data-origen]").forEach(function (c) { c.value = origen; });
  } catch (e) { /* sin origen: no pasa nada */ }
})();
