"""Icônes de la colonne de gauche : traits fins aux bouts arrondis, dans le style des icônes d'Apple Mail (boîte de réception, dossier, brouillon, avion en papier,
corbeille, archives…). Dessinées pour Velora : elles s'affichent pareil sur Mac et sur Windows et prennent la couleur du texte (currentColor)."""
from __future__ import annotations

_P = {
    "tray": ["M3.2 13.2l2.3-6.4A2 2 0 0 1 7.4 5.5h9.2a2 2 0 0 1 1.9 1.3l2.3 6.4v4.3a1.7 1.7 0 0 1-1.7 1.7H4.9a1.7 1.7 0 0 1-1.7-1.7z",
             "M3.2 13.2h4.6c.5 0 .8.2 1 .6l.5 1.1c.2.4.6.6 1 .6h3.4c.4 0 .8-.2 1-.6l.5-1.1c.2-.4.5-.6 1-.6h4.6"],
    "tray2": ["M5.5 4h13", "M3.2 12l2-5.2A1.8 1.8 0 0 1 6.9 5.7h10.2a1.8 1.8 0 0 1 1.7 1.1l2 5.2v5.3a1.7 1.7 0 0 1-1.7 1.7H4.9a1.7 1.7 0 0 1-1.7-1.7z",
              "M3.2 12h4.6c.5 0 .8.2 1 .6l.5 1.1c.2.4.6.6 1 .6h3.4c.4 0 .8-.2 1-.6l.5-1.1c.2-.4.5-.6 1-.6h4.6"],
    "folder": ["M3.4 7.6a2 2 0 0 1 2-2h3.2a2 2 0 0 1 1.5.7l1 1.1c.4.4.9.7 1.5.7h6a2 2 0 0 1 2 2v7.4a2 2 0 0 1-2 2H5.4a2 2 0 0 1-2-2z"],
    "doc": ["M7 3.5h6.4l5.1 5.1V19A1.5 1.5 0 0 1 17 20.5H7A1.5 1.5 0 0 1 5.5 19V5A1.5 1.5 0 0 1 7 3.5z", "M13.4 3.5v5.1h5.1"],
    "plane": ["M20.6 3.4L3.5 10.5l6.5 2.5 2.5 6.5z", "M10 13L20.6 3.4"],
    "junk": ["M3.6 6.2h16.8v3H3.6z", "M5.2 9.2v8.3a2 2 0 0 0 2 2h9.6a2 2 0 0 0 2-2V9.2", "M9.6 12.2l4.8 4.8", "M14.4 12.2L9.6 17"],
    "trash": ["M4.4 7h15.2", "M9.6 7V5.3a1.2 1.2 0 0 1 1.2-1.2h2.4a1.2 1.2 0 0 1 1.2 1.2V7", "M6.4 7l.8 11.3a2 2 0 0 0 2 1.9h5.6a2 2 0 0 0 2-1.9L17.6 7",
              "M10 10.5v6.2", "M14 10.5v6.2"],
    "archive": ["M3.6 4.8h16.8v4.4H3.6z", "M5.2 9.2v8.9a1.7 1.7 0 0 0 1.7 1.7h10.2a1.7 1.7 0 0 0 1.7-1.7V9.2", "M9.8 12.9h4.4"],
    "flag": ["M6 20.5V4", "M6 4.6h11.6l-2.5 3.8 2.5 3.8H6"],
    "sparkle": ["M12 3.4l2 5.4 5.4 2-5.4 2-2 5.4-2-5.4-5.4-2 5.4-2z", "M18.5 16.5v3.5", "M16.8 18.2h3.4"],
    "unread": ["M12 7.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9z"],
    "pencil": ["M4.2 19.8l.9-4.1L16.2 4.6a1.9 1.9 0 0 1 2.7 0l.5.5a1.9 1.9 0 0 1 0 2.7L8.3 18.9z", "M14.4 6.4l3.2 3.2"],
    "clock": ["M12 3.8a8.2 8.2 0 1 0 0 16.4 8.2 8.2 0 0 0 0-16.4z", "M12 7.8V12l3 1.9"],
    "tasks": ["M5.2 4.6h13.6a1.6 1.6 0 0 1 1.6 1.6v11.6a1.6 1.6 0 0 1-1.6 1.6H5.2a1.6 1.6 0 0 1-1.6-1.6V6.2a1.6 1.6 0 0 1 1.6-1.6z", "M8.4 12.2l2.6 2.6 4.7-5"],
    "hourglass": ["M7 3.8h10", "M7 20.2h10", "M8 3.8c0 4.2 4 5 4 8.2s-4 4-4 8.2", "M16 3.8c0 4.2-4 5-4 8.2s4 4 4 8.2"],
    "reply": ["M9.2 6.8L4.6 11.4l4.6 4.6", "M5 11.4h8.4a5.6 5.6 0 0 1 5.6 5.6v1.4"],
    "lines": ["M5 6.8h14", "M5 12h14", "M5 17.2h9"],
    "bell": ["M12 4a5.5 5.5 0 0 0-5.5 5.5c0 4.2-1.7 5.6-2.1 6.6h15.2c-.4-1-2.1-2.4-2.1-6.6A5.5 5.5 0 0 0 12 4z", "M10 19.2a2.2 2.2 0 0 0 4 0"],
    "people": ["M9.2 11.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z", "M3.4 19.4a5.8 5.8 0 0 1 11.6 0", "M15.6 5.2a3.2 3.2 0 0 1 0 6", "M17.4 14.2a5.8 5.8 0 0 1 3.2 5.2"],
    "rules": ["M4.2 5.4h15.6l-6 7.2v5.2l-3.6 1.8v-7z"],
    "broom": ["M19.6 4.4l-7.2 7.2", "M10.5 9.8l3.7 3.7c-1.1 2.8-3.5 4.8-7.2 5.3-.3-3.7 1.4-6.3 3.5-9z", "M9.4 14.6l1.9 1.9"],
    "reply_all": ["M7.4 7L3 11.4l4.4 4.4", "M12.4 7L8 11.4l4.4 4.4", "M8.6 11.4h5.8a5.6 5.6 0 0 1 5.6 5.6v1.4"],
    "forward": ["M14.8 6.8l4.6 4.6-4.6 4.6", "M19 11.4h-8.4a5.6 5.6 0 0 0-5.6 5.6v1.4"],
    "pin": ["M9 4h6l-.8 5.2 3 2.6v1.4H6.8v-1.4l3-2.6z", "M12 13.2V20"],
    "shield": ["M12 3.6l6.8 2.4v5.6c0 4.2-2.8 7.2-6.8 8.8-4-1.6-6.8-4.6-6.8-8.8V6z", "M9 12l2.2 2.2L15.2 10"],
    "calendar": ["M5.4 5.6h13.2a1.8 1.8 0 0 1 1.8 1.8v10.8a1.8 1.8 0 0 1-1.8 1.8H5.4a1.8 1.8 0 0 1-1.8-1.8V7.4a1.8 1.8 0 0 1 1.8-1.8z", "M3.6 10h16.8", "M8 3.6v3.2", "M16 3.6v3.2"],
    "folder_move": ["M3.4 7.6a2 2 0 0 1 2-2h3.2a2 2 0 0 1 1.5.7l1 1.1c.4.4.9.7 1.5.7h6a2 2 0 0 1 2 2v7.4a2 2 0 0 1-2 2H5.4a2 2 0 0 1-2-2z", "M9.5 13.6h5.2", "M12.6 11.4l2.2 2.2-2.2 2.2"],
    "mail_unread": ["M4.4 8.2h10.6a1.8 1.8 0 0 1 1.8 1.8v7.2a1.8 1.8 0 0 1-1.8 1.8H4.4a1.8 1.8 0 0 1-1.8-1.8V10a1.8 1.8 0 0 1 1.8-1.8z", "M2.8 10.2l6.9 4.4 6.9-4.4", "M19.4 4.4a2 2 0 1 0 0 4 2 2 0 0 0 0-4z"],
    "eye_off": ["M3.6 12s3.1-6 8.4-6c2.2 0 4 .8 5.5 1.9", "M20.4 12s-3.1 6-8.4 6c-2.2 0-4-.8-5.5-1.9", "M9.9 9.9a3 3 0 0 0 4.2 4.2", "M4 4l16 16"],
    "arrow_down": ["M12 5v13.6", "M6.6 13.2L12 18.6l5.4-5.4"],
    "mic": ["M12 3.8a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0v-5a3 3 0 0 0-3-3z", "M6.4 11.2a5.6 5.6 0 0 0 11.2 0", "M12 16.8v3.4"],
    "stop": ["M7.4 7.4h9.2v9.2H7.4z"],
    "pulse": ["M3 12.5h4l2.4-6 4.2 12 2.4-6H21"],
    "image": ["M5.4 4.8h13.2a1.8 1.8 0 0 1 1.8 1.8v10.8a1.8 1.8 0 0 1-1.8 1.8H5.4a1.8 1.8 0 0 1-1.8-1.8V6.6a1.8 1.8 0 0 1 1.8-1.8z", "M8.8 10.4a1.4 1.4 0 1 0 0-2.8 1.4 1.4 0 0 0 0 2.8z",
              "M3.8 17l4.6-4.4 3.6 3.4 3-2.6 5.2 4.4"],
    "signature": ["M3.8 17.6c2.6-5.2 4.4-9.6 6.2-9.6 1.6 0 .2 5.4 1.8 5.4 1.2 0 2-2.2 2.8-2.2 1 0 .4 2.6 1.6 2.6.8 0 1.4-.8 2-1.6", "M3.6 20.2h16.8"],
    "stamp": ["M9 4.2h6v5.2c0 1 .8 1.4 1.8 2l.6.4v1.6H6.6v-1.6l.6-.4C8.2 10.8 9 10.4 9 9.4z", "M5.6 17.6h12.8", "M7.4 20.2h9.2"],
    "wand": ["M4.4 19.6L15.6 8.4", "M13.6 6.4l4 4", "M18.8 3.6v2.4", "M17.6 4.8H20", "M20 10.4v2", "M18.8 11.6h2.4", "M9.2 3.8v2", "M8.2 4.8h2"],
    "paperclip": ["M19.4 11.2l-7.2 7.2a4.6 4.6 0 0 1-6.5-6.5l7.5-7.5a3.1 3.1 0 0 1 4.4 4.4L10 15.4a1.5 1.5 0 0 1-2.2-2.2l6.6-6.6"],
    "scan": ["M4 8V6a2 2 0 0 1 2-2h2", "M16 4h2a2 2 0 0 1 2 2v2", "M20 16v2a2 2 0 0 1-2 2h-2", "M8 20H6a2 2 0 0 1-2-2v-2", "M7.8 12h8.4"],
    "send": ["M20.6 3.4L3.5 10.5l6.5 2.5 2.5 6.5z", "M10 13L20.6 3.4"],
    # barre de mise en forme de l'éditeur de messages (préfixe « e_ »)
    "e_bold": ["M7 5h6a3.5 3.5 0 0 1 0 7H7z", "M7 12h7a3.5 3.5 0 0 1 0 7H7z"],
    "e_italic": ["M11 5h6", "M7 19h6", "M14 5l-4 14"],
    "e_underline": ["M7 5v6a5 5 0 0 0 10 0V5", "M5 20h14"],
    "e_strike": ["M5 12h14", "M16 7.5A4 3 0 0 0 12 6c-2.5 0-4 1.3-4 3 0 1.3 1.2 2 3 2.5", "M13 13c2 .5 3 1.4 3 2.7 0 1.6-1.6 2.8-4 2.8a4.5 3.2 0 0 1-4-1.8"],
    "e_list": ["M9 6h11", "M9 12h11", "M9 18h11", "M4.5 6h.01", "M4.5 12h.01", "M4.5 18h.01"],
    "e_olist": ["M11 6h9", "M11 12h9", "M11 18h9", "M4 5.5l1.2-.9V9", "M4 13.2h2l-2 2.6h2.2", "M4 18.6h2.2"],
    "e_left": ["M4 6h16", "M4 10h10", "M4 14h16", "M4 18h10"],
    "e_center": ["M4 6h16", "M7 10h10", "M4 14h16", "M7 18h10"],
    "e_right": ["M4 6h16", "M10 10h10", "M4 14h16", "M10 18h10"],
    "e_justify": ["M4 6h16", "M4 10h16", "M4 14h16", "M4 18h16"],
    "e_link": ["M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1", "M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"],
    "e_imgplus": ["M15 8h.01", "M12.5 20H7a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v5.5", "M4 15l4-4c.9-.9 2-.9 2.8 0L13 13", "M16 19h6", "M19 16v6"],
    "e_mood": ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M9 10h.01", "M15 10h.01", "M9.5 14.5a3.5 3 0 0 0 5 0"],
    "e_undo": ["M9 14L4 9l5-5", "M4 9h10.5a5.5 5.5 0 0 1 0 11H11"],
    "e_redo": ["M15 14l5-5-5-5", "M20 9H9.5a5.5 5.5 0 0 0 0 11H13"],
    "e_title": ["M5 6V5h14v1", "M12 5v14", "M9 19h6"],
    "e_font": ["M5 19l7-14 7 14", "M8 14h8"],
    "e_size": ["M3 8V5.5h10V8", "M8 5.5V18", "M6 18h4", "M13.5 13v-1.5h7V13", "M17 11.5V18", "M15.5 18h3"],
    "e_color": ["M7 16l5-11 5 11", "M9 12h6", "M5 20h14"],
    "e_highlight": ["M15 6l3 3", "M5 19l1-4L15 6l3 3-9 9z", "M4 21h6"],
    "e_spacing": ["M11 6h9", "M11 12h9", "M11 18h9", "M6 5v14", "M4 7l2-2 2 2", "M4 17l2 2 2-2"],
    "e_dots": ["M5 12h.01", "M12 12h.01", "M19 12h.01"],
    "e_quote": ["M10 11H6V7h4v4c0 2.5-1 4-3 5", "M18 11h-4V7h4v4c0 2.5-1 4-3 5"],
    "e_hr": ["M4 12h16"],
    "e_table": ["M4 5h16v14H4z", "M4 10h16", "M10 5v14"],
    "e_check": ["M5 5h14v14H5z", "M9 12l2 2 4-4"],
    "e_outdent": ["M20 6H10", "M20 12h-6", "M20 18H10", "M8 8l-4 4 4 4"],
    "e_indent": ["M20 6H10", "M20 12h-6", "M20 18H10", "M4 8l4 4-4 4"],
    "e_clear": ["M7 5h10", "M12 5v5", "M6 20L18 6"],
    "e_sub": ["M4 6l8 8", "M12 6l-8 8", "M16 20h4", "M18 16v4"],
    "e_sup": ["M4 10l8 8", "M12 10l-8 8", "M16 6h4", "M18 4v4"],
    "e_full": ["M4 8V4h4", "M16 4h4v4", "M20 16v4h-4", "M8 20H4v-4"],
    "e_source": ["M8 8l-4 4 4 4", "M16 8l4 4-4 4", "M13 6l-2 12"],
    "e_bottom": ["M12 4v12", "M7 12l5 5 5-5", "M5 20h14"],
    "e_top": ["M12 20V8", "M7 12l5-5 5 5", "M5 4h14"],
}

