import unittest
from datetime import datetime, timezone
from pathlib import Path

from empleo import areas, perfiles
from empleo.model import SourceLayoutError
from empleo.sources import ull

FIXTURES = Path(__file__).parent / "fixtures"
# «Contratos laborales con cargo a proyectos» del 2026-12-04, recortada a sus 50 primeras filas (del 20/11/2026 al
# 26/12/2025; 627 en total).
LIST = (FIXTURES / "ull-lista.html").read_text(encoding="utf-8")
# Fichas del 2026-12-04: 41_I y 19_I en plazo hasta ese día (19_I: «finalizará 4 de diciembre», sin «el»); 24_I sin
# subárea, con el proyecto entre «» y alegaciones; 37_I «comenzará el día 28»; 26_I con «No modifica ni amplía plazos».
REFS = ("2026_41_I", "2026_19_I", "2026_24_I", "2026_37_I", "2026_26_I")
FICHA = {ref: (FIXTURES / f"ull-ficha-{ref}.html").read_text(encoding="utf-8") for ref in REFS}


def at(year, month, day, hour=10, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


class Http:
    """El listado y las fichas por referencia; las que no hay, la 26_I (cerrada el 22/10)."""

    def __init__(self, page=LIST):
        self.asked, self.page = [], page

    def get(self, url):
        self.asked.append(url)
        if url == ull.LIST:
            return self.page
        return next((FICHA[ref] for ref in REFS if f"-{ref.lower()}/" in url), FICHA["2026_26_I"])


class List(unittest.TestCase):
    def test_filas(self):
        rows = ull.parse_list(LIST)
        self.assertEqual(len(rows), 50)
        self.assertEqual(rows[0]["created"], "2026-11-20")
        self.assertEqual(rows[0]["name"], "Convocatoria de un contrato de un investigador junior con cargo a proyecto. "
                         "Subáreas de Trabajos Social y Servicios Sociales ; Psicología Ambiental; Sociología; "
                         "Economía; Antropología (Ref. 2026_41_I)")
        self.assertTrue(rows[0]["url"].startswith("https://www.ull.es/portal/convocatorias/convocatoria/"))
        self.assertTrue(rows[0]["slug"].endswith("-ref-2026_41_i"))
        self.assertEqual(rows[-1]["created"], "2025-12-26")
        self.assertEqual(rows[7]["created"], "2026-11-09")  # «02 Dic 2026» en Modificado no se mira

    def test_tabla_cambiada_detiene(self):
        for broken in (LIST.replace("<th class=\"col-md-2\">Fin</th>", "<th>Plazo</th>"),
                       LIST.replace("<td>20 Nov 2026</td>", "<td>20 Nob 2026</td>", 1),
                       LIST.replace("data-href=\"https://www.ull.es/portal/convocatorias/convocatoria/",
                                    "data-href=\"https://www.ull.es/otra/", 1),
                       LIST.replace("table_convocatorias", "tabla")):
            with self.assertRaises(SourceLayoutError):
                ull.parse_list(broken)

    def test_fecha_imposible_detiene(self):
        with self.assertRaises(SourceLayoutError):
            ull.parse_list(LIST.replace("<td>20 Nov 2026</td>", "<td>31 Nov 2026</td>", 1))


class Labels(unittest.TestCase):
    def title(self, name, project=None):
        return ull.labels(name, project)["title"]

    def test_categoria_y_subarea(self):
        self.assertEqual(ull.labels("Convocatoria de contrato de un técnico con cargo a proyecto. Subárea de Economía "
                                    "(Ref. 2026_23_I)"),
                         {"title": "Técnico · Economía", "category": "Técnico", "code": "2026_23_I"})
        self.assertEqual(self.title("Convocatoria de un contrato de un investigador junior con cargo a proyecto. "
                                    "Subáreas de Trabajos Social y Servicios Sociales ; Psicología Ambiental; "
                                    "Sociología; Economía; Antropología (Ref. 2026_41_I)"),
                         "Investigador junior · Trabajos Social y Servicios Sociales; Psicología Ambiental; Sociología; "
                         "Economía; Antropología")

    def test_formas_vistas(self):
        cases = {
            "Convocatoria de un técnico con cargo a proyecto. Subárea Salud / Medicina. (Ref. 2026_04_I)":
                "Técnico · Salud / Medicina",
            "Convocatoria de contrato de un investigador con cargo a proyecto. Subárea: Salud / Medicina (Ref. 2026_03_I)":
                "Investigador · Salud / Medicina",
            "Convocatoria de contrato de un investigador senior con cargo a proyecto. Subárea de Biodiversidad. "
            "(Ref. 2026_31_I)": "Investigador senior · Biodiversidad",
            "Convocatoria de contrato de  un técnico con cargo a proyecto. Subárea Ciencias Sociales y Jurídicas"
            "(Ref. 2026_33_I)": "Técnico · Ciencias Sociales y Jurídicas",
            "Convocatoria de contrato un técnico superior con cargo a proyecto. Subáreas Biología y Antropología Social "
            "(Ref. 2026_08_T)": "Técnico superior · Biología y Antropología Social",
            "Convocatoria de contrato de un investigador/a senior con cargo a convenio. Subáreas Biología, Farmacia o "
            "Veterinaria (Ref. 2026_34_I)": "Investigador/a senior · Biología, Farmacia o Veterinaria",
            "Convocatoria de un técnico con cargo a proyecto. Subárea Economía Aplicada a las Ciencias Sociales "
            "(Ref.2025_84_I).": "Técnico · Economía Aplicada a las Ciencias Sociales",
        }
        for name, expected in cases.items():
            self.assertEqual(self.title(name), expected, name)

    def test_todos_los_del_listado(self):
        found = [ull.labels(row["name"]) for row in ull.parse_list(LIST)]
        self.assertEqual([f["title"] for f in found if " · " not in f["title"]], ["Técnico superior"])  # 2026_24_I
        self.assertTrue(all(f["code"] for f in found))

    def test_sin_subarea_el_proyecto_o_la_categoria(self):
        name = "Convocatoria de contrato de un técnico superior con cargo a proyecto  (Ref. 2026_24_I)"
        self.assertEqual(self.title(name, "ATLAHUB. Atlantic Hubs"), "Técnico superior · ATLAHUB. Atlantic Hubs")
        self.assertEqual(self.title(name), "Técnico superior")
        # con subárea, el proyecto no se usa
        self.assertEqual(self.title("Convocatoria de contrato de un técnico con cargo a proyecto. Subárea de Economía "
                                    "(Ref. 2026_23_I)", "Otro"), "Técnico · Economía")

    def test_sin_referencia(self):
        self.assertEqual(ull.labels("Convocatoria de contrato de técnico con cargo a proyecto. Subárea: Química"),
                         {"title": "Técnico · Química", "category": "Técnico", "code": None})

    def test_ref_en_minusculas(self):
        self.assertEqual(ull.labels("Convocatoria de contrato de un técnico con cargo a proyecto. Subárea de Química "
                                    "(ref. 2026_23_i)"),
                         {"title": "Técnico · Química", "category": "Técnico", "code": "2026_23_i"})

    def test_otra_forma_detiene(self):
        for name in ("Resolución de 9 de noviembre de 2026 por la que se convoca…",
                     "Convocatoria de contrato de un técnico con cargo a proyecto. Línea: Química (Ref. 2026_99_I)",
                     "Convocatoria de contrato de un técnico con cargo a proyecto. SubáreaQuímica (Ref. 2026_99_I)",
                     "Convocatoria de contrato de un técnico con cargo a proyecto. Subárea de . (Ref. 2026_99_I)"):
            with self.assertRaises(SourceLayoutError, msg=name):
                ull.labels(name)

    def test_areas_y_perfil(self):
        title = self.title("Convocatoria de contrato de un técnico con cargo a proyecto. Subárea de Economía "
                           "(Ref. 2026_23_I)")
        self.assertEqual(areas.project_category(title, "ull"), "Técnico")
        self.assertEqual(areas.SOURCE_AREAS["ull"], "investigacion")
        self.assertEqual(areas.classify(title, source="ull", group="universidades")[0][0], "investigacion")
        self.assertEqual(perfiles.classify(title, "ull"), "tecnico")
        self.assertEqual(perfiles.classify("Investigador junior · Química", "ull"), "investigador")


class Period(unittest.TestCase):
    def test_formas_vistas(self):
        cases = {
            "El plazo de presentación de solicitudes comenzará el 23 de noviembre de 2026 y finalizará el 4 de "
            "diciembre de 2026.": ("2026-11-23", "2026-12-04"),
            "El plazo de presentación de solicitudes comenzará el 23 de noviembre de 2026 y finalizará 4 de diciembre "
            "de 2026.": ("2026-11-23", "2026-12-04"),
            "El plazo de presentación de solicitudes comenzará el día 28 de octubre de 2026 y finalizará el 11 de "
            "noviembre de 2026.": ("2026-10-28", "2026-11-11"),
            "El plazo de presentación de solicitudes comenzará el 22 de diciembre y finalizará el 8 de enero de 2027.":
                ("2026-12-22", "2027-01-08"),
            "El plazo para la presentación de solicitudes comenzará el 23 de noviembre de 2026, y finalizará el 4 de "
            "diciembre del 2026.": ("2026-11-23", "2026-12-04"),
            "El plazo de presentación de solicitudes comenzará 10 de diciembre de 2026 y finalizará el 23 de diciembre "
            "de 2.026.": ("2026-12-10", "2026-12-23"),  # 2026_53_I
        }
        for text, expected in cases.items():
            self.assertEqual(ull.period(text, "x"), expected, text)

    def test_ninguno_dos_o_imposible_detienen(self):
        one = ("El plazo de presentación de solicitudes comenzará el 23 de noviembre de 2026 y finalizará el 4 de "
               "diciembre de 2026.")
        for text in ("Plazo para reclamar desde el 01 de diciembre de 2026 hasta el 15 de diciembre de 2026",
                     one + "\n" + one.replace("4 de", "11 de"),
                     one.replace("4 de diciembre", "31 de noviembre"),
                     one.replace("de 2026.", "de 20260."),
                     one.replace("23 de noviembre de 2026", "23 de diciembre de 2026")):
            with self.assertRaises(SourceLayoutError, msg=text):
                ull.period(text, "x")

    def test_el_mismo_plazo_dos_veces_vale(self):
        one = ("El plazo de presentación de solicitudes comenzará el 23 de noviembre de 2026 y finalizará el 4 de "
               "diciembre de 2026.")
        self.assertEqual(ull.period(one + "\n" + one, "x"), ("2026-11-23", "2026-12-04"))
        other = one.replace("el 23 de noviembre de 2026", "el 23 de Noviembre")
        self.assertEqual(ull.period(one + "\n" + other, "x"), ("2026-11-23", "2026-12-04"))


class Ficha(unittest.TestCase):
    def test_campos(self):
        self.assertEqual({ref: (f["opens_on"], f["deadline"], f["project"]) for ref in REFS
                          if (f := ull.parse_ficha(FICHA[ref], ref))}, {
            "2026_41_I": ("2026-11-23", "2026-12-04", None),
            "2026_19_I": ("2026-11-23", "2026-12-04", None),
            "2026_24_I": ("2026-10-27", "2026-11-10",
                          "ATLAHUB. Atlantic Hubs to boost Marine Algae Land-based Aquaculture and Biotechnology"),
            "2026_37_I": ("2026-10-28", "2026-11-11", "Fórmulas nutracéuticas para la salud cerebral en etapas "
                                                      "perimenopáusicas: Análisis Multiparamétrico"),
            "2026_26_I": ("2026-10-08", "2026-10-22", None),
        })

    def test_apartado_sin_barra_lateral_y_con_la_sede(self):
        sections = ull.parse_ficha(FICHA["2026_24_I"], "2026_24_I")["sections"]
        self.assertEqual(len(sections), 1)
        html = sections[0]["html"]
        self.assertIn("Plazo para presentar alegaciones desde el 02 al 04 de diciembre", html)
        self.assertIn('<a href="https://sede.ull.es/ecivilis-site/bulletinBoard/showBulletin/68533:1">'
                      "Acceso al documento de la convocatoria</a>", html)
        self.assertNotIn("comentarista", html)
        self.assertNotIn("Fecha de Publicación", html)

    def test_proyecto_solo_tras_proyecto(self):
        self.assertIsNone(ull.PROJECT.search("con cargo a la Convocatoria de Ayudas de Proyectos de Investigación 2024 "
                                             "(Fundación Caja Canarias y «La Caixa»)"))

    def test_ampliacion_detiene_y_la_negacion_no(self):
        self.assertIn("No modifica ni amplía plazos establecidos para presentación de solicitudes", FICHA["2026_26_I"])
        for text in ("Se amplía el plazo de presentación de solicitudes hasta el 20 de octubre de 2026",
                     "Resolución de ampliación del plazo de presentación de solicitudes",
                     "Se prorroga el plazo de presentación de solicitudes hasta el 20 de octubre",
                     "El plazo de presentación de solicitudes se amplía hasta el 20 de octubre"):
            self.assertTrue(ull._extended(text), text)
            broken = FICHA["2026_41_I"].replace("Quedarán automáticamente excluidas", text + ". Quedarán")
            with self.assertRaises(SourceLayoutError, msg=text):
                ull.parse_ficha(broken, "2026_41_I")
        for text in ("No modifica ni amplía plazos establecidos para presentación de solicitudes.",
                     "No se modifican ni se amplían los plazos de presentación de solicitudes",
                     "No supone una ampliación del plazo de presentación de solicitudes",
                     "Se amplía el plazo para presentar alegaciones",
                     "Se amplía el plazo de subsanación de solicitudes",
                     "Ampliación del plazo para reclamar contra la lista de solicitudes admitidas"):
            self.assertFalse(ull._extended(text), text)

    def test_proyecto_solo_de_la_resolucion(self):
        novedad = "<p>Resolución de adjudicación del proyecto «Otro» (Novedad 01/12/2026)</p>"
        ficha = FICHA["2026_41_I"].replace("<p style=\"text-align: justify\">El plazo", novedad + "<p>El plazo", 1)
        self.assertIn(novedad, ficha)
        self.assertIsNone(ull.parse_ficha(ficha, "2026_41_I")["project"])

    def test_sin_cabecera_o_sin_plazo_detiene(self):
        for broken in (FICHA["2026_41_I"].replace("informacion-general", "otra"),
                       FICHA["2026_41_I"].replace("El plazo de presentación", "La presentación")):
            with self.assertRaises(SourceLayoutError):
                ull.parse_ficha(broken, "2026_41_I")


class Source(unittest.TestCase):
    def test_en_plazo_el_4_de_diciembre(self):
        http = Http()
        offers = ull.UllSource(now=at(2026, 12, 4)).list_offers(http)
        self.assertEqual([o.ref for o in offers], ["2026_41_I", "2026_19_I"])
        first = offers[0]
        self.assertEqual(first.title, "Investigador junior · Trabajos Social y Servicios Sociales; Psicología "
                                      "Ambiental; Sociología; Economía; Antropología")
        self.assertEqual((first.company, first.category, first.code, first.kind), (
            "Universidad de La Laguna", "Investigador junior", "2026_41_I", None))
        self.assertEqual((first.published_on, first.opens_on, first.deadline), ("2026-11-20", "2026-11-23", "2026-12-04"))
        self.assertEqual(first.url, first.apply_url)
        self.assertEqual(offers[1].title, "Auxiliar técnico · Biomedicina")
        # el listado y las fichas creadas desde el 20/10 (45 días): 18
        self.assertEqual(http.asked[0], ull.LIST)
        self.assertEqual(len(http.asked), 1 + 18)

    def test_sin_subarea_el_proyecto_de_la_ficha(self):
        offers = ull.UllSource(now=at(2026, 11, 10)).list_offers(Http())
        found = {o.ref: o.title for o in offers}
        self.assertEqual(found["2026_24_I"], "Técnico superior · ATLAHUB. Atlantic Hubs to boost Marine Algae "
                                             "Land-based Aquaculture and Biotechnology")
        self.assertEqual(found["2026_37_I"], "Investigador senior · Neurociencia")

    def test_ultimo_dia_hasta_medianoche_en_madrid(self):
        self.assertEqual(len(ull.UllSource(now=at(2026, 12, 4, 22, 59)).list_offers(Http())), 2)
        self.assertEqual(ull.UllSource(now=at(2026, 12, 4, 23, 0)).list_offers(Http()), [])

    def test_la_misma_referencia_se_lee_una_vez(self):
        rows = LIST.split("<tr class='click'")
        page = "<tr class='click'".join([rows[0], rows[1], rows[1], *rows[2:]])
        http = Http(page)
        offers = ull.UllSource(now=at(2026, 12, 4)).list_offers(http)
        self.assertEqual([o.ref for o in offers], ["2026_41_I", "2026_19_I"])
        self.assertEqual(len(http.asked), 1 + 18)

    def test_la_misma_referencia_en_dos_fichas_detiene(self):
        rows = LIST.split("<tr class='click'")
        page = "<tr class='click'".join([rows[0], rows[1], rows[1].replace("-ref-2026_41_i/", "-ref-2026_41_i-2/"),
                                         *rows[2:]])
        with self.assertRaises(SourceLayoutError):
            ull.UllSource(now=at(2026, 12, 4)).list_offers(Http(page))

    def test_ficha_de_la_lectura_y_sin_cache_la_relee(self):
        source = ull.UllSource(now=at(2026, 12, 4))
        http = Http()
        offer = source.list_offers(http)[0]
        asked = len(http.asked)
        self.assertIn("23 de noviembre", source.fetch_detail(http, offer).sections[0]["html"])
        self.assertEqual(len(http.asked), asked)
        fresh = ull.UllSource(now=at(2026, 12, 4))
        self.assertIn("23 de noviembre", fresh.fetch_detail(http, offer).sections[0]["html"])
        self.assertEqual(http.asked[-1], offer.url)


if __name__ == "__main__":
    unittest.main()
