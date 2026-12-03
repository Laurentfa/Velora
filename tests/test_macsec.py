"""Trousseau du Mac par la commande « security » : lecture, écriture relue, repli sur l'ancienne voie. Un trousseau jetable est créé pour l'essai (jamais celui de la session)."""
import subprocess
import sys

import pytest

from mailia import macsec

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="trousseau du Mac")


class Fallback:
    """Le keyring d'origine, simulé : il garde ce qu'on lui demande et note ses appels."""
    def __init__(self):
        self.items, self.calls = {}, []

    def get_password(self, s, u):
        self.calls.append(("get", s, u))
        return self.items.get((s, u))

    def set_password(self, s, u, p):
        self.calls.append(("set", s, u))
        self.items[(s, u)] = p

    def delete_password(self, s, u):
        self.calls.append(("del", s, u))
        self.items.pop((s, u), None)


@pytest.fixture
def kc(tmp_path):
    path = str(tmp_path / "essai.keychain-db")
    subprocess.run(["/usr/bin/security", "create-keychain", "-p", "x", path], check=True, capture_output=True)
    subprocess.run(["/usr/bin/security", "set-keychain-settings", path], check=True, capture_output=True)  # ne se verrouille pas pendant l'essai
    subprocess.run(["/usr/bin/security", "unlock-keychain", "-p", "x", path], check=True, capture_output=True)
    yield path
    subprocess.run(["/usr/bin/security", "delete-keychain", path], capture_output=True)


def test_parsing_of_the_command_output() -> None:
    assert macsec._parse_password('password: "abc def"\n') == "abc def"
    assert macsec._parse_password('keychain: x\npassword: 0x6162630A64  "abc\\012d"\n') == "abc\nd"
    assert macsec._parse_password("password: <NULL>\n") == ""
    assert macsec._parse_password("rien d'utile\n") is None
    assert macsec._parse_password("password: 0xZZ\n") is None
    assert macsec._quoted("Velora Ventiléa Connect") == '"Velora Ventiléa Connect"' and macsec._quoted('a"b') is None and macsec._quoted("a\\b") is None and macsec._quoted("a\nb") is None


def test_round_trip_through_the_security_command_without_touching_the_fallback(kc) -> None:
    fb = Fallback()
    kr = macsec.make_backend(fb, kc)
    assert kr.get_password("Velora essai", "compte") is None  # introuvable : None, sans rien demander à l'ancienne voie
    for secret in ("simple", "avec des espaces et des accents é à ç", '{"site":"v","mdp":"p@ss w0rd"}', "x" * 800, "guillemet\"dedans", "barre\\oblique", "deux\nlignes"):
        kr.set_password("Velora essai", "compte", secret)
        assert kr.get_password("Velora essai", "compte") == secret, secret
    kr.set_password("Velora Ventiléa essai", "ventilea:moi@x.fr", "mot de passe")
    assert kr.get_password("Velora Ventiléa essai", "ventilea:moi@x.fr") == "mot de passe"
    kr.delete_password("Velora essai", "compte")
    assert kr.get_password("Velora essai", "compte") is None
    with pytest.raises(Exception):
        kr.delete_password("Velora essai", "compte")  # déjà supprimé : même erreur que le keyring d'origine
    assert [c for c in fb.calls if c[0] == "set"] == [], "tout est passé par la commande (le mot de passe est transmis en hexadécimal : guillemets, barres obliques et retours à la ligne y sont sans risque)"
    # seul un nom de service ou de compte avec un guillemet, une barre oblique ou un retour à la ligne passe par l'ancienne voie
    kr.set_password("svc\"bizarre", "compte", "valeur")
    assert fb.calls[-1] == ("set", 'svc"bizarre', "compte")


def test_when_the_command_fails_the_old_way_takes_over(monkeypatch) -> None:
    fb = Fallback()
    fb.items[("svc", "acct")] = "ancien"
    monkeypatch.setattr(macsec, "SECURITY", "/chemin/inexistant/security")
    kr = macsec.make_backend(fb)
    assert kr.get_password("svc", "acct") == "ancien", "commande introuvable : lecture par l'ancienne voie"
    kr.set_password("svc", "acct", "nouveau")
    assert fb.items[("svc", "acct")] == "nouveau", "écriture par l'ancienne voie"
    kr.delete_password("svc", "acct")
    assert ("svc", "acct") not in fb.items


def test_install_only_in_the_packaged_app(monkeypatch) -> None:
    assert macsec.install() is False  # dans les essais (pas d'appli installée) : rien n'est changé
    monkeypatch.setattr(sys, "platform", "linux")
    assert macsec.install(force=True) is False  # jamais hors du Mac
