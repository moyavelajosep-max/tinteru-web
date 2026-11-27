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
    paso("hay 8 páginas", len(paginas) == 8, str(sorted(paginas)))
    paso("borrador: robots.txt lo bloquea todo", (out / "robots.txt").read_text() == "User-agent: *\nDisallow: /\n")
    paso("borrador: todas las páginas llevan noindex", all('content="noindex, nofollow"' in d for d in paginas.values()))
    paso("borrador: no se escribe CNAME", not (out / "CNAME").exists())
    paso("los comentarios de evidencia no salen", not any("<!--" in d for d in paginas.values()))
    paso("formulario desactivado mientras no haya proveedor", all("disabled" in d for n, d in paginas.items() if "<form" in d))
    todo = " ".join(paginas.values())
    paso("ninguna petición a otros sitios (script, hoja, imagen, fuente)", not re.search(r'<(script|img|iframe)\b[^>]*src="https?:', todo) and "fonts.googleapis" not in todo)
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


def publicar(c):
    c["borrador"] = False
caso("publicar sin datos del titular", "sin titular.nif", cambiar_cfg=publicar)
caso("publicar sin formulario conectado", "sin dirección de envío", cambiar_cfg=publicar)
caso("publicar sin revisión legal", "legales sin revisar", cambiar_cfg=publicar)
caso("publicar con pendientes en el texto", "pendiente sin resolver", cambiar_cfg=publicar)


def secreto(c):
    c["formulario"]["action"] = "https://example.com/?k=sk_live_abc123"
caso("clave en la configuración", "clave o secreto", cambiar_cfg=secreto)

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
for texto in ("210,00", "1.210,00", "600 unidades", "x = 2 y x = 3", "72 km/h = 20 m/s", "5 minutos por ejercicio"):
    paso(f"la web dice «{texto}»", texto in todo)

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
