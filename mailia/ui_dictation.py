"""Dictée vocale dans la rédaction : un bouton micro pour le corps du message et un pour la consigne donnée à l'IA.

Le texte s'affiche en provisoire pendant qu'on parle, puis s'écrit à l'endroit du curseur à chaque phrase terminée. Rien ne part sans votre clic sur « Envoyer »."""
import json
import queue
import threading
import time

from nicegui import background_tasks, run, ui

from mailia import db, dictation, dictation_text, dictation_vocab, whisper_engine
from mailia import icons
from mailia.ui_common import log, tbtn


async def whisper_download_dialog(host, key: str, engine=None) -> bool:
    """Demande l'accord pour télécharger le modèle (Whisper ou Parakeet : `engine` est le module du moteur), montre la progression, permet d'annuler. Vrai si le modèle est en place à la fin."""
    engine = engine or whisper_engine
    m = engine.MODELS[key]
    state = {"done": 0}
    cancel = threading.Event()
    with host, ui.dialog().props("persistent") as dlg, ui.card().style("width:min(520px,92vw)"):
        ui.label("Télécharger le modèle de dictée").classes("text-h6")
        source = "du modèle NVIDIA Parakeet, converti au format ONNX et publié" if engine is not whisper_engine else "de whisper.cpp"
        ui.label(f"Modèle « {m.title} » ({whisper_engine.human_mb(m.size)}), depuis le dépôt public {source} sur huggingface.co. "
                 "Il reste sur cet ordinateur : ensuite, la dictée fonctionne sans connexion et sans l'IA. Le fichier est vérifié avant d'être utilisé.").classes("text-body2")
        bar = ui.linear_progress(value=0, show_value=False).classes("w-full").mark("dictate-progress")
        bar.set_visibility(False)
        info = ui.label("").classes("rmeta")
        with ui.row().classes("justify-end w-full gap-2"):
            ui.button("Annuler", on_click=lambda: (cancel.set(), dlg.submit(False))).props("flat no-caps").mark("dictate-cancel")
            go_btn = ui.button("Télécharger").props("unelevated no-caps color=primary").mark("dictate-download")

        def refresh() -> None:
            bar.set_value(min(1.0, state["done"] / m.size))
            info.set_text(f"{whisper_engine.human_mb(state['done'])} / {whisper_engine.human_mb(m.size)}" if state["done"] else info.text)

        timer = ui.timer(0.3, refresh)

        async def go() -> None:
            go_btn.disable()
            bar.set_visibility(True)
            info.set_text("Téléchargement…")
            try:
                await run.io_bound(engine.download, key, lambda d, t: state.update(done=d), cancel)
            except whisper_engine.DownloadError as e:
                info.set_text(str(e))
                go_btn.set_text("Réessayer")
                go_btn.enable()
                return
            dlg.submit(True)

        go_btn.on_click(go)
    ok = bool(await dlg)
    timer.cancel()
    dlg.delete()
    return ok


LOAD_TIMEOUT = 60  # secondes d'attente du chargement du modèle avant d'abandonner
_last_preload = [0.0]


def preload_soon() -> None:
    """À l'ouverture de la rédaction : charge le modèle de dictée en arrière-plan (au plus une fois toutes les 2 minutes ; sans effet s'il est déjà chargé)."""
    if time.monotonic() - _last_preload[0] < 120:
        return
    _last_preload[0] = time.monotonic()
    background_tasks.create(run.io_bound(dictation.preload))


