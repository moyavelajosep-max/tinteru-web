#!/usr/bin/env python3
"""Construye la web de Tinteru (estática, sin dependencias) y la comprueba.

Uso:  python3 construir.py [--src src] [--config sitio.config.json] [--out docs]

Lee las páginas de src/paginas/*.html (cabecera «clave: valor» hasta una línea «---») y las
landings por materia de src/materias.json, las viste con la plantilla, copia src/estatico/
y pasa los CONTROLES. Si un control falla, termina con código 1 y no toca la carpeta de salida.

Marcadores en las páginas:
  {{clave}}                 dato de sitio.config.json (p. ej. {{lema}}, {{titular.correo}})
  {{SI:clave}}…{{FIN}}      el bloque solo sale si el dato tiene valor
  {{NO:clave}}…{{FIN}}      el bloque solo sale si el dato está vacío
  {{PARCIAL:nombre}}        incluye src/parciales/nombre.html
  {{FORMULARIO:tipo}}       formulario de lista (general | docentes | opos | materia:<id>)
  [[P: texto]]              pendiente visible en modo borrador; en modo publicado, error
  <!-- ... -->              comentarios de evidencia: no salen en la web
"""
import argparse
import html
import json
import re
import shutil
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

AQUI = Path(__file__).resolve().parent

# Palabras que la marca no usa (brand-profile.md, «Palabras prohibidas»), y promesas del sector.
PROHIBIDAS = [
    r"ahorr\w+", r"en segundos", r"en minutos", r"revolucionari\w+", r"m[aá]gic\w+", r"garanti[zc]\w+", r"garant[ií]a\w*",
    r"100 ?%", r"sin errores", r"cero errores", r"sin fallos", r"\boficial\w*", r"\b(el|la|los|las) mejor(es)?\b",
    r"\b[uú]nic[oa]s?\b", r"\baprueb\w+", r"\baprob\w+", r"cumple\w* (con )?el rgpd", r"consigue tu plaza",
    r"docentes (ya )?lo usan", r"testimoni\w+", r"corrige tus", r"\bevalúa\b", r"recomendad\w+",
    r"autorizad\w+", r"piensa por ti", r"mitad de(l)? tiempo", r"más rápido", r"€ ?(al|/) ?mes", r"€ ?(al|por) (año|curso)",
    r"\d+ (docentes|profesores|profes|centros|opositores)\b", r"corrige (los|tus|sus)", r"\bpone(r)? (la )?nota\b", r"asegurad\w+",
    r"Real Decreto|\bRD \d|\bDecreto \d|\bLey \d|\bOrden \w+/\d", r"\bpiloto\b", r"\bplaza (segura|fija)\b", r"horas (a la|por) semana", r"\bl[ií]der(es)?\b", r"\bn\.?º ?1\b", r"#1\b",
]
VACIAS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Fallo(Exception):
    pass


def dato(cfg, clave):
    v = cfg
    for parte in clave.split("."):
        if not isinstance(v, dict) or parte not in v:
            raise Fallo(f"marcador {{{{{clave}}}}} sin dato en la configuración")
        v = v[parte]
    return v


PENDIENTES_TITULAR = {
    "titular.nombre": "nombre y apellidos del titular",
    "titular.nif": "NIF",
    "titular.domicilio": "domicilio profesional",
    "titular.correo": "correo de contacto",
    "formulario.proveedor": "proveedor de correo",
    "soporte.proveedor": "servicio que envía el formulario de ayuda al correo del titular",
}


def leer_pagina(nombre, texto):
    cab, _, cuerpo = texto.partition("\n---\n")
    meta = {}
    for linea in cab.splitlines():
        if ":" in linea:
            k, v = linea.split(":", 1)
            meta[k.strip()] = v.strip()
    for k in ("titulo", "descripcion", "plantilla"):
        if k not in meta:
            raise Fallo(f"{nombre}: falta «{k}» en la cabecera")
    meta["archivo"] = nombre
    return meta, cuerpo


LOGO = ('<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false"><rect width="64" height="64" rx="13" fill="#1c3fc0"/>'
        '<path d="M32 11c7 10 13 17 13 25a13 13 0 0 1-26 0c0-8 6-15 13-25z" fill="#fff"/>'
        '<path d="M25.5 37.5l4.6 4.6 8.6-9.6" fill="none" stroke="#0a7350" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>')

MATERIAS_FORM = [("ayf", "Administración y Finanzas (FP)"), ("economia", "Economía de la Empresa"), ("matematicas", "Matemáticas"),
                 ("fyq", "Física y Química"), ("ingles", "Inglés"), ("tecnologia", "Tecnología"), ("otra", "Otra materia")]


