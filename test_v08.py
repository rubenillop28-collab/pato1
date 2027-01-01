import io
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch
from verificar_version import ARCHIVOS, problemas, verificar_archivos, ejecutar_pruebas
from seguridad import Seguridad

class Integridad(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        for nombre in ARCHIVOS:
            (self.base / nombre).write_text("# archivo de prueba\n", encoding="utf-8")

    def test_completo(self):
        self.assertEqual(problemas(self.base), [])

    def test_seguridad_ausente(self):
        (self.base / "seguridad.py").unlink()
        with self.assertRaisesRegex(SystemExit, "Falta seguridad.py"):
            verificar_archivos(self.base)

    def test_prueba_ausente(self):
        (self.base / "test_monitor.py").unlink()
        self.assertIn("Falta test_monitor.py", problemas(self.base))

    def test_archivo_vacio(self):
        (self.base / "nucleo.py").write_text("")
        self.assertIn("Archivo vacío: nucleo.py", problemas(self.base))

    def test_sintaxis(self):
        (self.base / "app.py").write_text("def roto(")
        self.assertTrue(any(x.startswith("app.py:") for x in problemas(self.base)))

    def test_descubrimiento_insuficiente(self):
        with patch("verificar_version.unittest.TestLoader") as loader:
            loader.return_value.discover.return_value.countTestCases.return_value = 25
            with redirect_stderr(io.StringIO()):
                self.assertEqual(ejecutar_pruebas(self.base), 1)

class Movimiento(unittest.TestCase):
    def setUp(self):
        self.t = 10.
        self.ordenes = []
        self.s = Seguridad(lambda x: self.ordenes.append(x) or True, lambda: self.t)
        self.s.actualizar_vision(self.t, False)

    def test_cancel_durante_movimiento(self):
        cancel = threading.Event()
        self.assertTrue(self.s.orden("F", cancel))
        cancel.set()
        self.s.tick()
        self.assertEqual(self.ordenes, ["F", "S"])
        self.assertFalse(self.s.moviendo)

    def test_obstaculo_parada_sin_esperar_tick(self):
        self.assertTrue(self.s.orden("F"))
        self.s.actualizar_vision(self.t, True)
        self.assertEqual(self.ordenes, ["F", "S"])

    def test_vision_futura_o_no_finita(self):
        for t in (self.t+1, float("nan"), float("inf")):
            self.s.actualizar_vision(t, False)
            self.assertFalse(self.s.orden("F"))

if __name__ == "__main__":
    unittest.main()
