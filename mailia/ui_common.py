"""Éléments communs de l'interface : éditeur de texte riche, catégories, vues, formats de date et de taille."""
import json
import logging
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from nicegui import ui

from mailia import config, db, i18n, icons, sync


SERVER_MODE = "--server" in sys.argv


log = logging.getLogger("mailia")


EDITOR_FONTS = {"roboto": "Roboto", "arial": "Arial", "calibri": "Calibri", "cambria": "Cambria", "georgia": "Georgia", "times": "Times New Roman",
                "verdana": "Verdana", "tahoma": "Tahoma", "trebuchet": "Trebuchet MS", "courier": "Courier New", "comic": "Comic Sans MS"}


_COLORS = [("Noir", "#000000", "⬛"), ("Rouge", "#d92d3a", "🟥"), ("Orange", "#e8710a", "🟧"), ("Vert", "#1a8f3c", "🟩"),
           ("Bleu", "#0a66e8", "🟦"), ("Violet", "#7c3aed", "🟪"), ("Gris", "#666666", "◻️")]


_HILITES = [("Jaune", "#fff3a3", "🟨"), ("Vert", "#c8f2d0", "🟩"), ("Bleu", "#cfe3ff", "🟦"), ("Rose", "#ffd6e0", "🟥"),
            ("Orange", "#ffe1c2", "🟧"), ("Aucun", "transparent", "⬜")]


_SIZES = [8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 36, 48, 72]  # en points, comme Outlook
_DEFAULT_SIZE = 11


_STYLES = [("Texte normal", "P"), ("Titre 1", "H1"), ("Titre 2", "H2"), ("Titre 3", "H3")]
_SPACINGS = [("Simple", 1), ("1,15 (par défaut)", 1.15), ("1,5", 1.5), ("Double", 2)]


_TABLE = ('<table border="1" cellpadding="6" style="border-collapse:collapse;width:100%">'
          + "<tr>" + "<td>&nbsp;</td>" * 3 + "</tr>" + "<tr>" + "<td>&nbsp;</td>" * 3 + "</tr>" + "<tr>" + "<td>&nbsp;</td>" * 3 + "</tr></table><p><br></p>")


def _ic(name: str) -> str:
    """Icône de Velora pour l'éditeur (trait fin, prend la couleur du texte)."""
    return f"svguse:/_velora/icons.svg#{name}|0 0 24 24"


# commandes de la barre (celles de Quasar comme les nôtres) -> icône de Velora
_EDITOR_ICONS = {"undo": "e_undo", "redo": "e_redo", "bold": "e_bold", "italic": "e_italic", "underline": "e_underline", "strike": "e_strike",
                 "unordered": "e_list", "ordered": "e_olist", "left": "e_left", "center": "e_center", "right": "e_right", "justify": "e_justify",
                 "link": "e_link", "quote": "e_quote", "hr": "e_hr", "outdent": "e_outdent", "indent": "e_indent", "removeFormat": "e_clear",
                 "subscript": "e_sub", "superscript": "e_sup", "chk": "e_check", "tbl": "e_table", "imgp": "e_imgplus"}


_IN_LISTS = {"strike": ("strikeThrough", "Barré"), "subscript": ("subscript", "Indice"), "superscript": ("superscript", "Exposant"),
             "quote": ("formatBlock", "Citation", "BLOCKQUOTE"), "hr": ("insertHorizontalRule", "Insérer une ligne de séparation"),
             "outdent": ("outdent", "Diminuer le retrait"), "indent": ("indent", "Augmenter le retrait"), "removeFormat": ("removeFormat", "Supprimer la mise en forme"),
             "left": ("justifyLeft", "Aligner à gauche"), "center": ("justifyCenter", "Centrer"), "right": ("justifyRight", "Aligner à droite"),
             "justify": ("justifyFull", "Justifier")}


