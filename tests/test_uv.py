import unittest
from datetime import datetime, timezone
from pathlib import Path

from empleo import areas
from empleo.model import SourceLayoutError
from empleo.sources import uv

FIXTURES = Path(__file__).parent / "fixtures"
# Listados del 2026-12-04: técnico superior (42 plazas, 8 en «Presentación de solicitudes»), técnico medio (49, 10),
# investigador doctor (60, 4) y FPI (32, ninguna); el de funcionario interino, vacío, hace de plantilla para los otros.
TSI = (FIXTURES / "uv-lista-tsi.html").read_text(encoding="utf-8")
TME = (FIXTURES / "uv-lista-tme.html").read_text(encoding="utf-8")
IDR = (FIXTURES / "uv-lista-idr.html").read_text(encoding="utf-8")
FPI = (FIXTURES / "uv-lista-fpi.html").read_text(encoding="utf-8")
FPI_600 = (FIXTURES / "uv-ficha-600-fpi.html").read_text(encoding="utf-8")  # web del Servicio, 2026-11-15 (Codex)
EMPTY = (FIXTURES / "uv-lista-vacia.html").read_text(encoding="utf-8")
# Fichas por `id`: 698 «De l'1 al 15 de desembre», 630 «fins al 3 de desembre», 654 cerrada el 30/11 con corrección
# de errores, 713 publicada el 4/12 y abierta del 7 al 21/12, 608 y 663 con «ENGLISH INFORMATION» (663: el proyecto
# es solo el código).
FICHAS = {
    "1286514280945": "698", "1286512379077": "630", "1286510263565": "654", "1286515495333": "713",
    "1286512488158": "608", "1286512493063": "663",
}
FICHA = {n: (FIXTURES / f"uv-ficha-{n}.html").read_text(encoding="utf-8") for n in FICHAS.values()}
PAGES = {"Técnico Superior de Investigación": TSI, "Técnico Medio de Investigación": TME,
         "Investigador/a doctor/a": IDR, "FPI": FPI}
LISTS = len(uv.LISTS)  # 8
INTERINO = "<title>Funcionario interino programa temporal de investigación</title>"


def at(year, month, day, hour=10):
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


def empty(category):
    return EMPTY.replace(INTERINO, f"<title>{category}</title>")


class Http:
    """Los tres listados reales y los otros cuatro vacíos; las fichas por `id` y, las que no hay, la 654 (cerrada)."""

    def __init__(self, pages=None):
        self.asked, self.pages = [], {**PAGES, **(pages or {})}

    def get(self, url):
        self.asked.append(url)
        for category, address in uv.LISTS:
            if url == address:
                return self.pages.get(category) or empty(category)
        return FICHA[FICHAS.get(url.rsplit("id=", 1)[-1], "654")]


class List(unittest.TestCase):
    def test_plazas_del_listado(self):
        rows = uv.parse_list(TSI, "Técnico Superior de Investigación")
        self.assertEqual(len(rows), 42)
        first = rows[0]
        self.assertEqual(first, {
            "ref": "1286514280945", "category": "Técnico Superior de Investigación", "code": "CPI-26-698",
            "url": "https://www.uv.es/uvweb/transparencia-uv/es/personas/ptgas/puestos-trabajo-oferta-empleo/"
                   "convocatorias-seleccion/tecnico-superior-investigacion/cpi-26-698-1285948739277/"
                   "ConvPASInves.html?id=1286514280945",
            "project": "CPI-26-698», a càrrec de la línia d’investigació: «Química supramolecular: reconocimiento "
                       "molecular y aminonanozimas sintéticas».",
            "state": "Presentación de solicitudes"})
        codes = {r["code"] for r in rows}
        self.assertIn("CPI-26-280", codes)  # «CPI-26-280.» en el enlace
        self.assertEqual(sum(r["state"] not in uv.CLOSED for r in rows), 8)

    def test_codigo_literal_sin_el_punto_final(self):
        self.assertEqual(uv._code("CPI-26-280."), "CPI-26-280")
        self.assertEqual(uv._code(" CPI-25- 656 "), "CPI-25- 656")  # las erratas, tal cual
        self.assertEqual(uv._code("PI-26-644"), "PI-26-644")

    def test_fpi_solo_en_la_web_del_servicio(self):
        rows = uv.parse_list(FPI, "FPI")
        self.assertEqual((len(rows), rows[0]["code"]), (32, "CPI-26-600"))
        self.assertTrue(rows[0]["url"].startswith(uv.SITE + "uvweb/servicio-recursos-humanos-pas/"))

    def test_otra_pagina_o_plaza_rara_detienen(self):
        with self.assertRaisesRegex(SourceLayoutError, "no es su listado"):
            uv.parse_list(TSI, "Investigador/a doctor/a")
        with self.assertRaisesRegex(SourceLayoutError, "sin enlace, proyecto o estado"):
            uv.parse_list(TSI.replace("Estado: Presentación de solicitudes", "Presentación de solicitudes", 1),
                          "Técnico Superior de Investigación")
        self.assertEqual(uv.parse_list(empty("Investigador en formación"), "Investigador en formación"), [])