def formulario(cfg, tipo, raiz):
    f = cfg["formulario"]
    activo = bool(f["action"]) and f.get("activo", True)
    extra = f.get("campos_extra", True)
    e = html.escape
    materia = None
    if tipo.startswith("materia:"):
        materia, tipo = tipo.split(":", 1)[1], "docentes"
    titulos = {"general": "Apúntate a la lista de espera", "docentes": "Apúntate a la lista de docentes", "opos": "Apúntate a la lista de opositores"}
    if materia:
        titulos["docentes"] = "Apúntate a la lista de " + dict(MATERIAS_FORM)[materia].replace(" (FP)", "")
    p = [f'<form class="alta" action="{e(f["action"]) if f["action"] else "#"}" method="post" aria-labelledby="lista-f" data-gracias="{raiz}gracias.html">',
         f'<h3 id="lista-f">{titulos[tipo]}</h3>']
    if not f["action"]:
        p.append('<p class="rotulo">[[P: el formulario todavía no envía nada; falta conectar el proveedor de correo]]</p>')
    elif not activo:
        p.append('<p class="rotulo">[[P: formulario conectado al proveedor pero desactivado: falta activar la doble confirmación y hacer la prueba de alta]]</p>')
    p.append(f'<label for="correo">Tu correo</label><input id="correo" name="{e(f["campo_correo"])}" type="email" autocomplete="email" required>')
    if not extra:
        pass
    elif tipo == "general":
        p.append(f'<label for="interes">¿Qué te interesa?</label><select id="interes" name="{e(f["campo_interes"])}" required>'
                 '<option value="">Elige una opción</option><option value="docentes">1 · Doy clase (Tinteru Docentes)</option>'
                 '<option value="opos">2 · Preparo oposiciones (Tinteru Opos)</option><option value="ambos">3 · Las dos cosas</option></select>')
    else:
        p.append(f'<input type="hidden" name="{e(f["campo_interes"])}" value="{tipo}">')
    if not extra:
        pass
    elif materia:
        p.append(f'<input type="hidden" name="{e(f["campo_especialidad"])}" value="{e(materia)}">')
    elif tipo == "docentes":
        ops = "".join(f'<option value="{k}">{i} · {t}</option>' for i, (k, t) in enumerate(MATERIAS_FORM, 1))
        p.append(f'<label for="esp">¿Qué materia das?</label><select id="esp" name="{e(f["campo_especialidad"])}" required>'
                 f'<option value="">Elige una opción</option>{ops}</select>')
    elif tipo == "opos":
        p.append(f'<label for="esp">¿Qué especialidad preparas? <span class="opcional">(opcional)</span></label>'
                 f'<input id="esp" name="{e(f["campo_especialidad"])}" type="text" maxlength="60" autocomplete="off">')
        p.append(f'<label for="cuesta">¿Qué parte de la oposición te cuesta más? <span class="opcional">(opcional)</span></label>'
                 f'<input id="cuesta" name="{e(f["campo_comentario"])}" type="text" maxlength="200" autocomplete="off">')
    if extra:
        p.append(f'<input type="hidden" name="{e(f["campo_origen"])}" value="" data-origen>')
    for k, v in f.get("ocultos", {}).items():
        p.append(f'<input type="hidden" name="{e(k)}" value="{e(v)}">')
    p.append(f'<div class="trampa" aria-hidden="true"><label for="web2">No rellenes este campo</label><input id="web2" name="{e(f.get("campo_trampa", "web2"))}" type="text" tabindex="-1" autocomplete="off"></div>')
    avisos = {
        "general": "Quiero que Tinteru me avise por correo cuando abra la versión de prueba y me mande las notas del cuaderno de pruebas.",
        "docentes": "Quiero que Tinteru me avise por correo cuando abra la versión de prueba de mi materia y me mande las notas del cuaderno de pruebas.",
        "opos": "Quiero que Tinteru me escriba por correo para contarme qué decide hacer con Tinteru Opos.",
    }
    segunda = "" if tipo == "opos" or not extra else (f'<label class="casilla"><input type="checkbox" name="{e(f["campo_ofertas"])}" value="si"> '
                                          '<span>Avísame también cuando haya plazas de prueba. <span class="opcional">(opcional)</span></span></label>')
    p.append('<fieldset><legend>Qué quieres recibir</legend>'
             f'<label class="casilla"><input type="checkbox" name="{e(f["campo_consentimiento"])}" value="si" required> <span>{avisos[tipo]} <span class="opcional">(necesaria para apuntarte)</span></span></label>'
             f'{segunda}</fieldset>')
    p.append(f'<button class="boton" type="submit"{"" if activo else " disabled"}>{"Avísame de lo que se decida" if tipo == "opos" else "Avísame cuando abra la prueba"}</button>')
    cierre = "Sin ofertas de cursos ni de temarios." if tipo == "opos" else "No se cede ni se vende y no lleva publicidad de terceros."
    p.append('<p class="micro">Te llegará un correo para <strong>confirmar</strong>. Los primeros ocho días recibirás tres correos cortos de bienvenida; después, como mucho uno cada dos semanas. Te das de baja desde cualquiera de ellos. '
             f'Solo te pedimos el correo. {cierre}</p>')
    if tipo == "opos":
        p[-1] = ('<p class="micro">Te llegará un correo para <strong>confirmar</strong>. Después te escribiremos solo cuando haya algo que contar, como mucho cada dos semanas, '
                 'y te das de baja desde cualquier correo. Solo te pedimos el correo. Sin ofertas de cursos ni de temarios.</p>')
    capa = ('<p class="capa"><strong>Protección de datos, en corto.</strong> Responsable: {{titular.nombre}} (Tinteru). '
            'Para qué: escribirte lo que hayas marcado. Base: tu consentimiento, que puedes retirar cuando quieras. '
            'Quién más los trata: el proveedor de correo ({{formulario.proveedor}}), por encargo nuestro. '
            f'Tus derechos (acceso, rectificación, supresión y otros): {{{{titular.correo}}}}. Más detalle en la <a href="{raiz}privacidad.html">política de privacidad</a>.')
    if not cfg.get("legal_revisado"):
        capa += ' [[P: texto de la capa informativa, para el abogado]]'
    p.append(capa + '</p></form>')
    return "\n".join(p)


def cargar_ayuda(src):
    f = src / "ayuda.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []


def ayuda_lista(src, raiz):
    """Preguntas frecuentes agrupadas por categoría, desde src/ayuda.json (la misma fuente que usa el asistente)."""
    e = html.escape
    out, actual = [], None
    for q in cargar_ayuda(src):
        if q["categoria"] != actual:
            if actual is not None:
                out.append("</div>")
            actual = q["categoria"]
            out.append(f'<h3>{e(actual)}</h3><div class="preguntas">')
        enlace = ""
        if q.get("enlace"):
            enlace = f' <a href="{raiz}{e(q["enlace"][0])}">{e(q["enlace"][1])} →</a>'
        pend = f' [[P: {q["pendiente"]}]]' if q.get("pendiente") else ""
        out.append(f'<details id="p-{e(q["id"])}"><summary>{e(q["pregunta"])}</summary><div><p>{e(q["respuesta"])}{pend}{enlace}</p></div></details>')
    if actual is not None:
        out.append("</div>")
    return "\n".join(out)


