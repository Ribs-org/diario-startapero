"""Lo que leen los buscadores y las IA: etiquetas, sitemap, feed e IndexNow."""
import json
import re
from datetime import timedelta
from xml.etree import ElementTree

import httpx
import pytest
from fastapi.testclient import TestClient

from app import buscadores, notas
from scripts import avisar_buscadores as avisar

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


def test_la_clave_de_indexnow_esta_en_la_raiz(client):
    r = client.get(f"/{buscadores.CLAVE_INDEXNOW}.txt")
    assert r.text == buscadores.CLAVE_INDEXNOW
    assert r.headers["content-type"].startswith("text/plain")


@pytest.mark.parametrize("archivos, rutas", [
    (["app/notas/nueva.md"], ["/nota/nueva", "/", "/ciberseguridad"]),
    (["app/notas/borrada.md"], ["/nota/borrada", "/", "/chile", "/mundo", "/ciberseguridad"]),
    (["app/notas/ocultas.md"], ["/", "/chile", "/mundo"]),
    (["app/financiamiento.py", "README.md"], ["/financiamiento"]),
    (["app/main.py", "tests/test_web.py"], []),
])
def test_avisa_solo_las_paginas_que_cambiaron(client, archivos, rutas):
    assert avisar.rutas_cambiadas(archivos) == rutas


def cliente_falso(responder):
    return httpx.Client(transport=httpx.MockTransport(responder))


def test_el_aviso_lleva_lo_que_pide_indexnow():
    vistos = []

    def responder(pedido):
        vistos.append((str(pedido.url), json.loads(pedido.content)))
        return httpx.Response(202)

    assert avisar.avisar(cliente_falso(responder), ["/nota/nueva"]) == 202
    url, cuerpo = vistos[0]
    assert url == "https://api.indexnow.org/indexnow"
    assert cuerpo == {"host": "diario-startapero.vercel.app", "key": buscadores.CLAVE_INDEXNOW,
                      "urlList": ["https://diario-startapero.vercel.app/nota/nueva"]}


def test_si_indexnow_rechaza_el_aviso_se_nota():
    with pytest.raises(SystemExit, match="403"):
        avisar.avisar(cliente_falso(lambda _: httpx.Response(403)), ["/"])


def test_no_avisa_una_nota_que_todavia_no_esta_en_linea(client):
    faltaba = iter([404, 200])
    pedidos = []

    def responder(pedido):
        pedidos.append(pedido.url.path)
        es_nota = pedido.url.path.startswith("/nota/")
        return httpx.Response(next(faltaba) if es_nota else 200)

    avisar.esperar_en_linea(cliente_falso(responder), ["/nota/nueva", "/nota/borrada"], pausa=0)
    assert pedidos.count("/nota/nueva") == 2
    assert "/nota/borrada" not in pedidos
    with pytest.raises(SystemExit, match="/nota/nueva"):
        avisar.esperar_en_linea(cliente_falso(lambda _: httpx.Response(404)), ["/nota/nueva"],
                                intentos=2, pausa=0)