class Labels(unittest.TestCase):
    CAT = "Técnico Superior de Investigación"

    def title(self, project, code="CPI-26-001"):
        return uv.labels(self.CAT, project, code)["title"].removeprefix(self.CAT + " · ")

    def test_proyecto_sin_el_codigo_ni_las_comillas(self):
        self.assertEqual(self.title("«Proyectando los conocimientos TIC de la UV hacia el sector socioeconómico "
                                    "(PROTIC-UV). CPI-26-684»."),
                         "Proyectando los conocimientos TIC de la UV hacia el sector socioeconómico (PROTIC-UV)")
        self.assertEqual(self.title("«Mesopor Technologies S.L. CPI-26-620. (CISPINSEM-2026-13)», a càrrec de la "
                                    "línia d’investigació: «Desarrollo de actividades de I+D+i»."),
                         "Mesopor Technologies S.L. (CISPINSEM-2026-13)")
        self.assertEqual(self.title("«Lipidómica espacial en hígado. CPI-26-187. CIAICO/2024/122»."),
                         "Lipidómica espacial en hígado. CIAICO/2024/122")

    def test_comillas_de_dentro_se_quedan(self):
        self.assertEqual(self.title("«Centro de Excelencia «Severo Ochoa». CPI-26-585, CEX2023-001292-S», a cargo de "
                                    "la línea de investigación: «Física experimental de partículas»."),
                         "Centro de Excelencia «Severo Ochoa». CEX2023-001292-S")

    def test_solo_lo_de_dentro_de_las_comillas(self):
        self.assertEqual(self.title("«Sublimación de espacio cerrado para fotovoltaica en tándem. (COST-PV). », "
                                    "cofinançat per l'Agència Estatal d'Investigació -AEI-"),
                         "Sublimación de espacio cerrado para fotovoltaica en tándem. (COST-PV)")

    def test_si_el_proyecto_es_el_codigo_la_linea(self):
        for project in ("CPI-26-698», a càrrec de la línia d’investigació: «Química supramolecular».",
                        "«CPI-26-716», a càrrec de la línia d'investigació: «Química supramolecular».",
                        "Convocatòria: «CPI-26-232», a càrrec de la línia d’investigació: «Química supramolecular».",
                        "«CPI-26-033 », a càrrec de la línia de recerca: «Química supramolecular».",
                        "«CPI 26-540», in charge of the research line: «Química supramolecular»",
                        "CPI-26-415»» a càrrec de la línia d’investigació: «Química supramolecular»",
                        "PI-26-644», a càrrec de la línia d'investigació: «Química supramolecular».",
                        "«CPI-26- 622», a càrrec de la línia d'investigació: «Química supramolecular»."):
            self.assertEqual(self.title(project), "Química supramolecular", project)
        self.assertEqual(self.title("CPI-26-673,  a càrrec de la línia d’investigació: «PHOTOEMISSION»."),
                         "Photoemission")

    def test_si_sin_el_codigo_solo_queda_puntuacion_la_linea(self):
        # CPI-26-612 y CPI-26-494 en el listado de investigador doctor del 2026-12-04 (Codex, encargo 78)
        real = next(r for r in uv.parse_list(IDR, "Investigador/a doctor/a") if r["code"] == "CPI-26-612")
        self.assertIn("CPI-26-612–", real["project"])
        self.assertEqual(self.title(real["project"]),
                         "Comportamiento estructural de minerales bajo diferentes condiciones de presión y temperatura")

    def test_sin_proyecto_ni_linea_el_codigo(self):
        self.assertEqual(uv.labels(self.CAT, "«CPI-26-663»,", "CPI-26-663"),
                         {"title": f"{self.CAT} · CPI-26-663", "code": "CPI-26-663"})

    def test_areas(self):
        title = uv.labels("Investigador/a doctor/a", "«Puntos cuánticos para fotónica. CPI-26-668».", "CPI-26-668")
        self.assertEqual(areas.project_category(title["title"], "uv"), "Investigador/a doctor/a")
        self.assertEqual(areas.SOURCE_AREAS["uv"], "investigacion")


