import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from app import telemetria
from app.main import app, get_db
import db

PERSONA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36"
CHATGPT = "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot"


@pytest.fixture
def enviados(monkeypatch):
    lista = []

    async def anotar(cuerpo):
        lista.append(cuerpo)

    monkeypatch.setenv("POSTHOG_KEY", "phc_prueba")
    monkeypatch.setattr(telemetria, "_enviar", anotar)
    return lista


@pytest.fixture
def cliente(tmp_path):
    def db_de_prueba():
        conexion = db.get_connection(tmp_path / "test.db")
        try:
            yield conexion
        finally:
            conexion.close()

    app.dependency_overrides[get_db] = db_de_prueba
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("ua, evento, uso", [
    (PERSONA, "$pageview", None),
    (CHATGPT, "lectura_ia", "responder"),
    ("Mozilla/5.0 (compatible; OAI-SearchBot/1.4; +https://openai.com/searchbot)", "lectura_ia", "buscar"),
    ("Mozilla/5.0 (compatible; ClaudeBot/1.0; +claudebot@anthropic.com)", "lectura_ia", "entrenar"),
    ("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)", "lectura_ia", "buscar"),
    ("Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)", "lectura_ia", "buscar"),
    ("meta-externalagent/1.1 (+https://developers.facebook.com/docs/sharing/webmasters/crawler)", "lectura_ia", "entrenar"),
    ("Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)", "lectura_robot", None),
    ("curl/8.5.0", "lectura_robot", None),
    ("", "lectura_robot", None),
])
def test_clasifica_a_quien_lee(ua, evento, uso):
    nombre, datos = telemetria.clasificar(ua)
    assert (nombre, datos.get("uso")) == (evento, uso)


def test_una_visita_manda_un_evento_sin_datos_personales(cliente, enviados):
    r = cliente.get("/ciberseguridad?utm_source=x&correo=ana@ejemplo.cl", headers={
        "user-agent": PERSONA, "x-forwarded-for": "200.1.2.3", "x-vercel-ip-country": "CL",
        "referer": "https://www.google.com/search?q=algo+privado"})
    assert r.status_code == 200
    [evento] = enviados
    assert evento["event"] == "$pageview"
    assert evento["properties"] == {
        "$pathname": "/ciberseguridad", "$referring_domain": "www.google.com",
        "utm_source": "x", "pais": "CL",
        "$process_person_profile": False, "$geoip_disable": True}
    texto = json.dumps(evento)
    for privado in ("200.1.2.3", "ana@", "privado", "Mozilla"):
        assert privado not in texto


def test_no_cuenta_estaticos_errores_ni_robots_txt(cliente, enviados):
    for ruta in ("/static/style.css", "/nota/no-existe", "/robots.txt", "/sitemap.xml", "/favicon.ico"):
        cliente.get(ruta, headers={"user-agent": PERSONA})
    assert enviados == []


def test_la_suscripcion_se_cuenta_sin_nombre_ni_correo(cliente, enviados):
    datos = {"nombre": "Ana", "email": "ana@ejemplo.cl", "origen": "modal"}
    cliente.post("/suscribirse", data=datos, headers={"accept": "application/json"})
    [evento] = enviados
    assert evento["event"] == "suscripcion"
    assert evento["properties"]["origen"] == "modal"
    assert "ana" not in json.dumps(evento).lower()


@pytest.mark.parametrize("datos", [
    {"nombre": "Ana", "email": "malo"},
    {"nombre": "Ana", "email": "ana@ejemplo.cl", "sitio_web": "spam"},
])
def test_un_alta_que_no_se_guarda_no_se_cuenta(cliente, enviados, datos):
    cliente.post("/suscribirse", data=datos, headers={"accept": "application/json"})
    assert enviados == []


def test_sin_clave_no_manda_nada(cliente, enviados, monkeypatch):
    monkeypatch.delenv("POSTHOG_KEY")
    assert cliente.get("/ciberseguridad", headers={"user-agent": PERSONA}).status_code == 200
    assert enviados == []


def test_si_posthog_falla_la_pagina_sale_igual(cliente, enviados, monkeypatch):
    async def falla(cuerpo):
        raise RuntimeError("caído")

    monkeypatch.setattr(telemetria, "_enviar", falla)
    assert cliente.get("/ciberseguridad", headers={"user-agent": PERSONA}).status_code == 200


def test_una_procedencia_mal_escrita_no_bota_la_pagina(cliente, enviados):
    r = cliente.get("/ciberseguridad", headers={"user-agent": PERSONA, "referer": "http://[mal"})
    assert r.status_code == 200
    assert "$referring_domain" not in enviados[0]["properties"]


def test_si_posthog_se_demora_la_pagina_no_lo_espera(cliente, enviados, monkeypatch):
    async def lento(cuerpo):
        await asyncio.sleep(5)

    monkeypatch.setattr(telemetria, "_enviar", lento)
    monkeypatch.setattr(telemetria, "ESPERA", 0.05)
    inicio = time.monotonic()
    assert cliente.get("/ciberseguridad", headers={"user-agent": PERSONA}).status_code == 200
    assert time.monotonic() - inicio < 2