def datos_asistente(src):
    """Contenido del asistente: exactamente las respuestas de la página, nada más."""
    d = [{"id": q["id"], "pregunta": q["pregunta"], "respuesta": q["respuesta"], "claves": q["claves"],
          "sensible": bool(q.get("sensible")), "enlace": q.get("enlace")} for q in cargar_ayuda(src)]
    return "window.TINTERU_AYUDA = " + json.dumps(d, ensure_ascii=False, indent=1) + ";\n"


def formulario_soporte(cfg, raiz):
    s = cfg["soporte"]
    e = html.escape
    p = [f'<form class="alta soporte" id="contacto" action="{e(s["action"]) if s["action"] else "#"}" method="post" aria-labelledby="t-contacto"'
         f'{" data-sin-envio" if not (s["action"] and s.get("activo")) else ""}>',
         '<h3 id="t-contacto">Escribe a una persona</h3>',
         '<p class="micro">Te contestamos por correo. Pagos, bajas y datos personales los atiende siempre una persona.</p>']
    if not s["action"]:
        p.append('<p class="rotulo">[[P: el formulario de ayuda todavía no envía nada; falta elegir el servicio que lo manda al correo del titular]]</p>')
    elif not s.get("activo"):
        p.append('<p class="rotulo">[[P: formulario de ayuda conectado pero desactivado: falta probar que el correo llega]]</p>')
    p.append(f'<label for="s-correo">Tu correo</label><input id="s-correo" name="{e(s["campo_correo"])}" type="email" autocomplete="email" required>')
    ops = ["Una duda sobre Tinteru", "Algo no ha salido bien", "Pagos, facturas o cancelaciones", "Baja o mis datos", "Otra cosa"]
    p.append(f'<label for="s-tipo">¿Sobre qué es?</label><select id="s-tipo" name="{e(s["campo_tipo"])}" required><option value="">Elige una opción</option>'
             + "".join(f'<option value="{e(o)}">{i} · {e(o)}</option>' for i, o in enumerate(ops, 1)) + "</select>")
    p.append(f'<label for="s-mensaje">Tu mensaje</label><textarea id="s-mensaje" name="{e(s["campo_mensaje"])}" rows="5" maxlength="1200" required></textarea>')
    p.append('<p class="micro"><strong>No escribas datos de tu alumnado</strong> (nombres, notas ni nada que los identifique), ni datos de pago.</p>')
    p.append(f'<div class="trampa" aria-hidden="true"><label for="s-web">No rellenes este campo</label><input id="s-web" name="{e(s["campo_trampa"])}" type="text" tabindex="-1" autocomplete="off"></div>')
    p.append(f'<label class="casilla"><input type="checkbox" name="{e(s["campo_consentimiento"])}" value="si" required> <span>Acepto que Tinteru use mi correo y mi mensaje solo para responderme. '
             f'<span class="opcional">(necesaria para enviarlo)</span></span></label>')
    p.append(f'<button class="boton" type="submit"{"" if (s["action"] and s.get("activo")) else " disabled"}>Enviar mensaje</button>')
    p.append('<p class="capa"><strong>Protección de datos, en corto.</strong> Responsable: {{titular.nombre}} (Tinteru). Para qué: responderte. '
             'Base: tu consentimiento. Quién más los trata: el servicio que envía este formulario al correo del titular ({{soporte.proveedor}}), por encargo nuestro. '
             f'Tus derechos: {{{{titular.correo}}}}. Más detalle en la <a href="{raiz}privacidad.html">política de privacidad</a>.'
             + ('' if cfg.get("legal_revisado") else ' [[P: capa informativa del formulario de ayuda, para el abogado]]') + '</p></form>')
    return "\n".join(p)


def cabecera(cfg, meta, raiz):
    inicio = raiz or "./"
    etiqueta = f'<span class="etiqueta">{html.escape(meta.get("etiqueta", "Versión de prueba"))}</span>'
    sub = meta.get("producto", "")
    marca = (f'<a class="marca" href="{inicio}" aria-label="Tinteru, inicio">{LOGO}<span>Tinteru</span>'
             f'{("<em>" + sub + "</em>") if sub else ""}</a>')
    if meta["plantilla"] == "landing":
        return (f'<header class="cabecera"><div class="ancho">{marca}{etiqueta}'
                f'<nav class="solo" aria-label="Principal"><ul class="menu"><li><a class="boton" href="#lista">Avísame</a></li></ul></nav></div></header>')
    enlaces = [("docentes.html", "Docentes"), ("opositores.html", "Opositores"), (f"{inicio}#cuaderno", "Cuaderno<span class=\"largo\"> de pruebas</span>")]
    actual = ' aria-current="page"'
    items = "".join(f'<li><a href="{h if h.startswith(inicio) else raiz + h}"{actual if h == meta["archivo"] else ""}>{t}</a></li>' for h, t in enlaces)
    destino = "#lista" if meta.get("lista", "no") == "si" else f"{inicio}#lista"
    items += f'<li class="final"><a class="boton" href="{destino}">Lista de espera</a></li>'
    return (f'<header class="cabecera"><div class="ancho">{marca}{etiqueta}'
            f'<nav aria-label="Principal"><ul class="menu">{items}</ul></nav></div></header>')


def pie(cfg, raiz):
    inicio = raiz or "./"
    redes = ""
    if cfg.get("mostrar_redes"):
        redes = '<ul aria-label="Redes">' + "".join(f'<li><a href="{html.escape(u)}" rel="noopener">{html.escape(n)}</a></li>' for n, u in cfg["redes"].items()) + "</ul>"
    return (f'<footer class="pie"><div class="ancho">'
            f'<div class="pie-arriba"><a class="marca" href="{inicio}" aria-label="Tinteru, inicio">{LOGO}<span>Tinteru</span></a>'
            f'<p class="lema">{{{{lema}}}}</p></div>'
            f'<div class="pie-cols"><div><p><strong>Qué es Tinteru.</strong> {{{{definicion}}}}</p></div>'
            f'<nav aria-label="Pie"><ul><li><a href="{raiz}docentes.html">Docentes</a></li><li><a href="{raiz}opositores.html">Opositores</a></li>'
            f'<li><a href="{inicio}#cuaderno">Cuaderno de pruebas</a></li>'
            f'<li><a href="{raiz}aviso-legal.html">Aviso legal</a></li><li><a href="{raiz}privacidad.html">Privacidad</a></li>'
            f'<li><a href="{raiz}independencia.html">Aviso de independencia</a></li><li><a href="{raiz}ayuda.html">Ayuda y contacto</a></li></ul>{redes}</nav></div>'
            f'<p class="pie-fin">Proyecto independiente: no pertenece a Anthropic ni a OpenAI. El contenido lo revisas tú antes de usarlo en clase. No subas datos de tu alumnado.<br>'
            f'Responsable: {{{{titular.nombre}}}} · <a href="mailto:{{{{titular.correo}}}}">{{{{titular.correo}}}}</a> · Esta web no usa cookies ni analítica. · Actualizada el {{{{actualizado}}}}.</p>'
            f'</div></footer>')


