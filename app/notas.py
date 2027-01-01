"""Notas propias del diario: un archivo Markdown por nota en app/notas/.

El nombre del archivo es su dirección: `mi-nota.md` sale en `/nota/mi-nota`.
Parte con una cabecera entre `---`, con una clave por línea. `fuente` se repite,
una por fuente, como `Nombre | https://…`. Una nota sin fuentes no carga: es la
regla del diario, y es mejor que falle un test a que salga publicada así.

`ocultas.md` no es una nota: es la lista de las del robot que no se muestran.
"""
import re
from datetime import date
from pathlib import Path

import markdown

CARPETA = Path(__file__).parent / "notas"
OCULTAS = "ocultas.md"

SECCIONES = {
    "chile": "Startups Chile",
    "mundo": "Startups Mundo",
    "ciberseguridad": "Ciberseguridad",
}


class NotaInvalida(ValueError):
    """A la nota le falta algo obligatorio, o lo trae mal escrito."""


def leer(ruta):
    partes = ruta.read_text(encoding="utf-8").split("---\n", 2)
    if len(partes) != 3 or partes[0].strip():
        raise NotaInvalida(f"{ruta.name}: falta la cabecera entre ---")
    datos, fuentes = {}, []
    for linea in partes[1].splitlines():
        if not linea.strip():
            continue
        clave, _, valor = linea.partition(":")
        clave, valor = clave.strip(), valor.strip()
        if clave == "fuente":
            nombre, _, url = valor.rpartition(" | ")
            if not nombre or not url.startswith(("https://", "http://")):
                raise NotaInvalida(f"{ruta.name}: fuente mal escrita: {valor}")
            fuentes.append({"nombre": nombre, "url": url})
        else:
            datos[clave] = valor
    for clave in ("titulo", "bajada", "seccion", "fecha"):
        if not datos.get(clave):
            raise NotaInvalida(f"{ruta.name}: falta «{clave}»")
    if datos["seccion"] not in SECCIONES:
        raise NotaInvalida(f"{ruta.name}: no existe la sección {datos['seccion']}")
    if not fuentes:
        raise NotaInvalida(f"{ruta.name}: no trae ninguna fuente")
    try:
        date.fromisoformat(datos["fecha"])
        date.fromisoformat(datos.get("actualizada") or datos["fecha"])
    except ValueError as error:
        raise NotaInvalida(f"{ruta.name}: fecha mal escrita ({error})") from error
    return {
        "slug": ruta.stem,
        "titulo": datos["titulo"],
        "bajada": datos["bajada"],
        "seccion": datos["seccion"],
        "seccion_nombre": SECCIONES[datos["seccion"]],
        "fecha": datos["fecha"],
        "actualizada": datos.get("actualizada") or datos["fecha"],
        "fuentes": fuentes,
        "html": markdown.markdown(partes[2], extensions=["tables"]),
    }


def listar(seccion=None, carpeta=None):
    """Todas las notas, la más nueva primero."""
    notas = [leer(r) for r in sorted((carpeta or CARPETA).glob("*.md")) if r.name != OCULTAS]
    if seccion:
        notas = [n for n in notas if n["seccion"] == seccion]
    return sorted(notas, key=lambda n: n["fecha"], reverse=True)


def buscar(slug, carpeta=None):
    return next((n for n in listar(carpeta=carpeta) if n["slug"] == slug), None)


def ocultas(carpeta=None):
    """Los enlaces de las notas del robot que no se muestran.

    En la base siguen iguales: para volver a mostrar una, se borra su línea. Una
    línea mal escrita es un error, porque si no la nota seguiría a la vista.
    """
    ruta = (carpeta or CARPETA) / OCULTAS
    enlaces = []
    for linea in ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []:
        if not linea.startswith("- ") and "http" not in linea:
            continue
        hallada = re.fullmatch(r"- (https?://\S+) — \S.*", linea)
        if not hallada:
            raise NotaInvalida(f"{OCULTAS}: va «- enlace — por qué», y dice: {linea}")
        enlaces.append(hallada[1])
    return enlaces
