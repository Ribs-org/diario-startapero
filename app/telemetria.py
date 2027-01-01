"""Cuenta visitas, lecturas de robots y suscripciones, y las manda a PostHog.

Se mide en el servidor porque los robots de las IA no corren JavaScript, y así
la página no lleva cookies ni código de terceros. No sale nada que identifique a
quien lee: ni la IP, ni el user-agent completo, ni el enlace entero de donde
viene, ni el correo de quien se suscribe. Sin POSTHOG_KEY no se manda nada.
"""
import asyncio
import logging
import os
import re
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

POSTHOG = "https://us.i.posthog.com/i/v0/e/"
ESPERA = 1.0  # segundos en total: si PostHog no contesta, la página sale igual

# Nombre en el user-agent: (empresa, para qué entra). «responder» es lo que más
# importa: alguien le preguntó algo a la IA, y ella abrió la nota.
# https://developers.openai.com/api/docs/bots
# https://docs.perplexity.ai/guides/bots
# https://support.claude.com/en/articles/8896518
# https://docs.mistral.ai/robots
# https://developers.facebook.com/documentation/sharing/webmasters/web-crawlers
# https://duckduckgo.com/duckduckgo-help-pages/results/duckassistbot
# https://search.brave.com/help/brave-search-crawler
ROBOTS_IA = {
    "ChatGPT-User": ("OpenAI", "responder"),
    "OAI-SearchBot": ("OpenAI", "buscar"),
    "GPTBot": ("OpenAI", "entrenar"),
    "Claude-User": ("Anthropic", "responder"),
    "Claude-SearchBot": ("Anthropic", "buscar"),
    "ClaudeBot": ("Anthropic", "entrenar"),
    "Perplexity-User": ("Perplexity", "responder"),
    "PerplexityBot": ("Perplexity", "buscar"),
    # Bing le da resultados a Copilot, a DuckDuckGo y a una parte de ChatGPT, y
    # Googlebot, a los resúmenes con IA de Google. Brave, a una parte de Claude.
    "bingbot": ("Microsoft", "buscar"),
    "Googlebot": ("Google", "buscar"),
    "BraveSearchBot": ("Brave", "buscar"),
    "DuckAssistBot": ("DuckDuckGo", "responder"),
    "Meta-WebIndexer": ("Meta", "buscar"),
    "Meta-ExternalFetcher": ("Meta", "responder"),
    "Meta-ExternalAgent": ("Meta", "entrenar"),
    "MistralAI-User": ("Mistral", "responder"),
    "MistralAI-Index": ("Mistral", "buscar"),
    "MistralAI-Training": ("Mistral", "entrenar"),
}
OTRO_ROBOT = re.compile(r"bot|crawl|spider|slurp|preview|externalhit|headless|monitor", re.I)
UTM = re.compile(r"[\w.-]{1,40}")
PAIS = re.compile(r"[A-Z]{2}")


def clasificar(user_agent):
    """Devuelve (evento, propiedades) según quién pide la página."""
    for nombre, (empresa, uso) in ROBOTS_IA.items():
        if nombre.lower() in user_agent.lower():
            return "lectura_ia", {"robot": nombre, "empresa": empresa, "uso": uso}
    if "Mozilla/" not in user_agent or OTRO_ROBOT.search(user_agent):
        return "lectura_robot", {}
    return "$pageview", {}


def _procedencia(request):
    """Solo el dominio de donde viene: el enlace entero puede traer una búsqueda."""
    datos = {}
    try:
        dominio = urlsplit(request.headers.get("referer", "")).hostname
    except ValueError:
        dominio = None
    if dominio and dominio != request.url.hostname:
        datos["$referring_domain"] = dominio
    utm = request.query_params.get("utm_source", "")
    if UTM.fullmatch(utm):
        datos["utm_source"] = utm
    pais = request.headers.get("x-vercel-ip-country", "")
    if PAIS.fullmatch(pais):
        datos["pais"] = pais
    return datos


def evento_de(request, response):
    """El evento que corresponde a esta respuesta, o None si no se cuenta."""
    anotado = getattr(request.state, "evento", None)
    if anotado:
        nombre, datos = anotado
    elif (request.method == "GET" and response.status_code == 200
            and response.headers.get("content-type", "").startswith("text/html")):
        nombre, datos = clasificar(request.headers.get("user-agent", ""))
    else:
        return None
    return nombre, {**datos, **_procedencia(request), "$pathname": request.url.path}


async def _enviar(cuerpo):
    async with httpx.AsyncClient(timeout=ESPERA) as cliente:
        (await cliente.post(POSTHOG, json=cuerpo)).raise_for_status()


async def medir(request, call_next):
    """Middleware. Espera el envío: tras responder, Vercel puede congelar la función."""
    response = await call_next(request)
    clave = os.environ.get("POSTHOG_KEY")
    if not clave:
        return response
    try:
        evento = evento_de(request, response)
        if evento:
            nombre, datos = evento
            await asyncio.wait_for(_enviar({
                "api_key": clave,
                "event": nombre,
                "distinct_id": str(uuid4()),  # al azar: se cuentan visitas, no personas
                "properties": {**datos, "$process_person_profile": False,
                               "$geoip_disable": True},
            }), ESPERA)
    except Exception as error:  # medir nunca puede botar una página
        logging.getLogger(__name__).warning("telemetría: %s", type(error).__name__)
    return response
