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
    "Multiple answers possible.",
    "No guarantee of accuracy.",
    "Emphasis added.",
    "Own calculation.",
    "Chart by the editors.",
    "Prior-year values.",
    "Data incomplete.",
    "Full-time posts only.",
    "Trainees not included.",
    "Average of the last {few} years.",
    "Calendar year basis.",
    "Extrapolated to twelve months.",
    "Details available on request.",
    "Totals affected by rounding.",
    "Deposit included.",
    "Plus travel costs.",
    f"See also page{NBSP}{{page}}.",
    "Information from {person}.",
    "Interview with {person}, {month} {year}.",
    "Minutes of {day_date}.",
    "Board resolution.",
    "Supplied by the management.",
    "Not adjusted for inflation.",
    "Excludes the {city} branch.",
    "Prices ex works.",
    "Applies equally to part-time staff.",
    "Anonymised for data protection reasons.",
    "Translated by the editors.",
    "Reference date: 31 December.",
    "Based on {count} responses.",
    "Subject to board approval.",
    "Date to be confirmed.",
    "Third-quarter figures.",
    "Result of the recount.",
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
    "Only people employed for at least one month were counted.",
    "Part-time posts have been converted into full-time equivalents.",
    "As respondents could give more than one answer, the total exceeds one hundred percent.",
    "Without the one-off gain from selling the warehouse, the result would have been "
    "considerably lower.",
    "The decline is mainly due to the building work at {venue}.",
    "Since the switch to the new method, the values are only partly comparable.",
    "The cost of {act} is already included in this total.",
    "According to {person}, this was a one-off exception.",
    "This covers only the sites in Ireland and the United Kingdom.",
    "A breakdown by department is available from {person} on request.",
    "In the previous year, the figure was around {pct} percent.",
    "This number also includes staff based in {city}.",
    "The difference from last year is due to a change in how items are counted.",
    "Smaller amounts under {money} are not listed individually.",
    "Anyone wishing to check the figures in detail will find them in the appendix to this report.",
    "This is a deliberate simplification to make the connection clearer.",
    "Strictly speaking, this is an estimate, as not all responses have come in yet.",
    "Here, the term site means any branch with its own cost centre.",
    "Whether this trend continues cannot be said after only one year.",
    "The higher values for {city} mainly reflect the size of its catchment area.",
    "At the time of the survey, {act} was still under way.",
    "{person} says the figures have since been confirmed by {org}.",
    "Part of the extra cost will be covered by grant funding next year.",
    "Donations received after the reference date are not taken into account.",
    "{team} has also pointed out this gap.",
    "This mainly covers travel, printing and postage costs.",
    "Exactly how large the share is will be clarified {date} in a separate analysis.",
    "Only orders placed through the customer portal are included.",
    "For ease of reading, all values have been rounded to whole numbers.",
    "An earlier analysis by {org} came to a similar conclusion.",
    "No statement from {org} had been received by the editorial deadline.",
    "Amounts already booked in the previous year are excluded.",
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
    "The postmark date is decisive.",
    "Working days are Monday to Friday, excluding public holidays.",
    "This information is not binding and is given for guidance only.",
    "Separate conditions apply to business customers.",
    "The customer may prove that the damage was lower.",
    "A model withdrawal form is attached.",
    "Applies only to goods that were not made to order.",
    "The current price list is available at {web}.",
    "Please send any questions to {email}.",
    "Customer service at {org} is responsible for this.",
    "Shipping costs depend on weight and destination.",
    "This fee does not apply to payment by direct debit.",
    "Certificates of attendance are only issued on request.",
    f"The customer{APOSTROPHE}s statutory rights remain unaffected.",
    "Vouchers cannot be exchanged for cash.",
    "This version applies from {month} {year}.",
    "The voucher cannot be transferred to another person.",
)

