"""Report a fact: a reader says a species page states something wrong.

Until now "Report a fact" opened a prefilled email, so a report arrived as
prose in the support inbox, with nothing to sort or count it by. This route
keeps the same report as a row: which species, which field, what the page
said, what the reader believes instead, and their note.

A report is not evidence. It is never a Claim, nothing here writes to a
catalog table, and no resolver, recompute or sync reads this one (it is not
in models.CATALOG_ROWS, so filing a report does not even stamp a new catalog
generation). A reader's value enters the catalog only the way any value
does: someone researches it and cites it to an Authority (CONTEXT.md, "a
value nobody claimed does not exist"). That matters most on the harm-capable
fields, which never accept a value that was not cited to the species
(ADR 0007, ADR 0008); a report on one is flagged `harm_capable` so the
operator can read those first, and that flag is all it changes.

What the page said is taken on the server, from the client's own view of the
species (SpeciesRead), so it can never carry a passage ADR 0003 keeps
server-side, and a field that only the server holds cannot be named at all.

No shipped client calls this yet: the app still sends a report by email.
The client change that switches over must update site/privacy.html
("Messages you send us", and the list of what account deletion erases) and
docs/app-store/app-privacy.md in the same change, since a report then lands
in the database instead of the inbox.
"""
import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func
from sqlmodel import Session, select

from app.data.claims.resolve import HARM_CAPABLE
from app.db.database import get_session
from app.deps import get_current_user
from app.models.models import FactReport, Species, User
from app.models.schemas import (
    FACT_REPORT_OTHER, FactReportCreate, FactReportRead, FactReportReceipt,
    SpeciesRead,
)
from app.rate_limit import FACT_REPORT_LIMIT, limiter
from app.routers.census import require_operator

logger = logging.getLogger("plantadvocate.fact_reports")

#: How many reports one account may file in a rolling day. The per-client
#: rate limit (FACT_REPORT_LIMIT) is kept in memory and keyed by network
#: address; this one is counted in the database, so it holds across restarts
#: and across addresses. Nobody reading species pages finds twenty wrong
#: facts in a day.
MAX_REPORTS_PER_ACCOUNT_PER_DAY = 20
REPORT_WINDOW = timedelta(days=1)

#: Every report route answers only a signed-in caller, as the species routes
#: do: a report is filed from a species page, and the app shows those only
#: after sign-in.
router = APIRouter(prefix="/species", tags=["fact reports"])

#: The operator's reading list (see census.require_operator): 404 while no
#: operator credential is configured, and left out of the published schema.
operator_router = APIRouter(prefix="/fact-reports", tags=["fact reports"])


#: The sentences a page shows in place of a harm-capable flag, and the flag
#: each one says. A reader disputing the toxicity sentence is disputing
#: `toxic_to_pets`, and the operator should see it flagged as such.
SAID_IN_WORDS = {
    "toxicity_description": "toxic_to_pets",
    "edibility_note": "is_edible",
}


def is_harm_capable(field: str) -> bool:
    """Whether a report on `field` disputes a harm-capable value, directly
    or through the sentence a page shows for one."""
    return SAID_IN_WORDS.get(field, field) in HARM_CAPABLE


def shown_value(species: Species, field: str):
    """What the species page was built from for `field`, as the client got
    it, or None for a report filed under "other"."""
    if field == FACT_REPORT_OTHER:
        return None
    return SpeciesRead.model_validate(species).model_dump(mode="json").get(field)


@router.post("/{species_id}/fact-reports", response_model=FactReportReceipt,
             status_code=201)
@limiter.limit(FACT_REPORT_LIMIT)
def report_fact(request: Request, species_id: int, payload: FactReportCreate,
                user: User = Depends(get_current_user),
                session: Session = Depends(get_session)):
    """Record a reader's report that a fact on this species looks wrong.

    Stores the report and nothing else: the species, its claims and every
    value the app shows stay exactly as they were."""
    species = session.get(Species, species_id)
    if species is None:
        raise HTTPException(status_code=404, detail="Species not found")

    since = datetime.utcnow() - REPORT_WINDOW
    filed = session.exec(
        select(func.count()).select_from(FactReport)
        .where(FactReport.user_id == user.id)
        .where(FactReport.created_at >= since)
    ).one()
    if filed >= MAX_REPORTS_PER_ACCOUNT_PER_DAY:
        raise HTTPException(
            status_code=429,
            detail="This account has sent the most reports a day allows. "
                   "Try again tomorrow.")

    report = FactReport(
        user_id=user.id,
        species_id=species.id,
        scientific_name=species.scientific_name,
        field=payload.field,
        harm_capable=is_harm_capable(payload.field),
        shown_value=shown_value(species, payload.field),
        claimed_value=payload.claimed_value,
        note=payload.note,
    )
    session.add(report)
    session.commit()
    session.refresh(report)
    # The reader's words stay out of the log; the operator reads them from
    # the list below.
    logger.info("fact report %s filed: species %s, field %s%s", report.id,
                report.species_id, report.field,
                " (harm-capable)" if report.harm_capable else "")
    return FactReportReceipt.model_validate(report)


@operator_router.get("", response_model=list[FactReportRead],
                     dependencies=[Depends(require_operator)],
                     include_in_schema=False)
def list_fact_reports(limit: int = Query(default=100, ge=1, le=500),
                      session: Session = Depends(get_session)):
    """The newest reports first, for the operator to research. Who filed
    each one is not part of the answer: checking a fact does not need it."""
    rows = session.exec(
        select(FactReport)
        .order_by(FactReport.created_at.desc(), FactReport.id.desc())
        .limit(limit)
    ).all()
    return [FactReportRead.model_validate(r) for r in rows]


def delete_fact_reports_of(session: Session, user_id: str) -> None:
    """Account deletion: a report carries the reader's own words, so it goes
    with the account. Flushes; the caller commits."""
    for report in session.exec(
            select(FactReport).where(FactReport.user_id == user_id)).all():
        session.delete(report)
    session.flush()
