"""German text for footnotes, page headers and footers, letters, memos and terms.

All text is original, written for docularity and MIT-licensed like the rest of
the generator. Templates use the slots of the German sentence pool
(:mod:`.german`) plus the ones defined here, and follow its grammar rules:
noun-phrase slots name their case, and no preposition that contracts with an
article (``zu``, ``bei``, ``von``, ``an``, ``in``) precedes a noun-phrase slot.

Footnote templates never start with a digit or a sign: the reference mark in
front of a footnote comes from the word processor, so a footnote that started
with "1" or "*" would look like it carried a typed mark.
"""

from __future__ import annotations

from typing import Final

from docularity.corpus.content import german
from docularity.corpus.content.stress import NBSP
from docularity.rng import Rng

# --------------------------------------------------------------------------
# Footnotes
# --------------------------------------------------------------------------

SHORT_NOTES: Final = (
    "Angaben gerundet.",
    "Name von der Redaktion geändert.",
    "Ohne Mehrwertsteuer.",
    "Stand: {month} {year}.",
    "Vgl. {para} der Satzung.",
    "Vgl. Kapitel {n}.",
    "Vorläufige Zahlen.",
    "Schätzung von {person}.",
    f"Siehe Anlage{NBSP}{{n}}.",
    "Gilt nur für Neukunden.",
    "Nach Angaben von {org}.",
    "Einschließlich Versandkosten.",
    "Zahlen für {city}.",
    "Auf Nachfrage bestätigt.",
    "Ohne Sonderposten.",
    "Gerundete Werte, Stand {month}.",
    "Mehrfachnennungen möglich.",
    "Ohne Gewähr.",
    "Hervorhebung durch die Verfasserin.",
    "Eigene Berechnung.",
    "Eigene Darstellung.",
    "Werte des Vorjahres.",
    "Daten unvollständig.",
    "Nur Vollzeitstellen.",
    "Zahlen ohne Auszubildende.",
    "Durchschnitt der letzten {few} Jahre.",
    "Bezogen auf das Kalenderjahr.",
    "Hochgerechnet auf zwölf Monate.",
    "Einzelwerte auf Anfrage.",
    "Abweichungen durch Rundung möglich.",
    "Inklusive Pfand.",
    "Zuzüglich Anfahrtskosten.",
    f"Siehe auch Seite{NBSP}{{page}}.",
    "Mitteilung von {person}.",
    "Gespräch mit {person}, {month} {year}.",
    "Laut Protokoll vom {day_date}.",
    "Beschluss des Vorstands.",
    "Angabe der Geschäftsführung.",
    "Ohne Berücksichtigung der Inflation.",
    "Filiale {city} nicht erfasst.",
    "Preise ab Werk.",
    "Gilt sinngemäß auch für Teilzeitkräfte.",
    "Aus Datenschutzgründen anonymisiert.",
    "Übersetzung der Redaktion.",
    "Stichtag ist der 31. Dezember.",
    "Basis: {count} Rückmeldungen.",
    "Vorbehaltlich der Zustimmung des Aufsichtsrats.",
    "Termin unter Vorbehalt.",
    "Zahlen aus dem dritten Quartal.",
    "Ergebnis der Nachzählung.",
)

