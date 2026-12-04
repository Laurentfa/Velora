"""Éléments communs des pages de paramètres : une page = un titre, puis des cartes par thème ; une carte = des lignes « réglage à gauche, contrôle à droite »."""
from contextlib import contextmanager

from nicegui import ui

CARD_STYLE = "border:1px solid var(--rule, rgba(128,128,128,.25));border-radius:12px;overflow:hidden;width:100%"
ROW_STYLE = "padding:10px 14px;border-top:1px solid var(--rule, rgba(128,128,128,.2));gap:16px"


def page_title(title: str, subtitle: str = "") -> None:
    """Titre de la page (et une phrase d'accroche sous lui)."""
    ui.label(title).classes("text-h6").style("font-weight:700")
    if subtitle:
        ui.label(subtitle).classes("text-caption text-grey")


@contextmanager
def card(title: str = "", icon: str = "", padded: bool = False):
    """Une carte par thème : titre avec icône, puis les lignes de réglages. `padded` : le contenu libre (champs, boutons, textes) est mis dans une zone avec marges."""
    with ui.column().classes("q-mt-md no-wrap").style(CARD_STYLE + ";gap:0") as c:
        if title:
            with ui.row().classes("items-center no-wrap w-full").style("padding:10px 14px;gap:8px"):
                if icon:
                    ui.icon(icon, size="20px").classes("text-grey")
                ui.label(title).style("font-weight:600")
        if padded:
            with ui.column().classes("w-full no-wrap").style("padding:2px 14px 14px;gap:6px"):
                yield c
        else:
            yield c


@contextmanager
def row(label: str = "", hint: str = "", control_width: str = ""):
    """Une ligne de réglage : libellé et explication à gauche, contrôle à droite (ce qui est écrit dans le bloc). Sans libellé : la ligne est pleine largeur (champ, éditeur…)."""
    with ui.row().classes("items-center justify-between no-wrap w-full").style(ROW_STYLE) as r:
        if label:
            with ui.column().classes("no-wrap").style("gap:2px;min-width:0;flex:1 1 0"):
                ui.label(label)
                if hint:
                    ui.label(hint).classes("text-caption text-grey")
            with ui.row().classes("items-center no-wrap").style("flex:none;gap:8px" + (f";width:{control_width}" if control_width else "")):
                yield r
        else:
            with ui.column().classes("no-wrap w-full").style("gap:4px"):
                yield r


def field(label: str = "") -> str:
    """Propriétés d'un champ ou menu de réglage (contour fin, compact)."""
    return "outlined dense"
