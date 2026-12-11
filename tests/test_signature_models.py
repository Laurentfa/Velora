"""Modèles de signature (Noël) : choix à la rédaction, bascule automatique en décembre."""
from datetime import datetime

import pytest
from conftest import add_message
from nicegui import ui

import main
from mailia import compose, config, db, htmlmail, queries, sync


def test_every_model_survives_the_outgoing_cleaning() -> None:
    from mailia import htmlmail
    for key in compose.STARTER_MODELS:
        out = htmlmail.sanitize_outgoing(compose.model_html(key))
        assert "<table" in out and "border" in out and "color" in out and "{{" not in out


def test_the_name_is_escaped_into_the_model(monkeypatch) -> None:
    monkeypatch.setattr(config, "signature", lambda: "Marie <b>Dupont</b>")
    assert "<b>Dupont</b>" not in compose.model_html("noel_classique") and "Marie &lt;b&gt;" in compose.model_html("noel_classique")


def test_december_default_is_switchable(monkeypatch) -> None:
    class Dec(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 10)
    monkeypatch.setattr(compose, "datetime", Dec)
    assert compose.default_model() == "noel_classique"
    assert "Joyeux Noël" in compose.sig_block("")
    db.kv_set("sig_xmas_auto", "0")
    assert compose.default_model() is None and "Joyeux Noël" not in compose.sig_block("")
    db.kv_set("sig_xmas_auto", "1")
    db.kv_set("sig_xmas_model", "noel_dore")
    assert "Joyeuses fêtes" in compose.sig_block("")


def test_no_christmas_signature_outside_december(monkeypatch) -> None:
    class Oct(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 10)
    monkeypatch.setattr(compose, "datetime", Oct)
    assert compose.default_model() is None and "Joyeux Noël" not in compose.sig_block("")


def test_swapping_models_keeps_text_and_quote() -> None:
    html = compose.initial_html(account="") .replace("<p><br></p>", "<p>Bonjour</p>") + '<hr><blockquote>cité</blockquote>'
    out = compose.swap_signature(html, "", "noel_dore")
    assert "Joyeuses fêtes" in out and "<p>Bonjour</p>" in out and out.endswith("<blockquote>cité</blockquote>")
    back = compose.swap_signature(out, "", compose.NO_SIGNATURE)
    assert "msig" not in back and "<blockquote>cité</blockquote>" in back
    again = compose.swap_signature(back, "", "voeux_sobres")
    assert again.count('class="msig"') == 1 and again.index("msig") < again.index("<hr")


@pytest.fixture
def box(monkeypatch):
    monkeypatch.setattr(sync, "run_cycle", lambda: None)
    monkeypatch.setattr(config, "ai_enabled", lambda: True)
    monkeypatch.setattr(queries, "_refresh_headline", lambda sig, items: None)
    ui.page("/")(main.index_page)
    seen = []
    real = main.Mailbox.__init__
    monkeypatch.setattr(main.Mailbox, "__init__", lambda self, *a, **k: (real(self, *a, **k), seen.append(self))[0])
    return seen


async def test_the_model_can_be_chosen_when_replying_and_forwarding(user, box) -> None:
    add_message("testbox|INBOX|1", subject="Devis", sender="alice@example.com", to_addrs="moi@example.org")
    await user.open("/")
    b = box[-1]
    await b.open("testbox|INBOX|1")
    await b.forward(queries.get_message("testbox|INBOX|1"))
    await user.should_see("Modèle de signature")
    b.choose_signature("noel_dore")
    assert "Joyeuses fêtes" in b.draft["html"] and b.draft["html"].count('class="msig"') == 1 and "TR:" in b.draft["subject"]
    b.choose_signature(compose.NO_SIGNATURE)
    assert "msig" not in b.draft["html"]


def test_user_models_can_be_created_edited_and_deleted() -> None:
    mid = compose.save_user_model(None, "Ma carte de vœux", '<p style="color:#c62828">Bonne année {{nom}}</p><script>x()</script>')
    assert compose.user_models()[mid][0] == "Ma carte de vœux" and "script" not in compose.user_models()[mid][1]
    assert mid in compose.all_models() and "Bonne année" in compose.sig_block("", mid)
    assert compose.save_user_model(mid, "Renommé", "<p>Autre</p>") == mid and len(compose.user_models()) == 4 and compose.user_models()[mid][0] == "Renommé"
    db.kv_set("sig_xmas_model", mid)
    assert compose.christmas_model() == mid
    compose.delete_user_model(mid)
    assert mid not in compose.all_models() and compose.christmas_model() == "noel_classique"
    for key in list(compose.all_models()):  # les modèles de départ aussi se suppriment, sans qu'ils reviennent
        compose.delete_user_model(key)
    assert compose.all_models() == {} and compose.default_model() is None and compose.christmas_model() == ""


