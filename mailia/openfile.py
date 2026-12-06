"""« Ouvrir avec Velora » : un PDF ouvert depuis le Finder ou l'Explorateur est confié au module qui sait l'éditer (le même chemin qu'une pièce jointe reçue).

Trois arrivées possibles : un lancement avec le chemin en argument (Windows : « Ouvrir avec » ; Mac : lancement à froid), l'événement « ouvrir un document » de macOS
(reçu par la fenêtre native, qui le fait suivre ici), ou une deuxième copie de Velora qui transmet le chemin à la première (voir instance.py). Seuls des fichiers PDF
existants, de taille raisonnable, sont acceptés. Sans module pour les éditer, ils s'ouvrent dans l'application PDF du système."""
import logging
import os
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("mailia")
MAX_BYTES = 25 * 1024 * 1024
PENDING: list[str] = []  # chemins reçus avant qu'une fenêtre existe : repris à l'ouverture de la première


def pdf_paths(argv: list[str]) -> list[str]:
    """Les chemins de PDF existants parmi les arguments de lancement (les options « --… » et le programme lui-même sont ignorés)."""
    out = []
    for a in argv[1:]:
        if a.startswith("-"):
            continue
        p = Path(a)
        if p.suffix.lower() == ".pdf" and p.is_file():
            out.append(str(p.resolve()))
    return out


def send(paths: list[str]) -> bool:
    """Transmet les chemins à la copie de Velora qui tourne (appelé par une deuxième copie, ou par la fenêtre native de macOS)."""
    from mailia import instance
    ok = False
    for p in paths:
        if instance._ask("open " + p, timeout=5) is not None:
            ok = True
    return ok


def _fallback(path: str) -> None:
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-a", "Preview", path])
        elif sys.platform == "win32":
            os.startfile(path)  # noqa: S606 — l'application PDF par défaut de Windows
    except Exception:  # noqa: BLE001
        log.info("PDF reçu : ouverture par le système impossible", exc_info=True)


def read_pdf(path: str) -> tuple[str, bytes] | None:
    """(nom, contenu) si c'est bien un PDF existant et pas trop gros ; None sinon."""
    p = Path(path)
    try:
        if p.suffix.lower() != ".pdf" or not p.is_file() or p.stat().st_size > MAX_BYTES:
            return None
        data = p.read_bytes()
    except OSError:
        return None
    return (p.name, data) if data[:5] == b"%PDF-" else None


def open_in_module(path: str):
    """Confie le PDF au module (id de vue rendu par le module) ; None si aucun module ne l'a pris. S'exécute hors de l'interface."""
    from mailia import modules
    got = read_pdf(path)
    if not got:
        log.info("PDF reçu : fichier refusé (introuvable, trop gros ou pas un PDF)")
        return None
    name, data = got
    for it in modules.attachment_actions(name):
        info = {"name": name, "size": len(data), "type": "application/pdf", "message_id": "", "account": "", "subject": "", "sender": ""}
        try:
            vid = it["fn"](info, data)
        except Exception:  # noqa: BLE001
            log.exception("module %s : échec à l'ouverture d'un PDF", it["module"])
            continue
        if vid and vid in modules.views:
            return vid
    return None


async def show(path: str) -> bool:
    """Ouvre le PDF dans la fenêtre Velora ouverte (True), sinon le garde pour la prochaine fenêtre (False)."""
    from nicegui import Client, run

    from mailia import modules
    box = next(iter(modules.client_boxes.values()), None) if modules.client_boxes else None
    cid = next(iter(modules.client_boxes.keys()), None) if modules.client_boxes else None
    client = Client.instances.get(cid) if cid else None
    if box is None or client is None:
        log.info("PDF reçu : aucune fenêtre ouverte, gardé pour la prochaine")
        PENDING.append(path)
        return False
    vid = await run.io_bound(open_in_module, path)
    if not vid:
        log.info("PDF reçu : aucun module ne l'a pris, ouvert par le système")
        _fallback(path)
        return True
    with client:
        if getattr(box, "view", None) == vid:
            box.view = ""  # la page du module est déjà ouverte : « go » ne la recharge pas, et l'éditeur ne verrait pas le nouveau PDF
        await box.go(vid, "")
    log.info("PDF reçu : ouvert dans le module (%s)", vid)
    return True


def drain(box) -> None:
    """Une fenêtre vient de s'ouvrir : elle reprend les PDF arrivés avant elle."""
    from nicegui import background_tasks
    while PENDING:
        background_tasks.create(show(PENDING.pop(0)))


def on_open_request(path: str) -> None:
    """Appelé depuis le fil du verrou d'instance quand une autre copie (ou la fenêtre macOS) transmet un chemin."""
    from nicegui import background_tasks, core
    try:
        core.loop.call_soon_threadsafe(lambda: background_tasks.create(show(path)))
    except Exception:  # noqa: BLE001
        log.info("PDF reçu : boucle de l'interface indisponible", exc_info=True)
        PENDING.append(path)
