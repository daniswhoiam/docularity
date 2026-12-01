"""German text pool: sentence templates, slot vocabularies and slot providers.

All sentences are original. Templates are written so that every filled
sentence is grammatical:

* noun-phrase slots carry their article and are given in every case the
  templates use (``{obj.nom}``, ``{obj.acc}``, ``{obj.dat}``); all of them are
  singular, so verb agreement never depends on the slot;
* prepositions that contract with a masculine or neuter dative article
  (``zu``, ``bei``, ``von``, ``an``, ``in``) never precede a noun-phrase slot;
  place phrases come ready-made (``{venue.loc}``: "im Rathaus");
* date slots are complete, tense-neutral adverbials ("am Montag"), never
  preceded by a preposition;
* names and company names are used without an article, so they never decline.
"""

from __future__ import annotations

from typing import Final, NamedTuple

from docularity.corpus.content.stress import (
    DE_GUILLEMETS,
    DE_LOW_HIGH_QUOTES,
    EN_DASH,
    NBSP,
    NNBSP,
    number_unit_space,
)
from docularity.rng import Rng


class Np(NamedTuple):
    """A singular German noun phrase in the cases the templates use."""

    nom: str
    acc: str
    dat: str


class Venue(NamedTuple):
    """A place, with a ready-made locative phrase ("im Rathaus")."""

    nom: str
    acc: str
    dat: str
    loc: str


FIRST_NAMES: Final = (
    "Jana",
    "Lukas",
    "Mehmet",
    "Sophie",
    "Jörg",
    "Björn",
    "Anneliese",
    "Jürgen",
    "Zoë",
    "Małgorzata",
    "Léa",
    "Søren",
    "Malte",
    "Hannah",
    "Tobias",
    "Ayşe",
    "Dragan",
    "Ines",
    "Uwe",
    "Frauke",
    "Kai",
    "Merle",
    "Günter",
    "Nele",
)

SURNAMES: Final = (
    "Köhler",
    "Weiß",
    "Müller",
    "Schröder",
    "Groß",
    "Böhm",
    "Krüger",
    "Jäger",
    "Strauß",
    "Schäfer",
    "Hoffmann",
    "Neumann",
    "Becker",
    "Wagner",
    "Yılmaz",
    "Nowak",
    "Petrović",
    "Öztürk",
    "Lindqvist",
    "Brandt",
    "Seidel",
    "Fuchs",
    "Kaya",
    "Haas",
)

ACADEMIC_TITLES: Final = ("Dr.", "Prof.", "Prof. Dr.")
#: Only forms of address that do not decline: "Herr" would need "Herrn" after
#: "laut", "von", "an" or "bei", and person slots carry no case.
FORMS_OF_ADDRESS: Final = ("Frau",)

ORGANISATIONS: Final = (
    "Brenner Logistik",
    "Hausmann Bau",
    "Kranich Software",
    "Hollerbach Medizintechnik",
    "Grünfeld Gartenbau",
    "Ebert Innenausbau",
    "Schäfer Druck",
    "Lindner Elektrotechnik",
    "Özdemir Reisen",
    "Nowak Haustechnik",
    "Böhm Verpackung",
    "Seeblick Hotels",
)

CITIES: Final = (
    "Freiburg",
    "Kassel",
    "Lüneburg",
    "Görlitz",
    "Würzburg",
    "Gießen",
    "Fürth",
    "Münster",
    "Lübeck",
    "Düsseldorf",
    "Bremen",
    "Rostock",
    "Passau",
    "Jena",
    "Konstanz",
    "Bamberg",
    "Tübingen",
    "Osnabrück",
    "Saarbrücken",
    "Zwickau",
)

WEEKDAYS: Final = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag")

MONTHS: Final = (
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
)

SEASONS: Final = ("Frühling", "Sommer", "Herbst", "Winter")

