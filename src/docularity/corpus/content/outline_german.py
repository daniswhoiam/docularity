"""German vocabulary for outline-driven documents.

All text is original and MIT-licensed like the rest of the generator. The
grammar rules of :mod:`docularity.corpus.content.german` hold here as well:

* noun-phrase slots carry their article and name their case (``{part.gen}``,
  ``{team.acc}``); all of them are singular;
* prepositions that contract with an article (``zu``, ``bei``, ``von``,
  ``an``, ``in``) never stand directly before a noun-phrase slot;
* date slots are complete adverbials ("am Montag") and follow no preposition.

Device names are made up and carry a type number rather than a brand-like
name, so none of them points at a real product.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from docularity.corpus.content.outline_model import (
    Chapter,
    GenreVocabulary,
    NounPhrase,
    OutlineVocabulary,
)
from docularity.corpus.content.stress import DE_LOW_HIGH_QUOTES, EN_DASH, NBSP

_OPEN, _CLOSE = DE_LOW_HIGH_QUOTES


def _np(nominative: str, dative: str, genitive: str, accusative: str | None = None) -> NounPhrase:
    """A noun phrase; the accusative equals the nominative unless it is given (masculine)."""
    return NounPhrase(nominative, accusative or nominative, dative, genitive)


def _feminine(nominative: str) -> NounPhrase:
    """A feminine noun phrase: "die X", "der X" in the dative and genitive."""
    rest = nominative.removeprefix("die ")
    return NounPhrase(nominative, nominative, f"der {rest}", f"der {rest}")


MANUAL: Final = GenreVocabulary(
    titles=(
        "Bedienungsanleitung für {device.acc}",
        "Betriebs- und Wartungsanleitung für {device.acc}",
        "Gebrauchsanweisung und Pflegehinweise für {device.acc}",
        "Technisches Handbuch für {device.acc}",
    ),
    chapters=(
        Chapter(
            "Zu dieser Anleitung",
            ("Zweck dieser Anleitung", "Aufbau der Warnhinweise", "Mitgeltende Unterlagen"),
        ),
        Chapter(
            "Sicherheit",
            (
                "Bestimmungsgemäße Verwendung",
                "Vorhersehbare Fehlanwendung",
                "Qualifikation des Personals",
                "Persönliche Schutzausrüstung",
            ),
        ),
        Chapter(
            "Produktbeschreibung",
            ("Übersicht der Bedienelemente", "Anzeigen und Symbole", "Typenschild"),
        ),
        Chapter(
            "Lieferung und Transport",
            ("Lieferumfang", "Auspacken und Prüfen", "Transportschäden melden"),
        ),
        Chapter(
            "Aufstellung und Anschluss",
            ("Anforderungen an den Aufstellort", "Elektrischer Anschluss", "Wandmontage"),
        ),
        Chapter(
            "Inbetriebnahme",
            ("Erstes Einschalten", "Grundeinstellungen", "Sprache und Uhrzeit einstellen"),
        ),
        Chapter(
            "Bedienung",
            ("Ein- und Ausschalten", "Betriebsarten", "Täglicher Betrieb", "Zeitprogramme"),
        ),
        Chapter(
            "Reinigung und Pflege",
            ("Geeignete Reinigungsmittel", "Reinigung von außen", "Pflege der Oberflächen"),
        ),
        Chapter(
            "Wartung",
            ("Wartungsplan", "Verschleißteile", "Wartung durch den Kundendienst"),
        ),
        Chapter(
            "Störungen beheben",
            (
                "Fehlermeldungen und ihre Bedeutung",
                "Zurücksetzen auf Werkseinstellungen",
                "Wenn nichts mehr hilft",
            ),
        ),
        Chapter(
            "Außerbetriebnahme und Entsorgung",
            (
                "Lagerung bei längerer Nichtbenutzung",
                "Entsorgung von Altgeräten",
                "Akkus und Batterien",
            ),
        ),
        Chapter(
            "Technische Daten",
            ("Abmessungen und Gewicht", "Umgebungsbedingungen", "Elektrische Kennwerte"),
        ),
        Chapter(
            "Garantie und Kundendienst",
            ("Garantiebedingungen", "Kontakt zum Kundendienst", "Reparaturen"),
        ),
        Chapter(
            "Ersatzteile und Zubehör",
            ("Ersatzteile bestellen", "Empfohlenes Zubehör"),
        ),
    ),
    details=(
        "Prüfung {part.gen}",
        "Reinigung {part.gen}",
        "Austausch {part.gen}",
        "Wartung {part.gen}",
        "Einbau {part.gen}",
        "Ausbau {part.gen}",
        "Pflege {part.gen}",
        "Typische Fehler {part.gen}",
    ),
    long_headings=(
        "Was zu tun ist, wenn das Gerät nach längerer Lagerung nicht startet",
        "Was passiert, wenn das Gerät innerhalb der Garantiezeit beschädigt wird",
        "Hinweise zur sicheren Verwendung in Räumen mit sehr hoher Luftfeuchtigkeit",
    ),
    parts=(
        _np("das Netzteil", "dem Netzteil", "des Netzteils"),
        _np("der Akku", "dem Akku", "des Akkus", "den Akku"),
        _np("das Gehäuse", "dem Gehäuse", "des Gehäuses"),
        _feminine("die Bedieneinheit"),
        _np("das Display", "dem Display", "des Displays"),
        _feminine("die Dichtung"),
        _np("der Hauptschalter", "dem Hauptschalter", "des Hauptschalters", "den Hauptschalter"),
        _np("das Ladekabel", "dem Ladekabel", "des Ladekabels"),
        _feminine("die Wandhalterung"),
        _np(
            "der Temperatursensor",
            "dem Temperatursensor",
            "des Temperatursensors",
            "den Temperatursensor",
        ),
        _feminine("die Schutzabdeckung"),
        _np("der Luftfilter", "dem Luftfilter", "des Luftfilters", "den Luftfilter"),
    ),
    sentences=(
        "Lesen Sie diese Anleitung vollständig, bevor Sie das Gerät zum ersten Mal benutzen.",
        "Bewahren Sie die Anleitung so auf, dass sie jederzeit griffbereit ist.",
        "Prüfen Sie {part.acc} mindestens einmal im Monat auf sichtbare Schäden.",
        "Schalten Sie das Gerät aus und ziehen Sie den Netzstecker, bevor Sie {part.acc} reinigen.",
        "{part.nom} darf nur von geschultem Personal ausgetauscht werden.",
        "Verwenden Sie zum Reinigen ein weiches, leicht feuchtes Tuch und keine scharfen Mittel.",
        "Bei Fragen zur Bedienung hilft {team.nom} gern weiter.",
        f"Die zulässige Umgebungstemperatur liegt zwischen 5 und 35{NBSP}°C.",
        "Wenn die Anzeige rot blinkt, ist {part.nom} nicht richtig eingesetzt.",
        "Nach etwa {few} Minuten ist das Gerät betriebsbereit.",
        "Die Garantie gilt nur, wenn die Wartung nach Plan durchgeführt wurde.",
        "Ersatzteile erhalten Sie über {org} oder direkt beim Hersteller.",
        "Ein kurzer Signalton zeigt an, dass {part.nom} gewechselt werden muss.",
        "Das Gerät ist nur für den Gebrauch in trockenen Innenräumen bestimmt.",
        "Die Seriennummer des Geräts steht auf dem Typenschild an der Rückseite.",
        "Halten Sie Kinder und Haustiere während des Betriebs vom Gerät fern.",
        "Stellen Sie das Gerät auf eine ebene, stabile und hitzebeständige Fläche.",
        "Notieren Sie die angezeigte Fehlernummer, bevor Sie {team.acc} anrufen.",
    ),
)

SPECIFICATION: Final = GenreVocabulary(
    titles=(
        "Lastenheft für das Projekt {codename}",
        "Pflichtenheft für {system.acc}",
        "Anforderungsspezifikation für {system.acc}",
        f"Schnittstellenbeschreibung für das Projekt {_OPEN}{{codename}}{_CLOSE}",
    ),
    chapters=(
        Chapter(
            "Einleitung",
            ("Zweck des Dokuments", "Mitgeltende Unterlagen", "Aufbau des Dokuments"),
        ),
        Chapter(
            "Ausgangssituation",
            ("Ist-Zustand", "Schwachstellen des bisherigen Verfahrens"),
        ),
        Chapter("Zielsetzung", ("Soll-Zustand", "Abgrenzung", "Erfolgskriterien")),
        Chapter("Begriffe und Abkürzungen", ("Fachbegriffe", "Abkürzungen")),
        Chapter(
            "Funktionale Anforderungen",
            (
                "Rollen und Berechtigungen",
                "Anmeldung und Abmeldung",
                "Suche und Filter",
                "Benachrichtigungen",
                "Import und Export",
            ),
        ),
        Chapter(
            "Nichtfunktionale Anforderungen",
            (
                "Leistung und Antwortzeiten",
                "Verfügbarkeit",
                "Skalierbarkeit",
                "Barrierefreiheit",
            ),
        ),
        Chapter(
            "Systemarchitektur",
            ("Komponenten", "Verteilung auf die Server", "Eingesetzte Technologien"),
        ),
        Chapter("Datenmodell", ("Entitäten und Beziehungen", "Stammdaten", "Datenqualität")),
        Chapter(
            "Schnittstellen",
            ("Externe Schnittstellen", "Interne Schnittstellen", "Datenformate"),
        ),
        Chapter(
            "Benutzeroberfläche",
            ("Navigation", "Formulare und Eingabeprüfung", "Darstellung auf Mobilgeräten"),
        ),
        Chapter(
            "Sicherheit und Datenschutz",
            ("Verschlüsselung", "Protokollierung", "Löschfristen"),
        ),
        Chapter(
            "Betrieb und Wartung",
            ("Datensicherung", "Überwachung des Betriebs", "Fehlerbehandlung"),
        ),
        Chapter("Test und Abnahme", ("Testumgebung", "Testfälle", "Abnahmekriterien")),
        Chapter(
            "Projektorganisation",
            ("Meilensteine", "Rollen im Projekt", "Risiken und Gegenmaßnahmen"),
        ),
        Chapter("Offene Punkte", ("Noch zu klären", "Entscheidungsbedarf")),
        Chapter("Anhang", ("Änderungshistorie", f"Anlage A {EN_DASH} Beispieldaten")),
    ),
    details=(
        "Aufbau {part.gen}",
        "Funktionsumfang {part.gen}",
        "Validierung {part.gen}",
        "Konfiguration {part.gen}",
        "Test {part.gen}",
        "Abnahme {part.gen}",
        "Überwachung {part.gen}",
        "Fehlerbehandlung {part.gen}",
    ),
    long_headings=(
        "Anforderungen an die Verfügbarkeit des Systems während der monatlichen Wartungsfenster",
        "Wie {part.nom} mit fehlerhaften oder unvollständigen Datensätzen umgehen soll",
        "Welche Daten aus dem Altsystem vor der Umstellung übernommen werden müssen",
    ),
    parts=(
        _np("das Anmeldeformular", "dem Anmeldeformular", "des Anmeldeformulars"),
        _feminine("die Suchfunktion"),
        _np("der Datenimport", "dem Datenimport", "des Datenimports", "den Datenimport"),
        _feminine("die Schnittstelle zur Buchhaltung"),
        _np("das Benutzerkonto", "dem Benutzerkonto", "des Benutzerkontos"),
        _np("der Export", "dem Export", "des Exports", "den Export"),
        _feminine("die Startseite"),
        _np("das Rechtekonzept", "dem Rechtekonzept", "des Rechtekonzepts"),
        _np("der Nachtlauf", "dem Nachtlauf", "des Nachtlaufs", "den Nachtlauf"),
        _feminine("die Protokolldatei"),
        _np("das Berichtsmodul", "dem Berichtsmodul", "des Berichtsmoduls"),
        _feminine("die Passwortrichtlinie"),
    ),
    sentences=(
        "Das System muss mindestens {count} gleichzeitige Sitzungen ohne Leistungseinbußen "
        "verarbeiten.",
        "{part.nom} wird über eine verschlüsselte Verbindung angebunden.",
        "Die Antwortzeit für eine einfache Suche darf zwei Sekunden nicht überschreiten.",
        "Alle Änderungen werden mit Zeitstempel und Benutzername protokolliert.",
        "Die Abnahme erfolgt durch {team.acc} nach einem erfolgreichen Testlauf.",
        "Für {part.acc} ist eine eigene Testumgebung vorgesehen.",
        "Diese Anforderung hat hohe Priorität und muss {date} umgesetzt sein.",
        "Personenbezogene Daten werden nach Ablauf der Löschfrist automatisch entfernt.",
        "Die Schnittstelle liefert die Daten im Format JSON und in der Zeichenkodierung UTF-8.",
        "Offen ist noch, ob {part.nom} schon in der ersten Ausbaustufe enthalten sein soll.",
        "{person} verantwortet die fachliche Abnahme, {person2} die technische.",
        "Fehlermeldungen müssen für die Nutzerinnen und Nutzer verständlich formuliert sein.",
        "Die Verfügbarkeit soll im Jahresmittel bei mindestens 99,5 Prozent liegen.",
        "Die Umsetzung erfolgt in {few} Stufen, die jeweils einzeln abgenommen werden.",
        "Bisher pflegt {team.nom} die Daten von Hand, was fehleranfällig ist.",
        "Für {part.acc} gelten dieselben Berechtigungen wie für die übrigen Funktionen.",
        "Jede Anforderung erhält eine eindeutige Nummer, auf die sich die Testfälle beziehen.",
        "Der Betrieb erfolgt im Rechenzentrum von {org} in {city}.",
    ),
)

RULES: Final = GenreVocabulary(
    titles=(
        "Hausordnung für {venue.acc}",
        "Benutzungsordnung für {venue.acc}",
        "Betriebsordnung von {org}",
        "Brandschutzordnung für {venue.acc}",
        "Regeln für die Nutzung der Gemeinschaftsräume",
    ),
    chapters=(
        Chapter("Allgemeine Bestimmungen", ("Zweck dieser Ordnung", "Begriffsbestimmungen")),
        Chapter(
            "Geltungsbereich",
            ("Räumlicher Geltungsbereich", "Für wen diese Ordnung gilt"),
        ),
        Chapter(
            "Nutzungszeiten",
            (
                "Öffnungszeiten an Werktagen",
                "Öffnungszeiten an Sonn- und Feiertagen",
                "Sonderöffnungen",
            ),
        ),
        Chapter(
            "Zutritt und Schlüssel",
            ("Ausgabe von Schlüsseln", "Verlust von Schlüsseln", "Zutritt für Gäste"),
        ),
        Chapter("Ruhezeiten", ("Mittagsruhe", "Nachtruhe", "Lärm durch Handwerksarbeiten")),
        Chapter(
            "Sauberkeit und Ordnung",
            (
                "Treppenhaus und Flure",
                "Keller und Dachboden",
                "Fahrräder und Kinderwagen",
                "Haustiere",
            ),
        ),
        Chapter("Abfall und Recycling", ("Mülltrennung", "Sperrmüll", "Sondermüll")),
        Chapter("Gemeinschaftsflächen", ("Nutzung des Gartens", "Grillen", "Spielen im Hof")),
        Chapter(
            "Sicherheit und Brandschutz",
            (
                "Rauchverbot",
                "Fluchtwege",
                "Feuerlöscher und Rauchmelder",
                "Verhalten im Brandfall",
            ),
        ),
        Chapter(
            "Veranstaltungen",
            ("Anmeldung von Veranstaltungen", "Musik und Lautstärke", "Aufräumen danach"),
        ),
        Chapter("Haftung", ("Schäden melden", "Versicherung")),
        Chapter("Verstöße und Folgen", ("Abmahnung", "Hausverbot")),
        Chapter(
            "Schlussbestimmungen",
            (
                "Änderungen dieser Ordnung",
                "Pflichten der Bewohnerinnen und Bewohner",
                "Salvatorische Klausel",
            ),
        ),
        Chapter("Inkrafttreten", ("Bekanntmachung", "Frühere Fassungen")),
    ),
    details=(
        "Nutzung {part.gen}",
        "Reinigung {part.gen}",
        "Buchung {part.gen}",
        "Beschädigung {part.gen}",
        "Instandhaltung {part.gen}",
        "Sperrung {part.gen}",
        "Regeln für {part.acc}",
        "Aufsicht über {part.acc}",
    ),
    long_headings=(
        "Umgang mit Fundsachen, die in den Gemeinschaftsräumen liegen gelassen werden",
        "Unter welchen Bedingungen {part.nom} auch außerhalb der Öffnungszeiten genutzt werden "
        "darf",
        "Was bei Feiern und Veranstaltungen mit mehr als {crowd} Gästen zu beachten ist",
    ),
    parts=(
        _np(
            "der Gemeinschaftsraum",
            "dem Gemeinschaftsraum",
            "des Gemeinschaftsraums",
            "den Gemeinschaftsraum",
        ),
        _feminine("die Waschküche"),
        _np("das Treppenhaus", "dem Treppenhaus", "des Treppenhauses"),
        _np("der Fahrradkeller", "dem Fahrradkeller", "des Fahrradkellers", "den Fahrradkeller"),
        _feminine("die Tiefgarage"),
        _np("der Innenhof", "dem Innenhof", "des Innenhofs", "den Innenhof"),
        _feminine("die Dachterrasse"),
        _np("das Gästezimmer", "dem Gästezimmer", "des Gästezimmers"),
        _feminine("die Küche im Erdgeschoss"),
        _np("der Spielplatz", "dem Spielplatz", "des Spielplatzes", "den Spielplatz"),
        _feminine("die Werkstatt"),
        _np("der Aufzug", "dem Aufzug", "des Aufzugs", "den Aufzug"),
    ),
    sentences=(
        f"In der Zeit von 22 bis 6{NBSP}Uhr ist die Nachtruhe einzuhalten.",
        "{part.nom} darf nur zu den ausgehängten Zeiten genutzt werden.",
        "Fluchtwege und Treppenhäuser sind jederzeit frei zu halten.",
        "Schäden sind unverzüglich bei {person} oder beim Hausmeister zu melden.",
        "Das Abstellen von Fahrrädern im Treppenhaus ist nicht gestattet.",
        "Die Schlüssel werden nur gegen Unterschrift ausgegeben.",
        "Wer {part.acc} nutzt, hinterlässt alles sauber und aufgeräumt.",
        "Veranstaltungen sind spätestens {few} Wochen vorher schriftlich anzumelden.",
        "Bei wiederholten Verstößen kann ein Hausverbot ausgesprochen werden.",
        "Diese Ordnung tritt {date} in Kraft und ersetzt alle früheren Fassungen.",
        "Für Schäden durch unsachgemäße Nutzung haften die Verursacher.",
        "Grillen ist nur auf den dafür vorgesehenen Flächen erlaubt.",
        "Der Müll wird getrennt nach Papier, Glas, Verpackungen und Restmüll entsorgt.",
        "Ausnahmen von dieser Regel genehmigt {team.nom} im Einzelfall.",
        "Die Reinigung {part.gen} übernehmen die Nutzerinnen und Nutzer im wöchentlichen Wechsel.",
        "Ein Aushang mit den aktuellen Zeiten hängt neben dem Eingang.",
        "Gäste sind willkommen, solange sie sich an diese Ordnung halten.",
        "Der Schlüssel für {part.acc} liegt bei {person} und wird nur gegen Unterschrift "
        "ausgegeben.",
    ),
)

HANDBOOK: Final = GenreVocabulary(
    titles=(
        "Mitarbeiterhandbuch {org}",
        "Handbuch für neue Kolleginnen und Kollegen",
        "Organisationshandbuch {org}",
        "Leitfaden für die Zusammenarbeit bei {org}",
    ),
    chapters=(
        Chapter("Willkommen", ("Ein Wort vorab", "Ihr erster Arbeitstag")),
        Chapter("Über uns", ("Unser Leitbild", "Geschichte", "Standorte")),
        Chapter("Organisation", ("Abteilungen und Teams", "Geschäftsleitung", "Betriebsrat")),
        Chapter(
            "Arbeitszeit",
            (
                "Kernarbeitszeit",
                "Gleitzeit",
                "Überstunden und Freizeitausgleich",
                "Mobiles Arbeiten",
            ),
        ),
        Chapter(
            "Urlaub und Abwesenheit",
            ("Urlaubsantrag", "Krankmeldung", "Elternzeit", "Sonderurlaub"),
        ),
        Chapter(
            "Vergütung und Zusatzleistungen",
            ("Gehaltsabrechnung", "Zuschüsse", "Betriebliche Altersvorsorge"),
        ),
        Chapter(
            "Dienstreisen",
            ("Reiseplanung", "Reisekostenabrechnung", "Reisen mit dem Dienstwagen"),
        ),
        Chapter(
            "Arbeitsplatz und Ausstattung",
            ("Erstausstattung", "Schlüssel und Zugangskarten", "Arbeitsplätze buchen"),
        ),
        Chapter(
            "IT und Kommunikation",
            ("Passwörter", "E-Mail und Kalender", "Telefonie", "IT-Support"),
        ),
        Chapter(
            "Gesundheit und Arbeitsschutz",
            ("Betriebsärztlicher Dienst", "Erste Hilfe", "Bildschirmarbeit"),
        ),
        Chapter(
            "Weiterbildung",
            ("Schulungsangebote", "Fortbildungsbudget", "Mitarbeitergespräche"),
        ),
        Chapter(
            "Datenschutz und Vertraulichkeit",
            (
                "Umgang mit Kundendaten",
                "Vertrauliche Unterlagen",
                "Datenschutzvorfälle melden",
            ),
        ),
        Chapter("Ansprechpersonen", ("Personalabteilung", "Vertrauensperson")),
        Chapter("Häufige Fragen", ("Fragen zur Arbeitszeit", "Fragen zum Urlaub")),
    ),
    details=(
        "Ablauf {part.gen}",
        "Fristen für {part.acc}",
        "Formulare für {part.acc}",
        "Regeln für {part.acc}",
        "Sonderfälle {part.gen}",
        "Zuständigkeit für {part.acc}",
        "Checkliste für {part.acc}",
        "Dokumentation {part.gen}",
    ),
    long_headings=(
        "Häufige Fragen zur Abrechnung von Reisekosten bei mehrtägigen Dienstreisen ins Ausland",
        "Regeln für die Nutzung privater Geräte im Firmennetz und im Homeoffice",
        "Zuständigkeiten und Vertretungen während der Sommerferien und an den Brückentagen im "
        "{month}",
        "Ablauf der jährlichen Sicherheitsunterweisung für neue und erfahrene Beschäftigte aller "
        "Standorte",
    ),
    parts=(
        _np("der Urlaubsantrag", "dem Urlaubsantrag", "des Urlaubsantrags", "den Urlaubsantrag"),
        _feminine("die Krankmeldung"),
        _feminine("die Reisekostenabrechnung"),
        _feminine("die Zeiterfassung"),
        _np(
            "der Freizeitausgleich",
            "dem Freizeitausgleich",
            "des Freizeitausgleichs",
            "den Freizeitausgleich",
        ),
        _feminine("die Fortbildung"),
        _feminine("die Elternzeit"),
        _feminine("die Dienstreise"),
        _np("das Mitarbeitergespräch", "dem Mitarbeitergespräch", "des Mitarbeitergesprächs"),
        _feminine("die Einarbeitung"),
        _np("das Jobticket", "dem Jobticket", "des Jobtickets"),
        _feminine("die Vertretungsregelung"),
    ),
    sentences=(
        f"Die Kernarbeitszeit liegt montags bis donnerstags zwischen 9 und 15{NBSP}Uhr.",
        "Urlaubsanträge stellen Sie bitte mindestens {few} Wochen im Voraus.",
        f"Bei Krankheit informieren Sie {{team.acc}} bis spätestens 9{NBSP}Uhr.",
        "Für {part.acc} ist {person} zuständig.",
        "Neue Kolleginnen und Kollegen erhalten am ersten Tag einen Laptop und eine Zugangskarte.",
        "Überstunden werden innerhalb von {few} Monaten durch Freizeit ausgeglichen.",
        "Die Reisekosten werden nach den geltenden Sätzen erstattet.",
        "Das Passwort muss alle drei Monate geändert werden.",
        "Für Fragen zur Gehaltsabrechnung steht {team.nom} zur Verfügung.",
        "Mobiles Arbeiten ist nach Absprache an bis zu zwei Tagen pro Woche möglich.",
        "Wer eine Fortbildung besuchen möchte, stimmt das mit der Teamleitung ab.",
        "Kundendaten dürfen nicht auf privaten Geräten gespeichert werden.",
        "Das jährliche Mitarbeitergespräch findet in der Regel im {month} statt.",
        "Die Anträge dafür liegen im Intranet bereit und werden digital eingereicht.",
        "Für {part.acc} gibt es im Intranet ein eigenes Formular.",
        "Bitte stimmen Sie Abwesenheiten rechtzeitig mit Ihrem Team ab.",
        f"Unsere Büros in {{city}} und {{city2}} sind werktags ab 7{NBSP}Uhr geöffnet.",
        "Der Betriebsrat ist bei allen Fragen zur Arbeitszeit ansprechbar.",
    ),
)

DEVICES: Final = (
    _feminine("die Wärmepumpe Typ 8-40"),
    _np(
        "der Kaffeevollautomat Typ 3-12",
        "dem Kaffeevollautomaten Typ 3-12",
        "des Kaffeevollautomaten Typ 3-12",
        "den Kaffeevollautomaten Typ 3-12",
    ),
    _np("das Lüftungsgerät Typ 2-15", "dem Lüftungsgerät Typ 2-15", "des Lüftungsgeräts Typ 2-15"),
    _np(
        "der Luftentfeuchter Typ 20-5",
        "dem Luftentfeuchter Typ 20-5",
        "des Luftentfeuchters Typ 20-5",
        "den Luftentfeuchter Typ 20-5",
    ),
    _np("das Ladegerät Typ 12-4", "dem Ladegerät Typ 12-4", "des Ladegeräts Typ 12-4"),
    _np(
        "der Etikettendrucker Typ 4-60",
        "dem Etikettendrucker Typ 4-60",
        "des Etikettendruckers Typ 4-60",
        "den Etikettendrucker Typ 4-60",
    ),
    _np(
        "der Hochdruckreiniger Typ 150-2",
        "dem Hochdruckreiniger Typ 150-2",
        "des Hochdruckreinigers Typ 150-2",
        "den Hochdruckreiniger Typ 150-2",
    ),
    _feminine("die Tischkreissäge Typ 210-1"),
)

SYSTEMS: Final = (
    _np("das Buchungssystem", "dem Buchungssystem", "des Buchungssystems"),
    _feminine("die Zeiterfassung"),
    _np("das Lagerverwaltungssystem", "dem Lagerverwaltungssystem", "des Lagerverwaltungssystems"),
    _feminine("die Kundendatenbank"),
    _np("das Ticketsystem", "dem Ticketsystem", "des Ticketsystems"),
    _feminine("die Mitgliederverwaltung"),
    _feminine("die Raumbuchung"),
    _np("das Bestellportal", "dem Bestellportal", "des Bestellportals"),
)

DETAILS: Final = (
    "Voraussetzungen",
    "Ablauf",
    "Ausnahmen",
    "Zuständigkeiten",
    "Fristen",
    "Beispiel aus der Praxis",
    "Häufige Fehler",
    "Ergänzende Hinweise",
    "Checkliste",
    "Nachweise",
    "Formulare und Vorlagen",
    "Sonderfälle",
    "Übergangsregelung",
    "Vorgehen im Notfall",
    "Grenzwerte",
    "Prüfintervalle",
    "Kosten und Abrechnung",
    "Rückfragen",
    "Zusammenfassung",
    "Hintergrund",
    "Begründung",
    "Geltungsdauer",
    "Meldeweg",
    "Eskalation",
    "Vertretung",
    "Dokumentation",
    "Beispielrechnung",
    "Schritt für Schritt",
    "Tipps aus der Praxis",
    "Was nicht erlaubt ist",
    "Wer entscheidet?",
    "Zeitplan für {act.acc}",
    "Zuständigkeit für {act.acc}",
    "Regelung ab {year}",
    "Besonderheiten in {city}",
    "Ansprechperson: {person}",
    "Termine im {month}",
    "Aufgaben für {team.acc}",
    "Abstimmung mit {org}",
    "Variante für den Standort {city}",
)

LONG_HEADINGS: Final = (
    "Vorgehen bei Störungen, die außerhalb der regulären Arbeitszeit am Wochenende auftreten",
    "Übergangsregelung für alle Verträge, die vor dem 1. Januar {year} abgeschlossen wurden",
    "Wie {team.nom} mit Rückfragen umgeht, die nicht eindeutig zugeordnet werden können",
    "Hinweise für alle, die zum ersten Mal selbst {act.acc} organisieren",
    "Welche Unterlagen bis zum Ende des Monats bei {person} eingereicht werden müssen",
    "Abstimmung mit {org} über die gemeinsame Nutzung der Räume im zweiten Obergeschoss",
    "Warum wir die bisherige Regelung im {month} grundlegend überarbeitet haben",
    "Was sich für Kolleginnen und Kollegen in {city} durch die neue Regelung ändert",
)

SENTENCES: Final = (
    "Weitere Informationen finden Sie im Anhang auf den Seiten {page_range}.",
    "Diese Regelung gilt ab sofort für alle Standorte und Abteilungen.",
    "Rückfragen beantwortet {person} gern auch telefonisch.",
    "Die Angaben in diesem Abschnitt werden einmal im Jahr überprüft.",
    "Abweichungen sind nur nach Rücksprache mit {team.dat} zulässig.",
    "Zuständig für die Umsetzung ist {team.nom}.",
    "Die folgenden Punkte gelten zusätzlich zu den allgemeinen Vorgaben.",
    "Änderungen gegenüber der letzten Fassung betreffen vor allem diesen Abschnitt.",
    "Die Vorlage dafür liegt im Intranet unter Formulare.",
    "Bitte prüfen Sie vorher, ob alle Voraussetzungen erfüllt sind.",
    "Im Zweifel entscheidet {person} nach Rücksprache mit {team.dat}.",
    "Ein Beispiel dafür steht im folgenden Abschnitt.",
    "Die Frist beträgt in der Regel {few} Wochen.",
    "Für Sonderfälle gibt es eine eigene Regelung, die bei {person} erfragt werden kann.",
    "Die Kosten von rund {money} trägt {org}.",
    "Nach der Prüfung wird das Ergebnis schriftlich festgehalten.",
    "Die Regelung wurde {date} mit {team.dat} abgestimmt.",
    "Was hier nicht geregelt ist, klärt {person} im Einzelfall.",
    "Die Rückmeldungen zur letzten Fassung lauteten meist {quote}.",
    f"Das Formular dafür trägt die Überschrift {_OPEN}Antrag auf Ausnahme{_CLOSE}.",
)

VOCABULARY: Final = OutlineVocabulary(
    genres=MappingProxyType(
        {
            "manual": MANUAL,
            "specification": SPECIFICATION,
            "rules": RULES,
            "handbook": HANDBOOK,
        }
    ),
    devices=DEVICES,
    systems=SYSTEMS,
    details=DETAILS,
    long_headings=LONG_HEADINGS,
    sentences=SENTENCES,
    continuation="Teil",
    section_word=None,
)
