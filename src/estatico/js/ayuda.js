/* Tinteru · asistente de ayuda. Busca entre las respuestas de la página de ayuda (window.TINTERU_AYUDA) y no inventa nada:
   si ninguna encaja lo dice y ofrece escribir a una persona. No guarda nada en el navegador ni llama a ningún servidor. */
(function (raiz) {
  "use strict";

  var PARADAS = "a al algo ante como con cual cuales cuando de del donde el ella ellos en es esta este esto la las le les lo los me mi mis muy no o para pero por que se si sin sobre su sus te tu tus un una uno y ya hay puedo quiero quisiera necesito ser son".split(" ");

  function normalizar(t) {
    return String(t).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, " ").trim();
  }
  function raizDe(p) { if (p.length > 3) p = p.replace(/s$/, ""); return p.length > 5 ? p.slice(0, 5) : p; }
  function raices(t) {
    return normalizar(t).split(" ").filter(function (p) { return p && PARADAS.indexOf(p) < 0 && (p.length > 2 || p === "ia"); }).map(raizDe);
  }

  /* Puntuación: una clave de una palabra que coincide por raíz da 2 (3 si es de una pregunta de pagos, bajas o datos),
     una palabra de la pregunta da 1, y una clave de varias palabras que aparece entera en lo escrito da 3.
     Hace falta al menos 3 puntos para responder. */
  var UMBRAL = 3;
  function puntuar(consulta, q) {
    var qn = " " + normalizar(consulta) + " ", qr = raices(consulta), pts = 0, vistos = {};
    var claves = {}; q.claves.forEach(function (c) { if (c.indexOf(" ") < 0) raices(c).forEach(function (r) { claves[r] = 1; }); });
    var preg = {}; raices(q.pregunta).forEach(function (r) { preg[r] = 1; });
    qr.forEach(function (r) {
      if (vistos[r]) return; vistos[r] = 1;
      if (claves[r]) pts += q.sensible ? 3 : 2;
      if (preg[r]) pts += 1;
    });
    q.claves.forEach(function (c) { if (c.indexOf(" ") > 0 && qn.indexOf(" " + normalizar(c) + " ") >= 0) pts += 3; });
    return pts;
  }

  /* Devuelve {entradas: [hasta 2 mejores con puntos >= UMBRAL], sensible: hay una pregunta de pagos, bajas o datos que encaja} */
  function buscar(consulta, datos) {
    var pts = datos.map(function (q) { return { q: q, p: puntuar(consulta, q) }; }).filter(function (x) { return x.p >= UMBRAL; });
    pts.sort(function (a, b) { return b.p - a.p; });
    return {
      entradas: pts.slice(0, 2).map(function (x) { return x.q; }),
      sensible: pts.some(function (x) { return x.q.sensible; })
    };
  }

  if (typeof module !== "undefined" && module.exports) { module.exports = { buscar: buscar, normalizar: normalizar }; return; }
  if (typeof document === "undefined" || !window.TINTERU_AYUDA) return;

  var datos = window.TINTERU_AYUDA, caja = document.getElementById("asistente"), res = document.getElementById("resultado"), campo = document.getElementById("duda");
  if (!caja || !res || !campo) return;
  caja.hidden = false; /* sin JavaScript, la caja no sale y quedan la lista y el formulario */

  function el(tag, clase, texto) { var e = document.createElement(tag); if (clase) e.className = clase; if (texto) e.textContent = texto; return e; }
  function aContacto(consulta) {
    return function () {
      var m = document.getElementById("s-mensaje"), f = document.getElementById("contacto");
      if (m && !m.value && consulta) m.value = "Mi duda: " + consulta;
      if (f) { f.scrollIntoView({ block: "start" }); var c = document.getElementById("s-correo"); if (c) c.focus(); }
    };
  }
  function tarjeta(q) {
    var d = el("div", "respuesta"); d.appendChild(el("h3", "", q.pregunta)); d.appendChild(el("p", "", q.respuesta));
    if (q.enlace) { var a = el("a", "", q.enlace[1] + " →"); a.href = raiz + q.enlace[0]; d.appendChild(a); }
    return d;
  }

  campo.form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var consulta = campo.value.trim();
    if (!consulta) { campo.focus(); return; }
    var r = buscar(consulta, datos);
    res.textContent = "";
    if (r.sensible) {
      res.appendChild(el("p", "aviso", "Esto lo atiende una persona, no el asistente. Escríbenos con el formulario y te contestamos por correo."));
    } else if (!r.entradas.length) {
      res.appendChild(el("p", "aviso", "No tengo una respuesta para eso en esta página, y no voy a inventarla. Mira las preguntas frecuentes de abajo o escribe a una persona."));
    } else {
      res.appendChild(el("p", "micro", r.entradas.length > 1 ? "He encontrado esto. Si no es lo que buscas, mira la segunda respuesta o escribe a una persona:" : "He encontrado esto. Si no es lo que buscas, escribe a una persona:"));
    }
    r.entradas.forEach(function (q) { res.appendChild(tarjeta(q)); });
    var b = el("button", "boton claro", "Escribir a una persona"); b.type = "button"; b.addEventListener("click", aContacto(r.entradas.length && !r.sensible ? "" : consulta));
    res.appendChild(b);
    res.focus();
  });

  /* Formulario de ayuda: se envía desde aquí y se avisa en la propia página. Sin JavaScript se envía igual. */
  var f = document.getElementById("contacto");
  if (f && /^https:/.test(f.getAttribute("action") || "") && window.fetch && window.URLSearchParams && !f.hasAttribute("data-sin-envio")) {
    f.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var b = f.querySelector("button[type=submit]"), aviso = f.querySelector(".aviso-envio");
      if (!aviso) { aviso = el("p", "aviso-envio micro"); aviso.setAttribute("role", "status"); b.insertAdjacentElement("afterend", aviso); }
      b.disabled = true; aviso.textContent = "Enviando…";
      fetch(f.action, { method: "POST", mode: "no-cors", body: new URLSearchParams(new FormData(f)) })
        .then(function () { aviso.textContent = "Enviado. Te contestamos por correo. Si en unos días no te ha llegado nada, escribe al correo de contacto del pie de la página."; f.reset(); b.disabled = false; })
        .catch(function () { b.disabled = false; aviso.textContent = "No se ha podido enviar. Comprueba la conexión y vuelve a intentarlo."; });
    });
  }
})("");
