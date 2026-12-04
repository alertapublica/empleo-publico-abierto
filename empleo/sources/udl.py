"""Universitat de Lleida: contratos de personal investigador y de PTGAS laboral con cargo a proyectos.

Dos webs, las dos en catalán y sin versión en castellano (decisión del usuario del 2026-12-04: entran las dos; el
PTGAS general, que va por la aplicación CONVOCA, queda para después):

- **Recerca i Transferència**, pestaña «Concursos a càrrec de projectes» de «Contractes postdoctorals» y de
  «Contractes predoctorals» (serie «Concurs UdL 33/2026 REC», compartida por las dos páginas). Cada concurso es un
  `h4` y una tabla «etiqueta: valor»: «Contracte» («Investigador/a postdoctoral», «Investigador/a en formació»,
  «Investigador/a ordinari»), el proyecto («Projecte», «Projecte/conveni», «Projecte de recerca» o, a veces, «Línia
  de recerca»), «Contractació» y «Termini presentació» («05/01/2027», «fins al 15/12/2026»; solo el último día). Alguno
  va en inglés («Call UdL 10/2026 REC»: «Category», «Project», «Application deadline: Until May 27th»; sin año, el
  del código). Se quedan todos los concursos desde 2025 (50 y 28 el 2026-12-04); el plazo manda. Enlaces a la convocatoria en PDF,
  al edicto del e-Tauler y a la solicitud.
- **Servei de Personal**, «Convocatòries de projectes temporals»: una tabla (`#myTable`, 203 filas desde 2024) con
  título, publicación, inicio y fin del plazo, categoría («Contractacions del R+D+I») y estado («C»/«T», que no se
  mira: manda la fecha). Todos los títulos dicen lo mismo («…contracte laboral de Personal Tècnic, de Gestió i
  d'Administració i Serveis a càrrec d'activitats de recerca i transferència»), con el código entre paréntesis
  («(58/2026 P23019)»; antes, «(Ref. 71/2025 projecte N22027)»). El puesto y el proyecto solo están en el PDF del
  edicto: para las que siguen en plazo se pide el edicto a la API del e-Tauler del AOC (`/api/edictes/<id>`), su
  documento (`/api/documents/<uuid>/info`, que da una URL firmada de S3) y el PDF (tres peticiones por oferta; una
  o dos ofertas a la vez). Las filas de antes de noviembre de 2025 usan «DD-MM-AAAA» y el e-Tauler viejo: valen
  para las fechas, nada más.

Título (decisión del usuario del 2026-12-04): «categoría · proyecto», como UV, UJI y León, sin el «(Ref. …)» final
del proyecto y con `humane_caps`. En Recerca, la categoría es el «Contracte» literal y el proyecto, el literal de la
tabla con su código interno («N26054 - Sustainability in Energy…»). En el PTGAS, del PDF: la categoría es lo que va
tras «prestarà els seus serveis com a» y el proyecto, «P23019 – Biocalcificaciones…» (lo que hay entre comillas
tras «projecte P23019 –»). Un PDF sin proyecto detiene la fuente.

Identificador y código: «33/2026 REC» y «58/2026 P23019», literales (las dos series se numeran aparte). Sin
municipio: campus de Lleida e Igualada. Sondeo de Codex (encargo 53) y lectura puntual del 2026-12-04.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from html import escape
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..http import Client
from ..model import ListedOffer, OfferDetail, SourceLayoutError, deadline_passed
from ..pdftext import read_pdf
from ..sanitize import sanitize
from ..text import humane_caps
from .base import Source

SITE = "https://www.udl.cat"
RECERCA = "https://www.recercaitransferencia.udl.cat"
RECERCA_LISTS = (RECERCA + "/ca/convocatories/contractes-postdoctorals/",
                 RECERCA + "/ca/convocatories/contractes-predoctorals/")
PTGAS = SITE + "/ca/serveis/personal/PAS/Concursos/PasGeneral/ProjectesTemporals/"
TAULER = "https://tauler.seu-e.cat"
ENS = "14"  # la UdL en el e-Tauler
COMPANY = "Universitat de Lleida"
SECTION = "Concursos a càrrec de projectes"
PTGAS_HEADS = ["Títol", "Publicació", "Inici presentació", "Fi presentació", "Categoría", "Text Seguiment",
               "Seguiment", "Estat"]
CONCURS = re.compile(r"(?:Concurs|Call) UdL (\d+/(\d{4}) REC)")  # «Call UdL 10/2026 REC»: en inglés
CATEGORY_LABELS = ("Contracte", "Category")
PROJECT_LABELS = ("Projecte", "Projecte/conveni", "Projecte de recerca", "Línia de recerca", "Project")
DEADLINE_LABELS = ("Termini presentació", "Application deadline")
TERMINI = re.compile(r"(?:fins al\s+)?(\d{1,2})/(\d{1,2})/(\d{4})\b")  # «fins al 02/05/2025 Publicació e-tauler»
ENGLISH_MONTHS = "january february march april may june july august september october november december".split()
UNTIL = re.compile(r"Until\s+([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4}))?")  # «Until May 27th»
DAY = re.compile(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})")
CODE = re.compile(r"\((?:Ref\.\s*)?(\d+/\d{4})\s+(?:projecte\s+)?([A-Z]\d{5})\)")
EDICTE = re.compile(r"^https://tauler\.seu-e\.cat/detall\?idEns=14&idEdicte=(\d+)$")
REF = re.compile(r"\s*\((?:Ref|Referència)\b[^()]*\)\s*$")
PDF_PROJECT = re.compile(r"Projecte:\s*([A-Z]\d{5})\b")
PDF_ROLE = re.compile(r"prestarà els seus serveis com a\s+(.+?)\s*\.")
PDF_OBJECT = re.compile(r"Objecte del contracte:\s*(.+?)\s*(?:\*|Tasques a desenvolupar:)")
PDF_POSITIONS = re.compile(r"Nombre de contractes:\s*(\d+)\b")


def _clean(text: str) -> str:
    return " ".join(text.replace("\xa0", " ").split())


def _date(day: str, month: str, year: str) -> str | None:
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def _project(text: str) -> str:
    """Sin el «(Ref. …)» final, las comillas de fuera ni el punto o el guion finales; con `humane_caps`."""
    # también «… - AGRIBI-OPACK - (Ref. PCI2024-153429).»: sin la Ref, ni el punto ni el guion que la separaba
    text = REF.sub("", _clean(text).rstrip(" .")).strip(" .-–")
    if len(text) > 1 and text[0] in "“\"«" and text[-1] in "”\"»":
        text = text[1:-1].strip()
    return humane_caps(text)


def title(category: str, project: str) -> str:
    project = _project(project)
    return f"{category} · {project}" if project else category


def _deadline(text: str, year: str) -> str | None:
    """«05/01/2027», «fins al 15/12/2026» o, en inglés, «Until May 27th» (sin año: el del código del concurso)."""
    found = TERMINI.match(text)
    if found:
        return _date(*found.groups())
    found = UNTIL.match(text)
    if found and found.group(1).lower() in ENGLISH_MONTHS:
        return _date(found.group(2), str(ENGLISH_MONTHS.index(found.group(1).lower()) + 1), found.group(3) or year)
    return None


def parse_recerca(html: str, page: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    head = next((h for h in soup.select("h3.title-section") if _clean(h.get_text(" ")) == SECTION), None)
    if head is None:
        raise SourceLayoutError(f"Universitat de Lleida: sin la pestaña «{SECTION}» en {page}")
    rows = []
    for h4 in head.parent.find_all("h4"):
        name = _clean(h4.get_text(" "))
        found = CONCURS.fullmatch(name)
        if found is None:
            if "UdL" in name:
                raise SourceLayoutError(f"Universitat de Lleida: concurso con otro nombre: {name!r}")
            continue
        code, year = found.groups()
        table = h4.find_next("table")
        if table is None or table.find_previous("h4") is not h4:
            raise SourceLayoutError(f"Universitat de Lleida: {code} sin su tabla")
        fields = {}
        for tr in table.find_all("tr"):
            cells = tr.find_all("td")
            label = _clean(cells[0].get_text(" ")).removesuffix(":").strip() if len(cells) > 1 else ""
            if label:
                fields.setdefault(label, _clean(cells[1].get_text(" ")))
        category = next((fields[label] for label in CATEGORY_LABELS if fields.get(label)), "")
        project = next((fields[label] for label in PROJECT_LABELS if fields.get(label)), "")
        deadline = _deadline(next((fields[label] for label in DEADLINE_LABELS if fields.get(label)), ""), year)
        if not (category and project and deadline):
            raise SourceLayoutError(f"Universitat de Lleida: {code} sin contrato, proyecto o plazo legible "
                                    f"({_clean(table.get_text(' '))[:160]!r})")
        links = [urljoin(page, a["href"]) for a in table.select("a[href]")]
        for a in table.select("a[href]"):
            a["href"] = urljoin(page, a["href"])
        url = next((link for link in links if EDICTE.match(link)), None) or (links[0] if links else page)
        rows.append({"code": code, "category": category, "project": project, "deadline": deadline,
                     "url": url, "page": page, "html": sanitize(str(table))})
    if not rows:
        raise SourceLayoutError(f"Universitat de Lleida: ningún concurso en {page}")
    return rows


def parse_ptgas(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table#myTable")
    heads = [_clean(th.get_text(" ")) for th in table.select("thead th")] if table else []
    if heads != PTGAS_HEADS:
        raise SourceLayoutError(f"Universitat de Lleida: la tabla de projectes temporals ha cambiado ({heads})")
    rows = []
    for tr in table.select("tbody tr"):
        cells = tr.find_all("td", recursive=False)
        if len(cells) != len(PTGAS_HEADS):
            raise SourceLayoutError(f"Universitat de Lleida: fila de {len(cells)} celdas en projectes temporals")
        days = []
        for cell in cells[1:4]:
            found = DAY.fullmatch(_clean(cell.get_text(" ")))
            days.append(_date(*found.groups()) if found else None)
        name = _clean(cells[0].get_text(" "))
        if None in days:
            raise SourceLayoutError(f"Universitat de Lleida: fechas ilegibles en {name[:100]!r}")
        code = CODE.search(name)
        for cell in (cells[0], cells[5]):
            for a in cell.select("a[href]"):
                a["href"] = urljoin(PTGAS, a["href"])
        edicte = next((m.group(1) for a in cells[0].select("a[href]") if (m := EDICTE.match(a["href"]))), None)
        rows.append({"code": " ".join(code.groups()) if code else None, "name": name, "edicte": edicte,
                     "published_on": days[0], "opens_on": days[1], "deadline": days[2],
                     "html": sanitize(cells[0].decode_contents() + cells[5].decode_contents())})
    if not rows:
        raise SourceLayoutError("Universitat de Lleida: la tabla de projectes temporals está vacía")
    return rows


def parse_pdf(text: str, code: str) -> dict:
    """Categoría, proyecto, objeto del contrato y número de contratos del PDF de la convocatoria (texto ya normalizado)."""
    text = _clean(text)
    key = PDF_PROJECT.search(text)
    role = PDF_ROLE.search(text)
    name = re.search(rf"projecte\s+{key.group(1)}\s*[–-]\s*[“\"](.+?)[”\"]", text) if key else None
    if not (key and role and name):
        raise SourceLayoutError(f"Universitat de Lleida: el PDF de {code} no trae proyecto o categoría")
    if key.group(1) != code.split()[-1]:
        raise SourceLayoutError(f"Universitat de Lleida: el PDF de {code} es del proyecto {key.group(1)}")
    found = PDF_OBJECT.search(text)
    positions = PDF_POSITIONS.search(text)
    category = role.group(1)
    return {"category": category[0].upper() + category[1:], "project": f"{key.group(1)} – {name.group(1).strip()}",
            "object": found.group(1) if found else None,
            "positions": int(positions.group(1)) if positions else None}


def edicte_pdf(http: Client, edicte: str, code: str) -> str:
    """Texto del PDF del edicto: edicto → documento → URL firmada → PDF."""
    found = json.loads(http.get(f"{TAULER}/api/edictes/{edicte}?ens={ENS}&locale=ca"))
    documents = found.get("documents") or []
    if not documents or not documents[0].get("uuidEdicte"):
        raise SourceLayoutError(f"Universitat de Lleida: el edicto de {code} no trae documento")
    info = json.loads(http.get(f"{TAULER}/api/documents/{documents[0]['uuidEdicte']}/info?ens={ENS}"))
    if not info.get("url"):
        raise SourceLayoutError(f"Universitat de Lleida: el documento de {code} no trae dirección")
    return read_pdf(http, info["url"], f"Universitat de Lleida, convocatoria {code}")


class UdlSource(Source):
    id = "udl"
    name = COMPANY
    homepage = RECERCA_LISTS[0]
    scope = "Cataluña"
    text_lang = "ca"
    apply_label = "Ver la convocatoria y cómo presentar la solicitud"

    def __init__(self, now: datetime | None = None) -> None:
        self._now = now  # solo para las pruebas
        self._fichas: dict[str, list[dict]] = {}

    def list_offers(self, http: Client) -> list[ListedOffer]:
        now = self._now or datetime.now(timezone.utc)
        offers, seen = [], set()
        self._fichas = {}  # solo lo de esta lectura: una ficha retirada no se sirve de una lectura anterior
        for page in RECERCA_LISTS:
            for row in parse_recerca(http.get(page), page):
                if row["code"] in seen or deadline_passed(row["deadline"], None, now):
                    continue
                seen.add(row["code"])
                self._fichas[row["code"]] = [
                    {"title": "La convocatoria", "level": 2, "html": row["html"], "lang": self.text_lang}]
                offers.append(ListedOffer(
                    ref=row["code"], title=title(row["category"], row["project"]), company=COMPANY,
                    url=row["url"], apply_url=row["page"], kind=None, category=row["category"], code=row["code"],
                    deadline=row["deadline"]))
        for row in parse_ptgas(http.get(PTGAS)):
            if deadline_passed(row["deadline"], None, now):
                continue
            if not (row["code"] and row["edicte"]):
                raise SourceLayoutError(f"Universitat de Lleida: convocatoria en plazo sin código o sin edicto: "
                                        f"{row['name'][:120]!r}")
            if row["code"] in seen:
                continue
            seen.add(row["code"])
            pdf = parse_pdf(edicte_pdf(http, row["edicte"], row["code"]), row["code"])
            sections = [{"title": "La convocatoria", "level": 2, "html": row["html"], "lang": self.text_lang},
                        {"title": "Proyecto", "level": 2, "html": f"<p>{escape(pdf['project'])}</p>"}]
            if pdf["object"]:
                sections.append({"title": "Objeto del contrato", "level": 2, "html": f"<p>{escape(pdf['object'])}</p>",
                                 "lang": self.text_lang})
            self._fichas[row["code"]] = sections
            offers.append(ListedOffer(
                ref=row["code"], title=title(pdf["category"], pdf["project"]), company=COMPANY,
                url=f"{TAULER}/detall?idEns={ENS}&idEdicte={row['edicte']}", apply_url=PTGAS, kind=None,
                positions=pdf["positions"], category=pdf["category"], code=row["code"],
                published_on=row["published_on"], opens_on=row["opens_on"], deadline=row["deadline"]))
        return offers

    def fetch_detail(self, http: Client, offer: ListedOffer) -> OfferDetail | None:
        if offer.ref not in self._fichas:
            self.list_offers(http)  # sin lectura previa en esta ejecución
        sections = self._fichas.get(offer.ref)
        return OfferDetail(sections=sections) if sections else None
