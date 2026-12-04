import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from empleo import areas
from empleo.model import SourceLayoutError
from empleo.sources import udl

FIXTURES = Path(__file__).parent / "fixtures"
# Lectura del 2026-12-04. Recerca: 50 concursos postdoctorales (33/2026 hasta el 5/1, 30/2026 hasta el 7/12) y 28
# predoctorales (32 y 31/2026 hasta el 15/12; el 10/2026, en inglés). Projectes temporals: 203 filas, solo la 58/2026 en plazo (hasta el
# 9/12; la 55/2026 cerró el 3/12). Texto de los PDF de la 58/2026 (P23019) y de la 56/2026 (B26010).
POSTDOC = (FIXTURES / "udl-recerca-postdoc.html").read_text(encoding="utf-8")
PREDOC = (FIXTURES / "udl-recerca-predoc.html").read_text(encoding="utf-8")
PTGAS = (FIXTURES / "udl-projectes-temporals.html").read_text(encoding="utf-8")
EDICTE = (FIXTURES / "udl-edicte-660576.json").read_text(encoding="utf-8")
PDF_58 = (FIXTURES / "udl-anuncio-58.txt").read_text(encoding="utf-8")
PDF_56 = (FIXTURES / "udl-anuncio-56.txt").read_text(encoding="utf-8")
POSTDOC_URL, PREDOC_URL = udl.RECERCA_LISTS


def at(year, month, day, hour=10):
    return datetime(year, month, day, hour, tzinfo=timezone.utc)


class Http:
    def __init__(self):
        self.asked = []

    def get(self, url):
        self.asked.append(url)
        if url == POSTDOC_URL:
            return POSTDOC
        if url == PREDOC_URL:
            return PREDOC
        if url == udl.PTGAS:
            return PTGAS
        if url == f"{udl.TAULER}/api/edictes/660576?ens=14&locale=ca":
            return EDICTE
        if url == f"{udl.TAULER}/api/documents/f0a59972-1eda-4408-8803-ca250079b850/info?ens=14":
            return json.dumps({"codiResposta": 0, "url": "https://s3.example/edicte.pdf?firma"})
        raise AssertionError(url)


def read_pdf(http, url, what):
    assert url == "https://s3.example/edicte.pdf?firma", url
    return PDF_58


class Recerca(unittest.TestCase):
    def test_postdoctorales(self):
        rows = udl.parse_recerca(POSTDOC, POSTDOC_URL)
        self.assertEqual(len(rows), 50)
        first = rows[0]
        self.assertEqual(
            {k: first[k] for k in ("code", "category", "project", "deadline", "url", "page")},
            {"code": "33/2026 REC", "category": "Investigador/a postdoctoral",
             "project": "N26054 - Sustainability in Energy, Machinery, Buildings and Advanced Computing - SEMBAC "
                        "(Ref. 2025 SGR 00234)",
             "deadline": "2027-01-05", "url": "https://tauler.seu-e.cat/detall?idEns=14&idEdicte=662606",
             "page": POSTDOC_URL})
        self.assertIn('href="https://www.recercaitransferencia.udl.cat/export/sites/Recerca/', first["html"])
        self.assertEqual(rows[7]["deadline"], "2026-10-02")  # «2/10/2026»
        categories = {row["category"] for row in rows}
        self.assertEqual(categories, {"Investigador/a postdoctoral", "Investigador/a Ordinari",
                                      "Investigador/a ordinari"})
        self.assertTrue(next(r for r in rows if r["code"] == "27/2025 REC")["project"].startswith("N23058 - "))

    def test_predoctorales(self):
        rows = udl.parse_recerca(PREDOC, PREDOC_URL)
        self.assertEqual(len(rows), 28)
        self.assertEqual((rows[0]["code"], rows[0]["category"], rows[0]["deadline"]),
                         ("32/2026 REC", "Investigador/a en formació", "2026-12-15"))  # «fins al 15/12/2026»
        by_code = {row["code"]: row for row in rows}
        self.assertEqual(by_code["36/2025 REC"]["project"], "Biotecnologia i Bioeconomia Agrària")  # «Línia de recerca»
        self.assertEqual(by_code["14/2025 REC"]["deadline"], "2025-05-02")  # «fins al 02/05/2025 Publicació e-tauler»
        english = by_code["10/2026 REC"]  # «Call UdL 10/2026 REC», «Application deadline: Until May 27th»
        self.assertEqual((english["category"], english["deadline"]), ("Research Staff in Training", "2026-05-27"))
        self.assertTrue(english["project"].startswith("RESTORATIVE - Grid-Scale Energy Storage"))

    def test_plazo_en_ingles(self):
        self.assertEqual(udl._deadline("Until December 3rd, 2027", "2026"), "2027-12-03")
        self.assertIsNone(udl._deadline("Until Mayo 27th", "2026"))
        self.assertIsNone(udl._deadline("5 de gener", "2026"))

    def test_sin_pestana_o_sin_plazo_detiene(self):
        with self.assertRaises(SourceLayoutError):
            udl.parse_recerca(POSTDOC.replace(udl.SECTION, "Altres concursos"), POSTDOC_URL)
        with self.assertRaises(SourceLayoutError):
            udl.parse_recerca(POSTDOC.replace("05/01/2027", "5 de gener", 1), POSTDOC_URL)
        with self.assertRaises(SourceLayoutError):
            udl.parse_recerca(POSTDOC.replace("Concurs UdL 33/2026 REC", "Concurs UdL 33-2026", 1), POSTDOC_URL)


