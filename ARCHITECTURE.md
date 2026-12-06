# Architecture de Velora (le cœur de l'application)

Ce document décrit l'application publique. Les modules personnels, l'exploitation et la reprise après incident sont dans le dépôt privé `Velora-modules` (fichier `ARCHITECTURE.md`).
Dernière mise à jour : 06/12/2026, Velora 1.0.143.

## 1. Vue d'ensemble

Velora est un client mail de bureau avec IA, 100 % Python, pour Mac et Windows.

- **Interface** : NiceGUI (serveur web local + fenêtre native `pywebview`). Une seule interface sert la fenêtre de l'application, un navigateur (mode `--server`) et le téléphone.
- **Données** : SQLite chiffrée (SQLCipher, AES-256) ; la clé est dans le trousseau du système, jamais à côté du fichier.
- **Boîtes** : Exchange (EWS, `exchangelib`) et IMAP/SMTP, synchronisées localement.
- **IA** : Claude, OpenAI-compatible et 1min.AI, au choix par boîte et par usage (analyse, brief, brouillon, question).
- **Extensions** : un système de modules (dossiers Python chargés à l'exécution) ; voir §6.

```
            ┌────────────────────────── main.py (≈2 650 lignes : fenêtre principale, routes, démarrage) ──────────────────────────┐
fenêtre  ── NiceGUI ──  ui_*.py (écrans)  ──►  queries.py / db.py (SQLite chiffrée)  ◄──  sync.py ◄── providers/{ews,imap}.py ── serveurs mail
native      │                                    ▲                                     ▲
(pywebview) │                                    │                                     └── outgoing.py / ui_outbox.py (file d'envoi)
            ├── ai.py, aipolicy.py, onemin.py, oaicompat.py (appels IA, budget, politique de visibilité)
            ├── modules.py (chargement, services, vues, emplacements) ──► modules personnels (dépôt privé)
            ├── apiserver.py + apicore.py + mcp.py (API REST et serveur MCP, locaux, clés d'accès)
            └── updater.py + version.py (mises à jour signées)
```

## 2. Arborescence

| Chemin | Rôle |
|---|---|
| `main.py` | Démarrage, fenêtre principale (`box`), routes NiceGUI, événements (`mailkey`…), tâches de fond. |
| `mailia/config.py` | Dossier de données, `.env`, `accounts.json`, réglages par boîte. |
| `mailia/db.py`, `queries.py`, `vault.py` | Schéma SQLite, accès, chiffrement et verrouillage (code / Touch ID). |
| `mailia/sync.py`, `providers/` | Synchronisation incrémentale (Exchange `SyncFolderItems` toutes les 20 s, IMAP par UID toutes les 45 s), réconciliation, actions (archiver, déplacer…). |
| `mailia/outgoing.py`, `ui_outbox.py`, `ui_drafts.py`, `compose.py` | Rédaction, brouillons automatiques (5 s), file d'envoi (délai d'annulation, envoi programmé, rappel « sans réponse », accusé de réception). |
| `mailia/ai*.py`, `ask.py`, `rules.py`, `server_rules.py` | Résumés, tri, brouillons de réponse, règles en langage naturel, règles côté serveur. |
| `mailia/ui_*.py`, `ui_assets.py` | Écrans (réglages, brouillons, recherche, tâches, modules…), JavaScript embarqué (éditeur riche Quasar `q-editor`). |
| `mailia/modules.py`, `ui_modules.py` | Système de modules (§6). |
| `mailia/apiserver.py`, `apicore.py`, `apikeys.py`, `mcp.py` | API REST (port 8766 par défaut) et serveur MCP, désactivés par défaut, clés avec droits (seule l'empreinte est stockée). |
| `mailia/updater.py`, `version.py` | Mise à jour (§7). |
| `mailia/macsec.py` | Mac : lecture/écriture du trousseau par la commande `security` (évite la demande de mot de passe à chaque mise à jour). |
| `mailia/instance.py` | Une seule copie à la fois (verrou local sur le port 8764) ; une deuxième copie transmet son chemin à la première (« Ouvrir avec Velora »). |
| `mailia/fleet.py`, `settingsync.py` | Les ordinateurs se font connaître et partagent leurs réglages par la boîte Exchange (aucun contenu de mail). |
| `mailia/backup.py` | Sauvegarde/restauration des réglages, signatures, modèles, contacts, règles et modules (jamais de mot de passe ni de clé). |
| `mailia/health.py`, `perf.py`, `logs.py` | Contrôles, jalons de performance, journaux. |
| `tools/`, `scripts/` | Programmes natifs Mac (dictée Swift, OCR, écriture Apple Intelligence), signature, installateur Windows (`velora.iss`). |
| `tests/` | ≈ 113 fichiers de tests (`pytest -m "not network"`). |
| `.github/workflows/` | `ci.yml` (tests + construction Mac/Windows à chaque push), `release.yml` (publication sur tag `v*`). |

## 3. Données et emplacements

- **Dossier de données** : `~/Library/Application Support/MailIA/` (Mac installé), `%LOCALAPPDATA%\MailIA` (Windows), `~/.mailia-dev` (depuis les sources), ou `MAILIA_HOME`. Permissions 0700.
- `mail.db` (+ `-wal`, `-shm`) : messages, `kv` (réglages et données des modules), brouillons, file d'envoi, tâches, contacts, règles, usage IA, clés d'API.
- `accounts.json` : boîtes mail **sans secret**. `.env` : réglages ; les mots de passe de boîtes sont dans le trousseau (`PW_<clé>` en secours).
- `modules/` : les modules installés (hors dépôt public) ; `backups/` : sauvegardes automatiques de la base ; `logs/mailia.log`.
- **Aucun** de ces fichiers n'est dans le dépôt (voir `.gitignore`).

## 4. Synchronisation et envoi (principes)

- La boîte de réception est toujours suivie ; les autres dossiers se choisissent. Premier chargement : 150 derniers messages.
- Chaque boîte a son propre cycle ; une boîte en panne n'arrête pas les autres. Les suppressions, déplacements et lectures faits ailleurs sont répercutés.
- **Envoi** : « Envoyer » part tout de suite (réglage « demander confirmation à chaque envoi » possible) ; le menu d'options permet programmer, rappel sans réponse, accusé de réception, envoyer et archiver. Un second clic pendant un envoi est ignoré. L'heure demandée par une clé d'API est respectée.
- **Règle absolue** : l'IA ne reçoit que le texte et les noms des pièces jointes, jamais leur contenu ; aucun envoi automatique sans réglage explicite.

## 5. Sécurité (résumé)

- Base chiffrée ; verrouillage par code/Touch ID ; mails HTML nettoyés (`nh3`) et affichés dans un cadre isolé (sandbox + CSP), images distantes bloquées par défaut.
- Dépendances figées (`requirements.lock`) et contrôlées (`pip-audit`) à chaque publication ; une version avec une faille connue n'est pas publiée.
- API/MCP : désactivés par défaut, écoute locale par défaut, clés avec droits (lecture seule possible), journal d'appels, idempotence.
- Mises à jour et modules : vérifiés par signature Ed25519 (§6, §7) ; jamais de code chargé depuis un mail ou un site.

## 6. Système de modules

Un module est un dossier `<identifiant>/` avec `module.json` (`name`, `version`, `api`, `description`, `notes`) et `module.py` (`register(api)`).

- **Chargement** : rien n'est chargé tant que les modules ne sont pas activés (interrupteur général, puis module par module). Un module qui échoue est noté dans le journal et n'empêche jamais Velora de démarrer. Les modules sont **chargés en mémoire** : après un changement de fichiers, il faut redémarrer Velora.
- **`ModuleAPI`** : ce que le module peut faire : enregistrer une **vue** (tuile), des **emplacements** dans l'interface (`reader`, `hover`, `sent`, `attachment`, `tplvars`), un **service** (`api.provide(nom, fn)`) ou en utiliser un (`api.service(nom)` renvoie `None` s'il n'existe pas), lire/écrire des réglages (`kv` préfixé `module:<id>:`), OCR, IA, ouvrir un brouillon ou un fichier, déclarer une opération longue (`busy`, bloque les mises à jour automatiques de Velora, 4 h au plus).
- **Autonomie** : un module doit fonctionner sans les autres ; les liens sont des services facultatifs.
- **Signature** : le dépôt des modules est décrit par un manifeste (`modules.manifest.json`, empreinte SHA-256 de chaque fichier) signé en Ed25519 (`.sig`). Velora vérifie la signature avec `MODULES_PUBKEY` (dans `version.py`) puis chaque fichier avant d'installer (`modules.verified_manifest`, `check_signed_module`). Sans clé publique, aucune mise à jour de module n'est acceptée.

## 7. Mises à jour de l'application

1. Un tag `vX.Y.Z` poussé sur GitHub déclenche `release.yml` : tests, `pip-audit`, construction Mac (`build_mac.sh`, PyInstaller, signature par le certificat « Velora Release Signing ») et Windows (installateur Inno Setup), **signature des archives** (`.sig` et `.sig2` : version + nom + empreinte) avec la clé privée `UPDATE_PRIVATE_KEY` (secret GitHub), création de la page de version.
2. Velora cherche une nouvelle version toutes les 6 h au plus, télécharge, **vérifie la signature avec `UPDATE_PUBKEY`**, remplace l'application et se relance. Une opération longue déclarée par un module retarde l'installation.
3. Un miroir privé (adresse non publique) peut servir les mêmes fichiers quand GitHub est en panne ; il passe par le point d'extension neutre `updater.hooks` ; chaque fichier reste vérifié par la signature.

## 8. Construire, tester, publier

```bash
.venv/bin/python -m pytest -q -m "not network"     # tests (sans réseau)
.venv/bin/python main.py                           # depuis les sources (données dans ~/.mailia-dev)
./build_mac.sh                                     # dist/Velora.app (fermer Velora avant de reconstruire)
git tag v1.0.144 && git push origin v1.0.144       # publication (Mac + Windows par GitHub Actions)
```

Pièges connus : ne jamais reconstruire pendant que `dist/Velora.app` tourne ; sur Windows, le premier « Annuler » de la demande du pare-feu crée des règles de blocage ; le trousseau Mac ne redemande rien tant que `macsec.py` est utilisé.

## 9. Règles de conduite du projet

- Pas de code personnel (Odoo, Ventiléa, patients) dans ce dépôt public : tout cela vit dans des modules du dépôt privé.
- Aucun mail ni brouillon réel pendant les tests : fonctions factices.
- On ne publie et on ne valide qu'à la demande du propriétaire.
