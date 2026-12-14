"""orjson n'est pas livré : même si un dossier « orjson » vide (sans rien dedans) existe, Velora doit démarrer, NiceGUI retombant sur le module json standard."""
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_nicegui_demarre_avec_un_orjson_vide():
    code = textwrap.dedent(
        """
        import sys, types
        sys.path.insert(0, %r)
        sys.modules['orjson'] = types.ModuleType('orjson')   # « import orjson » réussit mais ne contient rien (dossier vide laissé par la désinstallation)
        from mailia import nicegui_tweaks               # doit déclarer orjson absent avant d'importer NiceGUI
        import nicegui.json as j
        assert j.dumps({'a': 1}) == '{"a":1}' or j.dumps({'a': 1}).replace(' ', '') == '{"a":1}', j.dumps({'a': 1})
        print('ok')
        """
    )
    r = subprocess.run([sys.executable, '-c', code % str(ROOT)], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and 'ok' in r.stdout, r.stderr[-800:]