def _editor_config(source: bool = False) -> tuple[list, dict]:
    defs: dict = {}
    for i, (name, hexv, ico) in enumerate(_COLORS):
        defs[f"col{i}"] = {"label": f"{ico}  {name}", "tip": f"{ico}  {name}", "cmd": "foreColor", "param": hexv}
    for i, (name, hexv, ico) in enumerate(_HILITES):
        defs[f"hl{i}"] = {"label": f"{ico}  {name}", "tip": f"{ico}  {name}", "cmd": "hiliteColor", "param": hexv}
    emos = ["😀", "😊", "😉", "😍", "🙂", "😅", "🙏", "👍", "👏", "🎉", "✅", "❌", "⚠️", "📎", "📞", "📅", "ⓘ", "💡", "🚀", "❤️"]
    for i, e in enumerate(emos):
        defs[f"em{i}"] = {"label": e, "tip": e, "cmd": "insertText", "param": e}
    for i, (name, tag) in enumerate(_STYLES):
        defs[f"st{i}"] = {"label": name, "tip": name, "cmd": "formatBlock", "param": tag}
    defs["chk"] = {"icon": _ic("e_check"), "tip": "Case à cocher", "cmd": "insertText", "param": "☐ "}
    defs["tbl"] = {"icon": _ic("e_table"), "tip": "Insérer un tableau…", "cmd": "insertHTML", "param": _TABLE}
    for cmd, name in _EDITOR_ICONS.items():  # boutons de la barre : seule l'icône change, la commande et l'info-bulle de Quasar restent
        if cmd not in _IN_LISTS:
            defs.setdefault(cmd, {})["icon"] = _ic(name)
    for cmd, (action, tip, *param) in _IN_LISTS.items():  # rangés dans une liste (Plus, alignement), Quasar n'ajoute pas la commande d'origine à une définition : on la donne en entier
        defs[cmd] = {"icon": _ic(_EDITOR_ICONS[cmd]), "tip": tip, "cmd": action, **({"param": param[0]} if param else {})}
    def dd(icon: str, tip: str, options: list, lst: str = "no-icons") -> dict:
        """Une liste déroulante réduite à son icône (l'info-bulle dit ce qu'elle fait)."""
        return {"icon": icon, "tip": tip, "fixedIcon": True, "fixedLabel": True, "label": "", "list": lst, "options": options}  # fixedLabel : l'option choisie ne s'affiche pas à côté de l'icône (la barre s'élargirait)

    # Une seule ligne de capsules ; les commandes rares sont derrière « Plus ».
    toolbar = [
        ["undo", "redo"],
        [dd(_ic("e_title"), "Style de paragraphe (titres)", [f"st{i}" for i in range(len(_STYLES))])],
        ["bold", "italic", "underline"],
        ["unordered", "ordered", dd(_ic("e_left"), "Alignement", ["left", "center", "right", "justify"], "only-icons")],
        ["link", "imgp", dd(_ic("e_mood"), "Insérer un emoji", [f"em{i}" for i in range(len(emos))])],
        [dd(_ic("e_font"), "Police", ["default_font", *EDITOR_FONTS]),
         dd(_ic("e_size"), "Taille du texte", [f"sz{i}" for i in range(len(_SIZES))]),
         dd(_ic("e_color"), "Couleur du texte", [f"col{i}" for i in range(len(_COLORS))]),
         dd(_ic("e_highlight"), "Surligner le texte", [f"hl{i}" for i in range(len(_HILITES))]),
         dd(_ic("e_spacing"), "Interligne", [f"ls{i}" for i in range(len(_SPACINGS))])],
        [{"icon": _ic("e_dots"), "label": "Plus", "fixedLabel": True, "fixedIcon": True, "list": "only-icons", "tip": "Plus de commandes",
          "options": ["strike", "subscript", "superscript", "quote", "hr", "chk", "tbl", "outdent", "indent", "removeFormat",
                      *(["viewsource"] if source else []), "fullscreen"]}],
    ]
    return toolbar, defs


def _definitions_js(defs: dict) -> str:
    """Définitions de la barre d'outils, en JavaScript : l'interligne et l'image appellent des fonctions de la page (voir ui_assets)."""
    extra = {}
    for i, pt in enumerate(_SIZES):
        label = f"{str(pt).replace('.', ',')}" + (" (normal)" if pt == _DEFAULT_SIZE else "")
        extra[f"sz{i}"] = {"label": label, "tip": f"{str(pt).replace('.', ',')} pt" + (" (normal)" if pt == _DEFAULT_SIZE else ""), "handler": f"@@window.mailiaSize({pt})@@"}
    extra |= {f"ls{i}": {"label": name, "tip": name, "handler": f"@@window.mailiaLine({v})@@"} for i, (name, v) in enumerate(_SPACINGS)}
    extra["imgp"] = {"icon": _ic("e_imgplus"), "tip": "Insérer une image", "handler": "@@window.mailiaPickImage()@@"}
    raw = json.dumps({**defs, **extra}, ensure_ascii=False)
    return re.sub(r'"@@(.*?)@@"', lambda m: "() => " + m.group(1).replace('\\"', '"'), raw)


