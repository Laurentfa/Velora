"""Éléments communs des pages de paramètres : une page = un titre, puis des cartes par thème ; une carte = des lignes « réglage à gauche, contrôle à droite »."""
import html as _html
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


@contextmanager
def section(title: str, icon: str = "", caption: str = "", alert: str = "", opened: bool = False):
    """Une section repliable (fermée par défaut) : icône, titre, une ligne de résumé ; une pastille rouge (avec `alert` en infobulle) quand quelque chose demande l'attention."""
    with ui.expansion(value=opened).classes("w-full q-mt-sm").style("border:1px solid var(--rule, rgba(128,128,128,.25));border-radius:12px;overflow:hidden") as ex:
        ex.add_slot("header", (f'<q-item-section avatar><q-icon name="{_html.escape(icon)}" color="grey-7" /></q-item-section>' if icon else "")
                    + f'<q-item-section><q-item-label style="font-weight:600">{_html.escape(title)}</q-item-label>'
                    + (f'<q-item-label caption>{_html.escape(caption)}</q-item-label>' if caption else "") + "</q-item-section>"
                    + (f'<q-item-section side><q-badge rounded color="negative" title="{_html.escape(alert)}" /></q-item-section>' if alert else ""))
        with ui.column().classes("w-full no-wrap").style("padding:4px 14px 14px;gap:6px"):
            yield ex
