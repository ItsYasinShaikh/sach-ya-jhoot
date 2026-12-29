"""Quick end-to-end smoke test. Run from the repo root:  python scripts/smoke_test.py
1) bundled fonts found  2) sample PNG renders  3) Streamlit app runs headless  4) pytest passes
Exit code 0 = all good. Writes only to a temp folder."""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from src import verifier  # noqa: E402
from src.card_renderer import font_status, render_card  # noqa: E402


def main() -> int:
    fs = font_status()
    print("fonts:", {k: v["source"] for k, v in fs.items()})
    if any(v["source"] != "bundled" for v in fs.values()):
        print("WARN: not using bundled fonts. Run: bash scripts/vendor_fonts.sh")

    with tempfile.TemporaryDirectory() as tmp:
        card = verifier.verify_property(8_000_000, 10_000_000, "seller", False)
        png = render_card(card, Path(tmp) / "smoke.png")
        with Image.open(png) as im:
            assert im.size == (1080, 1080), im.size
        print("PNG render OK (1080x1080)")

    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "app" / "streamlit_app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    print("Streamlit headless run OK, buttons:", [b.key for b in at.button])

    rc = subprocess.call([sys.executable, "-m", "pytest", "-q"], cwd=ROOT)
    print("pytest exit code:", rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
