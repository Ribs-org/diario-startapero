# Copper Valley Diario

Diario web de noticias de startups y emprendimiento, con dos secciones de
noticias — **Startups Chile** y **Startups Mundo** — y dos directorios:
**Financiamiento** y **Comunidades**. Un scraper diario lee fuentes RSS, filtra
y clasifica cada noticia con Claude y publica un titular y resumen propios que
citan y enlazan la fuente original.

Los dos directorios son estáticos: no pasan por el scraper ni por la base de
datos. Los listados viven en `app/financiamiento.py` y `app/comunidades.py`,
sus logos en `app/static/logos/` y la ficha que comparten en
`app/templates/_ficha.html`.

El botón **Suscribirse** de la navegación abre un modal con el formulario del
newsletter, y la página `/suscribirse` muestra el mismo formulario para
compartir por enlace. Ambos guardan nombre y correo en la tabla
`suscriptores`. Por ahora solo se junta la lista: el diario no envía correos.

## Notas propias

Cada nota es un archivo en `app/notas/`, y su nombre es su dirección:
`mi-nota.md` sale en `/nota/mi-nota`. La cabecera lleva `titulo`, `bajada`,
`seccion` (`chile`, `mundo` o `ciberseguridad`), `fecha`, `actualizada` si se
corrigió, y una línea `fuente: Nombre | https://…` por cada fuente. Sin fuentes,
la nota no carga y los tests fallan. Las notas salen en la portada, en su
sección, en `/sitemap.xml` y en `/feed.xml`.

Los tests corren solos en cada PR (`.github/workflows/tests.yml`).

## Que nos encuentren los buscadores y las IA

Una IA cita lo que su buscador ya encontró. Por eso lo que importa aquí es que
se enteren de cada nota y que la entiendan. Está en `app/buscadores.py`:

- **`/sitemap.xml`**: las páginas y las notas propias. Las de los últimos dos
  días llevan además los datos que pide Google Noticias.
- **`/feed.xml`**: las notas propias completas, en Atom.
- **Aviso al publicar:** cuando Vercel termina un despliegue,
  `.github/workflows/avisar-buscadores.yml` le manda a
  [IndexNow](https://www.indexnow.org/documentation) las páginas que cambiaron.
  Lo usan Bing y otros; Google no. A mano, con todas las páginas: Actions →
  "Avisar a los buscadores", o `python -m scripts.avisar_buscadores --todas`.
- **Los resúmenes del robot llevan `data-nosnippet`:** se ven igual, pero los
  buscadores no los usan como si fueran la respuesta del diario.
- **Cada página tiene su título, su descripción y un solo `h1`.** Hay un test.
- **Google Search Console y Bing Webmaster Tools:** el código de cada uno va en
  las variables `GOOGLE_VERIFICACION` y `BING_VERIFICACION` de Vercel.

No hay `llms.txt` ni copias en Markdown, a propósito: Google dice que no los
usa, y en un estudio de 137.000 sitios el 97% de los `llms.txt` no recibió ni una
visita en un mes ([Google](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide),
[Ahrefs](https://ahrefs.com/blog/llmstxt-study/)).

## Telemetría

`app/telemetria.py` cuenta en el servidor y manda a PostHog, si existe la
variable `POSTHOG_KEY` (la clave pública del proyecto, solo en Production):

| Evento | Qué cuenta |
|---|---|
| `$pageview` | Una página abierta por una persona |
| `lectura_ia` | Una página leída por un robot de IA: `robot`, `empresa` y `uso` (`responder`, `buscar` o `entrenar`) |
| `lectura_robot` | Los demás robots |
| `suscripcion` | Un alta al newsletter que salió bien: `origen` |

Cada evento lleva la ruta y, si se sabe, el dominio de donde viene, `utm_source`
y el país. No lleva IP, cookies ni correos. Cuenta visitas, no personas. Los
robots se reconocen por el nombre que declaran, y ese nombre se puede falsear.

## Producción

- **Sitio:** https://diario-startapero.vercel.app (Vercel, lee Turso)
- **Scraper:** GitHub Actions, diario a las 11:00 UTC (`.github/workflows/scraper.yml`);
  corrida manual: pestaña Actions → "Scraper diario" → Run workflow.
- **Base de datos:** Turso (`copper-valley-news`). Credenciales: secrets del
  repo (Actions) y environment variables (Vercel).
- **Ocultar una nota del robot:** una línea en `app/notas/ocultas.md`, con el
  enlace de su fuente y por qué. Para volver a mostrarla, se borra la línea.
- **Ver los suscriptores del newsletter:** en https://app.turso.tech → la BD →
  SQL console:
  `SELECT nombre, email, fecha_alta, origen FROM suscriptores ORDER BY id DESC;`
  (`origen` dice si el alta vino del modal o de la página `/suscribirse`).

## Desarrollo local

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest -q          # tests (siempre SQLite local)
.venv\Scripts\uvicorn.exe app.main:app --port 8000   # sitio local con diario.db local
.venv\Scripts\python.exe -m scraper.run        # corrida local (BD local, salvo TURSO_* en el entorno)
```

- Validar fuentes RSS: `.venv\Scripts\python.exe -m scripts.validar_fuentes`
- Agregar una ficha a Financiamiento o Comunidades: sumarla a
  `app/financiamiento.py` o `app/comunidades.py` y correr
  `.venv\Scripts\python.exe -m scripts.descargar_logos` para bajar su logo al
  repo. Si el sitio no publica un logo usable, la ficha muestra el monograma.
- Revisar que los enlaces de ambos directorios sigan vivos:
  `.venv\Scripts\python.exe -m scripts.validar_directorios`
- `app/static/favicon.png` es el emblema del logo recortado en cuadrado
  (region 163,38 275x220 de `logo.png`, centrada sobre el fondo marfil).
- BD local de desarrollo: `diario.db` (SQLite) en la raíz del repo.
