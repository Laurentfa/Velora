"""Fenêtre des paramètres (onglets : boîtes, affichage, dossiers, IA, consignes, règles, absence, automatismes, confidentialité, API, utilisation)."""
import asyncio
import html
import json
import re
from datetime import datetime
from pathlib import Path

from nicegui import run, ui

from mailia import ai, aipolicy, api_ui, apple_writer, dictation, folder_order, gcal, oaicompat, onemin, outgoing, compose, config, db, htmlmail, i18n, logs, notify, perf, queries, settings_ui, stats, sync, wizard
from mailia.textutil import html_to_text

from mailia.ui_account import delete_account_dialog, friendly_error, open_account
from mailia.ui_common import CAT, SERVER_MODE, default_account, make_editor, open_folder, reveal
from mailia.ui_lock import lock_screen_now
from mailia.ui_feed import feed_settings
from mailia.ui_modules import modules_settings
from mailia.ui_pet import pet_settings
from mailia.ui_sigmodels import signature_models_dialog
from mailia.ui_weather import weather_settings
from mailia.ui_update import auto_switches as update_auto_switches, search_button as update_search_button
from mailia import updater
from mailia.version import APP_VERSION
from mailia import ui_aishare, ui_zoom
from mailia.ui_cards import ROW_STYLE, card, page_title, row, section


def state(ok: bool) -> str:
    return "défini ✓ (laisser vide pour conserver)" if ok else "non défini"



def _tab_api(host) -> None:
    """Onglet « API et assistants »."""
    with card("API et assistants", "hub", padded=True):
        api_ui.api_panel(host, lambda url: ui.navigate.to(url, new_tab=True))


def _tab_dictation(host) -> None:
    """Onglet « Dictée vocale » : le moteur utilisé (Apple sur Mac ; Whisper ou Parakeet ailleurs), ses modèles à télécharger, le micro et un diagnostic."""
    from . import dictation, parakeet_engine, whisper_engine
    from .ui_dictation import whisper_download_dialog
    page_title("Dictée vocale")
    if dictation.engine() == "apple":
        ui.label("Velora utilise la reconnaissance vocale d'Apple, sur ce Mac : rien n'est téléchargé par Velora, rien ne quitte votre ordinateur et l'IA n'est pas utilisée.").classes("text-body2")
        ui.label("Le micro se trouve dans la rédaction : à côté de « ✦ Rédiger » pour dicter une consigne à l'IA, et sous l'objet pour dicter le message.").classes("rmeta")
        return
    ui.label("La reconnaissance se fait sur cet ordinateur : rien ne quitte votre ordinateur et l'IA n'est pas utilisée. "
             "Le modèle de langue se télécharge une fois, avec votre accord.").classes("text-body2")

    @ui.refreshable
    def engine_section() -> None:
        current = dictation.engine()
        if whisper_engine.libs_ok() and parakeet_engine.libs_ok():
            def pick_engine(e) -> None:
                db.kv_set("dictation_engine", e.value)
                engine_section.refresh()
            ui.radio({"whisper": "Whisper (OpenAI) — de 60 à 540 Mo ; sait recevoir vos noms propres",
                      "parakeet": f"Parakeet (NVIDIA) — {whisper_engine.human_mb(parakeet_engine.TOTAL)} ; plus précis en français et plus rapide, plus sensible au bruit de fond"},
                     value=current, on_change=pick_engine).props("dense").mark("dictation-engine")
        mod = dictation.engine_module(current)
        if len(mod.MODELS) > 1:
            def pick(e) -> None:
                mod.set_chosen(e.value)
                engine_section.refresh()
            ui.radio({k: f"{m.title} — {whisper_engine.human_mb(m.size)} ({m.hint})" for k, m in mod.MODELS.items()}, value=mod.chosen(), on_change=pick).props("dense").mark("dictation-models")
        if current == "parakeet":
            level = parakeet_engine.reactivity()
            title = ui.label(f"Réactivité : {parakeet_engine.PRESETS[level][0]}").classes("text-body2 q-mt-md").style("font-weight:600")

            def set_level(e) -> None:
                db.kv_set("dictation_reactivity", str(int(e.value)))
                title.set_text(f"Réactivité : {parakeet_engine.PRESETS[int(e.value)][0]}")
            ui.slider(min=1, max=4, step=1, value=level, on_change=set_level).props("markers snap label-always").classes("w-full").style("max-width:420px").mark("dictation-reactivity")
            with ui.row().classes("justify-between").style("max-width:420px"):
                ui.label("Économe").classes("rmeta")
                ui.label("Très réactif").classes("rmeta")
            ui.label("Plus la dictée est réactive, plus le texte s'affiche tôt, mais plus le processeur travaille pendant que vous parlez. S'applique à la prochaine dictée.").classes("rmeta")
        key = mod.chosen()
        with ui.row().classes("items-center gap-3 q-mt-sm"):
            if mod.is_installed(key):
                ui.icon("check_circle", size="20px").style("color:#1a8f3c")
                ui.label("Installé sur cet ordinateur").classes("text-body2")

                def drop() -> None:
                    mod.remove(key)
                    engine_section.refresh()
                ui.button("Supprimer le modèle", icon="delete_outline", on_click=drop).props("flat no-caps dense").mark("dictation-remove")
            else:
                ui.icon("cloud_download", size="20px").style("color:var(--muted)")
                ui.label("Pas encore téléchargé").classes("text-body2")

                async def fetch() -> None:
                    await whisper_download_dialog(host, key, mod)
                    engine_section.refresh()
                ui.button("Télécharger", icon="download", on_click=fetch).props("unelevated no-caps dense color=primary").mark("dictation-download")
    engine_section()
    ui.switch("Charger le modèle à l'ouverture de la rédaction (dictée immédiate, mais le modèle occupe environ 1 Go de mémoire pendant 10 minutes)",
              value=(db.kv_get("dictation_preload") or "1") == "1",
              on_change=lambda e: db.kv_set("dictation_preload", "1" if e.value else "0")).classes("q-mt-md").mark("dictation-preload")
    ui.separator().classes("q-my-md")
    ui.label("Micro et diagnostic").classes("text-subtitle1").style("font-weight:600")
    try:
        devices = whisper_engine.input_devices()
    except Exception:  # noqa: BLE001 — pas de bibliothèque audio ou aucun micro
        devices = []
    default = whisper_engine.device_name()
    opts = {"": f"Micro par défaut du système ({default})", **{str(i): n for i, n in devices}}
    cur = db.kv_get("dictation_device") or ""
    ui.select(opts, value=cur if cur in opts else "", label="Micro utilisé pour la dictée",
              on_change=lambda e: db.kv_set("dictation_device", e.value or "")).props("outlined dense").classes("w-full").mark("dictation-device")
    result = ui.column().classes("gap-0 q-mt-sm")
    level = ui.linear_progress(value=0, show_value=False).classes("w-full").mark("dictation-level")
    level.set_visibility(False)

    async def record(job, *args) -> dict:
        result.clear()
        state = {"p": 0.0}
        level.set_visibility(True)
        timer = ui.timer(0.15, lambda: level.set_value(min(1.0, state["p"])))
        test_btn.disable()
        compare_btn.disable()
        with result:
            ui.label("Parlez maintenant pendant 5 secondes…").classes("text-body2")
        r = await run.io_bound(job, *args, lambda peak, frac: state.update(p=peak * 2))
        timer.cancel()
        level.set_visibility(False)
        test_btn.enable()
        compare_btn.enable()
        result.clear()
        return r

    def describe_level(peak: float) -> str:
        return "très faible : parlez plus fort, rapprochez-vous ou choisissez un autre micro" if peak < 0.03 else "trop fort (saturé) : baissez le volume d'entrée" if peak > 0.98 else "correct"

    async def test() -> None:
        mod = dictation.engine_module()
        if not mod.is_installed():
            return ui.notify("Téléchargez d'abord le modèle.", type="warning")
        r = await record(lambda on_level: whisper_engine.test_microphone(5.0, None, None, on_level))
        with result:
            if r.get("error"):
                ui.label(r["error"]).classes("text-negative text-body2")
                return
            ui.label(f"Micro : {r['device']}").classes("text-body2")
            ui.label(f"Niveau : {describe_level(r['peak'])}").classes("text-body2")
            ui.label(f"Texte entendu : « {r['text'] or '(rien)'} »").classes("text-body2")
            live = r.get("fast_took")
            ratio = (live if live is not None else r["took"]) / max(r["audio_s"], 0.1)
            verdict = " — trop lent pour un texte en direct : prenez un modèle plus léger" if ratio > 0.6 else " — un peu lent : le texte provisoire sera décalé" if ratio > 0.35 else " — assez rapide"
            ui.label(f"Vitesse : {r['took']:.1f} s pour {r['audio_s']:.0f} s de parole{verdict}").classes("text-body2")
            if live is not None:
                ui.label(f"Texte provisoire (en direct) : {live:.1f} s pour {r['audio_s']:.0f} s de parole").classes("text-body2")
            if r.get("tuned"):
                ui.label(f"Réglage automatique : {r['best_threads']} fils de calcul (avant : {r['took_before']:.1f} s)").classes("text-body2")
            if r.get("engine"):
                ui.label(f"Moteur : {r['engine']}").classes("rmeta").style("word-break:break-word")

    async def compare() -> None:
        r = await record(lambda on_level: whisper_engine.compare_microphone(5.0, None, on_level))
        with result:
            if r.get("error"):
                ui.label(r["error"]).classes("text-negative text-body2")
                return
            ui.label(f"Micro : {r['device']} · niveau : {describe_level(r['peak'])}").classes("text-body2")
            for x in r["results"]:
                ui.label(f"{'Parakeet' if x['engine'] == 'parakeet' else 'Whisper'} ({x['took']:.1f} s pour {r['audio_s']:.0f} s) : « {x['text'] or '(rien)'} »").classes("text-body2")
    test_btn = ui.button("Tester le micro (5 s)", icon="mic", on_click=test).props("outline no-caps dense color=primary").classes("q-mt-sm").mark("dictation-test")
    compare_btn = ui.button("Comparer Whisper et Parakeet (5 s)", icon="compare", on_click=compare).props("outline no-caps dense color=primary").classes("q-mt-sm").mark("dictation-compare")
    ui.separator().classes("q-my-md")
    ui.label("Dernière dictée : détails").classes("text-subtitle1").style("font-weight:600")
    ui.label("Ce que le moteur de reconnaissance a renvoyé (brut) et ce que Velora a gardé, passage par passage. Utile pour comprendre une répétition ou une erreur.").classes("rmeta")

    @ui.refreshable
    def trace() -> None:
        rows = list(whisper_engine.TRACE)[-14:]
        if not rows:
            ui.label("Rien encore : dictez un message, puis revenez ici.").classes("text-body2")
        for r in rows:
            cut = lambda t: (t[:170] + "…") if len(t) > 170 else t
            ui.label(f"{r['kind']} · {r['audio_s']} s · calculé en {r['took']} s · niveau {r['rms']}").classes("rmeta").style("margin-top:6px")
            ui.label(f"brut : « {cut(r['raw'])} »").classes("text-caption").style("font-family:monospace;word-break:break-word")
            if r["kept"] != r["raw"]:
                ui.label(f"gardé : « {cut(r['kept'])} »").classes("text-caption").style("font-family:monospace;word-break:break-word;color:var(--accent)")
    trace()
    ui.button("Actualiser", icon="refresh", on_click=trace.refresh).props("flat no-caps dense").mark("dictation-trace-refresh")
    ui.label("Whisper (OpenAI), au format whisper.cpp : licence MIT. Parakeet TDT 0.6B v3 : © NVIDIA, licence CC-BY 4.0 (conversion ONNX d'istupakov).").classes("rmeta q-mt-md")