class DictationMixin:
    dict_state: dict | None = None

    def dictation_widget(self, target: str, compact: bool = False) -> None:
        """Le bouton micro (« body » : le message, « ins » : la consigne de l'IA) et sa ligne d'état. Absent quand la dictée n'est pas possible sur cette machine."""
        if not dictation.usable():
            return
        preload_soon()
        if compact:  # dans la capsule d'outils de la rédaction
            btn = tbtn("mic", "Dicter", lambda t=target: self.toggle_dictation(t)).tooltip("Dicter : un clic pour parler, un clic pour arrêter").mark(f"dictate-{target}")
            btn._compact = True
        else:
            btn = ui.button(icon="mic", on_click=lambda t=target: self.toggle_dictation(t)).props("flat dense round size=sm color=primary").tooltip(
                "Dicter : un clic pour parler, un clic pour arrêter").mark(f"dictate-{target}")
        status = ui.label("").classes("rmeta").style("max-width:340px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-style:italic").mark(f"dictate-status-{target}")
        self.dict_widgets = getattr(self, "dict_widgets", {})
        self.dict_widgets[target] = (btn, status)

    def _dict_paint(self, target: str, recording: bool, text: str = "") -> None:
        btn, status = getattr(self, "dict_widgets", {}).get(target, (None, None))
        try:
            if btn is not None and getattr(btn, "_compact", False):
                btn.text = "Arrêter" if recording else "Dicter"  # masqué par le CSS « abicons » : reste en texte pour l'accessibilité
                btn.clear()
                with btn:
                    ui.html(icons.svg("stop" if recording else "mic", 18), sanitize=False)
                btn.classes(add="abrec") if recording else btn.classes(remove="abrec")
                btn.update()
            elif btn is not None:
                btn.props(f"icon={'stop' if recording else 'mic'} color={'negative' if recording else 'primary'}")
                btn.update()
            if status is not None:
                status.set_text(text)
        except Exception:  # le champ a pu être redessiné entre-temps
            pass

    async def toggle_dictation(self, target: str) -> None:
        state = self.dict_state
        if state:
            if state["target"] == target and not state.get("ready"):  # modèle encore en chargement : un clic annule tout de suite (le chargement se termine en arrière-plan)
                self._dictation_end(kill=True)
                ui.notify("Dictée annulée.")
            elif state["target"] == target and not state.get("stopping"):
                state["stopping"] = True
                state["session"].stop()
                self._dict_paint(target, True, "Fin de la dictée…")
            return
        if getattr(self, "_dict_starting", False):  # double clic pendant la vérification : une seule dictée
            return
        self._dict_starting = True
        try:
            info = await run.io_bound(dictation.check)
            if not info.get("available"):
                return ui.notify(dictation.message("unavailable"), type="warning")
            if not info.get("installed") and not await self._dictation_install():
                return
        finally:
            self._dict_starting = False
        session = dictation.new_session()
        session.start()
        self.dict_state = {"session": session, "target": target, "timer": ui.timer(0.1, self._dictation_pump), "t0": time.monotonic(),
                           "vocab": dictation_vocab.terms() if dictation.engine() in ("apple", "parakeet") else []}
        self._dict_paint(target, True, "Démarrage…")
        if target == "body":
            self._dictation_live("body", "", "start")  # le repère fixe l'endroit où le texte s'écrira, même après un long silence

    async def _dictation_install(self) -> bool:
        mod = dictation.engine_module()
        if mod is not None:
            return await whisper_download_dialog(self.host, mod.chosen(), mod)
        with self.host, ui.dialog() as dlg, ui.card().style("width:min(460px,92vw)"):
            ui.label("Installer la langue de dictée").classes("text-h6")
            ui.label("macOS va télécharger le modèle de reconnaissance du français. Il reste sur ce Mac, et la dictée fonctionne ensuite sans connexion.").classes("text-body2")
            with ui.row().classes("justify-end w-full gap-2"):
                ui.button("Annuler", on_click=lambda: dlg.submit(False)).props("flat no-caps")
                ui.button("Installer", on_click=lambda: dlg.submit(True)).props("unelevated no-caps color=primary").mark("dictate-install")
        if not await dlg:
            return False
        ui.notify("Installation de la langue de dictée…")
        err = await run.io_bound(dictation.install_language)
        if err:
            ui.notify(err, type="negative")
            return False
        return True

    def _dictation_pump(self) -> None:
        state = self.dict_state
        if not state:
            return
        target, session = state["target"], state["session"]
        if not (self.new or self.compose):  # on a quitté la rédaction
            return self._dictation_end(kill=True)
        if not state.get("ready"):  # attente du chargement : le temps écoulé s'affiche, et au-delà d'une minute on abandonne plutôt que de bloquer
            waited = time.monotonic() - state["t0"]
            if waited > LOAD_TIMEOUT:
                log.warning("dictée : chargement abandonné après %.0f s", waited)
                ui.notify("Le démarrage de la dictée dépasse une minute : dictée abandonnée. Essayez l'autre moteur (Paramètres › Dictée vocale).", type="negative", multi_line=True)
                if dictation.engine() == "parakeet" and whisper_engine.libs_ok() and whisper_engine.is_installed():
                    db.kv_set("dictation_engine", "whisper")
                    ui.notify("Retour à Whisper pour la prochaine dictée.", type="warning")
                return self._dictation_end(kill=True)
            if state.get("loading") and waited >= 2:
                self._dict_paint(target, True, f"Démarrage : modèle et micro… {int(waited)} s")
        while True:
            try:
                ev = session.events.get_nowait()
            except queue.Empty:
                break
            kind = ev.get("t")
            if kind == "loading":
                self._dict_paint(target, True, "Démarrage : modèle et micro…")
                state["loading"] = True
            elif kind == "slow":
                ui.notify("Cet ordinateur transcrit lentement : le texte n'apparaîtra qu'aux pauses. Baissez la réactivité (Paramètres › Dictée vocale) pour aller plus vite."
                          if dictation.engine() == "parakeet" else
                          "Cet ordinateur transcrit lentement : le texte n'apparaîtra qu'aux pauses. Le modèle « Rapide » (Paramètres › Dictée vocale) ira plus vite.",
                          type="warning", multi_line=True)
            elif kind == "ready":
                state["ready"] = True
                self._dict_paint(target, True, "J'écoute… (clic sur le micro pour arrêter)")
            elif kind == "partial":
                self._dictation_live(target, ev.get("text") or "", "partial")
                self._dict_paint(target, True, "J'écoute…")
            elif kind == "final":
                self._dictation_live(target, ev.get("text") or "", "final")
                self._dict_paint(target, True, "" if state.get("stopping") else "J'écoute…")
            elif kind == "error":
                log.warning("dictée : %s %s", ev.get("code"), ev.get("msg"))
                ui.notify(dictation.message(ev.get("code", ""), ev.get("msg", "")), type="negative", multi_line=True)
                if ev.get("code") == "failed" and dictation.engine() == "parakeet" and whisper_engine.libs_ok() and whisper_engine.is_installed():
                    db.kv_set("dictation_engine", "whisper")  # Parakeet ne démarre pas ici : on revient à Whisper pour la prochaine dictée
                    ui.notify("Parakeet ne démarre pas sur cet ordinateur : retour à Whisper pour la prochaine dictée.", type="warning")
                return self._dictation_end()
            elif kind == "done":
                return self._dictation_end()

    def _dictation_end(self, kill: bool = False) -> None:
        state, self.dict_state = self.dict_state, None
        if not state:
            return
        state["timer"].cancel()
        if state["target"] == "body":
            self._dictation_live("body", "", "end")  # retire le repère ; un texte provisoire resté en gris devient du texte normal
        if kill:
            state["session"].kill()
        self._dict_paint(state["target"], False, "")

    def _dictation_live(self, target: str, text: str, mode: str) -> None:
        """Texte reconnu : « partial » (provisoire, gris, remplacé à chaque mise à jour) ou « final » (écrit pour de bon) ; « start » et « end » posent et retirent le repère du message."""
        text = dictation_text.clean(text)
        if (self.dict_state or {}).get("vocab"):  # Apple et Parakeet : correction des noms propres après coup
            text = dictation_vocab.correct(text, self.dict_state["vocab"])
        if target == "ins":
            state = self.dict_state or {}
            base = state.setdefault("base", self.draft.get("ins", ""))
            self.draft["ins"] = (base + " " + text).strip()
            if mode == "final":
                state["base"] = self.draft["ins"]
        else:
            ui.run_javascript(f"mailiaLive({json.dumps(self.editor.html_id)}, {json.dumps(text)}, {json.dumps(mode)})")
