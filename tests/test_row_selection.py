"""Sélection dans la liste : le mail ouvert est en bleu, les autres mails de sa conversation visibles dans la liste ont un fond discret (et non tous en bleu)."""
import types

import main


def fake(cur, rows):
    return types.SimpleNamespace(cur=cur, rows=rows)


def sel(box, m):
    return main.Mailbox.row_selection(box, m)


def test_conversation_repartie_sur_plusieurs_lignes():
    rows = [{"id": f"m{i}", "ckey": "c1"} for i in range(4)] + [{"id": "x", "ckey": "autre"}]
    box = fake({"id": "m1", "ckey": "c1"}, rows)
    assert sel(box, rows[1]) == " sel", "le mail ouvert"
    assert [sel(box, rows[i]) for i in (0, 2, 3)] == [" selconv"] * 3, "les autres de la conversation : fond discret"
    assert sel(box, rows[4]) == "", "une autre conversation : rien"


def test_conversation_groupee_en_une_ligne_reste_en_bleu():
    rows = [{"id": "m9", "ckey": "c1", "conv_n": 3}, {"id": "x", "ckey": "autre"}]
    box = fake({"id": "m2", "ckey": "c1"}, rows)  # le mail ouvert (m2) n'est pas la ligne affichée (m9) : la ligne de la conversation est la sélection
    assert sel(box, rows[0]) == " sel" and sel(box, rows[1]) == ""


def test_rien_d_ouvert():
    assert sel(fake(None, []), {"id": "a", "ckey": "c"}) == ""