def _tab_about() -> None:
    """Onglet « À propos » : nom, version et auteur."""
    from .brand import logo_img
    from .version import APP_VERSION, UPDATE_REPO
    page_title("À propos de Velora")
    with ui.row().classes("items-center gap-4 no-wrap q-mt-sm"):
        ui.html(logo_img(64), sanitize=False)
        with ui.column().classes("gap-1"):
            ui.label("Velora").classes("text-h5").style("font-weight:700;color:var(--accent)")
            ui.label("Messagerie personnelle avec assistant IA intégré").classes("text-body2").style("color:var(--muted)")
    with ui.column().classes("gap-2 q-mt-md"):
        for k, v in (("Version", APP_VERSION), ("Auteur", "Laurent Fauvel")):
            with ui.row().classes("items-baseline gap-3 no-wrap"):
                ui.label(k).classes("rmeta").style("width:70px;font-weight:600")
                ui.label(v).classes("text-body1").mark(f"about-{k.lower()}")
        if UPDATE_REPO:
            with ui.row().classes("items-baseline gap-3 no-wrap"):
                ui.label("Projet").classes("rmeta").style("width:70px;font-weight:600")
                ui.link(f"github.com/{UPDATE_REPO}", f"https://github.com/{UPDATE_REPO}", new_tab=True)
    from . import ui_vulnwatch
    ui_vulnwatch.panel()
    ui.label("© Laurent Fauvel. Logiciel gratuit.").classes("rmeta q-mt-lg")


def _tab_auto() -> None:
    """Onglet « Automatismes »."""
    with card("Automatismes", "bolt", padded=True):
        settings_ui.automations_panel()


def _tab_priv(host) -> None:
    """Onglet « Confidentialité et sécurité »."""
    with card("Confidentialité et sécurité", "lock", padded=True):
        settings_ui.privacy_panel(lambda: settings_ui.security_panel(host, lock_screen_now))


def _tab_boites(dlg, host) -> None:
    """Onglet « Boîtes mail » : une carte pour les boîtes, une pour les options."""
    page_title("Boîtes mail")

    async def go_edit(k: str | None) -> None:
        dlg.close()
        if k is None:
            await wizard.run_wizard(host, False, friendly_error)  # nouvelle boîte : l'assistant
        else:
            open_account(host, k)

    async def go_delete(k: str) -> None:
        dlg.close()
        await delete_account_dialog(host, k)

    async def toggle_account(k: str, on: bool) -> None:
        config.set_enabled(k, on)
        sync.last_error.pop(k, None)
        sync.reload()
        ui.notify("Boîte activée : synchronisation en cours." if on else "Boîte désactivée : plus aucune connexion, mails masqués.", type="positive")
        ui.navigate.reload()

    all_accounts = config.load_accounts(enabled_only=False)
    with card("Mes boîtes", "alternate_email"):
        if not all_accounts:
            with row():
                ui.label("Aucune boîte configurée.").classes("text-caption text-grey")
        for k, c in all_accounts.items():
            with ui.row().classes("w-full items-center no-wrap gap-2").style(ROW_STYLE + ("" if c.enabled else ";opacity:.62")):
                ui.icon("alternate_email" if c.kind == "imap" else "business", size="22px").style("color:var(--accent)")
                with ui.column().classes("gap-0 col").style("min-width:0"):
                    ui.label(c.label + ("" if c.enabled else " · désactivée")).style("font-weight:600")
                    ui.label(f"{c.email} · {'Exchange' if c.kind == 'ews' else 'IMAP / SMTP'}" + ("" if c.password else " · mot de passe manquant")
                             ).classes("rmeta").style("overflow:hidden;text-overflow:ellipsis;white-space:nowrap")
                    if sync.last_error.get(k):
                        ui.label("⚠ " + friendly_error(Exception(sync.last_error[k]))).classes("rmeta").style("color:var(--hi);white-space:normal")
                ui.switch(value=c.enabled, on_change=lambda e, k=k: toggle_account(k, e.value)).props("dense").tooltip(
                    "Boîte activée : synchronisée et affichée" if c.enabled else "Boîte désactivée : suspendue, mails masqués")
                ui.button(icon="edit", on_click=lambda _, k=k: go_edit(k)).props("flat dense round").tooltip("Modifier")
                ui.button(icon="delete_outline", on_click=lambda _, k=k: go_delete(k)).props("flat dense round color=negative").tooltip("Retirer cette boîte")
        with row():
            ui.button("Ajouter une boîte mail", icon="add", on_click=lambda: go_edit(None)).props("outline no-caps dense")
    active = {k: c.label for k, c in all_accounts.items() if c.enabled}
    kinds = {"ews": "Exchange", "imap": "IMAP"}
    present = [k for k in kinds if any(c.kind == k for c in all_accounts.values())] or list(kinds)
    with card("Au lancement et synchronisation", "sync"):
        if len(active) > 1:
            with row("Boîte affichée à l'ouverture", "À chaque lancement de l'appli, c'est la boîte de réception de cette boîte qui s'affiche. Les autres restent accessibles dans la colonne de gauche, quand vous les sélectionnez.", "220px"):
                ui.select({"": "Toutes les boîtes", **active}, value=default_account() if default_account() in active else "",
                          on_change=lambda e: db.kv_set("default_account", e.value or "")).props("outlined dense").classes("w-full")
        with row("Mise à jour automatique", ", ".join(f"{kinds[k]} toutes les {config.SYNC_INTERVAL[k]} s" for k in present) + " (synchro incrémentale)."):
            pass


def _tab_aff(f) -> None:
    """Onglet « Affichage et signature » : cartes par thème (apparence, lecture des mails, envoi, signature, météo/flux/mascotte)."""
    page_title("Affichage et signature")

    def change_language(e) -> None:
        if e.value == i18n.setting():
            return
        i18n.set_language(e.value)
        ui.notify("Language changed. Restart the app to update dates everywhere." if e.value == "en" else
                  "Langue modifiée. Redémarrez l'application pour mettre à jour partout les dates.", type="positive")
        ui.navigate.reload()

    def change_theme(e) -> None:
        db.kv_set("theme", e.value)
        ui.run_javascript("Quasar.Dark.set(" + {"light": "false", "dark": "true"}.get(e.value, "'auto'") + ")")

    async def change_zoom(e) -> None:
        ui_zoom.set_zoom(e.value)
        await asyncio.sleep(1.2)  # la fenêtre applique le réglage dans la seconde ; on affiche ce qu'elle a répondu
        status.set_text(ui_zoom.status())

    with card("Apparence", "palette"):
        with row("Votre nom", "Utilisé par l'IA (« rédige pour Marie ») et pour la signature par défaut quand vous n'en avez pas écrit.", "220px"):
            ui.input(value=config.user_name(), placeholder="ex : Marie Dupont",
                     on_change=lambda e: db.kv_set("user_name", (e.value or "").strip())).props("outlined dense").classes("w-full").mark("user-name")
        with row("Langue de l'interface", "Le contenu de vos mails n'est jamais traduit automatiquement. Les résumés de l'IA suivent la langue choisie.", "220px"):
            ui.select({"auto": "Automatique (langue du système)", **i18n.AVAILABLE}, value=i18n.setting(),
                      on_change=change_language).props("outlined dense").classes("w-full")
        with row("Thème", "", "220px"):
            ui.select({"auto": "Automatique (suit le système)", "light": "Clair", "dark": "Sombre"}, value=db.kv_get("theme") or "auto",
                      on_change=change_theme).props("outlined dense").classes("w-full")
        with row("Zoom de l'interface", "Réduire le zoom affiche plus de choses à l'écran. Raccourcis : ⌘ + et ⌘ − (Ctrl sous Windows), ⌘ 0 pour revenir à 100 %.", "220px"):
            ui.select({z: ui_zoom.label(z) for z in ui_zoom.ZOOMS}, value=ui_zoom.zoom(),
                      on_change=change_zoom).props("outlined dense").classes("w-full").mark("ui-zoom")
        status = ui.label(ui_zoom.status()).classes("text-caption text-grey").style("padding:0 14px 8px")

    with card("Lecture des mails", "drafts"):
        def change_mail_scale(e) -> None:
            db.kv_set("mail_scale", str(int(e.value)))
            mail_scale.set_text(f"{int(e.value)} %")

        with row("Taille de lecture des mails", "Beaucoup de mails imposent un texte plus grand que l'application (12 pt, soit 16 px, au lieu de 14 px) : 90 % les ramène à peu près à la même taille. "
                 "Pris en compte à l'ouverture du message suivant.", "220px"):
            ui.slider(min=70, max=110, step=5, value=htmlmail.scale(), on_change=change_mail_scale).props("label dense").classes("col").mark("mail-scale")
            mail_scale = ui.label(f"{htmlmail.scale()} %").style("min-width:42px;text-align:right")
        with row("Ordre des messages d'une conversation", "S'applique à toutes les conversations, à l'ouverture suivante. Le résumé, les outils et les boutons de réponse restent en haut."):
            ui.toggle({"new": "Récent en haut", "old": "Ancien en haut"}, value=queries.thread_order(),
                      on_change=lambda e: db.kv_set("thread_order", e.value)).props("no-caps dense unelevated").mark("thread-order")
        with row("Regrouper les mails en conversations", "Un seul élément par échange (avec le nombre de messages), les messages envoyés inclus."):
            ui.switch().props("dense").bind_value(f, "CONVERSATIONS")
        with row("Résumer automatiquement les conversations", "Éteint : plus de carte « Résumé de la conversation » à l'ouverture d'une conversation, et plus d'appel à l'IA pour la produire. "
                 "Le bouton « Résumer la conversation » reste disponible à la demande. Les résumés des mails dans la liste ne changent pas."):
            ui.switch(value=ui_zoom.thread_summary(), on_change=lambda e: ui_zoom.set_thread_summary(bool(e.value))).props("dense").mark("thread-summary-switch")
        with row("Afficher le résumé IA en haut du message", "Éteint : plus de carte « Résumé IA » (ni « Classé : … ») au-dessus d'un message ouvert. Le résumé reste affiché sous chaque mail dans la liste."):
            ui.switch(value=ui_zoom.message_summary(), on_change=lambda e: ui_zoom.set_message_summary(bool(e.value))).props("dense").mark("msg-summary-switch")
        with row("Liste de mails compacte", "Une ligne par mail : expéditeur, objet et date, sans résumé de l'IA ni pastilles (sauf « Urgent »). Les actions apparaissent au survol."):
            ui.switch(value=ui_zoom.compact(), on_change=lambda e: ui_zoom.set_compact(bool(e.value))).props("dense").mark("density-switch")

    with card("Envoi", "send"):
        with row("Délai pour annuler un envoi", "Après « Envoyer », le message attend ce délai : le bouton « Annuler » le rappelle comme brouillon.", "220px"):
            ui.select({0: "Aucun (envoi immédiat)", 5: "5 secondes", 10: "10 secondes", 20: "20 secondes", 30: "30 secondes"},
                      value=min((0, 5, 10, 20, 30), key=lambda v: abs(v - outgoing.undo_delay())),
                      on_change=lambda e: db.kv_set("undo_delay", str(e.value))).props("outlined dense").classes("w-full")

        with row("Demander confirmation à chaque envoi", "Éteint : « Envoyer » part tout de suite (le bouton « Annuler » reste disponible pendant le délai) et une fenêtre n'apparaît que s'il y a un souci. "
                 "Allumé : la fenêtre complète s'ouvre à chaque envoi (moment, rappel, accusé de réception)."):
            ui.switch(value=(db.kv_get("send_confirm_each") or "0") == "1", on_change=lambda e: db.kv_set("send_confirm_each", "1" if e.value else "0")).props("dense").mark("send-confirm-each")
        with row("Me rappeler si je n'ai pas de réponse", "Proposé d'office à chaque envoi (vous pouvez le changer dans la fenêtre d'envoi). Sans réponse du destinataire après ce délai, "
                 "le message apparaît dans « À relancer », avec un bouton qui prépare un brouillon de relance (jamais envoyé tout seul).", "220px"):
            ui.select({0: "Jamais", 2: "Après 2 jours", 3: "Après 3 jours", 5: "Après 5 jours", 7: "Après 1 semaine", 14: "Après 2 semaines"},
                      value=outgoing.followup_default(), on_change=lambda e: db.kv_set("followup_default", str(e.value))).props("outlined dense").classes("w-full").mark("followup-default")
        with row("Pas de rappel pour mes réponses", "Un rappel par défaut ne concerne alors que les nouveaux messages et les transferts."):
            ui.switch(value=outgoing.followup_skip_replies(), on_change=lambda e: db.kv_set("followup_skip_replies", "1" if e.value else "0")).props("dense").mark("followup-skip-replies")
        with row("Pas de rappel pour les messages internes", "Quand tous les destinataires sont du même domaine que l'une de mes boîtes. Les adresses « ne pas répondre » sont toujours exclues."):
            ui.switch(value=outgoing.followup_skip_internal(), on_change=lambda e: db.kv_set("followup_skip_internal", "1" if e.value else "0")).props("dense").mark("followup-skip-internal")

    with card("Signature", "draw"):
        with row("Ajouter ma signature à mes messages et à mes réponses"):
            ui.switch().props("dense").bind_value(f, "SIG_ON")
        with row():
            make_editor(f["SIG_HTML"], lambda e: f.__setitem__("SIG_HTML", e.value or ""), "110px", source=True)
            ui.label("Mise en forme libre (police, couleurs, liens, image de logo…). Elle est insérée dans l'éditeur, où vous pouvez la modifier.").classes("text-caption text-grey")
        with row("Signature de Noël en décembre", "Utilise automatiquement le modèle choisi ci-dessous pendant tout le mois de décembre."):
            ui.switch(value=compose.christmas_auto(), on_change=lambda e: db.kv_set("sig_xmas_auto", "1" if e.value else "0")).props("dense").mark("sig-xmas-auto")
        with row("Modèle utilisé en décembre", "", "220px"):
            xmas = ui.select({k: v[0] for k, v in compose.all_models().items()}, value=compose.christmas_model() or None,
                             on_change=lambda e: e.value and db.kv_set("sig_xmas_model", e.value)).props("outlined dense").classes("w-full").mark("sig-xmas-model")

        def models_changed() -> None:
            xmas.set_options({k: v[0] for k, v in compose.all_models().items()}, value=compose.christmas_model() or None)

        with row("Mes modèles de signature", "À la rédaction, le bouton « Modèle de signature » permet d'en choisir un autre, ou de revenir à la vôtre, message par message (réponses et transferts compris)."):
            ui.button("Gérer…", icon="celebration", on_click=lambda: signature_models_dialog(None, models_changed)).props("outline no-caps dense").mark("sig-models-open")

    with card("Météo, flux et mascotte", "widgets"):
        with row():
            weather_settings()
            feed_settings()
            pet_settings()


