import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from anime_tagger import gpu_setup
from anime_tagger import review_web as web


class GpuSetupTests(unittest.TestCase):
    def test_status_reports_hardware_drivers_and_urls(self):
        with patch.object(gpu_setup, "detect_gpus", return_value=[
            {"name": "AMD Radeon RX 7900 XTX", "vendor": "amd", "driver": "26.10"}]), \
             patch.object(gpu_setup, "detect_driver_deps", return_value={
                 "nvidia": {"ready": False, "detail": ""},
                 "amd": {"ready": True, "detail": "amdhip64_7.dll"}}), \
             patch.object(gpu_setup, "probe_torch", return_value={
                 "present": False, "ok": False, "version": "", "hip": None,
                 "cuda": None, "available": False, "device": ""}):
            st = gpu_setup.status("zh")
        self.assertEqual(st["vendors"], ["amd"])
        self.assertTrue(st["drivers"]["amd"]["ready"])
        self.assertFalse(st["drivers"]["nvidia"]["ready"])
        self.assertFalse(st["gpu_ready"])
        self.assertTrue(st["messages"])
        self.assertIn("amd_hip_sdk", st["urls"])
        self.assertIn("pytorch_cuda_index", st["urls"])

    def test_probe_torch_missing_interpreter(self):
        res = gpu_setup.probe_torch(Path(tempfile.gettempdir()) / "nonexistent-python-xyz.exe")
        self.assertFalse(res["present"])
        self.assertFalse(res["ok"])

    def test_gpu_mode_persistence_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(web, "BASE_DIR", Path(tmp)):
                self.assertEqual(web.load_gpu_mode(), "auto")
                self.assertEqual(web.save_gpu_mode("cpu"), "cpu")
                self.assertEqual(web.load_gpu_mode(), "cpu")
                self.assertEqual(web.save_gpu_mode("gpu"), "gpu")
                self.assertEqual(web.load_gpu_mode(), "gpu")
                with self.assertRaises(ValueError):
                    web.save_gpu_mode("invalid")
                self.assertEqual(web.load_gpu_mode(), "gpu")


if __name__ == "__main__":
    unittest.main()
