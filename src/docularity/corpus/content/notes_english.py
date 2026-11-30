"""English text for footnotes, page headers and footers, letters, memos and terms.

All text is original, written for docularity and MIT-licensed like the rest of
the generator. Templates use the slots of the English sentence pool
(:mod:`.english`) plus the ones defined here. As there, every noun phrase is
singular, so verb agreement never depends on what a slot draws.

Footnote templates never start with a digit or a sign: the reference mark in
front of a footnote comes from the word processor, so a footnote that started
with "1" or "*" would look like it carried a typed mark.
"""

from __future__ import annotations

from typing import Final

from docularity.corpus.content import english
from docularity.corpus.content.stress import APOSTROPHE, NBSP
from docularity.rng import Rng

# --------------------------------------------------------------------------
# Footnotes
# --------------------------------------------------------------------------

SHORT_NOTES: Final = (
    "Figures rounded.",
    "Name changed by the editors.",
    "Excluding VAT.",
    "As of {month} {year}.",
    "See {para} of the articles of association.",
    "See chapter {n}.",
    "Provisional figures.",
    "Estimate by {person}.",
    f"See Annex{NBSP}{{n}}.",
    "New customers only.",
    "According to {org}.",
    "Including shipping.",
    "Figures for {city}.",
    "Confirmed on request.",
    "Excluding one-off items.",
    "Rounded values, as of {month}.",
)

EXPLANATIONS: Final = (
    "This refers to {obj}, not {obj2}.",
    "The figures for {city} were not yet complete at the time of writing.",
    "The amount does not include any reserve for {obj}.",
    "{person} confirmed this figure {date}.",
    "The survey was carried out among {count} employees of {org}.",
    "A full report on {act} will follow in the next issue.",
    "This rule has applied since {month} {year}.",
    "Individual values are not shown for reasons of space.",
    "All amounts are exclusive of VAT.",
    "The term is used here as defined in {para} of the house rules.",
    "The figures are based on a projection from the previous year.",
    "We cannot accept liability for the accuracy of the figures supplied by {org}.",
    "The comparative figures are taken from the previous year.",
    "Further details are set out in the framework agreement with {org}.",
    "In the words of {person}, the result was {quote}.",
    "The cost of {obj} is not included.",
    "{team} shares this assessment.",
)

TERMS_NOTES: Final = (
    "Does not apply to consumers.",
    "The date on which payment reaches our account is decisive.",
    "The period begins when the confirmation is received.",
    "Any deviating arrangements must be made in writing.",
    "See also {para} of these terms.",
    "No shipping costs apply to collected orders.",
    "This also applies to orders placed by phone or email.",
    "Public holidays at the registered office of {org} do not count as working days.",
)

ADDENDA: Final = (
    "The figures were updated {date}.",
    "Supporting documents are available from {person}.",
    "{person} will answer any questions.",
    "An earlier version of this note contained an error.",
    "The calculation follows the method used last year.",
    "The values for {city} will follow.",
)

#: Citations. ``{{WORK}}`` marks where the cited work's title goes; it is set
#: separately so that it can be italic, quoted or linked.
CITATIONS: Final = (
    f"Source: {{org}}, {{{{WORK}}}}, {{city}} {{year}}, p.{NBSP}{{page}}.",
    f"{{author}}, {{{{WORK}}}}, {{city}} {{year}}, pp.{NBSP}{{page_range}}.",
    "See {author}, {{WORK}}, {city} {year}.",
    f"Quoted in {{org}}, {{{{WORK}}}}, {{year}}, p.{NBSP}{{page}}.",
    "Source: {{WORK}}, published by {org}, {year}.",
    f"For a detailed account, see {{author}}, {{{{WORK}}}}, {{city}} {{year}}, p.{NBSP}{{page}}.",
)

WORKS: Final = (
    "Annual Report {year}",
    "Business Review {year}",
    "Market Study: Northern England",
    "Workplace Safety Guide",
    "Staff Survey {year}",
    "Sustainability Report {year}",
    "Quality Management Handbook",
    "Statistical Yearbook of {city}",
    "Traffic Count {city} {year}",
    "Minutes of the General Meeting",
    "Beyond the Paper Mountain",
    "A Short History of the Port of {city}",
    "Saving Energy at Work",
    "The Art of the Stocktake",
)

ONLINE: Final = "Available online"
RETRIEVED: Final = "last accessed {day_date}"
NOTE_LABEL: Final = "Note:"

# --------------------------------------------------------------------------
# Terms and conditions
# --------------------------------------------------------------------------