EXPLANATIONS: Final = (
    "Gemeint ist hier {obj.nom}, nicht {obj2.nom}.",
    "Die Zahlen für {city} lagen zum Redaktionsschluss noch nicht vollständig vor.",
    "Der Betrag enthält keine Rücklagen für {obj.acc}.",
    "{person} hat diese Angabe {date} bestätigt.",
    "Die Umfrage wurde unter {count} Beschäftigten von {org} durchgeführt.",
    "Ein ausführlicher Bericht über {act.acc} folgt in der nächsten Ausgabe.",
    "Diese Regelung gilt seit {month} {year}.",
    "Auf die Darstellung der Einzelwerte wird aus Platzgründen verzichtet.",
    "Alle Beträge verstehen sich ohne Mehrwertsteuer.",
    "Der Begriff wird hier im Sinne von {para} der Hausordnung verwendet.",
    "Die Angaben beruhen auf einer Hochrechnung des Vorjahres.",
    "Für die Richtigkeit der Angaben von {org} übernehmen wir keine Gewähr.",
    "Die Vergleichswerte stammen aus dem Vorjahr.",
    "Weitere Einzelheiten regelt der Rahmenvertrag mit {org}.",
    "Wörtlich hieß es, das Ergebnis sei {quote}.",
    "Nicht berücksichtigt sind die Kosten für {obj.acc}.",
    "Diese Einschätzung teilt auch {team.nom}.",
    "Gezählt wurden nur Personen, die mindestens einen Monat beschäftigt waren.",
    "Teilzeitstellen sind dabei anteilig auf volle Stellen umgerechnet.",
    "Bei der Umfrage waren mehrere Antworten möglich, daher ergibt die Summe mehr als "
    "hundert Prozent.",
    "Ohne die Sondereffekte aus dem Verkauf des Lagers wäre das Ergebnis deutlich niedriger "
    "ausgefallen.",
    "Der Rückgang erklärt sich vor allem durch die Baustelle {venue.loc}.",
    "Seit der Umstellung auf das neue Verfahren sind die Werte nur eingeschränkt vergleichbar.",
    "Die Kosten für {act.acc} sind in dieser Summe bereits enthalten.",
    "Nach Auskunft von {person} handelt es sich um eine einmalige Ausnahme.",
    "Gemeint sind hier ausschließlich die Standorte in Deutschland.",
    "Eine Aufschlüsselung nach Abteilungen ist auf Anfrage bei {person} erhältlich.",
    "Im Vorjahr lag der Wert noch bei rund {pct} Prozent.",
    "Diese Zahl schließt auch die Mitarbeitenden in {city} ein.",
    "Der Unterschied zum Vorjahr ergibt sich aus einer geänderten Zählweise.",
    "Kleinere Beträge unter {money} sind in der Übersicht nicht einzeln aufgeführt.",
    "Wer die Angaben im Einzelnen prüfen möchte, findet sie im Anhang dieses Berichts.",
    "Hier wird bewusst vereinfacht, um den Zusammenhang deutlicher zu machen.",
    "Streng genommen müsste man von einer Schätzung sprechen, da nicht alle Rückmeldungen "
    "vorliegen.",
    "Mit dem Begriff Standort ist hier jede Niederlassung mit eigener Kostenstelle gemeint.",
    "Ob sich dieser Trend fortsetzt, lässt sich nach nur einem Jahr noch nicht sagen.",
    "Dass die Werte für {city} höher ausfallen, liegt vor allem an der Größe des Einzugsgebiets.",
    "Zum Zeitpunkt der Erhebung lief {act.nom} noch.",
    "Laut {person} sind die Zahlen inzwischen von {org} bestätigt worden.",
    "Ein Teil der Mehrkosten wird im kommenden Jahr durch Fördermittel ausgeglichen.",
    "Unberücksichtigt bleiben Spenden, die erst nach dem Stichtag eingegangen sind.",
    "Auch {team.nom} hat auf diese Lücke bereits hingewiesen.",
    "Darunter fallen vor allem Reise-, Druck- und Portokosten.",
    "Wie hoch der Anteil genau ist, wird {date} in einer gesonderten Auswertung geklärt.",
    "Erfasst sind nur Bestellungen, die über das Kundenportal eingegangen sind.",
    "Zur besseren Lesbarkeit sind die Werte auf ganze Zahlen gerundet.",
    "Eine frühere Auswertung von {org} kam zu einem ähnlichen Ergebnis.",
    "Bis zum Redaktionsschluss lag keine Stellungnahme von {org} vor.",
    "Ausgenommen sind Beträge, die bereits im Vorjahr gebucht wurden.",
)

TERMS_NOTES: Final = (
    "Gilt nicht für Verbraucherinnen und Verbraucher.",
    "Maßgeblich ist der Eingang der Zahlung auf unserem Konto.",
    "Die Frist beginnt mit dem Zugang der Bestätigung.",
    "Abweichende Vereinbarungen bedürfen der Textform.",
    "Siehe auch {para} dieser Bedingungen.",
    "Bei Abholung entfallen die Versandkosten.",
    "Gilt auch für Bestellungen per Telefon oder E-Mail.",
    "Feiertage am Sitz von {org} zählen nicht als Werktage.",
    "Maßgeblich ist das Datum des Poststempels.",
    "Arbeitstage sind Montag bis Freitag mit Ausnahme der Feiertage.",
    "Die Angabe ist unverbindlich und dient nur der Orientierung.",
    "Für Geschäftskunden gelten gesonderte Konditionen.",
    "Der Nachweis eines geringeren Schadens bleibt unbenommen.",
    "Ein Muster für den Widerruf finden Sie im Anhang.",
    "Gilt nur für Waren, die nicht nach Kundenwunsch angefertigt wurden.",
    "Die aktuelle Preisliste ist unter {web} abrufbar.",
    "Rückfragen bitte an {email}.",
    "Zuständig ist die Kundenbetreuung von {org}.",
    "Die Versandkosten richten sich nach Gewicht und Zielort.",
    "Bei Zahlung per Lastschrift entfällt diese Gebühr.",
    "Teilnahmebestätigungen werden nur auf Wunsch ausgestellt.",
    "Unberührt bleiben die gesetzlichen Rechte der Kundin oder des Kunden.",
    "Eine Barauszahlung ist ausgeschlossen.",
    "Stand dieser Fassung: {month} {year}.",
    "Der Gutschein ist nicht übertragbar.",
)

