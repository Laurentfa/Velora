"""Fenêtre hors de tout écran (écran disparu : bureau à distance, écran débranché) : où la remettre."""
from mailia.native_menu import window_fix_plan

SCREEN = (0.0, 25.0, 1700.0, 900.0)  # zone utilisable d'un écran (sous la barre de menus)


def test_fenetre_visible_ne_bouge_pas():
    assert window_fix_plan((55.0, 35.0, 1360.0, 860.0), [SCREEN]) is None


def test_fenetre_partiellement_visible_assez():
    assert window_fix_plan((1500.0, 100.0, 1360.0, 860.0), [SCREEN]) is None  # 200 px visibles : on peut la saisir


def test_fenetre_hors_ecran_est_recentree():
    plan = window_fix_plan((3000.0, 100.0, 1360.0, 860.0), [SCREEN])
    assert plan is not None
    x, y, w, h = plan
    assert (w, h) == (1360.0, 820.0)  # réduite pour tenir dans l'écran, marge de 40 px
    assert 0 <= x and x + w <= 1700 and 25 <= y and y + h <= 925


def test_fenetre_presque_invisible_est_recentree():
    assert window_fix_plan((1690.0, 100.0, 1360.0, 860.0), [SCREEN]) is not None  # 10 px dépassent : introuvable


def test_deuxieme_ecran_present():
    other = (1700.0, 0.0, 1920.0, 1080.0)
    assert window_fix_plan((2000.0, 100.0, 1360.0, 860.0), [SCREEN, other]) is None


def test_petit_ecran_taille_reduite_mais_lisible():
    plan = window_fix_plan((-5000.0, 0.0, 1360.0, 860.0), [(0.0, 0.0, 1024.0, 700.0)])
    assert plan is not None and plan[2] == 944.0 and plan[3] == 620.0


def test_sans_ecran_connu_rien_ne_change():
    assert window_fix_plan((0.0, 0.0, 100.0, 100.0), []) is None
