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

/* Marcador: cuenta desde cero hasta la cifra escrita en la página (la cifra real ya está en el HTML). */
(function () {
  try {
    if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var fmt = function (n) { return String(n).replace(/\B(?=(\d{3})+$)/g, "."); };
    var obs = new IntersectionObserver(function (entradas) {
      entradas.forEach(function (e) {
        if (!e.isIntersecting) return;
        obs.unobserve(e.target);
        var fin = e.target.textContent, meta = parseInt(fin.replace(/\./g, ""), 10);
        if (!/^[\d.]+$/.test(fin) || !meta) return;
        var t0 = null, dur = 900;
        var paso = function (t) {
          if (t0 === null) t0 = t;
          var k = Math.min(1, (t - t0) / dur);
          e.target.textContent = k < 1 ? fmt(Math.round(meta * (1 - Math.pow(1 - k, 3)))) : fin;
          if (k < 1) requestAnimationFrame(paso);
        };
        e.target.setAttribute("aria-label", fin);
        requestAnimationFrame(paso);
      });
    }, { threshold: 0.6 });
    document.querySelectorAll("[data-cuenta]").forEach(function (d) { obs.observe(d); });
  } catch (e) { /* sin animación: la cifra ya está escrita */ }
})();

/* Botón pegado en móvil: se esconde cuando el formulario ya está a la vista. */
(function () {
  try {
    var b = document.querySelector("[data-pegado]"), f = document.getElementById("lista");
    if (!b || !f || !("IntersectionObserver" in window)) return;
    var zonas = [f, document.querySelector(".portada .acciones"), document.querySelector(".pie")].filter(Boolean), dentro = new Set();
    var obs = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) dentro.add(e.target); else dentro.delete(e.target); });
      b.classList.toggle("fuera", dentro.size > 0);
    }, { threshold: 0.05 });
    zonas.forEach(function (z) { obs.observe(z); });
  } catch (e) { /* sin esto, el botón se queda visible */ }
})();

/* Alta en la lista: el proveedor contesta con un texto técnico, así que el envío se hace desde aquí
   y después se lleva a la página «Revisa tu correo». Sin JavaScript, el formulario se envía igual. */
(function () {
  document.querySelectorAll("form.alta[data-gracias]").forEach(function (f) {
    if (!/^https:/.test(f.getAttribute("action") || "") || !window.fetch || !window.URLSearchParams) return;
    f.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var b = f.querySelector("button[type=submit]"), aviso = f.querySelector(".aviso-envio");
      if (!aviso) { aviso = document.createElement("p"); aviso.className = "aviso-envio micro"; aviso.setAttribute("role", "status"); b.insertAdjacentElement("afterend", aviso); }
      b.disabled = true; aviso.textContent = "Enviando…";
      fetch(f.action, { method: "POST", mode: "no-cors", body: new URLSearchParams(new FormData(f)) })
        .then(function () {
          var d = document.createElement("dialog");
          if (!d.showModal) { window.location.href = f.getAttribute("data-gracias"); return; }
          d.className = "enviado"; d.setAttribute("aria-labelledby", "t-enviado");
          var h = document.createElement("h2"); h.id = "t-enviado"; h.textContent = "Revisa tu correo para confirmar";
          var p1 = document.createElement("p"); p1.textContent = "Te hemos mandado un correo con un enlace. Púlsalo y ya estás en la lista. Si no lo pulsas, no te escribiremos.";
          var p2 = document.createElement("p"); p2.className = "micro"; p2.textContent = "Si no lo ves, mira en la carpeta de correo no deseado.";
          var c = document.createElement("button"); c.type = "button"; c.className = "boton"; c.textContent = "Entendido";
          c.addEventListener("click", function () { d.close(); });
          d.append(h, p1, p2, c); document.body.appendChild(d); d.showModal();
          aviso.textContent = "Enviado. Revisa tu correo para confirmar."; f.reset();
        })
        .catch(function () { b.disabled = false; aviso.textContent = "No se ha podido enviar. Comprueba la conexión y vuelve a intentarlo."; });
    });
  });
})();