TEAMS: Final = (
    Np("das Vertriebsteam", "das Vertriebsteam", "dem Vertriebsteam"),
    Np("die Buchhaltung", "die Buchhaltung", "der Buchhaltung"),
    Np("der Betriebsrat", "den Betriebsrat", "dem Betriebsrat"),
    Np("die Projektgruppe", "die Projektgruppe", "der Projektgruppe"),
    Np("das Redaktionsteam", "das Redaktionsteam", "dem Redaktionsteam"),
    Np("die IT-Abteilung", "die IT-Abteilung", "der IT-Abteilung"),
    Np("der Einkauf", "den Einkauf", "dem Einkauf"),
    Np("das Lagerteam", "das Lagerteam", "dem Lagerteam"),
    Np("der Kundenservice", "den Kundenservice", "dem Kundenservice"),
    Np(
        "die Arbeitsgruppe Nachhaltigkeit",
        "die Arbeitsgruppe Nachhaltigkeit",
        "der Arbeitsgruppe Nachhaltigkeit",
    ),
    Np("das Organisationskomitee", "das Organisationskomitee", "dem Organisationskomitee"),
)

OBJECTS: Final = (
    Np(
        "der Drucker im zweiten Stock",
        "den Drucker im zweiten Stock",
        "dem Drucker im zweiten Stock",
    ),
    Np("die Kaffeemaschine", "die Kaffeemaschine", "der Kaffeemaschine"),
    Np("das Lagerregal", "das Lagerregal", "dem Lagerregal"),
    Np("der Förderantrag", "den Förderantrag", "dem Förderantrag"),
    Np(
        "die Präsentation für die Messe",
        "die Präsentation für die Messe",
        "der Präsentation für die Messe",
    ),
    Np(
        "das Angebot von letzter Woche",
        "das Angebot von letzter Woche",
        "dem Angebot von letzter Woche",
    ),
    Np("der Wartungsvertrag", "den Wartungsvertrag", "dem Wartungsvertrag"),
    Np("das Schulungshandbuch", "das Schulungshandbuch", "dem Schulungshandbuch"),
    Np("die Heizungsanlage", "die Heizungsanlage", "der Heizungsanlage"),
    Np("das Kundenportal", "das Kundenportal", "dem Kundenportal"),
    Np("die Lieferung aus Hamburg", "die Lieferung aus Hamburg", "der Lieferung aus Hamburg"),
    Np("der Abschlussbericht", "den Abschlussbericht", "dem Abschlussbericht"),
    Np("die Rechnung für März", "die Rechnung für März", "der Rechnung für März"),
    Np("das Firmenlogo", "das Firmenlogo", "dem Firmenlogo"),
    Np("die Brandschutzübung", "die Brandschutzübung", "der Brandschutzübung"),
    Np("der Umbau im Erdgeschoss", "den Umbau im Erdgeschoss", "dem Umbau im Erdgeschoss"),
    Np("der Dienstplan für Juli", "den Dienstplan für Juli", "dem Dienstplan für Juli"),
    Np("die Sitzordnung", "die Sitzordnung", "der Sitzordnung"),
    Np("der Frühjahrskatalog", "den Frühjahrskatalog", "dem Frühjahrskatalog"),
    Np("die Inventurliste", "die Inventurliste", "der Inventurliste"),
    Np("die Datenschutzerklärung", "die Datenschutzerklärung", "der Datenschutzerklärung"),
    Np("der Schlüsselkasten", "den Schlüsselkasten", "dem Schlüsselkasten"),
    Np("das Größenraster", "das Größenraster", "dem Größenraster"),
)

ACTIVITIES: Final = (
    Np("die Inventur", "die Inventur", "der Inventur"),
    Np(
        "die Umstellung auf das neue Kassensystem",
        "die Umstellung auf das neue Kassensystem",
        "der Umstellung auf das neue Kassensystem",
    ),
    Np("die Planung des Sommerfests", "die Planung des Sommerfests", "der Planung des Sommerfests"),
    Np("die Auswertung der Umfrage", "die Auswertung der Umfrage", "der Auswertung der Umfrage"),
    Np("der Umzug in das neue Büro", "den Umzug in das neue Büro", "dem Umzug in das neue Büro"),
    Np("die Prüfung der Belege", "die Prüfung der Belege", "der Prüfung der Belege"),
    Np("die Vorbereitung der Messe", "die Vorbereitung der Messe", "der Vorbereitung der Messe"),
    Np(
        "die Renovierung des Treppenhauses",
        "die Renovierung des Treppenhauses",
        "der Renovierung des Treppenhauses",
    ),
    Np(
        "die Überarbeitung der Website",
        "die Überarbeitung der Website",
        "der Überarbeitung der Website",
    ),
    Np(
        "der Test des Notstromaggregats",
        "den Test des Notstromaggregats",
        "dem Test des Notstromaggregats",
    ),
    Np("das Aufräumen des Archivs", "das Aufräumen des Archivs", "dem Aufräumen des Archivs"),
    Np(
        "die Einarbeitung der neuen Kolleginnen und Kollegen",
        "die Einarbeitung der neuen Kolleginnen und Kollegen",
        "der Einarbeitung der neuen Kolleginnen und Kollegen",
    ),
)

