import unittest
from pathlib import Path

from app.parser import CfdiParseError, parse_cfdi


FIXTURE = Path(__file__).resolve().parent.parent / "data" / "examples" / "cfdi_aerolinea_ejemplo.xml"


class CfdiParserTest(unittest.TestCase):
    def test_parse_cfdi_with_airline_addenda(self):
        document = parse_cfdi(FIXTURE.read_bytes(), "fixture.xml")

        self.assertEqual(document["emisor_rfc"], "AME880912I89")
        self.assertEqual(document["receptor_nombre"], "MCI CAPACITACIONES")
        self.assertEqual(document["uuid"], "890F036A-CE9B-596F-A073-B4C48E3B01E6")
        self.assertEqual(document["iva"], "2597.66")
        self.assertEqual(document["total"], "20149.00")
        self.assertEqual(document["pasajero"], "PARRA HERNANDEZ/CINTHYA MARIS")
        self.assertEqual(document["pnr"], "WQIQXA")
        self.assertEqual(document["aerolinea"]["ruta"], "MEX-VER-MEX")
        self.assertEqual(len(document["conceptos"]), 3)

    def test_rejects_malformed_xml(self):
        with self.assertRaises(CfdiParseError):
            parse_cfdi(b"<xml>", "bad.xml")

    def test_rejects_doctype(self):
        with self.assertRaises(CfdiParseError):
            parse_cfdi(b'<!DOCTYPE foo><cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" />')


if __name__ == "__main__":
    unittest.main()