def vestir(cfg, meta, cuerpo, raiz):
    borr = cfg["borrador"]
    dominio = cfg["dominio"].rstrip("/")
    canon = dominio + "/" + ("" if meta["archivo"] == "index.html" else meta["archivo"])
    no_index = meta.get("indexar", "si").strip().lower() == "no"
    aviso = '<div class="borrador" role="note">BORRADOR · sin publicar · textos legales pendientes de revisión</div>' if borr else ""
    if meta["plantilla"] == "legal" and not cfg.get("legal_revisado"):
        cuerpo = '<p class="nota"><strong>Texto pendiente de revisión legal.</strong> Todavía no lo ha revisado un abogado.</p>' + cuerpo
    if meta["plantilla"] in ("legal", "corta"):
        cuerpo = f'<div class="ancho {meta["plantilla"]}"><div class="medida">{cuerpo}</div></div>'
    t, d = html.escape(meta["titulo"]), html.escape(meta["descripcion"])
    cab = [
        '<!DOCTYPE html>', '<html lang="es">', '<head>', '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<title>{t}</title>', f'<meta name="description" content="{d}">',
        f'<meta name="robots" content="{"noindex, nofollow" if (borr or no_index) else "index, follow"}">',
        '<meta name="theme-color" content="#1c3fc0">',
    ]
    if not no_index:
        cab += [f'<link rel="canonical" href="{canon}">', f'<meta property="og:url" content="{canon}">']
    cab += [
        f'<meta property="og:title" content="{t}">', f'<meta property="og:description" content="{d}">',
        '<meta property="og:type" content="website">', '<meta property="og:locale" content="es_ES">', '<meta property="og:site_name" content="Tinteru">',
        f'<meta property="og:image" content="{dominio}/img/compartir.png">', '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="Tinteru: materiales de clase con las cuentas comprobadas por un programa">',
        '<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{t}">',
        f'<meta name="twitter:description" content="{d}">', f'<meta name="twitter:image" content="{dominio}/img/compartir.png">',
        f'<link rel="icon" href="{raiz}img/favicon.svg" type="image/svg+xml">',
        f'<link rel="apple-touch-icon" href="{raiz}img/icono-180.png">',
        f'<link rel="preload" href="{raiz}fuentes/fraunces-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="preload" href="{raiz}fuentes/atkinson-hyperlegible-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="preload" href="{raiz}fuentes/atkinson-hyperlegible-latin-700-normal.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="stylesheet" href="{raiz}css/sitio.css">',
        '\x00', '</head>', '<body>', '<a class="salto" href="#contenido">Saltar al contenido</a>', aviso,
        cabecera(cfg, meta, raiz), '<main id="contenido">', cuerpo, '</main>', pie(cfg, raiz),
        ((f'<a class="pegado boton" href="{html.escape(cfg["encuestas"]["opositores"])}" rel="noopener" data-pegado>Responder el cuestionario</a>' if cfg.get("encuestas", {}).get("opositores") else '<a class="pegado boton" href="#lista-f" data-pegado>Avísame de lo que se decida</a>')
         if meta["archivo"] == "opositores.html" else '<a class="pegado boton" href="#lista-f" data-pegado>Avísame cuando abra la prueba</a>') if 'id="lista"' in cuerpo else "",
        f'<script src="{raiz}js/sitio.js" defer></script>',
        (f'<script src="{raiz}js/ayuda-datos.js" defer></script>\n<script src="{raiz}js/ayuda.js" defer></script>' if meta.get("scripts") == "ayuda" else ""),
        '</body>', '</html>',
    ]
    return "\n".join(x for x in cab if x)


def marcador(cfg, nombre):
    """Cifras medidas. Cada una necesita valor, fecha y fuente; la que no tiene valor no sale."""
    m = cfg.get("marcador") or {}
    filas = []
    for c in m.get("cifras", []):
        valor = str(c.get("valor", "")).strip()
        if not valor:
            continue
        if not re.fullmatch(r"\d{1,3}(\.\d{3})*(,\d+)?", valor):
            raise Fallo(f"{nombre}: la cifra «{c.get('id')}» del marcador no es un número ({valor})")
        if not re.fullmatch(r"\d{2}/\d{2}/\d{4}", str(c.get("fecha", ""))) or not str(c.get("fuente", "")).strip():
            raise Fallo(f"{nombre}: la cifra «{c.get('id')}» del marcador no tiene fecha (dd/mm/aaaa) o fuente: una cifra sin medir no se publica")
        filas.append(f'<div><dt>{html.escape(c["etiqueta"])} <span class="fecha">({html.escape(c["fecha"])})</span></dt>'
                     f'<dd data-cuenta>{html.escape(valor)}</dd></div>')
    if not filas:
        return ""
    nota = f'<p class="rotulo">{html.escape(m["nota"])}</p>' if m.get("nota") else ""
    return '<div class="marcador"><dl class="cifras">' + "".join(filas) + "</dl>" + nota + "</div>"


