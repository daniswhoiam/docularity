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
)

ADDENDA: Final = (
    "Die Angaben wurden {date} aktualisiert.",
    "Ergänzende Unterlagen sind bei {person} erhältlich.",
    "Rückfragen beantwortet {person}.",
    "Eine frühere Fassung dieser Angabe war fehlerhaft.",
    "Die Berechnung folgt dem Verfahren aus dem Vorjahr.",
    "Die Werte für {city} werden nachgereicht.",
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
