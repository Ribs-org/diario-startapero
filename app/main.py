"""Web de Copper Valley Diario: solo lee de SQLite."""
import mimetypes
import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import db
from app import buscadores, comunidades, financiamiento, notas, suscripcion, telemetria
from app.buscadores import SITIO

BASE = Path(__file__).parent

# El runtime de Vercel no trae el mapeo de .webp y sirve esos logos como
# application/octet-stream; hoy el navegador los adivina, pero se romperian
# el dia que la respuesta lleve X-Content-Type-Options: nosniff.
mimetypes.add_type("image/webp", ".webp")

app = FastAPI(title="Copper Valley Diario")
app.middleware("http")(telemetria.medir)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")
templates.env.globals["SITIO"] = SITIO
# Códigos con que Google y Bing comprueban de quién es el sitio. Salen en la
# página: no son secretos.
templates.env.globals["verificacion"] = {
    "google-site-verification": os.environ.get("GOOGLE_VERIFICACION"),
    "msvalidate.01": os.environ.get("BING_VERIFICACION"),
}

DIARIO = {
    "@type": "NewsMediaOrganization",
    "@id": f"{SITIO}/#diario",
    "name": buscadores.NOMBRE,
    "url": f"{SITIO}/",
    "logo": f"{SITIO}/static/logo.png",
    "publishingPrinciples": f"{SITIO}/quienes-somos",
}

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_hoy():
    hoy = buscadores.hoy()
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
        "datos_estructurados": {
            "@context": "https://schema.org",
            "@graph": [DIARIO, {"@type": "WebSite", "name": buscadores.NOMBRE,
                                "url": f"{SITIO}/", "inLanguage": "es-CL",
                                "publisher": {"@id": DIARIO["@id"]}}],
        },
    })


@app.get("/chile")
def seccion_chile(request: Request, conn=Depends(get_db)):
    return templates.TemplateResponse(request, "section.html", {
        "titulo_seccion": "Startups Chile",
        "descripcion": "Startups en Chile: leyes, fondos, inversión y rondas, con notas propias que enlazan siempre a su fuente original.",
        "notas": notas.listar("chile"),
        "articulos": db.list_articles(conn, "chile", limit=30, sin=notas.ocultas()),
    })


@app.get("/mundo")
def seccion_mundo(request: Request, conn=Depends(get_db)):
    return templates.TemplateResponse(request, "section.html", {
        "titulo_seccion": "Startups Mundo",
        "descripcion": "Startups en el mundo: qué está pasando y qué significa para quien emprende en Chile.",
        "notas": notas.listar("mundo"),
        "articulos": db.list_articles(conn, "mundo", limit=30, sin=notas.ocultas()),
    })


@app.get("/ciberseguridad")
def seccion_ciberseguridad(request: Request):
    """Solo notas propias: el robot no cubre esta sección."""
    return templates.TemplateResponse(request, "section.html", {
        "titulo_seccion": "Ciberseguridad",
        "descripcion": "Ciberseguridad explicada en simple: fallas, ataques y leyes, a quién afectan y qué hay que hacer, con sus fuentes.",
        "notas": notas.listar("ciberseguridad"),
        "articulos": [],
    })


@app.get("/nota/{slug}")
def pagina_nota(request: Request, slug: str):
    nota = notas.buscar(slug)
    if nota is None:
        raise HTTPException(status_code=404, detail="Esa nota no existe")
    url = f"{SITIO}/nota/{slug}"
    return templates.TemplateResponse(request, "nota.html", {
        "nota": nota,
        "otras": [n for n in notas.listar() if n["slug"] != slug][:3],
        "datos_estructurados": {
            "@context": "https://schema.org",
            "@type": "NewsArticle",
            "headline": nota["titulo"],
            "description": nota["bajada"],
            "datePublished": nota["fecha"],
            "dateModified": nota["actualizada"],
            "inLanguage": "es-CL",
            "mainEntityOfPage": url,
            "articleSection": nota["seccion_nombre"],
            "author": DIARIO,
            "publisher": DIARIO,
            "citation": [f["url"] for f in nota["fuentes"]],
        },
    })


@app.get("/robots.txt")
def robots():
    return PlainTextResponse(f"User-agent: *\nAllow: /\n\nSitemap: {SITIO}/sitemap.xml\n")


@app.get("/sitemap.xml")
def sitemap():
    return Response(buscadores.sitemap(notas.listar()), media_type="application/xml")


@app.get("/feed.xml")
def feed():
    return Response(buscadores.feed(notas.listar()), media_type="application/atom+xml")


@app.get(f"/{buscadores.CLAVE_INDEXNOW}.txt")
def clave_indexnow():
    return PlainTextResponse(buscadores.CLAVE_INDEXNOW)


@app.get("/quienes-somos")
def quienes_somos(request: Request):
    return templates.TemplateResponse(request, "quienes_somos.html", {})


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