class Period(unittest.TestCase):
    def test_formas_vistas(self):
        for text, expected in (
                ("Del 19 de novembre al 2 de desembre de 2026", ("2026-11-19", "2026-12-02")),
                ("Del 20 de novembre fins al 3 de desembre de 2026.", ("2026-11-20", "2026-12-03")),
                ("De l'1 al 15 de desembre de 2026.", ("2026-12-01", "2026-12-15")),
                ("Del 10 de novembre al 30 de novembre de 2026.", ("2026-11-10", "2026-11-30")),
                ("Del 16 fins al 27 de novembre de 2026.", ("2026-11-16", "2026-11-27")),
                ("Del 19 d'octubre al 2 de noviembre de 2023", ("2023-10-19", "2023-11-02")),
                ("De l’11 de novembre a l'1 de desembre de 2026", ("2026-11-11", "2026-12-01")),
                ("Del 2 d'octubre al 16 d'octubre de 2026", ("2026-10-02", "2026-10-16")),
                ("Del 1 al 15 de diciembre de 2026", ("2026-12-01", "2026-12-15")),
                ("Del 22 de desembre al 9 de gener de 2027", ("2026-12-22", "2027-01-09")),
                ("Del 22 de desembre de 2026 al 9 de gener de 2027", ("2026-12-22", "2027-01-09"))):
            self.assertEqual(uv.period(text, "CPI-26-001"), expected, text)

    def test_otra_forma_o_imposible_detienen(self):
        for text in ("Del 1 al 15 de desembre de 2026. Ampliat fins al 22 de desembre de 2026.",
                     "15 dies hàbils des de l'endemà de la publicació al DOGV", ""):
            with self.assertRaisesRegex(SourceLayoutError, "ilegible"):
                uv.period(text, "CPI-26-001")
        for text in ("Del 31 de novembre al 15 de desembre de 2026", "Del 20 de desembre de 2026 al 3 de desembre de 2026",
                     "Del 20 al 3 de desembre de 2026", "Del 20 de desembre al 3 de desembre de 2026"):
            with self.assertRaisesRegex(SourceLayoutError, "imposible"):
                uv.period(text, "CPI-26-001")


class Ficha(unittest.TestCase):
    def test_campos(self):
        ficha = uv.parse_ficha(FICHA["698"])
        self.assertEqual({k: ficha[k] for k in ("code", "opens_on", "deadline", "published_on", "positions")},
                         {"code": "CPI-26-698", "opens_on": "2026-12-01", "deadline": "2026-12-15",
                          "published_on": "2026-11-30", "positions": 1})
        self.assertEqual([s["title"] for s in ficha["sections"]], ["Plaza", "Convocatoria", "Solicitudes"])
        solicitudes = ficha["sections"][2]["html"]
        self.assertIn("De l'1 al 15 de desembre de 2026.", solicitudes)
        self.assertIn('href="https://webges.uv.es/uvEntreuWeb/#/login?idform=PI03940_CPI26698"', solicitudes)
        self.assertEqual(uv.parse_ficha(FICHA["713"])["opens_on"], "2026-12-07")  # publicada el 4/12

    def test_notas_en_ingles_y_correccion(self):
        ficha = uv.parse_ficha(FICHA["608"])
        self.assertEqual(ficha["sections"][0]["title"], "Notas informativas")
        self.assertIn(">ENGLISH INFORMATION</a>", ficha["sections"][0]["html"])
        self.assertNotIn("<h3", ficha["sections"][0]["html"])
        convocatoria = uv.parse_ficha(FICHA["654"])["sections"][1]["html"]
        self.assertIn("Correcciones publicaciones oficiales", convocatoria)

    def test_fpi(self):
        ficha = uv.parse_ficha(FPI_600)
        self.assertEqual((ficha["code"], ficha["opens_on"], ficha["deadline"]), ("CPI-26-600", "2026-11-12", "2026-11-25"))
        self.assertEqual(uv.labels("FPI", ficha["project"], ficha["code"])["title"],
                         "FPI · Restauración de humedales mediterráneos: mitigación de GEI, efectos ecológicos e "
                         "implicación social. (PID2025-173732OB-I00)")

    def test_sin_plazo_detiene(self):
        with self.assertRaisesRegex(SourceLayoutError, "sin nombre, proyecto o plazo"):
            uv.parse_ficha(FICHA["698"].replace("Plazo de presentación:", "Plazo:"))
        project = "<li>Proyecto: CPI-26-698», a càrrec de la línia d’investigació: «Química supramolecular: " \
                  "reconocimiento molecular y aminonanozimas sintéticas».</li>"
        self.assertIn(project, FICHA["698"])
        for empty in ("<li>Proyecto: </li>", "<li>Proyecto:</li>", ""):
            with self.assertRaisesRegex(SourceLayoutError, "sin nombre, proyecto o plazo"):
                uv.parse_ficha(FICHA["698"].replace(project, empty))
        with self.assertRaisesRegex(SourceLayoutError, "div.convocatoria"):
            uv.parse_ficha("<html><body><p>Mantenimiento</p></body></html>")


