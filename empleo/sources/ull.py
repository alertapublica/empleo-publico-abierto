"""Universidad de La Laguna: contratos laborales de personal investigador y técnico con cargo a proyectos.

El portal de convocatorias (WordPress) tiene una página por categoría. Entra solo «Contratos laborales con cargo a
proyectos» (decisión del usuario del 2026-12-04): una tabla (`#table_convocatorias`) sin paginar con todo el
histórico (627 filas desde 2017, 48 de 2026), con título, «Creado», «Modificado», «Fin» y categorías. Fuera: el
PTGAS laboral (en 2026 solo concursos-oposición restringidos), el PDI laboral (profesorado: bolsas, concursos,
plazas vinculadas; los contratos de investigación del PDI son estos mismos), los programas (predoctorales, Viera y
Clavijo, Catalina Ruiz, INITIUM) y las categorías vecinas de OTC-OPE, SEGAI y apoyo a la gestión de I+D+i (una o
dos al año, con otro formato).

**El listado no da el plazo**: «Fin» va vacía en todas las filas, y en la ficha, «Fecha fin del plazo de
presentación de solicitudes», también. El plazo está en un párrafo de la ficha: «El plazo de presentación de
solicitudes comenzará el 23 de noviembre de 2026 y finalizará el 4 de diciembre de 2026» (a veces «el día 28 de
octubre», «comenzará 10 de diciembre», «finalizará 4 de diciembre», «de 2.026», sin hora). Debajo se acumulan las novedades: listas de admitidos, «Plazo para
reclamar desde…», «Plazo para presentar alegaciones…», que no se miran. Una ficha sin ese párrafo, con dos plazos
distintos o con una ampliación o prórroga del plazo de solicitudes detiene la fuente (por párrafo: no cuentan las de
alegaciones, reclamaciones o subsanación ni las negadas, como «No modifica ni amplía plazos establecidos para
presentación de solicitudes», de una corrección de errores de la 2026_26_I). Por eso se abren solo las fichas creadas en los últimos
`WINDOW_DAYS` días (unas 20 el 2026-12-04): el plazo dura dos semanas y empieza, como mucho, unos días antes de que
se cree la fila (2026_24_I: creada el 5/11, plazo del 27/10 al 10/11). Cuatro en plazo el 2026-12-04.

La ficha (`#main_content`) lleva la cabecera (`div.informacion-general`: título, fechas, categorías y «Acceso al
documento de la convocatoria», el anuncio del BOULL en la sede) y luego párrafos sueltos: la resolución (enlace a
Google Drive), el plazo y las novedades. El HTML está mal cerrado y la barra lateral y el pie quedan dentro del
mismo contenedor: se copian los párrafos hasta el primer `div`, más el enlace a la sede.

Título (decisión del usuario del 2026-12-04): «categoría · subárea», los dos del título del portal: «Convocatoria de
(un) contrato de un técnico con cargo a proyecto. Subárea de Economía (Ref. 2026_23_I)» → «Técnico · Economía». El
nombre del proyecto solo lo da la ficha entre «» en 6 de 27 casos (el resto nombra el programa que lo financia), y el
PDF del BOULL lo trae en una tabla por columnas. Sin subárea, el proyecto entre «» que sigue a «proyecto» en la ficha
(«ATLAHUB. Atlantic Hubs…»; solo en el primer párrafo, la resolución, no en las novedades); si tampoco hay, la
categoría sola. Un título que no sea «… con cargo a proyecto/convenio»
ni lleve detrás solo la subárea detiene la fuente.

Identificador y código: la referencia literal («2026_23_I»; la «I» o la «T» del final, tal cual); sin referencia,
el slug de la ficha; la misma referencia en dos fichas detiene. Sin municipio: los contratos van a grupos de toda la universidad. Robots.txt sin vetos para un
cliente genérico. Sondeo de Codex (encargo 53) y lectura puntual del 2026-12-04.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from html import escape

from bs4 import BeautifulSoup, Tag

from ..dates import spanish_date
from ..http import Client
from ..model import ListedOffer, OfferDetail, SourceLayoutError, deadline_passed
from ..sanitize import sanitize
from .base import Source

PORTAL = "https://www.ull.es/portal/convocatorias/"
LIST = PORTAL + "categorias/contratos-laborales-con-cargo-a-proyectos/"
COMPANY = "Universidad de La Laguna"
HEADS = ["Convocatoria", "Creado", "Modificado", "Fin", "Categorías"]
WINDOW_DAYS = 45
MONTHS = "Ene Feb Mar Abr May Jun Jul Ago Sep Oct Nov Dic".split()
DAY = re.compile(r"(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})")  # «20 Nov 2026», «02 Dic 2026»
FICHA = re.compile(r"^https://www\.ull\.es/portal/convocatorias/convocatoria/([a-z0-9_-]+)/$")
NAME = re.compile(r"Convocatoria\s+(?:de\s+)?(?:(?:un|una)\s+)?(?:contrato\s+(?:de\s+)?(?:(?:un|una)\s+)?)?"
                  r"(?P<category>.+?)\s+con\s+cargo\s+a\s+(?:proyecto|convenio)\b(?P<rest>.*)", re.I)
REF = re.compile(r"\(\s*Ref\.?\s*(\d{4}_\d+_[A-Z])\s*\)\s*\.?\s*$", re.I)
SUBAREA = re.compile(r"Sub[áa]reas?(?:\s*:\s*|\s+de\s+|\s+)(?P<subarea>(?!de$).+)", re.I)  # no «Subárea de»
PROJECT = re.compile(r"\bproyecto\s+«([^«»]+)»")
MONTH = r"[a-záéíóú]+"
PERIOD = re.compile(
    rf"El\s+plazo\s+(?:de|para\s+la)\s+presentación\s+de\s+solicitudes\s+comenzará\s+(?:el\s+)?(?:día\s+)?(\d{{1,2}})\s+de\s+"
    rf"({MONTH})(?:\s+del?\s+(\d\.?\d{{3}})\b)?,?\s+y\s+finalizará\s+(?:el\s+)?(?:día\s+)?(\d{{1,2}})\s+de\s+({MONTH})\s+"
    rf"del?\s+(\d\.?\d{{3}})\b", re.I)  # «2.026», de la 2026_53_I
# Una ampliación o prórroga del plazo de solicitudes detiene: un párrafo que nombra la ampliación y las solicitudes,
# no otros plazos (alegaciones, reclamaciones, subsanación) y no la niega («No modifica ni amplía plazos establecidos
# para presentación de solicitudes», 2026_26_I; «no se amplía», «no supone una ampliación»).
EXTENDED = re.compile(r"\bampl[ií]a\w*|\bampliaci[óo]n|\bpr[óo]rroga\w*|\bprorrog\w*", re.I)
APPLICATIONS = re.compile(r"\bsolicitudes\b", re.I)
OTHER_TERMS = re.compile(r"\balega|\breclama|\bsubsana", re.I)  # alegaciones, alegar, reclamar, subsanación…
DENIED = re.compile(r"\bno\b(?:\s+\S+){0,5}?\s+(?:ampl[ií]a\w*|ampliaci[óo]n|pr[óo]rroga\w*|prorrog\w*)", re.I)


def _clean(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def _day(text: str) -> str:
    found = DAY.fullmatch(text)
    if found is None or found.group(2) not in MONTHS:
        raise SourceLayoutError(f"ULL: fecha ilegible en el listado: {text!r}")
    try:
        return date(int(found.group(3)), MONTHS.index(found.group(2)) + 1, int(found.group(1))).isoformat()
    except ValueError:
        raise SourceLayoutError(f"ULL: fecha imposible en el listado: {text!r}") from None


def parse_list(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table#table_convocatorias")
    heads = [_clean(th.get_text(" ")) for th in table.select("thead th")] if table else []
    if heads != HEADS:
        raise SourceLayoutError(f"ULL: la tabla de contratos con cargo a proyectos ha cambiado ({heads})")
    rows = []
    for tr in table.select("tbody tr"):
        cells = tr.find_all("td", recursive=False)
        found = FICHA.match(tr.get("data-href", ""))
        if len(cells) != len(HEADS) or found is None:
            raise SourceLayoutError(f"ULL: fila sin ficha o con {len(cells)} celdas ({_clean(tr.get_text(' '))[:100]!r})")
        rows.append({"url": found.group(0), "slug": found.group(1), "name": _clean(cells[0].get_text(" ")),
                     "created": _day(_clean(cells[1].get_text(" ")))})
    if not rows:
        raise SourceLayoutError("ULL: la tabla de contratos con cargo a proyectos está vacía")
    return rows


def _capitalized(text: str) -> str:
    return text[:1].upper() + text[1:]


def labels(name: str, project: str | None = None) -> dict:
    """Categoría, subárea y referencia del título del portal; título «categoría · subárea» (o proyecto)."""
    name = _clean(name)
    found = NAME.match(name)
    if found is None:
        raise SourceLayoutError(f"ULL: título sin categoría: {name!r}")
    rest = found["rest"]
    ref = REF.search(rest)
    if ref:
        rest = rest[:ref.start()]
    rest = rest.strip(" .")
    subarea = SUBAREA.fullmatch(rest) if rest else None
    if rest and subarea is None:
        raise SourceLayoutError(f"ULL: título con algo que no es la subárea: {name!r}")
    category = _capitalized(found["category"])
    shown = re.sub(r"\s+;", ";", subarea["subarea"]).strip(" .") if subarea else project
    if subarea and not shown:
        raise SourceLayoutError(f"ULL: título con la subárea vacía: {name!r}")
    return {"title": f"{category} · {shown}" if shown else category, "category": category,
            "code": ref.group(1) if ref else None}


def period(text: str, ref: str) -> tuple[str, str]:
    """Inicio y fin del párrafo «El plazo de presentación de solicitudes comenzará el … y finalizará el …»."""
    found = set()
    for match in PERIOD.finditer(text):  # el mismo plazo escrito dos veces («3» y «03») vale
        first_day, first_month, first_year, last_day, last_month, last_year = match.groups()
        first_year, last_year = first_year and first_year.replace(".", ""), last_year.replace(".", "")
        last = spanish_date(last_day, last_month, last_year)
        first = spanish_date(first_day, first_month, first_year or last_year)
        if first and last and first > last and not first_year:  # «… el 22 de diciembre y finalizará el 8 de enero de 2027»
            first = spanish_date(first_day, first_month, int(last_year) - 1)
        if first is None or last is None or first > last:
            raise SourceLayoutError(f"ULL: plazo de {ref} imposible")
        found.add((first.isoformat(), last.isoformat()))
    if len(found) != 1:
        raise SourceLayoutError(f"ULL: {len(found)} plazos de solicitudes en la ficha de {ref}")
    return found.pop()


def _extended(paragraph: str) -> bool:
    """Si el párrafo amplía o prorroga el plazo de solicitudes (no otro plazo, y sin negarlo)."""
    return bool(EXTENDED.search(paragraph) and APPLICATIONS.search(paragraph) and not OTHER_TERMS.search(paragraph)
                and not DENIED.search(paragraph))


def parse_ficha(html: str, ref: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    main = soup.select_one("#main_content")
    head = main.select_one("div.informacion-general") if main else None
    if head is None or head.parent is not main:
        raise SourceLayoutError(f"ULL: ficha de {ref} sin «#main_content» o sin su cabecera")
    body = []
    for node in head.find_next_siblings():
        if node.name == "div":  # la barra lateral y el pie, por el HTML mal cerrado
            break
        if isinstance(node, Tag) and _clean(node.get_text(" ")):
            body.append(node)
    paragraphs = [_clean(node.get_text(" ")) for node in body]
    if any(_extended(paragraph) for paragraph in paragraphs):
        raise SourceLayoutError(f"ULL: la ficha de {ref} amplía el plazo")
    opens_on, deadline = period("\n".join(paragraphs), ref)
    project = PROJECT.search(paragraphs[0]) if paragraphs else None  # solo la resolución, no las novedades
    html = "".join(str(node) for node in body)
    sede = next((a for a in head.select("a[href]") if "documento de la convocatoria" in a.get_text(" ")), None)
    if sede is not None:
        html += f'<p><a href="{escape(sede["href"])}">{escape(_clean(sede.get_text(" ")))}</a></p>'
    return {"opens_on": opens_on, "deadline": deadline, "project": project.group(1).strip() if project else None,
            "sections": [{"title": "La convocatoria", "level": 2, "html": sanitize(html)}]}


class UllSource(Source):
    id = "ull"
    name = COMPANY
    homepage = LIST
    scope = "Canarias"
    apply_label = "Ver la convocatoria y cómo presentar la solicitud"

    def __init__(self, now: datetime | None = None) -> None:
        self._now = now  # solo para las pruebas
        self._fichas: dict[str, dict] = {}

    def list_offers(self, http: Client) -> list[ListedOffer]:
        now = self._now or datetime.now(timezone.utc)
        since = (now.date() - timedelta(days=WINDOW_DAYS)).isoformat()
        offers, seen = [], {}
        self._fichas = {}  # solo lo de esta lectura: una ficha retirada no se sirve de una lectura anterior
        for row in parse_list(http.get(LIST)):
            if row["created"] < since:
                continue
            code = labels(row["name"])["code"]
            ref = code or row["slug"]
            if ref in seen:
                if seen[ref] != row["url"]:
                    raise SourceLayoutError(f"ULL: la referencia {ref} está en dos fichas")
                continue
            seen[ref] = row["url"]
            ficha = parse_ficha(http.get(row["url"]), ref)
            if deadline_passed(ficha["deadline"], None, now):
                continue
            self._fichas[ref] = ficha
            found = labels(row["name"], ficha["project"])
            offers.append(ListedOffer(
                ref=ref, title=found["title"], company=COMPANY, url=row["url"], apply_url=row["url"], kind=None,
                category=found["category"], code=found["code"], published_on=row["created"],
                opens_on=ficha["opens_on"], deadline=ficha["deadline"]))
        return offers

    def fetch_detail(self, http: Client, offer: ListedOffer) -> OfferDetail | None:
        ficha = self._fichas.get(offer.ref) or parse_ficha(http.get(offer.url), offer.ref)
        return OfferDetail(sections=ficha["sections"])
