"""German vocabulary for outline-driven documents.

All text is original and MIT-licensed like the rest of the generator. The
grammar rules of :mod:`docularity.corpus.content.german` hold here as well:

* noun-phrase slots carry their article and name their case (``{part.gen}``,
  ``{team.acc}``); all of them are singular;
* prepositions that contract with an article (``zu``, ``bei``, ``von``,
  ``an``, ``in``) never stand directly before a noun-phrase slot;
* date slots are complete adverbials ("am Montag") and follow no preposition.

Sentences come in three pools: those of a chapter fit only under that
chapter, those of a genre fit under any of its chapters, and the shared
ones fit under any genre.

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
            (
                "Lesen Sie diese Anleitung vollständig, bevor Sie das Gerät zum ersten Mal "
                "benutzen.",
                "Bewahren Sie die Anleitung so auf, dass sie jederzeit griffbereit ist.",
                f"Warnhinweise beginnen mit einem Signalwort wie {_OPEN}Vorsicht{_CLOSE} oder "
                f"{_OPEN}Warnung{_CLOSE} und sind farbig hinterlegt.",
                "Diese Anleitung beschreibt alle Ausführungen {device.gen}, die derzeit im "
                "Handel sind.",
                "Geben Sie die Anleitung mit, wenn Sie das Gerät an andere Personen weitergeben.",
                "Ergänzend zu dieser Anleitung gelten die Hinweise auf der Verpackung und im "
                "beiliegenden Faltblatt.",
                "Abbildungen in dieser Anleitung können vom tatsächlichen Aussehen {part.gen} "
                "leicht abweichen.",
                "Eine aktuelle Fassung der Anleitung erhalten Sie bei {org} auch als gedrucktes "
                "Heft.",
            ),
        ),
        Chapter(
            "Sicherheit",
            (
                "Bestimmungsgemäße Verwendung",
                "Vorhersehbare Fehlanwendung",
                "Qualifikation des Personals",
                "Persönliche Schutzausrüstung",
            ),
            (
                "Das Gerät ist nur für den Gebrauch in trockenen Innenräumen bestimmt.",
                "Halten Sie Kinder und Haustiere während des Betriebs vom Gerät fern.",
                "Arbeiten am geöffneten Gerät dürfen nur ausgebildete Elektrofachkräfte und der "
                "Kundendienst ausführen.",
                "Jede andere Verwendung als die hier beschriebene gilt als nicht bestimmungsgemäß.",
                "Betreiben Sie das Gerät nicht, wenn {part.nom} beschädigt ist oder fehlt.",
                "Tragen Sie bei Arbeiten am Gerät Schutzhandschuhe und gegebenenfalls eine "
                "Schutzbrille.",
                "Verändern Sie {part.acc} nicht eigenmächtig, denn dadurch erlischt die "
                "Betriebserlaubnis.",
                "Personen, die mit dem Gerät nicht vertraut sind, dürfen es nur unter Aufsicht "
                "benutzen.",
            ),
        ),
        Chapter(
            "Produktbeschreibung",
            ("Übersicht der Bedienelemente", "Anzeigen und Symbole", "Typenschild"),
            (
                "Die Seriennummer des Geräts steht auf dem Typenschild an der Rückseite.",
                "Von vorn gesehen zeigt die Abbildung das Gerät mit allen Bedienelementen und "
                "Anzeigen.",
                "{part.nom} befindet sich bei allen Ausführungen an derselben Stelle.",
                "Leuchtende Symbole im Display zeigen den aktuellen Betriebszustand {device.gen} "
                "an.",
                "Jedes Bedienelement ist mit einem eindeutigen Symbol und einer kurzen "
                "Beschriftung versehen.",
                "Auf dem Typenschild finden Sie außerdem Baujahr, Nennspannung und Schutzart.",
                "Eine Übersicht aller Symbole und ihrer Bedeutung steht in der Tabelle am Ende "
                "dieses Kapitels.",
                "Wie {part.nom} im Einzelnen aufgebaut ist, zeigt die Schnittzeichnung im Anhang.",
            ),
        ),
        Chapter(
            "Lieferung und Transport",
            ("Lieferumfang", "Auspacken und Prüfen", "Transportschäden melden"),
            (
                "Prüfen Sie direkt nach dem Auspacken, ob {part.nom} unbeschädigt und "
                "vollständig ist.",
                "Transportschäden müssen Sie innerhalb von {few} Tagen beim Lieferanten melden.",
                "Zum Lieferumfang gehören das Gerät, das Zubehör laut Packliste und eine "
                "Kurzanleitung.",
                "Beim Transport muss {part.nom} vor Stößen und Feuchtigkeit geschützt sein.",
                "Transportieren Sie das Gerät nur aufrecht und in der Originalverpackung.",
                "Heben Sie das Gerät immer zu zweit an und fassen Sie es nur an den Griffmulden.",
                "Die Originalverpackung sollten Sie aufheben, bis feststeht, dass das Gerät "
                "einwandfrei funktioniert.",
                "Fehlt ein Teil oder ist etwas beschädigt, wenden Sie sich bitte sofort an den "
                "Händler.",
                "Notieren Sie sichtbare Schäden auf dem Lieferschein und lassen Sie diese vom "
                "Fahrer bestätigen.",
            ),
        ),
        Chapter(
            "Aufstellung und Anschluss",
            ("Anforderungen an den Aufstellort", "Elektrischer Anschluss", "Wandmontage"),
            (
                "Stellen Sie das Gerät auf eine ebene, stabile und hitzebeständige Fläche.",
                "Halten Sie rundum einen Abstand von mindestens 10 Zentimetern zu Wänden und "
                "Möbeln ein.",
                "Schließen Sie das Gerät nur an eine ordnungsgemäß geerdete Steckdose an.",
                "Verwenden Sie keine Verlängerungskabel oder Mehrfachsteckdosen für den Anschluss.",
                "Die Wandhalterung trägt nur dann sicher, wenn sie mit den beiliegenden Dübeln "
                "befestigt wird.",
                "Achten Sie darauf, dass {part.nom} nach der Montage frei zugänglich bleibt.",
                "Vor dem Anschließen prüfen Sie, ob die Netzspannung mit der Angabe auf dem "
                "Typenschild übereinstimmt.",
                "Montieren Sie {part.acc} erst, wenn das Gerät fest an seinem Platz steht.",
            ),
        ),
        Chapter(
            "Inbetriebnahme",
            ("Erstes Einschalten", "Grundeinstellungen", "Sprache und Uhrzeit einstellen"),
            (
                "Nach etwa {few} Minuten ist das Gerät betriebsbereit.",
                "Beim ersten Einschalten führt ein Assistent Schritt für Schritt durch die "
                "Grundeinstellungen.",
                "Sprache, Datum und Uhrzeit lassen sich später jederzeit im Menü ändern.",
                "Entfernen Sie vor der Inbetriebnahme alle Schutzfolien und Transportsicherungen.",
                "Lassen Sie das Gerät nach dem Transport mindestens {few} Stunden bei "
                "Raumtemperatur stehen.",
                "Bei der ersten Inbetriebnahme prüft das Gerät selbstständig, ob {part.nom} "
                "richtig erkannt wird.",
                "Gewählte Grundeinstellungen bleiben auch nach einem Stromausfall erhalten.",
                "Sobald das Gerät betriebsbereit ist, erlischt die gelbe Kontrollleuchte.",
            ),
        ),
        Chapter(
            "Bedienung",
            ("Ein- und Ausschalten", "Betriebsarten", "Täglicher Betrieb", "Zeitprogramme"),
            (
                "Bei Fragen zur Bedienung hilft {team.nom} gern weiter.",
                "Drücken Sie den Hauptschalter etwa zwei Sekunden lang, um das Gerät "
                "einzuschalten.",
                "Mit den Pfeiltasten auf der Bedieneinheit wählen Sie die gewünschte Betriebsart.",
                "Im Sparbetrieb arbeitet das Gerät leiser und verbraucht deutlich weniger Strom.",
                "Ein Zeitprogramm schaltet das Gerät zu festen Zeiten selbstständig ein und "
                "wieder aus.",
                "Achten Sie im laufenden Betrieb darauf, dass {part.nom} nicht verdeckt wird.",
                "Wenn Sie das Gerät länger nicht benutzen, schalten Sie es am Hauptschalter "
                "vollständig aus.",
                "Bis zu {few} Zeitprogramme können gespeichert und einzeln aktiviert werden.",
                "Im täglichen Betrieb genügt es, {part.acc} einmal pro Woche kurz zu "
                "kontrollieren.",
            ),
        ),
        Chapter(
            "Reinigung und Pflege",
            ("Geeignete Reinigungsmittel", "Reinigung von außen", "Pflege der Oberflächen"),
            (
                "Schalten Sie das Gerät aus und ziehen Sie den Netzstecker, bevor Sie {part.acc} "
                "reinigen.",
                "Verwenden Sie zum Reinigen ein weiches, leicht feuchtes Tuch und keine scharfen "
                "Mittel.",
                "Scheuermilch, Lösungsmittel und Stahlwolle beschädigen die Oberflächen dauerhaft.",
                "Wischen Sie {part.acc} anschließend mit einem trockenen Tuch nach.",
                "Das Gehäuse darf weder mit einem Dampfreiniger noch unter fließendem Wasser "
                "gereinigt werden.",
                "Matte Oberflächen pflegen Sie am besten mit etwas Wasser und einem Tropfen "
                "Spülmittel.",
                "Eine gründliche Reinigung von außen genügt in der Regel alle {few} Wochen.",
                "Kalk und Fett lassen sich leichter entfernen, wenn Sie die Flecken nicht "
                "eintrocknen lassen.",
            ),
        ),
        Chapter(
            "Wartung",
            ("Wartungsplan", "Verschleißteile", "Wartung durch den Kundendienst"),
            (
                "Prüfen Sie {part.acc} mindestens einmal im Monat auf sichtbare Schäden.",
                "{part.nom} darf nur von geschultem Personal ausgetauscht werden.",
                "Ein kurzer Signalton zeigt an, dass {part.nom} gewechselt werden muss.",
                "Der Wartungsplan im Anhang nennt für jedes Bauteil das empfohlene Prüfintervall.",
                "Verschleißteile wie Dichtungen und Filter sind von der Garantie ausgenommen.",
                "Einmal im Jahr sollte der Kundendienst von {org} das Gerät gründlich überprüfen.",
                "Tragen Sie jede durchgeführte Wartung mit Datum und Unterschrift in das "
                "Wartungsprotokoll ein.",
                "Nach jeder Wartung muss das Gerät einen vollständigen Selbsttest ohne "
                "Fehlermeldung durchlaufen.",
            ),
        ),
        Chapter(
            "Störungen beheben",
            (
                "Fehlermeldungen und ihre Bedeutung",
                "Zurücksetzen auf Werkseinstellungen",
                "Wenn nichts mehr hilft",
            ),
            (
                "Wenn die Anzeige rot blinkt, ist {part.nom} nicht richtig eingesetzt.",
                "Notieren Sie die angezeigte Fehlernummer, bevor Sie {team.acc} anrufen.",
                "Viele Störungen lassen sich beheben, indem Sie das Gerät kurz aus- und wieder "
                "einschalten.",
                "Beim Zurücksetzen auf die Werkseinstellungen gehen alle eigenen Einstellungen "
                "verloren.",
                "Erscheint die Meldung erneut, trennen Sie das Gerät vom Netz und verständigen "
                "Sie den Kundendienst.",
                "Ist {part.nom} defekt, lässt sich die Störung nur durch einen Austausch beheben.",
                "Eine Liste aller Fehlercodes mit ihrer Bedeutung finden Sie im Anhang.",
                "Hilft keiner dieser Schritte weiter, kann {team.nom} das Problem meist "
                "telefonisch lösen.",
            ),
        ),
        Chapter(
            "Außerbetriebnahme und Entsorgung",
            (
                "Lagerung bei längerer Nichtbenutzung",
                "Entsorgung von Altgeräten",
                "Akkus und Batterien",
            ),
            (
                "Altgeräte gehören nicht in den Hausmüll, sondern zu einer kommunalen "
                "Sammelstelle.",
                "Akkus und Batterien müssen vor der Entsorgung entnommen und getrennt abgegeben "
                "werden.",
                "Lagern Sie das Gerät trocken, staubfrei und bei Temperaturen über dem "
                "Gefrierpunkt.",
                "Laden Sie den Akku vor einer längeren Lagerung auf etwa die Hälfte seiner "
                "Kapazität.",
                "Vor der Lagerung sollte {part.nom} gründlich gereinigt und vollständig "
                "getrocknet werden.",
                "Löschen Sie vor der Weitergabe alle gespeicherten persönlichen Daten und "
                "Zeitprogramme.",
                "Händler sind verpflichtet, ein Altgerät beim Kauf eines neuen Geräts kostenlos "
                "zurückzunehmen.",
                "Kontrollieren Sie {part.acc} nach einer längeren Lagerpause, bevor Sie das "
                "Gerät wieder einschalten.",
            ),
        ),
        Chapter(
            "Technische Daten",
            ("Abmessungen und Gewicht", "Umgebungsbedingungen", "Elektrische Kennwerte"),
            (
                f"Die zulässige Umgebungstemperatur liegt zwischen 5 und 35{NBSP}°C.",
                "Alle Maße und Gewichte gelten für die Grundausstattung ohne Zubehör.",
                f"Die Nennspannung beträgt 230{NBSP}Volt bei einer Frequenz von 50{NBSP}Hertz.",
                "Technische Änderungen im Zuge der Weiterentwicklung {device.gen} bleiben "
                "vorbehalten.",
                "Maße und Gewicht {part.gen} sind in der Tabelle gesondert aufgeführt.",
                "Am Aufstellort darf die relative Luftfeuchtigkeit 80 Prozent nicht übersteigen.",
                "Für {part.acc} gelten abweichende Grenzwerte, die gesondert ausgewiesen sind.",
                f"Im Betrieb liegt der Schalldruckpegel unter 45{NBSP}Dezibel.",
            ),
        ),
        Chapter(
            "Garantie und Kundendienst",
            ("Garantiebedingungen", "Kontakt zum Kundendienst", "Reparaturen"),
            (
                "Die Garantie gilt nur, wenn die Wartung nach Plan durchgeführt wurde.",
                "Die Garantiezeit beträgt {few} Jahre ab dem Kaufdatum auf dem Kassenbon.",
                "Schäden durch unsachgemäße Behandlung {part.gen} sind von der Garantie "
                "ausgeschlossen.",
                f"Den Kundendienst erreichen Sie werktags von 8 bis 18{NBSP}Uhr unter der "
                "Rufnummer auf der Rückseite dieser Anleitung.",
                "Halten Sie für Rückfragen bitte die Seriennummer und den Kaufbeleg bereit.",
                "Reparaturen außerhalb der Garantie berechnet {org} nach einem vorher erstellten "
                "Kostenvoranschlag.",
                "Schicken Sie das Gerät nur nach Absprache und gut verpackt an die "
                "Servicewerkstatt in {city}.",
                "Wird {part.nom} innerhalb der Garantiezeit ausgetauscht, verlängert sich die "
                "Garantie dafür nicht.",
            ),
        ),
        Chapter(
            "Ersatzteile und Zubehör",
            ("Ersatzteile bestellen", "Empfohlenes Zubehör"),
            (
                "Ersatzteile erhalten Sie über {org} oder direkt beim Hersteller.",
                "Verwenden Sie ausschließlich Originalersatzteile, damit die Sicherheit des "
                "Geräts erhalten bleibt.",
                "Geben Sie bei jeder Bestellung die Typbezeichnung und die Artikelnummer "
                "{part.gen} an.",
                "Zubehör anderer Hersteller kann die Funktion {device.gen} beeinträchtigen und "
                "ist nicht geprüft.",
                "Den Preis für {part.acc} nennt Ihnen der Fachhandel oder {team.nom}.",
                "Artikelnummern aller Ersatzteile stehen in der Explosionszeichnung im Anhang.",
                "Als Zubehör empfehlen wir eine Schutzhülle und einen zweiten Luftfilter.",
                "Bestellte Teile werden in der Regel innerhalb von {few} Werktagen geliefert.",
            ),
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
        "Sämtliche Hinweise dieses Abschnitts gelten für alle Ausführungen {device.gen}.",
        "Beachten Sie zusätzlich die Sicherheitshinweise am Anfang dieser Anleitung.",
        "Im Zweifel fragen Sie {team.acc}, bevor Sie weitermachen.",
        "Ziffern in den Abbildungen verweisen auf die Teileliste auf den Seiten {page_range}.",
        "{org} haftet als Hersteller nicht für Schäden, die durch Missachtung dieser Anleitung "
        "entstehen.",
        "{device.nom} wird laufend weiterentwickelt, daher können einzelne Details auch abweichen.",
        "Alle Angaben beziehen sich auf den Auslieferungszustand {device.gen}.",
        "Weitere Hinweise für den Umgang mit {part.dat} finden Sie im Anhang.",
        "Bei gewerblicher Nutzung gelten zusätzlich die Vorschriften des jeweiligen Betreibers.",
        "Ein Ausrufezeichen im Dreieck kennzeichnet Hinweise, die Sie unbedingt beachten müssen.",
        "Für {part.acc} gelten die gleichen Hinweise wie für das übrige Gerät.",
        "Sind Sie beim Umgang mit {part.dat} unsicher, lassen Sie die Arbeit von einer Fachkraft "
        "ausführen.",
        "Dieser Abschnitt gilt sinngemäß auch für ältere Baureihen {device.gen}.",
        "Bei Rückfragen nennen Sie bitte immer die Seriennummer {device.gen}.",
        "Abbildungen und Beschreibungen gelten für das Grundmodell ohne Sonderausstattung.",
        "Telefonisch erreichen Sie {team.acc} von {org} werktags bis {time}.",
        "Diese Anleitung entspricht dem technischen Stand vom {month} {year}.",
        "Hinweise, die nur für {part.acc} gelten, sind am Rand gekennzeichnet.",
        "Der Begriff Gerät meint in diesem Abschnitt immer {device.acc} mit allen Bauteilen.",
        "Lassen Sie sich die Funktionen {device.gen} beim Kauf vom Händler erklären.",
        "Für Schäden durch eigenmächtige Umbauten übernimmt {org} keine Haftung.",
        "Auf der letzten Seite dieser Anleitung finden Sie die Rufnummer des Kundendienstes.",
        "{person} aus der technischen Redaktion nimmt Hinweise auf Fehler in dieser Anleitung "
        "gern entgegen.",
        "Querverweise auf andere Kapitel sind im Text durch einen Pfeil gekennzeichnet.",
        "Was hier für {part.acc} beschrieben ist, gilt entsprechend auch für das Zubehör.",
        "Ein Video zu diesem Abschnitt bietet {org} auf der eigenen Internetseite an.",
        "Sämtliche Arbeiten am Gerät erfolgen auf eigene Verantwortung des Betreibers.",
        "Unbedingt zu beachten sind außerdem die örtlichen Vorschriften und Normen.",
        "{device.nom} erfüllt die einschlägigen Sicherheitsanforderungen und ist entsprechend "
        "gekennzeichnet.",
        "Eine Kurzfassung dieses Abschnitts finden Sie auch in der beiliegenden Kurzanleitung.",
        "Verwendete Maßeinheiten entsprechen dem internationalen Einheitensystem.",
        "Wer {device.acc} zum ersten Mal benutzt, sollte diesen Abschnitt besonders aufmerksam "
        "und vollständig lesen.",
        "{person} ist bei {org} für die Produktsicherheit {device.gen} verantwortlich.",
        "Ändert sich die Ausführung {part.gen}, wird diese Anleitung entsprechend ergänzt.",
        "Links und rechts beziehen sich stets auf die Vorderansicht des Geräts.",
        "Ergänzende Informationen bietet das Technische Handbuch, das {org} auf Anfrage "
        "verschickt.",
        "Jeder Arbeitsschritt ist so beschrieben, dass er auch ohne Vorkenntnisse gelingt.",
        "Bei Abweichungen zwischen Abbildung und Text gilt immer der Text.",
        "Auf Anfrage stellt {org} diese Anleitung auch in großer Schrift zur Verfügung.",
        "{part.nom} ist auf die übrigen Bauteile {device.gen} genau abgestimmt.",
        "Mit {part.dat} gehen Sie bitte ebenso sorgfältig um wie mit dem Gerät selbst.",
        "Das Inhaltsverzeichnis am Anfang listet alle Kapitel mit ihren Seitenzahlen auf.",
        "Dieses Gerät wurde in {city} entwickelt und gefertigt.",
        "Hinweise zur Sicherheit stehen in dieser Anleitung immer vor der jeweiligen Handlung.",
        "Fragen Sie {person}, wenn Ihnen in diesem Abschnitt etwas unklar ist.",
        "Seit {year} wird {device.nom} mit einer überarbeiteten Steuerung ausgeliefert.",
        "Ihre Erfahrungen mit {device.dat} interessieren uns, schreiben Sie {team.dat} gern.",
        "Alle Arbeitsschritte sind in der Reihenfolge nummeriert, in der Sie sie ausführen.",
        "Sicherheitsrelevante Bauteile wie {part.nom} werden ab Werk einzeln geprüft.",
        "Nicht jede Ausführung {device.gen} verfügt über {part.acc} in der hier gezeigten Form.",
        "Kursiv gesetzte Begriffe erscheinen genau so auch auf dem Display.",
        "Wir empfehlen, diese Anleitung zusammen mit dem Kaufbeleg aufzubewahren.",
        "Sollte {part.nom} anders aussehen als hier gezeigt, handelt es sich um eine neuere "
        "Ausführung.",
        "Zuständig für den sicheren Betrieb vor Ort ist immer der Betreiber des Geräts.",
        "Diese Anleitung gibt es auch in englischer Sprache, {team.nom} schickt sie Ihnen gern zu.",
        "Mögliche Gefahren durch {part.acc} sind im Text jeweils gesondert beschrieben.",
        "Die Bezeichnung {part.gen} auf dem Typenschild kann je nach Ausführung leicht abweichen.",
        "Für {part.acc} gibt es eine eigene Teilenummer, die Sie im Anhang finden.",
        "{part.nom} gehört zu den Bauteilen, für die der Hersteller besondere Hinweise gibt.",
        "Abbildungen {part.gen} sind in diesem Abschnitt vereinfacht dargestellt.",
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
            (
                "Dieses Dokument beschreibt, was {system.nom} aus fachlicher Sicht leisten muss.",
                "Es dient als gemeinsame Grundlage für Fachabteilung, Entwicklung und Betrieb.",
                "Mitgeltend sind das Datenschutzkonzept und das Betriebshandbuch in der jeweils "
                "aktuellen Fassung.",
                "Kapitel und Abschnitte folgen der Reihenfolge, in der die Anforderungen "
                "abgestimmt wurden.",
                "Adressaten dieses Dokuments sind vor allem {team.nom} und die beauftragten "
                "Dienstleister.",
                "Das Projekt {codename} ersetzt mit {system.dat} ein über Jahre gewachsenes "
                "Altsystem.",
                "Grundlage dieses Dokuments ist das Lastenheft von {org} vom {month} {year}.",
                "Wie {part.nom} im Einzelnen umgesetzt wird, beschreiben die folgenden Kapitel.",
            ),
        ),
        Chapter(
            "Ausgangssituation",
            ("Ist-Zustand", "Schwachstellen des bisherigen Verfahrens"),
            (
                "Bisher pflegt {team.nom} die Daten von Hand, was fehleranfällig ist.",
                "Heute werden die Daten in mehreren Tabellen gepflegt, die nicht miteinander "
                "verbunden sind.",
                "Für {part.acc} gibt es bislang keine technische Unterstützung.",
                "Doppelte Eingaben kosten {team.acc} nach eigener Schätzung rund {count} Stunden "
                "im Monat.",
                "Das bisherige Verfahren stößt bei steigenden Fallzahlen an seine Grenzen.",
                "Auswertungen sind nur mit großem Aufwand und oft erst nach Wochen möglich.",
                "Seit {year} hat sich die Zahl der Vorgänge mehr als verdoppelt.",
                "Der heutige Stand {part.gen} wurde in Gesprächen mit {team.dat} aufgenommen.",
            ),
        ),
        Chapter(
            "Zielsetzung",
            ("Soll-Zustand", "Abgrenzung", "Erfolgskriterien"),
            (
                "Ziel ist ein durchgängiges Verfahren ohne Medienbrüche vom Antrag bis zur "
                "Auswertung.",
                "Nicht Teil dieses Projekts ist die Ablösung der Buchhaltungssoftware.",
                "Als Erfolg gilt, wenn die Bearbeitungszeit je Vorgang um mindestens ein Drittel "
                "sinkt.",
                "Künftig soll {part.nom} ohne manuelle Nacharbeit und ohne Rückfragen auskommen.",
                "Mit {system.dat} sollen alle Beteiligten jederzeit denselben Stand der Daten "
                "sehen.",
                "Die Erfolgskriterien werden {date} gemeinsam mit {team.dat} überprüft.",
                "Ausdrücklich ausgeklammert bleibt die Anbindung weiterer Standorte außerhalb "
                "von {city}.",
                "Am Ende soll {part.nom} für alle Nutzerinnen und Nutzer ohne Schulung "
                "verständlich sein.",
            ),
        ),
        Chapter(
            "Begriffe und Abkürzungen",
            ("Fachbegriffe", "Abkürzungen"),
            (
                "Fachbegriffe werden bei ihrer ersten Verwendung im Text kurz erklärt.",
                "Abkürzungen stehen in alphabetischer Reihenfolge in der Tabelle und werden dort "
                "einmal erläutert.",
                "Ein Vorgang bezeichnet in diesem Dokument einen einzelnen Antrag mit allen "
                "Anlagen.",
                "Mit dem Wort Nutzer sind in diesem Dokument stets alle Geschlechter gemeint.",
                "Wenn dieses Dokument {part.acc} nennt, sind immer auch die zugehörigen "
                "Einstellungen gemeint.",
                "Begriffe aus der Fachsprache von {org} sind mit ihrer Bedeutung im Glossar "
                "aufgeführt.",
                "Englische Fachbegriffe werden nur verwendet, wo es keine gängige deutsche "
                "Entsprechung gibt.",
                "Der Projektname {codename} wird in diesem Dokument ohne Zusatz verwendet.",
                "Im Haus gibt es für {part.acc} mehrere Bezeichnungen, hier wird einheitlich nur "
                "eine verwendet.",
            ),
        ),
        Chapter(
            "Funktionale Anforderungen",
            (
                "Rollen und Berechtigungen",
                "Anmeldung und Abmeldung",
                "Suche und Filter",
                "Benachrichtigungen",
                "Import und Export",
            ),
            (
                "Diese Anforderung hat hohe Priorität und muss {date} umgesetzt sein.",
                "Für {part.acc} gelten dieselben Berechtigungen wie für die übrigen Funktionen.",
                "Jede Funktion steht nur den Rollen zur Verfügung, die sie fachlich benötigen.",
                "Vor dem Speichern prüft das System jede Eingabe auf Vollständigkeit.",
                "{part.nom} muss sich ohne Programmierkenntnisse konfigurieren lassen.",
                "Nutzerinnen und Nutzer werden per E-Mail benachrichtigt, sobald sich der Status "
                "eines Vorgangs ändert.",
                "Alle Listen lassen sich nach jeder Spalte sortieren und filtern.",
                "Exportierte Daten müssen sich ohne Nacharbeit in einer Tabellenkalkulation "
                "öffnen lassen.",
                "Nach {count} fehlgeschlagenen Anmeldeversuchen wird das Konto vorübergehend "
                "gesperrt.",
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
            (
                "Das System muss mindestens {count} gleichzeitige Sitzungen ohne "
                "Leistungseinbußen verarbeiten.",
                "Die Antwortzeit für eine einfache Suche darf zwei Sekunden nicht überschreiten.",
                "Die Verfügbarkeit soll im Jahresmittel bei mindestens 99,5 Prozent liegen.",
                "Bei doppelter Last darf sich die Antwortzeit {part.gen} höchstens verdoppeln.",
                "Alle Bildschirme müssen auch mit der Tastatur allein vollständig bedienbar sein.",
                "Ein jährliches Wachstum von {pct} Prozent muss ohne Umbau der Architektur "
                "möglich sein.",
                "Geplante Wartungsfenster außerhalb der Geschäftszeiten zählen nicht als "
                "Ausfallzeit.",
                "Leistung und Barrierefreiheit {part.gen} werden mit denselben Maßstäben "
                "gemessen wie das Gesamtsystem.",
                "Kontraste und Schriftgrößen richten sich nach den gängigen Regeln für "
                "barrierefreie Webseiten.",
            ),
        ),
        Chapter(
            "Systemarchitektur",
            ("Komponenten", "Verteilung auf die Server", "Eingesetzte Technologien"),
            (
                "Das System besteht aus einer Weboberfläche, einem Anwendungsserver und einer "
                "Datenbank.",
                "{part.nom} wird als eigenständige Komponente mit klar definierter Schnittstelle "
                "umgesetzt.",
                "Datenbank und Anwendung laufen auf getrennten Servern im selben Rechenzentrum.",
                "Eingesetzt werden ausschließlich quelloffene Komponenten mit verbreiteter Lizenz.",
                "Jede Komponente lässt sich unabhängig von den anderen aktualisieren und neu "
                "starten.",
                "Bei Bedarf lässt sich {part.nom} später auf weitere Server verteilen, ohne die "
                "Architektur zu ändern.",
                "Zwischen den Komponenten werden Nachrichten ausschließlich über verschlüsselte "
                "Verbindungen ausgetauscht.",
                "Welche Technologien eingesetzt werden, hat {team.nom} mit dem Betrieb abgestimmt.",
            ),
        ),
        Chapter(
            "Datenmodell",
            ("Entitäten und Beziehungen", "Stammdaten", "Datenqualität"),
            (
                "Jeder Datensatz erhält eine eindeutige Kennung, die sich nach dem Anlegen nicht "
                "mehr ändert.",
                "Stammdaten wie Adressen und Kostenstellen werden nur an einer Stelle gepflegt.",
                "Ein Kunde kann beliebig viele Vorgänge haben, ein Vorgang gehört aber immer zu "
                "genau einem Kunden.",
                "Pflichtfelder sind im Datenmodell gekennzeichnet und werden bei der Eingabe "
                "geprüft.",
                "{part.nom} greift lesend auf dieselben Stammdaten zu wie die übrigen Funktionen.",
                "Dubletten werden beim Import erkannt und zur Prüfung vorgelegt.",
                "Für jedes Feld legt das Datenmodell Typ, Länge und zulässige Werte fest.",
                "Welche Daten {part.nom} speichert, ist im Anhang tabellarisch aufgeführt.",
            ),
        ),
        Chapter(
            "Schnittstellen",
            ("Externe Schnittstellen", "Interne Schnittstellen", "Datenformate"),
            (
                "{part.nom} wird über eine verschlüsselte Verbindung angebunden.",
                "Die Schnittstelle liefert die Daten im Format JSON und in der Zeichenkodierung "
                "UTF-8.",
                "Jede Schnittstelle wird mit Beispielaufrufen und erwarteten Antworten "
                "dokumentiert.",
                "Externe Partner greifen nur lesend und nur über eine eigene Schnittstelle zu.",
                "Datumsangaben werden in allen Schnittstellen einheitlich im internationalen "
                "Format übertragen.",
                "Fehler bei der Übertragung werden protokolliert und dem Absender mit einem "
                "eindeutigen Code gemeldet.",
                "Änderungen an einer Schnittstelle werden mindestens {few} Wochen vorher bei "
                "{org} angekündigt.",
                "Eine eigene Version der Schnittstelle ist für {part.acc} vorgesehen.",
            ),
        ),
        Chapter(
            "Benutzeroberfläche",
            ("Navigation", "Formulare und Eingabeprüfung", "Darstellung auf Mobilgeräten"),
            (
                "Fehlermeldungen müssen für die Nutzerinnen und Nutzer verständlich formuliert "
                "sein.",
                "Auf jeder Seite steht die Hauptnavigation an derselben Stelle und ist gleich "
                "aufgebaut.",
                "Eingabefehler werden direkt am betroffenen Feld angezeigt und nicht erst beim "
                "Absenden.",
                "Auf Mobilgeräten passt sich {part.nom} an die Bildschirmbreite an.",
                "Jede Seite zeigt oben, wo sich die Nutzerin oder der Nutzer gerade befindet.",
                "Pflichtfelder werden einheitlich gekennzeichnet und in der Reihenfolge der "
                "Bearbeitung angeordnet.",
                "Gestaltung und Farben {part.gen} folgen dem Erscheinungsbild von {org}.",
                "Alle Texte der Oberfläche stehen in deutscher und englischer Sprache zur "
                "Verfügung.",
            ),
        ),
        Chapter(
            "Sicherheit und Datenschutz",
            ("Verschlüsselung", "Protokollierung", "Löschfristen"),
            (
                "Alle Änderungen werden mit Zeitstempel und Benutzername protokolliert.",
                "Personenbezogene Daten werden nach Ablauf der Löschfrist automatisch entfernt.",
                "Passwörter werden ausschließlich als Prüfsumme und niemals im Klartext "
                "gespeichert.",
                "Zugriffe auf {part.acc} werden lückenlos protokolliert und {few} Monate lang "
                "aufbewahrt.",
                "Daten werden sowohl bei der Übertragung als auch auf den Servern verschlüsselt.",
                "Löschfristen richten sich nach den Vorgaben des Datenschutzkonzepts von {org}.",
                "Protokolle enthalten keine Inhalte, sondern nur die Art des Zugriffs und den "
                "Zeitpunkt.",
                "{person} aus dem Datenschutzteam prüft {part.acc} vor der Freigabe.",
            ),
        ),
        Chapter(
            "Betrieb und Wartung",
            ("Datensicherung", "Überwachung des Betriebs", "Fehlerbehandlung"),
            (
                "Der Betrieb erfolgt im Rechenzentrum von {org} in {city}.",
                "Eine vollständige Datensicherung läuft jede Nacht und wird {few} Wochen lang "
                "aufbewahrt.",
                "Mindestens einmal im Quartal wird die Wiederherstellung aus der Sicherung "
                "geprobt.",
                "Fällt {part.nom} aus, erhält die Rufbereitschaft automatisch eine Nachricht.",
                "Speicherplatz, Auslastung und Antwortzeiten werden rund um die Uhr überwacht.",
                "Fehler im Betrieb werden im Ticketsystem erfasst und nach Dringlichkeit "
                "bearbeitet.",
                "Updates spielt {team.nom} nur in den angekündigten Wartungsfenstern ein.",
                "Das Betriebshandbuch enthält eine eigene Anleitung für {part.acc}.",
            ),
        ),
        Chapter(
            "Test und Abnahme",
            ("Testumgebung", "Testfälle", "Abnahmekriterien"),
            (
                "Die Abnahme erfolgt durch {team.acc} nach einem erfolgreichen Testlauf.",
                "Für {part.acc} ist eine eigene Testumgebung vorgesehen.",
                "{person} verantwortet die fachliche Abnahme, {person2} die technische.",
                "In Aufbau und Konfiguration entspricht die Testumgebung der späteren Produktion.",
                "Jeder Testfall beschreibt die Vorbedingung, die Eingabe und das erwartete "
                "Ergebnis.",
                "Fehler der höchsten Klasse verhindern die Abnahme, bis sie behoben sind.",
                "Testdaten werden aus anonymisierten Echtdaten erzeugt und nach dem Test gelöscht.",
                "Die Abnahme {part.gen} erfolgt getrennt vom übrigen System und wird eigens "
                "protokolliert.",
            ),
        ),
        Chapter(
            "Projektorganisation",
            ("Meilensteine", "Rollen im Projekt", "Risiken und Gegenmaßnahmen"),
            (
                "Die Umsetzung erfolgt in {few} Stufen, die jeweils einzeln abgenommen werden.",
                "Projektleiterin oder Projektleiter ist {person}, die Vertretung übernimmt "
                "{person2}.",
                "Der erste Meilenstein ist für {quarter} geplant.",
                "Als größtes Risiko gilt die knappe Verfügbarkeit der Fachleute bei {org}.",
                "Über Änderungen am Zeitplan entscheidet der Lenkungsausschuss in seiner "
                "monatlichen Sitzung.",
                "Für jedes Risiko ist eine Gegenmaßnahme und eine verantwortliche Person benannt.",
                "Der Termin für {part.acc} hängt davon ab, wann die Schnittstellen bereitstehen.",
                "{team.nom} trifft sich alle zwei Wochen mit der Projektleitung zur Abstimmung.",
                "Verzögert sich {part.nom}, verschiebt sich der Meilenstein entsprechend.",
            ),
        ),
        Chapter(
            "Offene Punkte",
            ("Noch zu klären", "Entscheidungsbedarf"),
            (
                "Offen ist noch, ob {part.nom} schon in der ersten Ausbaustufe enthalten sein "
                "soll.",
                "In der wöchentlichen Runde mit {team.dat} werden die offenen Punkte besprochen.",
                "Über die Anbindung weiterer Standorte muss die Geschäftsführung noch entscheiden.",
                "Ungeklärt ist bisher, wer die Kosten für {part.acc} trägt.",
                "Zu jedem offenen Punkt soll {date} eine Entscheidung vorliegen.",
                "Jeder offene Punkt hat eine verantwortliche Person und eine Frist.",
                "Noch nicht entschieden ist, ob die Daten aus dem Altsystem vollständig "
                "übernommen werden.",
                "Sobald ein Punkt geklärt ist, wird er in das passende Kapitel übernommen.",
            ),
        ),
        Chapter(
            "Anhang",
            ("Änderungshistorie", f"Anlage A {EN_DASH} Beispieldaten"),
            (
                "Die Änderungshistorie führt jede Fassung mit Datum, Autor und kurzer "
                "Beschreibung auf.",
                "Alle Beispieldaten im Anhang sind frei erfunden und enthalten keine echten "
                "Personen.",
                "Beispieldatensätze für {part.acc} stehen in einer eigenen Tabelle.",
                "Version {count} dieses Dokuments wurde {date} von {person} freigegeben.",
                "Ältere Fassungen dieses Dokuments sind im Projektlaufwerk archiviert.",
                "Anlagen sind Bestandteil dieses Dokuments und gelten mit ihm gemeinsam.",
                "In der Änderungshistorie ist vermerkt, wann {part.nom} zuletzt geändert wurde.",
                "Die Beispieldaten zeigen typische Fälle, aber auch bewusst fehlerhafte Eingaben.",
            ),
        ),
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
        "Jede Anforderung erhält eine eindeutige Nummer, auf die sich die Testfälle beziehen.",
        "Sämtliche Anforderungen dieses Abschnitts gelten für alle Ausbaustufen {system.gen}.",
        "Muss-Anforderungen sind verbindlich, Soll-Anforderungen werden nach Aufwand umgesetzt.",
        "Rückfragen zu diesem Abschnitt beantwortet {person} aus der Fachabteilung.",
        "Änderungen an diesem Abschnitt bedürfen der Zustimmung durch {team.acc}.",
        "Genannte Werte für {part.acc} sind Mindestanforderungen und dürfen übertroffen werden.",
        "Weitere Einzelheiten {part.gen} stehen im Anhang und in den Testfällen.",
        "{system.nom} wird von {org} betrieben und fachlich durch {team.acc} betreut.",
        "Diese Festlegung wurde {date} mit allen Beteiligten abgestimmt.",
        "Was in diesem Dokument nicht beschrieben ist, gehört nicht zum Lieferumfang.",
        "Abweichungen von dieser Anforderung sind schriftlich zu begründen.",
        "Formulierungen wie muss, soll und kann sind im Sinne der Einleitung zu verstehen.",
        "Für {part.acc} gelten zusätzlich die allgemeinen Vorgaben von {org}.",
        "Rechts neben jeder Anforderung ist in einer eigenen Spalte ihre Priorität angegeben.",
        "Gegenüber der Vorversion wurde dieser Abschnitt vollständig überarbeitet.",
        "{person} ist Ansprechperson für alle fachlichen Fragen rund um {system.acc}.",
        "Alle Angaben beziehen sich auf den Stand vom {month} {year}.",
        "Wo nichts anderes angegeben ist, gelten die Anforderungen für alle Rollen gleichermaßen.",
        "Die Umsetzung {part.gen} darf die übrigen Funktionen nicht beeinträchtigen.",
        "Jede Änderung an diesem Dokument wird in der Änderungshistorie im Anhang vermerkt.",
        "Hier genannte Mengen beruhen auf den Zahlen von {org} aus dem Jahr {year}.",
        "Die Fachabteilung bestätigt jede Anforderung vor Beginn der Umsetzung schriftlich.",
        "Beispiele sind nicht Teil der Anforderung, sondern erläutern sie nur.",
        "Die technische Umsetzung dieses Abschnitts übernimmt {team.nom} in enger Abstimmung mit "
        "der Fachabteilung.",
        "{system.nom} soll mindestens bis {year} ohne grundlegenden Umbau betrieben werden.",
        "Diese Anforderung gilt unabhängig davon, über welches Endgerät zugegriffen wird.",
        "Auf die einzelnen Anforderungen verweisen die Testfälle mit ihrer Nummer.",
        "Kosten für {part.acc} sind im Projektbudget von rund {money} bereits enthalten.",
        "Wenn Anforderungen einander widersprechen, gilt die Festlegung mit der höheren Priorität.",
        "Grundsätzlich gelten die Richtlinien von {org} für den Einsatz von Software.",
        "Nicht alle Funktionen {part.gen} werden in der ersten Ausbaustufe umgesetzt.",
        "Den Stand der Umsetzung {part.gen} berichtet {person} in jeder Projektsitzung.",
        "Diese Anforderungen gelten sinngemäß auch für {part.acc}.",
        "Bei Widersprüchen zwischen Text und Abbildung gilt der Text.",
        "Wichtige Begriffe sind im Kapitel Begriffe und Abkürzungen erläutert.",
        "Abbildungen {part.gen} sind Entwürfe und können vom späteren Ergebnis abweichen.",
        "Freigegeben wurde diese Fassung von {person} im Namen von {org}.",
        "Mit {system.dat} arbeiten künftig rund {count} Beschäftigte an {few} Standorten.",
        "Jede Anforderung muss sich durch mindestens einen Testfall überprüfen lassen.",
        "Für Fragen zum Projekt {codename} steht {team.nom} zur Verfügung.",
        "Über die Priorität sagt die Reihenfolge der Anforderungen nichts aus.",
        "Annahmen, auf denen diese Anforderung beruht, sind im Anhang aufgeführt.",
        "Ob {part.nom} betroffen ist, klärt {team.nom} vor jeder Änderung.",
        "Dieses Kapitel wurde gemeinsam mit {team.dat} und externen Fachleuten erarbeitet.",
        "Wer {part.acc} ändern möchte, stellt dafür einen Änderungsantrag bei der Projektleitung.",
        "Alle Mengenangaben sind Schätzungen und werden nach dem ersten Betriebsjahr überprüft.",
        "Gesetzliche Vorgaben haben immer Vorrang vor den Anforderungen dieses Dokuments.",
        "{part.nom} ist Teil des Lieferumfangs und wird mit dem Gesamtsystem abgenommen.",
        "Diese Spezifikation ersetzt alle früheren Entwürfe zum Projekt {codename}.",
        "Hinweise auf Lücken in den Anforderungen nimmt {person} jederzeit entgegen.",
        "Mit der Unterschrift unter dieses Dokument bestätigt {org} die beschriebenen "
        "Anforderungen.",
        "Fachlich verantwortlich für {part.acc} ist {team.nom}.",
        "Querverweise im Text beziehen sich immer auf die aktuelle Fassung der genannten Kapitel.",
        "Zahlen in diesem Abschnitt stammen aus einer Erhebung {date}.",
        "Sowohl {part.nom} als auch die übrigen Funktionen nutzen dieselbe Anmeldung.",
        "Nachträgliche Wünsche werden gesammelt und erst in einer späteren Ausbaustufe "
        "berücksichtigt.",
        "Technische Details der Umsetzung legt {team.nom} in einem eigenen Feinkonzept fest.",
        "Das Ziel jeder Anforderung ist ein messbarer Nutzen für die Fachabteilung.",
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
        Chapter(
            "Allgemeine Bestimmungen",
            ("Zweck dieser Ordnung", "Begriffsbestimmungen"),
            (
                "Diese Ordnung soll ein rücksichtsvolles Miteinander aller Bewohnerinnen und "
                "Bewohner sichern.",
                "Als Bewohnerin oder Bewohner im Sinne dieser Ordnung gilt, wer hier gemeldet ist.",
                "Gemeinschaftsflächen sind alle Räume und Flächen, die nicht zu einer Wohnung "
                "gehören.",
                "Unter {part.dat} versteht diese Ordnung auch die zugehörigen Nebenräume.",
                "Ziel der Regeln ist der Schutz der Gebäude, der Einrichtung und aller Menschen, "
                "die sich hier aufhalten.",
                "Mit Hausverwaltung ist in dieser Ordnung stets {org} gemeint.",
                "Wo diese Ordnung von Nutzenden spricht, sind auch Gäste und Beschäftigte gemeint.",
                "Für {part.acc} gelten neben dieser Ordnung die Regeln, die vor Ort aushängen.",
            ),
        ),
        Chapter(
            "Geltungsbereich",
            ("Räumlicher Geltungsbereich", "Für wen diese Ordnung gilt"),
            (
                "Gäste sind willkommen, solange sie sich an diese Ordnung halten.",
                "Diese Ordnung gilt für alle Gebäude, Höfe und Zufahrten auf dem Grundstück.",
                "Sie gilt auch für Handwerker, Lieferdienste und alle, die sich {venue.loc} "
                "aufhalten.",
                "{part.nom} gehört ebenfalls zum Geltungsbereich dieser Ordnung.",
                "Gewerbemieter im Erdgeschoss haben ergänzende Regeln, die im Mietvertrag stehen.",
                "Ein Lageplan auf den Seiten {page_range} zeigt, welche Flächen zum "
                "Geltungsbereich gehören.",
                "Wer {part.acc} nur gelegentlich nutzt, ist ebenso an diese Ordnung gebunden.",
                "Eltern sind dafür verantwortlich, dass auch ihre Kinder diese Ordnung einhalten.",
            ),
        ),
        Chapter(
            "Nutzungszeiten",
            (
                "Öffnungszeiten an Werktagen",
                "Öffnungszeiten an Sonn- und Feiertagen",
                "Sonderöffnungen",
            ),
            (
                "{part.nom} darf nur zu den ausgehängten Zeiten genutzt werden.",
                "Ein Aushang mit den aktuellen Zeiten hängt neben dem Eingang.",
                f"An Werktagen ist {{part.nom}} von 7 bis 21{NBSP}Uhr zugänglich.",
                "An Sonn- und Feiertagen bleiben die Gemeinschaftsräume geschlossen.",
                "Sonderöffnungen beantragen Sie mindestens {few} Tage vorher bei {person}.",
                "Außerhalb der Nutzungszeiten ist der Zutritt nur mit Genehmigung von {person} "
                "erlaubt.",
                "In den Ferien können sich die Nutzungszeiten ändern, was rechtzeitig bekannt "
                "gegeben wird.",
                f"Spätestens um 22{NBSP}Uhr müssen alle Nutzenden die Räume verlassen haben.",
            ),
        ),
        Chapter(
            "Zutritt und Schlüssel",
            ("Ausgabe von Schlüsseln", "Verlust von Schlüsseln", "Zutritt für Gäste"),
            (
                "Die Schlüssel werden nur gegen Unterschrift ausgegeben.",
                "Der Schlüssel für {part.acc} liegt bei {person} und wird nur gegen Unterschrift "
                "ausgegeben.",
                "Ein verlorener Schlüssel ist unverzüglich {team.dat} zu melden.",
                "Die Kosten für einen Ersatzschlüssel oder ein neues Schloss trägt, wer den "
                "Schlüssel verloren hat.",
                "Schlüssel dürfen nicht nachgemacht oder an Dritte weitergegeben werden.",
                "Gäste erhalten Zutritt nur in Begleitung einer Bewohnerin oder eines Bewohners.",
                f"Ab 20{NBSP}Uhr ist die Haustür verschlossen zu halten.",
                "Zugangskarten für {part.acc} werden nur auf Antrag freigeschaltet.",
            ),
        ),
        Chapter(
            "Ruhezeiten",
            ("Mittagsruhe", "Nachtruhe", "Lärm durch Handwerksarbeiten"),
            (
                f"In der Zeit von 22 bis 6{NBSP}Uhr ist die Nachtruhe einzuhalten.",
                f"Werktags gilt von 13 bis 15{NBSP}Uhr die Mittagsruhe.",
                "Lärmende Arbeiten mit Bohrmaschine oder Hammer sind nur werktags erlaubt.",
                "Während der Ruhezeiten gilt auch für {part.acc} Zimmerlautstärke.",
                "Musik und Fernseher sind so leise zu stellen, dass Nachbarn nicht gestört werden.",
                "Sonn- und Feiertage gelten ganztägig als Ruhezeit.",
                "Größere Renovierungen kündigen Sie bitte {few} Tage vorher per Aushang an.",
                "{part.nom} darf während der Nachtruhe nicht genutzt werden.",
            ),
        ),
        Chapter(
            "Sauberkeit und Ordnung",
            (
                "Treppenhaus und Flure",
                "Keller und Dachboden",
                "Fahrräder und Kinderwagen",
                "Haustiere",
            ),
            (
                "Das Abstellen von Fahrrädern im Treppenhaus ist nicht gestattet.",
                "Wer {part.acc} nutzt, hinterlässt alles sauber und aufgeräumt.",
                "Die Reinigung {part.gen} übernehmen die Nutzerinnen und Nutzer im wöchentlichen "
                "Wechsel.",
                "Kinderwagen und Rollatoren dürfen nur im Flur des Erdgeschosses abgestellt "
                "werden.",
                "Hunde sind im Treppenhaus an der Leine zu führen.",
                "Im Keller und auf dem Dachboden dürfen keine brennbaren Stoffe gelagert werden.",
                "Verschmutzungen durch Haustiere beseitigt die Halterin oder der Halter sofort.",
                "Den Reinigungsplan für Treppenhaus und Flure hängt {person} jeden Monat im "
                "Erdgeschoss aus.",
            ),
        ),
        Chapter(
            "Abfall und Recycling",
            ("Mülltrennung", "Sperrmüll", "Sondermüll"),
            (
                "Der Müll wird getrennt nach Papier, Glas, Verpackungen und Restmüll entsorgt.",
                "Sperrmüll darf nur am Abholtag und nicht früher als am Vorabend herausgestellt "
                "werden.",
                "Farben, Batterien und Chemikalien gehören zum Sondermüll und nicht in die Tonne.",
                "Kartons sind vor dem Einwerfen flach zu falten.",
                "Abfälle, die bei der Nutzung {part.gen} entstehen, nehmen die Nutzenden wieder "
                "mit.",
                "Termine der Müllabfuhr stehen im Abfallkalender, der am schwarzen Brett hängt.",
                f"Glas wird nur werktags zwischen 8 und 20{NBSP}Uhr in die Container geworfen.",
                "Bei wiederholt falscher Trennung tragen die Verursacher die Kosten für die "
                "Nachsortierung.",
                "Eigene Behälter für Papier und Restmüll stehen auch für {part.acc} bereit.",
            ),
        ),
        Chapter(
            "Gemeinschaftsflächen",
            ("Nutzung des Gartens", "Grillen", "Spielen im Hof"),
            (
                "Grillen ist nur auf den dafür vorgesehenen Flächen erlaubt.",
                "Der Garten steht allen Bewohnerinnen und Bewohnern gleichermaßen zur Verfügung.",
                "Kinder dürfen im Hof spielen, solange sie die Ruhezeiten beachten.",
                "Gartenmöbel sind nach der Nutzung wieder an ihren Platz zu stellen.",
                "{part.nom} ist pfleglich zu behandeln und nach der Nutzung sauber zu "
                "hinterlassen.",
                "Das Bepflanzen der Beete stimmen Sie bitte vorher mit {person} ab.",
                "Ballspiele sind im Hof nur mit weichen Bällen und nur außerhalb der Ruhezeiten "
                "erlaubt.",
                "Den Grillplatz reserviert man vorher über die Liste am schwarzen Brett.",
                "Liegestühle und Sonnenschirme dürfen nicht über Nacht im Garten bleiben.",
            ),
        ),
        Chapter(
            "Sicherheit und Brandschutz",
            (
                "Rauchverbot",
                "Fluchtwege",
                "Feuerlöscher und Rauchmelder",
                "Verhalten im Brandfall",
            ),
            (
                "Fluchtwege und Treppenhäuser sind jederzeit frei zu halten.",
                "In allen gemeinsam genutzten Räumen gilt ein Rauchverbot, auch für E-Zigaretten.",
                "Im Brandfall verlassen Sie das Gebäude über das Treppenhaus und nicht mit dem "
                "Aufzug.",
                "Feuerlöscher hängen in jedem Stockwerk und werden alle zwei Jahre geprüft.",
                "Rauchmelder in den Wohnungen dürfen weder abgeklebt noch abgeschaltet werden.",
                "Brennbare Gegenstände dürfen auch in der Nähe {part.gen} nicht gelagert werden.",
                "Bei Brandgeruch ist sofort die Feuerwehr unter der Nummer 112 zu rufen.",
                "Der Sammelplatz für den Brandfall befindet sich vor dem Haupteingang.",
                "{person} prüft einmal im Jahr, ob die Feuerlöscher {part.gen} einsatzbereit sind.",
            ),
        ),
        Chapter(
            "Veranstaltungen",
            ("Anmeldung von Veranstaltungen", "Musik und Lautstärke", "Aufräumen danach"),
            (
                "Veranstaltungen sind spätestens {few} Wochen vorher schriftlich anzumelden.",
                "Während einer Veranstaltung muss {part.nom} für alle anderen zugänglich bleiben.",
                f"Musik ist ab 22{NBSP}Uhr nur noch in Zimmerlautstärke erlaubt.",
                f"Nach der Feier ist der Raum bis zum nächsten Morgen um 10{NBSP}Uhr aufzuräumen.",
                "Die Veranstalterin oder der Veranstalter haftet für alle Schäden während der "
                "Feier.",
                "Über größere Feiern sind die Nachbarn rechtzeitig per Aushang zu informieren.",
                "Bei Veranstaltungen mit mehr als {crowd} Gästen ist ein Ordnungsdienst nötig.",
                "Nach der Veranstaltung prüft {person} gemeinsam mit den Veranstaltern {part.acc}.",
            ),
        ),
        Chapter(
            "Haftung",
            ("Schäden melden", "Versicherung"),
            (
                "Schäden sind unverzüglich bei {person} oder beim Hausmeister zu melden.",
                "Für Schäden durch unsachgemäße Nutzung haften die Verursacher.",
                "Die Hausverwaltung haftet nicht für Gegenstände, die in Gemeinschaftsräumen "
                "abgestellt werden.",
                "Eine private Haftpflichtversicherung wird allen Bewohnerinnen und Bewohnern "
                "dringend empfohlen.",
                "Wer {part.acc} beschädigt, muss dies sofort melden, auch wenn der Schaden klein "
                "erscheint.",
                "Bei Fahrzeugen in der Tiefgarage haftet die jeweilige Halterin oder der "
                "jeweilige Halter.",
                "Schäden {part.gen} deckt die Gebäudeversicherung nur ab, wenn sie gemeldet "
                "wurden.",
                "Mehrere Verursacher haften für einen gemeinsamen Schaden zu gleichen Teilen.",
            ),
        ),
        Chapter(
            "Verstöße und Folgen",
            ("Abmahnung", "Hausverbot"),
            (
                "Bei wiederholten Verstößen kann ein Hausverbot ausgesprochen werden.",
                "Vor einer Abmahnung erhält die betroffene Person die Gelegenheit zur "
                "Stellungnahme.",
                "Ein Hausverbot gilt zunächst für {few} Monate und kann verlängert werden.",
                "Wer {part.acc} trotz Verbot weiter nutzt, verliert das Recht zur Nutzung für "
                "einen Monat.",
                "Verstöße werden schriftlich festgehalten und {team.dat} gemeldet.",
                "Über ein Hausverbot entscheidet {team.nom} nach Anhörung aller Beteiligten.",
                "Kosten, die durch einen Verstoß entstehen, werden den Verantwortlichen in "
                "Rechnung gestellt.",
                "Bei schweren Verstößen kann die Nutzung {part.gen} sofort untersagt werden.",
            ),
        ),
        Chapter(
            "Schlussbestimmungen",
            (
                "Änderungen dieser Ordnung",
                "Pflichten der Bewohnerinnen und Bewohner",
                "Salvatorische Klausel",
            ),
            (
                "Änderungen dieser Ordnung beschließt {team.nom} mit einfacher Mehrheit.",
                "Ist eine Bestimmung unwirksam, bleiben die übrigen Bestimmungen davon unberührt.",
                "Alle Bewohnerinnen und Bewohner sind verpflichtet, diese Ordnung zu kennen und "
                "einzuhalten.",
                "Änderungen werden mindestens {few} Wochen vor ihrem Inkrafttreten bekannt "
                "gegeben.",
                "Vorschläge für Änderungen nimmt {person} jederzeit schriftlich oder mündlich "
                "entgegen.",
                "Mündliche Nebenabreden zu dieser Ordnung sind nur gültig, wenn sie schriftlich "
                "bestätigt werden.",
                "Auch bei längerer Abwesenheit bleibt die Pflicht zur Reinigung {part.gen} "
                "bestehen.",
                "Regelungen für {part.acc} können in einer gesonderten Anlage ergänzt werden.",
            ),
        ),
        Chapter(
            "Inkrafttreten",
            ("Bekanntmachung", "Frühere Fassungen"),
            (
                "Diese Ordnung tritt {date} in Kraft und ersetzt alle früheren Fassungen.",
                "Bekannt gemacht wird die Ordnung durch Aushang im Eingangsbereich.",
                "Frühere Fassungen können bei {person} eingesehen werden.",
                "Jeder Haushalt erhält zusätzlich ein gedrucktes Exemplar dieser Ordnung.",
                "Die bisherige Fassung vom {month} {year} verliert mit dem Inkrafttreten ihre "
                "Gültigkeit.",
                "Beschlossen hat diese Ordnung {team.nom} in der Versammlung {date}.",
                "Für {part.acc} gilt die neue Fassung erst nach einer Übergangszeit von {few} "
                "Monaten.",
                "Mit dem Inkrafttreten dieser Fassung ist auch die Nutzung {part.gen} neu "
                "geregelt.",
            ),
        ),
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
        "Ausnahmen von dieser Regel genehmigt {team.nom} im Einzelfall.",
        "Alle Nutzerinnen und Nutzer sind an die Regeln dieses Abschnitts gleichermaßen gebunden.",
        "Fragen zu dieser Ordnung beantwortet {person} von der Hausverwaltung.",
        "Bei Unklarheiten entscheidet {team.nom} nach billigem Ermessen.",
        "Was für {part.acc} gilt, gilt sinngemäß auch für alle übrigen Gemeinschaftsräume.",
        "{org} ist als Hausverwaltung unter der Rufnummer im Aushang erreichbar.",
        "Diese Ordnung ist Bestandteil jedes Mietvertrags und gilt ohne gesonderte Vereinbarung.",
        "Hinweise und Beschwerden nimmt {team.nom} schriftlich oder per E-Mail entgegen.",
        "Gegenseitige Rücksicht ist die Grundlage aller Regeln in dieser Ordnung.",
        "Ob diese Regeln eingehalten werden, kontrolliert {person} in regelmäßigen Abständen.",
        "Für {part.acc} kann {team.nom} ergänzende Regeln erlassen und aushängen.",
        "Konsequenzen drohen allen, die gegen diese Ordnung verstoßen.",
        "Im Zweifel gilt die Fassung, die zuletzt {date} ausgehängt wurde.",
        "Untermieterinnen und Untermieter haben dieselben Pflichten wie alle anderen.",
        "Gesetzliche Vorschriften gehen dieser Ordnung in jedem Fall vor.",
        "{person} vertritt die Hausverwaltung während der Urlaubszeit.",
        "Für Rückfragen steht {team.nom} montags und donnerstags zur Verfügung.",
        "Diese Regeln wurden {date} von der Eigentümerversammlung beschlossen.",
        "Die Bestimmungen gelten entsprechend für {part.acc} und die angrenzenden Flächen.",
        "Schilder und Aushänge vor Ort ergänzen diese Ordnung.",
        "Soweit diese Ordnung nichts anderes bestimmt, gelten die Regelungen des Mietvertrags.",
        "Hinweise der Hausmeisterin oder des Hausmeisters sind zu befolgen.",
        "Alle Aushänge, die {part.acc} betreffen, hängen am schwarzen Brett im Eingangsbereich.",
        "Die Hausverwaltung kann die Nutzung {part.gen} aus wichtigem Grund vorübergehend "
        "einschränken.",
        "Abweichende Regelungen für einzelne Häuser stehen im Anhang auf den Seiten {page_range}.",
        "Für {venue.acc} gilt diese Ordnung in vollem Umfang.",
        "Jede Bewohnerin und jeder Bewohner erhält bei Einzug von {person} eine Kopie dieser "
        "Ordnung.",
        "Die Regeln für {part.acc} hat {team.nom} gemeinsam mit den Nutzenden erarbeitet.",
        "Wer neu einzieht, wird von {person} mit diesen Regeln vertraut gemacht.",
        "Verstöße gegen einzelne Regeln können {org} als Vermieter gemeldet werden.",
        "Unabhängig von dieser Ordnung gilt das Hausrecht von {org}.",
        "Diese Bestimmung dient dem Schutz aller, die {venue.acc} nutzen.",
        "Kleinere Ausnahmen kann {person} auch kurzfristig und mündlich erlauben.",
        "Neue Regeln für {part.acc} werden erst nach einer Probephase von {few} Monaten "
        "verbindlich.",
        f"Der Hausmeister ist werktags zwischen 8 und 12{NBSP}Uhr im Büro neben {{part.dat}} "
        "erreichbar.",
        "Mängel {part.gen} melden Sie bitte möglichst schnell, damit sie behoben werden können.",
        "Ein Exemplar dieser Ordnung hängt außerdem {venue.loc} aus.",
        "Alle Regeln dieser Ordnung gelten auch für Kinder und Jugendliche.",
        "Über die Einhaltung wacht {team.nom}, unterstützt durch den Hausmeister.",
        "Rechte und Pflichten aus dem Mietvertrag bleiben von dieser Ordnung unberührt.",
        "Ein Briefkasten für Rückmeldungen zu dieser Ordnung hängt im Eingangsbereich.",
        "Sprechstunden hält {person} von der Hausverwaltung jeden ersten Dienstag im Monat ab.",
        "Alles, was hier nicht ausdrücklich erlaubt ist, bedarf der Zustimmung der Hausverwaltung.",
        "Die Verantwortung für {part.acc} liegt bei der Hausverwaltung, die Pflege bei den "
        "Nutzenden.",
        "Sonderregeln für {part.acc} sind auf einem eigenen Aushang vor Ort zusammengefasst.",
        "Mit {org} ist vereinbart, dass diese Ordnung jährlich überprüft wird.",
        "Ehrenamtliche Hausbeauftragte unterstützen {team.acc} bei der Umsetzung dieser Ordnung.",
        "In einfacher Sprache und in mehreren Übersetzungen liegt diese Ordnung im Büro aus.",
        "Bitte gehen Sie mit {part.dat} so um, als wäre es Ihr eigenes Eigentum.",
        "Die Nutzung {part.gen} erfolgt auf eigene Gefahr.",
        "Rücksichtnahme auf ältere Menschen und Familien mit Kindern ist hier selbstverständlich.",
        "Kurzfristige Änderungen gibt {team.nom} per Aushang und per E-Mail bekannt.",
        "Neben dem Mietvertrag gelten selbstverständlich auch die Satzungen der Gemeinde.",
        "Wer unsicher ist, ob etwas erlaubt ist, fragt vorher bei {person} nach.",
        "Für {part.acc} ist {person} als Hausbeauftragte oder Hausbeauftragter benannt.",
        "Haustiere, Fahrzeuge und Lärm regelt diese Ordnung in eigenen Kapiteln.",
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
        Chapter(
            "Willkommen",
            ("Ein Wort vorab", "Ihr erster Arbeitstag"),
            (
                "Schön, dass Sie da sind und das Team von {org} ab jetzt verstärken.",
                f"Am ersten Arbeitstag holt {{person}} Sie um 9{NBSP}Uhr am Empfang ab und zeigt "
                "Ihnen das Haus.",
                "Dieses Handbuch soll Ihnen den Einstieg bei {org} erleichtern.",
                "In den ersten Wochen begleitet Sie eine erfahrene Kollegin oder ein erfahrener "
                "Kollege als feste Ansprechperson.",
                "Wie {part.nom} bei uns geregelt ist, erfahren Sie in den ersten Tagen von "
                "{person}.",
                "Wir freuen uns auf die Zusammenarbeit und auf Ihre Ideen.",
                "Für die erste Woche hat {team.nom} einen Einarbeitungsplan für Sie vorbereitet.",
                "Fragen Sie in den ersten Wochen ruhig öfter nach, auch wenn es Kleinigkeiten "
                "sind.",
            ),
        ),
        Chapter(
            "Über uns",
            ("Unser Leitbild", "Geschichte", "Standorte"),
            (
                "{org} wurde in {city} gegründet und ist seitdem stetig gewachsen.",
                "Heute arbeiten bei uns mehrere hundert Menschen an {few} Standorten.",
                "Unser Leitbild beschreibt, wie wir miteinander und mit unseren Kunden umgehen "
                "wollen.",
                "Der Hauptsitz befindet sich seit vielen Jahren in {city}.",
                "Offenheit, Verlässlichkeit und Respekt sind die Werte, an denen wir uns messen "
                "lassen.",
                "Aus einem kleinen Familienbetrieb ist im Lauf der Zeit ein mittelständisches "
                "Unternehmen geworden.",
                "Unsere Kundinnen und Kunden kommen vor allem aus der Region um {city}.",
                "Unser Leitbild prägt auch, wie wir {part.acc} handhaben.",
            ),
        ),
        Chapter(
            "Organisation",
            ("Abteilungen und Teams", "Geschäftsleitung", "Betriebsrat"),
            (
                "Das Organigramm im Intranet zeigt alle Abteilungen und ihre Leitungen.",
                "Zur Geschäftsleitung gehören {person} und {person2}.",
                "Der Betriebsrat wird alle vier Jahre von der Belegschaft gewählt.",
                "Jedes Team hat eine Teamleitung, die Ihre erste Ansprechperson ist.",
                "Über Änderungen in der Organisation informiert die Geschäftsleitung in der "
                "monatlichen Betriebsversammlung.",
                "Organisatorisch liegt die Zuständigkeit für {part.acc} bei der Personalabteilung.",
                "Sprechstunden des Betriebsrats finden jeden Dienstag statt.",
                "Fragen der Zusammenarbeit zwischen den Teams klärt {team.nom} in einer "
                "gemeinsamen Runde.",
                "Mitglieder des Betriebsrats sind bei Fragen rund um {part.acc} ebenfalls "
                "ansprechbar.",
            ),
        ),
        Chapter(
            "Arbeitszeit",
            (
                "Kernarbeitszeit",
                "Gleitzeit",
                "Überstunden und Freizeitausgleich",
                "Mobiles Arbeiten",
            ),
            (
                f"Die Kernarbeitszeit liegt montags bis donnerstags zwischen 9 und 15{NBSP}Uhr.",
                "Überstunden werden innerhalb von {few} Monaten durch Freizeit ausgeglichen.",
                "Mobiles Arbeiten ist nach Absprache an bis zu zwei Tagen pro Woche möglich.",
                "Der Betriebsrat ist bei allen Fragen zur Arbeitszeit ansprechbar.",
                "Ihre Arbeitszeit erfassen Sie täglich in der Zeiterfassung.",
                "Außerhalb der Kernarbeitszeit können Sie Beginn und Ende zwischen 7 und "
                f"20{NBSP}Uhr frei wählen.",
                "Mehr als zehn Stunden am Tag dürfen nicht gearbeitet werden.",
                "Wie sich {part.nom} auf Ihr Arbeitszeitkonto auswirkt, zeigt die Zeiterfassung "
                "tagesgenau an.",
                "Das Gleitzeitkonto darf am Monatsende höchstens {count} Plus- und Minusstunden "
                "aufweisen.",
                "Für mobiles Arbeiten gelten dieselben Regeln zu Pausen und Erreichbarkeit wie "
                "im Büro.",
            ),
        ),
        Chapter(
            "Urlaub und Abwesenheit",
            ("Urlaubsantrag", "Krankmeldung", "Elternzeit", "Sonderurlaub"),
            (
                "Urlaubsanträge stellen Sie bitte mindestens {few} Wochen im Voraus.",
                f"Bei Krankheit informieren Sie {{team.acc}} bis spätestens 9{NBSP}Uhr.",
                "Bitte stimmen Sie Abwesenheiten rechtzeitig mit Ihrem Team ab.",
                "Ab dem dritten Krankheitstag benötigt {team.nom} eine ärztliche Bescheinigung.",
                "Der Jahresurlaub beträgt bei einer Fünftagewoche 30 Arbeitstage.",
                "Elternzeit beantragen Sie spätestens sieben Wochen vor dem gewünschten Beginn.",
                "Sonderurlaub gibt es etwa für Umzug, Hochzeit oder die Geburt eines Kindes.",
                "Ihre Abwesenheit tragen Sie bitte zusätzlich in den gemeinsamen Teamkalender ein.",
                "Resturlaub aus dem Vorjahr verfällt, wenn er nicht bis Ende März genommen wurde.",
                "Auf Anfragen rund um {part.acc} erhalten Sie innerhalb von {few} Tagen eine "
                "Rückmeldung.",
            ),
        ),
        Chapter(
            "Vergütung und Zusatzleistungen",
            ("Gehaltsabrechnung", "Zuschüsse", "Betriebliche Altersvorsorge"),
            (
                "Für Fragen zur Gehaltsabrechnung steht {team.nom} zur Verfügung.",
                "Das Gehalt wird jeweils zum Monatsende auf Ihr Konto überwiesen.",
                "Jeden Monat finden Sie Ihre Gehaltsabrechnung im Personalportal.",
                "Zum Jobticket gibt {org} einen monatlichen Zuschuss, der mit dem Gehalt "
                "verrechnet wird.",
                "Zur betrieblichen Altersvorsorge zahlt {org} für Sie zusätzlich {pct} Prozent "
                "des Bruttogehalts ein.",
                "Änderungen Ihrer Bankverbindung teilen Sie bitte bis zum 10. des Monats "
                "{team.dat} mit.",
                "Auswirkungen {part.gen} auf das Gehalt erläutert {team.nom} gern im "
                "Einzelgespräch.",
                "Zuschüsse werden nur gezahlt, wenn der Antrag vollständig vorliegt.",
                "Einmal im Jahr erhalten alle Beschäftigten eine Übersicht über ihre "
                "Zusatzleistungen.",
                "Für {part.acc} kann es zusätzliche Leistungen geben, die {team.nom} Ihnen gern "
                "erläutert.",
            ),
        ),
        Chapter(
            "Dienstreisen",
            ("Reiseplanung", "Reisekostenabrechnung", "Reisen mit dem Dienstwagen"),
            (
                "Die Reisekosten werden nach den geltenden Sätzen erstattet.",
                "Jede Dienstreise muss vorab von der zuständigen Teamleitung genehmigt werden.",
                "Bis zu einer Entfernung von {distance} nutzen Sie bitte die Bahn.",
                "Spätestens {few} Wochen nach der Reise reichen Sie die Reisekostenabrechnung ein.",
                "Den Dienstwagen reservieren Sie mindestens zwei Tage vorher bei {person}.",
                "Hotels buchen Sie bitte über {org}, mit dem wir einen Rahmenvertrag haben.",
                "Ohne Originalbelege kann {team.nom} die Reisekostenabrechnung nicht bearbeiten.",
                "Fahrten mit dem eigenen Auto werden nur erstattet, wenn kein Dienstwagen frei "
                "war.",
                "Während einer Dienstreise gilt die Reisezeit als Arbeitszeit.",
                "Wie {part.nom} bei Dienstreisen zu handhaben ist, regelt die Reiserichtlinie.",
            ),
        ),
        Chapter(
            "Arbeitsplatz und Ausstattung",
            ("Erstausstattung", "Schlüssel und Zugangskarten", "Arbeitsplätze buchen"),
            (
                "Neue Kolleginnen und Kollegen erhalten am ersten Tag einen Laptop und eine "
                "Zugangskarte.",
                "Arbeitsplätze im Großraumbüro buchen Sie tageweise über das Buchungssystem.",
                "Eine verlorene Zugangskarte melden Sie bitte sofort bei {person} am Empfang.",
                "Zusätzliche Ausstattung wie einen zweiten Bildschirm beantragen Sie formlos "
                "über {team.acc}.",
                "Am Ende des Tages räumen Sie Ihren Schreibtisch bitte vollständig frei.",
                "Schlüssel und Zugangskarten geben Sie beim Ausscheiden vollständig zurück.",
                "Ergonomische Stühle und höhenverstellbare Tische stehen für Sie an allen "
                "Arbeitsplätzen bereit.",
                "Auch für das Homeoffice stellt {org} nach Absprache Ausstattung zur Verfügung.",
                "Unterlagen für {part.acc} bewahren Sie bitte nicht offen am Arbeitsplatz auf.",
            ),
        ),
        Chapter(
            "IT und Kommunikation",
            ("Passwörter", "E-Mail und Kalender", "Telefonie", "IT-Support"),
            (
                "Das Passwort muss alle drei Monate geändert werden.",
                "Passwörter dürfen nicht weitergegeben und nicht notiert werden.",
                "Termine tragen Sie in den gemeinsamen Kalender ein, damit Ihr Team Sie "
                "erreichen kann.",
                "Bei technischen Problemen erreichen Sie den Support unter der Durchwahl 400.",
                "Ihre Festnetznummer wird auf Ihr Mobiltelefon umgeleitet, wenn Sie nicht am "
                "Platz sind.",
                "Private Software darf auf Firmengeräten nicht installiert werden.",
                "In der Abwesenheitsnotiz nennen Sie bitte immer eine Vertretung.",
                "Wer {part.acc} digital erledigen möchte, braucht dafür einen Zugang zum "
                "Personalportal.",
                "Verdächtige E-Mails öffnen Sie bitte nicht, sondern melden sie sofort beim "
                "Support.",
            ),
        ),
        Chapter(
            "Gesundheit und Arbeitsschutz",
            ("Betriebsärztlicher Dienst", "Erste Hilfe", "Bildschirmarbeit"),
            (
                "Der betriebsärztliche Dienst ist jeden Donnerstag im Haus, Termine vergibt "
                "{person}.",
                "Ersthelferinnen und Ersthelfer sind an ihren grünen Namensschildern zu erkennen.",
                "Verbandskästen hängen in jeder Etage neben den Aufzügen und in der Küche.",
                "Bei Bildschirmarbeit haben Sie Anspruch auf eine Untersuchung der Augen.",
                "Machen Sie bei längerer Bildschirmarbeit regelmäßig kurze Pausen.",
                "Arbeitsunfälle melden Sie bitte noch am selben Tag bei {person}.",
                "Pflicht für alle Beschäftigten ist die jährliche Sicherheitsunterweisung.",
                "Gesundheitskurse wie Rückenschule oder Yoga werden von {org} bezuschusst.",
            ),
        ),
        Chapter(
            "Weiterbildung",
            ("Schulungsangebote", "Fortbildungsbudget", "Mitarbeitergespräche"),
            (
                "Wer eine Fortbildung besuchen möchte, stimmt das mit der Teamleitung ab.",
                "Das jährliche Mitarbeitergespräch findet in der Regel im {month} statt.",
                "Jede und jeder Beschäftigte hat Anspruch auf {few} Fortbildungstage im Jahr.",
                "Das aktuelle Schulungsprogramm stellt {team.nom} jedes Quartal neu ins Intranet.",
                "Im Mitarbeitergespräch vereinbaren Sie mit Ihrer Teamleitung Ziele für das "
                "kommende Jahr.",
                "Nach einer Fortbildung berichten Sie Ihrem Team kurz, was Sie gelernt haben.",
                "Interne Schulungen über {part.acc} bietet {team.nom} mehrmals im Jahr an.",
                "Sprachkurse und Fachseminare werden ganz oder teilweise von {org} bezahlt.",
                "Teilnahmebescheinigungen legen Sie bitte {team.dat} vor.",
            ),
        ),
        Chapter(
            "Datenschutz und Vertraulichkeit",
            (
                "Umgang mit Kundendaten",
                "Vertrauliche Unterlagen",
                "Datenschutzvorfälle melden",
            ),
            (
                "Kundendaten dürfen nicht auf privaten Geräten gespeichert werden.",
                "Vertrauliche Unterlagen gehören nach Feierabend in einen abschließbaren Schrank.",
                "Einen möglichen Datenschutzvorfall melden Sie bitte sofort bei {person}.",
                "Papier mit personenbezogenen Daten wird nur im Aktenvernichter entsorgt.",
                "Am Bildschirm sperren Sie die Anzeige, sobald Sie den Platz verlassen.",
                "Persönliche Angaben aus {part.dat} sind nur der Personalabteilung zugänglich.",
                "Auskünfte über Kundinnen und Kunden geben Sie am Telefon nur nach Prüfung der "
                "Identität.",
                "Die Verschwiegenheitspflicht gilt auch nach dem Ende des Arbeitsverhältnisses.",
            ),
        ),
        Chapter(
            "Ansprechpersonen",
            ("Personalabteilung", "Vertrauensperson"),
            (
                f"Erreichbar ist die Personalabteilung werktags zwischen 9 und 16{NBSP}Uhr.",
                "Als Vertrauensperson steht Ihnen {person} auch für vertrauliche Gespräche zur "
                "Verfügung.",
                "In der Personalabteilung kümmert sich {person} um {part.acc}.",
                "Gespräche mit der Vertrauensperson bleiben auf Wunsch vollständig anonym.",
                "Kontaktdaten aller Ansprechpersonen stehen im Telefonverzeichnis im Intranet.",
                "Wenn Sie nicht wissen, wer zuständig ist, hilft Ihnen {person} am Empfang weiter.",
                "{team.nom} ist Ihre erste Adresse bei allen Fragen rund um {part.acc}.",
                "Die Vertrauensperson ist unabhängig und an keine Weisungen gebunden.",
            ),
        ),
        Chapter(
            "Häufige Fragen",
            ("Fragen zur Arbeitszeit", "Fragen zum Urlaub"),
            (
                "Ob Urlaub auch stundenweise genommen werden kann, klärt die Teamleitung im "
                "Einzelfall.",
                "Was passiert mit Überstunden, die nicht rechtzeitig ausgeglichen werden?",
                "Viele Antworten auf häufige Fragen finden Sie auch im Intranet.",
                "Muss ich an Brückentagen im {month} Urlaub nehmen, wenn das Büro geschlossen ist?",
                "Fehlt Ihre Frage in dieser Liste, schreiben Sie bitte eine kurze Nachricht an "
                "die Personalabteilung.",
                "Zählt die Fahrt zu einem Kundentermin als Arbeitszeit, auch wenn sie am Abend "
                "stattfindet?",
                "Auch während der Probezeit können Sie bereits anteilig Urlaub nehmen.",
                "Wie {part.nom} genau funktioniert, wird hier anhand typischer Fragen erklärt.",
                "Die häufigsten Fragen sammelt {team.nom} und ergänzt diese Liste laufend.",
            ),
        ),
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
        "Für {part.acc} ist {person} zuständig.",
        "Die Anträge dafür liegen im Intranet bereit und werden digital eingereicht.",
        "Für {part.acc} gibt es im Intranet ein eigenes Formular.",
        f"Unsere Büros in {{city}} und {{city2}} sind werktags ab 7{NBSP}Uhr geöffnet.",
        "Auch für Auszubildende und Werkstudierende gelten die Regeln in diesem Kapitel.",
        "Bei Fragen zu diesem Kapitel hilft Ihnen {team.nom} gern weiter.",
        "Im Intranet steht immer die aktuelle Fassung dieses Handbuchs.",
        "Einzelheiten {part.gen} regelt eine Betriebsvereinbarung, die Sie im Intranet finden.",
        "Wir überarbeiten dieses Handbuch einmal im Jahr gemeinsam mit dem Betriebsrat.",
        "Ihre Teamleitung ist auch bei Fragen rund um {part.acc} Ihre erste Ansprechperson.",
        "Abweichende Regelungen in Ihrem Arbeitsvertrag haben Vorrang vor diesem Handbuch.",
        "{person} aus der Personalabteilung beantwortet Ihre Fragen rund um {part.acc}.",
        "Die Formulare für {part.acc} sind im Personalportal hinterlegt.",
        "Bitte lesen Sie diesen Abschnitt auch dann, wenn Sie schon länger bei uns sind.",
        "Teilzeitkräfte erhalten die in diesem Abschnitt genannten Leistungen anteilig.",
        "Hinweise zur Verbesserung dieses Handbuchs nimmt {team.nom} jederzeit und gern entgegen.",
        "Unsere Standorte in {city} und {city2} haben teilweise eigene Regelungen.",
        "Wo nichts anderes vereinbart ist, gilt dieses Handbuch für alle Standorte.",
        "Wie {part.nom} im Einzelnen abläuft, erklärt Ihnen Ihre Teamleitung.",
        "Änderungen dieses Handbuchs stellt {person} in der Betriebsversammlung vor.",
        "Alle Formulare hält {team.nom} auch in Papierform bereit.",
        "Der Betriebsrat hat diesem Abschnitt {date} nach ausführlicher Beratung zugestimmt.",
        "{org} legt Wert darauf, dass alle Beschäftigten diese Regeln kennen.",
        "Wenn Sie {part.acc} planen, sprechen Sie frühzeitig mit Ihrer Teamleitung.",
        "Das Personalportal erreichen Sie auch von unterwegs über Ihr Diensthandy.",
        "Jede neue Kollegin und jeder neue Kollege erhält dieses Handbuch in gedruckter Form.",
        "Für {part.acc} gelten besondere Fristen, über die Sie {team.nom} informiert.",
        "Im Intranet finden Sie zu jedem Kapitel eine Liste mit häufigen Fragen.",
        "Regeln für {part.acc}, die nur einzelne Teams betreffen, stehen im jeweiligen Teamwiki.",
        "Gesetzliche Regelungen gehen den Bestimmungen dieses Handbuchs immer vor.",
        "{team.nom} hat dieses Kapitel gemeinsam mit {person} erarbeitet.",
        "Bei Unklarheiten rund um {part.acc} gilt die Betriebsvereinbarung.",
        "Dieses Handbuch ersetzt nicht das persönliche Gespräch mit Ihrer Teamleitung.",
        "Ob {part.nom} in Ihrem Fall möglich ist, klärt {team.nom} im Einzelgespräch.",
        "Ergänzende Regeln für Führungskräfte stehen im Anhang dieses Handbuchs.",
        "Bei {org} duzen wir uns im ganzen Haus, auch gegenüber der Geschäftsleitung.",
        "Die Regeln für {part.acc} gelten unabhängig von Ihrem Arbeitsort.",
        "Haben Sie Verbesserungsvorschläge, schreiben Sie {person} eine kurze Nachricht.",
        "In jedem Team gibt es eine feste Ansprechperson für {part.acc}.",
        "Wichtige Termine des Jahres pflegt {team.nom} im Betriebskalender.",
        "Dieses Handbuch gilt in der vorliegenden Fassung seit {month} {year}.",
        "Alle Regelungen gelten für Frauen und Männer und alle anderen Geschlechter gleichermaßen.",
        "Wer {part.acc} in Anspruch nehmen möchte, findet alle nötigen Schritte im Intranet und "
        "im Personalportal.",
        "Bei {org} gilt für {part.acc} eine einheitliche Regelung für alle Standorte.",
        "Unsere Personalabteilung sitzt im zweiten Stock des Hauptgebäudes in {city}.",
        "Sie finden die Vorlagen für {part.acc} im Bereich Personal des Intranets.",
        "Fragen, die hier offen bleiben, beantwortet {team.nom} schnell und unkompliziert.",
        "Abweichungen von diesen Regeln müssen schriftlich mit {team.dat} vereinbart werden.",
        "{org} ist ein Familienunternehmen in dritter Generation.",
        "Achten Sie darauf, dass Formulare für {part.acc} vollständig ausgefüllt sind.",
        "Vertreten wird {person} während der Urlaubszeit von {person2}.",
        "Auf Wunsch bespricht {team.nom} {part.acc} auch persönlich mit Ihnen.",
        "Dieses Kapitel gibt den Stand vom {month} {year} wieder.",
        "Kolleginnen und Kollegen in Teilzeit wenden sich mit Fragen direkt an {person}.",
        "Unser Intranet bündelt alle Informationen und Formulare zu diesem Kapitel.",
        "Ein Überblick über {part.acc} steht auf der ersten Seite des Personalportals.",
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
    "Eine Zusammenfassung der wichtigsten Punkte steht am Ende dieses Kapitels.",
    "Verantwortlich für den Inhalt dieses Abschnitts ist {person}.",
    "Sollten Angaben fehlen oder veraltet sein, geben Sie bitte {team.dat} Bescheid.",
    "Unabhängig vom Standort gelten die nachfolgenden Hinweise überall gleich.",
    "Eine gedruckte Fassung erhalten Sie auf Nachfrage bei {org}.",
    "Begriffe, die hier nicht erklärt werden, finden Sie im Glossar.",
    "Abbildungen und Tabellen in diesem Abschnitt dienen nur der Veranschaulichung.",
    "Wer eine Ausnahme braucht, stellt dafür einen kurzen schriftlichen Antrag.",
    "Im Laufe des Jahres können sich die Zuständigkeiten ändern.",
    "Termine und Fristen in diesem Abschnitt sind verbindlich.",
    "Wichtige Änderungen werden allen Beteiligten zusätzlich per E-Mail und per Aushang "
    "angekündigt.",
    "Frühere Fassungen dieses Textes verlieren mit dieser Ausgabe ihre Gültigkeit.",
    "Den aktuellen Stand erfahren Sie jederzeit bei {person}.",
    "{team.nom} sammelt Rückmeldungen und wertet sie zweimal im Jahr aus.",
    "Kurzfristige Änderungen sind nach Absprache mit {person} möglich.",
    "Für Hinweise auf Fehler in diesem Abschnitt sind wir dankbar.",
    "Wie das im Einzelnen aussieht, zeigt das folgende Beispiel.",
    "Diese Hinweise ersetzen keine individuelle Beratung.",
    "Bis spätestens {month} {year} soll die Umsetzung abgeschlossen sein.",
    "Bei Bedarf kann dieser Abschnitt um weitere Beispiele ergänzt werden.",
    "Rechtliche Grundlage ist {para} der geltenden Vereinbarung.",
    "Kopien dieses Abschnitts dürfen intern frei weitergegeben werden.",
    "Einzelheiten regelt eine gesonderte Vereinbarung mit {org}.",
    "Anregungen und Kritik zu diesem Abschnitt sind jederzeit willkommen.",
    "Nicht alle Punkte gelten für jeden Fall gleichermaßen.",
    "Ausführliche Erläuterungen finden Sie in der Anlage zu diesem Kapitel.",
    "Grundsätzlich gilt, dass Sicherheit immer vor Schnelligkeit und Bequemlichkeit geht.",
    "Diese Vorgaben wurden mit {org} abgestimmt und sind seit {year} in Kraft.",
    "Alle Ansprechpersonen sind auf der letzten Seite mit Telefonnummer aufgeführt.",
    "Hierzu gibt es eine Checkliste, die {team.nom} auf Anfrage verschickt.",
    "Gegenüber der Vorgängerversion hat sich hier inhaltlich nichts geändert.",
    "Wer mehr darüber wissen möchte, kann sich jederzeit an {person} oder {person2} wenden.",
    "In begründeten Fällen sind Ausnahmen möglich, wenn {person} zustimmt.",
    "Überarbeitet wurde dieser Abschnitt zuletzt von {person} im {month}.",
    "Zu diesem Thema bietet {team.nom} regelmäßig kurze Einführungen an.",
    "Alle Angaben erfolgen ohne Gewähr, Änderungen und Irrtümer bleiben vorbehalten.",
    "Bei Widersprüchen gilt die jeweils strengere Regelung.",
    "Diese Liste erhebt keinen Anspruch auf Vollständigkeit.",
    "Für die Einhaltung der Fristen sind alle Beteiligten selbst verantwortlich.",
    "Zur Einsicht liegen die Unterlagen dazu bei {person} bereit.",
    "Eine kurze Rückmeldung genügt, wenn sich an diesen Angaben etwas ändert.",
    "Das Verfahren hat sich seit {year} bewährt und wird unverändert fortgeführt.",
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