ADDENDA: Final = (
    "Die Angaben wurden {date} aktualisiert.",
    "Ergänzende Unterlagen sind bei {person} erhältlich.",
    "Rückfragen zu den Zahlen beantwortet {person}.",
    "Eine frühere Fassung dieser Angabe war fehlerhaft.",
    "Die Berechnung folgt dem Verfahren aus dem Vorjahr.",
    "Die Werte für {city} werden nachgereicht.",
    "Eine überarbeitete Fassung der Tabelle folgt {date}.",
    "Wir danken {person} für den Hinweis auf diesen Fehler.",
    "Die Rohdaten können bei {org} angefordert werden.",
    "Auf eine Gewichtung der Antworten wurde verzichtet.",
    "Die Zahlen für das laufende Jahr sind noch vorläufig.",
    "Eine vollständige Liste der Quellen steht im Anhang.",
    "Inzwischen hat auch {org} die Angaben bestätigt.",
    "Im Folgenden wird der Begriff in diesem Sinne verwendet.",
    "Diese Fußnote wurde nach Hinweisen aus der Leserschaft ergänzt.",
    "Für Abweichungen durch Rundung übernehmen wir keine Gewähr.",
    "Weitere Auskünfte gibt es per E-Mail unter {email}.",
    "Ältere Ausgaben dieses Berichts sind unter {web} abrufbar.",
    "Bei der Nachzählung ergaben sich nur geringe Abweichungen.",
    "Die ursprüngliche Schätzung von {person} lag etwas höher.",
)

#: Citations. ``{{WORK}}`` marks where the cited work's title goes; it is set
#: separately so that it can be italic, quoted or linked.
CITATIONS: Final = (
    f"Quelle: {{org}}, {{{{WORK}}}}, {{city}} {{year}}, S.{NBSP}{{page}}.",
    f"{{author}}: {{{{WORK}}}}, {{city}} {{year}}, S.{NBSP}{{page_range}}.",
    "Vgl. {author}: {{WORK}}, {city} {year}.",
    f"Zitiert nach {{org}}: {{{{WORK}}}}, {{year}}, S.{NBSP}{{page}}.",
    "Quelle: {{WORK}}, herausgegeben von {org}, {year}.",
    f"Ausführlich dazu {{author}}: {{{{WORK}}}}, {{city}} {{year}}, S.{NBSP}{{page}}.",
    f"Vgl. hierzu {{org}}: {{{{WORK}}}}, {{year}}, S.{NBSP}{{page}}{NBSP}f.",
    "Siehe {author}: {{WORK}}, {n}. Auflage, {city} {year}.",
    "{author} und {author2}: {{WORK}}, {city} {year}.",
    f"Nach {{author}}: {{{{WORK}}}}, {{city}} {{year}}, hier S.{NBSP}{{page}}.",
    "Daten aus: {{WORK}}, {org}, {city} {year}.",
    f"Ebenso {{author}}: {{{{WORK}}}}, Bd.{NBSP}{{n}}, {{city}} {{year}}.",
    "Eigene Auswertung auf Grundlage von {org}: {{WORK}}, {year}.",
    f"Vgl. die Angaben in {{{{WORK}}}}, hrsg. von {{org}}, {{city}} {{year}}, "
    f"S.{NBSP}{{page_range}}.",
)

WORKS: Final = (
    "Jahresbericht {year}",
    "Geschäftsbericht {year}",
    "Marktstudie Süddeutschland",
    "Leitfaden Arbeitssicherheit",
    "Mitarbeiterbefragung {year}",
    "Nachhaltigkeitsbericht {year}",
    "Handbuch Qualitätsmanagement",
    "Statistisches Jahrbuch der Stadt {city}",
    "Verkehrszählung {city} {year}",
    "Protokoll der Mitgliederversammlung",
    "Wege aus der Zettelwirtschaft",
    "Kleine Geschichte des Hafens von {city}",
    "Energie sparen im Büro",
    "Die Kunst der Inventur",
    "Leitfaden für die Ausschreibung von Bauleistungen",
    "Bericht zur Lage der Innenstadt {year}",
    "Datenschutz im Vereinsalltag",
    "Kennzahlen des Mittelstands {year}",
    "Zufriedenheit im Kundenservice: Ergebnisse einer Befragung",
    "Jahrbuch der Kommunalfinanzen {year}",
    "Richtlinie für Dienstreisen",
    "Empfehlungen zur Lagerhaltung im Kleinbetrieb",
    "Unterwegs zur Arbeit in {city}",
    "Gästebefragung Altstadtfest {year}",
    "Ratgeber Betriebsübergabe",
    "Abfallbilanz des Landkreises {year}",
    "Kleine Warenkunde für den Dorfladen",
    "Kostenrechnung für Vereinskassen",
    "Chronik des Turnvereins {city}",
    "Handbuch für Ehrenamtliche im Sportverein",
    "Evaluation des Pilotprojekts {codename}",
    "Vom Feld in die Kantine",
    "Zahlen und Fakten {year}",
    "Der Weg zum papierlosen Büro",
    "Konzept zur Verkehrsberuhigung der Altstadt",
)

ONLINE: Final = "Online abrufbar"
RETRIEVED: Final = "zuletzt abgerufen am {day_date}"
NOTE_LABEL: Final = "Hinweis:"

