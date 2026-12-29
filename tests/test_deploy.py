"""Deploy-readiness checks for Streamlit Community Cloud."""
import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app" / "streamlit_app.py"
TABLES = json.loads((ROOT / "data" / "tax_tables.json").read_text(encoding="utf-8"))


def _clean_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith("SACH_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


# ------------------------------------------------------------ dependency files
def test_requirements_pin_streamlit_and_stay_light():
    lines = [l.strip() for l in (ROOT / "requirements.txt").read_text().splitlines()
             if l.strip() and not l.strip().startswith("#")]
    assert "streamlit==1.69.0" in lines
    assert any(re.match(r"pillow\s*[>=<]", l, re.I) for l in lines)
    heavy = ("torch", "whisper", "tensorflow", "transformers", "cuda", "nvidia", "jax", "scipy",
             "opencv", "librosa", "pytest")
    for l in lines:
        assert not any(h in l.lower() for h in heavy), f"heavy/dev package in runtime deps: {l}"
    assert len(lines) <= 3


def test_single_dependency_file_and_none_beside_entrypoint():
    names = {"requirements.txt", "pyproject.toml", "Pipfile", "environment.yml", "environment.yaml",
             "uv.lock", "packages.txt"}
    found = [p.relative_to(ROOT) for p in ROOT.rglob("*")
             if p.name in names and ".venv" not in p.parts]
    assert found == [Path("requirements.txt")], found
    assert (ROOT / "requirements-dev.txt").exists()      # dev-only; Cloud ignores this name


def test_streamlit_config_present_and_telemetry_off():
    cfg = (ROOT / ".streamlit" / "config.toml").read_text()
    assert "gatherUsageStats = false" in cfg and "#F6F3EC" in cfg


# ------------------------------------------------------------ secrets / git hygiene
def test_gitignore_covers_secrets_envs_and_temp():
    gi = (ROOT / ".gitignore").read_text().splitlines()
    for entry in (".venv/", "__pycache__/", ".env", ".streamlit/secrets.toml", "*.pyc", "*.log",
                  ".ipynb_checkpoints/", "tmp/"):
        assert entry in gi, entry
    assert any("sach-ya-jhooth-" in l and l.endswith(".png") for l in gi)   # downloaded cards
    assert not any(l.strip() in ("*.png", "assets/") for l in gi)           # samples + fonts stay tracked


def test_no_real_secrets_file_shipped():
    assert not (ROOT / ".streamlit" / "secrets.toml").exists()
    assert not (ROOT / ".env").exists()


def test_secrets_example_documents_both_optional_keys():
    tomllib = pytest.importorskip("tomllib")           # Python 3.11+
    text = (ROOT / ".streamlit" / "secrets.toml.example").read_text(encoding="utf-8")
    data = tomllib.loads(text)
    assert set(data) == {"SACH_BRAND_TAG", "SACH_APP_URL"}
    assert "OPTIONAL" in text and "missing" in text.lower()


# ------------------------------------------------- paths do not depend on the cwd
def test_everything_loads_from_a_different_working_directory(tmp_path):
    code = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {str(ROOT)!r})
        from src import calculators as c, verifier as v, card_renderer as cr
        assert c.load_tables()["meta"]["tax_year"] == 2027
        st = cr.font_status()
        assert all(i["source"] == "bundled" for i in st.values()), st
        card = v.verify_property(8_000_000, 10_000_000, "seller", False)
        for fmt, size in (("square", (1080, 1080)), ("story", (1080, 1920))):
            img, _ = cr.build_card(card, "both", fmt)
            assert img.size == size
        print("OK")
    """)
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=_clean_env(),
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "OK" in r.stdout, r.stderr


def test_app_runs_from_another_cwd_with_no_optional_settings(tmp_path):
    code = textwrap.dedent(f"""
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file({str(APP)!r}, default_timeout=60).run()
        assert not at.exception, at.exception
        at.button(key="btn_property").click().run()
        at.number_input(key="prop_declared").set_value(10_000_000)
        at.number_input(key="prop_valuation").set_value(10_000_000)
        at.button(key="prop_submit").click().run()
        assert not at.exception, at.exception
        cap = [c.value for c in at.get("code")][0]
        assert "http" not in cap and "None" not in cap, cap
        print("OK")
    """)
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=_clean_env(),
                       capture_output=True, text=True, timeout=180)
    assert r.returncode == 0 and "OK" in r.stdout, r.stdout + r.stderr


def _run_prop(at):
    at.button(key="btn_property").click().run()
    at.number_input(key="prop_declared").set_value(10_000_000)
    at.number_input(key="prop_valuation").set_value(10_000_000)
    at.button(key="prop_submit").click().run()
    return [c.value for c in at.get("code")][0]


def test_app_url_read_from_streamlit_secrets(monkeypatch):
    from streamlit.testing.v1 import AppTest
    for k in ("SACH_APP_URL", "SACH_BRAND_TAG"):
        monkeypatch.delenv(k, raising=False)
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.secrets["SACH_APP_URL"] = "https://example-app.streamlit.app"
    at.secrets["SACH_BRAND_TAG"] = "@tester"
    at.run()
    assert not at.exception
    assert "https://example-app.streamlit.app" in _run_prop(at)


def test_app_url_read_from_environment(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("SACH_APP_URL", "https://env-app.streamlit.app")
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert "https://env-app.streamlit.app" in _run_prop(at)


# ------------------------------------------------------------ privacy by construction
def test_no_persistence_or_network_code_in_runtime_sources():
    banned = ("sqlite3", "pickle", "shelve", "requests", "urllib", "http.client", "socket",
              "boto3", "firebase", "gspread", "write_text(", "write_bytes(")
    for path in list((ROOT / "app").glob("*.py")) + list((ROOT / "src").glob("*.py")):
        src = path.read_text(encoding="utf-8")
        for b in banned:
            assert b not in src, f"{path.name} uses {b}"
        assert not re.search(r"open\([^)]*['\"][wa]b?['\"]", src), f"{path.name} opens a file for writing"


def test_app_builds_pngs_in_memory_only():
    src = APP.read_text(encoding="utf-8")
    assert "render_verdict_card_bytes" in src
    assert "render_verdict_card(" not in src and "render_card(" not in src
    for field in ("cnic", "ntn", "otp", "password"):
        assert not re.search(rf"number_input\([^)]*{field}", src, re.I)


# --------------------------------------------- spot-check doc matches the JSON exactly
def test_fbr_spotcheck_lists_every_current_value():
    md = (ROOT / "FBR_SPOTCHECK.md").read_text(encoding="utf-8")
    for i, s in enumerate(TABLES["salaried"]["slabs"]):
        row = next(l for l in md.splitlines() if f"`salaried.slabs[{i}]`" in l)
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        assert cells[1] == f"{s['lower']:,}"
        assert cells[2] == ("none (`null`)" if s["upper"] is None else f"{s['upper']:,}")
        assert cells[3] == f"{s['fixed']:,}"
        assert cells[4] == s["rate"]
    p = TABLES["property"]
    for key in ("filer_rate", "non_filer_rate"):
        assert f'"{p["236C_seller"][key]}"' in md
    assert f'"{p["236K_buyer"]["filer_rate"]}"' in md
    for b in p["236K_buyer"]["non_filer_bands"]:
        assert f'"{b["rate"]}"' in md
    for item in p["not_modelled_unverified"]:
        assert item in md
    for k in ("tax_year", "effective_from", "effective_to"):
        assert str(TABLES["meta"][k]) in md
    for url in TABLES["meta"]["primary_sources_verified"] + [p["overseas_filer_rate"]["source_url"]]:
        assert url in md
    assert "5.5%" in md and "2.5%" in md and "Predates Finance Act 2026" in md
    for word in ("PHANDA", "ADHA SACH", "Tankhwah", "Jaidad", "Mehngai", "RED_FLAG_MONTHLY_PCT",
                 "SPI_CPI_HALF_TRUE_PP", "TRAP", "HALF-TRUE"):
        assert word in md


def test_spotcheck_policy_values_match_code():
    from src import verifier as v
    md = (ROOT / "FBR_SPOTCHECK.md").read_text(encoding="utf-8")
    for name, val in (("RED_FLAG_MONTHLY_PCT", v.RED_FLAG_MONTHLY_PCT),
                      ("SPI_CPI_HALF_TRUE_PP", v.SPI_CPI_HALF_TRUE_PP),
                      ("CLAIM_MATCH_TOL_PP", v.CLAIM_MATCH_TOL_PP),
                      ("OLD_SURCHARGE_RATE", v.OLD_SURCHARGE_RATE),
                      ("OLD_SURCHARGE_THRESHOLD", v.OLD_SURCHARGE_THRESHOLD)):
        row = next(l for l in md.splitlines() if f"`{name}`" in l)
        assert f"`{val}`" in row, (name, val, row)
