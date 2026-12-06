"""Envoi d'une réponse : la case « Archiver la conversation après l'envoi »."""
import asyncio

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
    prov = type("P", (), {"calendar_events": lambda self, a, b: [], "tasks": lambda self: []})()
    real_provider = sync.provider
    monkeypatch.setattr(sync, "provider", lambda key: prov if key == "testbox" else real_provider(key))
    ui.page("/")(main.index_page)
    seen = []
    real = main.Mailbox.__init__
    monkeypatch.setattr(main.Mailbox, "__init__", lambda self, *a, **k: (real(self, *a, **k), seen.append(self))[0])
    return type("Box", (), {"boxes": seen})()


async def _reply_dialog(box, monkeypatch, tick: bool):
    calls = []
    monkeypatch.setattr(sync, "perform_many", lambda msgs, kind, dest=None: calls.append((kind, [x["id"] for x in msgs])))
    add_message("testbox|INBOX|1", sender="alice@example.com", subject="Question")
    b = box.boxes[-1]
    await b.open("testbox|INBOX|1")
    b.draft.update(to="alice@example.com", html="<p>Merci, c'est fait.</p>")
    task = asyncio.create_task(b.send(options=True))
    return b, task, calls


async def test_the_reply_dialog_offers_to_archive_and_does_it(user, box, monkeypatch) -> None:
    await user.open("/")
    b, task, calls = await _reply_dialog(box, monkeypatch, True)
    await user.should_see("Archiver la conversation après l'envoi")
    user.find(marker="send-archive").click()
    user.find(marker="send-go").click()
    await asyncio.wait_for(task, 10)
    assert calls == [("archive", ["testbox|INBOX|1"])]
    assert db.kv_get("send_archive") != "1"  # le choix n'est pas gardé : la case redevient décochée la fois suivante


async def test_without_the_box_ticked_the_conversation_stays(user, box, monkeypatch) -> None:
    await user.open("/")
    b, task, calls = await _reply_dialog(box, monkeypatch, False)
    await user.should_see("Archiver la conversation après l'envoi")
    user.find(marker="send-go").click()
    await asyncio.wait_for(task, 10)
    assert calls == []


async def test_the_box_is_unticked_by_default_even_if_an_older_version_remembered_it(user, box, monkeypatch) -> None:
    await user.open("/")
    db.kv_set("send_archive", "1")  # ancien réglage mémorisé : ignoré
    b, task, calls = await _reply_dialog(box, monkeypatch, False)
    await user.should_see("Archiver la conversation après l'envoi")
    assert user.find(marker="send-archive").elements.pop().value is False
    user.find(marker="send-go").click()
    await asyncio.wait_for(task, 10)
    assert calls == []


def test_a_read_receipt_request_reaches_the_outgoing_queue_and_the_message_headers() -> None:
    from datetime import datetime, timezone
    from mailia import outgoing
    from mailia.providers.imap import ImapProvider
    oid = outgoing.queue("testbox", "a@b.fr", "", "", "Sujet", "<p>x</p>", [], datetime.now(timezone.utc), receipt=True)
    assert db.outbox_get(oid)["receipt"] == 1
    oid2 = outgoing.queue("testbox", "a@b.fr", "", "", "Sujet", "<p>x</p>", [], datetime.now(timezone.utc))
    assert db.outbox_get(oid2)["receipt"] == 0  # par défaut : pas d'accusé
    cfg = sync.ACCOUNTS["testbox"]
    p = ImapProvider(cfg)
    assert p.build("a@b.fr", "S", "texte", receipt=True)["Disposition-Notification-To"] == cfg.email
    assert p.build("a@b.fr", "S", "texte")["Disposition-Notification-To"] is None


async def test_the_send_dialog_offers_a_read_receipt_and_passes_the_choice_on(user, box, monkeypatch) -> None:
    asked = []
    from mailia import outgoing
    real = outgoing.queue
    monkeypatch.setattr(outgoing, "queue", lambda *a, **k: (asked.append(k.get("receipt")), real(*a, **k))[1])
    await user.open("/")
    b, task, calls = await _reply_dialog(box, monkeypatch, True)
    await user.should_see("Demander un accusé de réception")
    user.find(marker="send-receipt").click()
    user.find(marker="send-go").click()
    await asyncio.wait_for(task, 10)
    assert asked == [True]


async def _direct(user, box, monkeypatch, subject: str, html: str = "<p>Merci, c'est fait.</p>"):
    queued = []
    from mailia import outgoing
    real = outgoing.queue
    monkeypatch.setattr(outgoing, "queue", lambda *a, **k: (queued.append((a, k)), real(*a, **k))[1])
    await user.open("/")
    add_message("testbox|INBOX|7", sender="alice@example.com", subject="Question")
    b = box.boxes[-1]
    await b.open("testbox|INBOX|7")
    b.draft.update(to="alice@example.com", subject=subject, html=html, reply_to="testbox|INBOX|7")  # une réponse : pas d'avertissement « première fois »
    return b, queued


