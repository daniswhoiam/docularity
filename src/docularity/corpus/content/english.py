"""English text pool: sentence templates, slot vocabularies and slot providers.

All sentences are original. Slots are complete phrases (``{obj}`` is "the
coffee machine", ``{act}`` a gerund phrase, ``{date}`` a tense-neutral
adverbial such as "on Tuesday"), and every noun phrase is singular, so verb
agreement never depends on what a slot draws.
"""

from __future__ import annotations

from typing import Final

from docularity.corpus.content.stress import (
    APOSTROPHE,
    EM_DASH,
    EN_DASH,
    EN_DOUBLE_QUOTES,
    EN_SINGLE_QUOTES,
    NBSP,
    number_unit_space,
)
from docularity.rng import Rng

FIRST_NAMES: Final = (
    "Emma",
    "Oliver",
    "Priya",
    "Liam",
    "Chloe",
    "Samuel",
    "Aisha",
    "Daniel",
    "Grace",
    "Tomás",
    "Zoë",
    "Noah",
    "Fatima",
    "Ethan",
    "Isla",
    "Rhys",
    "Siobhán",
    "Mateo",
    "Hannah",
    "Kwame",
    "Ingrid",
    "José",
    "Nora",
    "Owen",
)

SURNAMES: Final = (
    "Patel",
    f"O{APOSTROPHE}Brien",
    "Clarke",
    "Nguyen",
    "Fletcher",
    "Okafor",
    "Hughes",
    "Bennett",
    "Morgan",
    "Kowalski",
    "Ramírez",
    "Doyle",
    "MacLeod",
    "Ashworth",
    "Chen",
    "Reid",
    "Lindgren",
    f"D{APOSTROPHE}Souza",
    "Brennan",
    "Whitfield",
    "Novak",
    "Adeyemi",
    "Lambert",
    "Shaw",
)

ACADEMIC_TITLES: Final = ("Dr", "Dr.", "Prof.")
FORMS_OF_ADDRESS: Final = ("Ms", "Mr")

ORGANISATIONS: Final = (
    "Harbourside Foods",
    "Northgate Analytics",
    "Bluebell Housing Trust",
    "Kestrel Engineering",
    "Copperleaf Studios",
    "Westbrook Logistics",
    "Granite Peak Outfitters",
    "Saltmarsh Brewing",
    "Fairview Dental",
    "Riverside Community Choir",
    "Oakfield Print",
    "Larkspur Travel",
)

CITIES: Final = (
    "Leeds",
    "Bristol",
    "Galway",
    "Dundee",
    "Portland",
    "Halifax",
    "Bath",
    "Cork",
    "Hobart",
    "Wellington",
    "Zürich",
    "Montréal",
    "Kraków",
    "Malmö",
    "Reykjavík",
    "York",
    "Swansea",
    "Aberdeen",
    "Norwich",
    "Bergen",
)

WEEKDAYS: Final = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")

MONTHS: Final = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

SEASONS: Final = ("spring", "summer", "autumn", "winter")

TEAMS: Final = (
    "the sales team",
    "the finance office",
    "the works council",
    "the project group",
    "the editorial team",
    "the IT department",
    "the purchasing team",
    "the warehouse crew",
    "customer support",
    "the sustainability working group",
    "the organising committee",
)

OBJECTS: Final = (
    "the printer on the second floor",
    "the coffee machine",
    "the storage rack",
    "the funding application",
    "the trade fair presentation",
    f"last week{APOSTROPHE}s quote",
    "the maintenance contract",
    "the training handbook",
    "the heating system",
    "the customer portal",
    "the delivery from Rotterdam",
    "the final report",
    "the March invoice",
    "the company logo",
    "the fire drill",
    "the ground-floor refurbishment",
    "the July rota",
    "the seating plan",
    "the spring catalogue",
    "the inventory list",
    "the privacy notice",
    "the key cabinet",
    "the size chart",
)

