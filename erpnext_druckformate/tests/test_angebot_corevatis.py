"""Gruppierung und Kennzeichnung für „Angebot Corevatis“ (ohne Frappe):
``python -m unittest erpnext_druckformate.tests.test_angebot_corevatis`` aus der Repo-Wurzel."""

import unittest

from erpnext_druckformate import angebot_corevatis as ac


def pos(code, amount, raum=None, bauteil=None, **extra):
	return {"item_code": code, "amount": amount, "cv_raum": raum, "cv_bauteil": bauteil, **extra}


class TestGruppiere(unittest.TestCase):
	def test_ohne_raum_eine_gruppe_fortlaufend(self):
		gruppen = ac.gruppiere([pos("A", 10), pos("B", 20), pos("C", 5)])
		self.assertEqual(len(gruppen), 1)
		self.assertEqual(gruppen[0]["nr"], "")
		self.assertEqual(gruppen[0]["titel"], "")
		self.assertEqual([p["nr"] for p in gruppen[0]["positionen"]], ["1", "2", "3"])
		self.assertEqual(gruppen[0]["summe"], 35)

	def test_gruppen_nach_erstem_auftreten(self):
		items = [
			pos("A", 100, "Keller 1", "Innenwand"),
			pos("B", 50, "Keller 2", "Boden"),
			pos("C", 25, "Keller 1", "Innenwand"),
			pos("D", 10),
		]
		gruppen = ac.gruppiere(items)
		self.assertEqual([g["titel"] for g in gruppen], ["Keller 1 – Innenwand", "Keller 2 – Boden", ac.GRUPPE_OHNE_ANGABE])
		self.assertEqual([g["nr"] for g in gruppen], ["1", "2", "3"])
		self.assertEqual([p["nr"] for p in gruppen[0]["positionen"]], ["1.1", "1.2"])
		self.assertEqual([p["row"]["item_code"] for p in gruppen[0]["positionen"]], ["A", "C"])
		self.assertEqual([g["summe"] for g in gruppen], [125, 50, 10])

	def test_nur_raum_oder_nur_bauteil(self):
		gruppen = ac.gruppiere([pos("A", 1, "Keller"), pos("B", 1, None, "Sockel")])
		self.assertEqual([g["titel"] for g in gruppen], ["Keller", "Sockel"])

	def test_leerzeichen_und_none_gleich(self):
		gruppen = ac.gruppiere([pos("A", 1, " Keller ", ""), pos("B", 1, "Keller", None)])
		self.assertEqual(len(gruppen), 1)

	def test_eventual_und_alternativ_nicht_in_summe(self):
		items = [
			pos("A", 100, "Keller"),
			pos("E", 40, "Keller", cv_eventualposition=1, is_alternative=1),
			pos("X", 70, "Keller", cv_alternativposition=1, is_alternative=1),
			pos("Y", 30, "Keller", is_alternative=1),
		]
		gruppe = ac.gruppiere(items)[0]
		self.assertEqual(gruppe["summe"], 100)
		self.assertEqual(
			[p["art"] for p in gruppe["positionen"]], [None, ac.EVENTUAL, ac.ALTERNATIV, ac.ALTERNATIV]
		)
		self.assertEqual([p["in_summe"] for p in gruppe["positionen"]], [True, False, False, False])

	def test_titel_gliedern_statt_raum(self):
		"""Angebotspakete: Titel (``cv_abschnitt``) sind die Gruppen, der Raum steht an der Position."""
		items = [
			{**pos("A", 10, "Keller 1", "Außenwand"), "cv_abschnitt": "Vorarbeiten"},
			{**pos("B", 20, "Keller 1"), "cv_abschnitt": "Innenabdichtung"},
			{**pos("C", 5, "Keller 2"), "cv_abschnitt": "Vorarbeiten"},
			pos("D", 1),
		]
		gruppen = ac.gruppiere(items)
		self.assertEqual(
			[(g["nr"], g["titel"], g["summe"]) for g in gruppen],
			[("1", "Vorarbeiten", 15), ("2", "Innenabdichtung", 20), ("3", ac.GRUPPE_OHNE_ANGABE, 1)],
		)
		self.assertEqual([p["raum"] for p in gruppen[0]["positionen"]], ["Keller 1", "Keller 2"])

	def test_summe_gerundet_und_robust(self):
		gruppe = ac.gruppiere([pos("A", 0.1), pos("B", 0.2), pos("C", None), pos("D", "x")])[0]
		self.assertEqual(gruppe["summe"], 0.3)

	def test_leer(self):
		self.assertEqual(ac.gruppiere(None), [])
		self.assertEqual(ac.gruppiere([]), [])


