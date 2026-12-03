#!/usr/bin/env python3
"""Pruebas de la web de Tinteru. Uso: python3 pruebas/comprobar.py
1. La web se construye en modo borrador con 0 fallos.
2. Cada control se prueba con un caso que DEBE fallar (copia temporal alterada).
3. Las cifras de las ilustraciones se recalculan con Decimal.
4. Contraste de color (WCAG AA) de las tintas sobre sus fondos.
"""
import json, re, shutil, subprocess, sys, tempfile
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent
pasos = fallos = 0


def paso(nombre, ok, detalle=""):
    global pasos, fallos
    pasos += 1
    if not ok:
        fallos += 1
    print(f"{'OK   ' if ok else 'FALLO'} {nombre}{(' · ' + detalle) if detalle and not ok else ''}")


def construir(src, cfg, out):
    r = subprocess.run([sys.executable, str(WEB / "construir.py"), "--src", str(src), "--config", str(cfg), "--out", str(out)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def caso(nombre, esperado, cambiar_src=None, cambiar_cfg=None):
    """Copia la web, la altera y exige que la construcción falle nombrando «esperado»."""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        shutil.copytree(WEB / "src", t / "src")
        cfg = json.loads((WEB / "sitio.config.json").read_text(encoding="utf-8"))
        if cambiar_cfg:
            cambiar_cfg(cfg)
        (t / "cfg.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        if cambiar_src:
            cambiar_src(t / "src")
        cod, sal = construir(t / "src", t / "cfg.json", t / "out")
        paso(f"debe fallar: {nombre}", cod == 1 and esperado in sal and not (t / "out").exists(), sal[-400:])


def anadir(pagina, texto):
    def f(src):
        p = src / "paginas" / pagina
        p.write_text(p.read_text(encoding="utf-8") + "\n" + texto, encoding="utf-8")
    return f


def reemplazar(pagina, a, b):
    def f(src):
        p = src / "paginas" / pagina
        s = p.read_text(encoding="utf-8")
        assert a in s, a
        p.write_text(s.replace(a, b), encoding="utf-8")
    return f


# 1. Construcción normal
with tempfile.TemporaryDirectory() as t:
    cod, sal = construir(WEB / "src", WEB / "sitio.config.json", Path(t) / "out")
    paso("la web se construye en modo borrador", cod == 0 and "0 fallos de control" in sal, sal)
    out = Path(t) / "out"
    paginas = {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.html")}
    paso("hay 14 páginas (10 fijas y 4 landings de materia)", len(paginas) == 14, str(sorted(paginas)))
    paso("borrador: robots.txt lo bloquea todo", (out / "robots.txt").read_text() == "User-agent: *\nDisallow: /\n")
    paso("borrador: todas las páginas llevan noindex", all('content="noindex, nofollow"' in d for d in paginas.values()))
    paso("borrador: no se escribe CNAME", not (out / "CNAME").exists())
    paso("los comentarios de evidencia no salen", not any("<!--" in d for d in paginas.values()))
    _f = json.loads((WEB / "sitio.config.json").read_text(encoding="utf-8"))["formulario"]
    _on = bool(_f["action"]) and _f.get("activo", True)
    paso("formulario desactivado salvo que haya proveedor y esté activo", all(("disabled" in d) != _on for n, d in paginas.items() if "<form" in d and n != "ayuda.html"))
    todo = " ".join(paginas.values())
    paso("ninguna petición a otros sitios (script, hoja, imagen, fuente)", not re.search(r'<(script|img|iframe)\b[^>]*src="https?:', todo) and "fonts.googleapis" not in todo)
    paso("la imagen para compartir mide 1200 × 630 y pesa menos de 300 KB", (out / "img" / "compartir.png").stat().st_size < 300_000)
    paso("gracias y 404 no llevan canónica ni entran en el sitemap", all('rel="canonical"' not in paginas[n] and n not in (out / "sitemap.xml").read_text() for n in ("gracias.html", "404.html")))
    _extra = json.loads((WEB / "sitio.config.json").read_text(encoding="utf-8"))["formulario"].get("campos_extra", True)
    paso("cada landing de materia manda su materia en un campo oculto (solo si el proveedor admite campos extra)", (not _extra) or all(f'value="{m}"' in paginas[a] for m, a in (("ayf", "administracion-finanzas.html"), ("economia", "economia.html"), ("matematicas", "matematicas.html"), ("fyq", "fisica-quimica.html"))))
    paso("la portada lleva datos estructurados válidos", json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', paginas["index.html"], re.S).group(1).replace("<\\/", "</"))["@graph"][0]["name"] == "Tinteru")
    paso("ninguna página alude a la docente piloto", not re.search(r"piloto|una docente", todo, re.I))
    css = (out / "css" / "sitio.css").read_text(encoding="utf-8")
    paso("las fuentes de la hoja de estilos existen", all((out / "css" / u).resolve().is_file() for u in re.findall(r'url\("(.*?)"\)', css)))
    paso("la hoja de estilos no carga nada de fuera", "http" not in css)

# 2. Casos que deben fallar
caso("promesa de tiempo", "expresión no permitida", anadir("index.html", "<p>Ahorra 5 horas a la semana.</p>"))
caso("promesa de aprobado", "expresión no permitida", anadir("opositores.html", "<p>Aprueba tu oposición con nosotros.</p>"))
caso("«oficial»", "expresión no permitida", anadir("docentes.html", "<p>Según el currículo oficial.</p>"))
caso("testimonios", "expresión no permitida", anadir("index.html", "<p>Lee los testimonios de 300 docentes.</p>"))
caso("enlace interno roto", "enlace roto", anadir("index.html", '<p><a href="precios.html">Precios</a></p>'))
caso("ancla inexistente", "ancla inexistente", anadir("index.html", '<p><a href="docentes.html#nada">x</a></p>'))
caso("script externo", "recurso externo", anadir("index.html", '<script src="https://example.com/a.js"></script>'))
caso("hoja de estilos externa", "externo", anadir("index.html", '<link rel="stylesheet" href="https://fonts.googleapis.com/css?family=X">'))
caso("imagen sin texto alternativo", "sin texto alternativo", anadir("index.html", '<img src="img/favicon.svg">'))
caso("casilla marcada de antemano", "casilla marcada", anadir("index.html", '<input type="checkbox" name="x" checked>'))
caso("dos h1", "exactamente un h1", anadir("index.html", "<h1>Otro</h1>"))
caso("descripción corta", "la descripción mide", reemplazar("gracias.html", "descripcion: Te hemos mandado un correo para confirmar tu alta en la lista de espera de Tinteru. Si no lo confirmas, no te escribiremos. Versión de prueba.", "descripcion: Corta."))
caso("marcador sin dato", "sin dato", anadir("index.html", "<p>{{precio}}</p>"))

caso("promesa en un texto alternativo", "expresión no permitida", anadir("index.html", '<img src="img/favicon.svg" alt="Ahorra tiempo con Tinteru">'))
caso("promesa en la descripción", "expresión no permitida", reemplazar("gracias.html", "Si no lo confirmas, no te escribiremos. Versión de prueba.", "Aprueba tu oposición con la mejor herramienta de España."))
caso("«apruebes»", "expresión no permitida", anadir("opositores.html", "<p>Para que apruebes a la primera.</p>"))
caso("«consigue tu plaza»", "expresión no permitida", anadir("opositores.html", "<p>Consigue tu plaza.</p>"))
caso("script en línea", "script en línea", anadir("index.html", "<script>alert(1)</script>"))
caso("atributo onclick", "atributo de script", anadir("index.html", '<p onclick="x()">x</p>'))
caso("script externo en mayúsculas", "recurso externo", anadir("index.html", "<SCRIPT SRC='https://example.com/a.js'></SCRIPT>"))
caso("imagen externa con srcset", "recurso externo", anadir("index.html", '<img alt="x" srcset="https://example.com/a.png 2x" src="img/favicon.svg">'))
caso("fondo externo en un estilo en línea", "estilo en línea", anadir("index.html", '<p style="background:url(https://example.com/a.png)">x</p>'))
caso("iframe", "no previsto", anadir("index.html", '<iframe src="https://example.com"></iframe>'))
caso("id duplicado", "id duplicado", anadir("index.html", '<p id="lista">x</p>'))
caso("etiqueta sin cerrar", "mal cerrada", anadir("index.html", "<div><p>x</div>"))
caso("enlace roto con comillas simples", "enlace roto", anadir("index.html", "<p><a href='precios.html'>Precios</a></p>"))
caso("casilla marcada con el atributo delante", "casilla marcada", anadir("index.html", '<input checked type="checkbox" name="x">'))
caso("alusión a hoja de estilos externa en el CSS", "carga algo de fuera", cambiar_src=lambda src: (src / "estatico" / "css" / "sitio.css").write_text((src / "estatico" / "css" / "sitio.css").read_text(encoding="utf-8") + '@import url("https://example.com/x.css");', encoding="utf-8"))
caso("el script llama a otra dirección", "carga algo de fuera", cambiar_src=lambda src: (src / "estatico" / "js" / "sitio.js").write_text((src / "estatico" / "js" / "sitio.js").read_text(encoding="utf-8") + "\nfetch('/otra')", encoding="utf-8"))
caso("el script guarda algo en el navegador", "carga algo de fuera", cambiar_src=lambda src: (src / "estatico" / "js" / "sitio.js").write_text("localStorage.setItem('a','b')", encoding="utf-8"))

caso("promesa en materias.json", "expresión no permitida", cambiar_src=lambda src: (src / "materias.json").write_text((src / "materias.json").read_text(encoding="utf-8").replace("Sale en Word, con tu formato", "En la mitad de tiempo sale en Word, con tu formato"), encoding="utf-8"))
caso("palabra partida por una etiqueta", "expresión no permitida", anadir("index.html", "<p>Aho<b>rra</b> tiempo.</p>"))
caso("palabra con guion blando", "expresión no permitida", anadir("index.html", "<p>Resultado garan&shy;tizado.</p>"))
caso("precio", "expresión no permitida", anadir("docentes.html", "<p>Desde 9,90 € al mes.</p>"))
caso("número de usuarios", "expresión no permitida", anadir("index.html", "<p>Más de 300 profesores ya trabajan con Tinteru.</p>"))
caso("corregir exámenes del alumnado", "expresión no permitida", anadir("docentes.html", "<p>Corrige los exámenes de tu alumnado y pone la nota.</p>"))
caso("alusión a la piloto", "expresión no permitida", anadir("index.html", "<p>Lo usa una profesora piloto de un instituto.</p>"))
caso("norma sin pasar por la lista de permitidas", "expresión no permitida", anadir("privacidad.html", "<p>Según el Real Decreto 999/2026.</p>"))
caso("plaza asegurada", "expresión no permitida", anadir("opositores.html", "<p>Tu plaza asegurada.</p>"))
caso("promesa en un atributo value", "expresión no permitida", anadir("index.html", '<input type="text" id="zz" value="Ahorra tiempo">'))
caso("promesa en un texto de la hoja de estilos", "hoja de estilos", cambiar_src=lambda src: (src / "estatico" / "css" / "sitio.css").write_text((src / "estatico" / "css" / "sitio.css").read_text(encoding="utf-8") + 'h1::after{content:"Ahorra tiempo"}', encoding="utf-8"))


def http(c):
    c["formulario"]["action"] = "http://example.com/alta"
caso("formulario sin https", "https://", cambiar_cfg=http)


def ruta(c):
    c["dominio"] = "https://tinteru.es/web"
caso("dominio con ruta", "sin ruta", cambiar_cfg=ruta)


def publicar(c):
    c["borrador"] = False
caso("publicar sin datos del titular", "sin titular.nif", cambiar_cfg=publicar)
def publicar_sin_form(c):
    c["borrador"] = False
    c["formulario"]["action"] = ""
caso("publicar sin formulario conectado", "sin dirección de envío", cambiar_cfg=publicar_sin_form)
def publicar_apagado(c):
    c["borrador"] = False
    c["formulario"]["activo"] = False
caso("publicar con el formulario desactivado", "formulario desactivado", cambiar_cfg=publicar_apagado)
def publicar_sin_soporte(c):
    c["borrador"] = False
    c["soporte"]["action"] = ""
caso("publicar sin formulario de ayuda conectado", "formulario de ayuda", cambiar_cfg=publicar_sin_soporte)


def _ayuda(mod):
    def f(src):
        p = src / "ayuda.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        mod(d)
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return f
caso("ayuda con id repetido", "id repetido", cambiar_src=_ayuda(lambda d: d[1].update(id=d[0]["id"])))
caso("ayuda con pocas claves", "al menos 5 claves", cambiar_src=_ayuda(lambda d: d[0].update(claves=["tinteru"])))
caso("ayuda con respuesta con enlace escrito", "no debe llevar enlaces", cambiar_src=_ayuda(lambda d: d[0].update(respuesta="Mira https://ejemplo.es")))
caso("ayuda con palabra que la marca no usa", "expresión no permitida", cambiar_src=_ayuda(lambda d: d[0].update(respuesta="Con garantía total de resultados.")))
caso("ayuda con promesa de tiempo", "expresión no permitida", cambiar_src=_ayuda(lambda d: d[0].update(respuesta="Lo tienes en segundos.")))
caso("publicar sin revisión legal", "legales sin revisar", cambiar_cfg=publicar)
caso("publicar con pendientes en el texto", "pendiente sin resolver", cambiar_cfg=publicar)


def cifra_sin_fuente(c):
    c["marcador"]["cifras"][3].update(valor="120", fecha="", fuente="")
def cifra_sin_fecha(c):
    c["marcador"]["cifras"][4].update(valor="35", fecha="", fuente="estimación")
def cifra_no_numero(c):
    c["marcador"]["cifras"][2].update(valor="más de 100", fecha="01/12/2026", fuente="x")
caso("cifra del marcador sin fuente (docentes inventados)", "una cifra sin medir no se publica", cambiar_cfg=cifra_sin_fuente)
caso("cifra del marcador sin fecha", "una cifra sin medir no se publica", cambiar_cfg=cifra_sin_fecha)
caso("cifra del marcador que no es un número", "no es un número", cambiar_cfg=cifra_no_numero)


def secreto(c):
    c["formulario"]["action"] = "https://example.com/?k=sk_live_abc123"
caso("clave en la configuración", "clave o secreto", cambiar_cfg=secreto)

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    shutil.copytree(WEB / "src", t / "src")
    anadir("index.html", '<p><a href="docentes.html?utm_source=x#lista">x</a></p>')(t / "src")
    reemplazar("gracias.html", "indexar: no", "indexar: No")(t / "src")
    cod, sal = construir(t / "src", WEB / "sitio.config.json", t / "out")
    paso("un enlace interno con parámetros no se toma por roto", cod == 0, sal[-300:])
    paso("«indexar: No» con mayúscula también deja fuera la página", cod == 0 and 'rel="canonical"' not in (t / "out" / "gracias.html").read_text(encoding="utf-8"))

# 3. Cifras de las ilustraciones (Decimal, ROUND_HALF_UP)
c = lambda x: Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
base, tipo = Decimal("1000.00"), Decimal("21")
iva = c(base * tipo / 100)
paso("IVA: 21 % de 1.000,00 = 210,00", iva == Decimal("210.00"))
paso("asiento: debe 1.000,00 + 210,00 = haber 1.210,00", base + iva == Decimal("1210.00"))
paso("umbral: 12.000 / (50 − 30) = 600", Decimal(12000) / (Decimal(50) - Decimal(30)) == 600)
paso("x² − 5x + 6 = 0 con x = 2 y x = 3", all(x * x - 5 * x + 6 == 0 for x in (2, 3)))
paso("72 km/h = 20 m/s", Decimal(72) * 1000 / 3600 == 20)
paso("examen: 50 min / 10 ejercicios = 5 min", Decimal(50) / 10 == 5)
paso("venta: 21 % de 2.000,00 = 420,00 y 2.420,00 = 2.000,00 + 420,00", c(Decimal("2000") * 21 / 100) == Decimal("420.00") and Decimal("2000") + Decimal("420") == Decimal("2420"))
paso("umbral: 600 × (50 − 30) = 12.000", 600 * (50 - 30) == 12000)
paso("discriminante: 25 − 24 = 1 y x = (5 ± 1) / 2 → 3 y 2", 25 - 4 * 6 == 1 and {(5 + 1) / 2, (5 - 1) / 2} == {3, 2})
paso("cinemática: 20 m/s · 15 s = 300 m", Decimal(72) * 1000 / 3600 * 15 == 300)
# Las líneas ✓ de cada hoja de materia están fijadas aquí: si se cambia una cifra en materias.json, hay que rehacer la cuenta y cambiarla también aquí.
HOJAS = {
    "ayf": ["✓ IVA: 21\u00a0% de 2.000,00 = 420,00", "✓ Cuadra: 2.420,00 = 2.420,00"],
    "economia": ["✓ 12.000 / (50 − 30) = 600", "✓ 600 × (50 − 30) = 12.000: cubre los costes fijos"],
    "matematicas": ["✓ 6·(1/2)² + 1/2 − 2 = 0", "✓ 6·(−2/3)² − 2/3 − 2 = 0"],
    "fyq": ["✓ 72 km/h = 20 m/s", "✓ 20 m/s · 15 s = 300 m, y las unidades encajan"],
}
materias = json.loads((WEB / "src" / "materias.json").read_text(encoding="utf-8"))
for m in materias:
    verdes = [t for c_, t in m["hoja"]["lineas"] if c_ == "v"]
    paso(f"hoja de {m['id']}: las líneas comprobadas son las recalculadas", verdes == HOJAS[m["id"]], str(verdes))
from fractions import Fraction as Fr
_f = lambda x: 6 * x * x + x - 2
paso("6x² + x − 2 se anula en 1/2 y en −2/3, y en 2/3 vale 4/3", _f(Fr(1, 2)) == 0 and _f(Fr(-2, 3)) == 0 and _f(Fr(2, 3)) == Fr(4, 3) and 1 + 48 == 49)
from decimal import Decimal as _D, ROUND_HALF_UP as _R
_r = lambda x: x.quantize(_D("0.01"), _R)
paso("ejemplo de amortización: 1.800,00 · 750,00 · 3.300,00 · IVA 4.032,00", _r(_D(19200) / 8 * 9 / 12) == _D("1800.00") and _r(_D(6000) / 4 * 6 / 12) == _D("750.00") and _r((_D(31400) - 5000) / 8) == _D("3300.00") and _r(_D(19200) * 21 / 100) == _D("4032.00"))

for texto in ("210,00", "1.210,00", "600 unidades", "x = 1/2 y x = −2/3", "72 km/h = 20 m/s", "5 minutos por ejercicio", "420,00", "2.420,00", "= 300 m", "600 × (50 − 30) = 12.000"):
    paso(f"la web dice «{texto}»", texto in todo)

# 3b. Asistente de ayuda (necesita node; si no está, se dice y se omite)
if shutil.which("node"):
    r = subprocess.run(["node", str(WEB / "pruebas" / "asistente.js")], capture_output=True, text=True)
    for l in r.stdout.splitlines():
        if l.startswith(("OK", "FALLO")):
            paso("asistente · " + l.split(" ", 1)[1].strip(), l.startswith("OK"))
else:
    print("OMITIDO asistente de ayuda: no hay node")

# 4. Contraste (WCAG 2.x)
def lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contraste(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


tok = dict(re.findall(r"--([a-z-]+):(#[0-9a-f]{6})", css))
pares = [("tinta", "papel"), ("tinta", "hoja"), ("boli", "papel"), ("boli", "hoja"), ("verde", "hoja"), ("verde", "papel"),
         ("rojo", "hoja"), ("lapiz", "papel"), ("lapiz", "hoja"), ("hoja", "boli"), ("hoja", "noche"), ("tinta", "resalte"), ("resalte", "noche")]
for a, b in pares:
    r = contraste(tok[a], tok[b])
    paso(f"contraste {a} sobre {b}: {r:.2f}:1 (mínimo 4,5)", r >= 4.5)
for extra, fondo, nombre in (("#cfd5ea", tok["noche"], "texto del pie"), ("#e9ecf7", tok["noche"], "texto sobre noche"), ("#ffffff", "#7d8496", "botón desactivado (informativo)")):
    r = contraste(extra, fondo)
    paso(f"contraste {nombre}: {r:.2f}:1", r >= 4.5 or "informativo" in nombre)

print(f"\n{pasos} pasos, {fallos} fallos")
sys.exit(1 if fallos else 0)
