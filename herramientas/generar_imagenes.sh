#!/usr/bin/env bash
# Regenera la imagen para compartir y los iconos con Chrome sin interfaz. Uso: bash herramientas/generar_imagenes.sh
set -euo pipefail
cd "$(dirname "$0")/.."
C="google-chrome --headless=new --no-sandbox --disable-gpu --hide-scrollbars --virtual-time-budget=3000"
$C --window-size=1200,630 --screenshot=src/estatico/img/compartir.png "file://$PWD/herramientas/compartir.html" >/dev/null 2>&1
$C --window-size=180,180 --screenshot=src/estatico/img/icono-180.png "file://$PWD/herramientas/icono.html" >/dev/null 2>&1
$C --window-size=512,512 --screenshot=src/estatico/img/logo-512.png "file://$PWD/herramientas/icono.html" >/dev/null 2>&1
python3 - <<'PY'
from PIL import Image
for f in ("compartir", "icono-180", "logo-512"):
    p = f"src/estatico/img/{f}.png"
    im = Image.open(p).convert("RGB")
    im = im.quantize(colors=128, method=2) if f == "compartir" else im
    im.save(p, optimize=True)
    print(p, im.size)
PY