# --------------------------------------------------------------------------
# Terms and conditions
# --------------------------------------------------------------------------

TERMS_TITLES: Final = (
    "Allgemeine Geschäftsbedingungen",
    "Allgemeine Geschäftsbedingungen von {org}",
    "Teilnahmebedingungen für Seminare und Workshops",
    "Nutzungsbedingungen für das Kundenportal",
    "Lieferbedingungen von {org}",
    "Mietbedingungen für {venue.acc}",
)

TERMS_SECTIONS: Final = (
    "Geltungsbereich",
    "Vertragsschluss",
    "Preise und Zahlung",
    "Lieferung und Versand",
    "Widerruf",
    "Gewährleistung",
    "Haftung",
    "Datenschutz",
    "Eigentumsvorbehalt",
    "Schlussbestimmungen",
    "Leistungsumfang",
    "Laufzeit und Kündigung",
    "Mitwirkungspflichten",
    "Anmeldung und Teilnahme",
    "Stornierung",
)

TERMS_SENTENCES: Final = (
    "Diese Bedingungen gelten für alle Verträge, die über das Kundenportal von {org} "
    "geschlossen werden.",
    "Abweichende Bedingungen der Kundin oder des Kunden werden nicht Vertragsbestandteil.",
    "Der Vertrag kommt erst mit unserer schriftlichen Bestätigung zustande.",
    "Alle Preise verstehen sich in Euro und enthalten die gesetzliche Mehrwertsteuer.",
    "Rechnungen sind innerhalb von {few} Wochen ohne Abzug zu zahlen.",
    "Die Lieferung erfolgt an die bei der Bestellung angegebene Adresse.",
    "Teillieferungen sind zulässig, soweit sie für die Kundin oder den Kunden zumutbar sind.",
    "Die Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
    "Mängel sind uns unverzüglich nach ihrer Entdeckung mitzuteilen.",
    "Für leichte Fahrlässigkeit haften wir nur bei Verletzung wesentlicher Vertragspflichten.",
    "Die Haftung ist der Höhe nach auf {money} je Schadensfall begrenzt.",
    "Personenbezogene Daten werden ausschließlich zur Abwicklung des Vertrags verarbeitet.",
    "Der Vertrag kann von beiden Seiten mit einer Frist von {few} Wochen zum Monatsende "
    "gekündigt werden.",
    "Eine Kündigung bedarf der Textform.",
    "Anmeldungen werden in der Reihenfolge ihres Eingangs berücksichtigt.",
    "Bei einer Stornierung bis {few} Wochen vor Beginn fallen keine Kosten an.",
    "Danach berechnen wir {pct} Prozent des Teilnahmebetrags.",
    "Änderungen dieser Bedingungen teilen wir mindestens {few} Wochen im Voraus mit.",
    "Sollte eine Bestimmung unwirksam sein, bleiben die übrigen Bestimmungen davon unberührt.",
    "Gerichtsstand ist {city}, soweit das gesetzlich zulässig ist.",
    "Ansprechpartnerin für alle Fragen zum Vertrag ist {person}.",
    "Die Mindestlaufzeit des Vertrags beträgt {count} Monate.",
    "Die Kundin oder der Kunde stellt die erforderlichen Unterlagen rechtzeitig zur Verfügung.",
    "Lieferfristen verlängern sich angemessen bei Ereignissen, die wir nicht zu vertreten haben.",
    "Ab einem Bestellwert von {money} liefern wir versandkostenfrei.",
    "Die Rechnung wird nach Abschluss der Leistung per E-Mail versandt.",
    # Geltungsbereich
    "Diese Geschäftsbedingungen gelten auch für künftige Bestellungen, ohne dass erneut auf "
    "sie hingewiesen werden muss.",
    "Als Geschäftskunden gelten in diesen Bedingungen alle, die im Rahmen ihrer beruflichen "
    "Tätigkeit bestellen.",
    "Erbringt {org} Leistungen im Auftrag Dritter, gelten ergänzend deren Bedingungen.",
    "Individuelle Absprachen haben stets Vorrang vor diesen Bedingungen.",
    "Maßgeblich ist jeweils die bei Vertragsschluss gültige Fassung dieser Bedingungen.",
    "Neben diesen Bedingungen gilt die Hausordnung für {venue.acc} in ihrer jeweils aktuellen "
    "Fassung.",
    "Mündliche Nebenabreden zu diesem Vertrag bestehen nicht.",
    # Vertragsschluss
    "Die Darstellung der Waren im Katalog ist kein verbindliches Angebot.",
    "Mit dem Absenden der Bestellung gibt die Kundin oder der Kunde ein verbindliches Angebot ab.",
    "Wir können ein Angebot innerhalb von {few} Werktagen annehmen.",
    "Eine automatische Eingangsbestätigung stellt noch keine Annahme der Bestellung dar.",
    "Kommt der Vertrag nicht zustande, informieren wir Sie umgehend per E-Mail.",
    "Der Vertragstext wird von uns gespeichert und ist nach Vertragsschluss im Kundenkonto "
    "einsehbar.",
    "Angebote von {org} sind freibleibend, sofern nicht ausdrücklich eine Bindungsfrist "
    "genannt ist.",
    # Preise und Zahlung
    "Versandkosten werden im Bestellvorgang gesondert ausgewiesen.",
    "Die Zahlung ist per Überweisung, Lastschrift oder auf Rechnung möglich.",
    "Bei Zahlungsverzug berechnen wir Verzugszinsen in gesetzlicher Höhe.",
    "Für jede Mahnung berechnen wir eine Pauschale von {few} Euro.",
    "Aufrechnen kann die Kundin oder der Kunde nur mit Forderungen, die unbestritten oder "
    "rechtskräftig festgestellt sind.",
    "Mitgliedsbeiträge werden jährlich im Voraus fällig.",
    "Skonto wird nur nach gesonderter Vereinbarung gewährt.",
    "Erhöht sich der Preis um mehr als {pct} Prozent, kann die Kundin oder der Kunde den "
    "Vertrag kündigen.",
    "Rechnungsbeträge sind ohne Abzug auf das in der Rechnung genannte Konto zu überweisen.",
    "Die Kaution beträgt {money} und wird nach Rückgabe der Mietsache erstattet.",
    # Lieferung und Versand
    "Die Lieferzeit beträgt in der Regel {few} Werktage.",
    "Die Gefahr geht mit der Übergabe der Ware auf die Kundin oder den Kunden über.",
    "Ist die bestellte Ware nicht lieferbar, können wir vom Vertrag zurücktreten.",
    "Transportschäden sind beim Zusteller anzuzeigen und uns zusätzlich mitzuteilen.",
    "Lieferungen ins Ausland erfolgen nur nach vorheriger Absprache.",
    "Kann eine Sendung nicht zugestellt werden, trägt die Kundin oder der Kunde die Kosten "
    "des erneuten Versands.",
    "Selbstabholung ist werktags bis {time} am Sitz von {org} möglich.",
    "Abweichende Lieferzeiten für {product.acc} sind auf der Produktseite angegeben.",
    # Widerruf
    "Verbraucherinnen und Verbraucher können den Vertrag innerhalb von vierzehn Tagen "
    "widerrufen, ohne dies begründen zu müssen.",
    "Die Widerrufsfrist beginnt mit dem Erhalt der Ware.",
    "Entscheidend für die Einhaltung der Frist ist das Datum der Absendung.",
    "Der Widerruf kann formlos per Brief oder per E-Mail an {email} erklärt werden.",
    "Im Fall eines wirksamen Widerrufs erstatten wir alle Zahlungen innerhalb von vierzehn Tagen.",
    "Bitte verwenden Sie für die Rücksendung die beigefügte Versandmarke.",
    "Kein Widerrufsrecht besteht bei Waren, die nach Kundenwunsch angefertigt wurden.",
    "Die Kosten für die Rücksendung trägt die Kundin oder der Kunde.",
    # Gewährleistung
    "Es gelten die gesetzlichen Vorschriften über die Mängelhaftung.",
    "Gebrauchte Waren unterliegen einer Gewährleistungsfrist von einem Jahr ab Lieferung.",
    "Offensichtliche Mängel sind innerhalb von {few} Wochen nach Erhalt schriftlich anzuzeigen.",
    "Wir können nach unserer Wahl nachbessern oder Ersatz liefern.",
    "Schlägt die Nacherfüllung fehl, kann die Kundin oder der Kunde vom Vertrag zurücktreten "
    "oder den Preis mindern.",
    "Natürlicher Verschleiß und unsachgemäße Behandlung sind von der Gewährleistung ausgenommen.",
    "Für {product.acc} gewährt {org} zusätzlich eine freiwillige Garantie von {few} Jahren.",
    "Garantiezusagen lassen die gesetzlichen Rechte unberührt.",
    # Haftung
    "Unbeschränkt haften wir für Personenschäden.",
    "Eine weitergehende Haftung ist ausgeschlossen.",
    "Wir haften nicht für Verluste von Daten, soweit diese durch eine regelmäßige Sicherung "
    "vermeidbar gewesen wären.",
    "{org} übernimmt keine Haftung für mitgebrachte Gegenstände.",
    "Die Mieterin oder der Mieter haftet für alle Schäden, die während der Mietzeit "
    "{venue.loc} entstehen.",
    "Haftungsbeschränkungen gelten auch zugunsten unserer Mitarbeiterinnen und Mitarbeiter.",
    "Unberührt bleibt die Haftung bei Vorsatz und grober Fahrlässigkeit.",
    "Teilnehmende sind für ihre Garderobe selbst verantwortlich.",
    # Datenschutz
    "Wir speichern nur die Daten, die für die Abwicklung der Bestellung erforderlich sind.",
    "Eine Weitergabe an Dritte erfolgt nur, soweit dies für die Lieferung erforderlich ist.",
    "Auskunft über die gespeicherten Daten erteilt {person} unter {email}.",
    "Die Einwilligung in den Erhalt des Newsletters kann jederzeit widerrufen werden.",
    "Nach Ablauf der gesetzlichen Aufbewahrungsfristen werden die Daten gelöscht.",
    "Weitere Informationen zum Datenschutz finden sich unter {web}.",
    "Fotos, die während der Veranstaltung entstehen, werden nur mit Einwilligung der "
    "abgebildeten Personen veröffentlicht.",
    "Zugangsdaten zum Kundenportal sind geheim zu halten und vor dem Zugriff Dritter zu schützen.",
    # Eigentumsvorbehalt
    "Bis zur vollständigen Bezahlung darf die Ware nicht verpfändet oder als Sicherheit "
    "verwendet werden.",
    "Zugriffe Dritter auf die Vorbehaltsware sind uns unverzüglich mitzuteilen.",
    "Verhält sich die Kundin oder der Kunde vertragswidrig, dürfen wir die Ware zurücknehmen.",
    "Unternehmer dürfen die Vorbehaltsware im ordentlichen Geschäftsgang weiterverkaufen.",
    "Die aus dem Weiterverkauf entstehenden Forderungen tritt die Kundin oder der Kunde schon "
    "jetzt an uns ab.",
    # Schlussbestimmungen
    "Für alle Streitigkeiten aus diesem Vertrag gilt deutsches Recht.",
    "Erfüllungsort ist der Sitz von {org} in {city}.",
    "Die Vertragssprache ist Deutsch.",
    "An Verfahren zur außergerichtlichen Streitbeilegung nehmen wir nicht teil.",
    "Diese Fassung der Bedingungen gilt ab {month} {year}.",
    "Mündliche Änderungen sind nur wirksam, wenn sie in Textform bestätigt werden.",
    "Die Übertragung von Rechten aus diesem Vertrag bedarf unserer Zustimmung.",
    # Leistungsumfang
    "Der Umfang der Leistungen ergibt sich aus der jeweiligen Leistungsbeschreibung.",
    "Zusätzliche Leistungen werden gesondert nach Aufwand abgerechnet.",
    "Wir sind berechtigt, für einzelne Leistungen geeignete Subunternehmer einzusetzen.",
    "Der Zugang zum Kundenportal steht in der Regel rund um die Uhr zur Verfügung.",
    "Wartungsarbeiten am Kundenportal kündigen wir mindestens {few} Tage im Voraus an.",
    "Im Mietpreis für {venue.acc} sind Strom, Heizung und die Endreinigung enthalten.",
    "Die Mitgliedschaft berechtigt zur Nutzung aller Kurse am Standort {city}.",
    "Beratungsleistungen umfassen bis zu {count} Stunden im Monat.",
    # Laufzeit und Kündigung
    "Der Vertrag verlängert sich jeweils um ein Jahr, wenn er nicht fristgerecht gekündigt wird.",
    "Das Recht zur außerordentlichen Kündigung aus wichtigem Grund bleibt unberührt.",
    "Die Mitgliedschaft kann zum Ende eines jeden Quartals gekündigt werden.",
    "Nach Ablauf der Mindestlaufzeit ist eine Kündigung jederzeit mit einer Frist von einem "
    "Monat möglich.",
    "Kündigungen sind an {email} oder an die Anschrift von {org} zu richten.",
    "Mit dem Ende des Vertrags erlischt der Zugang zum Kundenportal.",
    "Bereits gezahlte Beiträge werden bei einer ordentlichen Kündigung nicht erstattet.",
    # Mitwirkungspflichten
    "Die Kundin oder der Kunde ist für die Richtigkeit der angegebenen Daten verantwortlich.",
    "Änderungen der Anschrift oder der Bankverbindung sind uns unverzüglich mitzuteilen.",
    "Verzögerungen durch fehlende Mitwirkung gehen nicht zu unseren Lasten.",
    "Die Mieterin oder der Mieter hat die Räume nach der Veranstaltung besenrein zu übergeben.",
    "Ansprechpartner auf Seiten der Kundin oder des Kunden sind uns vor Projektbeginn zu benennen.",
    "Einen Stromanschluss für Arbeiten vor Ort stellt die Kundin oder der Kunde bereit.",
    "Die Nutzerin oder der Nutzer verpflichtet sich, keine rechtswidrigen Inhalte hochzuladen.",
    # Anmeldung und Teilnahme
    "Die Teilnehmerzahl ist auf {count} Personen begrenzt.",
    "Anmeldungen sind schriftlich oder über das Formular auf {web} möglich.",
    "Nach Eingang der Anmeldung erhalten Sie eine Bestätigung per E-Mail.",
    "Wird die Mindestteilnehmerzahl nicht erreicht, kann die Veranstaltung abgesagt werden.",
    "Die Veranstaltung findet {venue.loc} statt, sofern nichts anderes angekündigt ist.",
    "Eine Teilnahmebescheinigung stellt {org} nach vollständiger Teilnahme aus.",
    "Kinder unter zwölf Jahren dürfen nur in Begleitung eines Erwachsenen teilnehmen.",
    "Ersatzteilnehmende können bis zum Beginn der Veranstaltung kostenfrei benannt werden.",
    "Einlass ist jeweils eine halbe Stunde vor Beginn.",
    # Stornierung
    "Stornierungen bedürfen der Textform und sind an {email} zu richten.",
    "Bei Absage weniger als {few} Tage vor Beginn wird der volle Betrag fällig.",
    "Sagen wir eine Veranstaltung ab, erstatten wir bereits gezahlte Beträge vollständig.",
    "Ein Anspruch auf Ersatz von Reise- und Übernachtungskosten besteht nicht.",
    "Maßgeblich für die Berechnung der Stornogebühr ist der Eingang der Absage bei {org}.",
    "Reservierungen für {venue.acc} können bis {few} Wochen vor dem Termin kostenfrei "
    "storniert werden.",
    "Statt einer Stornierung ist auch eine Umbuchung auf einen späteren Termin möglich.",
    # Nutzung von Räumen, Gutscheine
    "Gutscheine sind {count} Monate ab Ausstellung gültig.",
    "Hunde sind {venue.loc} nur an der Leine erlaubt.",
    "Die Nutzung des Kundenportals ist nur volljährigen Personen gestattet.",
    "Das Rauchen ist in allen Räumen untersagt.",
    "Ab 22 Uhr ist auf die Nachtruhe der Nachbarschaft Rücksicht zu nehmen.",
    "Schlüssel werden gegen Unterschrift bei {person} ausgegeben und sind nach Ende der "
    "Mietzeit zurückzugeben.",
)