def make_editor(value: str, on_change, min_height: str = "240px", source: bool = False) -> ui.editor:
    """Éditeur de texte riche (HTML) : tout ce que propose Outlook, plus des tableaux, des emojis et du surlignage.
    source : ajoute le bouton « code » qui montre et permet de modifier le HTML (signatures)."""
    toolbar, defs = _editor_config(source)
    ed = ui.editor(value=value, on_change=on_change).classes("w-full mailedit")
    ed._props.update({"toolbar": toolbar, ":definitions": _definitions_js(defs), "fonts": EDITOR_FONTS, "min-height": min_height})
    return ed


CAT = {"action": "Action", "info": "Info", "newsletter": "Newsletter", "notification": "Notification", "personnel": "Perso"}


VIEWS = {"brief": ("✦", "Brief du jour"), "inbox": ("✉", "Boîte de réception"), "todo": ("⚑", "À traiter"),
         "unread": ("●", "Non lus"), "noise": ("☰", "Newsletters & notifications"), "newsletter": ("☰", "Newsletters"), "notification": ("ⓘ", "Notifications"), "drafts": ("✎", "Brouillons"),
         "outbox": ("⏰", "En attente d'envoi"), "snoozed": ("⏳", "Reportés"), "followups": ("↩", "À relancer"), "tasks": ("☑", "Tâches"), "srules": ("▽", "Règles de tri")}


NOLIST_VIEWS = {"brief", "drafts", "outbox", "snoozed", "followups", "tasks", "srules"}  # vues sans recherche ni liste de mails


JOURS, JOURS_LONG, MOIS, MOIS_COURTS = i18n.calendar_names()  # jours et mois dans la langue de l'interface


def full_date(iso: str) -> str:
    d = datetime.fromisoformat(iso).astimezone()
    return f"{JOURS_LONG[d.weekday()]} {d.day} {MOIS[d.month - 1]} {d.year} {i18n.at()} {d:%H:%M}"


def short_date(iso: str) -> str:
    """« 2 oct., 11:34 » (avec l'année si ce n'est pas l'année en cours)."""
    d = datetime.fromisoformat(iso).astimezone()
    year = "" if d.year == datetime.now().year else f" {d.year}"
    return f"{d.day} {MOIS_COURTS[d.month - 1]}{year}, {d:%H:%M}"


def ago(iso: str) -> str:
    d = datetime.fromisoformat(iso).astimezone()
    now = datetime.now(timezone.utc).astimezone()
    mins = (now - d).total_seconds() / 60
    if mins < 1:
        return "à l'instant"
    if mins < 60:
        return f"{int(mins)} min"
    if d.date() == now.date():
        return d.strftime("%H:%M")
    if mins < 60 * 24 * 6:
        return JOURS[d.weekday()]
    return d.strftime("%d/%m")


def initials(name: str) -> str:
    parts = (name or "?").split("<")[0].split("@")[0].split()
    return ("".join(w[0] for w in parts[:2]) or "?").upper()


def human_size(n: int) -> str:
    for unit in ("o", "Ko", "Mo", "Go"):
        if n < 1024 or unit == "Go":
            return f"{n:.0f} {unit}" if unit == "o" else f"{n:.1f} {unit}"
        n /= 1024


_real_notify = ui.notify


def safe_notify(*args, **kwargs):
    """Message à l'utilisateur, même si l'élément d'où part l'action a disparu entre-temps : un clic sur l'icône « archiver » d'une ligne, par exemple,
    peut arriver après que la synchro a redessiné cette ligne ; sans cela, la confirmation (et ce qui suit : rafraîchir, passer au message suivant)
    plantait avec « The parent element this slot belongs to has been deleted »."""
    try:
        return _real_notify(*args, **kwargs)
    except RuntimeError:
        from nicegui import Client
        for client in list(Client.instances.values()):
            if client.has_socket_connection:
                with client.layout:
                    return _real_notify(*args, **kwargs)


