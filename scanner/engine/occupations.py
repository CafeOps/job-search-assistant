"""Other names that employers use for common jobs, so that "registered nurse" also finds "RN - Med Surg".

One line per job: what people type, then the other names. Add your own trade: it helps everyone who does that work."""
from __future__ import annotations

import re

_TABLE = """
nurse: rn, lpn, rgn
nursing assistant: cna, certified nursing assistant, patient care technician, care assistant, healthcare assistant, personal support worker
registered nurse: nurse, rn, staff nurse
staff nurse: nurse, rn, registered nurse
licensed practical nurse: lpn, lvn, practical nurse
care assistant: carer, caregiver, care worker, healthcare assistant, support worker, personal support worker, hca
care worker: care assistant, carer, caregiver, healthcare assistant, support worker, care associate
support worker: care worker, care assistant, carer, healthcare assistant, personal support worker, support assistant
personal support worker: psw, care aide, health care aide, continuing care assistant, home support worker, personal care aide, personal care assistant, caregiver, personal support assistant
healthcare assistant: health care assistant, hca, care assistant, healthcare support worker, nursing assistant, healthcare worker
home health aide: caregiver, personal care aide, home care aide, hha
medical assistant: clinical assistant, cma
pharmacy technician: pharmacy assistant
dental assistant: dental nurse
dental nurse: dental assistant
veterinary nurse: vet nurse, veterinary technician, vet tech, rvn
vet nurse: veterinary nurse, veterinary technician, vet tech, rvn
physiotherapist: physical therapist, physio
teaching assistant: classroom assistant, educational assistant, learning support assistant, paraprofessional, teacher's aide
early childhood educator: childcare, daycare, nursery practitioner, ece
early years practitioner: early years educator, nursery practitioner, nursery nurse, childcare practitioner, early childhood educator
nursery practitioner: early years practitioner, early years educator, nursery nurse, childcare practitioner, early childhood educator
childcare practitioner: nursery practitioner, early years practitioner, early years educator, nursery nurse
school secretary: school administrator, school office, secretary
social worker: case worker, caseworker
electrician: electrical technician
plumber: plumbing, pipefitter
carpenter: joiner, framer
welder: welding, fabricator
mechanic: automotive technician, vehicle technician, millwright
hvac technician: hvac, refrigeration
construction worker: construction labourer, construction laborer, labourer, laborer
truck driver: lorry driver, hgv driver, cdl, class 1 driver, az driver
delivery driver: courier, van driver
bus driver: coach driver, transit operator
warehouse worker: warehouse, order picker, material handler, picker, packer, storeperson
warehouse associate: warehouse, order picker, material handler, picker, packer, storeperson
forklift operator: forklift, reach truck
production worker: production operator, machine operator, assembler, assembly, factory
machine operator: production operator, machinist, cnc
cook: chef, line cook, kitchen
chef: cook, kitchen
kitchen helper: kitchen, dishwasher
server: waiter, waitress, wait staff
waiter: server, waitress, wait staff, waiting staff
waitress: server, waiter, wait staff, waiting staff
bartender: bar staff
barista: coffee, cafe
cashier: checkout, store associate, sales associate
sales associate: store associate, retail associate, sales assistant, shop assistant
shop assistant: sales assistant, store assistant, retail assistant, customer assistant, sales associate
retail assistant: sales assistant, shop assistant, store assistant, customer assistant, sales associate, retail associate, store associate
store manager: shop manager, retail manager, branch manager
housekeeper: housekeeping, room attendant, cleaner
cleaner: cleaning, janitor, custodian, housekeeper, domestic assistant
custodian: janitor, caretaker, cleaner
security guard: security officer
receptionist: reception, front desk
administrative assistant: administrative, admin assistant, office assistant, office administrator, secretary
office assistant: office administrator, administrative assistant, admin assistant, office clerk, office coordinator
office administrator: office assistant, administrative assistant, office coordinator, office manager
secretary: administrative assistant, office assistant
executive assistant: personal assistant, administrative assistant
customer service representative: customer service, customer support, call centre, call center, contact centre, client service
bookkeeper: bookkeeping, accounts assistant, accounting clerk
accountant: accounting, cpa
financial analyst: finance analyst, fp&a, financial planning and analysis, financial planning & analysis, investment analyst
accounts payable: ap clerk, ap specialist, ap analyst, ap administrator, invoice processing
accounts payable officer: accounts payable, accounts assistant
accounts payable clerk: accounts payable, ap clerk, ap specialist, ap analyst, ap administrator, invoice processing, purchase ledger
accounts receivable: ar clerk, ar specialist, ar analyst, collections specialist, collections officer, credit and collections
auditor: audit
bank teller: teller, personal banker, banking associate, banking advisor
financial advisor: financial adviser, financial planner, wealth advisor, investment advisor
controller: comptroller, finance manager, accounting manager
tax accountant: tax analyst, tax preparer, tax specialist
credit analyst: credit risk, credit adjudicator, lending
loan officer: mortgage specialist, mortgage agent, lending
underwriter: underwriting
claims adjuster: claims examiner, claims representative, claims specialist, claims analyst
risk analyst: risk management, risk specialist
compliance officer: compliance analyst, compliance specialist, aml, anti-money laundering
insurance agent: insurance broker, insurance advisor
payroll officer: payroll
payroll clerk: payroll
recruiter: talent acquisition
sales representative: sales rep, account executive
project manager: project lead, project coordinator
data analyst: reporting analyst, business intelligence, bi analyst, analytics
business analyst: process analyst, systems analyst
policy analyst: policy advisor, policy officer
software developer: software engineer, developer, programmer
software engineer: software developer, developer, programmer
it support: help desk, helpdesk, service desk, desktop support, it technician, technical support, it specialist, it analyst
help desk: helpdesk, service desk, it support, desktop support, it technician, technical support
systems administrator: system administrator, sysadmin, server administrator, windows administrator, linux administrator, infrastructure administrator, infrastructure analyst
sysadmin: systems administrator, system administrator, server administrator, infrastructure administrator, infrastructure analyst
service desk analyst: service desk, help desk, helpdesk, desktop support, it support, technical support
network administrator: network engineer, network technician, network analyst, network specialist
network engineer: network administrator, network technician, network analyst, network specialist
security analyst: cyber security, cybersecurity, information security, soc analyst
cloud engineer: cloud administrator, cloud specialist, devops, site reliability
database administrator: dba, database analyst, database engineer
qa tester: test analyst, software tester, qa analyst, qa engineer, test engineer
web developer: front end developer, frontend developer, full stack, web designer
paralegal: legal assistant, law clerk
lawyer: solicitor, attorney, counsel
hairdresser: hair stylist, stylist, barber
marketing coordinator: marketing specialist, marketing assistant, digital marketing, social media
graphic designer: visual designer, brand designer, digital designer
writer: copywriter, content writer, technical writer
lab technician: laboratory technician, laboratory assistant, lab assistant
veterinary technician: vet tech, veterinary assistant
paramedic: emt, emergency medical
event coordinator: event planner, events
flight attendant: cabin crew
real estate agent: realtor, real estate sales
librarian: library technician, library assistant
logistics coordinator: supply chain coordinator, shipping coordinator, transportation coordinator, dispatcher
buyer: procurement, purchasing
quality inspector: quality control, qc inspector, quality assurance inspector
gardener: landscaper, landscaping, groundskeeper
farm worker: farm hand, farm labourer, farm laborer
carer: care assistant, caregiver, healthcare assistant, support worker, personal support worker, care worker
caregiver: care assistant, carer, healthcare assistant, support worker, personal support worker, care worker
driver: courier, chauffeur
labourer: laborer, general labour, general labor
laborer: labourer, general labor
caretaker: janitor, custodian, site manager
teacher: teaching, tutor, instructor
nanny: babysitter, childminder, au pair
"""
# People often name the field and not the job. What to search for then | which titles count.
_FIELD_TABLE = """
nursing: nurse | nurse, rn, lpn, rgn, nursing
care, caring, care work, caregiving: care assistant, support worker | carer, caregiver, care assistant, care worker, healthcare assistant, support worker
healthcare, health care, medical: healthcare assistant, medical assistant | healthcare, health care, medical assistant, care assistant, nurse, clinic
cleaning, housekeeping: cleaner, housekeeper | cleaner, cleaning, housekeeper, housekeeping, janitor, custodian, room attendant, domestic assistant
cooking, kitchen: cook, kitchen helper | cook, chef, kitchen
hospitality, restaurant, hotel, food service: server, hotel | server, waiter, waitress, waiting staff, bartender, barista, host, hostess, hotel, restaurant, front desk, kitchen
driving, transport: driver | driver, courier, chauffeur
delivery: delivery driver | driver, courier, delivery
warehouse, warehousing, logistics: warehouse worker | warehouse, picker, packer, material handler, forklift, goods in, shipper, receiver, logistics, loader
factory, production, manufacturing: production worker | production, factory, assembler, assembly, machine operator, manufacturing
construction, building: construction worker | construction, labourer, laborer, carpenter, builder, site
labour, labor, general labour, general labor: labourer | labourer, laborer, general labour, general labor
landscaping, gardening: landscaper | landscaper, landscaping, gardener, gardening, groundskeeper
retail, shop, store, shop work: sales associate, retail assistant | store, shop, retail, cashier, sales associate, sales assistant, customer assistant
admin, administration, administrative, office, office work, clerical: administrative assistant, office assistant | administrative, administrator, admin, office, secretary, receptionist, clerk
reception: receptionist | receptionist, reception, front desk
customer service, customer support, call centre, call center: customer service representative | customer service, customer support, call centre, call center, contact centre, client service
teaching, education: teacher | teacher, teaching, tutor, instructor, educator, lecturer
childcare, child care, daycare: childcare worker, early childhood educator | childcare, child care, daycare, nursery, early childhood, nanny
security: security guard | security guard, security officer, security
accounting, bookkeeping, accounts: accounting clerk, bookkeeper | accountant, accounting, bookkeeper, bookkeeping, accounts, payroll, finance
finance, banking: finance, financial analyst, accounting clerk, bookkeeper | finance, financial, accountant, accounting, bookkeeper, bookkeeping, accounts, bank, banking, credit, payroll, investment
hr, human resources: human resources | human resources, hr, recruiter, talent acquisition
it, computers, tech support: it support | it support, help desk, helpdesk, service desk, desktop support, it technician, network, systems administrator
law, legal: legal assistant | legal, paralegal, law clerk, lawyer
plumbing: plumber | plumber, plumbing, pipefitter
welding: welder | welder, welding, fabricator
electrical: electrician | electrician, electrical
maintenance, repair, repairs: maintenance technician | maintenance, mechanic, handyman, repair, technician
beauty, hair, hairdressing, salon: hairdresser | hairdresser, hair stylist, stylist, barber, beautician, esthetician, nail technician
social work: social worker | social worker, case worker, caseworker, support worker
farming, agriculture: farm worker | farm, harvest, agricultural, orchard
engineering: engineer | engineer, engineering
painting, decorating: painter | painter, painting, decorator
roofing: roofer | roofer, roofing
baking, bakery: baker | baker, bakery, pastry
"""
OTHER_NAMES = {}
for _line in _TABLE.strip().splitlines():
    _name, _, _others = _line.partition(":")
    OTHER_NAMES[_name.strip()] = [x.strip() for x in _others.split(",")]
