"""En-tête d'un message : un message envoyé à des centaines de personnes ne repousse pas son texte hors de l'écran (destinataires repliés, dépliables dans un cadre qui défile)."""
import asyncio

import pytest
from conftest import add_message
from nicegui import ui

import main
from mailia import queries, sync


@pytest.fixture
def box(monkeypatch):
    monkeypatch.setattr(sync, "run_cycle", lambda: None)
    ui.page("/")(main.index_page)
    seen = []
    real = main.Mailbox.__init__
    monkeypatch.setattr(main.Mailbox, "__init__", lambda self, *a, **k: (real(self, *a, **k), seen.append(self))[0])
    return seen


def test_split_keeps_a_comma_inside_a_quoted_name() -> None:
    got = main.Mailbox.split_recipients('"Dupont, Jean" <jean@x.fr>, marie@x.fr,  paul@x.fr ;x')
    assert got == ['"Dupont, Jean" <jean@x.fr>', "marie@x.fr", "paul@x.fr ;x"]
    assert main.Mailbox.split_recipients("") == [] and main.Mailbox.split_recipients(" , ,") == []


async def test_a_message_sent_to_hundreds_shows_a_short_line_and_unfolds_on_demand(user, box) -> None:
    many = ", ".join(f"personne{i}@exemple.fr" for i in range(300))
    add_message("testbox|INBOX|1", subject="Invitation", sender="cave@example.com", to_addrs=many)
    add_message("testbox|INBOX|2", subject="Réunion", sender="a@example.com", to_addrs="a@x.fr, b@x.fr, c@x.fr")
    await user.open("/")
    b = box[-1]
    await b.open("testbox|INBOX|1")
    await asyncio.sleep(0.4)
    await user.should_see("… et 297 autres")
    await user.should_see("Afficher les 300 destinataires")
    assert len(b.split_recipients(many)) == 300
    labels = [e for e in user.client.elements.values() if isinstance(e, ui.label) and not e.is_deleted]  # (user.find ne voit pas les éléments masqués)
    short = [e for e in labels if "… et 297 autres" in str(e.text)][0]
    full = [e for e in labels if str(e.text).count("@exemple.fr") == 300][0]
    assert short.visible and not full.visible, "au départ : la ligne courte seulement"
    user.find(marker="rcpt-toggle").click()
    await asyncio.sleep(0.2)
    assert full.visible and not short.visible and full._style.get("max-height") == "140px" and full._style.get("overflow") == "auto", "déplié : tous les destinataires dans un cadre qui défile"
    user.find(marker="rcpt-toggle").click()
    await asyncio.sleep(0.2)
    assert short.visible and not full.visible, "replié de nouveau"
    # peu de destinataires : la ligne reste telle quelle, sans bouton
    await b.open("testbox|INBOX|2")
    await asyncio.sleep(0.4)
    await user.should_see("À : a@x.fr, b@x.fr, c@x.fr")
    await user.should_not_see(marker="rcpt-toggle")