ui.notify = safe_notify  # tous les ui.notify de l'appli passent par là


def mark_downloaded(path: Path) -> None:
    """Marque un fichier venu d'un mail comme « téléchargé » (quarantaine macOS, Zone.Identifier de Windows), comme le font les navigateurs : le système avertit
    avant d'ouvrir un programme ou un document à risque. Sans cela, une pièce jointe enregistrée par Velora s'ouvrait sans aucun avertissement."""
    try:
        if sys.platform == "darwin":
            subprocess.run(["xattr", "-w", "com.apple.quarantine", "0081;00000000;Velora;", str(path)], check=False, timeout=10)
        elif sys.platform.startswith("win"):
            with open(str(path) + ":Zone.Identifier", "w") as z:
                z.write("[ZoneTransfer]\nZoneId=3\n")
    except Exception:  # noqa: BLE001 — la marque est une protection en plus ; son absence ne doit pas empêcher d'enregistrer
        pass


def reveal(path: Path) -> None:
    """Montre le fichier dans le Finder / l'Explorateur, sans jamais l'ouvrir (une pièce jointe peut être dangereuse)."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        elif sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select," + str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
    except Exception:
        pass


def open_folder(path: Path) -> bool:
    """Ouvre un dossier dans le Finder / l'Explorateur. Rend False (et garde la raison dans le journal) si le système n'a pas pu l'ouvrir."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        elif sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        logging.getLogger("mailia").warning("Ouverture du dossier impossible : %s", path, exc_info=True)
        return False


PRINTABLE = {"pdf", "png", "jpg", "jpeg", "gif", "webp", "bmp", "heic", "heif", "txt", "csv", "tsv", "log", "md", "json", "xml",
             "docx", "xlsx", "pptx"}  # jamais de formats à macros (docm…), de scripts, de courriers (eml) ni d'archives
PRINT_DIR_PREFIX = "mailia-impression-"


def can_print(name: str) -> bool:
    return (name or "").rsplit(".", 1)[-1].lower() in PRINTABLE and "." in (name or "")


NATIVE_PRINT = {"pdf", "png", "jpg", "jpeg", "gif", "bmp", "heic", "heif", "webp"}  # ce que la boîte d'impression du système peut imprimer sans application


def native_print(path: Path, timeout: float = 4.0) -> bool:
    """macOS : demande à la fenêtre native d'ouvrir directement la boîte d'impression du système (PDF, images), sans passer par Aperçu.
    Retourne False si elle ne répond pas à temps ou échoue : on ouvre alors le fichier dans l'application du système, comme avant."""
    import json
    import time
    import uuid
    if sys.platform != "darwin" or path.suffix.lower().lstrip(".") not in NATIVE_PRINT:
        return False
    rid = uuid.uuid4().hex
    db.kv_set("print_request", json.dumps({"id": rid, "path": str(path)}))
    end = time.time() + timeout
    while time.time() < end:
        with db.conn() as c:  # lecture directe : la réponse est écrite par l'autre processus (le cache de kv_get ne la verrait pas)
            row = c.execute("SELECT v FROM kv WHERE k='print_status'").fetchone()
        if row and row["v"].startswith(rid + ":"):
            return row["v"] == rid + ":ok"
        time.sleep(0.1)
    return False


def native_html_to_pdf(html_path: Path, pdf_path: Path, timeout: float = 40.0) -> bool:
    """macOS : demande à la fenêtre native (WebKit) de transformer une page HTML locale en PDF paginé. False si ce n'est pas possible ou si elle ne répond pas à temps."""
    import json
    import time
    import uuid
    if sys.platform != "darwin":
        return False
    rid = uuid.uuid4().hex
    db.kv_set("print_request", json.dumps({"id": rid, "html": str(html_path), "path": str(pdf_path)}))
    end = time.time() + timeout
    while time.time() < end:
        with db.conn() as c:
            row = c.execute("SELECT v FROM kv WHERE k='print_status'").fetchone()
        if row and row["v"].startswith(rid + ":"):
            return row["v"] == rid + ":ok" and pdf_path.exists()
        time.sleep(0.1)
    return False


