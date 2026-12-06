"""« Ouvrir avec Velora » : seuls de vrais PDF existants sont acceptés, et un module qui sait les éditer les reçoit comme une pièce jointe."""
from mailia import instance, modules, openfile

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


def test_pdf_paths_keeps_only_existing_pdfs(tmp_path) -> None:
    ok, fake, other = tmp_path / "a.PDF", tmp_path / "b.pdf", tmp_path / "c.txt"
    ok.write_bytes(PDF)
    other.write_text("x")
    argv = ["Velora", "--server", str(ok), str(fake), str(other), "-x"]
    assert openfile.pdf_paths(argv) == [str(ok.resolve())]


def test_read_pdf_refuses_non_pdf_content_and_big_files(tmp_path, monkeypatch) -> None:
    good, liar, big = tmp_path / "ok.pdf", tmp_path / "faux.pdf", tmp_path / "gros.pdf"
    good.write_bytes(PDF)
    liar.write_bytes(b"MZ not a pdf")
    big.write_bytes(PDF)
    assert openfile.read_pdf(str(good)) == ("ok.pdf", PDF)
    assert openfile.read_pdf(str(liar)) is None
    monkeypatch.setattr(openfile, "MAX_BYTES", 10)
    assert openfile.read_pdf(str(big)) is None
    assert openfile.read_pdf(str(tmp_path / "absent.pdf")) is None


def test_open_in_module_hands_the_file_like_an_attachment(tmp_path, monkeypatch) -> None:
    f = tmp_path / "Devis.pdf"
    f.write_bytes(PDF)
    got = {}

    def fn(info, data):
        got.update(info=info, data=data)
        return "pdf:editeur"
    monkeypatch.setitem(modules.slots, "attachment", [{"module": "pdf", "label": "Modifier", "icon": "edit", "ext": ".pdf", "fn": fn}])
    monkeypatch.setitem(modules.views, "pdf:editeur", object())
    assert openfile.open_in_module(str(f)) == "pdf:editeur"
    assert got["data"] == PDF and got["info"]["name"] == "Devis.pdf" and got["info"]["message_id"] == ""


def test_without_a_module_nothing_is_handed(tmp_path, monkeypatch) -> None:
    f = tmp_path / "Devis.pdf"
    f.write_bytes(PDF)
    monkeypatch.setitem(modules.slots, "attachment", [])
    assert openfile.open_in_module(str(f)) is None


def test_the_running_copy_receives_an_open_request(tmp_path, monkeypatch) -> None:
    """Une deuxième copie (ou la fenêtre macOS) transmet le chemin à la première par le port de verrou ; les chemins avec accents et espaces passent."""
    monkeypatch.setattr(instance, "PORT", 48764)
    seen = []
    monkeypatch.setattr(openfile, "on_open_request", lambda p: seen.append(p))
    monkeypatch.setattr(instance, "_safe_show", lambda: None)
    assert instance.claim()
    try:
        assert openfile.send([str(tmp_path / "Prescription été.pdf")])
        import time
        for _ in range(50):
            if seen:
                break
            time.sleep(0.05)
        assert seen == [str(tmp_path / "Prescription été.pdf")]
    finally:
        instance._state["sock"].close()


async def test_a_second_pdf_reloads_the_module_page_when_it_is_already_open(tmp_path, monkeypatch) -> None:
    """« go » ne recharge pas une page de module déjà ouverte : sans la remise à zéro, l'éditeur garderait le premier PDF."""
    f = tmp_path / "Deux.pdf"
    f.write_bytes(PDF)
    went = []

    class Box:
        view = "pdf:editeur"

        async def go(self, view, acc, folder=""):
            went.append(self.view)  # ce que « go » voit comme page courante
            self.view = view

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    from nicegui import Client as NClient
    box = Box()
    monkeypatch.setattr(modules, "client_boxes", {"c1": box})
    monkeypatch.setattr(NClient, "instances", {"c1": Client()})
    monkeypatch.setattr(openfile, "open_in_module", lambda p: "pdf:editeur")
    assert await openfile.show(str(f)) is True
    assert went == [""], "la page courante est remise à zéro avant « go »"
