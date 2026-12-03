"""Sans clé d'IA, aucune fonction IA n'est affichée ; elles apparaissent dès qu'une clé est enregistrée. Aperçus de pièces jointes : thème de l'appli."""
from datetime import datetime

import pytest
from nicegui import ui
from nicegui.testing import User

import main
from mailia import config, db, sync
from mailia.ui_settings import _tab_ia, _tab_prm, _tab_rules
from tests.conftest import add_message


def test_ai_needs_both_the_switch_and_a_key(monkeypatch):
    for k in ("ANTHROPIC_API_KEY", "ONEMIN_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert config.ai_switch() and not config.ai_has_key() and not config.ai_enabled()  # activé par défaut, mais aucune clé : inactif
    monkeypatch.setenv("ONEMIN_API_KEY", "k")
    assert config.ai_enabled()  # la clé de n'importe quel fournisseur suffit
    monkeypatch.setenv("AI_ENABLED", "0")
    assert config.ai_has_key() and config.ai_switch() is False and not config.ai_enabled()  # interrupteur coupé : inactif malgré la clé


@pytest.fixture
def mailbox(monkeypatch):
    monkeypatch.setattr(sync, "run_cycle", lambda: None)
    ui.page("/")(main.index_page)
    db.kv_set("brief_day", datetime.now().strftime("%Y-%m-%d"))
    add_message(mid="testbox|INBOX|1", subject="Devis chaudière", summary="Marie demande la validation du devis.", category="action", priority=3,
                needs_reply=1, ai_at="2026-10-01T10:05:00+00:00")


async def test_without_a_key_no_ai_element_is_shown(user: User, mailbox, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    await user.open("/")
    await user.should_see("Devis chaudière")
    for hidden in ("Brief du jour", "Demander à ma boîte", "À traiter", "Marie demande la validation du devis.", "Urgent", "Réponse attendue"):
        await user.should_not_see(hidden)
    user.find(marker="row-testbox|INBOX|1").click()
    await user.should_see("Répondre")
    for hidden in ("Réponse IA", "Résumé IA", "Analyser ce message"):
        await user.should_not_see(hidden)


async def test_with_a_key_the_ai_elements_are_back(user: User, mailbox) -> None:
    await user.open("/")
    await user.should_see("Devis chaudière")
    await user.should_see("Brief du jour")
    await user.should_see("Demander à ma boîte")
    await user.should_see("Marie demande la validation du devis.")


async def test_settings_explain_why_ai_is_hidden(user: User, monkeypatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY")

    @ui.page("/ia")
    def page():
        f = {"AI_ENABLED": True, "AI_PROVIDER": "anthropic", "ANTHROPIC_API_KEY": "", "ONEMIN_API_KEY": "", "OAI_API_KEY": "", "OAI_BASE_URL": "", "OAI_VISION": "auto", "OAI_PRICE_IN": 0, "OAI_PRICE_OUT": 0, "AI_FALLBACK": True, "AI_UNREAD_ONLY": True,
             "AI_MAX_AGE_DAYS": 30, **{f"MODEL_{t}": "claude-haiku-4-5" for t in config.TASKS}, **{f"MODEL1_{t}": "" for t in config.TASKS}, **{f"MODEL2_{t}": "" for t in config.TASKS},
             **{f"PROVIDER_{t}": "default" for t in config.TASKS}}
        _tab_ia(f)
        _tab_prm(f, ui.row())
        _tab_rules(sync.ACCOUNTS, ui.row())

    await user.open("/ia")
    await user.should_see("Aucune clé d'API n'est enregistrée")
    await user.should_see("Ces consignes règlent le travail de l'IA")
    await user.should_see("Créer une règle passe par l'IA")
    await user.should_not_see("Interpréter la règle")


def test_attachment_preview_frame_follows_the_app_theme():
    from mailia.ui_assets import CSS
    assert "body.body--dark .pvframe{filter:invert(1) hue-rotate(180deg)" in CSS  # en thème sombre, comme les mails
    import inspect
    from mailia import ui_files
    src = inspect.getsource(ui_files)
    assert 'classes("pvframe")' in src and "background:#fff" not in src.split("pvframe")[1].split("\n")[0]  # plus de fond blanc imposé


async def test_summary_switch_hides_the_summary_but_keeps_the_ai_card(user: User, mailbox) -> None:
    """Réglage « Afficher le résumé de l'IA » éteint : plus de résumé dans la carte du message (la ligne de la liste est cachée par le CSS) ; la catégorie et le reste de l'IA restent."""
    import asyncio
    summary = "Marie demande la validation du devis."

    def count() -> int:
        return len([e for e in user.client.elements.values() if isinstance(e, ui.label) and not e.is_deleted and str(e.text) == summary])

    async def open_the_message() -> None:
        for _ in range(100):  # la liste se dessine un peu après la page : sur un ordinateur lent (Windows), on attend la ligne au lieu de cliquer dans le vide
            if any("row-testbox|INBOX|1" in getattr(e, "_markers", []) and not e.is_deleted for e in user.client.elements.values()):
                break
            await asyncio.sleep(0.1)
        user.find(marker="row-testbox|INBOX|1").click()
        await user.should_see("Classé :", retries=50)
    db.kv_set("show_summaries", "1")
    await user.open("/")
    await open_the_message()
    assert count() == 2, "réglage allumé : le résumé est dans la liste et dans la carte du message"
    await user.should_see("✦ Résumé IA")
    db.kv_set("show_summaries", "0")
    await user.open("/")
    await user.should_see("Brief du jour")  # le reste de l'IA est là
    await open_the_message()  # la carte garde la catégorie
    await user.should_not_see("✦ Résumé IA")
    assert count() == 1, "réglage éteint : plus de résumé dans la carte du message"
    db.kv_set("show_summaries", "1")
