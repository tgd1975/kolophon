-- Eigene Daten des Servers. JSON bleibt Text, so wie es kam.
CREATE TABLE sammlungen (
    kennung text PRIMARY KEY,
    name    text NOT NULL,
    zweck   text NOT NULL
);

-- Vom Geräteschlüssel nur der Hash
CREATE TABLE schluessel (
    id       text PRIMARY KEY,
    sammlung text NOT NULL REFERENCES sammlungen,
    name     text NOT NULL,
    hash     text NOT NULL UNIQUE,
    angelegt text NOT NULL,
    geraet   text,
    gesperrt boolean NOT NULL DEFAULT false
);

CREATE TABLE aufnahmen (
    sammlung  text NOT NULL REFERENCES sammlungen,
    aufnahme  text NOT NULL,
    inhalt    text NOT NULL,
    abschluss text,
    fertig    boolean NOT NULL DEFAULT false,
    PRIMARY KEY (sammlung, aufnahme)
);

CREATE TABLE bilder (
    sammlung text NOT NULL,
    bild     text NOT NULL,
    aufnahme text NOT NULL,
    sha256   text NOT NULL,
    endung   text NOT NULL,
    PRIMARY KEY (sammlung, bild),
    FOREIGN KEY (sammlung, aufnahme) REFERENCES aufnahmen
);
CREATE INDEX bilder_je_aufnahme ON bilder (sammlung, aufnahme);

CREATE TABLE ereignisse (
    sammlung  text NOT NULL REFERENCES sammlungen,
    kennung   text NOT NULL,
    art       text NOT NULL,
    inhalt    text NOT NULL,
    empfangen text NOT NULL,
    PRIMARY KEY (sammlung, kennung)
);
CREATE INDEX ereignisse_je_art ON ereignisse (sammlung, art);
