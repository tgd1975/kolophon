import pytest

from kolophon_core.umschrift import enthaelt_kyrillisch, umschrift_deutsch, umschrift_iso9


@pytest.mark.parametrize(
    "kyrillisch, latein",
    [
        ("Вымышленский", "Wymyschlenski"),  # ы, -ий am Ende
        ("Достоевский", "Dostojewski"),  # Beispiel aus dem Konzept: е nach Vokal
        ("Ежеквакс", "Jeschekwaks"),  # е am Wortanfang
        ("Бурисеплюх", "Burissepljuch"),  # с zwischen Vokalen
        ("Щеблюк", "Schtschebljuk"),
        ("Чекрумый", "Tschekrumy"),  # -ый
        ("Жёбнуг", "Schobnug"),  # ё nach Zischlaut
        ("Пурёзмук", "Purjosmuk"),
        ("Мильиблукский", "Miljiblukski"),  # ь vor и
        ("Объездной", "Objesdnoi"),  # ъ vor е
        ("Клайский Вюрий", "Klaiski Wjuri"),
        ("Йобур", "Jobur"),
        ("Хвойпая", "Chwoipaja"),
        ("Цаблук", "Zabluk"),
        ("ЩЕБЛЮК", "SCHTSCHEBLJUK"),  # Rücken in Großbuchstaben
        ("Щ. Юрьекс", "Schtsch. Jurjeks"),
        ("Сѣверный лѣсъ", "Sewerny les"),  # Schreibweise vor 1918
    ],
)
def test_deutsche_umschrift(kyrillisch, latein):
    assert umschrift_deutsch(kyrillisch) == latein


@pytest.mark.parametrize(
    "kyrillisch, latein",
    [
        ("Достоевский", "Dostoevskij"),
        ("Жёбнуг", "Žëbnug"),
        ("Щеблюк Вюрий", "Ŝeblûk Vûrij"),
        ("Чехарда", "Čeharda"),
        ("Морькая", "Morʹkaâ"),
    ],
)
def test_iso9(kyrillisch, latein):
    assert umschrift_iso9(kyrillisch) == latein


def test_zerlegte_zeichen_und_betonung():
    assert umschrift_deutsch("Пурёзмук") == "Purjosmuk"
    assert umschrift_deutsch("Клайский") == "Klaiski"
    assert umschrift_deutsch("за́мок") == "samok"


def test_latein_bleibt_unveraendert():
    assert umschrift_deutsch("Der Nebelsee, Band 2") == "Der Nebelsee, Band 2"
    assert umschrift_iso9("Café") == "Café"


def test_kyrillisch_erkennen():
    assert enthaelt_kyrillisch("Band Щ")
    assert not enthaelt_kyrillisch("Band 2")