# --------------------------------------------------------------------------
# Letters and memos
# --------------------------------------------------------------------------

LETTER_SUBJECTS: Final = (
    "Ihre Anfrage zu {obj.dat}",
    "Angebot für {obj.acc}",
    "Wartungsvertrag für die Heizungsanlage",
    "Terminbestätigung für {act.acc}",
    "Ihre Bestellung bei {org}",
    "Änderung unserer Öffnungszeiten",
    "Einladung zum Jahresgespräch",
    "Rückmeldung zum Projekt {codename}",
)

#: The first sentence after the salutation. It starts in lower case, because
#: after the comma of "Sehr geehrte Frau Weiß," a German letter goes on in
#: lower case; the letter builder must not capitalise it.
LETTER_OPENERS: Final = (
    "vielen Dank für Ihre Nachricht und das freundliche Gespräch.",
    "wie besprochen, erhalten Sie anbei unser Angebot für {obj.acc}.",
    "gern beantworten wir Ihre Fragen rund um {obj.acc}.",
    "heute möchten wir Sie über {act.acc} informieren.",
    "wir freuen uns sehr über Ihr Interesse an unserer Arbeit.",
)

LETTER_CLOSERS: Final = (
    "Für Rückfragen stehe ich Ihnen gern zur Verfügung.",
    "Wir freuen uns auf Ihre Rückmeldung.",
    "Bitte geben Sie uns kurz Bescheid, ob der Termin passt.",
    "Über eine baldige Antwort würden wir uns freuen.",
)

