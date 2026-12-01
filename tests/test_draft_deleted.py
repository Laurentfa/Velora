"""Un brouillon supprimé depuis la liste du dossier Brouillons ne doit pas rester ouvert dans l'éditeur, ni réapparaître."""
import pytest
from conftest import add_message
from nicegui import ui

import main
from mailia import config, db, queries, sync


@pytest.fixture
def box(monkeypatch):
    monkeypatch.setattr(sync, "run_cycle", lambda: None)
    monkeypatch.setattr(config, "ai_enabled", lambda: True)
    monkeypatch.setattr(queries, "_refresh_headline", lambda sig, items: None)
    calls = []
    prov = type("P", (), {"calendar_events": lambda self, a, b: [], "tasks": lambda self: [], "delete": lambda self, folder, uid: calls.append((folder, uid))})()
    real_provider = sync.provider
    monkeypatch.setattr(sync, "provider", lambda key: prov if key == "testbox" else real_provider(key))
    ui.page("/")(main.index_page)
    seen = []
    real = main.Mailbox.__init__
    monkeypatch.setattr(main.Mailbox, "__init__", lambda self, *a, **k: (real(self, *a, **k), seen.append(self))[0])
    return seen, calls


async def test_deleting_the_open_draft_from_the_list_closes_the_editor_and_forgets_the_draft(user, box) -> None:
    seen, calls = box
    add_message("testbox|INBOX|1", subject="Bienvenue", sender="no-reply@exemple.com")
    add_message("testbox|Drafts|D1", subject="RE: Bienvenue", sender="moi@example.org", folder="Drafts")
    db.draft_save({"id": "dr1", "account": "testbox", "is_new": False, "reply_to": "testbox|INBOX|1", "to": "no-reply@exemple.com", "cc": "", "bcc": "",
                   "subject": "RE: Bienvenue", "html": "<p>Merci</p>", "importance": 1}, None)
    db.draft_set_server("dr1", "D1", db.draft_load("dr1")[0]["updated"], "Drafts")
    await user.open("/")
    b = seen[-1]
    await b.resume_draft("dr1")
    assert b.compose and b.draft["id"] == "dr1" and b.cur and b.cur["id"] == "testbox|INBOX|1"
    await b.swipe_act(queries.get_message("testbox|Drafts|D1"), "delete")
    assert calls == [("Drafts", "D1")]  # supprimé sur le serveur
    assert not b.compose and b.cur is None  # l'éditeur et le message affiché se sont fermés
    assert db.draft_load("dr1")[0] is None  # et le brouillon local n'existe plus : rien ne le recréera


async def test_deleting_another_message_leaves_the_open_editor_alone(user, box) -> None:
    seen, calls = box
    add_message("testbox|INBOX|1", subject="Bienvenue", sender="no-reply@exemple.com")
    add_message("testbox|INBOX|2", subject="Autre", sender="x@y.fr")
    db.draft_save({"id": "dr2", "account": "testbox", "is_new": False, "reply_to": "testbox|INBOX|1", "to": "no-reply@exemple.com", "cc": "", "bcc": "",
                   "subject": "RE: Bienvenue", "html": "<p>Merci</p>", "importance": 1}, None)
    await user.open("/")
    b = seen[-1]
    await b.resume_draft("dr2")
    await b.swipe_act(queries.get_message("testbox|INBOX|2"), "delete")
    assert b.compose and db.draft_load("dr2")[0] is not None


async def test_deleting_a_stale_list_row_of_the_open_draft_still_closes_the_editor_and_removes_the_current_copy(user, box) -> None:
    """Exchange crée un nouvel élément à chaque enregistrement et supprime l'ancien : la liste peut montrer l'ancienne copie (D1) alors que le brouillon pointe déjà sur la nouvelle (D2).
    La corbeille de cette ligne doit fermer l'éditeur, oublier le brouillon et supprimer la copie actuelle, sinon l'éditeur le recrée."""
    seen, calls = box
    add_message("testbox|INBOX|1", subject="Bienvenue", sender="no-reply@exemple.com")
    add_message("testbox|Drafts|D1", subject="TR: Bienvenue", sender="moi@example.org", folder="Drafts")  # la ligne affichée : l'ancienne copie
    db.draft_save({"id": "dr3", "account": "testbox", "is_new": False, "reply_to": "testbox|INBOX|1", "to": "a@b.fr", "cc": "", "bcc": "",
                   "subject": "TR: Bienvenue", "html": "<p>Merci</p>", "importance": 1}, None)
    at = db.draft_load("dr3")[0]["updated"]
    db.draft_set_server("dr3", "D1", at, "Drafts")
    db.draft_set_server("dr3", "D2", at, "Drafts")  # un nouvel enregistrement : la copie actuelle est D2
    assert db.draft_by_ref("testbox", "D2")["id"] == "dr3" and db.draft_by_ref("testbox", "D1")["id"] == "dr3"
    await user.open("/")
    b = seen[-1]
    await b.resume_draft("dr3")
    assert b.compose and b.draft["id"] == "dr3"
    await b.swipe_act(queries.get_message("testbox|Drafts|D1"), "delete")
    assert not b.compose and b.cur is None
    assert db.draft_load("dr3")[0] is None
    gone = db.drafts_gone()
    assert [g["ref"] for g in gone] == ["D2"]  # la copie actuelle sera retirée du serveur au prochain passage
    for g in gone:
        db.draft_gone_done(g["id"])  # (la base de ces essais est partagée : on ne laisse rien en attente pour les autres)


def test_old_refs_are_kept_bounded_and_never_include_the_current_one() -> None:
    db.draft_save({"id": "dr4", "account": "testbox", "is_new": True, "reply_to": None, "to": "", "cc": "", "bcc": "", "subject": "x", "html": "<p>x</p>", "importance": 1}, None)
    at = db.draft_load("dr4")[0]["updated"]
    for ref in ("R1", "R2", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R1"):
        db.draft_set_server("dr4", ref, at, "Drafts")
    row = db.draft_load("dr4")[0]
    import json
    olds = json.loads(row["old_refs"])
    assert row["server_ref"] == "R1" and "R1" not in olds and len(olds) == db.OLD_REFS_KEPT and olds[0] == "R8"
    assert db.draft_by_ref("testbox", "R8")["id"] == "dr4" and db.draft_by_ref("testbox", "R1")["id"] == "dr4" and db.draft_by_ref("testbox", "R2") is None  # trop ancienne : oubliée
    assert db.draft_by_ref("autre", "R8") is None and db.draft_by_ref("testbox", "inconnue") is None and db.draft_by_ref("testbox", "") is None
    db.draft_delete("dr4", keep_server=True)


def test_ews_delete_of_an_already_gone_message_is_not_an_error() -> None:
    from types import SimpleNamespace

    from exchangelib.errors import ErrorItemNotFound

    from mailia.providers import ews
    cls = next(v for v in vars(ews).values() if isinstance(v, type) and "save_draft" in vars(v))
    for exc in (ErrorItemNotFound("gone"), RuntimeError("Message introuvable sur le serveur")):
        def missing(uid, exc=exc):
            raise exc
        cls.delete(SimpleNamespace(_item=missing), "Drafts", "D1")  # pas d'exception : le résultat voulu (message disparu) est atteint
    boom = SimpleNamespace(_item=lambda uid: SimpleNamespace(move_to_trash=lambda: (_ for _ in ()).throw(ValueError("autre erreur"))))
    with pytest.raises(ValueError):
        cls.delete(boom, "Drafts", "D1")  # une autre erreur reste une erreur
