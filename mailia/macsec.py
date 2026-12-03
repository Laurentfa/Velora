"""Trousseau du Mac : lecture et écriture des secrets par la commande « security » d'Apple, pour ne plus redemander le mot de passe après chaque mise à jour.

Pourquoi : macOS autorise l'accès à un élément du trousseau pour UNE application précise, reconnue par l'empreinte de son code (« cdhash ») tant qu'elle n'a pas d'identifiant d'équipe Apple. Chaque version de
Velora a une autre empreinte : après chaque mise à jour, macOS redemande donc le mot de passe de la session, élément par élément (un certificat de signature fixe n'y change rien). La commande
« /usr/bin/security » du Mac, elle, est signée par Apple et reconnue pour toujours (partition « apple-tool » de chaque élément) : passer par elle ne demande rien, quelle que soit la version de Velora.

Ce module remplace le « keyring » du Mac par un qui passe par « security » (seulement dans l'appli installée, jamais dans les essais). En cas d'échec de la commande (refus, trousseau verrouillé, élément
illisible), il retombe sur l'ancienne voie de la bibliothèque : au pire, le comportement d'avant. Une écriture est toujours relue avant d'être crue ; le mot de passe passe par l'entrée de la commande
(« security -i »), jamais par sa ligne de commande (visible des autres programmes avec « ps »)."""
import logging
import subprocess
import sys

log = logging.getLogger("mailia.macsec")
SECURITY = "/usr/bin/security"
TIMEOUT_S = 15
NOT_FOUND = 44  # code de sortie de « security » : élément introuvable


def _parse_password(stderr: str) -> str | None:
    """Le mot de passe affiché par « security find-generic-password -g » (sur la sortie d'erreur) : « password: "texte" », ou « password: 0xHEX  "…" » pour ce qui n'est pas imprimable. None si illisible."""
    for line in (stderr or "").splitlines():
        if not line.startswith("password:"):
            continue
        rest = line[len("password:"):].strip()
        if rest == "<NULL>":
            return ""
        if rest.startswith("0x"):
            try:
                return bytes.fromhex(rest[2:].split()[0]).decode("utf-8")
            except (ValueError, IndexError):
                return None
        if rest.startswith('"') and rest.endswith('"') and len(rest) >= 2:
            return rest[1:-1]
    return None


def _quoted(value: str) -> str | None:
    """Une valeur sûre pour l'entrée de « security -i » ; None si elle contient ce qui pourrait être mal compris (guillemet, barre oblique inverse, retour à la ligne)."""
    if any(c in value for c in '"\\\n\r\x00'):
        return None
    return '"' + value + '"'


def make_backend(fallback, keychain: str = ""):
    """Le « keyring » qui passe par « security » (et retombe sur `fallback`, le keyring d'origine). `keychain` : un fichier de trousseau précis (pour les essais) ; vide : le trousseau de la session."""
    from keyring.backend import KeyringBackend
    from keyring.errors import PasswordDeleteError

    class SecurityCLI(KeyringBackend):
        priority = 9

        def __init__(self) -> None:
            super().__init__()
            self.fallback = fallback
            self.keychain = keychain

        def _run(self, args: list, stdin: str | None = None):
            return subprocess.run([SECURITY, *args], input=stdin, capture_output=True, text=True, timeout=TIMEOUT_S)

        def get_password(self, service: str, username: str):
            args = ["find-generic-password", "-g", "-s", service, "-a", username] + ([self.keychain] if self.keychain else [])
            try:
                r = self._run(args)
            except (OSError, subprocess.TimeoutExpired):
                return self.fallback.get_password(service, username)
            if r.returncode == 0:
                value = _parse_password(r.stderr)
                if value is not None:
                    return value
            elif r.returncode == NOT_FOUND:
                return None  # l'élément n'existe pas : rien à demander à personne
            return self.fallback.get_password(service, username)  # refus, trousseau verrouillé, sortie illisible : l'ancienne voie

        def set_password(self, service: str, username: str, password: str) -> None:
            qs, qa = _quoted(service), _quoted(username)
            if qs and qa:
                cmd = f"add-generic-password -U -s {qs} -a {qa} -X {password.encode('utf-8').hex()}" + (f' "{self.keychain}"' if self.keychain else "")
                try:
                    self._run(["-i"], stdin=cmd + "\n")
                    if self.get_password(service, username) == password:  # relue avant d'être crue (le mode « -i » ne renvoie pas toujours l'échec)
                        return
                except (OSError, subprocess.TimeoutExpired):
                    pass
            self.fallback.set_password(service, username, password)

        def delete_password(self, service: str, username: str) -> None:
            args = ["delete-generic-password", "-s", service, "-a", username] + ([self.keychain] if self.keychain else [])
            try:
                r = self._run(args)
            except (OSError, subprocess.TimeoutExpired):
                return self.fallback.delete_password(service, username)
            if r.returncode == NOT_FOUND:
                raise PasswordDeleteError("élément introuvable")
            if r.returncode != 0:
                return self.fallback.delete_password(service, username)

    return SecurityCLI()


def install(force: bool = False) -> bool:
    """Active ce keyring dans l'appli installée sur Mac (jamais dans un essai ni sur un autre système). Rend True s'il est actif."""
    if sys.platform != "darwin" or not (force or getattr(sys, "frozen", False)):
        return False
    try:
        import keyring
        current = keyring.get_keyring()
        if type(current).__name__ == "SecurityCLI":
            return True
        keyring.set_keyring(make_backend(current))
        log.info("trousseau : lecture et écriture par la commande « security » (plus de mot de passe redemandé après une mise à jour)")
        return True
    except Exception:  # noqa: BLE001 — sans lui, l'ancien fonctionnement reste en place
        log.warning("trousseau : commande « security » non activée", exc_info=True)
        return False


def active() -> bool:
    """Le trousseau passe-t-il par la commande « security » dans cette appli ?"""
    try:
        import keyring
        return type(keyring.get_keyring()).__name__ == "SecurityCLI"
    except Exception:  # noqa: BLE001
        return False