ACTIVITIES: Final = (
    "updating the stock list",
    "planning the summer party",
    "evaluating the survey",
    "moving into the new office",
    "checking the receipts",
    "preparing for the trade fair",
    "repainting the stairwell",
    "rewriting the website",
    "testing the emergency generator",
    "clearing out the archive",
    "onboarding the new colleagues",
    "switching to the new till system",
)

VENUES: Final = (
    "the town hall",
    "the concert hall",
    "the station",
    "the community centre",
    "the public library",
    "the market square",
    "the primary school on Park Road",
    "the swimming pool",
    "the sports ground",
    "the adult education centre",
    "the south civic hall",
    "the church square",
)

DISHES: Final = (
    "apple crumble",
    "pumpkin soup",
    "lentil curry",
    "potato salad",
    "vegetable lasagne",
    "mushroom risotto",
    "plum cake",
    "berry trifle",
    "flatbread with herbs",
    "banana bread",
)

#: Products carry a type designation ("AK 18") or a plain descriptive name, never
#: a word that is, or sounds like, a real brand (ADR 0024).
PRODUCTS: Final = (
    "the Trekking 30 backpack",
    "the Lumo floor lamp",
    "the BS 3 bike lock",
    "the Aqua 2 kettle",
    "the FU 7 radio clock",
    "the Atlas notebook",
    "the Linden garden bench",
    "the AK 18 cordless drill",
    "the Isola vacuum flask",
    f"the Flitzer children{APOSTROPHE}s bike",
)

CODENAMES: Final = ("Northern Light", "Compass", "Lakeview", "Lighthouse", "Maple", "Bridgehead")

QUOTED_VERDICTS: Final = (
    "a complete success",
    "a small miracle",
    "better than expected",
    "worth every penny",
    "still a work in progress",
    "a good start",
    "surprisingly painless",
    "a real relief",
)

QUOTED_HEADLINES: Final = (
    "New benches for the city park",
    "Community bus to run more often",
    "Record crowds at the summer fair",
    "Street festival returns",
    "Library extends its opening hours",
    "More bike parking at the station",
)

COUNT_WORDS: Final = (
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
)

QUANTITY_UNITS: Final = ("kg", "kilograms", "litres", "boxes", "pallets", "units", "metres")

#: Words that occur only in English text of this generator. Used to tell the
#: language of a finished paragraph; words that are also German (``in``,
#: ``an``, ``also``, ``was``, ``will``, ``not``, ``still``, ``all``) are left
#: out on purpose.
FUNCTION_WORDS: Final = (
    "the",
    "and",
    "is",
    "are",
    "were",
    "of",
    "to",
    "for",
    "with",
    "on",
    "at",
    "by",
    "from",
    "we",
    "our",
    "this",
    "that",
    "these",
    "has",
    "have",
    "had",
    "it",
    "its",
    "be",
    "been",
    "but",
    "or",
    "as",
    "they",
    "their",
    "you",
    "your",
    "which",
    "who",
    "there",
    "than",
    "more",
    "can",
    "should",
    "would",
    "could",
    "must",
    "each",
    "very",
    "just",
    "only",
    "next",
    "new",
    "into",
    "about",
    "during",
    "before",
    "after",
    "since",
    "until",
    "because",
    "if",
    "when",
    "where",
    "what",
    "how",
    "please",
    "around",
    "now",
    "here",
    "both",
    "some",
    "any",
    "every",
    "does",
    "did",
    "them",
    "then",
)

