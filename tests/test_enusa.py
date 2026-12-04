import unittest
from datetime import datetime, timezone
from pathlib import Path

from empleo import ingest
from empleo.model import SourceLayoutError
from empleo.sources import enusa

FIXTURES = Path(__file__).parent / "fixtures"


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def pager(start, nonce):
    """Pie de la lista con el enlace a otra página, como lo publica Cegid."""
    return (
        '<table class = "tablanavegacion"><tr><td class="fuentebarraregistros">\n\t<a href="javascript:'
        "parametros=['zinicios','estado','item','nodo','valor','nombre_valor'];"
        f"valores=['{start}','11','null','null','null','null'];"
        f"m4navegar('jobsite/js_proces_anonymous_nonce_{nonce}.jsp',parametros,valores);\">"
        "11&nbsp;-&nbsp;13</a></td></tr></table>")


SECOND_PAGE = """<td>Núm. de ofertas:&nbsp;7</td>
<table><tr class = "fuentecampo">
<td width="60%" align="left"><a onClick="visible_procesos(881);" style="cursor:hand;" href="#destino_descripcion">T&#201;CNICO/A TITULADO/A DESMANTELAMIENTO MV-944</a> </td>
<td width="20%" align="right"> 881-TTRECAM </td>
<td width="20%" align="right">&nbsp;2026-11-13 </td>
</tr></table>
<table class="invisible2" width="100%" id="CAPA881" name="CAPA881"><tr><td class="fuentevalor">
<p>ENUSA necesita cubrir un puesto. Inscripción hasta el próximo día 18 de diciembre de 2026.</p>
</td></tr></table>
""" + pager(1, "C")
SECOND_URL = (f"{enusa.HOST}/servlet/CheckSecurity/JSP/jobsite/js_proces_anonymous_nonce_B.jsp"
              "?zinicios=11&estado=11&item=null&nodo=null&valor=null&nombre_valor=null")


class FakeHttp:
    def __init__(self, html=None, pages=None):
        self.html, self.requests = html or fixture("enusa-bolsa.html"), []
        self.pages = pages or {}

    def get(self, url):
        self.requests.append(("GET", url))
        return self.pages.get(url, "<html></html>")

    def post(self, url, fields):
        self.requests.append(("POST", url, fields))
        return self.html


class Listing(unittest.TestCase):
    def test_lee_filas_y_descripciones(self):
        processes = enusa.parse_listing(fixture("enusa-bolsa.html"))
        self.assertEqual([p["code"] for p in processes],
                         ["861-OPTAYM", "862-OPTAYM", "878-TTOFYD", "875-ADMUO", "880-OPEALM", "818-OPEUPC"])
        first = processes[0]
        self.assertEqual(first["title"], "OPERARIO/A TRATAMIENTO AGUAS, ING PLANTA Y MANTEN- MECA")
        self.assertEqual(first["published_on"], "2026-11-05")

    def test_sin_contador_no_pasa_por_vacia(self):
        with self.assertRaises(SourceLayoutError):
            enusa.parse_listing("<h1>Mantenimiento</h1>")

    def test_fila_sin_su_descripcion_no_se_interpreta(self):
        html = fixture("enusa-bolsa.html").replace('id="CAPA878"', 'id="OTRA878"')
        with self.assertRaises(SourceLayoutError):
            enusa.parse_listing(html)

    def test_bolsa_vacia(self):
        self.assertEqual(enusa.parse_listing("<td>Núm. de ofertas:&nbsp;0</td>"), [])

    def test_declara_ofertas_pero_no_hay_filas(self):
        with self.assertRaises(SourceLayoutError):
            enusa.parse_listing("<td>Núm. de ofertas:&nbsp;3</td>")

    def test_lectura_incompleta_no_pasa_por_completa(self):
        # Cegid pagina la lista: con dos páginas solo llegaba la primera y los estados oscilaban.
        html = fixture("enusa-bolsa.html").replace("ofertas:&nbsp;6", "ofertas:&nbsp;13")
        with self.assertRaises(SourceLayoutError):
            enusa.parse_listing(html)

    def test_pagina_repetida_cuenta_una_vez(self):
        html = fixture("enusa-bolsa.html")
        self.assertEqual(len(enusa.parse_listing(html, html)), 6)
        twelve = html.replace("ofertas:&nbsp;6", "ofertas:&nbsp;12")
        with self.assertRaises(SourceLayoutError):
            enusa.parse_listing(twelve, twelve)

    def test_bolsa_que_cambia_entre_paginas(self):
        # 6 + 1 filas cuadran con el 7 de la primera, pero la segunda ya declara 8: falta una.
        first = fixture("enusa-bolsa.html").replace("ofertas:&nbsp;6", "ofertas:&nbsp;7")
        self.assertEqual(len(enusa.parse_listing(first, SECOND_PAGE)), 7)
        with self.assertRaises(SourceLayoutError):
            enusa.parse_listing(first, SECOND_PAGE.replace("ofertas:&nbsp;7", "ofertas:&nbsp;8"))