VENUES: Final = (
    Venue("das Rathaus", "das Rathaus", "dem Rathaus", "im Rathaus"),
    Venue("die Stadthalle", "die Stadthalle", "der Stadthalle", "in der Stadthalle"),
    Venue("der Bahnhof", "den Bahnhof", "dem Bahnhof", "am Bahnhof"),
    Venue(
        "das Gemeindezentrum", "das Gemeindezentrum", "dem Gemeindezentrum", "im Gemeindezentrum"
    ),
    Venue(
        "die Stadtbibliothek",
        "die Stadtbibliothek",
        "der Stadtbibliothek",
        "in der Stadtbibliothek",
    ),
    Venue("der Marktplatz", "den Marktplatz", "dem Marktplatz", "auf dem Marktplatz"),
    Venue(
        "die Grundschule am Park",
        "die Grundschule am Park",
        "der Grundschule am Park",
        "in der Grundschule am Park",
    ),
    Venue("das Hallenbad", "das Hallenbad", "dem Hallenbad", "im Hallenbad"),
    Venue("der Sportplatz", "den Sportplatz", "dem Sportplatz", "auf dem Sportplatz"),
    Venue(
        "die Volkshochschule",
        "die Volkshochschule",
        "der Volkshochschule",
        "in der Volkshochschule",
    ),
    Venue("das Bürgerhaus Süd", "das Bürgerhaus Süd", "dem Bürgerhaus Süd", "im Bürgerhaus Süd"),
    Venue("der Kirchplatz", "den Kirchplatz", "dem Kirchplatz", "auf dem Kirchplatz"),
)

DISHES: Final = (
    Np("der Apfelkuchen", "den Apfelkuchen", "dem Apfelkuchen"),
    Np("die Kürbissuppe", "die Kürbissuppe", "der Kürbissuppe"),
    Np("das Linsencurry", "das Linsencurry", "dem Linsencurry"),
    Np("der Kartoffelsalat", "den Kartoffelsalat", "dem Kartoffelsalat"),
    Np("die Gemüselasagne", "die Gemüselasagne", "der Gemüselasagne"),
    Np("das Pilzrisotto", "das Pilzrisotto", "dem Pilzrisotto"),
    Np("der Zwetschgenkuchen", "den Zwetschgenkuchen", "dem Zwetschgenkuchen"),
    Np("die Quarkspeise mit Beeren", "die Quarkspeise mit Beeren", "der Quarkspeise mit Beeren"),
    Np("der Flammkuchen", "den Flammkuchen", "dem Flammkuchen"),
    Np("das Bananenbrot", "das Bananenbrot", "dem Bananenbrot"),
)