def prueba_linea(cfg):
    """Las dos cifras medidas, en una línea, para el primer bloque. Sale solo si las dos tienen valor."""
    cs = {c.get("id"): c for c in (cfg.get("marcador") or {}).get("cifras", [])}
    a, b = cs.get("comprobaciones"), cs.get("fallos")
    if not (a and b and str(a.get("valor", "")).strip() and str(b.get("valor", "")).strip()):
        return ""
    return (f'<p class="prueba-linea"><a href="./#cuaderno"><strong>{html.escape(a["valor"])}</strong> comprobaciones automáticas en cada versión · '
            f'<strong>{html.escape(b["valor"])}</strong> fallos en la última pasada ({html.escape(b["fecha"])}). Lo que falló antes, en el cuaderno</a></p>')


def sustituir(cfg, texto, raiz, problemas, nombre, src, escapar=html.escape):
    texto = re.sub(r"<!--.*?-->", "", texto, flags=re.S)

    def _parcial(m):
        ruta = src / "parciales" / (m.group(1) + ".html")
        if not ruta.is_file():
            raise Fallo(f"{nombre}: no existe el parcial «{m.group(1)}»")
        return re.sub(r"<!--.*?-->", "", ruta.read_text(encoding="utf-8"), flags=re.S)
    texto = re.sub(r"\{\{PARCIAL:([a-z0-9_-]+)\}\}", _parcial, texto)

    def _cond(m):
        try:
            hay = bool(dato(cfg, m.group(2)))
        except Fallo:
            hay = False
        return m.group(3) if hay == (m.group(1) == "SI") else ""
    texto = re.sub(r"\{\{(SI|NO):([a-z_.]+)\}\}(.*?)\{\{FIN\}\}", _cond, texto, flags=re.S)
    texto = texto.replace("{{MARCADOR}}", marcador(cfg, nombre)).replace("{{PRUEBA_LINEA}}", prueba_linea(cfg))
    texto = re.sub(r"\{\{FORMULARIO:([\w:-]+)\}\}", lambda m: formulario(cfg, m.group(1), raiz), texto)
    texto = texto.replace("{{AYUDA_LISTA}}", ayuda_lista(src, raiz)).replace("{{FORMULARIO_AYUDA}}", formulario_soporte(cfg, raiz) if "{{FORMULARIO_AYUDA}}" in texto else "")
    texto = texto.replace("{{raiz}}", raiz)

    def _dato(m):
        clave = m.group(1)
        v = dato(cfg, clave)
        if v == "":
            return f"[[P: {PENDIENTES_TITULAR.get(clave, clave)}]]"
        return escapar(str(v))
    texto = re.sub(r"\{\{([a-z_]+(?:\.[a-z_]+)*)\}\}", _dato, texto)

    pendientes = re.findall(r"\[\[P: (.*?)\]\]", texto)
    if pendientes and not cfg["borrador"]:
        for x in sorted(set(pendientes)):
            problemas.append(f"{nombre}: pendiente sin resolver en modo publicado: «{x}»")
    return re.sub(r"\[\[P: (.*?)\]\]", r'<span class="pendiente">[Pendiente: \1]</span>', texto)


# ---------------------------------------------------------------------------------------------
# Landings por materia
def hoja_html(m):
    filas = "".join(f'<span class="nota-{c}">{t}</span>' if c in "vrl" else (t if c == "h" else f'<div class="bloque"><p>{t}</p></div>') for c, t in m["hoja"]["lineas"])
    return (f'<div class="hoja" role="group" aria-label="{html.escape(m["hoja"]["aria"])}">'
            f'<header><strong>{m["hoja"]["titulo"]}</strong><span>Versión profesor</span></header>{filas}</div>'
            '{{PARCIAL:leyenda}}<p class="rotulo">Ilustración con datos inventados.</p>')


def ejemplo_html(m):
    e = m.get("ejemplo")
    if not e:
        return ""
    return f'''<section id="ejemplo" aria-labelledby="t-ejemplo"><div class="ancho dos">
  <div>
    <p class="sobre">Un ejemplo para abrir</p>
    <h2 id="t-ejemplo">{e["h2"]}</h2>
    <p>{e["texto"]}</p>
    <p>{e["comprobado"]} Están tal como salieron. Ábrelos y juzga tú.</p>
    <p class="acciones"><a class="boton claro" href="{e["a"]}" download>Abrir la copia del alumnado (Word)</a><a class="boton claro" href="{e["s"]}" download>Abrir el solucionario (Word)</a></p>
    <p class="rotulo">{e["pie"]} El enfoque y los textos revísalos como harías con el material de un compañero.</p>
  </div>
  <figure class="muestra"><a href="{e["img"]}"><img src="{e["img"]}" width="{e.get("ancho", 790)}" height="970" loading="lazy" alt="{html.escape(e["alt"])}"></a><figcaption>Primera página del solucionario. Tócala para verla grande.</figcaption></figure>
</div></section>'''