ADDENDA: Final = (
    "The figures were updated {date}.",
    "Supporting documents are available from {person}.",
    "{person} will answer any questions.",
    "An earlier version of this note contained an error.",
    "The calculation follows the method used last year.",
    "The values for {city} will follow.",
    "A revised version of the table will follow {date}.",
    "We thank {person} for pointing out this error.",
    "The raw data can be requested from {org}.",
    "The answers have not been weighted.",
    "Figures for the current year are still provisional.",
    "A full list of sources is given in the appendix.",
    "{org} has since confirmed the figures as well.",
    "From here on, the term is used in this sense.",
    "This note was added after comments from readers.",
    "We accept no liability for differences due to rounding.",
    "Further information is available by email at {email}.",
    "Earlier editions of this report are available at {web}.",
    "The recount showed only minor differences.",
    "The original estimate by {person} was slightly higher.",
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
    f"See also {{org}}, {{{{WORK}}}}, {{year}}, p.{NBSP}{{page}}f.",
    f"{{author}}, {{{{WORK}}}}, vol.{NBSP}{{n}}, {{city}} {{year}}.",
    "{author} and {author2}, {{WORK}}, {city} {year}.",
    f"Adapted from {{author}}, {{{{WORK}}}}, {{city}} {{year}}, p.{NBSP}{{page}}.",
    "Data from {{WORK}}, {org}, {city} {year}.",
    "Own analysis based on {org}, {{WORK}}, {year}.",
    f"See the figures in {{{{WORK}}}}, edited by {{org}}, {{city}} {{year}}, "
    f"pp.{NBSP}{{page_range}}.",
    "Summarised from {org}, {{WORK}}, {year}.",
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
    "Guidelines for Tendering Building Work",
    "Town Centre Report {year}",
    "Data Protection for Small Clubs",
    "Small Business Indicators {year}",
    "Customer Service Satisfaction: Survey Results",
    "Yearbook of Local Government Finance {year}",
    "Business Travel Policy",
    "Stock Keeping in Small Firms",
    "Getting to Work in {city}",
    "Visitor Survey: Old Town Festival {year}",
    "Handing Over the Family Business",
    "County Waste Report {year}",
    "A Short Guide to Running a Village Shop",
    "Bookkeeping for Club Treasurers",
    "A History of the {city} Rowing Club",
    "A Handbook for Volunteer Coaches",
    "Evaluation of the {codename} Pilot",
    "From the Field to the Canteen",
    "Facts and Figures {year}",
    "The Road to a Paperless Office",
    "Calming Traffic in the Old Town",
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
    # Scope
    "These terms also apply to all future orders without our having to refer to them again.",
    "For the purposes of these terms, a business customer is anyone who orders in the course "
    "of their trade or profession.",
    "Where {org} provides services on behalf of third parties, their terms apply in addition.",
    "Individual agreements always take precedence over these terms.",
    "The version of these terms valid at the time the contract is concluded shall apply.",
    "The house rules for {venue} also apply in their current version.",
    "No verbal side agreements have been made in connection with this contract.",
    # Conclusion of contract
    "The products shown in our catalogue do not constitute a binding offer.",
    "By submitting an order, the customer makes a binding offer to buy the goods.",
    "We may accept an offer within {few} working days.",
    "An automatic acknowledgement of receipt does not mean that the order has been accepted.",
    "Should no contract be concluded, we will inform the customer by email without delay.",
    "We store the text of the contract, and the customer can view it in their account.",
    "Quotations from {org} are subject to change unless a binding period is stated.",
    # Prices and payment
    "Shipping costs are shown separately during the ordering process.",
    "Payment can be made by bank transfer, direct debit or on account.",
    "Late payments incur interest at the statutory rate.",
    "A flat fee of {few} euros is charged for each reminder.",
    "The customer may only set off claims that are undisputed or have been finally upheld by "
    "a court.",
    "Membership fees are payable annually in advance.",
    "Early payment discounts are only granted by separate agreement.",
    "If the price rises by more than {pct} percent, the customer may terminate the contract.",
    "Invoice amounts must be transferred without deduction to the account stated on the invoice.",
    "The deposit is {money} and will be refunded once the hired property has been returned.",
    # Delivery and shipping
    "Delivery within the country normally takes {few} working days.",
    "The risk passes to the customer when the goods are handed over.",
    "If the goods ordered are not available, we may withdraw from the contract.",
    "Damage in transit must be reported to the carrier and also notified to us.",
    "Deliveries abroad are only made by prior arrangement.",
    "Where a parcel cannot be delivered, the customer bears the cost of sending it again.",
    "Orders may be collected from the premises of {org} on working days until {time}.",
    "Different delivery times apply to {product}, as stated on the product page.",
    # Right of withdrawal
    "Consumers have fourteen days in which to withdraw from the contract, and they do not "
    "need to explain why.",
    "The withdrawal period begins on the day the goods are received.",
    "What counts for meeting the deadline is the date on which the withdrawal is sent.",
    "Withdrawal may be declared informally by letter or by email to {email}.",
    "Following a valid withdrawal, we will refund all payments within fourteen days.",
    "Please use the enclosed returns label when sending the goods back.",
    "There is no right of withdrawal for goods that have been made to order.",
    "The cost of returning the goods is borne by the customer.",
    # Warranty
    "The statutory provisions on liability for defects apply.",
    "For used goods, the warranty period is one year from delivery.",
    "Obvious defects must be reported in writing within {few} weeks of receipt.",
    "At our discretion, we will either repair the goods or supply a replacement.",
    "Should the repair or replacement fail, the customer may withdraw from the contract or "
    "reduce the price.",
    "Normal wear and tear and improper handling are not covered by the warranty.",
    "{org} offers an additional voluntary guarantee of {few} years on {product}.",
    "Guarantees given by us do not limit any statutory rights.",
    # Liability
    "We accept unlimited liability for personal injury.",
    "Any further liability is excluded.",
    "We are not liable for loss of data that regular backups would have prevented.",
    "{org} accepts no liability for personal belongings brought onto the premises.",
    "The hirer is liable for all damage that occurs at {venue} during the hire period.",
    "These limitations of liability also apply to our employees.",
    "Liability for intent and gross negligence remains unaffected.",
    "Participants are responsible for their own belongings.",
    # Data protection
    "Only the data needed to process the order is stored.",
    "Data is only passed on to third parties where this is necessary for delivery.",
    "Information about the data stored can be obtained from {person} at {email}.",
    "Consent to receive the newsletter can be withdrawn at any time.",
    "Once the statutory retention periods have expired, the data is deleted.",
    "Further information on data protection can be found at {web}.",
    "Photos taken during the event are only published with the consent of the people shown.",
    "Login details for the customer portal must be kept secret and protected from access by "
    "third parties.",
    # Retention of title
    "Until payment has been made in full, the goods may not be pledged or used as security.",
    "Any seizure of the goods by third parties must be reported to us immediately.",
    "In the event of a breach of contract, we are entitled to take the goods back.",
    "Business customers may resell goods subject to retention of title in the ordinary course "
    "of business.",
    "Claims arising from a resale are hereby assigned to us in advance.",
    # Final provisions
    "This contract is governed by the law of the country in which {org} has its registered office.",
    "The place of performance is the registered office of {org} in {city}.",
    "The language of the contract is English.",
    "We do not take part in out-of-court dispute resolution procedures.",
    "The present version of these terms has applied since {month} {year}.",
    "Verbal changes are only effective if they are confirmed in writing.",
    "Rights under this contract may only be transferred with our consent.",
    # Scope of services
    "The scope of the services is set out in the relevant service description.",
    "Additional services are charged separately according to the time spent.",
    "Suitable subcontractors may be used for individual services.",
    "Access to the customer portal is normally available around the clock.",
    "We announce maintenance work on the customer portal at least {few} days in advance.",
    "The hire charge for {venue} includes electricity, heating and final cleaning.",
    "Membership entitles the holder to attend all courses at the {city} site.",
    "Advisory services cover up to {count} hours per month.",
    # Term and termination
    "The contract is renewed automatically for one year unless it is terminated in good time.",
    "The right to terminate for good cause remains unaffected.",
    "Membership can be cancelled at the end of any quarter.",
    f"After the minimum term has ended, the contract may be terminated at any time with one "
    f"month{APOSTROPHE}s notice.",
    "Termination notices should be sent to {email} or to the postal address of {org}.",
    "When the contract ends, access to the customer portal expires.",
    "Fees already paid are not refunded in the event of ordinary termination.",
    # Customer obligations
    "Customers are responsible for the accuracy of the details they provide.",
    "Changes of address or bank details must be reported to us without delay.",
    "Delays caused by a lack of cooperation are not our responsibility.",
    "The hirer must leave the rooms swept clean after the event.",
    "A contact person on the customer side must be named before the project starts.",
    "For work on site, the customer will provide a power supply.",
    "Users undertake not to upload any unlawful content.",
    # Registration and participation
    "The number of participants is limited to {count}.",
    "Registration is possible in writing or via the form at {web}.",
    "Once we have received your registration, you will receive a confirmation by email.",
    "Should too few people register, the event may be cancelled.",
    "The event takes place at {venue} unless otherwise announced.",
    "{org} issues a certificate of attendance on completion of the full course.",
    "Children under twelve may only take part when accompanied by an adult.",
    "A substitute participant may be named free of charge until the event begins.",
    "Doors open half an hour before the start.",
    # Cancellation
    "Cancellations must be made in writing and sent to {email}.",
    "If notice is given less than {few} days before the start, the full fee is payable.",
    "We refund all amounts already paid in full if we have to cancel an event.",
    "There is no entitlement to reimbursement of travel or accommodation costs.",
    "The cancellation fee is calculated on the basis of the date on which {org} receives the "
    "cancellation.",
    "Bookings for {venue} can be cancelled free of charge up to {few} weeks before the date.",
    "Instead of cancelling, participants may also transfer to a later date.",
    # Use of premises, vouchers
    "Vouchers are valid for {count} months from the date of issue.",
    "Dogs must be kept on a lead at {venue}.",
    "Only adults may use the customer portal.",
    "Smoking is not permitted anywhere on the premises.",
    "From 10 pm, guests are asked to keep noise to a minimum out of consideration for the "
    "neighbours.",
    "Keys are issued by {person} against signature and must be returned at the end of the "
    "hire period.",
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