#: Products carry a type designation ("AK 18") or a plain descriptive name, never
#: a word that is, or sounds like, a real brand (ADR 0024).
PRODUCTS: Final = (
    Np(
        "der Wanderrucksack Trekking 30",
        "den Wanderrucksack Trekking 30",
        "dem Wanderrucksack Trekking 30",
    ),
    Np("die Stehlampe Lumo", "die Stehlampe Lumo", "der Stehlampe Lumo"),
    Np("das Fahrradschloss BS 3", "das Fahrradschloss BS 3", "dem Fahrradschloss BS 3"),
    Np("der Wasserkocher Aqua 2", "den Wasserkocher Aqua 2", "dem Wasserkocher Aqua 2"),
    Np("die Funkuhr FU 7", "die Funkuhr FU 7", "der Funkuhr FU 7"),
    Np("das Notizbuch Atlas", "das Notizbuch Atlas", "dem Notizbuch Atlas"),
    Np("die Gartenbank Sommerwiese", "die Gartenbank Sommerwiese", "der Gartenbank Sommerwiese"),
    Np("der Akkuschrauber AK 18", "den Akkuschrauber AK 18", "dem Akkuschrauber AK 18"),
    Np("die Thermoskanne Isola", "die Thermoskanne Isola", "der Thermoskanne Isola"),
    Np("das Kinderfahrrad Flitzer", "das Kinderfahrrad Flitzer", "dem Kinderfahrrad Flitzer"),
)

CODENAMES: Final = ("Nordlicht", "Kompass", "Seeblick", "Leuchtturm", "Ahorn", "Brückenschlag")

QUOTED_VERDICTS: Final = (
    "ein voller Erfolg",
    "ein kleines Wunder",
    "besser als erwartet",
    "jeden Cent wert",
    "noch ausbaufähig",
    "ein guter Anfang",
    "überraschend unkompliziert",
    "eine echte Erleichterung",
)

QUOTED_HEADLINES: Final = (
    "Neue Bänke für den Stadtpark",
    "Bürgerbus fährt künftig öfter",
    "Rekordbesuch beim Sommerfest",
    "Straßenfest kehrt zurück",
    "Bibliothek verlängert die Öffnungszeiten",
    "Mehr Platz für Fahrräder am Bahnhof",
)

COUNT_WORDS: Final = (
    "zwei",
    "drei",
    "vier",
    "fünf",
    "sechs",
    "sieben",
    "acht",
    "neun",
    "zehn",
    "elf",
    "zwölf",
)

QUANTITY_UNITS: Final = ("kg", "Kilogramm", "Liter", "Kartons", "Paletten", "Stück", "Meter")

#: Words that occur only in German text of this generator. Used to tell the
#: language of a finished paragraph; words that are also English words
#: (``in``, ``an``, ``am``, ``also``, ``was``, ``will``, ``hat``) are left out
#: on purpose.
FUNCTION_WORDS: Final = (
    "der",
    "die",
    "das",
    "den",
    "dem",
    "des",
    "und",
    "ist",
    "sind",
    "nicht",
    "mit",
    "für",
    "auf",
    "wir",
    "sich",
    "ein",
    "eine",
    "einen",
    "einem",
    "einer",
    "im",
    "zum",
    "zur",
    "vom",
    "beim",
    "aus",
    "bei",
    "nach",
    "von",
    "über",
    "unter",
    "wird",
    "werden",
    "wurde",
    "wurden",
    "haben",
    "auch",
    "noch",
    "schon",
    "sehr",
    "nur",
    "oder",
    "aber",
    "dass",
    "wenn",
    "weil",
    "als",
    "wie",
    "sie",
    "es",
    "uns",
    "unser",
    "diese",
    "dieser",
    "dieses",
    "kein",
    "keine",
    "gibt",
    "bis",
    "durch",
    "ohne",
    "gegen",
    "jetzt",
    "heute",
    "zu",
    "vor",
    "um",
    "ab",
    "etwa",
    "rund",
    "weiterhin",
    "bitte",
)