class Ptgas(unittest.TestCase):
    def test_tabla(self):
        rows = udl.parse_ptgas(PTGAS)
        self.assertEqual(len(rows), 203)
        first = rows[0]
        self.assertEqual(
            {k: first[k] for k in ("code", "edicte", "published_on", "opens_on", "deadline")},
            {"code": "58/2026 P23019", "edicte": "660576", "published_on": "2026-11-24", "opens_on": "2026-11-25",
             "deadline": "2026-12-09"})
        self.assertIn("sollicitud_58_2026_P23019_EMSA.pdf", first["html"])
        self.assertIn('href="https://www.udl.cat/export/', first["html"])
        codes = {row["code"] for row in rows}
        self.assertIn("71/2025 N22027", codes)  # «(Ref. 71/2025 projecte N22027)»
        self.assertEqual(next(row for row in rows if row["code"] == "36/2025 G24008")["deadline"],
                         "2025-05-23")  # «23-05-2025»
        old = next(row for row in rows if row["code"] == "6/2025 N23027")
        self.assertEqual((old["deadline"], old["edicte"]), ("2025-02-26", None))  # e-Tauler viejo (tauler.seu.cat)

    def test_cambios_detienen(self):
        with self.assertRaises(SourceLayoutError):
            udl.parse_ptgas(PTGAS.replace("<th>Fi presentació</th>", "<th>Fi</th>"))
        with self.assertRaises(SourceLayoutError):
            udl.parse_ptgas(PTGAS.replace("<td>09/12/2026</td>", "<td>9 de desembre</td>", 1))


class Pdf(unittest.TestCase):
    def test_campos(self):
        found = udl.parse_pdf(PDF_58, "58/2026 P23019")
        self.assertEqual(found, {
            "category": "Personal tècnic, de gestió i d'administració i serveis",
            "project": "P23019 – Biocalcificaciones en suelos agrícolas como estrategia de secuestro de carbono "
                       "(Ref. PID2022-142227NB-C22)",
            "object": "Realitzar làmines primes de sòls dins del projecte PID2022-142227NB-C22",
            "positions": 1})
        self.assertEqual(udl.parse_pdf(PDF_56, "56/2026 B26010")["project"],
                         "B26010 – Conservació de recursos genètics i millora de l'eficiència en vaca de carn")

    def test_sin_proyecto_o_de_otro_proyecto_detiene(self):
        with self.assertRaises(SourceLayoutError):
            udl.parse_pdf(PDF_58.replace("Projecte: P23019", "Projecte P23019"), "58/2026 P23019")
        with self.assertRaises(SourceLayoutError):
            udl.parse_pdf(PDF_58, "56/2026 B26010")