LETTER_CLOSINGS: Final = ("Mit freundlichen Grüßen", "Freundliche Grüße", "Viele Grüße")

#: The first names of :data:`.german.FIRST_NAMES` by the form of address that
#: fits them, so that a letter is never addressed to "Frau Günter".
WOMEN: Final = (
    "Jana",
    "Sophie",
    "Anneliese",
    "Zoë",
    "Małgorzata",
    "Léa",
    "Hannah",
    "Ayşe",
    "Ines",
    "Frauke",
    "Merle",
    "Nele",
)
MEN: Final = (
    "Lukas",
    "Mehmet",
    "Jörg",
    "Björn",
    "Jürgen",
    "Søren",
    "Malte",
    "Tobias",
    "Dragan",
    "Uwe",
    "Kai",
    "Günter",
)

#: Roles under a signature, worded so that they fit any name.
ROLES: Final = (
    "Einkauf und Logistik",
    "Kundenbetreuung",
    "Projektleitung",
    "Assistenz der Geschäftsführung",
    "Personalwesen",
    "Vertriebsleitung",
)

MEMO_TITLES: Final = (
    "Interne Mitteilung",
    "Aktennotiz",
    "Hausmitteilung",
    "Rundschreiben an alle Mitarbeitenden",
    "Interne Mitteilung zu {act.dat}",
)