def _tab_dos(cfgs, dlg, on_folders) -> None:
    """Onglet « Dossiers »."""
    page_title("Dossiers")
    ui.label("Choisissez les dossiers affichés dans l'application, boîte par boîte :").classes("text-caption text-grey")

    async def open_folders(a: str) -> None:
        dlg.close()
        await on_folders(a)

    with ui.row().classes("gap-2"):
        for k, c in cfgs.items():
            ui.button(f"Dossiers de {c.label}…", icon="folder_open", on_click=lambda _, a=k: open_folders(a)).props("outline no-caps dense")
    def reset_order() -> None:
        folder_order.reset_all()
        ui.notify("Dossiers remis dans l'ordre alphabétique.", type="positive")
        ui.navigate.reload()

    ui.button("Remettre les dossiers dans l'ordre alphabétique", icon="sort_by_alpha", on_click=reset_order).props("outline no-caps dense").classes("q-mt-sm").mark("folder-order-reset")
    ui.label("Dans la colonne de gauche, glissez un dossier avant ou après un autre dossier du même niveau pour le ranger comme vous voulez.").classes("text-caption text-grey")
    ui.switch("Chercher aussi sur le serveur de messagerie", value=sync.server_search_on(),
              on_change=lambda e: db.kv_set("server_search", "1" if e.value else "0")).props("dense").classes("q-mt-md").mark("server-search")
    ui.label("Une recherche regarde d'abord les mails copiés dans l'application, puis interroge aussi votre messagerie (Exchange, IMAP) pour retrouver des "
             "mails plus anciens que ceux gardés ici. Les mots cherchés ne sont envoyés qu'à votre propre serveur, jamais à l'IA. Les mails trouvés sont "
             "ajoutés à la liste, leur texte est chargé quand vous les ouvrez.").classes("text-caption text-grey")