# "RN" is typed by registered nurses, so a short form also brings the full names.
FULL_NAMES = {}
for _name, _others in OTHER_NAMES.items():
    for _other in _others:
        if len(_other) <= 4:
            FULL_NAMES.setdefault(_other, []).append(_name)
FULL_NAMES.update(psw=["personal support worker", "caregiver"], csr=["customer service representative", "customer service"],
                  ta=["teaching assistant"], ea=["educational assistant", "executive assistant"])
FIELDS = {}
for _line in _FIELD_TABLE.strip().splitlines():
    _names, _, _rest = _line.partition(":")
    for _name in _names.split(","):
        FIELDS[_name.strip()] = tuple([x.strip() for x in part.split(",")] for part in _rest.split("|"))
# Not plurals. Words on -ics ("analytics", "logistics") and -ops ("devops") aren't either, but mechanics and paramedics are.
_ENDS_IN_S = {"sales", "operations", "communications", "resources", "services", "accounts", "arts", "sciences", "bus", "gas", "hvacs"}
_PEOPLE_ON_ICS = ("mechanics", "medics", "critics", "clerics")
# Words that say little alone. "Data analyst" must not become "data", or the data entry jobs come in.
VAGUE = {"worker", "assistant", "manager", "officer", "operator", "associate", "specialist", "coordinator", "representative", "staff", "member",
         "helper", "agent", "lead", "supervisor", "technician", "administrator", "analyst", "consultant", "engineer", "aide", "clerk", "attendant",
         "practitioner"}
