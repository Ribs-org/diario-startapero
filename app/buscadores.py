"""Lo que leen los buscadores y las IA: el sitemap, el feed y el aviso de IndexNow.

Una IA cita lo que su buscador ya encontró, así que aquí lo importante es que se
enteren de cada nota apenas sale. Solo van las notas propias: los resúmenes del
robot son de otros medios.
"""
from datetime import date, datetime, timedelta
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

SITIO = "https://diario-startapero.vercel.app"
NOMBRE = "Copper Valley Diario"
CHILE = ZoneInfo("America/Santiago")

# No es un secreto: IndexNow pide publicarla en /<clave>.txt para comprobar que
# quien avisa es dueño del sitio. https://www.indexnow.org/documentation
CLAVE_INDEXNOW = "cb0ae2a8e3760d7e2b8c4140753f05a1"

PAGINAS = ["/", "/chile", "/mundo", "/ciberseguridad", "/financiamiento",
           "/comunidades", "/quienes-somos"]


def hoy():
    """La fecha en Chile: el servidor corre en UTC, y de noche ya va en mañana."""
    return datetime.now(CHILE).date()


def _noticia(nota):
    """Google pide estos datos solo para lo publicado en los últimos dos días.
    https://developers.google.com/search/docs/crawling-indexing/sitemaps/news-sitemap
    """
    if hoy() - date.fromisoformat(nota["fecha"]) >= timedelta(days=2):
        return ""
    return (f"<news:news><news:publication><news:name>{NOMBRE}</news:name>"
            "<news:language>es</news:language></news:publication>"
            f"<news:publication_date>{nota['fecha']}</news:publication_date>"
            f"<news:title>{escape(nota['titulo'])}</news:title></news:news>")


def sitemap(notas):
    """Las páginas y las notas propias. Los resúmenes del robot no tienen página."""
    urls = [f"<url><loc>{SITIO}{p}</loc></url>" for p in PAGINAS]
    urls += [f"<url><loc>{SITIO}/nota/{n['slug']}</loc>"
             f"<lastmod>{n['actualizada']}</lastmod>{_noticia(n)}</url>" for n in notas]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">\n'
            + "\n".join(urls) + "\n</urlset>\n")


def _momento(fecha):
    """Atom pide hora. Las notas solo llevan fecha: va el comienzo de ese día."""
    return datetime.combine(date.fromisoformat(fecha), datetime.min.time(), CHILE).isoformat()


def feed(notas):
    """Atom con las notas propias completas."""
    entradas = [
        f"<entry><title>{escape(n['titulo'])}</title>"
        f"<id>{SITIO}/nota/{n['slug']}</id>"
        f'<link href="{SITIO}/nota/{n["slug"]}"/>'
        f"<published>{_momento(n['fecha'])}</published>"
        f"<updated>{_momento(n['actualizada'])}</updated>"
        f"<summary>{escape(n['bajada'])}</summary>"
        f'<content type="html">{escape(n["html"])}</content></entry>'
        for n in notas
    ]
    ultima = max((n["actualizada"] for n in notas), default=hoy().isoformat())
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<feed xmlns="http://www.w3.org/2005/Atom" xml:lang="es-CL">\n'
            f"<title>{NOMBRE}</title>\n<id>{SITIO}/</id>\n"
            f'<link href="{SITIO}/"/>\n<link rel="self" href="{SITIO}/feed.xml"/>\n'
            f"<author><name>{NOMBRE}</name></author>\n"
            f"<updated>{_momento(ultima)}</updated>\n"
            + "\n".join(entradas) + "\n</feed>\n")