class Pages(unittest.TestCase):
    def setUp(self):
        first = fixture("enusa-bolsa.html").replace("ofertas:&nbsp;6", "ofertas:&nbsp;7") + pager(11, "B")
        self.http = FakeHttp(first, {SECOND_URL: SECOND_PAGE})
        self.source = enusa.EnusaSource()
        self.offers = {o.ref: o for o in self.source.list_offers(self.http)}

    def test_enlace_del_pie(self):
        self.assertEqual(enusa.page_links(pager(11, "B")), {11: SECOND_URL})

    def test_sigue_el_pie_sin_volver_a_la_primera(self):
        self.assertEqual([r[:2] for r in self.http.requests],
                         [("GET", enusa.LANDING), ("POST", enusa.LOGIN), ("GET", SECOND_URL)])

    def test_lee_las_ofertas_de_la_segunda_pagina(self):
        self.assertEqual(self.offers["881-TTRECAM"].deadline, "2026-12-18")
        self.assertEqual(len(self.offers), 5)


class Offers(unittest.TestCase):
    def setUp(self):
        self.source = enusa.EnusaSource()
        self.http = FakeHttp()
        self.offers = {o.ref: o for o in self.source.list_offers(self.http)}

    def test_abre_sesion_de_invitado_antes_de_pedir_la_lista(self):
        self.assertEqual(self.http.requests[0][0], "GET")
        method, url, fields = self.http.requests[1]
        self.assertEqual((method, url), ("POST", enusa.LOGIN))
        self.assertEqual(fields["_TYPE_LOGON"], "ANONYMOUS")

    def test_solo_los_procesos_con_plazo_son_ofertas(self):
        self.assertEqual(sorted(self.offers), ["818-OPEUPC", "875-ADMUO", "878-TTOFYD", "880-OPEALM"])

    def test_plazo_contrato_y_plazas(self):
        indefinida = self.offers["878-TTOFYD"]
        self.assertEqual(indefinida.deadline, "2026-11-19")
        self.assertEqual(indefinida.kind, "indefinido")
        self.assertEqual(indefinida.positions, 1)
        self.assertEqual(indefinida.title, "TÉCNICO/A TIITULADO/A ORGANIZACIÓN, FORMACIÓN Y DESARRO")
        self.assertEqual(self.offers["880-OPEALM"].kind, "temporal")

    def test_plazo_sin_ano_toma_el_de_la_publicacion(self):
        # «hasta el próximo día 11 de noviembre a las 23:59», publicada el 26-10-2026
        self.assertEqual(self.offers["875-ADMUO"].deadline, "2026-11-11")
        self.assertEqual(enusa._deadline("hasta el próximo día 5 de enero", "2026-12-20"), "2027-01-05")
        self.assertIsNone(enusa._deadline("hasta el próximo día 5 de enero", None))

    def test_si_amplian_el_plazo_vale_la_fecha_mayor(self):
        # el aviso dice «hasta el 18 de noviembre» y el texto original, «hasta el 5 de noviembre»
        self.assertEqual(self.offers["818-OPEUPC"].deadline, "2026-11-18")

    def test_localidad_cuando_el_texto_no_cierra_con_punto(self):
        # «Ubicación : Centro de trabajo de Madrid Horario: Según convenio del C.T. de Madrid»
        detail = self.source.fetch_detail(self.http, self.offers["875-ADMUO"])
        self.assertEqual(detail.location, "Madrid")

    def test_ficha_con_texto_y_localidad(self):
        detail = self.source.fetch_detail(self.http, self.offers["880-OPEALM"])
        self.assertEqual(detail.location, "Juzbado (Salamanca)")
        (section,) = detail.sections
        self.assertIn("seleccion@enusa.es", section["html"])
        self.assertNotIn("<table", section["html"])
        self.assertNotIn("style=", section["html"])

    def test_los_resultados_son_anuncios_sin_candidaturas(self):
        items = self.source.list_announcements(self.http)
        self.assertEqual(len(items), 2)  # el 875 tiene plazo abierto: es oferta
        self.assertEqual({i.date for i in items}, {"2026-11-05"})
        self.assertTrue(all(i.title == "Resultado de la revisión de requisitos mínimos" for i in items))
        self.assertTrue(all("00000" not in i.title and "DESCARTADO" not in i.title for i in items))
        self.assertEqual(len({i.key for i in items}), 2)


class EndToEnd(unittest.TestCase):
    def test_ingesta_completa(self):
        source, http, offers = enusa.EnusaSource(), FakeHttp(), {}
        now = datetime(2026, 11, 7, 12, tzinfo=timezone.utc)
        events = ingest.reconcile(offers, source.list_offers(http), "enusa", now)
        ingest.fetch_details(source, http, offers, events)
        ingest.apply_enrichment(source, http, offers)
        record = offers["878-TTOFYD"]
        self.assertEqual(record["id"], "enusa:878-TTOFYD")
        self.assertEqual(record["location"], "Madrid")
        self.assertEqual(record["region"], "Comunidad de Madrid")
        self.assertRegex(record["published_on"], r"^2026-\d{2}-\d{2}$")
        self.assertEqual(len(offers), 4)


if __name__ == "__main__":
    unittest.main()