MEMO_LABELS: Final = ("An:", "Von:", "Datum:", "Betreff:")

MEMO_RECIPIENTS: Final = (
    "Alle Mitarbeitenden",
    "Alle Mitarbeitenden am Standort {city}",
    "Abteilungsleitungen",
    "Geschäftsführung",
    "{team.nom}",
)

MEMO_SUBJECTS: Final = (
    "Neuregelung der Parkplätze",
    "{act.nom}",
    "Termine im {month}",
    "Änderungen beim Dienstplan",
    "Brandschutzübung am Standort {city}",
    "Umgang mit {obj.dat}",
)

# --------------------------------------------------------------------------
# Page headers and footers
# --------------------------------------------------------------------------

LEGAL_FORMS: Final = (("GmbH", 5), ("AG", 2), ("KG", 1), ("eG", 1))

STREETS: Final = (
    "Hafenstraße",
    "Lindenallee",
    "Am Mühlbach",
    "Bahnhofstraße",
    "Gartenweg",
    "Schillerplatz",
    "Industriestraße",
    "Kirchgasse",
    "Weidendamm",
    "Marktstraße",
    "Brückenstraße",
    "Sonnenhang",
)

DEPARTMENTS: Final = (
    "Abteilung Einkauf",
    "Personalabteilung",
    "Geschäftsführung",
    "Qualitätsmanagement",
    "Vertrieb Süd",
    "Buchhaltung",
    "Haustechnik",
    "Öffentlichkeitsarbeit",
)

