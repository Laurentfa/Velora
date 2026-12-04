"""Paramètres › Modules : activer les modules personnels et voir leur état."""
import tempfile
from pathlib import Path

from nicegui import app, run, ui

from mailia import db, modules, tile_order


def modules_settings() -> None:
    ui.label("Modules").classes("text-h6").style("font-weight:700")
    box = ui.column().classes("w-full gap-2 q-mt-sm")

    def set_master(on: bool) -> None:
        db.kv_set("modules_on", "1" if on else "0")
        try:
            modules.apply()
        except Exception as e:  # noqa: BLE001
            modules.log.exception("modules : échec de l'application du changement")
            ui.notify(f"Le changement est enregistré, mais n'a pas pu être appliqué tout de suite ({type(e).__name__}). Relancez Velora.", type="warning")
        draw()

    def set_module(mid: str, on: bool) -> None:
        modules.set_enabled(mid, on)
        try:
            modules.apply(mid)
        except Exception as e:  # noqa: BLE001 — le réglage est enregistré ; on le dit au lieu de laisser l'interrupteur sans réaction
            modules.log.exception("module %s : échec de l'application du changement", mid)
            ui.notify(f"Le changement est enregistré, mais n'a pas pu être appliqué tout de suite ({type(e).__name__}). Relancez Velora.", type="warning")
        draw()

    def toggle_tile(mid: str, hide: bool) -> None:
        tile_order.set_hidden(mid, hide)
        try:
            if modules.on_change:  # la colonne de gauche se redessine tout de suite
                modules.on_change()
        except Exception:  # noqa: BLE001 — le réglage est enregistré ; l'affichage suivra au prochain rafraîchissement
            modules.log.debug("tuile : redessin impossible", exc_info=True)
        draw()

    def state_of(info: dict, wanted: bool) -> tuple[str, str]:
        """(texte, couleur) : ce que Velora fait de ce module, maintenant et au prochain lancement."""
        loaded = modules.status.get(info["id"]) == "ok"
        if info.get("error"):
            return info["error"], "negative"
        err = modules.status.get(info["id"])
        if err and err != "ok":
            return f"Erreur au chargement : {err}", "negative"
        if wanted and loaded:
            return "Chargé", "positive"
        if wanted:
            return "En cours d'activation", "primary"
        if loaded:
            return "En cours de retrait", "primary"
        return "Désactivé", "grey"

    filt = {"q": "", "mode": "all"}  # recherche et filtre de la liste (gardés quand la page est redessinée)

    def draw() -> None:
        box.clear()
        with box:
            on = modules.master_on()
            with ui.card().classes("w-full").props("flat bordered"):
                with ui.row().classes("items-center no-wrap w-full gap-3"):
                    ui.icon("toggle_on", size="28px").style("color:var(--accent)")
                    with ui.column().classes("col gap-0"):
                        ui.label("Activer les modules").style("font-weight:600")
                        ui.label("Interrupteur général : éteint, aucun module n'est chargé.").classes("text-caption text-grey")
                    ui.switch(value=on, on_change=lambda e: set_master(bool(e.value))).props("dense").mark("modules-switch")
            ui.label("Fonctionnalités personnelles ajoutées à Velora, rangées dans un dossier à part. Un module s'exécute avec vos droits : "
                     "n'activez que ceux dont vous êtes sûr. Un changement s'applique tout de suite.").classes("text-body2 text-grey q-mt-xs q-mb-xs")
            if not on:
                return
            found = modules.discover()
            if found:
                with ui.row().classes("items-center gap-3 w-full no-wrap q-mt-xs"):
                    ui.input(placeholder="Rechercher un module", on_change=lambda e: (filt.update(q=e.value or ""), fill())).props("dense outlined clearable").classes("col").mark("modules-search")
                    ui.toggle({"all": "Tous", "on": "Actifs", "off": "Inactifs"}, value=filt["mode"], on_change=lambda e: (filt.update(mode=e.value), fill())).props("dense no-caps unelevated").mark("modules-filter")
            if not found:
                ui.label("Aucun module installé.").classes("text-body2 text-grey q-mt-sm")
            lst = ui.column().classes("w-full gap-2")

            def _card(info: dict, n: int, wanted: bool) -> None:
                text, color = state_of(info, wanted)
                with ui.card().classes("w-full").props("flat bordered").style("background:color-mix(in srgb,var(--accent) 14%,var(--surface)) !important" if n % 2 else ""):
                    with ui.row().classes("items-start no-wrap w-full gap-3"):
                        ui.icon("extension", size="28px").style("color:var(--accent);margin-top:2px")
                        with ui.column().classes("col gap-0"):
                            with ui.row().classes("items-center gap-2"):
                                ui.label(info["name"]).style("font-weight:600")
                                if info["version"]:
                                    ui.label(f"v{info['version']}").classes("text-caption text-grey")
                                ui.label(text).classes(f"text-caption text-{color}" if color != "grey" else "text-caption text-grey").style("font-weight:600")
                                if info["description"]:
                                    btn = ui.button(icon="expand_more").props("flat round dense size=sm color=grey").tooltip("Afficher ou masquer la description").mark(f"module-info-{info['id']}")
                            if info["description"]:
                                desc = ui.label(info["description"]).classes("text-body2 text-grey").mark(f"module-desc-{info['id']}")
                                desc.set_visibility(False)

                                def toggle_desc(d=desc, b=btn) -> None:
                                    d.set_visibility(not d.visible)
                                    b.props("icon=expand_less" if d.visible else "icon=expand_more")

                                btn.on_click(toggle_desc)
                        sw = ui.switch(value=wanted, on_change=lambda e, i=info["id"]: set_module(i, bool(e.value))).props("dense").mark(f"module-{info['id']}")
                        if info.get("error"):
                            sw.disable()
                        src = db.kv_get(f"module:{info['id']}:src") or ""
                        if src and Path(src).is_dir():
                            ui.button(icon="sync", on_click=lambda i=info["id"], p=src: update_from_source(i, p)).props("flat round dense color=primary").tooltip(
                                f"Mettre à jour depuis {src}").mark(f"module-update-{info['id']}")
                        ui.button(icon="delete_outline", on_click=lambda i=info: ask_remove(i)).props("flat round dense color=grey").tooltip("Supprimer ce module").mark(f"module-delete-{info['id']}")
                    if not info.get("error") and (info["id"] in tile_order.hidden() or any(d["module"] == info["id"] for d in modules.views.values())):  # un module sans tuile n'a rien à masquer
                        ui.checkbox("Afficher la tuile dans la colonne de gauche", value=info["id"] not in tile_order.hidden(),
                                    on_change=lambda e, i=info["id"]: toggle_tile(i, not bool(e.value))).props("dense").classes("text-caption text-grey").style("padding-left:40px").mark(f"module-tile-{info['id']}")
                    if info.get("sends_mail") and info.get("send_control") == "module" and not info.get("error"):  # le module règle lui-même l'autorisation, dans sa page (visible aussi par ses postes clients)
                        ui.label("L'autorisation d'envoi automatique se règle dans la page de ce module (état actuel : " + ("autorisé" if info["id"] in modules.send_allowed_ids() else "non autorisé") + ").").classes(
                            "text-caption text-grey").style("padding-left:40px")
                    elif info.get("sends_mail") and not info.get("error"):  # le module déclare pouvoir mettre des mails en file d'envoi : autorisation distincte, éteinte par défaut
                        with ui.row().classes("items-center gap-2 w-full no-wrap").style("padding-left:40px"):
                            ui.switch("Autoriser l'envoi automatique de mails", value=info["id"] in modules.send_allowed_ids(),
                                      on_change=lambda e, i=info: ask_send(i, bool(e.value))).props("dense color=negative keep-color").style("color:#b3261e;font-weight:600").mark(f"module-send-{info['id']}")
                            ui.label("Éteint : le module prépare seulement des brouillons, que vous envoyez.").classes("text-caption text-grey")


            def fill() -> None:
                """La liste des modules, selon la recherche et le filtre (sans redessiner le champ de recherche)."""
                lst.clear()
                q = filt["q"].strip().lower()
                with lst:
                    shown = 0
                    for n, info in enumerate(found):
                        wanted = info["id"] in modules.enabled_ids() and not info.get("error")
                        if (filt["mode"] == "on" and not wanted) or (filt["mode"] == "off" and wanted):
                            continue
                        if q and q not in f"{info['name']} {info['id']} {info['description']}".lower():
                            continue
                        shown += 1
                        n = shown - 1  # une teinte sur deux parmi les modules affichés
                        _card(info, n, wanted)
                    if found and not shown:
                        ui.label("Aucun module ne correspond.").classes("text-body2 text-grey q-mt-sm")
            fill()
            with ui.row().classes("items-center gap-2 q-mt-sm w-full no-wrap"):
                repo = ui.input("Dépôt GitHub des modules", value=db.kv_get("modules_repo") or "", placeholder="moncompte/mes-modules").props("dense outlined stack-label").classes("col").mark("modules-repo")
                repo.on("blur", lambda: db.kv_set("modules_repo", (repo.value or "").strip()))
                ui.button("Mettre à jour depuis le dépôt", icon="cloud_download", on_click=lambda: update_from_repo((repo.value or "").strip())).props("outline no-caps").mark("modules-repo-update")
            ui.label("À renseigner : le dépôt GitHub qui contient vos modules, sous la forme « compte/dépôt » (même privé), par exemple moncompte/mes-modules. Velora met à jour "
                     "les modules déjà installés dont la version du dépôt est plus récente. Il faut l'outil « gh » (cli.github.com), connecté une fois avec « gh auth login » "
                     "dans le Terminal.").classes("text-caption text-grey")
            with ui.row().classes("items-center gap-3 q-mt-sm"):
                with ui.button("Importer un module", icon="upload").props("outline no-caps color=primary").mark("module-import"):
                    with ui.menu():
                        ui.menu_item("Depuis un dossier…", on_click=pick_folder)
                        ui.menu_item("Depuis une archive .zip…").on("click", js_handler=f"() => getElement({up.id}).$refs.qRef.pickFiles()")
                ui.label("Un module importé est copié dans le dossier de Velora ; activez-le ensuite avec son interrupteur.").classes("text-caption text-grey col")

    async def import_from(path: Path) -> None:
        try:
            try:
                mids = await run.io_bound(modules.import_bundle, path)
            except FileExistsError as e:
                with ui.dialog() as cd, ui.card():
                    ui.label(f"{'Le module' if ',' not in str(e) else 'Les modules'} « {e} » existe{'nt' if ',' in str(e) else ''} déjà. Remplacer ?").classes("text-subtitle1")
                    ui.label("Ses fichiers sont remplacés ; ses réglages sont conservés.").classes("text-caption text-grey")
                    with ui.row().classes("justify-end w-full gap-2"):
                        ui.button("Annuler", on_click=lambda: cd.submit(False)).props("flat no-caps")
                        ui.button("Remplacer", on_click=lambda: cd.submit(True)).props("unelevated no-caps color=primary")
                if not await cd:
                    return
                mids = await run.io_bound(modules.import_bundle, path, True)
        except (ValueError, OSError) as err:
            return ui.notify(str(err), type="negative")
        if path.is_dir() and len(mids) == 1:
            db.kv_set(f"module:{mids[0]}:src", str(path))  # permet « Mettre à jour » depuis le même dossier
        ui.notify(f"Module « {mids[0]} » importé. Activez-le avec son interrupteur." if len(mids) == 1
                  else f"{len(mids)} modules importés : {', '.join(mids)}. Activez-les avec leurs interrupteurs.", type="positive", multi_line=True)
        for mid in mids:
            modules.apply(mid)  # un module remplacé est rechargé tout de suite
        draw()

    async def update_from_repo(repo: str) -> None:
        db.kv_set("modules_repo", repo)
        ui.notify("Recherche de mises à jour…", timeout=1500)
        try:
            done = await run.io_bound(modules.update_from_repo, repo)
        except (ValueError, OSError) as err:
            return ui.notify(str(err), type="negative", multi_line=True)
        if not done:
            return ui.notify("Tous les modules installés sont à jour.", type="positive")
        failed = []
        for mid, _old, _new in done:
            try:
                modules.apply(mid)
            except Exception:  # noqa: BLE001
                modules.log.exception("module %s : échec du rechargement", mid)
                failed.append(mid)
        ui.notify("Mis à jour : " + ", ".join(f"{m} {o or '?'} → {n}" for m, o, n in done) + (f". À relancer : {', '.join(failed)}." if failed else "."),
                  type="warning" if failed else "positive", multi_line=True)
        draw()

    async def update_from_source(mid: str, src: str) -> None:
        try:
            await run.io_bound(modules.import_module, Path(src), True)
        except (ValueError, OSError) as err:
            return ui.notify(f"Mise à jour impossible : {err}", type="negative", multi_line=True)
        try:
            modules.apply(mid)
        except Exception as e:  # noqa: BLE001
            modules.log.exception("module %s : échec du rechargement", mid)
            ui.notify(f"Module mis à jour, mais pas rechargé ({type(e).__name__}). Relancez Velora.", type="warning")
        else:
            ui.notify(f"Module « {mid} » mis à jour depuis {src}.", type="positive", multi_line=True)
        draw()

    async def pick_folder() -> None:
        try:
            import webview
            kind = webview.FileDialog.FOLDER if hasattr(webview, "FileDialog") else webview.FOLDER_DIALOG
            res = await app.native.main_window.create_file_dialog(kind)
        except Exception:
            return ui.notify("La fenêtre de choix de dossier n'est pas disponible : importez plutôt une archive .zip.", type="warning")
        if res:
            await import_from(Path(res[0]))

    async def on_zip(e) -> None:
        data = await e.file.read()
        e.sender.reset()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / (Path(e.file.name).name or "module.zip")
            f.write_bytes(data)
            await import_from(f)

    async def ask_send(info: dict, on: bool) -> None:
        """Autoriser (avec confirmation) ou retirer l'autorisation d'envoi : un module autorisé peut mettre en file d'envoi les brouillons qu'il a lui-même préparés, sans que vous les relisiez."""
        if not on:
            modules.set_send_allowed(info["id"], False)
            ui.notify("Envoi automatique retiré : ce module ne prépare plus que des brouillons.", type="positive")
            return draw()
        from mailia import outgoing
        with ui.dialog() as dlg, ui.card().style("max-width:520px"):
            ui.label(f"Autoriser « {info['name']} » à envoyer des mails ?").classes("text-h6")
            ui.label("Le module pourra mettre en file d'envoi, sans que vous les releviez, les brouillons qu'il a lui-même préparés. Chaque message garde le délai d'annulation "
                     f"de Velora ({outgoing.undo_delay()} s) et apparaît dans la file d'envoi, où vous pouvez l'annuler ; au plus {modules.SEND_CAP_DEFAULT} envois par jour. "
                     "Il ne peut jamais envoyer un brouillon qu'il n'a pas préparé. Le module a aussi son propre interrupteur, qu'il faut allumer pour qu'il envoie réellement.").classes("text-body2")
            with ui.row().classes("justify-end w-full gap-2"):
                ui.button("Annuler", on_click=lambda: dlg.submit(False)).props("flat no-caps")
                ui.button("Autoriser", on_click=lambda: dlg.submit(True)).props("unelevated no-caps color=negative").mark("module-send-confirm")
        if await dlg:
            modules.set_send_allowed(info["id"], True)
            ui.notify("Envoi automatique autorisé pour ce module.", type="warning")
        draw()

    async def ask_remove(info: dict) -> None:
        with ui.dialog() as dlg, ui.card().style("max-width:480px"):
            ui.label(f"Supprimer le module « {info['name']} » ?").classes("text-h6")
            ui.label("Son dossier et ses réglages sont supprimés, sans retour possible. Pour le reprendre, il faudra le réimporter.").classes("text-body2")
            with ui.row().classes("justify-end w-full gap-2"):
                ui.button("Annuler", on_click=lambda: dlg.submit(False)).props("flat no-caps")
                ui.button("Supprimer", on_click=lambda: dlg.submit(True)).props("unelevated no-caps color=negative").mark("module-delete-confirm")
        if await dlg:
            await run.io_bound(modules.remove_module, info["id"])
            modules.apply(info["id"])
            ui.notify("Module supprimé.", type="positive")
            draw()

    up = ui.upload(on_upload=on_zip, auto_upload=True).props("hide-upload-btn accept=.zip").style(
        "position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden")

    draw()