def pagina_materia(m):
    li = lambda xs: "".join(f"<li>{x}</li>" for x in xs)
    cab = (f'titulo: {m["titulo"]}\ndescripcion: {m["descripcion"]}\nplantilla: landing\nproducto: Docentes\n---\n')
    cuerpo = f'''
<section class="portada" aria-labelledby="t-portada"><div class="ancho">
  <div>
    <p class="sobre">{m.get("niveles_sobre") or ("Para profesorado de " + m["nombre"] + " · " + m["niveles"])}</p>
    <h1 id="t-portada">{m["h1"]}</h1>
    <p class="sub">{m["sub"]}</p>
    <div class="acciones"><a class="boton" href="#lista">Avísame cuando abra la prueba</a><a class="boton claro" href="#comprueba">Ver qué comprueba</a></div>
    <p class="hoy">Versión de prueba: te avisamos cuando abra la de {m["nombre"]}. Para apuntarte basta tu correo; para usarlo hará falta una cuenta de Claude o ChatGPT.</p>
    {{{{PRUEBA_LINEA}}}}
  </div>
  <div class="hoja-marco">{hoja_html(m)}</div>
</div></section>
<section class="blanca" id="comprueba" aria-labelledby="t-comprueba"><div class="ancho">
  <div class="intro"><p class="sobre">{m["nombre"]}</p><h2 id="t-comprueba">{m["h2"]}</h2><p>{m["intro"]}</p></div>
  <div class="tres">
    <div class="col v"><h3>✓ Lo rehace un programa</h3><ul class="lista v">{li(m["comprueba"])}</ul></div>
    <div class="col l"><h3>✎ Lo revisas o lo decides tú</h3><ul class="lista l">{li(m["revisas"])}</ul></div>
    <div class="col x"><h3>✕ Fuera de lo que comprueba</h3><ul class="lista x">{li(m["fuera"])}</ul><p class="rotulo">Si pides algo de esta lista, te lo dice antes de prepararlo.</p></div>
  </div>
  {('<p class="nota">' + m["extra"] + '</p>') if m.get("extra") else ""}
</div></section>
<section aria-labelledby="t-como"><div class="ancho">
  <div class="intro"><p class="sobre">Cómo trabaja</p><h2 id="t-como">Un encargo de {m["nombre"]}, de principio a fin</h2></div>
  <ol class="pasos">
    <li><h3>Lo pides con tus palabras</h3><p>Se lo escribes en un chat, como un mensaje: {m["pides"]}</p></li>
    <li><h3>Te pregunta lo que no sabe</h3><p>Las dudas del encargo juntas, numeradas y con una propuesta. {m["pregunta"]}</p></li>
    <li class="comprueba"><h3>Un programa rehace las cuentas</h3><p>{m["rehace"]}</p></li>
    <li class="decides"><h3>Revisas y decides</h3><p>Recibes dos Word del mismo original, uno para tu alumnado y otro con las soluciones para ti. Los dos son editables y, si le das tu plantilla de Word, salen con ella. En la copia del alumnado busca soluciones escondidas en comentarios, propiedades, texto oculto, cabeceras y pies.</p></li>
  </ol>
  <p class="medio"><span>¿Das {m["nombre"]}? Te avisamos cuando abra la prueba de tu materia.</span> <a class="boton" href="#lista">Avísame cuando abra la prueba</a></p>
</div></section>
{"{{PARCIAL:ejemplo-ayf}}" if m["id"] == "ayf" else ejemplo_html(m)}
<section class="blanca" aria-labelledby="t-examen"><div class="ancho dos">
  <div class="intro"><p class="sobre">Cuaderno de pruebas</p><h2 id="t-examen">Cada versión se examina antes de salir</h2><p>Lo que falla lo apuntamos con su arreglo en el <a href="./#cuaderno">cuaderno de pruebas</a>.</p></div>
  {{{{MARCADOR}}}}
</div></section>
{{{{PARCIAL:noes-docentes}}}}
{{{{SI:mostrar_quien}}}}{{{{PARCIAL:quien-corto}}}}{{{{FIN}}}}
{{{{PARCIAL:preguntas-docentes}}}}
<section class="lista-espera" id="lista" aria-labelledby="t-lista"><div class="ancho dos">
  <div><p class="sobre">Lista de espera · {m["nombre"]}</p><h2 id="t-lista">Te avisamos cuando abra la prueba de {m["nombre"]}</h2>
  <p>Lo hemos probado nosotros. Todavía no lo ha usado en clase ningún docente de {m["nombre"]}: es lo que toca ahora, y por eso la prueba se abre por materia.</p>
  {{{{PARCIAL:recibes-docentes}}}}</div>
  {{{{FORMULARIO:materia:{m["id"]}}}}}
</div></section>
'''
    return cab + cuerpo


# ---------------------------------------------------------------------------------------------
# Controles
class Lector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.etiquetas, self.texto, self.pila, self.errores = [], [], [], []
        self.en_script = self.en_style = False
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        self.etiquetas.append((tag, a))
        if tag not in VACIAS:
            self.pila.append(tag)
        if tag == "script":
            self.en_script = True
            self.scripts.append([a, ""])
        if tag == "style":
            self.en_style = True

    def handle_startendtag(self, tag, attrs):
        self.etiquetas.append((tag, {k.lower(): (v or "") for k, v in attrs}))

    def handle_endtag(self, tag):
        if tag in VACIAS:
            return
        if not self.pila or self.pila[-1] != tag:
            self.errores.append(f"etiqueta mal cerrada: </{tag}> (abierta: {self.pila[-1] if self.pila else 'ninguna'})")
            if tag in self.pila:
                while self.pila and self.pila.pop() != tag:
                    pass
        else:
            self.pila.pop()
        if tag == "script":
            self.en_script = False
        if tag == "style":
            self.en_style = False

    def handle_data(self, data):
        if self.en_script:
            self.scripts[-1][1] += data
        elif self.en_style:
            self.errores.append("hoja de estilos en línea no prevista")
        else:
            self.texto.append(data)


EXTERNO = re.compile(r"^\s*(https?:)?//", re.I)