TERMS_TITLES: Final = (
    "General terms and conditions",
    "Terms and conditions of {org}",
    "Terms of participation for seminars and workshops",
    "Terms of use for the customer portal",
    "Delivery terms of {org}",
    "Hire conditions for {venue}",
)

TERMS_SECTIONS: Final = (
    "Scope",
    "Conclusion of contract",
    "Prices and payment",
    "Delivery and shipping",
    "Right of withdrawal",
    "Warranty",
    "Liability",
    "Data protection",
    "Retention of title",
    "Final provisions",
    "Scope of services",
    "Term and termination",
    "Customer obligations",
    "Registration and participation",
    "Cancellation",
)

TERMS_SENTENCES: Final = (
    "These terms apply to all contracts concluded through the customer portal of {org}.",
    "Any conflicting terms of the customer do not form part of the contract.",
    "The contract is only concluded when we confirm the order in writing.",
    "All prices are in euros and include VAT at the statutory rate.",
    "Invoices are payable within {few} weeks without deduction.",
    "Goods are delivered to the address given when the order was placed.",
    "Partial deliveries are permitted where this is reasonable for the customer.",
    "The goods remain our property until they have been paid for in full.",
    "Defects must be reported to us as soon as they are discovered.",
    "In cases of slight negligence, we are only liable for breaches of essential obligations.",
    "Our liability is limited to {money} per claim.",
    "Personal data is processed solely for the purpose of performing the contract.",
    f"Either party may terminate the contract with {{few}} weeks{APOSTROPHE} notice "
    "to the end of a month.",
    "Notice of termination must be given in writing.",
    "Registrations are handled in the order in which they are received.",
    "Cancellations made up to {few} weeks before the start date are free of charge.",
    "After that, we charge {pct} percent of the fee.",
    "We will announce any changes to these terms at least {few} weeks in advance.",
    "If any provision is invalid, the remaining provisions remain unaffected.",
    "The place of jurisdiction is {city}, to the extent permitted by law.",
    "For all questions about the contract, please contact {person}.",
    "The minimum term of the contract is {count} months.",
    "The customer will provide the documents required for the service in good time.",
    "Delivery periods are extended accordingly in the event of circumstances beyond our control.",
    "Orders over {money} are delivered free of charge.",
    "The invoice is sent by email once the service has been completed.",
)

# --------------------------------------------------------------------------
# Letters and memos
# --------------------------------------------------------------------------

LETTER_SUBJECTS: Final = (
    "Your enquiry about {obj}",
    "Our offer for {obj}",
    "Maintenance contract for the heating system",
    "Confirmation of the date for {act}",
    "Your order with {org}",
    "Change to our opening hours",
    "Invitation to the annual review",
    "Feedback on project {codename}",
)

LETTER_OPENERS: Final = (
    "Thank you for your message and for taking the time to speak with us.",
    "As discussed, please find below our offer for {obj}.",
    "We are happy to answer your questions about {obj}.",
    "We are writing to let you know about our plans for {act}.",
    "We are very pleased that you are interested in our work.",
)

LETTER_CLOSERS: Final = (
    "Please do not hesitate to contact me if you have any questions.",
    "We look forward to hearing from you.",
    "Please let us know whether the date suits you.",
    "We would be grateful for an early reply.",
)

LETTER_CLOSINGS: Final = ("Kind regards", "Yours sincerely", "Best wishes")

#: The first names of :data:`.english.FIRST_NAMES` by the form of address that
#: fits them, so that a letter is never addressed to "Mr Priya MacLeod".
WOMEN: Final = (
    "Emma",
    "Priya",
    "Chloe",
    "Aisha",
    "Grace",
    "Zoë",
    "Fatima",
    "Isla",
    "Siobhán",
    "Hannah",
    "Ingrid",
    "Nora",
)
MEN: Final = (
    "Oliver",
    "Liam",
    "Samuel",
    "Daniel",
    "Tomás",
    "Noah",
    "Ethan",
    "Rhys",
    "Mateo",
    "Kwame",
    "José",
    "Owen",
)

#: Roles under a signature, worded so that they fit any name.
ROLES: Final = (
    "Purchasing and Logistics",
    "Customer Service",
    "Project Lead",
    "Office of the Managing Director",
    "People and Culture",
    "Sales Manager",
)

MEMO_TITLES: Final = (
    "Internal memo",
    "File note",
    "Staff notice",
    "Memo to all staff",
    "Update on {act}",
)

