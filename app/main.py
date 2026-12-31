"""Web de Copper Valley Diario: solo lee de SQLite."""
import mimetypes
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import db
from app import comunidades, financiamiento, notas, suscripcion, telemetria

BASE = Path(__file__).parent
SITIO = "https://diario-startapero.vercel.app"

# El runtime de Vercel no trae el mapeo de .webp y sirve esos logos como
# application/octet-stream; hoy el navegador los adivina, pero se romperian
# el dia que la respuesta lleve X-Content-Type-Options: nosniff.
mimetypes.add_type("image/webp", ".webp")

app = FastAPI(title="Copper Valley Diario")
app.middleware("http")(telemetria.medir)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_hoy():
    hoy = date.today()
    return f"{hoy.day} de {MESES[hoy.month - 1]} de {hoy.year}"


def get_db():
    conn = db.get_connection()
    try:
        yield conn
    finally:
        conn.close()


@app.get("/favicon.ico")
def favicon():
    """Las páginas declaran el favicon, pero varios bots lo piden en la raíz."""
    return FileResponse(BASE / "static" / "favicon.png", media_type="image/png")


@app.get("/")
def portada(request: Request, conn=Depends(get_db)):
    return templates.TemplateResponse(request, "home.html", {
        "chile": db.list_articles(conn, "chile", limit=10, sin=notas.ocultas()),
        "mundo": db.list_articles(conn, "mundo", limit=10, sin=notas.ocultas()),
        "notas": notas.listar()[:5],
        "fecha_hoy": fecha_hoy(),
    })


@app.get("/chile")
def seccion_chile(request: Request, conn=Depends(get_db)):
    return templates.TemplateResponse(request, "section.html", {
        "titulo_seccion": "Startups Chile",
        "notas": notas.listar("chile"),
        "articulos": db.list_articles(conn, "chile", limit=30, sin=notas.ocultas()),
    })


@app.get("/mundo")
def seccion_mundo(request: Request, conn=Depends(get_db)):
    return templates.TemplateResponse(request, "section.html", {
        "titulo_seccion": "Startups Mundo",
        "notas": notas.listar("mundo"),
        "articulos": db.list_articles(conn, "mundo", limit=30, sin=notas.ocultas()),
    })


@app.get("/ciberseguridad")
def seccion_ciberseguridad(request: Request):
    """Solo notas propias: el robot no cubre esta sección."""
    return templates.TemplateResponse(request, "section.html", {
        "titulo_seccion": "Ciberseguridad",
        "notas": notas.listar("ciberseguridad"),
        "articulos": [],
    })


@app.get("/nota/{slug}")
def pagina_nota(request: Request, slug: str):
    nota = notas.buscar(slug)
    if nota is None:
        raise HTTPException(status_code=404, detail="Esa nota no existe")
    url = f"{SITIO}/nota/{slug}"
    diario = {"@type": "Organization", "name": "Copper Valley Diario", "url": SITIO}
    return templates.TemplateResponse(request, "nota.html", {
        "nota": nota,
        "url": url,
        "datos_estructurados": {
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            "headline": nota["titulo"],
            "description": nota["bajada"],
            "datePublished": nota["fecha"],
            "dateModified": nota["actualizada"],
            "inLanguage": "es-CL",
            "mainEntityOfPage": url,
            "author": diario,
            "publisher": diario,
            "citation": [f["url"] for f in nota["fuentes"]],
        },
    })


@app.get("/robots.txt")
def robots():
    return PlainTextResponse(f"User-agent: *\nAllow: /\n\nSitemap: {SITIO}/sitemap.xml\n")


@app.get("/sitemap.xml")
def sitemap():
    """Las notas propias y las secciones. Los resúmenes del robot no tienen página."""
    paginas = ["", "/chile", "/mundo", "/ciberseguridad", "/financiamiento", "/comunidades"]
    urls = [f"<url><loc>{SITIO}{p}</loc></url>" for p in paginas]
    urls += [f"<url><loc>{SITIO}/nota/{n['slug']}</loc><lastmod>{n['actualizada']}</lastmod></url>"
             for n in notas.listar()]
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
           + "\n".join(urls) + "\n</urlset>\n")
    return Response(xml, media_type="application/xml")


@app.get("/financiamiento")
def seccion_financiamiento(request: Request):
    """Directorio estático: no toca la base de datos."""
    return templates.TemplateResponse(request, "financiamiento.html", {
        "chile": financiamiento.por_categoria("chile"),
        "internacional": financiamiento.por_categoria("internacional"),
    })


@app.get("/comunidades")
def seccion_comunidades(request: Request):
    """Directorio estático: no toca la base de datos."""
    return templates.TemplateResponse(request, "comunidades.html", {
        "universitarias": comunidades.por_categoria("universitaria"),
        "redes": comunidades.por_categoria("red"),
        "encuentros": comunidades.por_categoria("encuentro"),
    })


MENSAJE_ALTA_OK = ("¡Listo! Anotamos tu correo. Vas a recibir Copper Valley "
                   "Diario cuando salga la primera edición.")


@app.get("/suscribirse")
def pagina_suscribirse(request: Request):
    return templates.TemplateResponse(request, "suscribirse.html", {})


@app.post("/suscribirse")
def alta_suscriptor(request: Request, nombre: str = Form(""), email: str = Form(""),
                    sitio_web: str = Form(""), origen: str = Form("pagina"),
                    conn=Depends(get_db)):
    # Honeypot: el campo está oculto, así que solo lo rellena un bot. Le
    # respondemos éxito para no enseñarle que lo detectamos.
    if sitio_web.strip():
        return _respuesta_alta(request, True, MENSAJE_ALTA_OK)
    try:
        nombre, email = suscripcion.limpiar(nombre, email)
    except suscripcion.DatosInvalidos as error:
        return _respuesta_alta(request, False, str(error), status=422)
    # Alta idempotente: si el correo ya estaba, respondemos lo mismo. Decir "ya
    # estás suscrito" le confirmaría a cualquiera quién está en la lista.
    db.insert_suscriptor(
        conn,
        nombre=nombre,
        email=email,
        fecha_alta=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        origen=suscripcion.normalizar_origen(origen),
    )
    request.state.evento = ("suscripcion", {"origen": suscripcion.normalizar_origen(origen)})
    return _respuesta_alta(request, True, MENSAJE_ALTA_OK)


def _respuesta_alta(request, ok, mensaje, status=200):
    """JSON para el modal (fetch), HTML para el formulario sin JavaScript."""
    if "application/json" in request.headers.get("accept", ""):
        return JSONResponse({"ok": ok, "mensaje": mensaje}, status_code=status)
    return templates.TemplateResponse(
        request, "suscribirse.html", {"ok": ok, "mensaje": mensaje},
        status_code=status,
    )