def controles(cfg, paginas, salida, src, problemas):
    permitidas = []
    fp = src / "frases_permitidas.txt"
    if fp.exists():
        permitidas = [l.strip() for l in fp.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    descripciones, titulos = {}, {}
    ids_por_pagina = {}
    lectores = {}
    for nombre, doc in paginas.items():
        L = Lector()
        L.feed(doc)
        L.close()
        lectores[nombre] = L
        ids_por_pagina[nombre] = [a["id"] for _, a in L.etiquetas if "id" in a]
    for nombre, doc in paginas.items():
        L = lectores[nombre]
        P = lambda msg: problemas.append(f"{nombre}: {msg}")
        for e in L.errores:
            P(e)
        if L.pila:
            P(f"etiquetas sin cerrar: {', '.join(L.pila)}")
        ids = ids_por_pagina[nombre]
        for i in sorted({x for x in ids if ids.count(x) > 1}):
            P(f"id duplicado «{i}»")
        # 1. título, descripción y un solo h1
        metas = {a.get("name") or a.get("property"): a.get("content", "") for t, a in L.etiquetas if t == "meta"}
        d = metas.get("description", "")
        if not 50 <= len(d) <= 165:
            P(f"la descripción mide {len(d)} caracteres (debe medir entre 50 y 165)")
        if d in descripciones:
            P(f"descripción repetida con {descripciones[d]}")
        descripciones[d] = nombre
        m = re.search(r"<title>(.*?)</title>", doc, flags=re.S | re.I)
        t = html.unescape(m.group(1)).strip() if m else ""
        if not t:
            P("título vacío")
        if t in titulos:
            P(f"título repetido con {titulos[t]}")
        titulos[t] = nombre
        if len(t) > 65:
            P(f"el título mide {len(t)} caracteres (máximo 65)")
        if sum(1 for tg, _ in L.etiquetas if tg == "h1") != 1:
            P("debe haber exactamente un h1")
        # 2. marcadores sin sustituir
        for resto in set(re.findall(r"\{\{.*?\}\}|\[\[.*?\]\]", doc)):
            P(f"marcador sin sustituir {resto}")
        # 3. nada externo salvo enlaces <a>, la acción del formulario y las metaetiquetas de dirección
        for tg, a in L.etiquetas:
            for attr, val in a.items():
                if attr.startswith("on"):
                    P(f"atributo de script en línea «{attr}» en <{tg}>")
                if attr == "style" and re.search(r"url\(|@import", val, re.I):
                    P(f"recurso en un estilo en línea de <{tg}>")
                if attr in ("src", "srcset", "data", "poster") and EXTERNO.match(val):
                    P(f"recurso externo en <{tg}> (la web no carga nada de fuera): {val[:60]}")
            if tg == "link" and EXTERNO.match(a.get("href", "")) and a.get("rel", "").lower() != "canonical":
                P(f"recurso externo en <link>: {a.get('href', '')[:60]}")
            if tg in ("object", "embed", "iframe"):
                P(f"<{tg}> no previsto")
            if tg == "meta" and a.get("http-equiv", "").lower() == "refresh":
                P("redirección por meta refresh no prevista")
            if tg == "form" and a.get("action", "#") != "#" and not a["action"].lower().startswith("https://"):
                P("la dirección de envío del formulario debe empezar por https://")
            if tg == "img" and "alt" not in a:
                P("imagen sin texto alternativo")
            if tg == "input" and a.get("type", "").lower() in ("checkbox", "radio") and "checked" in a:
                P("hay una casilla marcada de antemano")
        for a, contenido in L.scripts:
            if a.get("type", "").lower() == "application/ld+json":
                try:
                    json.loads(contenido)
                except ValueError as ex:
                    P(f"datos estructurados (JSON-LD) no válidos: {ex}")
            elif "src" not in a or contenido.strip():
                P("script en línea no previsto")
        # 4. enlaces internos y anclas
        for tg, a in L.etiquetas:
            for attr in ("href", "src"):
                href = a.get(attr)
                if href is None or tg == "meta" or re.match(r"(https?:|mailto:|tel:)", href, re.I) or EXTERNO.match(href):
                    continue
                ruta, _, ancla = href.partition("#")
                ruta = ruta.split("?", 1)[0]
                if ruta in ("", "./", "/"):
                    destino_nombre = nombre if ruta == "" else "index.html"
                else:
                    rel = ruta.lstrip("/") if nombre == "404.html" else ruta
                    if not (salida / rel).is_file():
                        P(f"enlace roto → {href}")
                        continue
                    destino_nombre = rel
                if ancla and destino_nombre in ids_por_pagina and ancla not in ids_por_pagina[destino_nombre]:
                    P(f"ancla inexistente → {href}")
        # 5. palabras que la marca no usa: texto visible, textos alternativos, metaetiquetas y datos estructurados
        trozos = [" ".join(L.texto), "".join(L.texto), t]
        for tg, a in L.etiquetas:
            trozos += [v for k, v in a.items() if k in ("alt", "title", "aria-label", "placeholder", "value", "label") or k.startswith("data-")]
            if tg == "meta" and (a.get("name") or a.get("property") or "") not in ("viewport", "robots", "theme-color"):
                trozos.append(a.get("content", ""))
        trozos += [c for a, c in L.scripts]
        vis = re.sub(r"[\u00ad\u200b\u200c\u200d\u2060\ufeff]", "", " · ".join(trozos))
        vis = re.sub(r"\s+", " ", vis.replace("\u00a0", " "))
        for frase in permitidas:
            vis = vis.replace(frase, " ")
        vistos = set()
        for patron in PROHIBIDAS:
            for m in re.finditer(patron, vis, flags=re.I):
                ini = max(0, m.start() - 40)
                clave = (m.group(0).lower(), vis[ini:m.end() + 30])
                if clave in vistos:
                    continue
                vistos.add(clave)
                P(f"expresión no permitida «{m.group(0)}» en «…{vis[ini:m.end() + 30].strip()}…» "
                  f"(si es una frase de límite, añádela a src/frases_permitidas.txt)")
        # 6. «versión de prueba» visible en todas las páginas
        if "ersión de prueba" not in " ".join(L.texto):
            P("falta «versión de prueba» visible")
    # 7. hojas de estilo y scripts propios: nada de fuera
    for f in list(salida.rglob("*.css")) + list(salida.rglob("*.js")):
        s = f.read_text(encoding="utf-8")
        # única salida permitida: el envío del propio formulario de alta a su «action»
        s = s.replace('fetch(f.action, { method: "POST", mode: "no-cors"', "", 1)  # alta en la lista y formulario de ayuda
        if re.search(r"@import|url\(\s*[\"']?\s*(https?:)?//|https?://|fetch\(|XMLHttpRequest|sendBeacon|document\.cookie|localStorage|sessionStorage", s, re.I):
            problemas.append(f"{f.name}: carga algo de fuera o guarda datos en el navegador")
        escrito = " ".join(re.findall(r"content:\s*[\"']([^\"']*)[\"']", s))
        for patron in PROHIBIDAS:
            m = re.search(patron, escrito, flags=re.I)
            if m:
                problemas.append(f"{f.name}: expresión no permitida «{m.group(0)}» en un texto de la hoja de estilos")
    # 7b. ayuda: ids únicos, claves suficientes y categoría de lo sensible
    ids_ayuda = set()
    for q in cargar_ayuda(src):
        qi = q.get("id", "?")
        if qi in ids_ayuda:
            problemas.append(f"ayuda.json: id repetido «{qi}»")
        ids_ayuda.add(qi)
        if len(q.get("claves", [])) < 5 or not q.get("respuesta", "").strip() or not q.get("pregunta", "").strip():
            problemas.append(f"ayuda.json: «{qi}» necesita pregunta, respuesta y al menos 5 claves")
        if len(q.get("respuesta", "")) > 700:
            problemas.append(f"ayuda.json: la respuesta «{qi}» es demasiado larga (máximo 700 caracteres)")
        if re.search(r"https?://|\bhttp", q.get("respuesta", ""), re.I):
            problemas.append(f"ayuda.json: la respuesta «{qi}» no debe llevar enlaces escritos (usa «enlace»)")
    for k in ("action", "proveedor", "campo_correo", "campo_tipo", "campo_mensaje", "campo_consentimiento", "campo_trampa"):
        if k not in cfg.get("soporte", {}):
            problemas.append(f"configuración: falta soporte.{k}")
    # 8. modo publicado: nada a medias
    if not cfg["borrador"]:
        if not cfg.get("soporte", {}).get("action") or not cfg.get("soporte", {}).get("activo"):
            problemas.append("configuración: modo publicado sin formulario de ayuda conectado y activo (soporte.action / soporte.activo)")
        if not cfg["formulario"]["action"]:
            problemas.append("configuración: modo publicado sin dirección de envío del formulario")
        elif not cfg["formulario"].get("activo", True):
            problemas.append("configuración: modo publicado con el formulario desactivado (falta la doble confirmación y la prueba de alta)")
        if not cfg.get("legal_revisado"):
            problemas.append("configuración: modo publicado con los textos legales sin revisar (legal_revisado: false)")
        for k in ("nombre", "nif", "domicilio", "correo"):
            if not cfg["titular"][k]:
                problemas.append(f"configuración: modo publicado sin titular.{k} (LSSI art. 10.1)")
    if not re.fullmatch(r"https://[a-z0-9.-]+", cfg["dominio"].rstrip("/")):
        problemas.append("configuración: «dominio» debe ser https://dominio, sin ruta")

    # 9. ningún secreto en la configuración
    def _valores(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if not k.startswith("_ayuda"):
                    yield from _valores(v)
        else:
            yield str(x)
    for v in _valores(cfg):
        if re.search(r"(sk_live|sk_test|pk_live|rk_live|ghp_|xox[bp]-|AKIA[0-9A-Z]{12})", v) or re.fullmatch(r"[A-Za-z0-9+/_=-]{40,}", v):
            problemas.append("configuración: parece haber una clave o secreto; este archivo es público")


def construir(src, config, out):
    cfg = json.loads(Path(config).read_text(encoding="utf-8"))
    problemas = []
    tmp = Path(tempfile.mkdtemp(prefix="tinteru_web_"))
    try:
        shutil.copytree(src / "estatico", tmp, dirs_exist_ok=True)
        fuentes = {r.name: r.read_text(encoding="utf-8") for r in sorted((src / "paginas").glob("*.html"))}
        fm = src / "materias.json"
        if fm.is_file():
            for m in json.loads(fm.read_text(encoding="utf-8")):
                fuentes[m["archivo"]] = pagina_materia(m)
        (tmp / "js").mkdir(exist_ok=True)
        (tmp / "js" / "ayuda-datos.js").write_text(datos_asistente(src), encoding="utf-8")
        paginas = {}
        for nombre, texto in fuentes.items():
            meta, cuerpo = leer_pagina(nombre, texto)
            raiz = cfg.get("ruta_base", "/") if nombre == "404.html" else ""
            doc = sustituir(cfg, vestir(cfg, meta, cuerpo, raiz), raiz, problemas, nombre, src)
            extra = ""
            ld = src / "datos_estructurados" / (Path(nombre).stem + ".json")
            if ld.exists():
                crudo = sustituir(cfg, ld.read_text(encoding="utf-8"), raiz, [], nombre, src, escapar=lambda s: json.dumps(s, ensure_ascii=False)[1:-1])
                crudo = re.sub(r'<span class="pendiente">\[Pendiente: (.*?)\]</span>', r"\1", crudo)
                try:
                    datos = json.loads(crudo)
                    extra = '<script type="application/ld+json">' + json.dumps(datos, ensure_ascii=False).replace("</", "<\\/") + "</script>"
                except ValueError as ex:
                    problemas.append(f"{nombre}: datos estructurados no válidos en {ld.name}: {ex}")
            paginas[nombre] = doc.replace("\x00", extra)
            (tmp / nombre).write_text(paginas[nombre], encoding="utf-8")
        dominio = cfg["dominio"].rstrip("/")
        if cfg["borrador"]:
            (tmp / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
        else:
            (tmp / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {dominio}/sitemap.xml\n", encoding="utf-8")
            (tmp / "CNAME").write_text(dominio.split("//", 1)[1].split("/")[0] + "\n", encoding="utf-8")
        fecha = "-".join(reversed(cfg["actualizado"].split("/")))
        urls = [n for n, d in paginas.items() if 'rel="canonical"' in d]
        mapa = "".join(f"<url><loc>{dominio}/{'' if n == 'index.html' else n}</loc><lastmod>{fecha}</lastmod></url>" for n in urls)
        (tmp / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{mapa}</urlset>\n', encoding="utf-8")
        (tmp / ".nojekyll").write_text("", encoding="utf-8")
        controles(cfg, paginas, tmp, src, problemas)
        if problemas:
            raise Fallo("\n".join(f"  ✕ {p}" for p in problemas))
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(tmp, out)
        return cfg, paginas
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(AQUI / "src"))
    ap.add_argument("--config", default=str(AQUI / "sitio.config.json"))
    ap.add_argument("--out", default=str(AQUI / "docs"))
    a = ap.parse_args()
    try:
        cfg, paginas = construir(Path(a.src), Path(a.config), Path(a.out))
    except Fallo as e:
        print("NO CONSTRUIDA. Controles con fallo:\n" + str(e))
        return 1
    modo = "BORRADOR (no indexable)" if cfg["borrador"] else "PUBLICADO"
    print(f"Construida en {a.out}: {len(paginas)} páginas, modo {modo}, 0 fallos de control.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