def _tab_ia(f) -> None:
    """Onglet « Intelligence artificielle »."""
    page_title("Intelligence artificielle")
    ui.switch("Activer les fonctions IA (résumés, tri, brouillons, brief)").bind_value(f, "AI_ENABLED")
    if not config.ai_has_key():
        ui.label("Aucune clé d'API n'est enregistrée : les fonctions IA restent masquées. Elles apparaissent dès que vous ajoutez une clé ci-dessous "
                 "(Claude ou 1min.AI), puis « Enregistrer ».").classes("text-caption text-negative")
    ui.label("Désactivées : plus aucun envoi à un fournisseur d\'IA, et les éléments IA disparaissent de l'écran.").classes("text-caption text-grey")
    if apple_writer.supported():
        ui.switch("Boutons Apple Intelligence dans la rédaction (corriger, reformuler)", value=apple_writer.enabled(),
                  on_change=lambda e: db.kv_set("apple_writer", "1" if e.value else "0")).mark("apple-writer-switch")
        ui.label("Apple Intelligence tourne sur ce Mac : gratuit, rien n'est envoyé, et ces boutons restent disponibles même si les fonctions IA ci-dessus sont désactivées "
                 "ou sans clé. Il faut l'activer dans Réglages Système › Apple Intelligence et Siri.").classes("text-caption text-grey")
    with ui.row().classes("w-full items-center no-wrap gap-2"):
        ui.switch("Notification pour les mails urgents, les messages à revoir et les relances", value=notify.enabled(),
                  on_change=lambda e: db.kv_set("notify_urgent", "1" if e.value else "0")).classes("col")
        ui.button("Tester", icon="notifications", on_click=lambda: ui.notify(
            "Notification envoyée." if notify.send("Velora", "Voici à quoi ressemblera une notification.") else
            "Les notifications ne sont pas encore prises en charge sur ce système.", type="positive")).props("outline dense no-caps")
    ui.label("Fournisseur d'IA").classes("text-caption q-mt-sm")
    ui.toggle(config.PROVIDERS, value=f["AI_PROVIDER"]).bind_value(f, "AI_PROVIDER").props("no-caps unelevated")
    ui.label("Fournisseur utilisé par toutes les fonctions IA, sauf celles que vous réglez séparément plus bas.").classes("text-caption text-grey")
    ui.input("Clé API Claude", password=True, password_toggle_button=True,
             placeholder=state(bool(config.env("ANTHROPIC_API_KEY")))).bind_value(f, "ANTHROPIC_API_KEY").props("outlined dense stack-label").classes("w-full")
    ui.input("Clé API 1min.AI", password=True, password_toggle_button=True,
             placeholder=state(bool(config.env("ONEMIN_API_KEY")))).bind_value(f, "ONEMIN_API_KEY").props("outlined dense stack-label").classes("w-full")
    model_selects: list = []
    oai_selects: list = []

    def known_oai() -> list[str]:
        return sorted({*oaicompat.known_models(), config.OAI_DEFAULT_MODEL, *(f[f"MODEL2_{t}"] for t in config.TASKS if f[f"MODEL2_{t}"])})

    def known_ids() -> list[str]:
        try:
            ids = json.loads(db.kv_get("onemin_models") or "{}").get("ids") or []
        except ValueError:
            ids = []
        return sorted({*ids, config.ONEMIN_DEFAULT_MODEL, *(f[f"MODEL1_{t}"] for t in config.TASKS if f[f"MODEL1_{t}"])})

    async def test_onemin() -> None:
        key = (f["ONEMIN_API_KEY"] or "").strip()
        ok, msg = await run.io_bound(onemin.test, key)  # essai avec la clé saisie (sinon l'enregistrée), sans l'enregistrer
        ui.notify(msg, type="positive" if ok else "negative", multi_line=True)
        if ok:
            for s in model_selects:
                s.set_options(known_ids())

    with ui.row().classes("items-center gap-2"):
        ui.button("Tester 1min.AI et charger ses modèles", icon="bolt", on_click=test_onemin).props("outline dense no-caps")
        ui.button("Obtenir une clé (1min.ai)", icon="open_in_new",
                  on_click=lambda: ui.navigate.to("https://app.1min.ai/api", new_tab=True)).props("flat dense no-caps size=sm")
    ui.label("1min.AI donne aussi accès à Claude et à Gemini (modèles « us.anthropic… », « gemini… »). Les photos et documents numérisés sont "
             "envoyés à 1min.AI (stockage chez eux) pour être lus. La consommation se déduit de vos crédits 1min.AI ; elle n'entre pas dans "
             "le budget en euros ci-dessous. Limite : 60 requêtes par minute.").classes("text-caption text-grey")
    ui.label("Compatible OpenAI").classes("text-caption q-mt-sm")
    ui.label("OpenAI, mais aussi Mistral, Azure OpenAI, OpenRouter ou un serveur de votre réseau (Ollama…) : tout service qui parle le format d'OpenAI. "
             "Laissez l'adresse vide pour OpenAI.").classes("text-caption text-grey")
    ui.input("Adresse du service", placeholder=config.OAI_DEFAULT_URL).bind_value(f, "OAI_BASE_URL").props("outlined dense stack-label").classes("w-full").mark("oai-url")
    ui.input("Clé API du service", password=True, password_toggle_button=True,
             placeholder=state(bool(config.env("OAI_API_KEY")))).bind_value(f, "OAI_API_KEY").props("outlined dense stack-label").classes("w-full").mark("oai-key")
    with ui.row().classes("w-full items-center no-wrap gap-2"):
        ui.select({"auto": "Lit les images : automatique", "1": "Lit les images : oui", "0": "Lit les images : non"}).bind_value(f, "OAI_VISION").props(
            "outlined dense options-dense").classes("col")
        ui.number("Tarif entrée ($ / million de jetons)", min=0, step=0.1, precision=3).bind_value(f, "OAI_PRICE_IN").props("outlined dense").classes("col")
        ui.number("Tarif sortie ($ / million)", min=0, step=0.1, precision=3).bind_value(f, "OAI_PRICE_OUT").props("outlined dense").classes("col")
    ui.label("Tarifs facultatifs : pour OpenAI, ceux du modèle sont connus ; pour un autre service, saisissez les vôtres pour suivre le coût en euros (sinon seuls les jetons sont comptés). "
             "Un service sans adresse en https:// n'est accepté que sur votre réseau local.").classes("text-caption text-grey")

    async def test_oai() -> None:
        key, url = (f["OAI_API_KEY"] or "").strip() or config.env("OAI_API_KEY"), (f["OAI_BASE_URL"] or "").strip()
        ok, msg = await run.io_bound(oaicompat.test, key, url)  # essai avec ce qui est saisi, sans l'enregistrer
        ui.notify(msg, type="positive" if ok else "negative", multi_line=True)
        if ok:
            for s in oai_selects:
                s.set_options(known_oai())
    with ui.row().classes("items-center gap-2"):
        ui.button("Tester et charger les modèles", icon="bolt", on_click=test_oai).props("outline dense no-caps").mark("oai-test")
        ui.button("Obtenir une clé OpenAI", icon="open_in_new",
                  on_click=lambda: ui.navigate.to("https://platform.openai.com/api-keys", new_tab=True)).props("flat dense no-caps size=sm")
    ui.label("Le texte de vos mails est envoyé à ce service : vérifiez ses conditions (confidentialité, lieu d'hébergement, utilisation des données). "
             "L'abonnement ChatGPT ne donne pas de clé : il faut un compte API (platform.openai.com).").classes("text-caption text-grey")
    ui.switch("Si le fournisseur choisi est en panne ou sans crédit, essayer l'autre").bind_value(f, "AI_FALLBACK")
    ui.select(["neutre", "chaleureux", "très formel", "bref et direct", "ferme"], label="Ton par défaut des brouillons IA",
              value=db.kv_get("ai_tone") or "neutre", on_change=lambda e: db.kv_set("ai_tone", e.value or "neutre")
              ).props("outlined dense").classes("w-full q-mt-sm")
    ui.label("Fournisseur et modèle par tâche").classes("text-caption q-mt-sm")
    prov_opts = {"default": "Fournisseur général", **config.PROVIDERS}
    for task, name in config.TASKS.items():
        with ui.row().classes("w-full items-center no-wrap gap-2"):
            ui.select(prov_opts, label=name).bind_value(f, f"PROVIDER_{task}").props("outlined dense options-dense").style("width:210px")
            ui.select(config.MODEL_CHOICES, label="Modèle Claude").bind_value(f, f"MODEL_{task}").props("outlined dense options-dense").classes("col")
            sel = ui.select(known_ids(), label="Modèle 1min.AI", with_input=True, new_value_mode="add-unique").bind_value(
                f, f"MODEL1_{task}").props("outlined dense options-dense").classes("col")
            model_selects.append(sel)
            sel2 = ui.select(known_oai(), label="Modèle compatible OpenAI", with_input=True, new_value_mode="add-unique").bind_value(
                f, f"MODEL2_{task}").props("outlined dense options-dense").classes("col")
            oai_selects.append(sel2)
    ui.label("Analyse par boîte (uniquement la boîte de réception)").classes("text-caption q-mt-sm")
    ui.label("L'analyse IA se règle boîte par boîte : bouton « Modifier » de la boîte concernée.").classes("text-caption text-grey")
    ui.label("Quels mails analyser automatiquement ?").classes("text-caption q-mt-sm")
    ui.switch("Seulement les mails non lus").bind_value(f, "AI_UNREAD_ONLY")
    ui.number("Ignorer les mails de plus de … jours (0 = aucune limite)", min=0, max=3650, step=1, precision=0).bind_value(f, "AI_MAX_AGE_DAYS").props("outlined dense").classes("w-full")
    ui.label("Les autres mails restent analysables à la demande (bouton « Analyser ce message »).").classes("text-caption text-grey")
    ui.number("Texte d'un mail envoyé à l'IA pour l'analyse (caractères, 500 à 6000)", min=500, max=6000, step=100, precision=0).bind_value(f, "AI_BODY_LIMIT").props(
        "outlined dense").classes("w-full q-mt-sm").mark("ai-body-limit")
    ui.label("Le début d'un message suffit à le classer et à le résumer. Un texte long (newsletter) coûtait trois à quatre fois un mail ordinaire : 2000 caractères "
             "(valeur par défaut) réduisent ce coût sans changer le tri des mails courts. Ne concerne que l'analyse automatique, pas les brouillons de réponse.").classes("text-caption text-grey")
    ui_aishare.settings()


def _tab_prm(f, host) -> None:
    """Onglet « Consignes de l'IA »."""
    page_title("Consignes de l'IA")
    if not config.ai_enabled():
        return ui.label("Ces consignes règlent le travail de l'IA. Elles apparaissent dès que les fonctions IA sont actives : ajoutez une clé d'API dans "
                        "l'onglet « Intelligence artificielle ».").classes("text-caption text-grey")
    with card("Consignes données à l'IA", "tune", padded=True):
        with ui.column().classes("w-full gap-1"):
            ui.label("Vous décidez des critères. Le format des réponses de l'IA est géré par l'application, pour que rien ne casse.").classes("text-caption text-grey")
            accounts = config.load_accounts()
            if len(accounts) > 1:
                def set_brief(k: str, on: bool) -> None:
                    off = queries.brief_off() - {k} if on else queries.brief_off() | {k}
                    db.kv_set("brief_off", json.dumps(sorted(off)))
                    db.kv_set("brief:sig", "")  # le brief est réécrit avec les boîtes retenues
                ui.label("Boîtes prises en compte dans le brief du jour").classes("text-subtitle2 q-mt-sm").style("font-weight:700")
                for k, acc in accounts.items():
                    ui.switch(acc.label, value=k not in queries.brief_off(), on_change=lambda e, k=k: set_brief(k, e.value)).props("dense").mark(f"brief-account-{k}")
                ui.label("Une boîte décochée reste visible partout ailleurs ; seul le brief du jour (liste, synthèse et résumé quotidien) l'ignore.").classes("text-caption text-grey")
            boxes: dict = {}
            for key, title, hint in (
                    ("analyze", "Tri et résumé des mails reçus", ""),
                    ("brief", "Brief du jour : quoi mettre en priorité", ""),
                    ("draft", "Style des réponses et des nouveaux mails", ""),
                    ("rules", "Mes règles personnelles (tri, brief et réponses)",
                     "ex : Un mail de mon banquier est toujours urgent.\nLes messages de Dupont sans question sont de l'information.")):
                boxes[key] = ui.textarea(title, placeholder=hint).bind_value(f, f"P_{key}").props("outlined autogrow stack-label").classes("w-full q-mt-sm")
                ui.button("Rétablir l'origine", icon="restart_alt",
                          on_click=lambda _, k=key: boxes[k].set_value(ai.default_text(k))).props("flat dense no-caps size=sm")

            with db.conn() as c:
                recent = {r["id"]: f"{(r['sender_name'] or r['sender'])[:22]} — {r['subject'][:42]}" for r in c.execute(
                    f"SELECT id, sender, sender_name, subject FROM messages WHERE folder='INBOX' AND {queries.enabled_sql()} ORDER BY is_read ASC, date DESC LIMIT 12")}
            ui.label("Essayer ces consignes avant de les enregistrer").classes("text-caption q-mt-md")
            f["TEST_MAIL"] = next(iter(recent), None)
            ui.select(recent, label="Mail d'essai").bind_value(f, "TEST_MAIL").props("outlined dense options-dense stack-label").classes("w-full")

            async def test_prompts() -> None:
                m = queries.get_message(f["TEST_MAIL"]) if f["TEST_MAIL"] else None
                if not m:
                    return ui.notify("Aucun mail à essayer.", type="warning")
                ui.notify("Essai en cours…")
                try:
                    d = await run.io_bound(ai.test_analyze, m, f["P_analyze"], f["P_rules"])
                except ai.AIError as e:
                    return ui.notify(str(e), type="negative")
                with host, ui.dialog() as td, ui.card().style("width:860px;max-width:96vw"):
                    ui.label("Essai de vos consignes").classes("text-h6")
                    ui.label(f"Mail : {m['subject']}").classes("text-caption text-grey")
                    ui.label(d["summary"]).classes("q-mt-sm")
                    ui.label(f"Catégorie : {CAT.get(d['category'], d['category'])} · Priorité : {d['priority']} · "
                             f"Réponse attendue : {'oui' if d['needs_reply'] else 'non'}").classes("text-body2")
                    ui.label("Suggestion : " + d["suggested"]).classes("text-body2")
                    ui.label("Rien n'est enregistré : c'est un simple essai.").classes("text-caption text-grey")
                    ui.button("Fermer", on_click=td.close).props("flat no-caps")
                td.open()

            async def reanalyze() -> None:
                n = queries.reanalyze_count()
                pin, pout = aipolicy.price_per_million(config.model("ANALYZE"))
                cost = n * (1500 * pin + 150 * pout) / 1_000_000
                with host, ui.dialog() as rd, ui.card().classes("w-[460px] max-w-full"):
                    ui.label(f"Réanalyser {n} mail(s) avec vos consignes enregistrées ?").classes("text-subtitle1")
                    ui.label(f"Coût estimé : environ {cost:.2f} $ ({config.model('ANALYZE')}). L'analyse se fait en arrière-plan.").classes("text-caption text-grey")
                    ui.label("Enregistrez d'abord vos consignes : seules les consignes enregistrées sont utilisées.").classes("text-caption text-grey")
                    with ui.row().classes("justify-end w-full"):
                        ui.button("Annuler", on_click=lambda: rd.submit(False)).props("flat no-caps")
                        ui.button("Réanalyser", on_click=lambda: rd.submit(True)).props("unelevated no-caps color=primary")
                if n and await rd:
                    queries.reanalyze_reset()
                    ui.notify(f"{n} mails remis en file d'attente.", type="positive")

            with ui.row().classes("gap-2 q-mt-sm"):
                ui.button("Essayer", icon="science", on_click=test_prompts).props("outline no-caps dense")
                ui.button("Réanalyser les mails…", icon="refresh", on_click=reanalyze).props("outline no-caps dense")