SIBLINGS = ("assistant", "associate", "worker", "clerk", "coordinator", "administrator", "officer", "operator")
# Much the same kind of work under another name. At an employer that the user named, a "Program Coordinator" is worth a look for an office assistant.
_KIN = ({"assistant", "associate", "clerk", "coordinator", "administrator", "officer", "secretary", "receptionist"},
        {"worker", "operator", "labourer", "laborer", "helper", "assembler", "packer", "attendant"})


def roles(title):
    """What somebody with this title is: "Graduate Administrator & Academic Advisor" -> administrator, advisor.
    An "Assistant Professor" is a professor."""
    title = re.sub(r"\([^)]*\)", " ", title.lower())
    title = re.sub(r"\w+,(?=[^-\u2013]*\bor\b)", " ", title)        # "Assistant, Associate or Full Professor": the last word counts
    parts = re.split(r"\s[-\u2013|]\s|[,;:&]|\band\b", title)
    return {word for part in parts if part.split() for word in part.split()[-1].split("/")}


def kin_of(titles):
    """The roles that are close to the user's own titles."""
    mine = {role for t in titles for role in roles(str(t))}
    return set().union(*(group for group in _KIN if group & mine))


# Jobs that share the word but need another licence. They stay out, unless the user types them.
_ANOTHER_JOB = {"nurse": {"vet": ("veterinary", "vet"), "dental": ("dental nurse",), "nursery": ("nursery nurse",),
                          "associate": ("nursing associate", "nurse associate")}}


