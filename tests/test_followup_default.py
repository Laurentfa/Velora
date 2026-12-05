"""Rappel « pas de réponse » proposé d'office à l'envoi : délai par défaut, sauf réponses, messages internes et adresses « ne pas répondre »."""
from mailia import db, outgoing

OWN = {"laurent@ventilea.fr", "laurent@lfauvel.fr"}


def test_off_by_default() -> None:
    assert outgoing.followup_default() == 0
    assert outgoing.suggested_followup("dr@hopital.fr", "", False, OWN) == 0


def test_default_days_apply_to_a_new_message_to_an_outsider() -> None:
    db.kv_set("followup_default", "3")
    assert outgoing.suggested_followup("dr@hopital.fr", "", False, OWN) == 3
    assert outgoing.suggested_followup("Dr X <dr@hopital.fr>; autre@labo.fr", "", False, OWN) == 3


def test_replies_are_skipped_unless_the_user_turns_it_off() -> None:
    db.kv_set("followup_default", "3")
    assert outgoing.suggested_followup("dr@hopital.fr", "", True, OWN) == 0
    db.kv_set("followup_skip_replies", "0")
    assert outgoing.suggested_followup("dr@hopital.fr", "", True, OWN) == 3


def test_internal_messages_are_skipped_but_a_mixed_one_is_not() -> None:
    db.kv_set("followup_default", "5")
    assert outgoing.suggested_followup("secretariat@ventilea.fr", "", False, OWN) == 0
    assert outgoing.suggested_followup("secretariat@ventilea.fr, dr@hopital.fr", "", False, OWN) == 5
    db.kv_set("followup_skip_internal", "0")
    assert outgoing.suggested_followup("secretariat@ventilea.fr", "", False, OWN) == 5


def test_noreply_addresses_and_empty_recipients_never_get_a_reminder() -> None:
    db.kv_set("followup_default", "7")
    assert outgoing.suggested_followup("no-reply@facture.fr", "", False, OWN) == 0
    assert outgoing.suggested_followup("", "", False, OWN) == 0


def test_an_unknown_stored_value_falls_back_to_off() -> None:
    db.kv_set("followup_default", "9")
    assert outgoing.followup_default() == 0
    db.kv_set("followup_default", "abc")
    assert outgoing.followup_default() == 0