def _tab_rules(cfgs, host) -> None:
    """Onglet « Règles de tri automatiques »."""
    from mailia import rules as rules_mod
    page_title("Règles de tri automatiques")
    ui.label("Écrivez une règle comme vous la diriez à un assistant. L'IA la traduit une seule fois en règle précise, que vous vérifiez avant de "
             "l'enregistrer. Ensuite elle s'applique sans IA, aux nouveaux mails seulement : marquer comme lu, déplacer vers un dossier existant, "
             "épingler. Aucune règle ne supprime de mail.").classes("text-caption text-grey")

    with card("Mes règles", "rule", padded=True):
        @ui.refreshable
        def rules_list() -> None:
            rs = rules_mod.list_rules()
            if not rs:
                ui.label("Aucune règle pour l'instant.").classes("rmeta")
            for r in rs:
                with ui.card().classes("w-full").props("flat bordered"):
                    ui.label(f"« {r['text']} »").style("font-weight:600")
                    ui.label(rules_mod.describe(r["spec"])).classes("text-body2")
                    with ui.row().classes("w-full items-center no-wrap gap-2"):
                        ui.switch("Active", value=bool(r["active"]), on_change=lambda e, i=r["id"]: rules_mod.set_active(i, bool(e.value))).props("dense")
                        ui.label(f"appliquée {r['hits']} fois").classes("rmeta col")

                        async def backlog(r=r) -> None:
                            n = await run.io_bound(rules_mod.preview_count, r["spec"], 500)
                            if not n:
                                return ui.notify("Aucun mail déjà présent ne correspond à cette règle.")
                            with host, ui.dialog() as cd, ui.card().style("width:480px;max-width:96vw"):
                                ui.label(f"Appliquer cette règle à {n} mail(s) déjà présent(s) ?").classes("text-h6")
                                ui.label(rules_mod.describe(r["spec"])).classes("text-body2")
                                with ui.row().classes("justify-end w-full gap-2"):
                                    ui.button("Annuler", on_click=lambda: cd.submit(False)).props("flat no-caps")
                                    ui.button("Appliquer", on_click=lambda: cd.submit(True)).props("unelevated no-caps color=primary")
                            if await cd:
                                done = await run.io_bound(rules_mod.apply_existing, r["id"])
                                ui.notify(f"Règle appliquée à {done} mail(s).", type="positive")
                                rules_list.refresh()

                        ui.button("Appliquer aux mails existants", icon="playlist_add_check", on_click=backlog).props("flat dense no-caps size=sm")
                        ui.button(icon="delete_outline", on_click=lambda _, i=r["id"]: (rules_mod.delete(i), rules_list.refresh())).props(
                            "flat dense round color=negative").tooltip("Supprimer la règle")

        rules_list()
        if not config.ai_enabled():
            ui.label("Créer une règle passe par l'IA, qui traduit votre phrase en règle précise. Ajoutez une clé d'API dans l'onglet « Intelligence artificielle » "
                     "pour l'activer.").classes("text-caption text-grey q-mt-md")
        else:
            ui.label("Nouvelle règle").classes("text-subtitle2 q-mt-md")
            rule_text = ui.textarea(placeholder="ex : Les newsletters de BUT, je les marque comme lues et je les range dans Archive").props(
                "outlined autogrow stack-label").classes("w-full")
            proposal = ui.column().classes("w-full gap-1")

            async def rule_interpret() -> None:
                if not config.ai_enabled():
                    return ui.notify("Activez d'abord les fonctions IA.", type="warning")
                if not (rule_text.value or "").strip():
                    return
                proposal.clear()
                with proposal:
                    ui.spinner(size="20px")
                try:
                    spec = await run.io_bound(rules_mod.interpret, rule_text.value)
                except ai.AIError as e:
                    proposal.clear()
                    with proposal:
                        ui.label(str(e)).classes("text-negative")
                    return
                n = await run.io_bound(rules_mod.preview_count, spec)
                proposal.clear()
                with proposal:
                    with ui.element("div").classes("aicard"):
                        ui.label("✦ Voici comment j'ai compris la règle").classes("tag")
                        ui.label(rules_mod.describe(spec)).classes("q-mt-xs").style("font-weight:600")
                        if spec["note"]:
                            ui.label("Remarque : " + spec["note"]).classes("sub")
                        ui.label(f"Parmi vos mails récents, {n} auraient été concernés.").classes("sub")
                        with ui.row().classes("gap-2 q-mt-sm"):
                            def keep() -> None:
                                rules_mod.save(rule_text.value, spec)
                                rule_text.set_value("")
                                proposal.clear()
                                rules_list.refresh()
                                ui.notify("Règle enregistrée : elle s'applique aux nouveaux mails.", type="positive")
                            ui.button("Enregistrer cette règle", icon="check", on_click=keep).props("unelevated no-caps dense color=primary")
                            ui.button("Annuler", on_click=proposal.clear).props("flat no-caps dense")

            ui.button("✦ Interpréter la règle", on_click=rule_interpret).props("outline no-caps color=primary")

    with card("Règles définies sur le serveur Exchange", "dns", padded=True):
        ews_rules = {k: c.label for k, c in cfgs.items() if c.kind == "ews" and c.password}
        if ews_rules:
            ui.label("Ce sont les règles d'Outlook, appliquées par le serveur même quand l'appli est fermée. Elles s'affichent ici en lecture seule : "
                     "pour les créer, les tester et les modifier, ouvrez la vue « Règles de tri » dans la colonne de gauche.").classes("text-caption text-grey")
            srv = ui.column().classes("w-full gap-2")

            async def srv_load(acct: str) -> None:
                srv.clear()
                with srv:
                    ui.spinner(size="20px")
                try:
                    rows = await run.io_bound(sync.exchange_rules, acct)
                except Exception as e:
                    srv.clear()
                    with srv:
                        ui.label(f"Lecture impossible : {e}").classes("text-negative")
                    return
                srv.clear()
                with srv:
                    if not rows:
                        ui.label("Aucune règle sur ce serveur.").classes("rmeta")
                    for r in rows:
                        with ui.card().classes("w-full").props("flat bordered"):
                            with ui.row().classes("items-center no-wrap gap-2 w-full"):
                                ui.label(r["name"]).style("font-weight:600").classes("col")
                                ui.label("active" if r["enabled"] else "désactivée").classes("badge" + ("" if r["enabled"] else " p3"))
                            if r["if"] or r["then"]:
                                txt = "Si " + (" ET ".join(r["if"]) or "tout message") + " → " + (", ".join(r["then"]) or "aucune action") + "."
                                if r["except"]:
                                    txt += " Sauf si " + " OU ".join(r["except"]) + "."
                                ui.label(txt).classes("text-body2")
                            if r["unsupported"]:
                                ui.label("Cette règle n'est pas entièrement lisible depuis l'appli ou comporte une erreur : vérifiez-la dans Outlook.").classes("rmeta")

            with ui.row().classes("items-center gap-2"):
                if len(ews_rules) > 1:
                    srv_acct = ui.select(ews_rules, value=next(iter(ews_rules)), label="Boîte").props("outlined dense stack-label")
                    ui.button("Afficher", icon="visibility", on_click=lambda: srv_load(srv_acct.value)).props("outline no-caps dense color=primary")
                else:
                    ui.button("Afficher les règles du serveur", icon="visibility", on_click=lambda: srv_load(next(iter(ews_rules)))).props(
                        "outline no-caps dense color=primary")
        else:
            ui.label("Disponible pour les boîtes Exchange configurées.").classes("text-caption text-grey")


def _tab_abs(cfgs, host, tabs) -> None:
    """Onglet « Absence (Exchange) »."""
    page_title("Réponse automatique d'absence")
    ews = {k: c.label for k, c in cfgs.items() if c.kind == "ews" and c.password}
    if not ews:
        ui.label("Disponible pour les boîtes Exchange configurées.").classes("text-caption text-grey")
    else:
        oof = {"acct": next(iter(ews)), "state": "Disabled", "audience": "All", "start": "", "end": "", "internal": "", "external": "", "loaded": False}
        ui.label("Ces réglages sont ceux du serveur Exchange : ils s'appliquent aussi dans Outlook. Ils s'enregistrent avec leur propre bouton.").classes("text-caption text-grey")
        sel_acct = ui.select(ews, value=oof["acct"], label="Boîte").props("outlined dense stack-label").classes("w-full").bind_value(oof, "acct")
        ui.select({"Disabled": "Désactivée", "Enabled": "Activée maintenant", "Scheduled": "Programmée (de … à …)"}, label="Réponse d'absence"
                       ).props("outlined dense stack-label").classes("w-full").bind_value(oof, "state")
        with ui.row().classes("w-full no-wrap gap-2"):
            ui.input("Du").props("outlined dense stack-label type=datetime-local").classes("col").bind_value(oof, "start")
            ui.input("Au").props("outlined dense stack-label type=datetime-local").classes("col").bind_value(oof, "end")
        ui.select({"All": "Tous les expéditeurs", "Known": "Mes contacts seulement", "None": "Mon organisation seulement"},
                  label="Répondre aux expéditeurs externes").props("outlined dense stack-label").classes("w-full").bind_value(oof, "audience")
        ui.textarea("Message pour les collègues (interne)").props("outlined autogrow stack-label").classes("w-full").bind_value(oof, "internal")
        ui.textarea("Message pour les personnes extérieures").props("outlined autogrow stack-label").classes("w-full").bind_value(oof, "external")
        oof_msg = ui.label().classes("text-body2")

        async def oof_load() -> None:
            oof_msg.set_text("Lecture sur le serveur…")
            try:
                r = await run.io_bound(sync.oof_get, oof["acct"])
            except Exception as e:
                return oof_msg.set_text(f"Lecture impossible : {friendly_error(e)}")
            plain = lambda h: re.sub(r"\n{3,}", "\n\n", html_to_text(h or "")).strip()
            oof.update(state=r["state"], audience=r["audience"], start=r["start"], end=r["end"],
                       internal=plain(r["internal"]), external=plain(r["external"]), loaded=True)
            oof_msg.set_text("")

        async def oof_save() -> None:
            if not oof["loaded"]:
                return ui.notify("Lisez d'abord les réglages actuels du serveur.", type="warning")
            if oof["state"] != "Disabled":
                if not (oof["internal"].strip() and oof["external"].strip()):
                    return ui.notify("Les deux messages (interne et externe) sont nécessaires.", type="warning")
                with host, ui.dialog() as cd, ui.card().style("width:480px;max-width:96vw"):
                    ui.label("Activer la réponse d'absence ?").classes("text-h6")
                    ui.label("Les personnes qui vous écrivent recevront cette réponse automatique, depuis le serveur, même quand l'application est fermée.").classes("text-body2")
                    with ui.row().classes("justify-end w-full gap-2"):
                        ui.button("Annuler", on_click=lambda: cd.submit(False)).props("flat no-caps")
                        ui.button("Enregistrer", on_click=lambda: cd.submit(True)).props("unelevated no-caps color=primary")
                if not await cd:
                    return
            html_of = lambda t: "<body>" + html.escape(t).replace("\n", "<br>") + "</body>" if t.strip() else ""
            try:
                await run.io_bound(lambda: sync.oof_set(
                    oof["acct"], state=oof["state"], audience=oof["audience"],
                    start=datetime.fromisoformat(oof["start"]) if oof["start"] else None,
                    end=datetime.fromisoformat(oof["end"]) if oof["end"] else None,
                    internal=html_of(oof["internal"]), external=html_of(oof["external"])))
            except Exception as e:
                return ui.notify(f"Enregistrement impossible : {friendly_error(e)}", type="negative", multi_line=True)
            ui.notify("Réponse d'absence enregistrée sur le serveur", type="positive")

        with ui.row().classes("gap-2"):
            ui.button("Relire depuis le serveur", icon="sync", on_click=oof_load).props("outline no-caps dense")
            ui.button("Enregistrer l'absence", icon="save", on_click=oof_save).props("unelevated no-caps dense color=primary")
        sel_acct.on_value_change(lambda e: oof_load())
        tabs.on_value_change(lambda e: oof_load() if (e.value == "abs" and not oof["loaded"]) else None)


