"""Rédaction : éditeur, brouillons enregistrés automatiquement, modèles, carnet d'adresses."""
import json
import re
import uuid
from datetime import datetime

from nicegui import background_tasks, run, ui

from mailia import ai, apple_writer, compose, config, contacts_ui, db, htmlmail, icons, modules, queries, sync
from mailia.textutil import html_to_text

from mailia.ui_common import ago, label_of, log, make_editor, tbtn
from mailia.ui_sigmodels import signature_models_dialog

# Après un clic sur « Joindre un fichier », le focus restait sur ce bouton : la touche Entrée tapée ensuite le réactivait et rouvrait le sélecteur de fichiers.
# On rend le focus à l'éditeur (le texte et Entrée y retournent) ; sans éditeur, on le retire simplement du bouton.
FOCUS_EDITOR_JS = "const ed = document.querySelector('.mailedit [contenteditable=true]'); if (ed) ed.focus(); else if (document.activeElement) document.activeElement.blur();"


class DraftsMixin:
    def draft_row(self, dr: dict) -> None:
        top, _ = compose.split_user_part(dr["html"] or "")
        snippet = " ".join(html_to_text(top).split())[:140]
        with ui.element("div").classes("mrow read").on("click", lambda _, i=dr["id"]: self.resume_draft(i)):
            ui.element("div").classes("dot")
            with ui.element("div").classes("rb"):
                with ui.element("div").classes("top"):
                    ui.label(dr["to_addrs"] or "(sans destinataire)").classes("from")
                    with ui.element("div").classes("right"):
                        ui.label(ago(dr["updated"])).classes("date")
                        ui.button(icon="delete_outline", on_click=lambda _, i=dr["id"]: self.delete_draft(i)).props(
                            "flat dense round size=sm").on("click.stop", lambda _, i=dr["id"]: self.delete_draft(i)).tooltip("Supprimer ce brouillon")
                ui.label(dr["subject"] or "(sans objet)").classes("subj")
                if snippet:
                    ui.label(snippet).classes("sum")
                with ui.element("div").classes("badges"):
                    ui.label(("Transfert" if dr["reply_to"].startswith("fwd:") else "Réponse") if dr["reply_to"] else "Nouveau message").classes("badge")
                    ui.label(label_of(dr["account"] or "")).classes("badge acc")
                    if dr.get("source") == "api":
                        ui.label(dr.get("api_note") or "Créé par l'API").classes("badge rep")

    async def delete_draft(self, did: str) -> None:
        db.draft_delete(did)
        if self.draft.get("id") == did:
            self.draft["id"] = ""
        ui.notify("Brouillon supprimé")
        await self.reload(force=True)

    def composer(self) -> None:
        d = self.draft
        with ui.element("div").classes("composer"):
            if self.new:
                accounts = {k: f"{c.label} ({c.email})" for k, c in sync.ACCOUNTS.items() if c.password}
                ui.select(accounts, on_change=lambda e: self.account_changed(e.value)).bind_value(d, "account").props('outlined dense prefix="De" aria-label="De"').classes("w-full inl q-mb-xs")
            if config.ai_enabled():
                with ui.row().classes("w-full items-center no-wrap q-mb-xs gap-2"):
                    ui.input(placeholder="✦ Décrivez le mail à rédiger : ex. relancer Mme Martin pour le devis" if self.new else "✦ Dites à l'IA quoi répondre (facultatif) : ex. accepter mais proposer jeudi…"
                             ).bind_value(d, "ins").props("outlined dense").classes("col inl").on("keydown.enter", self.gen_draft)
                    self.dictation_widget("ins")
                    self.gen_btn = ui.button("✦ Rédiger" if not d.get("gen") else "✦ Régénérer", on_click=self.gen_draft).props("unelevated no-caps color=primary")
            opts = contacts_ui.recipient_options()
            to_sel, add_to = contacts_ui.recipients_field("À", d, "to", opts, inline=True)
            self.rcpt_add = {"to": add_to}
            cc_field, add_cc = contacts_ui.recipients_field("Cc", d, "cc", opts, inline=True)
            cc_field.classes("q-mt-xs")
            bcc_field, add_bcc = contacts_ui.recipients_field("Cci", d, "bcc", opts, inline=True)
            bcc_field.classes("q-mt-xs")
            bcc_field.set_visibility(bool(d.get("bcc")))
            self.rcpt_add.update(cc=add_cc, bcc=add_bcc)
            self.bcc_field = bcc_field
            self.subject_input = ui.input().bind_value(d, "subject").props('outlined dense prefix="Objet" aria-label="Objet"').classes("w-full inl q-mt-xs")
            up = ui.upload(on_upload=self.on_upload, multiple=True, auto_upload=True,
                           max_file_size=25 * 1024 * 1024).props("hide-upload-btn").style("position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden")
            ui.run_javascript(f"window.__mailiaUp = {up.id}")  # cible des fichiers déposés sur la rédaction
            with ui.row().classes("abbottom"):  # Envoyer et Annuler à gauche, les pièces jointes à droite : une seule rangée, jamais de retour à la ligne
                with ui.element("div").classes("agrp abl"):
                    with ui.row().classes("items-center gap-1 no-wrap abl"):
                        with ui.button("Envoyer", on_click=lambda: self.send()).props("unelevated no-caps no-wrap dense").classes("absend").mark("compose-send"):
                            ui.html(icons.svg("send", 17), sanitize=False)
                        with ui.button(icon="expand_more").props("flat dense round no-caps").classes("abmore").tooltip("Options d'envoi : programmer, me rappeler sans réponse, accusé de réception"):
                            with ui.menu():
                                ui.menu_item("Programmer l'envoi…", on_click=lambda: self.send_with("schedule")).mark("send-schedule")
                                with ui.menu_item("Me rappeler sans réponse", auto_close=False).mark("send-remind"):
                                    with ui.item_section().props("side"):
                                        ui.icon("keyboard_arrow_right")
                                    with ui.menu().props('anchor="top end" self="top start"'):
                                        for days, label in ((2, "Dans 2 jours"), (3, "Dans 3 jours"), (5, "Dans 5 jours"), (7, "Dans 1 semaine"), (14, "Dans 2 semaines")):
                                            ui.menu_item(label, on_click=lambda days=days: self.send_with("follow", days))
                                ui.menu_item("Envoyer avec accusé de réception", on_click=lambda: self.send_with("receipt", True)).mark("send-receipt-menu")
                                if self.cur and not self.new:
                                    ui.menu_item("Envoyer et archiver la conversation", on_click=lambda: self.send_with("archive", True)).mark("send-archive-menu")
                        ui.button("Annuler", on_click=self.cancel_compose).props("flat no-caps no-wrap dense").classes("abcancel")
                        self.save_label = ui.label("").classes("abstate")
                # tous les outils sur la ligne d'Envoyer, en icônes (le libellé reste en infobulle)
                with ui.element("div").classes("agrp abicons"):
                    with ui.element("div").classes("aseg"):
                        tbtn("eye_off", "Cci", lambda: bcc_field.set_visibility(not bcc_field.visible)).tooltip("Ajouter des destinataires en copie cachée (invisibles pour les autres)")
                        self.importance_tool()
                        self.dictation_widget("body", compact=True)
                with ui.element("div").classes("agrp abicons"):
                    with ui.element("div").classes("aseg"):
                        tbtn("image", "Image", self.insert_image).tooltip("Insérer une image dans le message")
                        tbtn("signature", "Ma signature", self.insert_signature).tooltip("Insérer ma signature à l'endroit du curseur")
                        with tbtn("stamp", "Modèle de signature").tooltip(
                                "Choisir la signature de ce message : la vôtre, un modèle de Noël, ou aucune").mark("sig-model-tool"):
                            with ui.menu():
                                for key, label in (("", "Ma signature"), *((k, v[0]) for k, v in compose.all_models().items()), (compose.NO_SIGNATURE, "Sans signature")):
                                    ui.menu_item(label, on_click=lambda _, k=key: self.choose_signature(k)).mark(f"sig-model-{key or 'mine'}")
                                ui.separator()
                                ui.menu_item("Gérer mes modèles de signature…", on_click=lambda: signature_models_dialog(self.host, self.reader.refresh)).mark("sig-model-manage")
                        with tbtn("doc", "Modèles").tooltip("Insérer un modèle de message"):
                            with ui.menu():
                                tpls = db.templates_list()
                                for t in tpls:
                                    ui.menu_item(t["name"], on_click=lambda _, t=t: self.use_template(t))
                                if not tpls:
                                    ui.menu_item("Aucun modèle pour l'instant").props("disable")
                                ui.separator()
                                ui.menu_item("Enregistrer mon message comme modèle…", on_click=self.save_as_template)
                                ui.menu_item("Gérer mes modèles…", on_click=self.manage_templates)
                        self.composer_tools()  # outils des modules (ex. résumé du patient) : réponse, transfert ou message neuf
                if config.ai_enabled() or (apple_writer.enabled() and apple_writer.available()):
                    with ui.element("div").classes("agrp abicons"):
                        with ui.element("div").classes("aseg"):
                            self.apple_tool()
                            if config.ai_enabled():
                                with tbtn("wand", "Améliorer").tooltip("Corriger ou réécrire avec l'IA"):
                                    with ui.menu():
                                        for mode, (label, _) in ai.REWRITE_MODES.items():
                                            ui.menu_item(label, on_click=lambda _, m=mode: self.improve(m))
                with ui.element("div").classes("agrp abatt abicons"):
                    with ui.element("div").classes("aseg"):
                        tbtn("paperclip", "Joindre un fichier", None).on(
                            "click", js_handler=f"() => {{ getElement({up.id}).$refs.qRef.pickFiles(); {FOCUS_EDITOR_JS} }}").tooltip("Joindre un fichier (25 Mo au total pour toutes les pièces jointes)")
                        tbtn("scan", "Scanner un document", self.scan_dialog).tooltip(
                            "Scanner un document : numériser avec un scanner du réseau ou avec votre téléphone, et joindre le résultat en PDF")
            self.files_view()
            # la barre d'actions (et le bouton Envoyer) est au-dessus du texte : on n'a pas à descendre en bas d'un long message
            self.composer_areas()  # zones des modules (ex. recherche d'un patient), juste au-dessus du texte
            self.editor = make_editor(d["html"], lambda e: d.__setitem__("html", e.value or ""))
            self.editor.classes("q-mt-sm")

    def composer_message(self):
        """Le message auquel on répond ou qu'on transfère (dict) ; None pour un message neuf."""
        return (self.fwd_src if str(self.draft.get("reply_to") or "").startswith("fwd:") else None) if self.new else self.cur

    def composer_insert(self, html: str) -> None:  # l'éditeur est créé plus bas que la barre d'outils : on le retrouve au moment d'insérer
        ed = self.editor
        ed.client.run_javascript(f"mailiaInsert({json.dumps(ed.html_id)}, {json.dumps(html)})")

    def composer_areas(self) -> None:
        """Zones des modules sous la rangée d'outils de la rédaction (voir ModuleAPI.add_composer_area). L'erreur d'un module reste dans son coin."""
        for it in sorted(modules.slots.get("composer_area", []), key=lambda x: (x.get("order", 100), x["module"])):
            api = modules.ModuleAPI({"id": it["module"], "dir": modules.DIR / it["module"], "name": it["module"]})
            try:
                it["build"](api, self, self.composer_message(), self.composer_insert)
            except Exception:  # noqa: BLE001
                log.exception("module %s : échec de la zone de rédaction", it["module"])

    def composer_tools(self) -> None:
        """Boutons ajoutés par les modules à la rangée d'outils de la rédaction (voir ModuleAPI.add_composer_tool). L'erreur d'un module reste dans son coin."""
        message, insert = self.composer_message(), self.composer_insert
        for it in sorted(modules.slots.get("composer", []), key=lambda x: (x.get("order", 100), x["module"])):
            api = modules.ModuleAPI({"id": it["module"], "dir": modules.DIR / it["module"], "name": it["module"]})
            try:
                with tbtn(it["icon"], it["label"]).tooltip(it["label"]).mark(f"compose-tool-{it['module']}"):
                    it["build"](api, self, message, insert)
            except Exception:  # noqa: BLE001
                log.exception("module %s : échec de l'outil de rédaction", it["module"])

    def set_importance(self, level: int) -> None:
        self.draft["importance"] = level
        self.importance_tool.refresh()

    @ui.refreshable_method
    def importance_tool(self) -> None:
        """Importance du message (comme Outlook et Apple Mail) : normale, haute (« ! » chez le destinataire) ou basse. Une réponse part toujours en normale d'abord."""
        level = self.draft.get("importance", 1)
        names = {2: "Importance haute", 1: "Importance", 0: "Importance basse"}
        with tbtn({2: "flag", 1: "flag", 0: "arrow_down"}[level], names[level], cls="abneg" if level == 2 else "").tooltip(
                "Marquer le message comme important ou peu important : le destinataire le voit dans sa liste").mark("importance-tool"):
            with ui.menu():
                for lvl, label in ((1, "Normale"), (2, "Haute (!)"), (0, "Basse")):
                    ui.menu_item(("✓  " if level == lvl else "     ") + label, on_click=lambda _, v=lvl: self.set_importance(v)).mark(f"importance-{lvl}")

    def choose_signature(self, model: str) -> None:
        """Signature de ce message : la vôtre (""), un modèle, ou aucune. Remplace celle qui est en place sans toucher au texte ni à la citation."""
        d = self.draft
        d["sig_model"] = model
        account = d.get("account") or (self.cur or {}).get("account", "")
        new_html = compose.swap_signature(d["html"] or "", account, model)
        if getattr(self, "editor", None) is not None:
            d["html"] = new_html
            self.editor.set_value(new_html)

    def account_changed(self, account: str) -> None:
        """Nouvelle boîte d'expédition : la signature suit (si elle a la sienne)."""
        d = self.draft
        new_html = compose.swap_signature(d["html"] or "", account, d.get("sig_model"))
        if new_html != (d["html"] or "") and getattr(self, "editor", None) is not None:
            d["html"] = new_html
            self.editor.set_value(new_html)

    async def open_contacts(self) -> None:
        await contacts_ui.contacts_dialog(self.host, self.write_to, self.contacts_closed)

    def contacts_closed(self) -> None:
        """Le carnet a pu changer (groupes, favoris) : l'éditeur ouvert en dessous reprend ses suggestions."""
        if self.new or self.compose:
            self.reader.refresh()

    def write_to(self, addresses: list[str]) -> None:
        """Depuis le carnet : nouveau message déjà adressé."""
        self.new_message()
        if self.new:
            self.draft["to"] = ", ".join(addresses)
            self.reader.refresh()

    async def open_new_message(self) -> None:
        """Bouton « Nouveau message » et touche « c ». Depuis la page d'un module, qui recouvre le panneau de lecture, on revient d'abord à la dernière liste de mails : le nouveau
        message s'ouvre alors là où on le voit."""
        from mailia import modules
        if self.view in modules.views:
            view, acc, folder = getattr(self, "_mail_ctx", None) or ("inbox", "", "")
            await self.go(view, acc, folder)
        self.new_message()

    def new_message(self) -> None:
        accounts = [k for k, c in sync.ACCOUNTS.items() if c.password]
        if not accounts:
            return ui.notify("Aucun compte configuré (⚙ Paramètres).", type="warning")
        self.draft.update(account=self.account if self.account in accounts else accounts[0], to="", cc="", bcc="", subject="",
                          body="", ins="", tone="neutre", files=[], fwd_total=0, fwd_done=0, quote=False, importance=1, html=compose.initial_html(account=self.account if self.account in accounts else accounts[0]), gen=False)
        self.new, self.cur, self.compose, self.fwd_src = True, None, True, None
        self.draft.update(id=uuid.uuid4().hex, reply_to=None)
        self._saved_sig = self._files_sig = None
        self.root.classes(add="reading")
        self.reader.refresh()
        self.rows_view.refresh()

    async def forward(self, m: dict | None = None) -> None:
        """Transférer : nouveau message avec l'original cité en dessous et ses pièces jointes reprises."""
        m = m or self.cur
        if not m:
            return
        if self.compose or self.new:
            await self._save_draft_now()
        try:
            m = await run.io_bound(lambda: sync.ensure_details(queries.get_message(m["id"])))
            atts = json.loads(m["att_json"]) if m.get("att_json") else []
            cids = htmlmail.cid_refs(htmlmail.sanitize(m["body_html"])) if m.get("body_html") else []
            if cids:  # images incorporées dans le texte (photo envoyée depuis un iPhone, logo…) : elles doivent suivre le transfert
                got = await run.io_bound(sync.inline_images, m, cids)
                body = m["body_html"]
                for cid, uri in got.items():
                    body = re.sub(r"cid:(%3C)?" + re.escape(cid) + r"(%3E)?", lambda _: uri, body, flags=re.I)
                m = {**m, "body_html": body}
            pending = [a for a in atts if not a.get("inline")]  # les pièces jointes arrivent après l'ouverture de la fenêtre (voir _load_forward_files)
        except Exception as e:
            return ui.notify(f"Impossible de préparer le transfert : {e}", type="negative", multi_line=True)
        self.new_message()
        if not self.new:
            return
        acct = m["account"] if m["account"] in sync.ACCOUNTS and sync.ACCOUNTS[m["account"]].password else self.draft["account"]
        subject = m["subject"] or ""
        # « TR: » sans espace avant les deux-points : Exchange ne reconnaît pas « TR : » et ouvrirait une autre conversation
        self.draft.update(account=acct, subject=subject if re.match(r"(?i)\s*(tr|fwd?)\s*:", subject) else "TR: " + subject, files=[], importance=1,
                          html=compose.initial_html(reply_to=m, account=acct, images=True), reply_to="fwd:" + m["id"],  # « fwd: » : à l'envoi, l'original est marqué « transféré »
                          fwd_total=len(pending), fwd_done=0)
        self.fwd_src = m
        self.files_view.refresh()
        self.reader.refresh()  # la fenêtre de rédaction s'ouvre tout de suite ; les pièces jointes viennent s'y ajouter une à une
        if pending:
            background_tasks.create(self._load_forward_files(self.draft["id"], m, pending))

    def fwd_loading(self) -> bool:
        """Des pièces jointes du transfert sont encore en cours de chargement."""
        d = self.draft
        return int(d.get("fwd_total") or 0) > int(d.get("fwd_done") or 0)

    async def _load_forward_files(self, did: str, m: dict, pending: list[dict]) -> None:
        """Charge les pièces jointes d'un message transféré, une à une, pendant que la fenêtre de rédaction est déjà ouverte. S'arrête si le message n'est plus celui-là."""
        failed = []
        for a in pending:
            if self.draft.get("id") != did or not (self.new or self.compose):
                return  # le message a été fermé ou remplacé : ces pièces ne sont plus attendues
            try:
                data, name = await run.io_bound(sync.fetch_attachment, m, a)
            except Exception:  # noqa: BLE001 — une pièce qui ne vient pas ne bloque pas les autres ; on le dit à la fin
                log.warning("transfert : pièce jointe %r non chargée", a.get("name"), exc_info=True)
                failed.append(a.get("name") or "pièce jointe")
                data = None
            if self.draft.get("id") != did:
                return
            if data is not None:
                self.draft["files"].append((name or a.get("name") or "piece-jointe", data, a.get("type") or "application/octet-stream"))
            self.draft["fwd_done"] = int(self.draft.get("fwd_done") or 0) + 1
            self.files_view.refresh()
        if failed:
            ui.notify("Pièce(s) jointe(s) non reprise(s) dans le transfert : " + ", ".join(failed[:5]) + ". Joignez-les à la main ou réessayez.", type="warning", multi_line=True)

    def open_compose(self, all_: bool = False, text: str = "") -> None:
        m = self.cur
        me = sync.ACCOUNTS[m["account"]].email.lower()
        mine = m["sender"].lower() == me  # on répond à un message qu'on a envoyé : les destinataires restent les mêmes
        first = (m["to_addrs"] if mine else m["sender"])
        others = lambda s: [a.strip() for a in (s or "").split(",") if a.strip() and a.strip().lower() not in (me, m["sender"].lower())]
        if all_:
            self.draft.update(to=first if mine else ", ".join([m["sender"], *others(m["to_addrs"])]), cc=", ".join(others(m["cc_addrs"])), bcc="")
        else:
            self.draft.update(to=first, cc="", bcc="")
        html = (compose.fill_template(htmlmail.text_to_html(text), m) + compose.sig_block(m["account"]) + compose.quote_html(m)) if text else compose.initial_html(reply_to=m, account=m["account"])
        self.draft.update(html=html, gen=False)
        if not self.compose:  # nouvelle réponse : nouveau brouillon
            self.draft.update(id=uuid.uuid4().hex, reply_to=m["id"])
            self._saved_sig = self._files_sig = None
        self.compose = True
        self.reader.refresh()

    # ---------- brouillons enregistrés automatiquement ----------
    def _has_content(self) -> bool:
        d = self.draft
        top, _ = compose.split_user_part(d["html"] or "")
        return bool(html_to_text(top).strip() or "<img" in top or d["subject"].strip() or d["to"].strip() or d["files"])

    def _draft_sigs(self) -> tuple:
        d = self.draft
        return ((d["account"] if self.new else (self.cur or {}).get("account", "")), d["to"], d["cc"], d.get("bcc", ""), d["subject"], d["html"], d.get("importance", 1)), \
            tuple((f[0], len(f[1])) for f in d["files"])

    async def _save_draft_now(self) -> bool:
        d = self.draft
        if not (self.compose or self.new) or not d.get("id") or not self._has_content() or self.fwd_loading():  # pas de brouillon à moitié chargé : il perdrait des pièces jointes
            return False
        sig, files_sig = self._draft_sigs()
        if sig == self._saved_sig and files_sig == self._files_sig:
            return False
        account = d["account"] if self.new else (self.cur or {}).get("account", "")
        row = {"id": d["id"], "account": account, "is_new": self.new, "reply_to": d.get("reply_to"),
               "to": d["to"], "cc": d["cc"], "bcc": d.get("bcc", ""), "subject": d["subject"], "html": d["html"], "importance": d.get("importance", 1)}
        await run.io_bound(db.draft_save, row, list(d["files"]) if files_sig != self._files_sig else None)
        self._saved_sig, self._files_sig = sig, files_sig
        if self.save_label is not None:
            try:
                self.save_label.set_text(f"Enregistré à {datetime.now():%H:%M}")
            except Exception:
                pass
        return True

    async def autosave(self) -> None:
        if self.compose or self.new:
            try:
                await self._save_draft_now()
            except Exception:
                log.exception("enregistrement du brouillon")

    async def cancel_compose(self) -> None:
        if self._has_content():
            with self.host, ui.dialog() as dlg, ui.card().classes("w-[460px] max-w-full"):
                ui.label("Que faire de ce message ?").classes("text-h6")
                ui.label("Vous pouvez le garder dans le dossier Brouillons de la boîte pour le reprendre plus tard (même depuis un autre appareil).").classes("text-body2")
                with ui.row().classes("justify-end w-full"):
                    ui.button("Continuer à écrire", on_click=lambda: dlg.submit("stay")).props("flat no-caps")
                    ui.button("Supprimer", on_click=lambda: dlg.submit("delete")).props("flat no-caps color=negative")
                    ui.button("Garder en brouillon", on_click=lambda: dlg.submit("keep")).props("unelevated no-caps color=primary")
            choice = await dlg
            if choice in (None, "stay"):
                return
            if choice == "keep":
                if self.fwd_loading():  # les pièces jointes du transfert arrivent encore : un brouillon enregistré maintenant en perdrait
                    return ui.notify("Les pièces jointes du message transféré sont encore en cours de chargement : réessayez dans un instant.", type="warning")
                await self._save_draft_now()
                ui.notify("Brouillon conservé", type="positive")
                background_tasks.create(run.io_bound(sync.mirror_drafts))  # sans attendre le passage suivant : il apparaît dans le dossier Brouillons
            else:
                db.draft_delete(self.draft["id"])
        elif self.draft.get("id"):
            db.draft_delete(self.draft["id"])
        self.close_compose()
        await self.reload(force=True)

    async def open_server_draft(self, m: dict) -> None:
        """Clic sur un brouillon du dossier Brouillons : il s'ouvre dans l'éditeur (celui écrit ici, avec sa réponse et ses pièces jointes, ou relu du serveur)."""
        try:
            did = await run.io_bound(sync.load_server_draft, m)
        except Exception as e:
            return ui.notify(f"Brouillon illisible : {e}", type="negative", multi_line=True)
        await self.resume_draft(did)

    async def resume_draft(self, did: str) -> None:
        row, files = db.draft_load(did)
        if not row:
            return
        if row["reply_to"] and queries.get_message(row["reply_to"]):
            await self.open(row["reply_to"])
            self.compose = True
        else:
            self.new_message()
        self.draft.update(id=did, to=row["to_addrs"] or "", cc=row["cc"] or "", bcc=row.get("bcc") or "", subject=row["subject"] or "", html=row["html"] or "",
                          files=files, gen=False, reply_to=row["reply_to"], importance=1 if row.get("importance") is None else int(row["importance"]))
        if row["account"] in sync.ACCOUNTS and self.new:
            self.draft["account"] = row["account"]
        self._saved_sig = self._files_sig = None
        if row.get("server_ref") and row.get("updated") == row.get("server_at"):
            # la copie du serveur est déjà à jour (ex : brouillon commencé dans Outlook) : tant qu'on n'y touche pas, rien n'est réenregistré, ni recopié
            self._saved_sig, self._files_sig = self._draft_sigs()
        self.root.classes(add="reading")
        self.reader.refresh()

    # ---------- modèles de réponse ----------
    def use_template(self, t: dict) -> None:
        m = self.cur if (not self.new and self.cur) else None
        added = []
        for key, label in (("to", "À"), ("cc", "Cc"), ("bcc", "Cci")):  # fusion : les destinataires déjà saisis sont conservés, ceux du modèle s'ajoutent
            wanted = contacts_ui.split_addrs(t.get("to_addrs" if key == "to" else key) or "")
            fresh = [a for a in wanted if a not in contacts_ui.split_addrs(self.draft.get(key) or "")]
            if fresh and getattr(self, "rcpt_add", None) and key in self.rcpt_add:
                self.rcpt_add[key](fresh)
                added.append(f"{label} : {', '.join(fresh)}")
                if key == "bcc" and getattr(self, "bcc_field", None) is not None:
                    self.bcc_field.set_visibility(True)  # une copie cachée ne doit jamais s'ajouter à l'insu de l'utilisateur
        if added:
            ui.notify("Destinataires ajoutés — " + " · ".join(added), type="info", multi_line=True)
        ui.run_javascript(f"mailiaInsert({json.dumps(self.editor.html_id)}, {json.dumps(compose.fill_template(t['html'], m))})")
        if t["subject"] and not self.draft["subject"].strip():
            filled = re.sub(r"<[^>]+>", "", compose.fill_template(t["subject"], m))
            self.draft["subject"] = filled
            if self.subject_input is not None:
                self.subject_input.set_value(filled)

    async def save_as_template(self) -> None:
        top, _ = compose.split_user_part(self.draft["html"] or "")
        if not html_to_text(top).strip():
            return ui.notify("Écrivez d'abord le message à enregistrer comme modèle.", type="warning")
        with self.host, ui.dialog() as dlg, ui.card().style("width:560px;max-width:96vw"):
            ui.label("Enregistrer comme modèle").classes("text-h6")
            name = ui.input("Nom du modèle", value=self.draft["subject"] or "").props("outlined dense stack-label autofocus").classes("w-full")
            ui.label("Astuce : écrivez {{prenom}}, {{nom}}, {{date}} ou {{objet}} dans le texte : ils seront remplacés à l'utilisation.").classes("text-caption text-grey")
            rc = {k: contacts_ui.split_addrs(self.draft.get(k) or "") for k in ("to", "cc", "bcc")}
            keep = ui.checkbox("Mémoriser aussi les destinataires", value=True) if any(rc.values()) else None
            if keep:
                ui.label(" · ".join(f"{lbl} : {', '.join(rc[k])}" for k, lbl in (("to", "À"), ("cc", "Cc"), ("bcc", "Cci")) if rc[k])).classes("text-caption text-grey")
            with ui.row().classes("justify-end w-full"):
                ui.button("Annuler", on_click=lambda: dlg.submit(None)).props("flat no-caps")
                ui.button("Enregistrer", on_click=lambda: dlg.submit(name.value)).props("unelevated no-caps color=primary")
        label = await dlg
        if label and label.strip():
            use = bool(keep and keep.value)
            db.template_save(None, label.strip(), self.draft["subject"] or "", htmlmail.sanitize_outgoing(top),
                             ", ".join(rc["to"]) if use else "", ", ".join(rc["cc"]) if use else "", ", ".join(rc["bcc"]) if use else "")
            ui.notify("Modèle enregistré" + (" avec ses destinataires" if use else ""), type="positive")
            self.reader.refresh()

    async def manage_templates(self) -> None:
        with self.host, ui.dialog() as dlg, ui.card().style("width:820px;max-width:96vw"):
            ui.label("Mes modèles de réponse").classes("text-h6")
            ui.label("Variables utilisables : {{prenom}} {{nom}} {{date}} {{objet}} (selon le message auquel vous répondez). Un module qui s'en sert (ex. Photo vers mail) en propose d'autres : voir sa page.").classes("text-caption text-grey")

            @ui.refreshable
            def listing() -> None:
                tpls = db.templates_list()
                if not tpls:
                    ui.label("Aucun modèle.").classes("text-caption")
                for t in tpls:
                    with ui.row().classes("w-full items-center no-wrap gap-2").style("border:1px solid var(--line);border-radius:12px;padding:6px 10px"):
                        with ui.column().classes("gap-0 col").style("min-width:0"):
                            ui.label(t["name"]).style("font-weight:600")
                            ui.label(" ".join(html_to_text(t["html"]).split())[:90]).classes("rmeta").style("white-space:nowrap;overflow:hidden;text-overflow:ellipsis")
                            who = " · ".join(f"{lbl} : {t.get(k)}" for k, lbl in (("to_addrs", "À"), ("cc", "Cc"), ("bcc", "Cci")) if (t.get(k) or "").strip())
                            if who:
                                ui.label("✉ " + who).classes("rmeta").style("white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--accent)")
                        ui.button(icon="edit", on_click=lambda _, t=t: edit(t)).props("flat dense round")
                        ui.button(icon="delete_outline", on_click=lambda _, t=t: drop(t)).props("flat dense round color=negative")

            def drop(t: dict) -> None:
                db.template_delete(t["id"])
                listing.refresh()

            async def edit(t: dict | None) -> None:
                with ui.dialog() as ed, ui.card().style("width:880px;max-width:96vw"):
                    ui.label("Modifier le modèle" if t else "Nouveau modèle").classes("text-h6")
                    name = ui.input("Nom du modèle", value=(t or {}).get("name", "")).props("outlined dense stack-label").classes("w-full").mark("tpl-name")
                    subj = ui.input("Objet (facultatif)", value=(t or {}).get("subject", "")).props("outlined dense stack-label").classes("w-full").mark("tpl-subj")
                    target = {"w": "body"}  # là où un clic sur une variable l'insère : le dernier champ où l'on a cliqué (objet ou texte)
                    subj.on("focus", lambda: target.update(w="subj"))
                    rc = {"to": (t or {}).get("to_addrs", "") or "", "cc": (t or {}).get("cc", "") or "", "bcc": (t or {}).get("bcc", "") or ""}
                    opts = contacts_ui.recipient_options()  # mêmes suggestions (contacts, groupes, favoris) que dans la rédaction d'un message
                    contacts_ui.recipients_field("À (facultatif)", rc, "to", opts)
                    with ui.row().classes("w-full no-wrap gap-2"):
                        with ui.column().classes("col"):
                            contacts_ui.recipients_field("Cc", rc, "cc", opts)
                        with ui.column().classes("col"):
                            contacts_ui.recipients_field("Cci", rc, "bcc", opts)
                    ui.label("Ces adresses s'ajoutent à celles du message quand vous utilisez le modèle, sans les remplacer.").classes("text-caption text-grey")
                    box = {"html": (t or {}).get("html", "<p><br></p>")}
                    from mailia import modules
                    tags = [("Réponse", [("prenom", "prénom de l'interlocuteur"), ("nom", "nom de l'interlocuteur"), ("date", "date du jour"), ("objet", "objet du message")])]
                    tags += [(g["title"], g["vars"] + g["html_vars"]) for g in modules.slots["tplvars"] if g["vars"] or g["html_vars"]]
                    html_names = {n for g in modules.slots["tplvars"] for n, _ in g["html_vars"]}  # variables à contenu HTML (un tableau) : seulement dans le texte
                    ed_box = {}

                    def put(var: str) -> None:
                        token = "{{" + var + "}}"
                        if target["w"] != "subj":
                            return ui.run_javascript(f"mailiaInsert({json.dumps(ed_box['e'].html_id)}, {json.dumps(token)})")
                        if var in html_names:
                            return ui.notify("Cette variable (tableau) ne s'utilise que dans le texte du message.", type="warning")
                        ui.run_javascript("const el=document.getElementById(" + json.dumps("c" + str(subj.id)) + ");if(el){el.focus();const s=el.selectionStart==null?el.value.length:el.selectionStart,e=el.selectionEnd==null?s:el.selectionEnd;"
                                          "el.setRangeText(" + json.dumps(token) + ",s,e,'end');el.dispatchEvent(new Event('input',{bubbles:true}));}")
                    ui.label("Cliquez sur une variable pour l'insérer à l'endroit du curseur, dans l'objet ou dans le texte (le dernier champ où vous avez cliqué) :").classes("text-caption text-grey")
                    for group, items in tags:
                        with ui.row().classes("w-full items-center gap-1").style("flex-wrap:wrap"):
                            ui.label(group + " :").classes("text-caption").style("font-weight:600")
                            for var, hint in items:  # (pas « name » : c'est le champ « Nom du modèle », lu plus bas)
                                ui.button("{{" + var + "}}", on_click=lambda _, n=var: put(n)).props("flat dense no-caps size=sm color=primary").tooltip(hint)
                    ed_box["e"] = make_editor(box["html"], lambda e: box.__setitem__("html", e.value or ""), "200px")
                    ed_box["e"].on("focus", lambda: target.update(w="body"))
                    with ui.row().classes("justify-end w-full"):
                        ui.button("Annuler", on_click=lambda: ed.submit(False)).props("flat no-caps")
                        ui.button("Enregistrer", on_click=lambda: ed.submit(True)).props("unelevated no-caps color=primary").mark("tpl-save")
                if await ed and name.value.strip():
                    clean = lambda v: ", ".join(contacts_ui.split_addrs(v or ""))  # adresses valides seulement, sans doublons
                    db.template_save((t or {}).get("id"), name.value.strip(), subj.value or "", htmlmail.sanitize_outgoing(box["html"]),
                                     clean(rc["to"]), clean(rc["cc"]), clean(rc["bcc"]))
                    listing.refresh()

            listing()
            with ui.row().classes("justify-between w-full"):
                ui.button("Nouveau modèle", icon="add", on_click=lambda: edit(None)).props("outline no-caps dense").mark("tpl-new")
                ui.button("Fermer", on_click=dlg.close).props("flat no-caps")
        await dlg
        try:
            self.reader.refresh()  # absent quand le gestionnaire est ouvert depuis un module
        except Exception:
            pass

    def close_compose(self) -> None:
        self.compose = False
        self.draft["files"] = []
        if self.new:
            self.new = False
            self.root.classes(remove="reading")
        self.reader.refresh()
