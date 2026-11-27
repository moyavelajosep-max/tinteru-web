#!/usr/bin/env python3
"""Construye la web de Tinteru (estática, sin dependencias) y la comprueba.

Uso:  python3 construir.py [--src src] [--config sitio.config.json] [--out docs]

Lee las páginas de src/paginas/*.html (cabecera «clave: valor» hasta una línea «---»),
las viste con la plantilla, copia src/estatico/ y pasa los CONTROLES. Si un control
falla, termina con código 1 y no deja la carpeta de salida a medias.

Marcadores en las páginas:
  {{clave}}            dato de sitio.config.json (p. ej. {{marca}}, {{titular.correo}})
  {{FORMULARIO:tipo}}  formulario de lista de espera (general | docentes | opos)
  [[P: texto]]         pendiente visible en modo borrador; en modo publicado, error
  <!-- ... -->         comentarios de evidencia: no salen en la web
"""
import argparse
import html
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent

# --- Palabras que la marca no usa (brand-profile.md, «Palabras prohibidas») -------------
PROHIBIDAS = [
    r"ahorr\w+", r"en segundos", r"revolucionari\w+", r"m[aá]gic\w+", r"garantiz\w+", r"garant[ií]a\w*",
    r"100 ?%", r"sin errores", r"cero errores", r"sin fallos", r"\boficial\w*", r"el mejor", r"la mejor",
    r"\b[uú]nic[oa]s?\b", r"\baprueba\w*", r"\baprobad\w+", r"\baprobar\w*", r"cumple\w* (con )?el rgpd",
    r"docentes (ya )?lo usan", r"testimoni\w+", r"corrige tus", r"\bevalúa\b", r"recomendad\w+",
    r"autorizad\w+", r"piensa por ti", r"horas (a la|por) semana",
]


class Fallo(Exception):
    pass


def leer_config(ruta):
    cfg = json.loads(Path(ruta).read_text(encoding="utf-8"))
    return cfg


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
}


def leer_pagina(ruta):
    texto = ruta.read_text(encoding="utf-8")
    cab, _, cuerpo = texto.partition("\n---\n")
    meta = {}
    for linea in cab.splitlines():
        if ":" in linea:
            k, v = linea.split(":", 1)
            meta[k.strip()] = v.strip()
    for k in ("titulo", "descripcion", "plantilla"):
        if k not in meta:
            raise Fallo(f"{ruta.name}: falta «{k}» en la cabecera")
    meta["archivo"] = ruta.name
    return meta, cuerpo


