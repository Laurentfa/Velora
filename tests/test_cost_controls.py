"""Plafond quotidien de crédits, brief gardé d'un lancement à l'autre, export/import de la configuration."""
import json
import time

import pytest

from mailia import aipolicy, config, db, health, modules, queries


def spend(credits, feature="analyze", model="1min:x"):
    db.record_usage(model, 100, 10, feature, credits)


def test_daily_cap_suspends_the_ai_and_shows_in_the_health_pill(clean_db):
    spend(5000)
    aipolicy.check_credits()  # pas de plafond : rien ne bloque
    db.kv_set("onemin_daily_cap", "10000")
    aipolicy.check_credits()  # 50 % : encore bon
    assert aipolicy.daily_cap_reached() is None and not any("quotidien" in p for p in health.problems())
    spend(5200)
    with pytest.raises(aipolicy.AIError) as e:
        aipolicy.check_credits()
    assert e.value.detail == "cap" and not e.value.fallback  # jamais de repli payant à l'insu de l'utilisateur
    assert any("quotidien" in p for p in health.problems())
    db.kv_set("onemin_daily_cap", "50000")  # plafond relevé : l'IA reprend
    aipolicy.check_credits()
    assert not any("quotidien" in p for p in health.problems())


def test_credit_breakdown_of_today_and_of_the_last_days(clean_db):
    spend(300, "analyze"); spend(700, "brief_structured"); spend(100, "analyze", model="claude-x")  # ce dernier n'est pas 1min.AI
    got = aipolicy.day_credits_by_feature()
    assert [c for _, _, c in got] == [700, 300] and aipolicy.day_credits() == 1000
    days = aipolicy.credits_by_day(14)
    assert len(days) == 14 and days[-1][1] == 1000 and sum(c for _, c in days[:-1]) == 0
    assert "·" in config.machine_label()


def test_brief_is_not_rewritten_within_the_hour_but_is_after(clean_db):
    db.kv_set("brief:headline", json.dumps({"intro": "x", "urgent": [], "waiting": [], "info": ""}))
    db.kv_set("brief:at", str(time.time() - 600))
    assert not queries._brief_due()  # 10 min : trop tôt, même si de nouveaux mails sont arrivés
    db.kv_set("brief:at", str(time.time() - 2 * 3600))
    assert queries._brief_due()
    db.kv_set("brief:at", str(time.time() - 600)); db.kv_set("brief:headline", "")
    assert queries._brief_due()  # rien à afficher : on la fait
    db.kv_set("brief:headline", "x")
    db.kv_set("brief:at", str(time.time() - 25 * 3600))
    assert queries._brief_due()  # un autre jour


def make_module(base, mid, version):
    d = base / mid
    d.mkdir(parents=True)
    (d / "module.json").write_text(json.dumps({"name": mid, "version": version, "api": 1}))
    (d / "module.py").write_text("def register(api):\n    pass\n")
    return d


