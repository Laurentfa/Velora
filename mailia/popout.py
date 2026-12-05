"""Fenêtres détachées : un module peut ouvrir un contenu dans une vraie fenêtre de plus (déplaçable sur un autre écran), à côté de la fenêtre principale de Velora.

Fonctionnement : le module donne une fonction qui dessine le contenu (`build`). Velora la range sous un jeton secret (valable tant que Velora tourne), puis lance un petit processus
« fenêtre » (`--velora-window`, même programme que Velora) qui affiche la page `/_velora/window/<jeton>` du serveur local. La page est servie par `main.py` ; la fenêtre ne contient
que cette page. La position et la taille sont retenues par nom (`key`) d'une ouverture à l'autre, sauf si l'écran où elle était n'existe plus."""
import json
import logging
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("mailia.popout")
PREFIX = "/_velora/window/"
_windows: dict = {}  # jeton -> {"build", "title", "at"}
_lock = threading.Lock()
MAX_WINDOWS = 40  # au-delà, les plus anciens jetons sont oubliés (leur fenêtre, si elle est encore ouverte, ne se rechargera plus)
DEFAULT_SIZE = (1100, 820)
ENABLED = True  # main.py l'éteint en mode serveur (pas de fenêtre native)


def register(build, title: str) -> str:
    """Range une fonction de dessin ; rend le jeton de sa page."""
    token = secrets.token_urlsafe(18)
    with _lock:
        _windows[token] = {"build": build, "title": title, "at": time.time()}
        while len(_windows) > MAX_WINDOWS:
            _windows.pop(min(_windows, key=lambda t: _windows[t]["at"]), None)
    return token


def get(token: str) -> dict | None:
    with _lock:
        return _windows.get(token)


def drop(token: str) -> None:
    with _lock:
        _windows.pop(token, None)


def base_url() -> str:
    """L'adresse du serveur local de Velora (la fenêtre principale s'y connecte aussi). Vide si elle est inconnue."""
    from nicegui import app
    try:
        for u in sorted(app.urls):
            if "127.0.0.1" in u or "localhost" in u:
                return u.rstrip("/")
        return next(iter(sorted(app.urls)), "").rstrip("/")
    except Exception:  # noqa: BLE001
        return ""


def _command(url: str, title: str, key: str, size: tuple) -> list[str]:
    exe = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve().parent.parent / "main.py")]
    return [*exe, "--velora-window", url, title, key or "fenetre", str(int(size[0])), str(int(size[1])), str(os.getpid())]


def open_window(build, title: str, key: str = "", size: tuple = DEFAULT_SIZE) -> bool:
    """Ouvre la fenêtre. Rend False si elle n'a pas pu être lancée (adresse du serveur inconnue, programme introuvable)."""
    base = base_url() if ENABLED else ""
    if not base:
        log.warning("fenêtre détachée : adresse du serveur local inconnue")
        return False
    token = register(build, title)
    try:
        subprocess.Popen(_command(base + PREFIX + token, title, key, size), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         **({"creationflags": 0x08000000} if sys.platform.startswith("win") else {"start_new_session": True}))
        return True
    except OSError:
        log.warning("fenêtre détachée : lancement impossible", exc_info=True)
        drop(token)
        return False


# ---------- côté fenêtre (processus lancé par open_window) ----------

def _geometry_file() -> Path:
    from mailia import config
    return config.DATA_DIR / "windows.json"


def load_geometry(key: str, screens: list[tuple]) -> dict:
    """La position et la taille retenues pour cette fenêtre ; {} si rien n'est retenu ou si le coin haut-gauche n'est sur aucun écran (écran débranché).
    screens : [(x, y, largeur, hauteur)]."""
    try:
        g = json.loads(_geometry_file().read_text(encoding="utf-8")).get(key) or {}
        x, y, w, h = int(g["x"]), int(g["y"]), int(g["width"]), int(g["height"])
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if w < 300 or h < 200:
        return {}
    if screens and not any(sx - 40 <= x <= sx + sw - 120 and sy - 40 <= y <= sy + sh - 80 for sx, sy, sw, sh in screens):
        return {}
    return {"x": x, "y": y, "width": w, "height": h}


def save_geometry(key: str, x, y, width, height) -> None:
    try:
        f = _geometry_file()
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            data = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            data = {}
        data[key] = {"x": int(x), "y": int(y), "width": int(width), "height": int(height)}
        f.write_text(json.dumps(data), encoding="utf-8")
    except (OSError, ValueError, TypeError):
        pass


def window_main(argv: list) -> None:
    """Point d'entrée de `--velora-window <url> <titre> <clé> <largeur> <hauteur> <pid>` : une fenêtre qui affiche la page, et se ferme si Velora disparaît."""
    i = argv.index("--velora-window")
    url, title, key = argv[i + 1], argv[i + 2], argv[i + 3]
    width, height, parent = int(argv[i + 4]), int(argv[i + 5]), int(argv[i + 6])
    import webview

    def watch() -> None:
        while True:
            time.sleep(1.5)
            try:
                if os.getppid() != parent and sys.platform != "win32":
                    os._exit(0)
                if sys.platform == "win32":
                    os.kill(parent, 0)
            except OSError:
                os._exit(0)

    threading.Thread(target=watch, daemon=True).start()
    try:
        screens = [(s.x, s.y, s.width, s.height) for s in webview.screens]
    except Exception:  # noqa: BLE001
        screens = []
    geo = load_geometry(key, screens)
    win = webview.create_window(title, url, width=geo.get("width", width), height=geo.get("height", height), x=geo.get("x"), y=geo.get("y"), min_size=(600, 400))

    def remember(*_a) -> None:
        try:
            save_geometry(key, win.x, win.y, win.width, win.height)
        except Exception:  # noqa: BLE001
            pass

    win.events.closing += remember
    webview.start()