MEMO_LABELS: Final = ("To:", "From:", "Date:", "Subject:")

MEMO_RECIPIENTS: Final = (
    "All staff",
    "All staff at the {city} site",
    "Heads of department",
    "Senior management",
    "{team}",
)

MEMO_SUBJECTS: Final = (
    "New parking arrangements",
    "{act}",
    "Dates for {month}",
    "Changes to the rota",
    "Fire drill at the {city} site",
    "Handling {obj}",
)

# --------------------------------------------------------------------------
# Page headers and footers
# --------------------------------------------------------------------------

LEGAL_FORMS: Final = (("Ltd", 5), ("LLP", 1), ("plc", 1))

STREETS: Final = (
    "Harbour Road",
    "Mill Lane",
    "Station Street",
    "Church Walk",
    "Quay Street",
    "Market Place",
    "Victoria Terrace",
    "Elm Grove",
    "Canal Wharf",
    "Kings Parade",
    "Orchard Close",
    "Bridge Street",
)

DEPARTMENTS: Final = (
    "Purchasing Department",
    "Human Resources",
    "Management Board",
    "Quality Management",
    "Sales North",
    "Finance Office",
    "Facilities",
    "Communications",
)

#: Header and footer lines by role. ``{sender}`` is the document's own
#: organisation and ``{town}`` its seat; both are fixed per document.
REGION_LINES: Final = {
    "org": ("{sender}",),
    "address": ("{house} {street} · {town}", "{house} {street}, {town}"),
    "org_address": ("{sender} · {house} {street} · {town}",),
    "contact": ("Email: {email}", "{email} · {web}", "Contact: {email}"),
    "classification": (
        "Confidential",
        "Internal",
        "For internal use only",
        "Draft",
        "Draft – not for circulation",
        "Confidential – please do not forward",
    ),
    "department": ("{department}",),
    "org_department": ("{sender} – {department}",),
    "status": (
        "As of {month} {year}",
        "Version {version}",
        "Issued {day_date}",
        "Valid from {month} {year}",
        "Draft of {day_date}",
    ),
    "project": ("Project {codename}", "Project “{codename}”"),
    "series": (
        "Monthly report, {month} {year}",
        "Staff bulletin",
        "Circular {year}",
        "Minutes {year}",
        "Quarterly report {quarter}",
    ),
    "registration": (
        "Registered office: {town}",
        "Managing director: {person}",
        "Registered in {town}",
    ),
}


# --------------------------------------------------------------------------
# Slot providers
# --------------------------------------------------------------------------


def day_date(rng: Rng) -> str:
    """A full date as written in running text ("3 March 2026")."""
    space = NBSP if rng.chance(0.3) else " "
    return f"{rng.randint(1, 28)}{space}{rng.choice(english.MONTHS)} {english.year(rng)}"


def author(rng: Rng) -> str:
    """An author as cited in a bibliography: surname first."""
    return f"{rng.choice(english.SURNAMES)}, {rng.choice(english.FIRST_NAMES)}"


def legal_form(rng: Rng) -> str:
    return rng.weighted_choice(LEGAL_FORMS)


def street(rng: Rng) -> str:
    return rng.choice(STREETS)


def house_number(rng: Rng) -> str:
    return str(rng.randint(1, 140))


def department(rng: Rng) -> str:
    return rng.choice(DEPARTMENTS)


def recipient(rng: Rng) -> tuple[tuple[str, ...], str]:
    """The address block of a letter and the salutation that goes with it."""
    street_line = f"{house_number(rng)} {street(rng)}"
    town_line = rng.choice(english.CITIES)
    kind = rng.weighted_choice([("woman", 3), ("man", 3), ("company", 3), ("team", 1)])
    surname = rng.choice(english.SURNAMES)
    if kind in ("woman", "man"):
        form, first_names = ("Ms", WOMEN) if kind == "woman" else ("Mr", MEN)
        name = f"{form} {rng.choice(first_names)} {surname}"
        return (name, street_line, town_line), f"Dear {form} {surname},"
    company = f"{rng.choice(english.ORGANISATIONS)} {legal_form(rng)}"
    if kind == "team":
        return (company, street_line, town_line), "Dear colleagues,"
    return (company, street_line, town_line), "Dear Sir or Madam,"


def signatory(rng: Rng) -> tuple[str, str]:
    """The name and role under a letter's closing."""
    return f"{rng.choice(english.FIRST_NAMES)} {rng.choice(english.SURNAMES)}", rng.choice(ROLES)
