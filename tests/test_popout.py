"""Fenêtres détachées : jetons, position retenue (et ignorée si l'écran a disparu), commande de lancement, refus sans serveur."""
import json
import sys

from mailia import config, popout


def test_jetons():
    t = popout.register(lambda host: None, "Titre")
    assert popout.get(t)["title"] == "Titre" and len(t) >= 20
    popout.drop(t)
    assert popout.get(t) is None
    for i in range(popout.MAX_WINDOWS + 5):
        popout.register(lambda host: None, str(i))
    assert len(popout._windows) <= popout.MAX_WINDOWS


def test_position_retenue(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    screens = [(0, 0, 1920, 1080), (1920, 0, 1920, 1080)]
    assert popout.load_geometry("m:fiche", screens) == {}
    popout.save_geometry("m:fiche", 2100, 80, 1280, 860)
    assert popout.load_geometry("m:fiche", screens) == {"x": 2100, "y": 80, "width": 1280, "height": 860}
    assert popout.load_geometry("m:fiche", [(0, 0, 1920, 1080)]) == {}, "le second écran est débranché : position oubliée"
    popout.save_geometry("autre", 10, 10, 100, 100)  # taille absurde : ignorée
    assert popout.load_geometry("autre", screens) == {}
    assert set(json.loads((tmp_path / "windows.json").read_text())) == {"m:fiche", "autre"}
    (tmp_path / "windows.json").write_text("pas du json")
    assert popout.load_geometry("m:fiche", screens) == {}


def test_commande_et_refus(monkeypatch):
    cmd = popout._command("http://127.0.0.1:1/x", "Titre", "m:fiche", (1280, 860))
    assert cmd[0] == sys.executable and "--velora-window" in cmd and cmd[cmd.index("--velora-window") + 1] == "http://127.0.0.1:1/x" and cmd[-3:-1] == ["1280", "860"]
    monkeypatch.setattr(popout, "base_url", lambda: "")
    assert popout.open_window(lambda h: None, "T") is False, "adresse du serveur inconnue : pas de fenêtre"
    monkeypatch.setattr(popout, "base_url", lambda: "http://127.0.0.1:1")
    monkeypatch.setattr(popout, "ENABLED", False)
    assert popout.open_window(lambda h: None, "T") is False, "mode serveur : pas de fenêtre"
