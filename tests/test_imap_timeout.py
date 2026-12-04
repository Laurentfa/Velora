"""Une connexion IMAP devenue morte (réseau changé, veille) ne doit jamais bloquer la synchro : un délai est posé sur la connexion."""
from mailia import config
from mailia.providers import imap


def test_connexion_imap_avec_delai(monkeypatch):
    seen = {}

    class Box:
        def __init__(self, host, port, timeout=None, **kw):
            seen["timeout"] = timeout

        def login(self, *a, **kw):
            return self

    monkeypatch.setattr(imap, "MailBox", Box)
    monkeypatch.setattr(imap, "MailBoxStartTls", Box)
    cfg = config.AccountCfg(key="t", label="t", kind="imap", email="a@b.c", login="a", password="x", host="h", port=993, tls="ssl", smtp_host="h", smtp_port=465, ai_enabled=False)
    prov = imap.ImapProvider(cfg)
    prov._box("INBOX")
    assert seen["timeout"] == imap.IO_TIMEOUT_S == 60
