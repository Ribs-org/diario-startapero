import json
import re

import pytest
from fastapi.testclient import TestClient

from app import notas

BUENA = """---
titulo: Una "nota" & <prueba>
bajada: La bajada.
seccion: ciberseguridad
fecha: 2026-12-27
fuente: Fuente uno | https://ej.com/1
---
Un **párrafo**.
"""


@pytest.fixture
def carpeta(tmp_path, monkeypatch):
    destino = tmp_path / "notas"
    destino.mkdir()
    (destino / "de-prueba.md").write_text(BUENA, encoding="utf-8")
    monkeypatch.setattr(notas, "CARPETA", destino)
    monkeypatch.setenv("DIARIO_DB_PATH", str(tmp_path / "test.db"))
    return destino


@pytest.fixture
def client(carpeta):
    from app.main import app
    return TestClient(app)


def test_las_notas_publicadas_son_validas():
    """Lee las de verdad: una nota sin fuente o sin fecha no pasa de aquí."""
    notas.listar()


@pytest.mark.parametrize("quitar", ["titulo", "bajada", "seccion", "fecha", "fuente"])
def test_sin_un_dato_obligatorio_no_carga(carpeta, quitar):
    ruta = carpeta / "de-prueba.md"
    ruta.write_text(re.sub(rf"(?m)^{quitar}:.*\n", "", BUENA), encoding="utf-8")
    with pytest.raises(notas.NotaInvalida):
        notas.listar()


def test_la_nota_tiene_pagina_con_fuentes_y_datos(client):
    r = client.get("/nota/de-prueba")
    assert r.status_code == 200
    assert "<strong>párrafo</strong>" in r.text
    assert 'href="https://ej.com/1"' in r.text
    assert "<prueba>" not in r.text
    bruto = re.search(r'<script type="application/ld\+json">(.*?)</script>', r.text, re.S)[1]
    datos = json.loads(bruto)
    assert datos["headline"] == 'Una "nota" & <prueba>'
    assert datos["datePublished"] == "2026-12-27"


def test_una_nota_que_no_existe_da_404(client):
    assert client.get("/nota/no-existe").status_code == 404


def test_la_nota_sale_en_portada_seccion_y_sitemap(client):
    for ruta in ("/", "/ciberseguridad", "/sitemap.xml"):
        r = client.get(ruta)
        assert r.status_code == 200
        assert "/nota/de-prueba" in r.text
    assert "/nota/de-prueba" not in client.get("/chile").text


def test_robots_apunta_al_sitemap(client):
    r = client.get("/robots.txt")
    assert "/sitemap.xml" in r.text


def test_ocultas_no_es_una_nota_y_da_los_enlaces(tmp_path):
    (tmp_path / "ocultas.md").write_text("Las que no se muestran.\n\n- https://ej.cl/1 — Fechas mal.\n", encoding="utf-8")
    assert notas.listar(carpeta=tmp_path) == []
    assert notas.ocultas(tmp_path) == ["https://ej.cl/1"]


def test_sin_la_lista_no_se_oculta_nada(tmp_path):
    assert notas.ocultas(tmp_path) == []


@pytest.mark.parametrize("linea", ["- https://ej.cl/1", "https://ej.cl/1 — sin guion", "- ej.cl/1 — sin https", "* https://ej.cl/1 — asterisco"])
def test_una_linea_mal_escrita_es_un_error(tmp_path, linea):
    (tmp_path / "ocultas.md").write_text(linea + "\n", encoding="utf-8")
    with pytest.raises(notas.NotaInvalida):
        notas.ocultas(tmp_path)


def test_la_lista_del_diario_esta_bien_escrita():
    assert all(e.startswith("https://") for e in notas.ocultas())
