import tempfile,unittest
from pathlib import Path
from check_encoding import check
class Gate(unittest.TestCase):
    def test_valid_chinese_and_binary(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as name:
            root=Path(name);(root/'README.md').write_text('中文说明',encoding='utf8');(root/'sample.png').write_bytes(b'\xff\x00\xef\xbf\xbd');check(root)
    def test_replacement_blocked(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as name:
            root=Path(name);(root/'README.md').write_bytes(b'bad\xef\xbf\xbd')
            with self.assertRaises(ValueError):check(root)
    def test_invalid_utf8_blocked(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as name:
            root=Path(name);(root/'prices.csv').write_bytes(b'\xff')
            with self.assertRaises(ValueError):check(root)
if __name__=='__main__':unittest.main()
