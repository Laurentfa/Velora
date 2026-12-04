"""Synchronisation interrompue : message dans la pastille d'avertissement, connexions remises à zéro au réveil ou au changement de réseau."""
import time

from mailia import health, sync


def test_stalled_minutes_only_after_ten_minutes_and_with_accounts(monkeypatch):
    monkeypatch.setattr(sync, "ACCOUNTS", {"a": object()})
    monkeypatch.setattr(sync, "_last_success", 1000.0)
    assert sync.stalled_minutes(1000.0 + 9 * 60) == 0
    assert sync.stalled_minutes(1000.0 + 25 * 60) == 25
    monkeypatch.setattr(sync, "ACCOUNTS", {})
    assert sync.stalled_minutes(1000.0 + 25 * 60) == 0, "aucune boîte : rien à signaler"


def test_health_says_the_sync_is_interrupted(monkeypatch):
    monkeypatch.setattr(sync, "ACCOUNTS", {"a": object()})
    monkeypatch.setattr(sync, "_last_success", time.monotonic() - 30 * 60)
    assert any("Synchronisation interrompue depuis 30 min" in p for p in health.problems())
    monkeypatch.setattr(sync, "_last_success", time.monotonic())
    assert not any("Synchronisation interrompue" in p for p in health.problems())


def test_reset_all_forgets_every_connection(monkeypatch):
    monkeypatch.setattr(sync, "ACCOUNTS", {"a": object(), "b": object()})
    monkeypatch.setattr(sync, "_providers", {"a": 1, "b": 2, "c": 3})
    sync.reset_all("essai")
    assert sync._providers == {"c": 3}


def test_local_address_is_a_string():
    assert isinstance(sync.local_address(), str)