TEMPLATES: Final = (
    # Reports
    "{team.nom} hat {date} den Bericht über {act.acc} vorgelegt.",
    "Laut {person} liegen die Kosten für {obj.acc} bei rund {money}.",
    "Im vergangenen Quartal stieg der Umsatz von {org} um {pct} Prozent.",
    "Die Zahlen aus {city} zeigen, dass sich {act.nom} gelohnt hat.",
    "Für {obj.acc} sind im Haushalt {year} insgesamt {money} vorgesehen.",
    "Der größte Posten im Budget ist weiterhin {obj.nom}.",
    "{person} weist darauf hin, dass die Abrechnung {date} vollständig sein muss.",
    "Insgesamt wurden {qty} Material an {org} geliefert.",
    "Die Auswertung zeigt einen Rückgang der Reklamationen um {pct} Prozent.",
    "{team.nom} schätzt, dass {act.nom} zu etwa {pct} Prozent abgeschlossen ist.",
    "Mehrkosten entstehen vor allem durch {obj.acc}, der Rest bleibt im Rahmen.",
    "Die Geschäftsführung bedankt sich bei allen, die sich für {act.acc} eingesetzt haben.",
    "Gemäß {para} der Hausordnung müssen die Notausgänge jederzeit frei bleiben.",
    "Die vollständige Übersicht steht in der Anlage auf den Seiten {page_range}.",
    "Nach Abzug aller Gebühren bleibt für {year} ein Überschuss von {money}.",
    "Die Mieterhöhung nach {para} des Vertrags wurde fristgerecht angekündigt.",
    # Meeting notes
    "An der Sitzung {date} nahmen {count} Personen teil, darunter {person} und {person2}.",
    "{person} eröffnet die Sitzung um {time} und begrüßt alle Anwesenden.",
    "Der erste Tagesordnungspunkt betrifft {act.acc}.",
    "{person2} berichtet kurz über den Stand bei {org}.",
    "Es wird vereinbart, dass {team.nom} bis zur nächsten Sitzung einen Vorschlag erarbeitet.",
    "Über {obj.acc} wurde noch nicht entschieden, das Thema wird vertagt.",
    "Die Frage nach {obj.dat} soll {person} mit {org} klären.",
    "Einwände gegen das Protokoll der letzten Sitzung gab es keine.",
    "Die nächste Sitzung findet {date} um {time} statt.",
    "Bis dahin prüft {team.nom}, ob {obj.nom} rechtzeitig verfügbar ist.",
    "{person} schlägt vor, {act.acc} auf den Herbst zu verschieben.",
    "Der Vorschlag wird mit großer Mehrheit angenommen.",
    "Offen bleibt, wer sich künftig um {obj.acc} kümmert.",
    "Die Sitzung endet um {time} mit einem Dank an {person}.",
    "Wie’s weitergeht, entscheidet {team.nom} {date}.",
    "Für das Protokoll: {person} und {person2} übernehmen die Vertretung im {month}.",
    # Project updates
    "Das Projekt {codename} liegt nach Einschätzung von {person} im Zeitplan.",
    "Für {act.acc} brauchen wir voraussichtlich noch {few} Wochen.",
    "Der Prototyp wurde {date} in {city} vorgestellt und kam gut an.",
    "Die größte Hürde war bisher {obj.nom}, inzwischen läuft es aber deutlich besser.",
    "{team.nom} testet derzeit {obj.acc} unter realen Bedingungen.",
    "Kritisch ist nur noch die Abstimmung mit {org}.",
    "Wir rechnen damit, dass {act.nom} {date} abgeschlossen ist.",
    "Das neue Layout – entworfen von {person} – geht {date} online.",
    "Rückmeldungen zum Entwurf bitte direkt an {person} schicken.",
    "Nach der Umstellung läuft das Kundenportal spürbar schneller als zuvor.",
    "Im Testlauf mit {count} Teilnehmenden traten keine größeren Fehler auf.",
    "{person} nannte das Ergebnis {quote}.",
    "Ein Risiko sehen wir weiterhin in den Lieferzeiten für {obj.acc}.",
    "Der Meilenstein für das Projekt {codename} wurde um {few} Wochen verschoben.",
    "Die Schnittstelle zu {org} ist fertig, es fehlen nur noch die Tests.",
    "Ehrlich gesagt hatten wir mit deutlich mehr Aufwand gerechnet.",
    # Travel
    "Die Fahrt von {city} nach {city2} dauerte mit dem Zug gut {few} Stunden.",
    "In {city} übernachteten wir in einem kleinen Gästehaus direkt am Fluss.",
    "Der Treffpunkt für die Gruppe ist {date} um {time} {venue.loc}.",
    "Wer mit dem Fahrrad anreist, findet Stellplätze vor {venue.dat}.",
    "Unterwegs gab es Kaffee und Brezeln, und die Stimmung war bestens.",
    "Die Altstadt von {city} lässt sich gut zu Fuß erkunden.",
    "Am Abend aßen wir {dish.acc} in einem Lokal gleich neben dem Marktplatz.",
    "Wegen einer Baustelle hielt der Zug nicht in {city2}, sondern fuhr ohne Halt weiter.",
    "Für die Rückfahrt empfiehlt {person}, die Plätze frühzeitig zu reservieren.",
    "Die Wanderung war {distance} lang und führte durch Wiesen und Wälder.",
    "Das Wetter in {city} war wechselhaft, aber selten wirklich unangenehm.",
    "Der Ausflug nach {city2} lohnt sich schon wegen der Aussicht vom Schlossberg.",
    "Die Fähre legt im {season} nur zweimal am Tag ab, also lieber früh da sein.",
    # Recipes
    "Für {dish.acc} braucht man {gram} Mehl, {few} Eier und eine Prise Salz.",
    "Die Butter in einem Topf schmelzen und den Zucker unterrühren.",
    "Den Teig etwa {count} Minuten ruhen lassen, bevor er ausgerollt wird.",
    f"Im vorgeheizten Ofen bei 180{NBSP}°C rund 35 Minuten backen.",
    "Wer es würziger mag, gibt eine Messerspitze Muskatnuss dazu.",
    "{dish.nom} schmeckt am besten frisch und noch leicht warm.",
    "Übrig gebliebene Reste halten sich im Kühlschrank etwa zwei Tage.",
    "Das Rezept für {dish.acc} stammt von {person} und wird seit Jahren für Familienfeste gekocht.",
    "Zum Schluss die Kräuter grob hacken und über das Gericht streuen.",
    "Statt Sahne eignet sich auch Haferdrink, das Ergebnis ist dann etwas leichter.",
    "Die Äpfel schälen, entkernen und in dünne Spalten schneiden.",
    # Product descriptions
    "{product.nom} ist ab sofort in drei Farben erhältlich.",
    "{product.nom} wiegt nur {light} und lässt sich leicht verstauen.",
    "Das Gehäuse besteht aus recyceltem Kunststoff und ist spritzwassergeschützt.",
    "Zum Lieferumfang gehören ein Ladekabel und eine Kurzanleitung.",
    "Der Preis für {product.acc} liegt bei {money}.",
    "Kundinnen und Kunden loben vor allem die einfache Bedienung.",
    "Die Garantie beträgt zwei Jahre, Ersatzteile gibt es mindestens fünf Jahre lang.",
    "Für {product.acc} gibt es jetzt auch eine passende Schutzhülle.",
    "Laut Testbericht ist {product.nom} {quote}.",
    "Die Größe lässt sich über zwei Schnallen stufenlos anpassen.",
    # Local news
    "Die Stadt {city} lädt {date} zum Tag der offenen Tür {venue.loc} ein.",
    "Der Gemeinderat hat beschlossen, {obj.acc} noch einmal zu überprüfen.",
    "Ab sofort fährt der Bürgerbus auch am Wochenende.",
    "Rund {crowd} Freiwillige halfen beim Frühjahrsputz {venue.loc}.",
    "Die Bürgermeisterin dankte allen Helferinnen und Helfern für ihren Einsatz.",
    "Die Lokalzeitung titelte {headline}.",
    "Wegen Bauarbeiten bleibt die Straße zwischen Bahnhof und Rathaus {date} gesperrt.",
    f"Die Bibliothek ist Montag{EN_DASH}Freitag von 10 bis 18 Uhr geöffnet.",
    "Beim Sommerfest {venue.loc} kamen mehrere hundert Gäste zusammen.",
    "Der Wochenmarkt zieht {date} vorübergehend vor {venue.acc} um.",
    "Ein Sprecher von {org} bestätigte die Pläne auf Nachfrage.",
    "Die Anwohnerinnen und Anwohner können ihre Fragen {date} {venue.loc} stellen.",
    "Der Eintritt ist frei, um eine Spende wird gebeten.",
    "Für Kinder gibt es ein eigenes Programm mit Basteln und Vorlesen.",
    "Die Fußgängerzone wird ab {month} schrittweise neu gepflastert.",
    # Miscellaneous, with typographic details
    f"Die Kartons sind z.{NNBSP}B. für Ordner und Hefter groß genug.",
    "Das heißt: Wer zuerst kommt, bekommt die besten Plätze …",
    f"Die Maßnahmen greifen schneller als gedacht, d.{NNBSP}h. wir können früher starten.",
    "Bitte beachtet, dass der Parkplatz hinter dem Gebäude ab {time} geschlossen ist.",
    "Am Ende blieb nur eine Frage offen: Wer bringt den Kuchen mit?",
    "Außerdem müssen die Schlüssel für das Lager bei {person} abgeholt werden.",
    "Herzliche Grüße aus {city} an alle, die diesmal nicht dabei sein konnten.",
    "Schließlich einigten sich alle auf einen Kompromiss, der für beide Seiten tragbar ist.",
    "Und dann … fiel ausgerechnet am Abend der Strom aus.",
)