async def test_send_goes_straight_out_when_nothing_is_wrong(user, box, monkeypatch) -> None:
    b, queued = await _direct(user, box, monkeypatch, "Re: Question")
    await asyncio.wait_for(b.send(), 10)  # aucune fenêtre à valider : le message est mis en file tout de suite
    assert len(queued) == 1 and queued[0][1].get("receipt") is False and queued[0][1].get("followup_days") == 0


async def test_send_asks_only_when_there_is_a_warning(user, box, monkeypatch) -> None:
    b, queued = await _direct(user, box, monkeypatch, "")  # objet vide
    task = asyncio.create_task(b.send())
    await user.should_see("L'objet est vide.")
    user.find(marker="send-warn-cancel").click()
    await asyncio.wait_for(task, 10)
    assert queued == [], "annulé depuis l'avertissement : rien n'est parti"
    task = asyncio.create_task(b.send())
    await user.should_see("L'objet est vide.")
    user.find(marker="send-warn-go").click()
    await asyncio.wait_for(task, 10)
    assert len(queued) == 1


async def test_the_confirm_each_send_setting_brings_the_full_dialog_back(user, box, monkeypatch) -> None:
    db.kv_set("send_confirm_each", "1")
    b, queued = await _direct(user, box, monkeypatch, "Re: Question")
    task = asyncio.create_task(b.send())
    await user.should_see("Demander un accusé de réception")
    user.find(marker="send-go").click()
    await asyncio.wait_for(task, 10)
    assert len(queued) == 1


async def test_a_default_reminder_is_applied_on_a_direct_send(user, box, monkeypatch) -> None:
    db.kv_set("followup_default", "3")
    db.kv_set("followup_skip_replies", "0")
    b, queued = await _direct(user, box, monkeypatch, "Re: Question")
    await asyncio.wait_for(b.send(), 10)
    assert queued[0][1].get("followup_days") == 3


async def test_the_arrow_menu_choices_send_right_away_with_that_choice(user, box, monkeypatch) -> None:
    b, queued = await _direct(user, box, monkeypatch, "Re: Question")
    await asyncio.wait_for(b.send_with("follow", 5), 10)
    await asyncio.wait_for(b.send_with("receipt", True), 10)
    await asyncio.wait_for(b.send_with("archive", True), 10)
    assert queued[0][1]["followup_days"] == 5 and queued[0][1]["receipt"] is False
    assert queued[1][1]["receipt"] is True
    assert len(queued) == 3


async def test_a_scheduled_send_uses_the_chosen_time(user, box, monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone
    b, queued = await _direct(user, box, monkeypatch, "Re: Question")
    await asyncio.wait_for(b.send(preset={"when": "1h", "custom": ""}), 10)
    at = queued[0][0][7]  # l'heure d'envoi : environ une heure plus tard
    assert timedelta(minutes=50) < at - datetime.now(timezone.utc) < timedelta(minutes=70)


def test_api_send_hint_future_only(tmp_path):
    """Heure d'envoi demandée par une clé d'API : reprise seulement si elle est dans le futur, sinon ignorée (jamais d'erreur)."""
    from datetime import datetime, timedelta

    from mailia.ui_outbox import OutboxMixin
    fut = (datetime.now().astimezone() + timedelta(hours=3)).isoformat()
    past = (datetime.now().astimezone() - timedelta(hours=3)).isoformat()
    db.kv_set("api_send_at:d-fut", fut)
    db.kv_set("api_send_at:d-past", past)
    db.kv_set("api_send_at:d-bad", "pas une date")
    assert len(OutboxMixin.api_send_hint("d-fut")) == 16 and "T" in OutboxMixin.api_send_hint("d-fut")
    assert OutboxMixin.api_send_hint("d-past") == ""
    assert OutboxMixin.api_send_hint("d-bad") == ""
    assert OutboxMixin.api_send_hint("d-none") == ""
    assert OutboxMixin.api_send_hint(None) == ""


def test_send_ignores_second_click_while_sending():
    """Un second clic sur Envoyer pendant un envoi en cours ne fait rien (pas de double envoi)."""
    from mailia.ui_outbox import OutboxMixin
    obj = OutboxMixin.__new__(OutboxMixin)
    obj._sending = True
    called = []

    async def fake(options, preset):
        called.append(1)
    obj._send = fake
    asyncio.run(obj.send())
    assert called == [] and obj._sending is True
    obj._sending = False
    asyncio.run(obj.send())
    assert called == [1] and obj._sending is False
