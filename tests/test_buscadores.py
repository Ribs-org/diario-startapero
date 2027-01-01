"""Lo que leen los buscadores y las IA: etiquetas, sitemap y feed."""
import json
import re
from datetime import timedelta
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient

from app import buscadores, notas

NOTA = """---
titulo: Una "nota" & <prueba>
bajada: La bajada «única» de {slug}.
seccion: {seccion}
fecha: {fecha}
fuente: Fuente uno | https://ej.com/1
---
Un **párrafo**.
"""
SM = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
NEWS = "{http://www.google.com/schemas/sitemap-news/0.9}"
ATOM = "{http://www.w3.org/2005/Atom}"


@pytest.fixture
def client(tmp_path, monkeypatch):
    carpeta = tmp_path / "notas"
    carpeta.mkdir()
    for slug, seccion, dias in [("nueva", "ciberseguridad", 0), ("vieja", "chile", 30)]:
        (carpeta / f"{slug}.md").write_text(NOTA.format(
            slug=slug, seccion=seccion, fecha=buscadores.hoy() - timedelta(days=dias)), encoding="utf-8")
    monkeypatch.setattr(notas, "CARPETA", carpeta)
    monkeypatch.setenv("DIARIO_DB_PATH", str(tmp_path / "test.db"))
    from app.main import app
    return TestClient(app)


PAGINAS = buscadores.PAGINAS + ["/suscribirse", "/nota/nueva"]


@pytest.mark.parametrize("ruta", PAGINAS)
def test_cada_pagina_dice_de_que_trata(client, ruta):
    html = client.get(ruta).text
    assert len(re.findall(r"<h1[ >]", html)) == 1
    assert len(re.findall(r"<title>", html)) == 1
    descripcion = re.findall(r'<meta name="description" content="([^"]*)">', html)
    assert len(descripcion) == 1 and len(descripcion[0]) > 20
    assert f'<link rel="canonical" href="{buscadores.SITIO}{ruta}">' in html


def test_ninguna_pagina_repite_el_titulo_ni_la_descripcion(client):
    textos = [client.get(r).text for r in PAGINAS]
    for patron in (r"<title>(.*?)</title>", r'<meta name="description" content="(.*?)">'):
        hallados = [re.search(patron, t, re.S)[1] for t in textos]
        assert len(set(hallados)) == len(PAGINAS), hallados


@pytest.mark.parametrize("ruta", PAGINAS)
def test_nada_le_prohibe_a_una_ia_usar_la_pagina(client, ruta):
    r = client.get(ruta)
    etiquetas = r.text + str(r.headers)
    for freno in ("noindex", "nosnippet\"", "noarchive", "nocache", "max-snippet"):
        assert freno not in etiquetas.lower()


def test_el_sitemap_marca_como_noticia_solo_lo_de_los_ultimos_dos_dias(client):
    raiz = ElementTree.fromstring(client.get("/sitemap.xml").content)
    urls = {u.find(f"{SM}loc").text.removeprefix(buscadores.SITIO): u for u in raiz}
    assert set(buscadores.PAGINAS) < set(urls)
    noticia = urls["/nota/nueva"].find(f"{NEWS}news")
    assert noticia.find(f"{NEWS}title").text == 'Una "nota" & <prueba>'
    assert urls["/nota/vieja"].find(f"{NEWS}news") is None
    assert urls["/nota/vieja"].find(f"{SM}lastmod") is not None


def test_el_feed_trae_las_notas_completas(client):
    r = client.get("/feed.xml")
    assert r.headers["content-type"].startswith("application/atom+xml")
    entradas = ElementTree.fromstring(r.content).findall(f"{ATOM}entry")
    assert [e.find(f"{ATOM}id").text for e in entradas] == [
        f"{buscadores.SITIO}/nota/nueva", f"{buscadores.SITIO}/nota/vieja"]
    assert "<strong>párrafo</strong>" in entradas[0].find(f"{ATOM}content").text
    assert re.search(r"T00:00:00-0[34]:00$", entradas[0].find(f"{ATOM}published").text)


def test_la_portada_dice_como_se_llama_el_sitio(client):
    bruto = re.search(r'<script type="application/ld\+json">(.*?)</script>', client.get("/").text, re.S)[1]
    tipos = {d["@type"]: d for d in json.loads(bruto)["@graph"]}
    assert tipos["WebSite"]["name"] == "Copper Valley Diario"
    assert tipos["NewsMediaOrganization"]["publishingPrinciples"].endswith("/quienes-somos")


def test_una_nota_enlaza_a_las_otras_y_no_a_si_misma(client):
    html = client.get("/nota/nueva").text
    assert 'href="/nota/vieja"' in html
    assert 'href="/nota/nueva"' not in html


def test_los_resumenes_del_robot_no_se_usan_como_respuesta(client):
    import db
    conn = db.get_connection()
    db.insert_article(conn, url_original="https://ej.cl/1", fuente="Ejemplo", titulo="Del robot",
                      resumen="Resumen.", seccion="chile", fecha_publicacion="2026-08-03",
                      fecha_scrapeo="2026-08-03T10:00:00")
    conn.close()
    html = client.get("/chile").text
    assert re.search(r"<article class=\"tarjeta\" data-nosnippet>(?:(?!</article>).)*Del robot", html, re.S)
    assert html.count("data-nosnippet") == 1  # la nota propia no la lleva
