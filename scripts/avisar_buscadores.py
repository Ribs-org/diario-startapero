"""Le avisa a IndexNow qué páginas cambiaron, apenas están en línea.

IndexNow es gratis y no pide cuenta. Lo usan Bing y otros; Google no. Bing le da
resultados a Copilot, a DuckDuckGo y a una parte de ChatGPT.

    python -m scripts.avisar_buscadores               # lo que cambió en el último commit
    python -m scripts.avisar_buscadores --todas       # todas las páginas del sitemap
    python -m scripts.avisar_buscadores --solo-mostrar   # no manda nada

Lo corre `.github/workflows/avisar-buscadores.yml` después de cada despliegue.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

import httpx

from app import notas
from app.buscadores import CLAVE_INDEXNOW, PAGINAS, SITIO

INDEXNOW = "https://api.indexnow.org/indexnow"
PAGINA_DE = {
    "app/financiamiento.py": "/financiamiento",
    "app/comunidades.py": "/comunidades",
    "app/templates/quienes_somos.html": "/quienes-somos",
}


def rutas_cambiadas(archivos):
    """Las páginas que cambian con esos archivos. Una nota borrada también se avisa."""
    rutas = []
    for archivo in map(Path, archivos):
        if archivo.parent == Path("app/notas") and archivo.suffix == ".md":
            if archivo.name == notas.OCULTAS:
                rutas += ["/", "/chile", "/mundo"]
                continue
            nota = notas.buscar(archivo.stem)
            rutas += [f"/nota/{archivo.stem}", "/"]
            rutas += [f"/{s}" for s in ([nota["seccion"]] if nota else notas.SECCIONES)]
        elif archivo.as_posix() in PAGINA_DE:
            rutas.append(PAGINA_DE[archivo.as_posix()])
    return list(dict.fromkeys(rutas))


def archivos_del_ultimo_commit():
    """Contra el primer padre: sirve igual si el PR se fusionó con merge o con squash."""
    return subprocess.run(["git", "diff", "--name-only", "HEAD^1", "HEAD"],
                          check=True, capture_output=True, text=True).stdout.splitlines()


def esperar_en_linea(cliente, rutas, intentos=10, pausa=6):
    """Espera a que las notas nuevas respondan: avisar antes manda al robot a un 404."""
    faltan = [f"/{CLAVE_INDEXNOW}.txt"] + [
        r for r in rutas if r.startswith("/nota/") and notas.buscar(r.removeprefix("/nota/"))]
    for intento in range(intentos):
        faltan = [r for r in faltan if cliente.get(SITIO + r).status_code != 200]
        if not faltan:
            return
        if intento < intentos - 1:
            time.sleep(pausa)
    raise SystemExit(f"No están en línea: {', '.join(faltan)}")


def avisar(cliente, rutas):
    r = cliente.post(INDEXNOW, json={
        "host": SITIO.removeprefix("https://"),
        "key": CLAVE_INDEXNOW,
        "urlList": [SITIO + ruta for ruta in rutas],
    })
    # 202: recibido, y todavía le falta comprobar la clave. Es normal la primera vez.
    if r.status_code not in (200, 202):
        raise SystemExit(f"IndexNow respondió {r.status_code}: {r.text[:200]}")
    return r.status_code


def main(argumentos=None):
    opciones = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    opciones.add_argument("--todas", action="store_true")
    opciones.add_argument("--solo-mostrar", action="store_true")
    pedido = opciones.parse_args(argumentos)
    if pedido.todas:
        rutas = PAGINAS + [f"/nota/{n['slug']}" for n in notas.listar()]
    else:
        rutas = rutas_cambiadas(archivos_del_ultimo_commit())
    if not rutas:
        print("No cambió ninguna página: no hay nada que avisar.")
        return
    print("\n".join(SITIO + r for r in rutas))
    if pedido.solo_mostrar:
        return
    with httpx.Client(timeout=20) as cliente:
        esperar_en_linea(cliente, rutas)
        print(f"IndexNow: {avisar(cliente, rutas)}")


if __name__ == "__main__":
    main(sys.argv[1:])