TEMPLATES: Final = (
    # Reports
    "{team} presented its report on {act} {date}.",
    "According to {person}, the cost of {obj} comes to roughly {money}.",
    "Last quarter, revenue at {org} grew by {pct} percent.",
    "The figures from {city} show that {act} has paid off.",
    "A total of {money} has been set aside for {obj} in the {year} budget.",
    "The largest item in the budget is still {obj}.",
    "{person} points out that all expense claims must be complete {date}.",
    "In total, {qty} of material went to {org}.",
    "The analysis shows a {pct} percent drop in complaints.",
    "{team} estimates that {act} is about {pct} percent complete.",
    "Most of the extra cost comes from {obj}; everything else is within budget.",
    "The management would like to thank everyone who helped with {act}.",
    "Under {para} of the house rules, emergency exits must be kept clear at all times.",
    "The full overview is in the appendix on pages {page_range}.",
    "After all fees, {year} closes with a surplus of {money}.",
    "The rent increase under {para} of the lease was announced on time.",
    # Meeting notes
    "{count} people attended the meeting {date}, including {person} and {person2}.",
    "{person} opened the meeting at {time} and welcomed everyone.",
    "The first agenda item concerned {act}.",
    "{person2} gave a short update on the situation at {org}.",
    "It was agreed that {team} will draft a proposal before the next meeting.",
    "No decision has been made on {obj} yet, so the item was postponed.",
    "{person} will clarify the question of {obj} with {org}.",
    "There were no objections to the minutes of the last meeting.",
    "The next meeting will take place {date} at {time}.",
    "Until then, {team} will check whether {obj} is available in time.",
    "{person} suggested moving {obj} to the autumn agenda.",
    "The proposal was accepted by a large majority.",
    "It is still unclear who will look after {obj} in future.",
    "The meeting closed at {time} with thanks to {person}.",
    f"What happens next is up to {{team}}, and we{APOSTROPHE}ll hear more {{date}}.",
    "For the record: {person} and {person2} will cover for each other in {month}.",
    # Project updates
    f"In {{person}}{APOSTROPHE}s view, project {{codename}} is on schedule.",
    "We expect to need another {few} weeks for {act}.",
    "The prototype was presented in {city} {date} and was well received.",
    "So far, the biggest hurdle has been {obj}, but things are moving much faster now.",
    "{team} is currently testing {obj} under real conditions.",
    "The only critical point left is coordination with {org}.",
    "We expect {act} to be finished {date}.",
    f"The new layout {EM_DASH} designed by {{person}} {EM_DASH} goes live {{date}}.",
    "Please send any feedback on the draft directly to {person}.",
    "Since the switch, the customer portal runs noticeably faster than before.",
    "No major bugs came up in the test run with {count} participants.",
    "{person} called the result {quote}.",
    "We still see a risk in the delivery times for {obj}.",
    "The milestone for project {codename} has been pushed back by {few} weeks.",
    "The interface to {org} is ready; only the tests are missing.",
    "To be honest, we had expected a lot more work.",
    # Travel
    "The train from {city} to {city2} took a good {few} hours.",
    "In {city}, we stayed at a small guest house right by the river.",
    "The group meets {date} at {time} outside {venue}.",
    "If you arrive by bike, you will find racks outside {venue}.",
    "There was coffee and cake on the way, and everyone was in high spirits.",
    "The old town of {city} is easy to explore on foot.",
    "In the evening we had {dish} at a little place next to the market square.",
    "Because of engineering works, the train did not stop in {city2} and ran straight through.",
    "{person} recommends booking seats for the return journey early.",
    "The hike was {distance} long and took us through meadows and woods.",
    "The weather in {city} was changeable but rarely unpleasant.",
    "The trip to {city2} is worth it for the view from the castle hill alone.",
    "In {season} the ferry only runs twice a day, so it pays to be early.",
    # Recipes
    "For the {dish}, you need {gram} of flour, {few} eggs and a pinch of salt.",
    "Melt the butter in a saucepan and stir in the sugar.",
    "Let the dough rest for about {count} minutes before rolling it out.",
    f"Bake in a preheated oven at 180{NBSP}°C for around 35 minutes.",
    "If you like it spicier, add a pinch of nutmeg.",
    "This {dish} tastes best fresh and still slightly warm.",
    "Leftovers keep in the fridge for about two days.",
    "The recipe for {dish} comes from {person} and has been a family favourite for years.",
    "Finally, roughly chop the herbs and sprinkle them over the dish.",
    "Instead of cream you can use oat milk, which makes the result a little lighter.",
    "Peel and core the apples, then cut them into thin slices.",
    # Product descriptions
    "{product} is now available in three colours.",
    "{product} weighs only {light} and is easy to pack away.",
    "The housing is made of recycled plastic and is splash-proof.",
    "The box contains a charging cable and a quick-start guide.",
    "The price of {product} is {money}.",
    "Customers particularly praise how easy it is to use.",
    "The warranty runs for two years, and spare parts are available for at least five.",
    "A matching protective sleeve is now available for {product}.",
    "According to one review, {product} is {quote}.",
    "The size can be adjusted with two buckles.",
    # Local news
    "The town of {city} is holding an open day at {venue} {date}.",
    "The council has decided to review {obj} once more.",
    "The community bus now also runs at weekends.",
    "Around {crowd} volunteers helped with the spring clean-up at {venue}.",
    "The mayor thanked all the helpers for their efforts.",
    f"The local paper{APOSTROPHE}s headline read {{headline}}.",
    "Because of roadworks, the street between the station and the town hall will be closed {date}.",
    f"The library is open Monday{EN_DASH}Friday from 10 in the morning to 6 in the evening.",
    "Several hundred guests came to the summer fair at {venue}.",
    "The weekly market will temporarily move outside {venue} {date}.",
    "A spokesperson for {org} confirmed the plans when asked.",
    "Residents can put their questions to the council {date} at {venue}.",
    "Admission is free, but donations are welcome.",
    "There is a separate programme for children with crafts and story time.",
    "The pedestrian zone will be repaved step by step from {month}.",
    # Miscellaneous, with typographic details
    "The boxes are large enough for lever arch files and binders.",
    "In other words: the first to arrive gets the best seats …",
    "The measures are working faster than expected, so we can start earlier.",
    "Please note that the car park behind the building closes at {time}.",
    f"In the end, only one question remained: who{APOSTROPHE}s bringing the cake?",
    "The keys for the storeroom can be collected from {person}.",
    f"Greetings from {{city}} to everyone who couldn{APOSTROPHE}t make it this time.",
    "Eventually everyone agreed on a compromise that both sides can live with.",
    f"It{APOSTROPHE}s been a busy month, and the team{APOSTROPHE}s workload "
    f"hasn{APOSTROPHE}t eased yet.",
    "Don't forget to sign the attendance list on your way out.",
    "And then … the power went out, of all evenings.",
)