#: Sentences with Markdown-significant characters as literal text. They are
#: drawn instead of a regular template for about one sentence in forty.
MARKDOWN_TEMPLATES: Final = (
    "In der Tabelle steht die Formel 5 * 3 = 15, nicht 5 * 3 = 18.",
    "Die Spalte heißt im Export jetzt kunden_nummer statt Kundennummer.",
    "Das Problem ist im Ticket #42 beschrieben und wurde {date} behoben.",
    "Auf dem Schild steht weiterhin der alte Name A & B Haustechnik.",
    "Laut Prüfregel muss x < y gelten, sonst wird der Datensatz abgelehnt.",
    "Die Vorlage liegt unter C:\\Vorlagen\\Protokoll_2025.docx auf dem Server.",
    "Im Schreiben steht wörtlich „Die Heitzung [sic] wird überprüft“.",
    "Die Auslastung der Halle lag zeitweise bei 100 % und mehr.",
    "Bis zur Haltestelle sind es ~300 Meter, also nur ein kurzer Fußweg.",
    "Der Befehl `make test` läuft inzwischen ohne Fehler durch.",
    "Die Kategorie heißt intern *Sonderposten* und wird gesondert gebucht.",
    "Die Zwischensumme ergibt sich aus Menge * Einzelpreis.",
)