def _tab_cal() -> None:
    """Onglet « Agenda »."""
    page_title("Agenda")
    ui.label("Où l'appli ajoute vos rendez-vous (bouton « agenda » d'un message, invitations acceptées).").classes("text-caption text-grey")
    cal_state = {"backend": config.calendar_backend(), "cid": config.env("OAUTH_GOOGLE_CLIENT_ID"), "csec": "", "busy": False}

    def set_backend(e) -> None:
        config.write_env({"CALENDAR_BACKEND": e.value})
        ui.notify("Agenda : " + ("Google Agenda" if e.value == "google" else "Exchange"), type="positive")
        google_box.set_visibility(e.value == "google")

    with card("Agenda utilisé", "event", padded=True):
        ui.toggle({"exchange": "Exchange", "google": "Google Agenda"}, value=cal_state["backend"], on_change=set_backend).props("no-caps unelevated")
        ui.label("Exchange : l'agenda de votre boîte Exchange (nécessite un compte Exchange). Google Agenda : fonctionne avec n'importe quelle boîte mail.").classes("text-caption text-grey")
        google_box = ui.column().classes("w-full gap-2 q-mt-sm")
        google_box.set_visibility(cal_state["backend"] == "google")
        with google_box:
            status = ui.label().style("font-weight:600")

            def refresh_status() -> None:
                status.set_text("✓ Google Agenda est connecté." if gcal.connected() else "Google Agenda n'est pas connecté.")

            refresh_status()
            ui.input("Identifiant client Google (ID client OAuth)").bind_value(cal_state, "cid").props("outlined dense stack-label").classes("w-full")
            ui.input("Secret client Google", password=True, password_toggle_button=True,
                     placeholder=state(bool(config.env("OAUTH_GOOGLE_CLIENT_SECRET")))).bind_value(cal_state, "csec").props("outlined dense stack-label").classes("w-full")

            async def connect_google() -> None:
                if cal_state["busy"]:
                    return
                cid = (cal_state["cid"] or "").strip()
                if not cid or not (cal_state["csec"].strip() or config.env("OAUTH_GOOGLE_CLIENT_SECRET")):
                    return ui.notify("Renseignez l'ID client et le secret client Google (voir l'aide ci-dessous).", type="warning")
                config.write_env({"OAUTH_GOOGLE_CLIENT_ID": cid, **({"OAUTH_GOOGLE_CLIENT_SECRET": cal_state["csec"].strip()} if cal_state["csec"].strip() else {})})
                cal_state["busy"] = True
                ui.notify("Le navigateur s'ouvre : autorisez l'accès à votre agenda, puis revenez ici.", multi_line=True)
                try:
                    await run.io_bound(gcal.connect)
                except Exception as e:
                    ui.notify(f"Connexion impossible : {e}", type="negative", multi_line=True)
                else:
                    ok, msg = await run.io_bound(gcal.test)
                    ui.notify(msg, type="positive" if ok else "negative", multi_line=True)
                finally:
                    cal_state["busy"] = False
                    cal_state["csec"] = ""
                    refresh_status()

            async def test_google() -> None:
                ok, msg = await run.io_bound(gcal.test)
                ui.notify(msg, type="positive" if ok else "negative", multi_line=True)

            def disconnect_google() -> None:
                gcal.disconnect()
                refresh_status()
                ui.notify("Google Agenda déconnecté.", type="positive")

            with ui.row().classes("gap-2"):
                ui.button("Connecter Google Agenda", icon="link", on_click=connect_google).props("unelevated no-caps color=primary")
                ui.button("Tester", icon="bolt", on_click=test_google).props("outline no-caps")
                ui.button("Déconnecter", icon="link_off", on_click=disconnect_google).props("flat no-caps")
            ui.label("Comment obtenir l'ID client (une fois, gratuit) : console.cloud.google.com › créer un projet › « API et services » › "
                     "activer « Google Calendar API » › « Écran de consentement OAuth » (type externe, vous comme utilisateur test) › « Identifiants » › "
                     "créer un « ID client OAuth » de type « Application de bureau ». Copiez l'ID et le secret ici. Tant que l'écran de consentement est en "
                     "mode « test », Google coupe la connexion après 7 jours : il suffit de reconnecter. La permission demandée est limitée aux "
                     "rendez-vous (« calendar.events »).").classes("text-caption text-grey")
            ui.button("Ouvrir la console Google Cloud", icon="open_in_new",
                      on_click=lambda: ui.navigate.to("https://console.cloud.google.com/apis/credentials", new_tab=True)).props("flat no-caps dense size=sm")


def _tab_stats(dlg=None, on_open=None) -> None:
    """Onglet « Statistiques » : mails reçus, lus et envoyés, par boîte et par période."""
    page_title("Statistiques")
    state = {"account": "", "period": "12m"}

    async def go(mid: str) -> None:
        if dlg:
            dlg.close()
        await on_open(mid)

    @ui.refreshable
    def body() -> None:
        s = stats.summary(state["account"], state["period"])
        with ui.row().classes("w-full gap-3 no-wrap"):
            for label, value, sub in (
                ("Reçus", f"{s['received']:,}".replace(",", " "), f"{s['per_day_received']:.1f} par jour en moyenne".replace(".", ",")),
                ("Lus", f"{round(100 * s['read'] / s['received']) if s['received'] else 0} %", f"{s['read']:,} sur {s['received']:,}".replace(",", " ")),
                ("Envoyés", f"{s['sent']:,}".replace(",", " "), f"{s['per_day_sent']:.1f} par jour en moyenne".replace(".", ",")),
            ):
                with ui.card().props("flat bordered").classes("col").style("padding:10px 14px"):
                    ui.label(label).classes("text-caption text-grey")
                    ui.label(value).style("font-size:22px;font-weight:700")
                    ui.label(sub).classes("text-caption text-grey")
        rt = stats.response_time("30j", state["account"])
        wait = stats.waiting(3, state["account"])
        with ui.row().classes("w-full gap-3 no-wrap q-mt-sm"):
            with ui.card().props("flat bordered").classes("col").style("padding:10px 14px"):
                ui.label("Temps de réponse habituel").classes("text-caption text-grey")
                ui.label(stats.hours_text(rt["median_hours"])).style("font-size:22px;font-weight:700").mark("stats-response-time")
                ui.label(f"médiane sur 30 jours · {rt['n']} réponse(s)" if rt["n"] else "pas encore de réponse mesurée").classes("text-caption text-grey")
            with ui.card().props("flat bordered").classes("col").style("padding:10px 14px"):
                ui.label("Sans réponse depuis plus de 3 jours").classes("text-caption text-grey")
                ui.label(f"{len(wait)} mail(s)" if config.ai_enabled() else "—").style("font-size:22px;font-weight:700").mark("stats-waiting")
                ui.label("mails que l'IA juge à répondre" if config.ai_enabled() else "demande l'IA pour repérer les mails à répondre").classes("text-caption text-grey")
        if wait:
            ui.label("Mails qui attendent une réponse").classes("text-caption text-grey q-mt-sm")
            for w in wait[:8]:
                with ui.row().classes("w-full items-center no-wrap gap-2").mark("stats-waiting-row"):
                    ui.label(w["sender"]).style("width:170px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap")
                    ui.label(w["subject"]).classes("col").style("overflow:hidden;text-overflow:ellipsis;white-space:nowrap")
                    ui.label(f"{w['days']} jours").classes("text-caption text-grey").style("width:70px;text-align:right")
                    if on_open:
                        ui.button("Ouvrir", on_click=lambda _, i=w["id"]: go(i)).props("flat dense no-caps size=sm color=primary")
            if len(wait) > 8:
                ui.label(f"… et {len(wait) - 8} autre(s), les plus récents.").classes("text-caption text-grey")
        top = max((max(r, e) for _, r, e in s["buckets"]), default=0) or 1
        with ui.row().classes("items-center gap-3 text-caption text-grey q-mt-sm"):
            ui.html("<span style='display:inline-block;width:10px;height:10px;border-radius:2px;background:var(--accent);margin-right:4px'></span>Reçus")
            ui.html("<span style='display:inline-block;width:10px;height:10px;border-radius:2px;background:#eb6834;margin-right:4px'></span>Envoyés")
        with ui.row().classes("items-end no-wrap gap-1").style("height:120px;overflow-x:auto;width:100%"):
            for label, r, e in s["buckets"]:
                with ui.column().classes("items-center no-wrap gap-0").style("min-width:" + ("22px" if len(s["buckets"]) > 20 else "34px")):
                    with ui.row().classes("items-end no-wrap gap-0").style("height:100px"):
                        ui.element("div").style(f"width:10px;height:{max(2, int(100 * r / top)) if r else 0}px;background:var(--accent);border-radius:2px 2px 0 0").tooltip(
                            f"{label} : {r} reçus")
                        ui.element("div").style(f"width:10px;height:{max(2, int(100 * e / top)) if e else 0}px;background:#eb6834;border-radius:2px 2px 0 0").tooltip(
                            f"{label} : {e} envoyés")
                    ui.label(label).classes("text-caption text-grey").style("font-size:10px")
        if s["accounts"]:
            with ui.row().classes("w-full items-center no-wrap gap-2 text-caption text-grey q-mt-sm"):
                ui.label("Boîte").classes("col")
                for t in ("Reçus", "Lus", "Envoyés"):
                    ui.label(t).style("min-width:80px;text-align:right")
            for name, rec, rd, snt in s["accounts"]:
                with ui.row().classes("w-full items-center no-wrap gap-2"):
                    ui.label(name).classes("col")
                    ui.label(f"{rec:,}".replace(",", " ")).style("min-width:80px;text-align:right")
                    ui.label(f"{round(100 * rd / rec) if rec else 0} %").style("min-width:80px;text-align:right")
                    ui.label(f"{snt:,}".replace(",", " ")).style("min-width:80px;text-align:right")
        ui.label("Chiffres calculés sur les mails gardés sur cet ordinateur (les mails supprimés ou jamais synchronisés ne comptent pas ; Corbeille, Courrier "
                 "indésirable et Brouillons sont exclus). « Lus » est l'état actuel : Velora ne sait pas quand un mail a été lu.").classes("text-caption text-grey")

    def choose(key: str, value: str) -> None:
        state[key] = value
        body.refresh()

    with ui.row().classes("items-center gap-3"):
        boxes = {"": "Toutes", **dict(stats.accounts())}
        ui.toggle(boxes, value="", on_change=lambda e: choose("account", e.value)).props("no-caps dense unelevated").mark("stats-account")
        ui.space()
        ui.toggle(stats.PERIODS, value="12m", on_change=lambda e: choose("period", e.value)).props("no-caps dense unelevated").mark("stats-period")
    body()


