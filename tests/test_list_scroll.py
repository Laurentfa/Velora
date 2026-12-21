"""Un mail qui arrive pendant qu'on range la liste ne ramène pas la liste tout en haut : le même mail reste au même endroit de l'écran (sauf si la liste est déjà en haut)."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from conftest import add_message
from nicegui import Client, ui

import main
from mailia import sync


@pytest.fixture
def box(monkeypatch):
    monkeypatch.setattr(sync, "run_cycle", lambda: None)
    ui.page("/")(main.index_page)
    seen = []
    real = main.Mailbox.__init__
    monkeypatch.setattr(main.Mailbox, "__init__", lambda self, *a, **k: (real(self, *a, **k), seen.append(self))[0])
    return seen


def _when(minutes_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()


async def test_a_new_mail_keeps_the_list_where_it_was(user, box, monkeypatch) -> None:
    for i in range(1, 6):
        add_message(f"testbox|INBOX|{i}", subject=f"Ancien {i}", sender="a@example.com", date=_when(60 + i))
    await user.open("/")
    b = box[-1]
    await b.go("inbox", "", "")  # la liste de la boîte de réception (au démarrage, c'est le brief du jour)
    await asyncio.sleep(0.5)
    codes: list = []

    def fake_js(self, code, *a, **k):
        codes.append(code)
        fut = asyncio.get_running_loop().create_future()
        fut.set_result(True)
        return fut
    monkeypatch.setattr(Client, "run_javascript", fake_js)
    # un nouveau mail arrive en haut pendant qu'on est dans la liste : le navigateur retient le premier mail visible, puis le remet au même endroit
    add_message("testbox|INBOX|9", subject="Tout nouveau", sender="n@example.com", date=_when(0))
    await b.reload()
    await asyncio.sleep(0.3)
    mine = [c for c in codes if "scrollTop" in c]
    assert len(mine) == 1, "un seul envoi au navigateur, sans réponse à attendre"
    js = mine[0]
    assert "scrollTop<=8" in js and "return;" in js, "liste tout en haut : rien n'est fait (le nouveau mail s'y voit)"
    assert "[data-marker^=" in js and "row-" in js and "setTimeout(tick" in js and "n++>100" in js and "'wheel'" in js and f'"c{b.rows_area.id}"' in js, "le premier mail visible est retenu, puis remis après chaque étape du redessin"
    await user.should_see("Tout nouveau")
    # un autre mail arrive : même chose, toujours sans attente
    codes.clear()
    add_message("testbox|INBOX|10", subject="Encore un", sender="n@example.com", date=_when(0))
    await b.reload()
    await asyncio.sleep(0.3)
    assert len([c for c in codes if "scrollTop" in c]) == 1
    await user.should_see("Encore un")
    # autre liste (on change de vue) : repart du haut, la position n'est pas conservée
    codes.clear()
    await b.go("unread", "", "")
    await asyncio.sleep(0.4)
    assert not [c for c in codes if "scrollTop" in c], "changement de vue : la position n'est pas conservée"


async def test_archiving_a_mail_keeps_the_list_where_it_was(user, box, monkeypatch) -> None:
    """Un mail archivé ou supprimé disparaît de la liste : la liste ne remonte pas en haut ; sur un ordinateur lent la position est réessayée jusqu'à ce que les lignes soient revenues."""
    from mailia import db
    for i in range(1, 7):
        add_message(f"testbox|INBOX|{i}", subject=f"Ancien {i}", sender="a@example.com", date=_when(60 + i))
    await user.open("/")
    b = box[-1]
    await b.go("inbox", "", "")
    await asyncio.sleep(0.5)
    codes: list = []

    def fake_js(self, code, *a, **k):
        codes.append(code)
        fut = asyncio.get_running_loop().create_future()
        fut.set_result(True)
        return fut
    monkeypatch.setattr(Client, "run_javascript", fake_js)
    with db.conn() as c:  # le mail disparaît de la boîte (archivé)
        c.execute("DELETE FROM messages WHERE id=?", ("testbox|INBOX|3",))
    await b.reload(force=True)
    await asyncio.sleep(0.3)
    mine = [c for c in codes if "scrollTop" in c]
    assert len(mine) == 1, "un mail qui disparaît de la liste : la position est retenue et remise"
    assert "setTimeout(tick" in mine[0] and "n++>100" in mine[0], "la position est réessayée tant que la liste n'est pas revenue (ordinateur lent)"