class Title(unittest.TestCase):
    def test_categoria_y_proyecto_sin_ref(self):
        self.assertEqual(udl.title("Investigador/a postdoctoral", "N26054 - Sustainability - SEMBAC (Ref. 2025 SGR 00234)"),
                         "Investigador/a postdoctoral · N26054 - Sustainability - SEMBAC")
        self.assertEqual(udl.title("X", "B25009 – Preparació base dades genòmiques (Ref. ---)"),
                         "X · B25009 – Preparació base dades genòmiques")
        self.assertEqual(udl.title("X", "G24010 - Niu.link (Ref.: EFA090/01)"), "X · G24010 - Niu.link")
        self.assertEqual(udl.title("X", "N24025 - Valorizing Agrifood Residues - AGRIBI-OPACK - (Ref. PCI2024-153429)."),
                         "X · N24025 - Valorizing Agrifood Residues - AGRIBI-OPACK")
        self.assertEqual(udl.title("X", "N26010 (INGENIERIA FUNCIONAL DE NANOTRAN)."),
                         "X · N26010 (INGENIERIA FUNCIONAL DE NANOTRAN)")
        self.assertEqual(udl.title("X", "B26008 – INTEGRACIÓ SISTEMES EMMAGATZEMATGE ENERGIA TÈRMICA"),
                         "X · B26008 – integració sistemes emmagatzematge energia tèrmica")
        self.assertEqual(udl.title("X", "“CONSOLIDACION INVESTIGADORA. AITOR AMEZTEGUI GONZÁLEZ\" ”"),
                         "X · Consolidacion investigadora. aitor ameztegui gonzález\"")
        self.assertEqual(areas.project_category("Investigador/a en formació · N26025-Seaweed", "udl"),
                         "Investigador/a en formació")


class Source(unittest.TestCase):
    def read(self, now):
        source, http = udl.UdlSource(now=now), Http()
        with mock.patch.object(udl, "read_pdf", read_pdf):
            return source, http, source.list_offers(http)

    def test_en_plazo_el_4_de_diciembre(self):
        source, http, offers = self.read(at(2026, 12, 4))
        self.assertEqual([o.ref for o in offers],
                         ["33/2026 REC", "30/2026 REC", "32/2026 REC", "31/2026 REC", "58/2026 P23019"])
        ptgas = offers[-1]
        self.assertEqual(ptgas.title, "Personal tècnic, de gestió i d'administració i serveis · P23019 – "
                                      "Biocalcificaciones en suelos agrícolas como estrategia de secuestro de carbono")
        self.assertEqual((ptgas.url, ptgas.apply_url, ptgas.code, ptgas.positions),
                         ("https://tauler.seu-e.cat/detall?idEns=14&idEdicte=660576", udl.PTGAS, "58/2026 P23019", 1))
        self.assertEqual((ptgas.published_on, ptgas.opens_on, ptgas.deadline), ("2026-11-24", "2026-11-25", "2026-12-09"))
        recerca = offers[2]
        self.assertEqual(recerca.title, "Investigador/a en formació · N26025-Seaweed as a sustainable aquatic "
                                        "plant-based protein: A strategi for healthy ageing and nutrition in "
                                        "mediterranean populations-nutriage")
        self.assertEqual((recerca.apply_url, recerca.deadline, recerca.opens_on), (PREDOC_URL, "2026-12-15", None))
        self.assertEqual(len(http.asked), 5)  # tres páginas, edicto y documento (el PDF, aparte)
        detail = source.fetch_detail(http, ptgas)
        self.assertEqual([s["title"] for s in detail.sections], ["La convocatoria", "Proyecto", "Objeto del contrato"])
        self.assertEqual(len(http.asked), 5)  # sin volver a leer
        self.assertIn("Contracte:", source.fetch_detail(http, offers[0]).sections[0]["html"])

    def test_sin_ptgas_en_plazo_no_pide_edictos(self):
        _, http, offers = self.read(at(2026, 12, 10))
        self.assertEqual([o.ref for o in offers], ["33/2026 REC", "32/2026 REC", "31/2026 REC"])
        self.assertEqual(http.asked, [POSTDOC_URL, PREDOC_URL, udl.PTGAS])

    def test_la_cache_es_de_la_ultima_lectura(self):
        source, http, offers = self.read(at(2026, 12, 4))
        global POSTDOC
        saved, POSTDOC = POSTDOC, POSTDOC.replace("Concurs UdL 33/2026 REC", "Concurs UdL 33/2025 REC", 1)
        try:
            with mock.patch.object(udl, "read_pdf", read_pdf):
                self.assertNotIn("33/2026 REC", [o.ref for o in source.list_offers(http)])
                self.assertIsNone(source.fetch_detail(http, offers[0]))
        finally:
            POSTDOC = saved

    def test_ficha_sin_lectura_previa(self):
        source, http, offers = self.read(at(2026, 12, 4))
        other = udl.UdlSource(now=at(2026, 12, 4))
        with mock.patch.object(udl, "read_pdf", read_pdf):
            self.assertEqual(len(other.fetch_detail(http, offers[0]).sections), 1)
            gone = offers[0].__class__(**{**offers[0].__dict__, "ref": "1/2020 REC"})
            self.assertIsNone(other.fetch_detail(http, gone))


if __name__ == "__main__":
    unittest.main()