def _ratio_color(ratio: float) -> str:
    return "negative" if ratio >= 1 else ("warning" if ratio >= 0.8 else "primary")


def _backup_info() -> tuple[str, str, float, str]:
    """La dernière copie de la base : (quand, détail, âge en jours ou -1, alerte). L'alerte (texte) n'existe que si la dernière copie a plus de 3 jours."""
    files = sorted(db.backups_dir().glob("mail-*.db"))
    if not files:
        return "Aucune", "pas encore de copie", -1, ""
    last = datetime.fromtimestamp(files[-1].stat().st_mtime)
    days = (datetime.now().date() - last.date()).days
    when = "Aujourd'hui" if days <= 0 else ("Hier" if days == 1 else f"Il y a {days} jours")
    auto = db.kv_get("db_backup") != "0"
    detail = f"{len(files)} copie{'s' if len(files) > 1 else ''} gardée{'s' if len(files) > 1 else ''} · {last:%H:%M}" + ("" if auto else " · copie automatique éteinte")
    return when, detail, days, (f"La dernière copie de la base date d'il y a {days} jours." if days > 3 else "")


def _ia_alert(u: dict) -> str:
    """Ce qui demande l'attention dans la consommation de l'IA (80 % d'un plafond), sinon une chaîne vide."""
    msgs = []
    if u["budget"] and u["month"] >= 0.8 * u["budget"]:
        msgs.append("budget du mois presque atteint")
    cap = aipolicy.daily_credit_cap()
    if cap and aipolicy.day_credits() >= 0.8 * cap:
        msgs.append("plafond du jour presque atteint")
    if u["allowance"] and u["credits"] >= 0.8 * u["allowance"]:
        msgs.append("crédits du mois presque épuisés")
    return ", ".join(msgs).capitalize()


def _use_kpis(u: dict) -> None:
    """Les quatre chiffres clés, toujours visibles en haut de l'onglet."""
    today, cap = aipolicy.day_credits(), aipolicy.daily_credit_cap()

    def tile(label: str, value: str, sub: str = "", ratio: float | None = None, extra=None) -> None:
        with ui.column().classes("no-wrap").style("flex:1 1 150px;min-width:140px;gap:2px;padding:10px 12px;border-radius:12px;"
                                                  "background:color-mix(in srgb,var(--accent) 7%,var(--surface))"):
            ui.label(label).classes("text-caption text-grey")
            ui.label(value).style("font-size:20px;font-weight:700")
            if ratio is not None:
                ui.linear_progress(value=min(1, ratio), show_value=False, color=_ratio_color(ratio)).props("rounded size=6px")
            sub_label = ui.label(sub).classes("text-caption text-grey")
            if extra:
                extra(sub_label)  # un contrôle sous le chiffre, dans la même tuile

    with ui.row().classes("w-full q-mt-sm").style("gap:10px"):
        tile("IA ce mois-ci", f"{u['month']:.2f} €", f"sur {u['budget']:.2f} € de budget" if u["budget"] else "aucun budget fixé", u["month"] / u["budget"] if u["budget"] else None)
        tile("Crédits 1min.AI aujourd'hui", f"{today:,}".replace(",", " "), f"sur {cap:,} par jour".replace(",", " ") if cap else "aucun plafond par jour", today / cap if cap else None)
        when, detail, _days, alert = _backup_info()
        tile("Dernière copie de la base", when, detail)
        tile("Version de Velora", APP_VERSION, "" if updater.available() else "mises à jour non configurées", extra=update_search_button if updater.available() else None)


def _tab_use(host) -> None:
    """Onglet « Utilisation et données » : quatre chiffres clés, puis des sections repliables."""
    page_title("Utilisation et données")
    u = aipolicy.usage_summary()
    _use_kpis(u)
    with section("Consommation de l'IA et plafonds", "auto_awesome", "budget, crédits, détail par fonction", _ia_alert(u)):
        settings_ui.usage_panel()
    with section("Données et sauvegarde", "storage", "copie automatique, export, import", _backup_info()[3]):
        ui.label(f"Données : {config.DATA_DIR}").classes("text-caption text-grey")
        async def backup_now() -> None:
            try:
                path = await run.io_bound(db.backup_now)
            except Exception as e:
                return ui.notify(f"Sauvegarde impossible : {e}", type="negative", multi_line=True)
            ui.notify(f"Copie de la base enregistrée : {Path(path).name}", type="positive")
            reveal(Path(path))

        with ui.row().classes("items-center gap-3"):
            ui.switch("Copie automatique quotidienne de la base (5 dernières gardées)", value=db.kv_get("db_backup") != "0",
                      on_change=lambda e: db.kv_set("db_backup", "1" if e.value else "0"))
            ui.button("Sauvegarder maintenant", icon="save_alt", on_click=backup_now).props("outline no-caps dense")
        ui.label("Les copies sont dans le dossier « backups » des données. Pour restaurer : fermez l'appli et remplacez le fichier mail.db par une copie.").classes("text-caption text-grey")
        if SERVER_MODE:
            ui.label(f"Jeton d'accès mobile : {config.ensure('APP_TOKEN')}").classes("text-caption")

        from mailia import backup
        ui.label("Sauvegarde de vos données").classes("text-subtitle2 q-mt-md")
        ui.label("Réglages, boîtes mail, signatures, modèles, contacts favoris, groupes, tâches, règles de tri et modules : un fichier à garder en lieu sûr, "
                 "ou pour installer Velora sur un autre ordinateur sans tout ressaisir. Vos mots de passe et vos clés d'API n'y sont jamais (à saisir de nouveau). "
                 "Vos mails restent sur vos serveurs. Les réglages du fichier remplacent les vôtres ; boîtes, modèles, modules… ne sont ajoutés que s'ils n'existent pas déjà (un module n'est remplacé que par une version plus récente).").classes("text-caption text-grey")

        async def do_export() -> None:
            raw = backup.dumps(await run.io_bound(backup.export_data))
            name = f"velora-sauvegarde-{datetime.now():%Y-%m-%d}.json"
            if SERVER_MODE:
                ui.download.content(raw, name)
                return
            from mailia.ui_files import FilesMixin
            try:
                path = await run.io_bound(FilesMixin.write_download, name, raw)  # hors de la boucle : macOS peut attendre une autorisation
            except OSError as err:
                return ui.notify(f"Enregistrement impossible dans Téléchargements ({err.strerror or type(err).__name__}). Sous macOS, autorisez Velora dans Réglages Système › "
                                 "Confidentialité et sécurité › Fichiers et dossiers › Téléchargements.", type="negative", multi_line=True, timeout=0, close_button="OK")
            ui.notify(f"Sauvegarde enregistrée dans Téléchargements : {path.name}", type="positive")
            reveal(path)

        async def do_import(e) -> None:
            try:
                data = json.loads((await e.file.read()).decode("utf-8"))
                summary = backup.summary(data)
                if data.get("app") not in ("Velora", "Mail IA"):
                    raise ValueError("Ce fichier n'est pas une sauvegarde de Velora.")
            except Exception as err:
                e.sender.reset()
                return ui.notify(f"Fichier illisible : {err}", type="negative")
            e.sender.reset()
            with host, ui.dialog() as cd, ui.card().style("width:520px;max-width:96vw"):
                ui.label("Restaurer cette sauvegarde ?").classes("text-h6")
                ui.label(summary).classes("text-body2")
                changes = backup.module_changes(data.get("modules"))
                with_modules = {"on": False}
                if changes["added"] or changes["updated"]:
                    ui.label("⚠ Ce fichier contient du code (modules) qui s'exécuterait avec vos droits. Par défaut il n'est PAS importé.").classes("text-caption text-negative")
                    if changes["added"]:
                        ui.label("Modules ajoutés : " + ", ".join(changes["added"]) + " (désactivés après l'import).").classes("text-caption")
                    for mid, old, new, active in changes["updated"]:
                        ui.label(f"Module remplacé : {mid} {old} → {new}" + (" (il est actif ici : il sera désactivé après le remplacement)" if active else "") + ".").classes("text-caption text-negative")
                    ui.checkbox("Importer aussi ces modules (seulement si ce fichier vient de vous)", value=False, on_change=lambda ev: with_modules.update(on=bool(ev.value)))
                ui.label("Elle est fusionnée avec vos données actuelles : rien n'est supprimé ; les réglages du fichier remplacent les vôtres, le reste (boîtes, modèles, modules…) n'est ajouté que s'il n'existe pas déjà.").classes("text-caption text-grey")
                with ui.row().classes("justify-end w-full gap-2"):
                    ui.button("Annuler", on_click=lambda: cd.submit(False)).props("flat no-caps")
                    ui.button("Restaurer", on_click=lambda: cd.submit(True)).props("unelevated no-caps color=primary")
            if await cd:
                res = await run.io_bound(backup.import_data, data, with_modules["on"])
                sync.reload()
                ui.notify(("Restauré : " + ", ".join(f"{v} {k}" for k, v in res.items() if v) if any(res.values()) else "Rien de nouveau à restaurer.")
                          + (". Les modules restent désactivés : vérifiez-les puis activez-les dans Paramètres › Modules." if res.get("modules") or res.get("modules mis à jour") else "")
                          + (" Relancez Velora pour que les boîtes ajoutées soient prises en compte." if res.get("boîtes") else ""),
                          type="positive", multi_line=True)

        up = ui.upload(on_upload=do_import, auto_upload=True).props("hide-upload-btn accept=.json").style(
            "position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden")
        with ui.row().classes("gap-2"):
            ui.button("Exporter mes données", icon="file_download", on_click=do_export).props("outline no-caps dense").mark("backup-export")
            ui.button("Importer une sauvegarde…", icon="file_upload").props("outline no-caps dense").mark("backup-import").on(
                "click", js_handler=f"() => getElement({up.id}).$refs.qRef.pickFiles()")

    with section("Diagnostic et performances", "bug_report", "journal, rapport, mesure"):
        def copy_diag() -> None:
            ui.clipboard.write(logs.diagnostic())
            ui.notify("Diagnostic copié (adresses et clés masquées) : collez-le dans votre message d'assistance.", type="positive", multi_line=True)

        with ui.row().classes("items-center gap-3"):
            ui.button("Copier le diagnostic", icon="bug_report", on_click=copy_diag).props("outline no-caps dense").tooltip(
                "Version, système, réglages généraux et dernières lignes du journal, sans aucun contenu de mail")
            ui.button("Ouvrir le dossier du journal", icon="folder_open", on_click=lambda: reveal(logs.log_dir() / "mailia.log")).props("outline no-caps dense")
            ui.button("Ouvrir le dossier des données", icon="folder_special", on_click=lambda: open_folder(config.DATA_DIR)).props("outline no-caps dense").mark(
                "open-data").tooltip(str(config.DATA_DIR))

        async def measure() -> None:
            ui.notify("Mesure en cours (quelques secondes)…")
            bench = await run.io_bound(perf.benchmark)
            try:
                browser = await ui.run_javascript("navigator.userAgent", timeout=5)
            except Exception:
                browser = ""
            text = logs.scrub(perf.report(bench, browser))
            try:
                (logs.log_dir() / "performance.txt").write_text(text, encoding="utf-8")
            except OSError:
                pass
            with host, ui.dialog() as pd, ui.card().style("width:min(820px,96vw)"):
                ui.label("Performances").classes("text-h6")
                ui.label("Rapport sans aucun contenu de mail. Il est aussi enregistré dans le dossier du journal (performance.txt).").classes("text-caption text-grey")
                ui.html("<pre style='margin:0;font-size:12px;white-space:pre-wrap;max-height:56vh;overflow:auto'>" + html.escape(text) + "</pre>")
                with ui.row().classes("justify-end w-full gap-2"):
                    ui.button("Copier", icon="content_copy", on_click=lambda: (ui.clipboard.write(text), ui.notify("Rapport copié.", type="positive"))).props("outline no-caps")
                    ui.button("Fermer", on_click=pd.close).props("flat no-caps")
            pd.open()

        with ui.row().classes("items-center gap-3"):
            ui.button("Mesurer les performances", icon="speed", on_click=measure).props("outline no-caps dense").mark("perf-measure").tooltip(
                "Chronomètre quelques opérations de cet ordinateur et affiche où le temps est perdu (démarrage, base de données, disque, antivirus…)")
    with section("Mises à jour de Velora", "system_update", "recherche et installation automatiques"):
        update_auto_switches()

    with section("Mots de passe des boîtes", "lock", "Trousseau : " + ("activé" if config.keychain_enabled() else "désactivé")):
        ui.label("Par défaut, ils sont dans un fichier de configuration réservé à votre session. Vous pouvez les confier au Trousseau de votre système "
                 "(macOS : Trousseau d'accès ; Windows : Gestionnaire d'identifiants). Après une mise à jour de l'appli, macOS peut demander "
                 "de réautoriser l'accès : choisissez « Toujours autoriser ».").classes("text-caption text-grey")

        async def keychain_toggle(e) -> None:
            moved, errors = await run.io_bound(config.use_keychain, bool(e.value))
            if errors:
                ui.notify("Trousseau : " + " ; ".join(errors), type="negative", multi_line=True)
            else:
                ui.notify(f"{moved} mot(s) de passe déplacé(s) vers " + ("le Trousseau." if e.value else "le fichier de configuration."), type="positive")
            sync.reload()

        ui.switch("Stocker mes mots de passe et ma clé API dans le Trousseau", value=config.keychain_enabled(), on_change=keychain_toggle)