class TestLohnMaterial(unittest.TestCase):
	"""Handwerker#105: HS-02 aus docs/P3.7-lohn-material-ausweis.md (Repo Handwerker)."""

	def test_anteile_der_position(self):
		self.assertEqual(
			ac.anteile_der_position(pos("HS-02", 390.11, cv_materialanteil=128.70, cv_lohnanteil=261.41)),
			{
				"material": 128.70,
				"lohn": 261.41,
				"teile": [{"text": "Material", "betrag": 128.70}, {"text": "Lohn", "betrag": 261.41}],
			},
		)
		# Regiestunde: alles Lohn - im Druck nur „Lohn …“, kein „Material € 0,00“
		self.assertEqual(
			ac.anteile_der_position(pos("AZ-01", 139.20, cv_materialanteil=0, cv_lohnanteil=139.20))["teile"],
			[{"text": "Lohn", "betrag": 139.20}],
		)
		# reine Materialposition: nur „Material …“
		self.assertEqual(
			ac.anteile_der_position(pos("MAT", 40, cv_materialanteil=40, cv_lohnanteil=0))["teile"],
			[{"text": "Material", "betrag": 40.0}],
		)

	def test_ohne_oder_unstimmige_werte_kein_ausweis(self):
		self.assertIsNone(ac.anteile_der_position(pos("A", 100)))  # ohne App / älterer Beleg
		self.assertIsNone(ac.anteile_der_position(pos("A", 100, cv_lohnanteil=40)))  # Material fehlt
		self.assertIsNone(ac.anteile_der_position(pos("A", 100, cv_materialanteil=0, cv_lohnanteil=0)))
		self.assertIsNone(ac.anteile_der_position(pos("A", 100, cv_materialanteil=50, cv_lohnanteil=40)))

	def test_summen(self):
		doc = {"cv_material_netto": 128.70, "cv_material_brutto": 153.15, "cv_lohn_netto": 261.41, "cv_lohn_brutto": 311.08}
		self.assertEqual(
			ac.lohn_material_summen(doc),
			{"material": {"netto": 128.70, "brutto": 153.15}, "lohn": {"netto": 261.41, "brutto": 311.08}},
		)
		self.assertIsNone(ac.lohn_material_summen({}))
		self.assertIsNone(ac.lohn_material_summen({"cv_material_netto": 0, "cv_lohn_netto": 0}))

	def test_davon_zeilen_arbeitskosten_zuerst(self):
		"""Wortlaut § 35a Abs. 3 EStG „Arbeitskosten“, zuerst die begünstigten; 0-Zeilen entfallen."""
		summen = ac.lohn_material_summen(
			{"cv_material_netto": 128.70, "cv_material_brutto": 153.15, "cv_lohn_netto": 261.41, "cv_lohn_brutto": 311.08}
		)
		self.assertEqual(
			ac.davon_zeilen(summen),
			[
				{"text": "davon Arbeitskosten (§ 35a EStG, begünstigt)", "netto": 261.41, "brutto": 311.08},
				{"text": "davon Materialkosten", "netto": 128.70, "brutto": 153.15},
			],
		)
		regie = ac.lohn_material_summen(
			{"cv_material_netto": 0, "cv_material_brutto": 0, "cv_lohn_netto": 139.2, "cv_lohn_brutto": 165.65}
		)
		self.assertEqual([z["text"] for z in ac.davon_zeilen(regie)], [ac.DAVON_ARBEITSKOSTEN])
		self.assertEqual(ac.davon_zeilen(None), [])