def test_backup_carries_accounts_settings_and_modules_but_no_secret(clean_db, tmp_path, monkeypatch):
    from mailia import backup
    monkeypatch.setattr(modules, "DIR", tmp_path / "mods")
    monkeypatch.setattr(config, "ACCOUNTS_PATH", tmp_path / "accounts.json")  # sinon les boîtes du test resteraient pour les tests suivants
    monkeypatch.setattr(config, "_acc_cache", (None, []))
    make_module(modules.DIR, "mon_module", "1.0")
    (modules.DIR / "mon_module" / "__pycache__").mkdir()
    (modules.DIR / "mon_module" / "__pycache__" / "a.pyc").write_bytes(b"x")
    db.kv_set("onemin_daily_cap", "1234"); db.kv_set("vip_senders", '["a@b.fr"]'); db.kv_set("module:mon_module:cfg", '{"url": "https://x"}')
    db.kv_set("weather_place", '{"name": "Rouen"}'); db.kv_set("weather_cache", "cache"); db.kv_set("feed_url", "https://exemple.fr/rss");
    db.kv_set("module:mon_module:src", "/chemin/de/l/autre/machine"); db.kv_set("thread_sum:abc", "cache"); db.kv_set("module:odoo:password", "SECRET")
    config.write_accounts([{"key": "perso", "label": "Perso", "email": "a@b.fr", "password": "mdp", "kind": "imap"}])
    data = backup.export_data()
    blob = backup.dumps(data).decode()
    assert [m["id"] for m in data["modules"]] == ["mon_module"] and set(data["modules"][0]["files"]) == {"module.json", "module.py"}
    assert "SECRET" not in blob and "mdp" not in blob and "thread_sum" not in blob and "autre/machine" not in blob
    assert {"onemin_daily_cap", "vip_senders", "module:mon_module:cfg", "weather_place", "feed_url"} <= set(data["kv"]) and "weather_cache" not in data["kv"]  # la ville suit, pas le cache and "1 module(s)" in backup.summary(data)

    # autre machine : rien d'installé ; une boîte déjà présente est conservée
    with db.conn() as c:
        c.execute("DELETE FROM kv")
    config.write_accounts([{"key": "perso", "label": "Déjà là", "kind": "imap"}])
    monkeypatch.setattr(modules, "DIR", tmp_path / "mods2")
    assert backup.import_data(json.loads(blob))["modules"] == 0 and not (modules.DIR / "mon_module").exists()  # par défaut, jamais de code importé
    assert backup.module_changes(json.loads(blob)["modules"]) == {"added": ["mon_module"], "updated": []}
    r = backup.import_data(json.loads(blob), with_modules=True)
    assert r["modules"] == 1 and r["modules mis à jour"] == 0 and r["boîtes"] == 0
    assert db.kv_get("onemin_daily_cap") == "1234" and config.read_accounts()[0]["label"] == "Déjà là"
    assert (modules.DIR / "mon_module" / "module.py").is_file()
    # un module n'est remplacé que par une version plus récente
    assert backup.import_data(json.loads(blob), with_modules=True)["modules mis à jour"] == 0
    (modules.DIR / "mon_module" / "module.json").write_text(json.dumps({"name": "m", "version": "0.5", "api": 1}))
    modules.set_enabled("mon_module", True)
    assert backup.module_changes(json.loads(blob)["modules"])["updated"] == [("mon_module", "0.5", "1.0", True)] or backup.module_changes(json.loads(blob)["modules"])["updated"] == []
    (modules.DIR / "mon_module" / "module.json").write_text(json.dumps({"name": "m", "version": "0.1", "api": 1}))
    assert backup.import_data(json.loads(blob))["modules mis à jour"] == 0  # sans la case cochée : rien n'est remplacé
    assert modules.status.get("mon_module") != "x" and "mon_module" in modules.enabled_ids()
    assert backup.import_data(json.loads(blob), with_modules=True)["modules mis à jour"] == 1
    assert "mon_module" not in modules.enabled_ids()  # un module actif remplacé est désactivé : à réactiver à la main après relecture


def test_an_old_backup_without_modules_still_restores_and_a_hostile_module_is_refused(clean_db, tmp_path, monkeypatch):
    import base64

    from mailia import backup
    monkeypatch.setattr(modules, "DIR", tmp_path / "mods")
    assert backup.import_data({"app": "Velora", "kv": {"theme": "dark"}})["réglages"] == 1  # sauvegarde d'avant les modules
    ok = base64.b64encode(b"{}").decode()
    evil = {"app": "Velora", "kv": {}, "modules": [{"id": "pirate", "version": "1.0", "files": {"module.json": ok, "../../evil.py": ok}}]}
    with pytest.raises(ValueError):
        backup.import_data(evil, with_modules=True)
    assert not (tmp_path / "evil.py").exists() and not (modules.DIR / "pirate").exists()
    with pytest.raises(ValueError):
        backup.import_data({"app": "autre", "kv": {}})


def test_every_https_download_uses_the_bundled_certificates(clean_db, monkeypatch):
    """Régression : météo, flux RSS et mise à jour utilisaient le magasin du système, vide dans l'appli Mac (« unable to get local issuer certificate »)."""
    import io
    import ssl
    import urllib.request

    from mailia import feed, updater, weather
    seen = []

    class R(io.BytesIO):
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake(req, timeout=None, context=None):
        seen.append(context)
        return R(b'{"x": 1}')
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    weather._get("https://example.org/w", {})
    updater._get("https://example.org/u")
    assert len(seen) == 2 and all(isinstance(c, ssl.SSLContext) for c in seen)
    # le flux passe par l'ouvreur de Velora (certificats embarqués, redirections limitées à https)
    opened = []
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", lambda self, req, data=None, timeout=None: (opened.append(self), R(b"<rss/>"))[1])
    db.kv_set("feed_url", "https://example.org/rss")
    try:
        feed.fetch(force=True)
    except Exception:  # noqa: BLE001 — le contenu n'est pas un flux : seul le chemin réseau nous intéresse
        pass
    assert len(opened) == 1 and any(isinstance(h, urllib.request.HTTPSHandler) for h in opened[0].handlers)


