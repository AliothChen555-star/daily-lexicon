import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))


class VoiceIntegrity(unittest.TestCase):
    def test_modified_cache_or_download_is_rejected(self):
        from audio_assets import verify_voice
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            files=[{'name':'test.onnx','sha256':hashlib.sha256(b'original').hexdigest()}]
            (directory/'test.onnx').write_bytes(b'other revision')
            with self.assertRaises(ValueError):
                verify_voice(directory,files)
            (directory/'test.onnx').write_bytes(b'original')
            verify_voice(directory,files)