class TestTexte(unittest.TestCase):
	def test_kundennummer(self):
		self.assertEqual(ac.kundennummer({"quotation_to": "Customer", "party_name": "K-0001", "customer_name": "Feucht"}), "K-0001")
		self.assertEqual(ac.kundennummer({"quotation_to": "Customer", "party_name": "Feucht", "customer_name": "Feucht"}), "")
		self.assertEqual(ac.kundennummer({"quotation_to": "Lead", "party_name": "CRM-LEAD-1", "customer_name": "Feucht"}), "")

	def test_titel(self):
		self.assertEqual(ac.titel_und_bauvorhaben("Kellerabdichtung", "Weg 1, 47877 Willich"), ("Kellerabdichtung", "Weg 1, 47877 Willich"))
		self.assertEqual(ac.titel_und_bauvorhaben(None, "Weg 1, 47877 Willich"), ("Angebot – Weg 1, 47877 Willich", ""))
		self.assertEqual(ac.titel_und_bauvorhaben("  ", ""), ("Angebot", ""))
		self.assertEqual(
			ac.titel_und_bauvorhaben("Innenabdichtung · Weg 1, 47877 Willich", "Weg 1, 47877 Willich"),
			("Innenabdichtung · Weg 1, 47877 Willich", ""),
		)

	def test_objekt_adresse(self):
		self.assertEqual(ac.objekt_adresse({"strasse": "Weg 1", "plz": "47877", "ort": "Willich"}), "Weg 1, 47877 Willich")
		self.assertEqual(ac.objekt_adresse({"strasse": None, "plz": None, "ort": "Willich"}), "Willich")
		self.assertEqual(ac.objekt_adresse(None), "")

	def test_text_als_html_maskiert(self):
		self.assertEqual(ac.text_als_html("a < b\n<script>x</script>"), "a &lt; b<br>&lt;script&gt;x&lt;/script&gt;")
		self.assertEqual(ac.text_als_html(None), "")

	def test_langtext(self):
		self.assertEqual(ac.langtext({"item_name": "A", "description": "A"}), "")
		self.assertEqual(ac.langtext({"item_name": "A", "description": "<p>A</p>"}), "")
		self.assertEqual(ac.langtext({"item_name": "A", "description": None}), "")
		self.assertEqual(ac.langtext({"item_name": "A", "description": "<b>x</b>"}, lambda h: "OK"), "OK")


class TestHtmlSicher(unittest.TestCase):
	def setUp(self):
		try:
			import nh3  # noqa: F401
		except ImportError:
			self.skipTest("nh3 fehlt (läuft in der Bench-CI)")

	def test_formatierung_bleibt(self):
		self.assertEqual(ac.html_sicher("<p>a <b>b</b></p><ul><li>c</li></ul>"), "<p>a <b>b</b></p><ul><li>c</li></ul>")
		self.assertEqual(ac.html_sicher('<div class="ql-editor"><p>x</p></div>'), '<div class="ql-editor"><p>x</p></div>')

	def test_gefaehrliches_entfernt(self):
		for eingabe in (
			"<img src=x onerror=alert(1)>",
			"<p onclick='alert(1)'>x</p><script>alert(1)</script>",
			'<a href="javascript:alert(1)">x</a>',
			'<span style="background:url(javascript:alert(1))">x</span>',
			"Text ohne führendes Tag <img src=x onerror=alert(1)> und <script>alert(1)</script>",
		):
			ergebnis = ac.html_sicher(eingabe)
			for verboten in ("<img", "onerror", "onclick", "<script", "javascript:", "style=", "<a "):
				self.assertNotIn(verboten, ergebnis, eingabe)

	def test_json_maskiert(self):
		self.assertEqual(ac.html_sicher('{"a":"<script>"}'), '{&quot;a&quot;:&quot;&lt;script&gt;&quot;}')

	def test_kleiner_zeichen_maskiert(self):
		self.assertEqual(ac.html_sicher("a < b"), "a &lt; b")
		self.assertEqual(ac.html_sicher(None), "")


class TestHtmlSicherOhneNh3(unittest.TestCase):
	def test_ohne_nh3_alles_maskiert(self):
		import builtins
		from unittest.mock import patch

		original = builtins.__import__

		def ohne_nh3(name, *args, **kwargs):
			if name == "nh3":
				raise ImportError(name)
			return original(name, *args, **kwargs)

		with patch.object(builtins, "__import__", ohne_nh3):
			self.assertEqual(ac.html_sicher("<img src=x>"), "&lt;img src=x&gt;")

	def test_html_zu_zeilen(self):
		self.assertEqual(ac.html_zu_zeilen("Weg 1<br>\n47877 Willich<br/>"), "Weg 1, 47877 Willich")
		self.assertEqual(ac.html_zu_zeilen("M&uuml;ller &amp; S&ouml;hne<br>"), "Müller & Söhne")
		self.assertEqual(ac.html_zu_zeilen(None), "")


if __name__ == "__main__":
	unittest.main()
