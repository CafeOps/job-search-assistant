"""Other names that employers use for common jobs, so that "registered nurse" also finds "RN - Med Surg".

One line per job: what people type, then the other names. Add your own trade: it helps everyone who does that work."""
from __future__ import annotations

import re

_TABLE = """
registered nurse: nurse, rn, staff nurse
staff nurse: nurse, rn, registered nurse
licensed practical nurse: lpn, lvn, practical nurse
care assistant: carer, caregiver, healthcare assistant, support worker, personal support worker, hca
home health aide: caregiver, personal care aide, home care aide, hha
medical assistant: clinical assistant, cma
pharmacy technician: pharmacy assistant
dental assistant: dental nurse
physiotherapist: physical therapist, physio
teaching assistant: classroom assistant, educational assistant, learning support assistant, paraprofessional, teacher's aide
early childhood educator: childcare, daycare, nursery practitioner, ece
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
warehouse worker: warehouse, order picker, material handler, picker, packer
forklift operator: forklift, reach truck
production worker: production operator, machine operator, assembler, assembly, factory
machine operator: production operator, machinist, cnc
cook: chef, line cook, kitchen
chef: cook, kitchen
kitchen helper: kitchen, dishwasher
server: waiter, waitress, wait staff
waiter: server, waitress, wait staff
bartender: bar staff
barista: coffee, cafe
cashier: checkout, store associate, sales associate
sales associate: store associate, retail associate, sales assistant, shop assistant
shop assistant: sales assistant, store assistant, retail assistant, customer assistant, sales associate
store manager: shop manager, retail manager, branch manager
housekeeper: housekeeping, room attendant, cleaner
cleaner: cleaning, janitor, custodian, housekeeper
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
accountant: accounting
accounts payable officer: accounts payable, accounts assistant
payroll officer: payroll
recruiter: talent acquisition
sales representative: sales rep, account executive
project manager: project lead, project coordinator
data analyst: reporting analyst, business intelligence, bi analyst, analytics
business analyst: process analyst
software developer: software engineer, developer, programmer
software engineer: software developer, developer, programmer
it support: help desk, helpdesk, service desk, desktop support, it technician
paralegal: legal assistant, law clerk
lawyer: solicitor, attorney, counsel
hairdresser: hair stylist, stylist, barber
gardener: landscaper, landscaping, groundskeeper
farm worker: farm hand, farm labourer, farm laborer
"""
OTHER_NAMES = {name.strip(): [x.strip() for x in others.split(",")] for name, _, others in (line.partition(":") for line in _TABLE.strip().splitlines())}
# Words that say little alone. "Data analyst" must not become "data", or the data entry jobs come in.
VAGUE = {"worker", "assistant", "manager", "officer", "operator", "associate", "specialist", "coordinator", "representative", "staff", "member",
         "helper", "agent", "lead", "supervisor", "technician", "administrator", "analyst", "consultant", "engineer", "aide", "clerk", "attendant"}
SIBLINGS = ("assistant", "associate", "worker", "clerk", "coordinator", "administrator", "officer", "operator")
# Much the same kind of work under another name. At an employer that the user named, a "Program Coordinator" is worth a look for an office assistant.
_KIN = ({"assistant", "associate", "clerk", "coordinator", "administrator", "officer", "secretary", "receptionist"},
        {"worker", "operator", "labourer", "laborer", "helper", "assembler", "packer", "attendant"})


def roles(title):
    """What somebody with this title is: "Graduate Administrator & Academic Advisor" -> administrator, advisor. An "Assistant Professor" is a professor."""
    title = re.sub(r"\([^)]*\)", " ", title.lower())
    title = re.sub(r"\w+,(?=[^-\u2013]*\bor\b)", " ", title)        # "Assistant, Associate or Full Professor": the last word counts
    parts = re.split(r"\s[-\u2013|]\s|[,;:&]|\band\b", title)
    return {word for part in parts if part.split() for word in part.split()[-1].split("/")}


def kin_of(titles):
    """The roles that are close to the user's own titles."""
    mine = {role for t in titles for role in roles(str(t))}
    return set().union(*(group for group in _KIN if group & mine))


def title_words(titles):
    """The jobs as typed, plus the names that other employers use for them."""
    out = [t.lower() for t in titles]
    for t in out[:]:
        words = t.split()
        if t in OTHER_NAMES:
            out += OTHER_NAMES[t]
        elif len(words) > 1 and words[-1] not in VAGUE:
            out.append(words[-1])                                                   # "pediatric nurse" also keeps "Nurse, Children's Ward"
        elif len(words) > 1 and words[-1] in SIBLINGS:
            out += [f"{' '.join(words[:-1])} {x}" for x in SIBLINGS]                # "finance assistant" also keeps "Finance Officer"
    return list(dict.fromkeys(out))