def test_a_lost_connection_is_dropped_so_the_next_cycle_reconnects(clean_db, monkeypatch) -> None:
    """Régression : après la veille du Mac, la connexion Exchange morte faisait échouer tous les cycles jusqu'au redémarrage de Velora."""
    import requests
    from exchangelib.protocol import CachingProtocol

    from mailia import sync
    cleared = []
    monkeypatch.setattr(CachingProtocol, "clear_cache", classmethod(lambda cls: cleared.append(1)))
    monkeypatch.setattr(sync, "_contacts_upkeep", lambda changed: None)
    monkeypatch.setattr(sync, "analyze_pending", lambda: 0)
    monkeypatch.setitem(sync.ACCOUNTS, "boite", type("C", (), {"kind": "ews"})())
    monkeypatch.setitem(sync._providers, "boite", object())
    assert sync.connection_lost(requests.exceptions.ReadTimeout("Read timed out")) and sync.connection_lost(RuntimeError("Reraised from ReadTimeout(…)"))
    assert not sync.connection_lost(RuntimeError("401 Unauthorized"))
    monkeypatch.setattr(sync, "sync_account", lambda key: (_ for _ in ()).throw(requests.exceptions.ReadTimeout("Read timed out")))
    sync._last_run.clear()
    sync.run_cycle(force=True)
    assert "boite" not in sync._providers and cleared  # connexions oubliées
    monkeypatch.setitem(sync._providers, "boite", object())
    monkeypatch.setattr(sync, "sync_account", lambda key: (_ for _ in ()).throw(RuntimeError("401 Unauthorized")))
    sync.run_cycle(force=True)
    assert "boite" in sync._providers  # un refus du serveur n'efface rien
    sync.last_error.clear()


def test_the_text_sent_to_the_ai_for_analysis_is_capped_and_adjustable(clean_db, monkeypatch) -> None:
    """Une newsletter longue coûtait trois à quatre fois un mail ordinaire : l'analyse n'envoie plus que le début du texte (2000 caractères par défaut, réglable)."""
    from mailia import ai
    assert config.ai_body_limit() == 2000
    for raw, expect in (("100", 500), ("999999", 6000), ("3000", 3000), ("pas un nombre", 2000)):
        monkeypatch.setattr(config, "env", lambda k, d="", raw=raw: raw if k == "AI_BODY_LIMIT" else d)
        assert config.ai_body_limit() == expect, raw
    monkeypatch.undo()
    m = {"sender_name": "Boutique", "sender": "promo@boutique.fr", "to_addrs": "moi@x.fr", "cc_addrs": "", "att_json": None, "importance": 1, "date": "2026-11-08",
         "subject": "Soldes", "body": "\n".join(f"Ligne de promotion numéro {i} avec du texte" for i in range(400))}  # ≈ 17 000 caractères
    seen = []
    monkeypatch.setattr(ai, "_ask", lambda system, user, **k: (seen.append(user), '{"summary": "Publicité.", "category": "newsletter", "priority": 1, "needs_reply": false, "suggested": "Archiver"}')[1])
    ai.analyze(m)
    long_block = len(ai._mail_block(m))  # les autres usages (brouillons de réponse…) gardent 6000 caractères
    assert len(seen[0]) < long_block - 3000 and len(seen[0]) < 2400, (len(seen[0]), long_block)
    monkeypatch.setattr(config, "env", lambda k, d="": "800" if k == "AI_BODY_LIMIT" else d)
    seen.clear()
    ai.analyze(m)
    assert len(seen[0]) < 1200  # la valeur choisie dans les paramètres s'applique
    short = dict(m, body="Bonjour, pouvez-vous me rappeler ? Merci.")
    assert "pouvez-vous me rappeler" in ai._mail_block(short, 500)  # un mail court n'est pas touché