#: Sentences with Markdown-significant characters as literal text. They are
#: drawn instead of a regular template for about one sentence in forty.
MARKDOWN_TEMPLATES: Final = (
    "The spreadsheet formula is 5 * 3 = 15, not 5 * 3 = 18.",
    "In the export, the column is now called customer_number.",
    "The issue is described in ticket #42 and was fixed {date}.",
    "The sign still shows the old name, A & B Plumbing.",
    "The validation rule requires x < y; otherwise the record is rejected.",
    "The template is stored at C:\\Templates\\Minutes_2025.docx on the shared drive.",
    f"The landlord{APOSTROPHE}s letter literally says "
    "“the heating will be serviced in Febuary [sic]”.",
    "At peak times, the hall was running at 100% capacity.",
    "The bus stop is ~300 metres away, so it is only a short walk.",
    "The `make test` command now runs without errors.",
    "Internally, the category is called *clearance items* and is booked separately.",
    "The subtotal is calculated as quantity * unit price.",
)

SECTION_TITLES: Final = (
    "Background",
    "Key findings",
    "Next steps",
    "Open questions",
    "Budget and timeline",
    "Looking back",
    "Ingredients",
    "Method",
    "Getting there",
    "Voices from {city}",
    "Technical details",
    "Summary",
    "Plans for {year}",
    "Dates and deadlines",
    "What went well",
    "What we want to change",
    "How to register",
    "Outlook for {month}",
    "Costs at a glance",
    "Questions for {titled}",
)