# glyphes utilisés jusqu'ici dans la colonne de gauche -> icône
GLYPHS = {"✉": "tray", "▸": "folder", "✦": "sparkle", "⚑": "flag", "●": "unread", "✎": "pencil", "⏰": "clock", "☑": "tasks", "⏳": "hourglass",
          "↩": "reply", "☰": "lines", "ⓘ": "bell", "👥": "people", "⌫": "broom", "▽": "rules"}
ROLES = {"drafts": "doc", "sent": "plane", "junk": "junk", "trash": "trash", "archive": "archive", "inbox": "tray"}

_cache: dict[tuple[str, int], str] = {}


def name_of(icon: str) -> str | None:
    """« svg:trash » -> « trash » ; un ancien glyphe (« ✉ ») -> son icône ; sinon None."""
    if icon.startswith("svg:"):
        return icon[4:] if icon[4:] in _P else None
    return GLYPHS.get(icon)


def svg(name: str, size: int = 21) -> str:
    key = (name, size)
    if key not in _cache:
        paths = "".join(f'<path d="{d}"/>' for d in _P[name])
        fill = ' fill="currentColor"' if name == "unread" else ' fill="none"'
        _cache[key] = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24"{fill} stroke="currentColor" stroke-width="1.7" '
                       f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths}</svg>')
    return _cache[key]


def sprite() -> str:
    """Toutes les icônes dans un seul fichier SVG (un <symbol> par icône, au trait « currentColor ») : l'éditeur de messages les prend par « svguse: » et elles suivent
    la couleur du texte, au survol comme en thème sombre (une image ne le ferait pas)."""
    out = ['<svg xmlns="http://www.w3.org/2000/svg">']
    for name, paths in _P.items():
        body = "".join(f'<path d="{d}"/>' for d in paths)
        out.append(f'<symbol id="{name}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</symbol>')
    out.append("</svg>")
    return "".join(out)
