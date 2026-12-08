"""Name corrections after speech-to-text (small fix, Pascal's go 7 Dec 2026)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from elonman.plugins import stt_corrections as sc  # noqa: E402

# Real transcripts: faster-whisper with the robot's mini PC config (small, fr, beam 2, encoder 15 s)
ROBOT = {
    "Helen allume la lumière du bureau puis baisse un peu le volume de la musique s'il te plaît.":
        "Elon allume la lumière du bureau puis baisse un peu le volume de la musique s'il te plaît.",
    "Ok, Ellen prend une photo du salon, pire. Envoie-la sur mon cellulaire tout de suite avant que je parte travailler.":
        "Ok, Elon prend une photo du salon, pire. Envoie-la sur mon cellulaire tout de suite avant que je parte travailler.",
    "Hey, Jovis, c'est quoi la température dehors, la soir ?":
        "Hey, Jarvis, c'est quoi la température dehors, la soir ?",
}
# Real transcripts: Cohere nano (GPU and CPU)
COHERE = {
    "Helen, allume la lumière du bureau puis baisse un peu le volume de la musique s'il te plait.":
        "Elon, allume la lumière du bureau puis baisse un peu le volume de la musique s'il te plait.",
    "Ok, Hélène, prends une photo du salon, puis envoie-la sur mon cellulaire tout de suite avant que je parte travailler.":
        "Ok, Elon, prends une photo du salon, puis envoie-la sur mon cellulaire tout de suite avant que je parte travailler.",
}


def test_real_robot_transcripts():
    for src, want in ROBOT.items():
        assert sc.correct(src) == want


def test_real_cohere_transcripts():
    for src, want in COHERE.items():
        assert sc.correct(src) == want


def test_variants_and_case():
    assert sc.correct("HELEN") == "Elon"
    assert sc.correct("hellen, salut") == "Elon, salut"
    assert sc.correct("hélène !") == "Elon !"
    assert sc.correct("javis") == "Jarvis"


def test_whole_word_only():
    assert sc.correct("Helenic et Ellenville") == "Helenic et Ellenville"
    assert sc.correct("Jarvison") == "Jarvison"


def test_puis_untouched_and_other_text():
    s = "Tourne la tête à gauche, regarde la porte, puis reviens au centre lentement."
    assert sc.correct(s) == s
    assert sc.correct("") == ""


def test_missing_or_empty_file_is_noop(tmp_path):
    assert sc.correct("Helen", path=str(tmp_path / "nope.txt")) == "Helen"
    empty = tmp_path / "empty.txt"
    empty.write_text("# rien\n\n")
    assert sc.correct("Helen", path=str(empty)) == "Helen"


def test_custom_file(tmp_path):
    f = tmp_path / "c.txt"
    f.write_text("# commentaire\nfoo, bar => Baz\nligne invalide\n", encoding="utf-8")
    assert sc.correct("Foo et BAR", path=str(f)) == "Baz et Baz"


def test_env_path(tmp_path, monkeypatch):
    f = tmp_path / "c.txt"
    f.write_text("x => Y\n", encoding="utf-8")
    monkeypatch.setenv("STT_CORRECTIONS", str(f))
    sc.reload()
    assert sc.correct("x Helen") == "Y Helen"
    monkeypatch.setenv("STT_CORRECTIONS", "off")
    sc.reload()
    assert sc.correct("Helen") == "Helen"
    monkeypatch.delenv("STT_CORRECTIONS")
    sc.reload()
