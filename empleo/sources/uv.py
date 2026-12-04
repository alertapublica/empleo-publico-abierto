"""Universitat de València: contratos de personal investigador y técnico con cargo a proyectos (CPI).

El Servicio de RR. HH. PTGAS-PI publica en el portal de transparencia «Convocatorias PAS Investigación»: una
página de servidor por categoría, sin paginar, con todo lo que sigue vivo (279 plazas el 2026-12-04, casi todas
CPI-26, alguna CPI-23/24/25). Entran las siete categorías con plazas: técnico superior, medio, especialista de
apoyo y de apoyo a la investigación, e investigador no doctor, doctor y en formación (predoctorales con contrato,
como en la UJI). Y las «FPI» (contratos predoctorales con cargo a proyectos estatales, mismo código y misma ficha),
que solo enseña la web del Servicio (32 plazas el 2026-12-04, ninguna en plazo; los `id` de las fichas son los
mismos en las dos webs, comprobado por Codex en el encargo 27). «Funcionario interino programa temporal de
investigación» (vacía) queda fuera, y también el PTGAS laboral general, que va en otro tablón (`/pas/`) con escalas
de funcionarios y bolsas. Decisión del usuario del 2026-12-04.

Cada plaza (`div.llistat-conv div.text`) trae el código enlazado a su ficha («CPI-26-698»; a veces
«CPI-25- 656», «CPI-26-280.» o «PI-26-644»), el «Proyecto» y el «Estado». **El estado va con retraso**: la
CPI-26-654 cerró el 30/11 y el 4/12 seguía en «Presentación de solicitudes». Por eso no se abren las fichas en un
estado cerrado (`CLOSED`), sí las demás (un estado desconocido también), y mandan las fechas de la ficha. La
página se comprueba por su `<title>`, que es el nombre de la categoría; un listado vacío es posible, pero todos
vacíos detienen.

La ficha (`div.convocatoria`) trae cajas con listas «Etiqueta: valor»: «Plaza» (nombre, grupo, subgrupo,
categoría en valenciano, proyecto y responsable), «Convocatoria» («Fecha publicación DOGV: 30-11-2026», enlace a
las bases y, si las hay, correcciones; «Nº plazas convocadas: 1»), «Solicitudes» («Plazo de presentación: Del 19
de novembre al 2 de desembre de 2026», sin hora, en valenciano o en castellano; enlace a la solicitud electrónica,
con identificación) y «Notas informativas» (a veces, «ENGLISH INFORMATION» en PDF). Un plazo que no sea un solo
«Del … al …» detiene la fuente. Hay plazos que aún no han empezado (la CPI-26-713, publicada el 4/12, del 7 al
21/12): la web los marca así. Se copian las cajas, cada una como apartado.

Título (decisión del usuario del 2026-12-04): «categoría · proyecto», como UHU, UJI y León. Categoría = el
nombre literal de la página del listado, en castellano («Técnico Superior de Investigación»; la ficha la da en
valenciano). Proyecto = lo que va antes de «a càrrec de la línia d'investigació» / «a cargo de la línea de
investigación» (o «in charge of the research line»), sin el código CPI ni las comillas de fuera, con `humane_caps`;
los demás códigos (CIAICO/2026/087, CEX2023-001292-S), tal cual. Si el proyecto es solo el código («CPI-26-698»),
la línea de investigación; si tampoco hay, el código. El código va a `code` tal cual lo da la ficha («Nombre»),
sin el punto final y sin corregir erratas («PI-26-644», «CPI-26- 622»).

Identificador: el `id` de la ficha (`ConvPASInves.html?id=1286514280945`). Sin municipio: campus de València,
Burjassot, Paterna y Ontinyent. Robots.txt sin vetos para estas páginas. Estudios de Codex (encargos 27 y 53) y lectura
puntual del 2026-12-04.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..dates import MONTHS, month_number, spanish_date
from ..http import Client
from ..model import ListedOffer, OfferDetail, SourceLayoutError, deadline_passed
from ..sanitize import sanitize
from ..text import humane_caps
from .base import Source

SITE = "https://www.uv.es/"
BASE = SITE + "uvweb/transparencia-uv/es/personas/ptgas/puestos-trabajo-oferta-empleo/convocatorias-seleccion/"
HOMEPAGE = BASE + "convocatorias-pas-investigacion/introduccion-1285948740057.html"
LISTS = (  # (nombre literal de la página = su <title>, dirección)
    ("Técnico Superior de Investigación", BASE + "tecnico-superior-investigacion-1285948739277.html"),
    ("Técnico Medio de Investigación",
     BASE + "convocatorias-pas-investigacion/tecnico-medio-investigacion-1285948739300.html"),
    ("Técnico Especialista de Apoyo",
     BASE + "convocatorias-pas-investigacion/tecnico-especialista-apoyo-1285948739451.html"),
    ("Técnico/a de apoyo a la investigación", BASE + "tecnico/apoyo-investigacion-1285948739492.html"),
    ("Investigador/a no doctor/a", BASE + "convocatorias-pas-investigacion/investigador/no-doctor/a-1285948739713.html"),
    ("Investigador/a doctor/a", BASE + "convocatorias-pas-investigacion/investigador/doctor/a-1285948739776.html"),
    ("Investigador en formación", BASE + "convocatorias-pas-investigacion/investigador-formacion-1285948739964.html"),
    # Solo en la web del Servicio (Transparencia no lo enseña); los `id` de las fichas son los mismos en las dos.
    ("FPI", SITE + "uvweb/servicio-recursos-humanos-pas/es/gestion-personal-investigacion/convocatorias/"
            "fpi-1285937983159.html"),
)
COMPANY = "Universitat de València"
CLOSED = {"Pendiente de resolución", "Resolución", "Resultados y propuesta", "Nuevos resultados"}
LINK = re.compile(r"/ConvPASInves\.html\?id=(\d+)$")
ITEM = re.compile(r"(?P<code>.+?) Proyecto:\s*(?P<project>.*?)\s*Estado:\s*(?P<state>.+)")
CODE = re.compile(r"\bC?PI[-\s]\d{2}-\s?\d+\b")  # también «CPI 26-540», «CPI-26- 622», «PI-26-644»
LINE = re.compile(r"[,\s]*\b(?:a\s+(?:càrrec|cargo)\s+de\s+la\s+l[íi]n(?:ia|ea)\s+d(?:e\s+|['’])\s*"
                  r"(?:investigaci[óo]n?|recerca)|in\s+charge\s+of\s+the\s+research\s+line)\s*:?\s*", re.I)
LABEL = re.compile(r"^(?:Convocat[òo]ria|Projecte|Proyecto):\s*", re.I)  # «Convocatòria: «CPI-26-232», a càrrec de…»
VALENCIAN = "gener febrer març abril maig juny juliol agost setembre octubre novembre desembre".split()
MONTH = r"[a-záéíóúàèòç]+"
PERIOD = re.compile(
    rf"De(?:l\s+|\s+l['’]\s*|\s+)(\d{{1,2}})(?:\s+(?:de\s+|d['’])({MONTH}))?(?:\s+de\s+(\d{{4}}))?"
    rf"\s+(?:fins\s+)?(?:al\s+|a\s+l['’]\s*)(\d{{1,2}})\s+(?:de\s+|d['’])({MONTH})\s+de\s+(\d{{4}})\.?", re.I)
DAY = re.compile(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})")
FIELD = re.compile(r"([^:]+?):\s*(.*)")


def _clean(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def _code(text: str) -> str:
    """El código literal, sin el punto final de «CPI-26-280.»; erratas como «PI-26-644» o «CPI-26- 622», tal cual."""
    return _clean(text).removesuffix(".").strip()


def parse_list(html: str, category: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    title = _clean(soup.title.get_text(" ")) if soup.title else ""
    content = soup.select_one("div#content")
    if title != category or content is None:
        raise SourceLayoutError(f"UV: la página de «{category}» no es su listado (título {title[:60]!r})")
    rows, seen = [], set()
    for item in content.select("div.llistat-conv div.text"):
        link = item.find("a", href=True)
        found = LINK.search(link["href"]) if link else None
        text = ITEM.fullmatch(_clean(item.get_text(" ")))
        if not (found and text):
            raise SourceLayoutError(f"UV: plaza sin enlace, proyecto o estado en «{category}» "
                                    f"({_clean(item.get_text(' '))[:120]!r})")
        if found.group(1) in seen:
            continue
        seen.add(found.group(1))
        rows.append({"ref": found.group(1), "url": urljoin(SITE, link["href"]), "category": category,
                     "code": _code(text["code"]), "project": text["project"],
                     "state": text["state"]})
    return rows


def _wrapped(text: str) -> bool:
    """Si la « del principio se cierra con la » del final («A «B» C», no «A» y «B»)."""
    depth = 0
    for i, char in enumerate(text):
        depth += (char == "«") - (char == "»")
        if depth == 0 and i < len(text) - 1:
            return False
    return depth == 0


def _unquote(text: str) -> str:
    """Sin espacios, puntuación ni comillas de los bordes; las «» de dentro, si están cerradas, se quedan."""
    while True:
        before = text
        text = text.strip(" .,;:")
        if text.startswith("«") and text.endswith("»") and _wrapped(text):
            text = text[1:-1]
        elif text.startswith("«") and text.count("«") > text.count("»"):
            text = text[1:]
        elif text.endswith("»") and text.count("»") > text.count("«"):
            text = text[:-1]
        if text == before:
            return text


def _quoted(text: str) -> str:
    """Lo de dentro de las «» que abren el texto, si se cierran («X», cofinançat per… → X); si no, el texto."""
    text = text.strip()
    if not text.startswith("«"):
        return text
    depth = 0
    for i, char in enumerate(text):
        depth += (char == "«") - (char == "»")
        if depth == 0:
            return text[1:i]
    return text


def _name(text: str) -> str:
    text = CODE.sub("", _quoted(text))
    text = re.sub(r"\s*([.,])(?:\s*[.,])+", r"\1", text)  # «S.L. . (CISPINSEM…)» al quitar el código
    text = _unquote(" ".join(text.split()))
    # «CPI-26-612–, a càrrec de…»: sin el código solo queda la raya, y entonces vale la línea de investigación
    return humane_caps(text) if any(char.isalnum() for char in text) else ""


def labels(category: str, project: str, code: str | None) -> dict:
    """Título «categoría · proyecto» (o línea de investigación, o código) y código CPI."""
    project = project.strip()
    while LABEL.match(project):
        project = LABEL.sub("", project)
    name, *line = LINE.split(project, maxsplit=1)
    shown = _name(name) or (_name(line[0]) if line else "") or code
    return {"title": f"{category} · {shown}" if shown else category, "code": code}


def _month(name: str) -> str:
    """El mes en castellano («novembre» → «noviembre»)."""
    name = name.lower()
    return MONTHS[VALENCIAN.index(name)] if name in VALENCIAN else name


def period(text: str, code: str) -> tuple[str, str]:
    """Inicio y fin de «Del 19 de novembre al 2 de desembre de 2026» y variantes; cualquier otra cosa detiene."""
    found = PERIOD.fullmatch(text)
    if found is None:
        raise SourceLayoutError(f"UV: plazo de {code} ilegible: {text!r}")
    first_day, first_month, first_year, last_day, last_month, last_year = found.groups()
    last = spanish_date(last_day, _month(last_month), last_year)
    first = spanish_date(first_day, _month(first_month or last_month), first_year or last_year)
    # Cambio de año solo con dos meses y el primero posterior («Del 22 de desembre al 9 de gener de 2027»); «Del 20
    # al 3 de desembre» o «Del 20 de desembre al 3 de desembre» están al revés y detienen.
    if first and last and first > last and not first_year and first_month and \
            month_number(_month(first_month)) > month_number(_month(last_month)):
        first = spanish_date(first_day, _month(first_month), int(last_year) - 1)
    if first is None or last is None or first > last:
        raise SourceLayoutError(f"UV: plazo de {code} imposible: {text!r}")
    return first.isoformat(), last.isoformat()


def _day(text: str | None) -> str | None:
    found = DAY.fullmatch(text or "")
    if found is None:
        return None
    try:
        return date(int(found.group(3)), int(found.group(2)), int(found.group(1))).isoformat()
    except ValueError:
        return None


def parse_ficha(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    box = soup.select_one("div.convocatoria")
    if box is None:
        raise SourceLayoutError("UV: ficha sin «div.convocatoria»")
    fields: dict[str, str] = {}
    for li in box.select("li"):
        found = FIELD.fullmatch(_clean(li.get_text(" ")))
        if found:
            fields.setdefault(found.group(1), found.group(2))
    code = _code(fields.get("Nombre", ""))
    if not (code and fields.get("Plazo de presentación") and fields.get("Proyecto")):
        raise SourceLayoutError(f"UV: ficha sin nombre, proyecto o plazo ({_clean(box.get_text(' '))[:120]!r})")
    opens_on, deadline = period(fields["Plazo de presentación"], code)
    places = fields.get("Nº plazas convocadas", "")
    sections = []
    for caja in box.select("div.caja"):
        head = caja.find("h3")
        title = _clean(head.get_text(" ")).capitalize() if head else None
        if head:
            head.decompose()
        for inner in caja.find_all(re.compile(r"^h[1-6]$")):
            inner.name = "p"  # «ENGLISH INFORMATION», enlace dentro de un h3
        for a in caja.select("a[href]"):
            a["href"] = urljoin(SITE, a["href"])
        content = sanitize(caja.decode_contents())
        if content:
            sections.append({"title": title or "La convocatoria", "level": 2, "html": content})
    return {"code": code, "project": fields["Proyecto"], "opens_on": opens_on, "deadline": deadline,
            "published_on": _day(fields.get("Fecha publicación DOGV")),
            "positions": int(places) if places.isdigit() else None, "sections": sections}


class UvSource(Source):
    id = "uv"
    name = COMPANY
    homepage = HOMEPAGE
    scope = "Comunitat Valenciana"
    apply_label = "Ver la convocatoria y cómo presentar la solicitud"

    def __init__(self, now: datetime | None = None) -> None:
        self._now = now  # solo para las pruebas
        self._fichas: dict[str, dict] = {}

    def list_offers(self, http: Client) -> list[ListedOffer]:
        now = self._now or datetime.now(timezone.utc)
        rows = [row for category, url in LISTS for row in parse_list(http.get(url), category)]
        if not rows:
            raise SourceLayoutError("UV: ningún listado de categoría trae plazas")
        offers, seen = [], set()
        for row in rows:
            if row["state"] in CLOSED or row["ref"] in seen:
                continue
            seen.add(row["ref"])
            ficha = parse_ficha(http.get(row["url"]))
            if deadline_passed(ficha["deadline"], None, now):
                continue
            self._fichas[row["ref"]] = ficha
            found = labels(row["category"], ficha["project"], ficha["code"])
            offers.append(ListedOffer(
                ref=row["ref"], title=found["title"], company=COMPANY, url=row["url"], apply_url=row["url"],
                kind=None, positions=ficha["positions"], category=row["category"], code=found["code"],
                published_on=ficha["published_on"], opens_on=ficha["opens_on"], deadline=ficha["deadline"],
            ))
        return offers

    def fetch_detail(self, http: Client, offer: ListedOffer) -> OfferDetail | None:
        ficha = self._fichas.get(offer.ref) or parse_ficha(http.get(offer.url))
        return OfferDetail(sections=ficha["sections"])
