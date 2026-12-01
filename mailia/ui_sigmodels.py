"""Mes modèles de signature : créer, modifier, dupliquer et supprimer (Paramètres › Affichage et signature, et menu « Modèle de signature » de la rédaction)."""
from nicegui import ui

from mailia import compose, htmlmail
from mailia.ui_common import make_editor


def signature_models_dialog(host=None, on_change=None) -> None:
    """Fenêtre de gestion. host : élément sous lequel l'ouvrir (la rédaction) ; on_change : appelée après chaque modification."""
    with (host if host is not None else ui.element()), ui.dialog() as dlg, ui.card().style("width:760px;max-width:96vw"):
        ui.label("Mes modèles de signature").classes("text-h6")
        ui.label("Variable utilisable : {{nom}} (votre nom, réglé plus haut).").classes("text-caption text-grey")

        @ui.refreshable
        def listing() -> None:
            mine = compose.user_models()
            if not mine:
                ui.label("Aucun modèle : créez-en un avec « Nouveau modèle ».").classes("text-caption text-grey")
            for key, (name, html) in mine.items():
                with ui.row().classes("w-full items-center no-wrap gap-2").style("border:1px solid var(--line);border-radius:12px;padding:6px 10px"):
                    ui.label(name).classes("col").style("font-weight:600")
                    ui.button(icon="content_copy", on_click=lambda _, k=key: duplicate(k)).props("flat dense round").tooltip("Dupliquer").mark(f"sigm-dup-{key}")
                    ui.button(icon="edit", on_click=lambda _, k=key: edit(k)).props("flat dense round").tooltip("Modifier").mark(f"sigm-edit-{key}")
                    ui.button(icon="delete_outline", on_click=lambda _, k=key: drop(k)).props("flat dense round color=negative").tooltip("Supprimer").mark(f"sigm-del-{key}")

        def changed() -> None:
            listing.refresh()
            if on_change:
                on_change()

        def drop(key: str) -> None:
            compose.delete_user_model(key)
            changed()

        def duplicate(key: str) -> None:
            name, _ = compose.all_models()[key]
            compose.save_user_model(None, f"{name} (copie)", compose.model_html(key))
            changed()

        async def copy_main() -> None:
            """Copie de la signature principale (Paramètres › Affichage et signature) en modèle : on modifie la copie, l'originale reste telle quelle."""
            names = {n for n, _ in compose.all_models().values()}
            name, n = "Ma signature (copie)", 1
            while name in names:
                n += 1
                name = f"Ma signature (copie {n})"
            key = compose.save_user_model(None, name, compose.signature_html(""))
            changed()
            await edit(key)

        async def edit(key: str | None) -> None:
            cur = compose.user_models().get(key) if key else None
            with ui.dialog() as ed, ui.card().style("width:760px;max-width:96vw"):
                ui.label("Modifier le modèle" if cur else "Nouveau modèle").classes("text-h6")
                name = ui.input("Nom du modèle", value=cur[0] if cur else "").props("outlined dense stack-label").classes("w-full").mark("sigm-name")
                box = {"html": cur[1] if cur else "<p>{{nom}}</p>"}
                make_editor(box["html"], lambda e: box.__setitem__("html", e.value or ""), "160px", source=True)

                def save() -> None:
                    """Enregistre tout de suite, dans le clic (rien n'attend la fermeture de la fenêtre) ; un nom vide ou une erreur se disent, la fenêtre reste ouverte."""
                    if not (name.value or "").strip():
                        ui.notify("Donnez un nom au modèle.", type="warning")
                        return
                    try:
                        compose.save_user_model(key, name.value, htmlmail.sanitize_outgoing(box["html"]))
                    except Exception as e:  # noqa: BLE001
                        ui.notify(f"Le modèle n'a pas pu être enregistré : {e}", type="negative")
                        return
                    ed.submit(True)
                    changed()
                    ui.notify("Modèle enregistré.", type="positive")
                with ui.row().classes("justify-end w-full"):
                    ui.button("Annuler", on_click=lambda: ed.submit(False)).props("flat no-caps")
                    ui.button("Enregistrer", on_click=save).props("unelevated no-caps color=primary").mark("sigm-save")
            await ed

        listing()
        with ui.row().classes("justify-between w-full"):
            with ui.row().classes("gap-2"):
                ui.button("Nouveau modèle", icon="add", on_click=lambda: edit(None)).props("outline no-caps dense").mark("sigm-new")
                ui.button("Copier ma signature", icon="content_copy", on_click=copy_main).props("outline no-caps dense").tooltip(
                    "Crée un modèle à partir de votre signature principale, à modifier sans toucher à l'originale").mark("sigm-copy-main")
            ui.button("Fermer", on_click=lambda: dlg.close()).props("flat no-caps")
    dlg.open()