LOGO = ('<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false"><rect width="64" height="64" rx="13" fill="#1c3fc0"/>'
        '<path d="M32 11c7 10 13 17 13 25a13 13 0 0 1-26 0c0-8 6-15 13-25z" fill="#fff"/>'
        '<path d="M25.5 37.5l4.6 4.6 8.6-9.6" fill="none" stroke="#0a7350" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def formulario(cfg, tipo, raiz):
    f = cfg["formulario"]
    activo = bool(f["action"])
    e = html.escape
    titulos = {
        "general": "Apúntate a la lista de espera",
        "docentes": "Apúntate a la lista de docentes",
        "opos": "Apúntate a la lista de opositores",
    }
    p = [f'<form class="alta" action="{e(f["action"]) if activo else "#"}" method="post" aria-labelledby="lista-t">',
         f'<h3 id="lista-t">{titulos[tipo]}</h3>']
    if not activo:
        p.append('<p class="rotulo">[[P: el formulario todavía no envía nada; falta conectar el proveedor de correo]]</p>')
    p.append(f'<label for="correo">Tu correo</label><input id="correo" name="{e(f["campo_correo"])}" type="email" autocomplete="email" required>')
    if tipo == "general":
        p.append(f'<label for="interes">¿Qué te interesa?</label><select id="interes" name="{e(f["campo_interes"])}" required>'
                 '<option value="">Elige una opción</option><option value="docentes">1 · Doy clase (Tinteru Docentes)</option>'
                 '<option value="opos">2 · Preparo oposiciones (Tinteru Opos)</option><option value="ambos">3 · Las dos cosas</option></select>')
    else:
        p.append(f'<input type="hidden" name="{e(f["campo_interes"])}" value="{tipo}">')
    if tipo == "docentes":
        p.append(f'<label for="esp">¿Qué materia das?</label><select id="esp" name="{e(f["campo_especialidad"])}" required>'
                 '<option value="">Elige una opción</option><option value="ayf">1 · Administración y Finanzas (FP)</option>'
                 '<option value="economia">2 · Economía</option><option value="matematicas">3 · Matemáticas</option>'
                 '<option value="fyq">4 · Física y Química</option><option value="ingles">5 · Inglés</option>'
                 '<option value="tecnologia">6 · Tecnología</option><option value="otra">7 · Otra materia</option></select>')
    elif tipo == "opos":
        p.append(f'<label for="esp">¿Qué especialidad preparas? <span class="opcional">(opcional)</span></label>'
                 f'<input id="esp" name="{e(f["campo_especialidad"])}" type="text" maxlength="60" autocomplete="off">')
    p.append(f'<input type="hidden" name="{e(f["campo_origen"])}" value="" data-origen>')
    p.append('<div class="trampa" aria-hidden="true"><label for="web2">No rellenes este campo</label><input id="web2" name="web2" type="text" tabindex="-1" autocomplete="off"></div>')
    avisos = {
        "general": "Quiero que Tinteru me avise por correo cuando abra la versión de prueba y me mande las notas del cuaderno de pruebas.",
        "docentes": "Quiero que Tinteru me avise por correo cuando abra la versión de prueba de mi materia y me mande las notas del cuaderno de pruebas.",
        "opos": "Quiero que Tinteru me escriba por correo para contarme qué sale del cuestionario y qué decide hacer con Tinteru Opos.",
    }
    p.append('<fieldset><legend>Qué quieres recibir</legend>'
             f'<label class="casilla"><input type="checkbox" name="{e(f["campo_consentimiento"])}" value="si" required> <span>{avisos[tipo]}</span></label>'
             f'<label class="casilla"><input type="checkbox" name="{e(f["campo_ofertas"])}" value="si"> <span>Avísame también si hay plazas de prueba o una preventa. <span class="opcional">(Opcional)</span></span></label>'
             '</fieldset>')
    p.append(f'<button class="boton" type="submit"{"" if activo else " disabled"}>Apuntarme</button>')
    p.append('<p class="micro">Te llegará un correo para <strong>confirmar</strong>; si no lo confirmas, no te escribimos. Como mucho, un correo cada dos semanas. Baja con un clic en cada correo. No pedimos teléfono.</p>')
    p.append('<p class="capa"><strong>Protección de datos, en corto.</strong> Responsable: {{titular.nombre}} (Tinteru). '
             'Para qué: escribirte lo que hayas marcado. Base: tu consentimiento, que puedes retirar cuando quieras. '
             'Quién más los trata: el proveedor de correo ({{formulario.proveedor}}), por encargo nuestro. '
             f'Tus derechos (acceso, rectificación, supresión y otros): {{{{titular.correo}}}}. Más detalle en la <a href="{raiz}privacidad.html">política de privacidad</a>. '
             '[[P: texto de la capa informativa, para el abogado]]</p>')
    p.append('</form>')
    return "\n".join(p)


def cabecera(cfg, meta, raiz):
    etiqueta = '<span class="etiqueta">Versión de prueba</span>'
    sub = meta.get("producto", "")
    marca = (f'<a class="marca" href="{raiz}index.html" aria-label="Tinteru, inicio">{LOGO}<span>Tinteru</span>'
             f'{("<em>" + sub + "</em>") if sub else ""}</a>')
    if meta["plantilla"] == "landing":
        return (f'<header class="cabecera"><div class="ancho">{marca}{etiqueta}'
                f'<nav class="solo" aria-label="Principal"><ul class="menu"><li><a class="boton" href="#lista">Lista de espera</a></li></ul></nav></div></header>')
    enlaces = [("docentes.html", "Docentes"), ("opositores.html", "Opositores"), ("index.html#cuaderno", "Cuaderno de pruebas")]
    actual = ' aria-current="page"'
    items = "".join(f'<li><a href="{raiz}{h}"{actual if h == meta["archivo"] else ""}>{t}</a></li>' for h, t in enlaces)
    destino = "#lista" if meta.get("lista", "no") == "si" else f"{raiz}index.html#lista"
    items += f'<li><a class="boton" href="{destino}">Lista de espera</a></li>'
    return (f'<header class="cabecera"><div class="ancho">{marca}{etiqueta}'
            f'<nav aria-label="Principal"><ul class="menu escaparate-menu">{items}</ul></nav></div></header>')


def pie(cfg, raiz):
    redes = ""
    if cfg.get("mostrar_redes"):
        redes = "<ul>" + "".join(f'<li><a href="{html.escape(u)}" rel="noopener">{html.escape(n)}</a></li>' for n, u in cfg["redes"].items()) + "</ul>"
    return (f'<footer class="pie"><div class="ancho">'
            f'<p class="lema">{{{{lema}}}}</p>'
            f'<p><strong>Tinteru</strong> está en versión de prueba y todavía no se vende. '
            f'Es un proyecto independiente: no pertenece a Anthropic ni a OpenAI. '
            f'El contenido lo revisas tú antes de usarlo en clase. No subas datos de tu alumnado.</p>'
            f'<ul><li><a href="{raiz}docentes.html">Docentes</a></li><li><a href="{raiz}opositores.html">Opositores</a></li>'
            f'<li><a href="{raiz}aviso-legal.html">Aviso legal</a></li><li><a href="{raiz}privacidad.html">Privacidad</a></li>'
            f'<li><a href="{raiz}independencia.html">Aviso de independencia</a></li></ul>{redes}'
            f'<p>Responsable: {{{{titular.nombre}}}} · {{{{titular.correo}}}} · Esta web no usa cookies ni analítica y no carga nada de otros sitios.</p>'
            f'</div></footer>')


def vestir(cfg, meta, cuerpo, raiz):
    borr = cfg["borrador"]
    canon = cfg["dominio"].rstrip("/") + "/" + ("" if meta["archivo"] == "index.html" else meta["archivo"])
    noindex = borr or meta.get("indexar", "si") == "no"
    aviso = '<div class="borrador" role="note">BORRADOR · sin publicar · textos legales pendientes de revisión</div>' if borr else ""
    if meta["plantilla"] == "legal" and not cfg.get("legal_revisado"):
        cuerpo = '<p class="nota"><strong>Texto pendiente de revisión legal.</strong> Este texto todavía no lo ha revisado un abogado.</p>' + cuerpo
    clase = ""
    if meta["plantilla"] in ("legal", "corta"):
        cuerpo = f'<div class="ancho {meta["plantilla"]}"><div class="medida">{cuerpo}</div></div>'
    cab = [
        '<!DOCTYPE html>', '<html lang="es">', '<head>', '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<title>{html.escape(meta["titulo"])}</title>',
        f'<meta name="description" content="{html.escape(meta["descripcion"])}">',
        f'<meta name="robots" content="{"noindex, nofollow" if noindex else "index, follow"}">',
        f'<link rel="canonical" href="{canon}">',
        f'<meta property="og:title" content="{html.escape(meta["titulo"])}">',
        f'<meta property="og:description" content="{html.escape(meta["descripcion"])}">',
        f'<meta property="og:type" content="website">', f'<meta property="og:url" content="{canon}">',
        f'<meta property="og:locale" content="es_ES">', f'<meta property="og:site_name" content="Tinteru">',
        f'<link rel="icon" href="{raiz}img/favicon.svg" type="image/svg+xml">',
        f'<link rel="preload" href="{raiz}fuentes/fraunces-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="preload" href="{raiz}fuentes/atkinson-hyperlegible-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>',
        f'<link rel="stylesheet" href="{raiz}css/sitio.css">',
        '{{CABEZA_EXTRA}}',
        '</head>', '<body>', '<a class="salto" href="#contenido">Saltar al contenido</a>', aviso,
        cabecera(cfg, meta, raiz), f'<main id="contenido"{clase}>', cuerpo, '</main>', pie(cfg, raiz),
        f'<script src="{raiz}js/sitio.js" defer></script>', '</body>', '</html>',
    ]
    return "\n".join(x for x in cab if x)


def sustituir(cfg, texto, raiz, problemas, nombre):
    texto = re.sub(r"<!--.*?-->", "", texto, flags=re.S)
    def _si(m):
        try:
            return m.group(2) if dato(cfg, m.group(1)) else ""
        except Fallo:
            return ""
    texto = re.sub(r"\{\{SI:([a-z_.]+)\}\}(.*?)\{\{FIN\}\}", _si, texto, flags=re.S)
    texto = re.sub(r"\{\{FORMULARIO:(\w+)\}\}", lambda m: formulario(cfg, m.group(1), raiz), texto)
    texto = texto.replace("{{raiz}}", raiz)

    def _dato(m):
        clave = m.group(1)
        v = dato(cfg, clave)
        if v == "" and clave in PENDIENTES_TITULAR:
            return f"[[P: {PENDIENTES_TITULAR[clave]}]]"
        if v == "":
            return f"[[P: {clave}]]"
        return html.escape(str(v))
    texto = re.sub(r"\{\{([a-z_]+(?:\.[a-z_]+)*)\}\}", _dato, texto)

    pendientes = re.findall(r"\[\[P: (.*?)\]\]", texto)
    if pendientes and not cfg["borrador"]:
        for x in sorted(set(pendientes)):
            problemas.append(f"{nombre}: pendiente sin resolver en modo publicado: «{x}»")
    texto = re.sub(r"\[\[P: (.*?)\]\]", r'<span class="pendiente">[Pendiente: \1]</span>', texto)
    return texto


def texto_visible(doc):
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", doc, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t))


def controles(cfg, paginas, salida, src, problemas):
    permitidas = []
    fp = src / "frases_permitidas.txt"
    if fp.exists():
        permitidas = [l.strip() for l in fp.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    descripciones, titulos = {}, {}
    for nombre, doc in paginas.items():
        # 1. título, descripción y un solo h1
        m = re.search(r'<meta name="description" content="(.*?)">', doc)
        d = html.unescape(m.group(1)) if m else ""
        if not 50 <= len(d) <= 165:
            problemas.append(f"{nombre}: la descripción mide {len(d)} caracteres (debe medir entre 50 y 165)")
        if d in descripciones:
            problemas.append(f"{nombre}: descripción repetida con {descripciones[d]}")
        descripciones[d] = nombre
        t = re.search(r"<title>(.*?)</title>", doc).group(1)
        if t in titulos:
            problemas.append(f"{nombre}: título repetido con {titulos[t]}")
        titulos[t] = nombre
        if len(html.unescape(t)) > 65:
            problemas.append(f"{nombre}: el título mide {len(html.unescape(t))} caracteres (máximo 65)")
        if len(re.findall(r"<h1\b", doc)) != 1:
            problemas.append(f"{nombre}: debe haber exactamente un h1")
        # 2. marcadores sin sustituir
        for resto in set(re.findall(r"\{\{.*?\}\}|\[\[.*?\]\]", doc)):
            problemas.append(f"{nombre}: marcador sin sustituir {resto}")
        # 3. nada externo salvo enlaces <a> y la acción del formulario
        for etiqueta, url in re.findall(r"<(script|link|img|iframe|source|video|audio)\b[^>]*?(?:src|href)=\"(https?:)?//", doc):
            if etiqueta == "link" and re.search(r'<link rel="canonical"', doc):
                continue
            problemas.append(f"{nombre}: recurso externo en <{etiqueta}> (la web no carga nada de fuera)")
        for l in re.findall(r"<link\b[^>]*>", doc):
            if re.search(r'href="(https?:)?//', l) and 'rel="canonical"' not in l:
                problemas.append(f"{nombre}: hoja o recurso externo: {l[:80]}")
        if re.search(r"<script(?![^>]*\bsrc=)[^>]*>(?!\s*</script>)", doc) and 'type="application/ld+json"' not in doc:
            problemas.append(f"{nombre}: script en línea no previsto")
        # 4. enlaces internos y anclas
        for href in re.findall(r'(?:href|src)="([^"]+)"', doc):
            if re.match(r"(https?:|mailto:|#$)", href):
                continue
            ruta, _, ancla = href.partition("#")
            if href.startswith("#"):
                destino = doc
            else:
                ruta_rel = ruta.lstrip("/") if nombre == "404.html" else ruta
                fichero = salida / ruta_rel
                if not fichero.is_file():
                    problemas.append(f"{nombre}: enlace roto → {href}")
                    continue
                destino = paginas.get(ruta_rel, "")
            if ancla and destino and not re.search(rf'id="{re.escape(ancla)}"', destino):
                problemas.append(f"{nombre}: ancla inexistente → {href}")
        # 5. imágenes con texto alternativo
        for img in re.findall(r"<img\b[^>]*>", doc):
            if "alt=" not in img:
                problemas.append(f"{nombre}: imagen sin texto alternativo")
        # 6. palabras que la marca no usa
        vis = texto_visible(doc)
        for frase in permitidas:
            vis = vis.replace(frase, " ")
        for patron in PROHIBIDAS:
            for m in re.finditer(patron, vis, flags=re.I):
                ini = max(0, m.start() - 40)
                problemas.append(f"{nombre}: expresión no permitida «{m.group(0)}» en «…{vis[ini:m.end() + 30].strip()}…» "
                                 f"(si es una frase de límite, añádela a src/frases_permitidas.txt)")
        # 7. «versión de prueba» visible en todas las páginas
        if "ersión de prueba" not in vis:
            problemas.append(f"{nombre}: falta «versión de prueba» visible")
        # 8. casillas de consentimiento sin marcar
        if re.search(r'<input type="checkbox"[^>]*\bchecked', doc):
            problemas.append(f"{nombre}: hay una casilla marcada de antemano")
    # 9. modo publicado: nada a medias
    if not cfg["borrador"]:
        if not cfg["formulario"]["action"]:
            problemas.append("configuración: modo publicado sin dirección de envío del formulario")
        if not cfg.get("legal_revisado"):
            problemas.append("configuración: modo publicado con los textos legales sin revisar (legal_revisado: false)")
        for k in ("nombre", "nif", "domicilio", "correo"):
            if not cfg["titular"][k]:
                problemas.append(f"configuración: modo publicado sin titular.{k} (LSSI art. 10.1)")
    # 10. ningún secreto en la configuración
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
    cfg = leer_config(config)
    problemas = []
    tmp = Path(tempfile.mkdtemp(prefix="tinteru_web_"))
    try:
        shutil.copytree(src / "estatico", tmp, dirs_exist_ok=True)
        paginas = {}
        for ruta in sorted((src / "paginas").glob("*.html")):
            meta, cuerpo = leer_pagina(ruta)
            raiz = cfg.get("ruta_base", "/") if ruta.name == "404.html" else ""
            doc = vestir(cfg, meta, cuerpo, raiz)
            extra = ""
            ld = src / "datos_estructurados" / (ruta.stem + ".json")
            if ld.exists():
                datos = json.loads(sustituir(cfg, ld.read_text(encoding="utf-8"), raiz, [], ruta.name).replace('<span class="pendiente">', "").replace("</span>", ""))
                extra = '<script type="application/ld+json">' + json.dumps(datos, ensure_ascii=False) + "</script>"
            doc = doc.replace("{{CABEZA_EXTRA}}", "{{CABEZA_EXTRA_OK}}")
            doc = sustituir(cfg, doc.replace("{{CABEZA_EXTRA_OK}}", "\x00"), raiz, problemas, ruta.name).replace("\x00", extra)
            paginas[ruta.name] = doc
            (tmp / ruta.name).write_text(doc, encoding="utf-8")
        dominio = cfg["dominio"].rstrip("/")
        if cfg["borrador"]:
            (tmp / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
        else:
            (tmp / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /gracias.html\nSitemap: {dominio}/sitemap.xml\n", encoding="utf-8")
            (tmp / "CNAME").write_text(dominio.split("//", 1)[1] + "\n", encoding="utf-8")
        urls = [n for n, d in paginas.items() if 'content="index, follow"' in d or (cfg["borrador"] and n not in ("404.html", "gracias.html"))]
        mapa = "".join(f"<url><loc>{dominio}/{'' if n == 'index.html' else n}</loc></url>" for n in urls)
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