#: Header and footer lines by role. ``{sender}`` is the document's own
#: organisation and ``{town}`` its seat; both are fixed per document.
REGION_LINES: Final = {
    "org": ("{sender}",),
    "address": ("{street} {house} · {postcode} {town}", "{street} {house}, {postcode} {town}"),
    "org_address": ("{sender} · {street} {house} · {postcode} {town}",),
    "contact": ("E-Mail: {email}", "{email} · {web}", "Kontakt: {email}"),
    "classification": (
        "Vertraulich",
        "Intern",
        "Nur für den internen Gebrauch",
        "Entwurf",
        "Entwurf – nicht zur Weitergabe",
        "Vertraulich – bitte nicht weiterleiten",
    ),
    "department": ("{department}",),
    "org_department": ("{sender} – {department}",),
    "status": (
        "Stand: {month} {year}",
        "Version {version}",
        "Fassung vom {day_date}",
        "Gültig ab {month} {year}",
        "Entwurf vom {day_date}",
    ),
    "project": ("Projekt {codename}", "Projekt „{codename}“"),
    "series": (
        "Monatsbericht {month} {year}",
        "Hausmitteilung",
        "Rundschreiben {year}",
        "Protokolle {year}",
        "Quartalsbericht {quarter}",
    ),
    "registration": (
        "Sitz der Gesellschaft: {town}",
        "Geschäftsführung: {person}",
        "Registergericht {town}",
    ),
}


# --------------------------------------------------------------------------
# Slot providers
# --------------------------------------------------------------------------


def day_date(rng: Rng) -> str:
    """A full date as written in running text ("3. März 2026")."""
    space = NBSP if rng.chance(0.4) else " "
    return f"{rng.randint(1, 28)}.{space}{rng.choice(german.MONTHS)} {german.year(rng)}"


def author(rng: Rng) -> str:
    """An author as cited in a bibliography: surname first."""
    return f"{rng.choice(german.SURNAMES)}, {rng.choice(german.FIRST_NAMES)}"


def legal_form(rng: Rng) -> str:
    return rng.weighted_choice(LEGAL_FORMS)


def street(rng: Rng) -> str:
    return rng.choice(STREETS)


def house_number(rng: Rng) -> str:
    number = str(rng.randint(1, 140))
    return f"{number}{rng.choice('abc')}" if rng.chance(0.15) else number


def postcode(rng: Rng) -> str:
    return str(rng.randint(10000, 99999))


def department(rng: Rng) -> str:
    return rng.choice(DEPARTMENTS)


def recipient(rng: Rng) -> tuple[tuple[str, ...], str]:
    """The address block of a letter and the salutation that goes with it."""
    street_line = f"{street(rng)} {house_number(rng)}"
    town_line = f"{postcode(rng)} {rng.choice(german.CITIES)}"
    kind = rng.weighted_choice([("woman", 3), ("man", 3), ("company", 3), ("team", 1)])
    surname = rng.choice(german.SURNAMES)
    if kind == "woman":
        name = f"Frau {rng.choice(WOMEN)} {surname}"
        return (name, street_line, town_line), f"Sehr geehrte Frau {surname},"
    if kind == "man":
        name = f"Herrn {rng.choice(MEN)} {surname}"
        return (name, street_line, town_line), f"Sehr geehrter Herr {surname},"
    company = f"{rng.choice(german.ORGANISATIONS)} {legal_form(rng)}"
    if kind == "team":
        return (company, street_line, town_line), "Liebe Kolleginnen und Kollegen,"
    return (company, street_line, town_line), "Sehr geehrte Damen und Herren,"


def signatory(rng: Rng) -> tuple[str, str]:
    """The name and role under a letter's closing."""
    return f"{rng.choice(german.FIRST_NAMES)} {rng.choice(german.SURNAMES)}", rng.choice(ROLES)