def another_job(titles):
    typed = " ".join(map(str, titles)).lower()
    out = []
    for word, others in _ANOTHER_JOB.items():
        if not re.search(rf"\b{word}s?\b", typed):
            continue
        for sign, names in others.items():
            if not re.search(rf"\b{sign}", typed):
                out += names
    return out


def field_words(titles):
    """The words of the same field: for a bookkeeper also "accountant", "accounts" and "payroll"."""
    fields = [[w for w in counts if w not in VAGUE] for _, counts in FIELDS.values()]
    return {w for f in fields if any(re.search(rf"\b{re.escape(x)}\b", str(t), re.I) for x in f for t in titles) for w in f}


def _bare(job):
    return re.sub(r"\s+(?:jobs?|positions?|roles?|vacanc(?:y|ies))$", "", job.strip().lower())


def one_of(job):
    """'Nurses', 'truck driver jobs' -> 'nurse', 'truck driver'."""
    job = _bare(job)
    last = (job.split() or [""])[-1]
    if last in _ENDS_IN_S or last.endswith("ops") or (last.endswith("ics") and not last.endswith(_PEOPLE_ON_ICS)):
        return job
    job = re.sub(r"(?<=\w\w)ies$", "y", re.sub(r"(ss|sh|ch|x)es$", r"\1", job))
    return re.sub(r"(?<=[^\Wsu])s$", "", job)


def field(typed):
    """Somebody who types 'nursing' or 'cleaning jobs' names a field. -> (what to search for, titles that count), or None."""
    typed = typed.strip().lower()
    return FIELDS.get(typed) or FIELDS.get(re.sub(r"\s+(?:jobs?|work|positions?|roles?)$", "", typed)) or FIELDS.get(one_of(typed))


def _is_known(words):
    """Is it a job or a field by itself, as far as the tables know?"""
    return bool(field(words)) or one_of(words) in OTHER_NAMES


def jobs_in(answers):
    """'cook/chef', 'cook or chef', 'cook and chef' -> cook, chef. But a 'health and safety officer' is one job."""
    out = []
    for a in answers:
        one_job = re.match(r"\w{1,3}\s*/\s*\w{1,3}\s+\w", a.strip())        # "AP/AR clerk", "UI/UX designer". But "Nurse / RN" is two
        for part in re.split(r"\s+or\s+" if one_job else r"\s+or\s+|(?<=\w\w)\s*/\s*(?=\w\w)", a.strip()):
            both = re.split(r"\s+(?:and|&)\s+", part)
            out += both if len(both) > 1 and all(map(_is_known, both)) else [part]
    return [x for x in out if x.strip()]


def search_words(answers):
    """What to look for on the job sites. A title stays as the user typed it, a field becomes jobs."""
    out = []
    for job in jobs_in(answers):
        found = field(job)
        if found:
            out += found[0]
        else:
            one = one_of(job)
            out.append(job.strip() if one == job.strip().lower() else one)
    return list(dict.fromkeys(out))


def title_words(answers):
    """The jobs as typed, plus the names that other employers use for them."""
    out = []
    for job in jobs_in(answers):
        if field(job):
            out += field(job)[1]
            continue
        job = one_of(job)
        parts = job.split()
        out.append(job)
        if job in OTHER_NAMES:
            out += OTHER_NAMES[job]
        elif job in FULL_NAMES:
            out += FULL_NAMES[job]
        elif len(parts) > 1 and parts[-1] not in VAGUE:
            out.append(parts[-1])                                                   # "pediatric nurse" also keeps "Nurse, Children's Ward"
        elif len(parts) > 1 and parts[-1] in SIBLINGS:
            out += [f"{' '.join(parts[:-1])} {x}" for x in SIBLINGS]                # "finance assistant" also keeps "Finance Officer"
    return list(dict.fromkeys(out))
