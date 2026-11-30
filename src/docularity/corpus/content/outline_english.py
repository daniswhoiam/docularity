"""English vocabulary for outline-driven documents.

All text is original and MIT-licensed like the rest of the generator. As in
:mod:`docularity.corpus.content.english`, slots are complete phrases
(``{part}`` is "the air filter" or "leave requests") and every template reads
correctly whichever value a slot draws. Chapters are in the same order as in
:mod:`.outline_german`.

Device names are made up and carry a type number rather than a brand-like
name, so none of them points at a real product.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from docularity.corpus.content.outline_model import Chapter, GenreVocabulary, OutlineVocabulary
from docularity.corpus.content.stress import APOSTROPHE, EN_DASH, EN_DOUBLE_QUOTES, NBSP

_OPEN, _CLOSE = EN_DOUBLE_QUOTES

MANUAL: Final = GenreVocabulary(
    titles=(
        "User manual for {device}",
        "Operating and maintenance instructions for {device}",
        "Instructions for use and care of {device}",
        "Technical handbook for {device}",
    ),
    chapters=(
        Chapter(
            "About this manual",
            ("Purpose of this manual", "How warnings are shown", "Other applicable documents"),
        ),
        Chapter(
            "Safety",
            (
                "Intended use",
                "Foreseeable misuse",
                "Operator qualifications",
                "Personal protective equipment",
            ),
        ),
        Chapter(
            "Product description",
            ("Overview of the controls", "Displays and symbols", "Rating plate"),
        ),
        Chapter(
            "Delivery and transport",
            ("What is in the box", "Unpacking and checking", "Reporting transport damage"),
        ),
        Chapter(
            "Installation and connection",
            ("Choosing a location", "Electrical connection", "Wall mounting"),
        ),
        Chapter(
            "Getting started",
            ("Switching on for the first time", "Basic settings", "Setting the language and time"),
        ),
        Chapter(
            "Operation",
            ("Switching on and off", "Operating modes", "Day-to-day operation", "Timer programmes"),
        ),
        Chapter(
            "Cleaning and care",
            ("Suitable cleaning agents", "Cleaning the outside", "Caring for the surfaces"),
        ),
        Chapter(
            "Maintenance",
            ("Maintenance schedule", "Wearing parts", "Servicing by customer service"),
        ),
        Chapter(
            "Troubleshooting",
            (
                "Error messages and what they mean",
                "Restoring the factory settings",
                "If nothing else helps",
            ),
        ),
        Chapter(
            "Decommissioning and disposal",
            (
                "Storage when not in use",
                "Disposing of old devices",
                "Rechargeable and disposable batteries",
            ),
        ),
        Chapter(
            "Technical data",
            ("Dimensions and weight", "Ambient conditions", "Electrical ratings"),
        ),
        Chapter(
            "Warranty and customer service",
            ("Warranty terms", "Contacting customer service", "Repairs"),
        ),
        Chapter(
            "Spare parts and accessories",
            ("Ordering spare parts", "Recommended accessories"),
        ),
    ),
    details=(
        "Checking {part}",
        "Cleaning {part}",
        "Replacing {part}",
        "Servicing {part}",
        "Fitting {part}",
        "Removing {part}",
        "Looking after {part}",
        "Common faults with {part}",
    ),
    long_headings=(
        "What to do if the device does not start after a long period of storage",
        "What to do if the device is damaged during the warranty period",
        "Notes on safe use in rooms with very high humidity",
    ),
    parts=(
        "the power supply",
        "the battery",
        "the housing",
        "the control unit",
        "the display",
        "the seal",
        "the main switch",
        "the charging cable",
        "the wall bracket",
        "the temperature sensor",
        "the protective cover",
        "the air filter",
    ),
    sentences=(
        "Read these instructions in full before using the device for the first time.",
        "Keep the instructions somewhere they can be found quickly.",
        "Check {part} for visible damage at least once a month.",
        "Switch the device off and unplug it before cleaning {part}.",
        "{part} may only be replaced by trained staff.",
        "Clean the device with a soft, slightly damp cloth and never use harsh cleaning agents.",
        "If you have any questions about operating the device, {team} will be happy to help.",
        f"The permitted ambient temperature is between 5 and 35{NBSP}°C.",
        "If the display flashes red, {part} is not seated correctly.",
        "After about {few} minutes the device is ready for use.",
        "The warranty only applies if the device has been serviced according to the schedule.",
        "Spare parts are available from {org} or directly from the manufacturer.",
        "A short beep indicates that {part} needs to be replaced.",
        "The device is only intended for use in dry indoor rooms.",
        "The serial number of the device is on the rating plate at the back.",
        "Keep children and pets away from the device while it is running.",
        "Place the device on a level, stable and heat-resistant surface.",
        "Note the error number shown before you call {team}.",
    ),
)

SPECIFICATION: Final = GenreVocabulary(
    titles=(
        "Requirements specification for project {codename}",
        "Functional specification for {system}",
        "System requirements for {system}",
        f"Interface description for project {_OPEN}{{codename}}{_CLOSE}",
    ),
    chapters=(
        Chapter(
            "Introduction",
            ("Purpose of this document", "Related documents", "How this document is organised"),
        ),
        Chapter("Current situation", ("Current state", "Weaknesses of the current process")),
        Chapter("Objectives", ("Target state", "Scope and exclusions", "Success criteria")),
        Chapter("Terms and abbreviations", ("Technical terms", "Abbreviations")),
        Chapter(
            "Functional requirements",
            (
                "Roles and permissions",
                "Signing in and out",
                "Search and filters",
                "Notifications",
                "Import and export",
            ),
        ),
        Chapter(
            "Non-functional requirements",
            ("Performance and response times", "Availability", "Scalability", "Accessibility"),
        ),
        Chapter(
            "System architecture",
            ("Components", "Distribution across servers", "Technologies used"),
        ),
        Chapter("Data model", ("Entities and relationships", "Master data", "Data quality")),
        Chapter("Interfaces", ("External interfaces", "Internal interfaces", "Data formats")),
        Chapter(
            "User interface",
            ("Navigation", "Forms and input validation", "Display on mobile devices"),
        ),
        Chapter(
            "Security and data protection",
            ("Encryption", "Logging", "Retention periods"),
        ),
        Chapter(
            "Operation and maintenance",
            ("Backups", "Operational monitoring", "Error handling"),
        ),
        Chapter(
            "Testing and acceptance", ("Test environment", "Test cases", "Acceptance criteria")
        ),
        Chapter("Project organisation", ("Milestones", "Project roles", "Risks and mitigations")),
        Chapter("Open issues", ("Still to be clarified", "Decisions needed")),
        Chapter("Appendix", ("Change history", f"Annex A {EN_DASH} Sample data")),
    ),
    details=(
        "Structure of {part}",
        "Scope of {part}",
        "Validating {part}",
        "Configuring {part}",
        "Testing {part}",
        "Acceptance of {part}",
        "Monitoring {part}",
        "Error handling in {part}",
    ),
    long_headings=(
        "Availability requirements for the system during the monthly maintenance windows",
        "How {part} should deal with incorrect or incomplete records",
        "Which data from the old system has to be migrated before the switch",
    ),
    parts=(
        "the sign-up form",
        "the search function",
        "the data import",
        "the accounting interface",
        "the user account",
        "the export",
        "the start page",
        "the permission concept",
        "the nightly batch run",
        "the log file",
        "the reporting module",
        "the password policy",
    ),
    sentences=(
        "The system must handle at least {count} concurrent sessions without slowing down.",
        "{part} is connected over an encrypted channel.",
        "The response time for a simple search must not exceed two seconds.",
        "All changes are logged with a timestamp and the user name.",
        "Acceptance is carried out by {team} after a successful test run.",
        "A separate test environment is planned for {part}.",
        "This requirement has high priority and must be implemented {date}.",
        "Personal data is deleted automatically once the retention period has expired.",
        "The interface delivers the data as JSON with UTF-8 encoding.",
        "It is still open whether {part} will be part of the first release.",
        "{person} is responsible for functional acceptance, {person2} for technical acceptance.",
        "Error messages must be worded so that users can understand them.",
        "Availability should be at least 99.5 percent over the year.",
        "The system will be delivered in {few} stages, each of which is accepted separately.",
        "At the moment the data is copied over by hand, which is error-prone.",
        "The same permissions apply to {part} as to all other functions.",
        "Each requirement has a unique number that the test cases refer to.",
        "The system runs in the data centre of {org} in {city}.",
    ),
)

RULES: Final = GenreVocabulary(
    titles=(
        "House rules for {venue}",
        "Terms of use for {venue}",
        "Workplace rules at {org}",
        "Fire safety regulations for {venue}",
        "Rules for using the shared rooms",
    ),
    chapters=(
        Chapter("General provisions", ("Purpose of these rules", "Definitions")),
        Chapter("Scope", ("Premises covered", "Who these rules apply to")),
        Chapter(
            "Opening hours",
            (
                "Opening hours on weekdays",
                "Opening hours on Sundays and public holidays",
                "Special opening times",
            ),
        ),
        Chapter("Access and keys", ("Issuing keys", "Lost keys", "Access for guests")),
        Chapter(
            "Quiet hours",
            ("Midday rest period", "Night-time quiet hours", "Noise from building work"),
        ),
        Chapter(
            "Cleanliness and order",
            ("Stairwell and corridors", "Cellar and attic", "Bicycles and prams", "Pets"),
        ),
        Chapter("Waste and recycling", ("Separating waste", "Bulky waste", "Hazardous waste")),
        Chapter("Shared areas", ("Using the garden", "Barbecues", "Playing in the courtyard")),
        Chapter(
            "Safety and fire protection",
            (
                "No smoking",
                "Escape routes",
                "Fire extinguishers and smoke alarms",
                "What to do in case of fire",
            ),
        ),
        Chapter(
            "Events",
            ("Registering events", "Music and noise levels", "Clearing up afterwards"),
        ),
        Chapter("Liability", ("Reporting damage", "Insurance")),
        Chapter("Breaches and consequences", ("Formal warnings", "Bans from the premises")),
        Chapter(
            "Final provisions",
            ("Changes to these rules", f"Residents{APOSTROPHE} obligations", "Severability"),
        ),
        Chapter("Entry into force", ("Publication", "Earlier versions")),
    ),
    details=(
        "Using {part}",
        "Cleaning {part}",
        "Booking {part}",
        "Damage to {part}",
        "Upkeep of {part}",
        "Closing {part}",
        "Rules for {part}",
        "Supervision of {part}",
    ),
    long_headings=(
        "Dealing with lost property that is left behind in the shared rooms",
        "Under what conditions {part} may also be used outside opening hours",
        "What to keep in mind for parties and events with more than {crowd} guests",
    ),
    parts=(
        "the common room",
        "the laundry room",
        "the stairwell",
        "the bicycle cellar",
        "the underground car park",
        "the courtyard",
        "the roof terrace",
        "the guest room",
        "the ground-floor kitchen",
        "the playground",
        "the workshop",
        "the lift",
    ),
    sentences=(
        "Quiet hours must be observed between 10 pm and 6 am.",
        "{part} may only be used at the times posted on the notice board.",
        "Escape routes and stairwells must be kept clear at all times.",
        "Damage must be reported immediately to {person} or the caretaker.",
        "Bicycles may not be left in the stairwell.",
        "Keys are only issued against a signature.",
        "Anyone who uses {part} must leave it clean and tidy.",
        "Events must be registered in writing at least {few} weeks in advance.",
        "Repeated breaches may lead to a ban from the premises.",
        "These rules come into force {date} and replace all earlier versions.",
        "Anyone who causes damage through improper use is liable for it.",
        "Barbecues are only allowed in the areas set aside for them.",
        "Waste is separated into paper, glass, packaging and general waste.",
        "{team} may approve exceptions to this rule in individual cases.",
        "The users of {part} take turns to clean it every week.",
        "A notice with the current times hangs next to the entrance.",
        "Guests are welcome as long as they follow these rules.",
        "The key to {part} is kept by {person} and is only handed out against a signature.",
    ),
)

HANDBOOK: Final = GenreVocabulary(
    titles=(
        f"Staff handbook {EN_DASH} {{org}}",
        "Handbook for new colleagues",
        "Organisation handbook: {org}",
        "Working together at {org}: a guide",
    ),
    chapters=(
        Chapter("Welcome", ("A few words first", "Your first day")),
        Chapter("About us", ("Our mission", "Our history", "Locations")),
        Chapter("Organisation", ("Departments and teams", "Management", "Works council")),
        Chapter(
            "Working hours",
            ("Core hours", "Flexitime", "Overtime and time off in lieu", "Working from home"),
        ),
        Chapter(
            "Leave and absence",
            ("Requesting leave", "Reporting sick", "Parental leave", "Special leave"),
        ),
        Chapter("Pay and benefits", ("Payroll", "Allowances", "Company pension scheme")),
        Chapter(
            "Business travel",
            ("Planning a trip", "Claiming travel expenses", "Travelling by pool car"),
        ),
        Chapter(
            "Workplace and equipment",
            ("Your first equipment", "Keys and access cards", "Booking a desk"),
        ),
        Chapter(
            "IT and communication",
            ("Passwords", "Email and calendar", "Telephones", "IT support"),
        ),
        Chapter(
            "Health and safety",
            ("Occupational health service", "First aid", "Working at a screen"),
        ),
        Chapter(
            "Training and development",
            ("Training courses", "Training budget", "Appraisals"),
        ),
        Chapter(
            "Data protection and confidentiality",
            ("Handling customer data", "Confidential documents", "Reporting data breaches"),
        ),
        Chapter("Contacts", ("Human resources", "Confidential adviser")),
        Chapter(
            "Frequently asked questions",
            ("Questions about working hours", "Questions about leave"),
        ),
    ),
    details=(
        "Process for {part}",
        "Deadlines for {part}",
        "Forms for {part}",
        "Rules for {part}",
        "Special cases: {part}",
        "Responsibility for {part}",
        "Checklist for {part}",
        "Records of {part}",
    ),
    long_headings=(
        "Frequently asked questions about claiming travel expenses for trips abroad",
        "Rules for using personal devices on the company network and when working from home",
        "Cover arrangements during the summer holidays and around the bank holidays in {month}",
        "How the annual safety briefing works for new and experienced staff at all sites",
    ),
    parts=(
        "leave requests",
        "sick notes",
        "expense claims",
        "time recording",
        "time off in lieu",
        "further training",
        "parental leave",
        "business trips",
        "appraisals",
        "induction",
        "the travel pass",
        "cover arrangements",
    ),
    sentences=(
        "Core hours are from 9 am to 3 pm, Monday to Thursday.",
        "Please submit leave requests at least {few} weeks in advance.",
        "If you are ill, let {team} know by 9 am at the latest.",
        "{person} is responsible for {part}.",
        "New colleagues receive a laptop and an access card on their first day.",
        "Overtime is compensated with time off within {few} months.",
        "Travel expenses are reimbursed at the applicable rates.",
        "Passwords must be changed every three months.",
        "{team} can answer any questions about payroll.",
        "Working from home is possible on up to two days a week by arrangement.",
        "If you would like to attend a training course, please agree this with your team lead.",
        "Customer data must not be stored on private devices.",
        "The annual appraisal usually takes place in {month}.",
        "The forms for this are on the intranet and are submitted digitally.",
        "There is a separate form on the intranet for {part}.",
        "Please agree any absences with your team in good time.",
        f"Our offices in {{city}} and {{city2}} open at 7{NBSP}am on weekdays.",
        "The works council is happy to help with any questions about working hours.",
    ),
)

DEVICES: Final = (
    "the type 8-40 heat pump",
    "the type 3-12 coffee machine",
    "the type 2-15 ventilation unit",
    "the type 20-5 dehumidifier",
    "the type 12-4 charger",
    "the type 4-60 label printer",
    "the type 150-2 pressure washer",
    "the type 210-1 table saw",
)

SYSTEMS: Final = (
    "the booking system",
    "the time-recording system",
    "the warehouse management system",
    "the customer database",
    "the ticketing system",
    "the membership database",
    "the room booking tool",
    "the ordering portal",
)

DETAILS: Final = (
    "Prerequisites",
    "Procedure",
    "Exceptions",
    "Responsibilities",
    "Deadlines",
    "A practical example",
    "Common mistakes",
    "Further notes",
    "Checklist",
    "Evidence required",
    "Forms and templates",
    "Special cases",
    "Transitional arrangements",
    "Emergency procedure",
    "Limit values",
    "Inspection intervals",
    "Costs and billing",
    "Questions",
    "Summary",
    "Background",
    "Rationale",
    "Period of validity",
    "Reporting channel",
    "Escalation",
    "Cover and deputies",
    "Records",
    "Worked example",
    "Step by step",
    "Practical tips",
    "What is not allowed",
    "Who decides?",
    "Timetable for {act}",
    "Responsibility for {act}",
    "Rules from {year} onwards",
    "Local arrangements in {city}",
    "Contact: {person}",
    "Dates in {month}",
    "Tasks for {team}",
    "Coordination with {org}",
    "Variant for the {city} site",
)

LONG_HEADINGS: Final = (
    "How to handle faults that occur outside regular working hours at weekends",
    "Transitional rules for all contracts that were signed before 1 January {year}",
    "How {team} deals with questions that cannot be clearly assigned to anyone",
    "Notes for anyone who is in charge of {act} for the first time",
    "Which documents must be submitted to {person} by the end of the month",
    "Agreement with {org} on the shared use of the rooms on the second floor",
    "Why we revised the previous rules in {month} and what changed as a result",
    "What the new rules mean for colleagues who are based in {city}",
)

SENTENCES: Final = (
    "Further information can be found in the appendix on pages {page_range}.",
    "This rule applies to all sites and departments with immediate effect.",
    "{person} is happy to answer any questions, including by phone.",
    "The information in this section is reviewed once a year.",
    "Deviations are only permitted after consultation with {team}.",
    "{team} is responsible for putting this into practice.",
    "The following points apply in addition to the general requirements.",
    "Changes compared with the previous version mainly concern this section.",
    "The template for this is on the intranet under Forms.",
    "Please check beforehand that all requirements are met.",
    "In case of doubt, {person} decides after consulting {team}.",
    "An example of this is given in the next section.",
    "The deadline is usually {few} weeks.",
    "There is a separate rule for special cases, which {person} can explain.",
    f"{{org}} covers the costs of around {{money}}, as agreed in last year{APOSTROPHE}s budget "
    "round.",
    "After the inspection, the result is recorded in writing.",
    "The rule was agreed with {team} {date}.",
    "Anything not covered here is decided by {person} case by case.",
    "Most feedback on the previous version called it {quote}.",
    f"The form for this is headed {_OPEN}Request for an exception{_CLOSE}.",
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
    continuation="part",
    section_word="Section",
)
