# Web de Tinteru

Web estática de [tinteru.es](https://tinteru.es): portada con lista de espera, página de docentes, cuatro landings por materia (`src/materias.json`), página de opositores, gracias, 404 y textos legales. **Estado: borrador, sin publicar.**

- Sin cookies, sin analítica y sin recursos de otros sitios. Los tipos de letra (Fraunces, Atkinson Hyperlegible y Caveat, licencia OFL) están en `src/estatico/fuentes/`.
- Sin dependencias: solo Python 3.

## Cómo se cambia algo

1. Textos: `src/paginas/*.html`, bloques compartidos en `src/parciales/` y landings de materia en `src/materias.json`. Datos (titular, formulario, encuestas, versión): `sitio.config.json`. **No pongas claves ni contraseñas: este repositorio es público.**
2. `python3 construir.py` genera `docs/` y pasa los controles. Si uno falla, no construye y dice por qué.
3. `python3 pruebas/comprobar.py` comprueba los controles con casos que deben fallar, las cifras de los ejemplos y el contraste.

## Ayuda y contacto (`ayuda.html`)

- Preguntas y respuestas: `src/ayuda.json` (una sola fuente: genera la lista de la página y los datos del asistente). Cada respuesta ≤ 700 caracteres, sin enlaces escritos, con ≥ 5 claves. Las de pagos, bajas y datos personales llevan `"sensible": true` y mandan siempre a una persona.
- El asistente (`src/estatico/js/ayuda.js`) no es un modelo de IA: busca por palabras clave entre esas respuestas, así que no puede inventar. Si nada encaja, lo dice. Funciona en el navegador, sin servidor. Pruebas: `node pruebas/asistente.js` (casos en `pruebas/casos_asistente.json`; también las lanza `comprobar.py`).
- Formulario: `soporte` en `sitio.config.json`. Falta elegir el servicio que lo manda al correo del titular (`soporte.action`, `soporte.proveedor`, `soporte.activo`); publicar falla mientras falte. Elegirlo y activar correos reales exige el sí del titular.

## Controles que bloquean la construcción

Palabras que la marca no usa (promesas de tiempo, de aprobados, «oficial», testimonios…), enlaces y anclas rotos, recursos externos, imágenes sin texto alternativo, casillas marcadas de antemano, descripciones repetidas o fuera de medida, más de un `h1`, falta de «versión de prueba» y claves en la configuración. Una frase de límite que contenga una palabra vigilada se añade, literal, a `src/frases_permitidas.txt`.

## Publicar (solo con el sí del titular)

Con `"borrador": true` la web sale con aviso de borrador, `noindex` y `robots.txt` cerrado. Para publicar hay que poner `"borrador": false`, y la construcción **falla** mientras falte algo de esto:

- datos del titular (`titular.*`, LSSI art. 10.1),
- dirección de envío del formulario (`formulario.action`) y nombre del proveedor,
- textos legales revisados (`"legal_revisado": true`) y ningún «pendiente» en las páginas.

Después: GitHub › Settings › Pages › rama `main`, carpeta `/docs`, dominio `tinteru.es` y «Enforce HTTPS». En modo publicado, `construir.py` escribe `docs/CNAME`.

## Imágenes

`bash herramientas/generar_imagenes.sh` regenera la imagen para compartir (1200 × 630) y los iconos con Chrome sin interfaz.