SECTION_TITLES: Final = (
    "Ausgangslage",
    "Ergebnisse im Überblick",
    "Nächste Schritte",
    "Offene Fragen",
    "Budget und Zeitplan",
    "Rückblick",
    "Zutaten",
    "Zubereitung",
    "Anreise und Unterkunft",
    "Stimmen aus {city}",
    "Technische Details",
    "Fazit",
    "Maßnahmen für {year}",
    "Termine und Fristen",
    "Was gut lief",
    "Was wir ändern wollen",
    "Hinweise zur Anmeldung",
    "Ausblick auf den {month}",
    "Kosten im Überblick",
    "Rückfragen an {titled}",
)

TITLE_TEMPLATES: Final = (
    "Quartalsbericht {quarter} – {org}",
    "Protokoll der Teamsitzung",
    "Reisebericht: {city} im {season}",
    "Rezept für {dish.acc}",
    "Neu im Sortiment: {product.nom}",
    "Neues aus {city}",
    "Projekt {codename}: Zwischenstand im {month}",
    "Gespräch mit {titled}",
    "Jahresrückblick {year}",
    "Einladung zum Sommerfest {venue.loc}",
    "Projekt „{codename}“ – Abschlussbericht",
)


# --------------------------------------------------------------------------
# Slot providers
# --------------------------------------------------------------------------


def _group_thousands(value: int, rng: Rng) -> str:
    digits = str(value)
    if value < 1000:
        return digits
    separator = rng.weighted_choice([(".", 3), (NNBSP, 1)])
    groups: list[str] = []
    while digits:
        groups.insert(0, digits[-3:])
        digits = digits[:-3]
    return separator.join(groups)


def person(rng: Rng) -> str:
    kind = rng.weighted_choice([("name", 72), ("title", 16), ("address", 12)])
    if kind == "name":
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(SURNAMES)}"
    if kind == "title":
        return titled(rng)
    return f"{rng.choice(FORMS_OF_ADDRESS)} {rng.choice(SURNAMES)}"