async def test_the_manager_can_duplicate_and_delete(user, box) -> None:
    ui.page("/gm")(lambda: ui.button("ouvrir", on_click=lambda: __import__("mailia.ui_sigmodels", fromlist=["x"]).signature_models_dialog(None)))
    await user.open("/gm")
    user.find("ouvrir").click()
    await user.should_see("Noël doré")
    user.find(marker="sigm-dup-noel_dore").click()
    await user.should_see("Noël doré (copie)")
    mid = [k for k in compose.user_models() if k not in compose.STARTER_MODELS][0]
    user.find(marker=f"sigm-del-{mid}").click()
    await user.should_not_see("Noël doré (copie)")
    user.find(marker="sigm-del-noel_classique").click()
    await user.should_not_see("Noël classique")
    assert "noel_classique" not in compose.user_models()


def test_starting_models_keep_the_ones_created_before() -> None:
    db.kv_set("sig_models_user", '[{"id": "u1", "name": "Ancien", "html": "<p>x</p>"}]')
    assert "u1" in compose.user_models() and "noel_dore" in compose.user_models()


async def test_the_main_signature_can_be_copied_without_touching_it(user, box) -> None:
    from mailia import db
    db.kv_set("signature_html", "<p>Laurent <b>Fauvel</b></p>")
    ui.page("/gm2")(lambda: ui.button("ouvrir", on_click=lambda: __import__("mailia.ui_sigmodels", fromlist=["x"]).signature_models_dialog(None)))
    await user.open("/gm2")
    user.find("ouvrir").click()
    await user.should_see(marker="sigm-copy-main")
    user.find(marker="sigm-copy-main").click()
    await user.should_see(marker="sigm-save")  # la copie s'ouvre dans l'éditeur
    copies = {k: v for k, v in compose.user_models().items() if v[0] == "Ma signature (copie)"}
    assert len(copies) == 1 and "Laurent" in next(iter(copies.values()))[1] and "Fauvel" in next(iter(copies.values()))[1]
    assert db.kv_get("signature_html") == "<p>Laurent <b>Fauvel</b></p>"  # l'originale n'a pas bougé


def test_the_signature_editor_can_show_the_html_source() -> None:
    from mailia.ui_common import _editor_config
    def names(toolbar):  # les boutons, y compris ceux rangés dans une liste déroulante (« Plus »)
        out = []
        for group in toolbar:
            for item in group:
                out += item["options"] if isinstance(item, dict) else [item]
        return out
    assert "viewsource" in names(_editor_config(source=True)[0])
    assert "viewsource" not in names(_editor_config()[0])  # pas dans l'éditeur des messages


def test_the_images_of_a_model_are_embedded_like_those_of_the_main_signature(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(compose, "_fetch_signature_image", lambda url: (calls.append(url), (b"\x89PNG-fake", "image/png"))[1])
    mid = compose.save_user_model(None, "Avec image", '<table><tr><td><img src="http://exemple.fr/voeux.jpg" width="100" height="200"></td><td>Texte</td></tr></table>')
    block = compose.sig_block("", mid)
    assert "data:image/png;base64," in block and "http://exemple.fr/voeux.jpg" not in block and calls == ["http://exemple.fr/voeux.jpg"]
    sent = compose.embed_signature_images(htmlmail.sanitize_outgoing(f'<div class="msig">{compose.model_html(mid)}</div>'))  # à l'envoi aussi
    assert "data:image/png;base64," in sent
    other = compose.embed_signature_images('<img src="http://autre.fr/pistage.png">')  # une image qui n'est ni d'un modèle ni de la signature reste telle quelle
    assert "pistage.png" in other and "data:" not in other


async def test_a_new_model_is_saved_from_the_editor(user, box) -> None:
    ui.page("/gm3")(lambda: ui.button("ouvrir", on_click=lambda: __import__("mailia.ui_sigmodels", fromlist=["x"]).signature_models_dialog(None)))
    await user.open("/gm3")
    user.find("ouvrir").click()
    await user.should_see(marker="sigm-new")
    user.find(marker="sigm-new").click()
    await user.should_see(marker="sigm-save")
    user.find(marker="sigm-save").click()  # sans nom : rien n'est créé, et on le dit
    await user.should_see("Donnez un nom au modèle.")
    user.find(marker="sigm-name").type("Mon modèle neuf")
    user.find(marker="sigm-save").click()
    await user.should_see("Modèle enregistré.")
    assert any(v[0] == "Mon modèle neuf" for v in compose.user_models().values())
    await user.should_see("Mon modèle neuf")


async def test_settings_open_even_when_every_signature_model_was_deleted(user, box) -> None:
    from mailia import ui_settings
    for key in list(compose.all_models()):
        compose.delete_user_model(key)
    ui.page("/st")(lambda: ui_settings._tab_aff({"SIG_ON": True, "SIG_HTML": ""}))
    await user.open("/st")
    await user.should_see("Signature de Noël")
