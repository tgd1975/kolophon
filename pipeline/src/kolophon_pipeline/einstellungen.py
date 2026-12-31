"""Was aus der Umgebung kommt. Lokal setzt es `kolophon-lokal status --env`."""
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

_REPOSITORY = Path(__file__).resolve().parents[3]


class Fehlt(Exception):
    pass


@dataclass(frozen=True)
class Einstellungen:
    katalog: str
    bilder: Path
    config: Path
    prompts: Path
    eigene_listen: Path  # besondere Bücher; nur die Vorgabedatei darf fehlen


def lesen(umgebung: Mapping[str, str] | None = None, *, wurzel: Path | None = None) -> Einstellungen:
    env = os.environ if umgebung is None else umgebung
    noetig = ("SPARK_REMOTE", "KOLOPHON_KATALOG") + (() if wurzel else ("KOLOPHON_BILDER",))
    if fehlt := [n for n in noetig if not env.get(n)]:
        raise Fehlt(f"nicht gesetzt: {', '.join(fehlt)}")
    genannt = env.get("KOLOPHON_BESONDERE")
    if genannt and not Path(genannt).is_file():
        # Still ohne sie liefe die Pipeline weiter und gäbe eigene Themen frei
        raise Fehlt("die in KOLOPHON_BESONDERE genannte Datei fehlt")
    return Einstellungen(
        katalog=env["KOLOPHON_KATALOG"],
        bilder=wurzel or Path(env["KOLOPHON_BILDER"]),
        config=Path(env.get("KOLOPHON_REGELN") or _REPOSITORY / "config"),
        prompts=Path(env.get("KOLOPHON_PROMPTS") or _REPOSITORY / "prompts"),
        eigene_listen=Path(genannt or _REPOSITORY / "data" / "besondere.toml"),
    )