def titled(rng: Rng) -> str:
    space = NBSP if rng.chance(0.8) else " "
    title = rng.choice(ACADEMIC_TITLES).replace(" ", space)
    return f"{title}{space}{rng.choice(SURNAMES)}"


def date(rng: Rng) -> str:
    month = rng.choice(MONTHS)
    kind = rng.weighted_choice([("weekday", 4), ("day", 4), ("part", 3), ("month", 1)])
    if kind == "weekday":
        return f"am {rng.choice(WEEKDAYS)}"
    if kind == "day":
        space = NBSP if rng.chance(0.4) else " "
        return f"am {rng.randint(1, 28)}.{space}{month}"
    if kind == "part":
        return f"{rng.choice(('Anfang', 'Mitte', 'Ende'))} {month}"
    return f"im {month}"


def time(rng: Rng) -> str:
    hour = rng.randint(7, 20)
    minute = rng.choice((0, 15, 30, 45))
    space = number_unit_space(rng)
    if minute == 0 and rng.chance(0.5):
        return f"{hour}{space}Uhr"
    return f"{hour}:{minute:02d}{space}Uhr"


def quantity(rng: Rng) -> str:
    return f"{rng.randint(2, 480)}{number_unit_space(rng)}{rng.choice(QUANTITY_UNITS)}"


def grams(rng: Rng) -> str:
    amount = rng.choice((100, 125, 150, 200, 250, 300, 400, 500))
    unit = rng.weighted_choice([("g", 3), ("Gramm", 1)])
    return f"{amount}{number_unit_space(rng)}{unit}"


def light_weight(rng: Rng) -> str:
    if rng.chance(0.6):
        return f"{rng.randint(6, 19) * 50}{number_unit_space(rng)}g"
    return f"{rng.randint(1, 3)},{rng.randint(1, 9)}{number_unit_space(rng)}kg"


def distance(rng: Rng) -> str:
    if rng.chance(0.5):
        return f"{rng.randint(4, 24)}{number_unit_space(rng)}km"
    return f"{rng.randint(4, 18)},5 Kilometer"


def money(rng: Rng) -> str:
    amount = _group_thousands(rng.randint(12, 4800) * 10, rng)
    currency = rng.weighted_choice([("Euro", 3), ("€", 2)])
    return f"{amount}{number_unit_space(rng)}{currency}"


def count(rng: Rng) -> str:
    value = rng.randint(2, 40)
    if value <= 12 and rng.chance(0.5):
        return COUNT_WORDS[value - 2]
    return str(value)


def few(rng: Rng) -> str:
    value = rng.randint(2, 6)
    return COUNT_WORDS[value - 2] if rng.chance(0.5) else str(value)


def crowd(rng: Rng) -> str:
    return str(rng.randint(3, 50) * 5)


def percent(rng: Rng) -> str:
    if rng.chance(0.3):
        return f"{rng.randint(1, 19)},{rng.randint(1, 9)}"
    return str(rng.randint(2, 60))


def year(rng: Rng) -> str:
    return str(rng.randint(2019, 2027))


def quarter(rng: Rng) -> str:
    space = NBSP if rng.chance(0.6) else " "
    return f"Q{rng.randint(1, 4)}{space}{year(rng)}"


def section(rng: Rng) -> str:
    space = NBSP if rng.chance(0.85) else " "
    return f"§{space}{rng.randint(2, 28)}"


def page_range(rng: Rng) -> str:
    start = rng.randint(3, 40)
    return f"{start}{EN_DASH}{start + rng.randint(2, 12)}"


def _quoted(rng: Rng, phrase: str) -> str:
    opening, closing = rng.weighted_choice([(DE_LOW_HIGH_QUOTES, 2), (DE_GUILLEMETS, 1)])
    return f"{opening}{phrase}{closing}"


def quote(rng: Rng) -> str:
    return _quoted(rng, rng.choice(QUOTED_VERDICTS))


def headline(rng: Rng) -> str:
    return _quoted(rng, rng.choice(QUOTED_HEADLINES))