class Offers(unittest.TestCase):
    def test_en_plazo_el_1_de_diciembre(self):
        http = Http()
        source = uv.UvSource(now=at(2026, 12, 1))
        offers = source.list_offers(http)
        self.assertEqual([o.code for o in offers], ["CPI-26-698", "CPI-26-630", "CPI-26-713", "CPI-26-663",
                                                    "CPI-26-608"])
        first = offers[0]
        self.assertEqual((first.ref, first.title, first.category, first.published_on, first.opens_on, first.deadline,
                          first.positions, first.kind, first.deadline_time),
                         ("1286514280945", "Técnico Superior de Investigación · Química supramolecular: reconocimiento "
                          "molecular y aminonanozimas sintéticas", "Técnico Superior de Investigación", "2026-11-30",
                          "2026-12-01", "2026-12-15", 1, None, None))
        self.assertEqual(first.apply_url, first.url)
        self.assertEqual(offers[2].opens_on, "2026-12-07")  # aún no ha empezado: sale igual
        self.assertEqual(offers[3].title, "Investigador/a doctor/a · CPI-26-663")
        self.assertEqual(len(http.asked), LISTS + 8 + 10 + 4)  # los listados y solo las fichas en estado abierto
        cached = Http(pages={})
        detail = source.fetch_detail(cached, first)
        self.assertEqual(cached.asked, [])  # la ficha ya leída en list_offers no se vuelve a pedir
        self.assertEqual(detail.sections[0]["title"], "Plaza")

    def test_estado_desconocido_abre_la_ficha(self):
        page = TSI.replace("Estado: Resolución", "Estado: Corrección de errores", 1)
        http = Http(pages={"Técnico Superior de Investigación": page})
        uv.UvSource(now=at(2026, 12, 1)).list_offers(http)
        self.assertEqual(len(http.asked), LISTS + 9 + 10 + 4)

    def test_la_misma_plaza_en_dos_listados_se_lee_una_vez(self):
        copy = TSI.replace("<title>Técnico Superior de Investigación</title>",
                           "<title>Técnico/a de apoyo a la investigación</title>")
        http = Http(pages={"Técnico/a de apoyo a la investigación": copy})
        offers = uv.UvSource(now=at(2026, 12, 1)).list_offers(http)
        self.assertEqual([o.code for o in offers].count("CPI-26-698"), 1)
        self.assertEqual(len(http.asked), LISTS + 8 + 10 + 4)  # las 8 fichas repetidas no se vuelven a pedir

    def test_ultimo_dia_hasta_medianoche_en_madrid(self):
        # CPI-26-630 acaba el 3/12: a las 23:30 de Madrid (22:30 UTC) sigue; a las 00:30 del 4 (23:30 UTC del 3), no.
        codes = lambda now: [o.code for o in uv.UvSource(now=now).list_offers(Http())]
        self.assertIn("CPI-26-630", codes(datetime(2026, 12, 3, 22, 30, tzinfo=timezone.utc)))
        self.assertNotIn("CPI-26-630", codes(datetime(2026, 12, 3, 23, 30, tzinfo=timezone.utc)))

    def test_todos_los_listados_vacios_detienen(self):
        http = Http(pages={category: empty(category) for category in PAGES})
        with self.assertRaisesRegex(SourceLayoutError, "ningún listado"):
            uv.UvSource(now=at(2026, 12, 1)).list_offers(http)

    def test_ficha_sin_cache_la_relee(self):
        offer = uv.UvSource(now=at(2026, 12, 1)).list_offers(Http())[0]
        http = Http()
        detail = uv.UvSource().fetch_detail(http, offer)
        self.assertEqual(http.asked, [offer.url])
        self.assertIn("CPI-26-698", detail.sections[0]["html"])


if __name__ == "__main__":
    unittest.main()