def open_settings(host, on_folders, on_open=None) -> None:
    """Dossiers, IA (interrupteur, modèles, limites), clé API et mots de passe : écrits dans le .env de l'utilisateur."""
    cfgs = sync.ACCOUNTS
    f = {"ANTHROPIC_API_KEY": "", "ONEMIN_API_KEY": "", "OAI_API_KEY": "", "OAI_BASE_URL": config.env("OAI_BASE_URL"), "OAI_VISION": oaicompat.vision_setting(),
         "OAI_PRICE_IN": float(config.env("OAI_PRICE_IN") or 0), "OAI_PRICE_OUT": float(config.env("OAI_PRICE_OUT") or 0), "AI_ENABLED": config.ai_switch(),
         "AI_PROVIDER": config.ai_provider(), "AI_FALLBACK": (db.kv_get("ai_fallback") or "1") == "1",
         **{f"MODEL_{t}": config.model(t, "anthropic") for t in config.TASKS},
         **{f"MODEL1_{t}": config.model(t, "onemin")[len(config.ONEMIN_PREFIX):] for t in config.TASKS},
         **{f"MODEL2_{t}": config.model(t, "openai")[len(config.OAI_PREFIX):] for t in config.TASKS},
         **{f"PROVIDER_{t}": (config.env(f"PROVIDER_{t}") if config.env(f"PROVIDER_{t}") in config.PROVIDERS else "default") for t in config.TASKS},
         "AI_UNREAD_ONLY": config.ai_unread_only(), "AI_MAX_AGE_DAYS": config.ai_max_age_days(), "AI_BODY_LIMIT": config.ai_body_limit(),
         "CONVERSATIONS": config.conversations_enabled(), "SIG_ON": compose.signature_on(), "SIG_HTML": compose.signature_html(),
         **{f"P_{k}": ai.prompt_text(k) for k in ai.DEFAULTS}, "TEST_MAIL": None}

    with host, ui.dialog() as dlg, ui.card().classes("no-wrap q-pa-none").style(
            "width:min(1280px,96vw);max-width:96vw;height:min(90vh,840px)"):
        with ui.row().classes("w-full items-center q-px-lg q-py-md"):
            ui.icon("settings", size="26px").style("color:var(--accent)")
            ui.label("Paramètres").classes("text-h6").style("font-weight:700")
        with ui.row().classes("w-full col no-wrap").style("min-height:0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)"):
            with ui.tabs().props("vertical no-caps align=left inline-label").classes("settings-tabs").style("width:230px;flex-shrink:0;background:var(--side)") as tabs:
                ui.tab("boites", label="Boîtes mail", icon="alternate_email")
                ui.tab("aff", label="Affichage et signature", icon="view_quilt")
                ui.tab("dos", label="Dossiers", icon="folder_open")
                ui.tab("ia", label="Intelligence artificielle", icon="auto_awesome")
                ui.tab("prm", label="Consignes de l'IA", icon="tune")
                ui.tab("rules", label="Règles de tri", icon="rule")
                ui.tab("abs", label="Absence (Exchange)", icon="beach_access")
                ui.tab("cal", label="Agenda", icon="event")
                ui.tab("auto", label="Automatismes", icon="bolt")
                ui.tab("priv", label="Confidentialité et sécurité", icon="lock")
                ui.tab("api", label="API et assistants", icon="hub")
                ui.tab("use", label="Utilisation et données", icon="insights")
                ui.tab("stats", label="Statistiques", icon="bar_chart")
                if dictation.usable():
                    ui.tab("dict", label="Dictée vocale", icon="mic")
                ui.tab("mod", label="Modules", icon="extension")
                ui.tab("about", label="À propos", icon="info")
            with ui.tab_panels(tabs, value="boites").props("vertical").classes("col").style("min-width:0;height:100%;background:transparent"):
                sec = {k: ui.tab_panel(k).classes("q-pa-lg").style("overflow-y:auto") for k in ("boites", "aff", "dos", "ia", "prm", "rules", "abs", "cal", "auto", "priv", "api", "use", "stats", "mod", "about", *(("dict",) if dictation.usable() else ()))}
        if "dict" in sec:
            with sec["dict"], ui.column().classes("w-full gap-2").style("max-width:700px"):
                _tab_dictation(host)
        with sec["mod"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            modules_settings()
        with sec["about"], ui.column().classes("w-full gap-1").style("max-width:700px"):
            _tab_about()
        with sec["api"], ui.column().classes("w-full gap-1").style("max-width:760px"):
            _tab_api(host)

        with sec["auto"], ui.column().classes("w-full gap-1").style("max-width:700px"):
            _tab_auto()
        with sec["priv"], ui.column().classes("w-full gap-1").style("max-width:700px"):
            _tab_priv(host)

        with sec["boites"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            _tab_boites(dlg, host)

        with sec["aff"], ui.column().classes("w-full gap-2").style("max-width:none"):
            _tab_aff(f)

        with sec["dos"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            _tab_dos(cfgs, dlg, on_folders)

        with sec["ia"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            _tab_ia(f)

        with sec["prm"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            _tab_prm(f, host)

        with sec["rules"], ui.column().classes("w-full gap-2").style("max-width:760px"):
            _tab_rules(cfgs, host)

        with sec["abs"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            _tab_abs(cfgs, host, tabs)

        with sec["cal"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            _tab_cal()

        with sec["use"], ui.column().classes("w-full gap-2").style("max-width:700px"):
            _tab_use(host)

        with sec["stats"], ui.column().classes("w-full gap-2").style("max-width:760px"):
            _tab_stats(dlg, on_open)

        def save() -> None:
            db.kv_set("ai_fallback", "1" if f["AI_FALLBACK"] else "0")
            url = (f["OAI_BASE_URL"] or "").strip().rstrip("/")
            if url and not config.oai_url_ok(url):
                ui.notify("Adresse du service compatible OpenAI refusée : https://… (ou http:// vers votre réseau local seulement). Elle n'est pas enregistrée.", type="warning", multi_line=True)
                url = config.env("OAI_BASE_URL")
            if not url and config.env("OAI_BASE_URL"):
                config.forget_env("OAI_BASE_URL")  # champ vidé : retour à OpenAI
            config.write_env({**{k: v for k, v in f.items() if k in ("ANTHROPIC_API_KEY", "ONEMIN_API_KEY", "OAI_API_KEY", "AI_PROVIDER")
                                 or k.startswith(("MODEL_", "MODEL1_", "MODEL2_", "PROVIDER_"))},
                              "OAI_BASE_URL": url, "OAI_VISION": f["OAI_VISION"] if f["OAI_VISION"] in ("auto", "1", "0") else "auto",
                              "OAI_PRICE_IN": str(max(0.0, float(f["OAI_PRICE_IN"] or 0))), "OAI_PRICE_OUT": str(max(0.0, float(f["OAI_PRICE_OUT"] or 0))),
                              "AI_ENABLED": "1" if f["AI_ENABLED"] else "0",
                              "AI_UNREAD_ONLY": "1" if f["AI_UNREAD_ONLY"] else "0",
                              "AI_MAX_AGE_DAYS": str(int(f["AI_MAX_AGE_DAYS"] or 0)),
                              "AI_BODY_LIMIT": str(min(6000, max(500, int(f["AI_BODY_LIMIT"] or config.AI_BODY_LIMIT_DEFAULT)))),
                              "CONVERSATIONS": "1" if f["CONVERSATIONS"] else "0",
                              })
            db.kv_set("signature_on", "1" if f["SIG_ON"] else "0")
            db.kv_set("signature_html", htmlmail.sanitize_outgoing(f["SIG_HTML"] or ""))
            brief_changed = False
            for key in ai.DEFAULTS:  # une consigne identique à celle d'origine n'est pas stockée
                text = (f[f"P_{key}"] or "").strip()[:4000]
                stored = "" if text == ai.default_text(key).strip() else text
                if (db.kv_get(f"prompt:{key}") or "") != stored:
                    db.kv_set(f"prompt:{key}", stored)
                    brief_changed = brief_changed or key in ("brief", "rules")
            if brief_changed:
                db.kv_set("brief:sig", "")  # le brief est réécrit avec les nouvelles consignes
            sync.reload()
            dlg.close()
            ui.notify("Paramètres enregistrés", type="positive")
            ui.navigate.reload()  # l'affichage dépend de l'IA et des dossiers choisis

        with ui.row().classes("justify-end w-full q-px-lg q-py-sm gap-2"):
            ui.button("Annuler", on_click=dlg.close).props("flat no-caps")
            ui.button("Enregistrer", on_click=save).props("unelevated no-caps color=primary").mark("settings-save")
    dlg.open()