def open_to_print(name: str, data: bytes) -> Path:
    """Enregistre la pièce jointe dans un dossier temporaire. Sur Mac, un PDF ou une image ouvre directement la boîte d'impression du système (dans la
    fenêtre de Velora, sans Aperçu). Sinon (Word, Excel, Windows…) le fichier est ouvert dans l'application du système, où l'on imprime avec ⌘P / Ctrl+P. Le fichier est marqué « téléchargé » pour que Word et Excel l'ouvrent en mode protégé. Les dossiers de plus d'un jour sont supprimés."""
    import shutil
    import tempfile
    import time
    root = Path(tempfile.gettempdir())
    for old in root.glob(PRINT_DIR_PREFIX + "*"):
        try:
            if time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", os.path.basename(name)).strip(". ") or "piece-jointe"
    if not can_print(safe):
        raise ValueError("Ce type de fichier ne s'imprime pas depuis l'aperçu : téléchargez-le pour l'ouvrir.")
    path = Path(tempfile.mkdtemp(prefix=PRINT_DIR_PREFIX)) / safe
    path.write_bytes(data)
    mark_downloaded(path)
    if native_print(path):
        return path
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    elif sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", str(path)])
    return path


def print_message_file(subject: str, doc: str) -> Path:
    """Enregistre la page d'impression d'un message dans un dossier temporaire (supprimé au bout d'un jour, comme pour les pièces jointes) et rend son chemin."""
    import shutil
    import tempfile
    import time
    root = Path(tempfile.gettempdir())
    for old in root.glob(PRINT_DIR_PREFIX + "*"):
        try:
            if time.time() - old.stat().st_mtime > 86400:
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", subject or "message").strip(". ")[:80] or "message"
    path = Path(tempfile.mkdtemp(prefix=PRINT_DIR_PREFIX)) / f"{safe}.html"
    path.write_text(doc, encoding="utf-8")
    return path


_launched = {"done": False}  # la première ouverture d'une fenêtre depuis le lancement de l'appli applique la boîte par défaut


def default_account() -> str:
    """Boîte à afficher à l'ouverture de l'appli (réglage de l'utilisateur) ; vide : toutes les boîtes. Ignorée si elle a été retirée ou désactivée."""
    key = db.kv_get("default_account") or ""
    cfg = sync.ACCOUNTS.get(key)
    return key if cfg is not None and cfg.enabled else ""


def initial_view() -> tuple[str, str, str]:
    """(vue, boîte, dossier) à l'ouverture d'une fenêtre. Le brief du jour s'affiche une seule fois par jour, à la première ouverture ; ensuite
    (y compris quand la fenêtre se recharge toute seule : réveil du Mac, coupure réseau…) on retrouve la vue où l'on était."""
    today = datetime.now().strftime("%Y-%m-%d")
    default = default_account()
    if default and not _launched["done"]:  # lancement de l'appli : on repart de la boîte choisie (les autres restent à sélectionner à la main)
        db.kv_set("ui_last", json.dumps({"view": "inbox", "account": default, "folder": ""}))
        db.kv_set("ui_open", "")
    _launched["done"] = True
    if config.ai_enabled() and db.kv_get("brief_day") != today:
        db.kv_set("brief_day", today)
        return "brief", default, ""
    try:
        last = json.loads(db.kv_get("ui_last") or "{}")
    except ValueError:
        last = {}
    view = last.get("view")
    if (view not in VIEWS and view != "folder") or (view == "brief" and not config.ai_enabled()):
        return "inbox", "", ""
    account = last.get("account") or ""
    folder = last.get("folder") or ""
    if account and account not in sync.ACCOUNTS:
        account = ""
    return view, account, folder if view == "folder" else ""


def label_of(key: str) -> str:
    c = sync.ACCOUNTS.get(key)
    return c.label if c else key


def tbtn(icon: str, label: str = "", on_click=None, cls: str = ""):
    """Un bouton de capsule d'outils (icône à trait fin devant son libellé) : celui du texte de la rédaction, des pièces jointes… Le libellé reste le texte du bouton."""
    b = ui.button(label, on_click=on_click).props("flat no-caps no-wrap dense").classes(("abt " + cls).strip())
    with b:
        ui.html(icons.svg(icon, 18), sanitize=False)
    return b