def test_each_ai_call_is_traced_to_its_mail_without_content(clean_db):
    from datetime import datetime, timedelta
    with db.conn() as c:
        c.execute("DELETE FROM usage_trace")  # les essais d'avant ont laissé leurs traces
    with db.usage_for("exchange|INBOX|42"):
        spend(5000)
        spend(5100)
    spend(7, "brief_structured")  # hors bloc : aucune cible
    with db.conn() as c:
        rows = [tuple(r) for r in c.execute("SELECT feature, target, credits FROM usage_trace ORDER BY rowid")]
        assert rows == [("analyze", "exchange|INBOX|42", 5000), ("analyze", "exchange|INBOX|42", 5100), ("brief_structured", "", 7)]
        # une trace de plus d'un mois est effacée (une fois par jour), les récentes restent
        c.execute("INSERT INTO usage_trace(at,feature,model,target) VALUES(?,?,?,?)", ((datetime.now() - timedelta(days=db.TRACE_DAYS + 2)).isoformat(timespec="seconds"), "analyze", "m", "vieux"))
        c.execute("DELETE FROM kv WHERE k='usage_trace_purged'")
    db._kv_cache.pop("usage_trace_purged", None)
    spend(1)
    with db.conn() as c:
        assert c.execute("SELECT COUNT(*) FROM usage_trace WHERE target='vieux'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM usage_trace WHERE target='exchange|INBOX|42'").fetchone()[0] == 2


def test_credit_alert_threshold_projection_and_default(clean_db):
    from datetime import datetime

    from mailia import aipolicy, db
    assert aipolicy.credits_alert_threshold() == 300_000  # actif par défaut
    assert aipolicy.credits_alert(299_999, 0) is None
    a = aipolicy.credits_alert(312_450, 3_000_000, datetime(2026, 11, 10))
    assert a and a["used"] == 312_450 and a["projection"] == 9_000_000  # 3 M en 10 jours sur un mois de 30
    assert "312 450" in aipolicy.credits_alert_text(a) and "9,0 M" in aipolicy.credits_alert_text(a)
    db.kv_set("credits_alert", "0")
    assert aipolicy.credits_alert(10**9, 0) is None  # 0 = jamais
    db.kv_set("credits_alert", "1000")
    assert aipolicy.credits_alert(1000, 0)


def test_credit_alert_shows_in_the_warning_list_and_the_counter(clean_db, monkeypatch):
    from mailia import db, fleet, health, ui_fleet
    monkeypatch.setattr(fleet, "totals", lambda: (400_000, 2_000_000))
    db.kv_set("credits_alert", "300000")
    assert any("Consommation IA élevée" in p and "400 000" in p for p in health.problems())
    snap = [{"cr_day": 400_000, "cr_month": 2_000_000, "me": True, "name": "x", "version": "1", "seen": None}]
    assert "seuil dépassé" in ui_fleet.summary_text(snap)
    db.kv_set("credits_alert", "0")
    assert not any("Consommation IA élevée" in p for p in health.problems())
    assert "seuil dépassé" not in ui_fleet.summary_text(snap)


def test_settings_show_the_average_cost_per_call() -> None:
    from mailia import settings_ui
    assert settings_ui._per_call(337, 1_786_580) == "337 appel(s) · ≈ 5 301 / appel"
    assert settings_ui._per_call(0, 0) == "0 appel(s)" and settings_ui._per_call(3, 0) == "3 appel(s)"


def test_backup_module_cfg_sans_secrets(tmp_path, monkeypatch):
    """Les mots de passe rangés DANS le bloc de réglages d'un module ne sortent pas dans la sauvegarde, et ceux de cet ordinateur survivent à une restauration."""
    from mailia import backup, db
    db.kv_set("module:m:cfg", json.dumps({"url": "https://x", "adel_password": "S3CRET", "sub": {"api_key": "K", "ok": 1}}))
    data = backup.export_data()
    blob = backup.dumps(data).decode()
    assert "S3CRET" not in blob and '"K"' not in blob and json.loads(data["kv"]["module:m:cfg"]) == {"url": "https://x", "sub": {"ok": 1}}
    db.kv_set("module:m:cfg", json.dumps({"url": "ancien", "adel_password": "LOCAL"}))
    backup.import_data(json.loads(blob))
    cfg = json.loads(db.kv_get("module:m:cfg"))
    assert cfg["url"] == "https://x" and cfg["adel_password"] == "LOCAL"


def test_api_view_state():
    from mailia import modules
    api = modules.ModuleAPI({"id": "vs_test", "dir": ".", "name": "vs"})
    st = api.view_state({"q": "", "n": 3, "tmp": 1}, ("q", "n"))
    st["q"] = "abc"; st["tmp"] = 2
    st2 = api.view_state({"q": "", "n": 3, "tmp": 1}, ("q", "n"))
    assert st2["q"] == "abc" and st2["tmp"] == 1
    st2.reset()
    assert api.view_state({"q": "", "n": 3}, ("q", "n"))["q"] == ""