TITLE_TEMPLATES: Final = (
    f"Quarterly report {{quarter}} {EN_DASH} {{org}}",
    "Team meeting minutes",
    "Travel notes: {city} in {season}",
    "A recipe for {dish}",
    "New in our range: {product}",
    "News from {city}",
    "Project {codename}: status update for {month}",
    "In conversation with {titled}",
    "Our year in review: {year}",
    "Invitation to the summer fair at {venue}",
    f"Project “{{codename}}” {EM_DASH} final report",
)


# --------------------------------------------------------------------------
# Slot providers
# --------------------------------------------------------------------------


def _group_thousands(value: int) -> str:
    return f"{value:,}"


def person(rng: Rng) -> str:
    kind = rng.weighted_choice([("name", 72), ("title", 16), ("address", 12)])
    if kind == "name":
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(SURNAMES)}"
    if kind == "title":
        return titled(rng)
    return f"{rng.choice(FORMS_OF_ADDRESS)} {rng.choice(SURNAMES)}"


def titled(rng: Rng) -> str:
    space = NBSP if rng.chance(0.8) else " "
    return f"{rng.choice(ACADEMIC_TITLES)}{space}{rng.choice(SURNAMES)}"


def date(rng: Rng) -> str:
    month = rng.choice(MONTHS)
    kind = rng.weighted_choice([("weekday", 4), ("day", 4), ("part", 3), ("month", 1)])
    if kind == "weekday":
        return f"on {rng.choice(WEEKDAYS)}"
    if kind == "day":
        space = NBSP if rng.chance(0.3) else " "
        return f"on {rng.randint(1, 28)}{space}{month}"
    if kind == "part":
        return rng.choice((f"in early {month}", f"in mid-{month}", f"at the end of {month}"))
    return f"in {month}"


def time(rng: Rng) -> str:
    hour = rng.randint(7, 20)
    minute = rng.choice((0, 15, 30, 45))
    if rng.chance(0.4):
        twelve_hour = hour - 12 if hour > 12 else hour
        suffix = "pm" if hour >= 12 else "am"
        clock = f"{twelve_hour}" if minute == 0 else f"{twelve_hour}:{minute:02d}"
        return f"{clock}{number_unit_space(rng)}{suffix}"
    return f"{hour}:{minute:02d}"


def quantity(rng: Rng) -> str:
    return f"{rng.randint(2, 480)}{number_unit_space(rng)}{rng.choice(QUANTITY_UNITS)}"


def grams(rng: Rng) -> str:
    amount = rng.choice((100, 125, 150, 200, 250, 300, 400, 500))
    unit = rng.weighted_choice([("g", 3), ("grams", 1)])
    return f"{amount}{number_unit_space(rng)}{unit}"


def light_weight(rng: Rng) -> str:
    if rng.chance(0.6):
        return f"{rng.randint(6, 19) * 50}{number_unit_space(rng)}g"
    return f"{rng.randint(1, 3)}.{rng.randint(1, 9)}{number_unit_space(rng)}kg"


def distance(rng: Rng) -> str:
    if rng.chance(0.5):
        return f"{rng.randint(4, 24)}{number_unit_space(rng)}km"
    return f"{rng.randint(4, 18)}.5 kilometres"


def money(rng: Rng) -> str:
    amount = _group_thousands(rng.randint(12, 4800) * 10)
    style = rng.weighted_choice([("euro-sign", 2), ("pound-sign", 2), ("word", 1)])
    if style == "euro-sign":
        return f"€{amount}"
    if style == "pound-sign":
        return f"£{amount}"
    return f"{amount} euros"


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
        return f"{rng.randint(1, 19)}.{rng.randint(1, 9)}"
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
    opening, closing = rng.weighted_choice([(EN_DOUBLE_QUOTES, 7), (EN_SINGLE_QUOTES, 3)])
    return f"{opening}{phrase}{closing}"


def quote(rng: Rng) -> str:
    return _quoted(rng, rng.choice(QUOTED_VERDICTS))


def headline(rng: Rng) -> str:
    return _quoted(rng, rng.choice(QUOTED_HEADLINES))
