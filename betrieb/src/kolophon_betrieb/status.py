"""Was läuft, aus welchem Stand, und sonst warum nicht. Nennt nie Werte von Zugangsdaten."""
import subprocess

from kolophon_lokal import dienste, docker

from . import migration, ports, programm, server_dienst, units, zustand

_FRIST = 60  # Sekunden je Abfrage: `status` soll nicht lange schweigen


def _journal(unit):
    lauf = subprocess.run(["journalctl", "--user", "--unit", unit, "--lines", "6", "--output", "cat", "--no-pager"],
                          capture_output=True, text=True)
    return lauf.stdout.strip()


def _lauscher_pid(port):
    wer = ports.lauscher(port)
    return wer[0] if wer else None


def _eingerueckt(text):
    return "".join(f"\n      {zeile}" for zeile in text.splitlines())


def _umgebung(inst, zustaende):
    if not zustand.bereit(inst):
        return False, "startet"
    try:
        fehlt = [f"{z.name} ({z.hinweis or 'gestoppt'})" for z in zustaende(inst.lokal()) if not z.laeuft]
    except (docker.DockerFehler, OSError) as fehler:
        return False, str(fehler)
    return (not fehlt), ("läuft" if not fehlt else f"ausgefallen: {', '.join(fehlt)}")


def _pruefe(inst, ordner, wechsel):
    return migration.hindernis(inst, ordner, wechsel, frist=_FRIST)


def bericht(inst, systemd, *, beschreibung=programm.beschreibung, lauscher_pid=_lauscher_pid, journal=_journal,
            zustaende=dienste.status, pruefe=_pruefe):
    """(Text, Rückgabewert). 0, wenn alle Dienste laufen."""
    zeilen = [f"Kolophon im Dauerbetrieb, Umgebung {inst.umgebung}, Daten in {inst.wurzel}",
              f"Programm: {beschreibung(inst, inst.aktuell) if inst.aktuell else 'noch keines'}"]
    if inst.voriger:
        zeilen.append(f"Voriger Stand (für 'zurueck'): {beschreibung(inst, inst.voriger)}")
    alles, umgebung_laeuft = True, False
    for dienst in units.DIENSTE:
        unit = inst.unit(dienst)
        werte = systemd.zeige(unit, "ActiveState", "SubState", "MainPID")
        aktiv = werte.get("ActiveState") == "active"
        grund = zustand.grund(inst, dienst)
        laeuft = False
        if aktiv and dienst == "umgebung":
            laeuft, wie = _umgebung(inst, zustaende)
            umgebung_laeuft = laeuft
        elif aktiv and dienst == "server":
            laeuft = str(lauscher_pid(inst.port)) == werte.get("MainPID")
            wie = f"läuft auf 127.0.0.1:{inst.port}" if laeuft else "startet"
        elif aktiv:
            laeuft, wie = True, "läuft"
        else:
            wie = "startet neu" if werte.get("SubState") == "auto-restart" else "gestoppt"
        if not laeuft:
            alles = False
            if grund:
                wie += f": {grund}"
            elif not aktiv and (letzte := journal(unit)):
                wie += f". Letzte Zeilen im Journal:{_eingerueckt(letzte)}"
        zeilen.append(f"  {unit:<28} {wie}")
    zeilen.append(_mistral(inst))
    # Fehlen Tabellen Spalten, bricht jeder Lauf ab, obwohl beide Dienste laufen. Nur lesend, wartet auf nichts
    if umgebung_laeuft and (steht_an := pruefe(inst, inst.programm(inst.aktuell), False)):
        zeilen.append(steht_an)
        alles = False
    return "\n".join(zeilen), 0 if alles else 1


def _mistral(inst):
    try:
        variable = server_dienst.schluessel_variable(inst.programm(inst.aktuell))
    except (OSError, KeyError, TypeError, ValueError):
        variable = "MISTRAL_API_KEY"
    datei = server_dienst.mistral_datei(inst)
    schluessel, warum = server_dienst.mistral_schluessel(inst, variable)  # nur die Datei, wie der Dienst
    if schluessel:
        return f"Schlüssel für Mistral: vorhanden ({datei})"
    return f"Schlüssel für Mistral: fehlt ({variable} in {datei}: {warum}). Neue Fotos werden nicht gelesen."
