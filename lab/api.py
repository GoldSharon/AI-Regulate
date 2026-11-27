import os
from datetime import date
import httpx
from contextlib import asynccontextmanager
from hmac import compare_digest
from typing import Annotated, Literal
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import corpus, overview, pdf_intake, review_replies, rule_changes, store, tickets, web_sources


@asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(store.initialize)
    yield


app = FastAPI(title='Clausework local demo', lifespan=lifespan)


class EventRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    document: Literal['DEMO-VA-01', 'DEMO-VA-02', 'DEMO-VA-03', 'RBI-DEMO-1', 'RBI-DEMO-2', 'RBI-DEMO-3']


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    decision: Literal['approve', 'edit', 'reject']
    revision: int = Field(ge=1, strict=True)
    note: str = Field(min_length=1, max_length=6000, description=(
        'Explain the decision. To approve a materially edited interpretation, begin with “Evidence checked:” '
        'and describe the evidence you verified.'))
    answer: str | None = Field(default=None, min_length=1, max_length=16000)
    action: str | None = Field(default=None, min_length=1, max_length=16000)
    severity: Literal['high','medium','low','informational'] | None = None


def officer(key: Annotated[str | None, Header(alias='X-Officer-Key')] = None):
    expected = os.getenv('OFFICER_KEY', '')
    actor = os.getenv('OFFICER_ID', '').strip()
    if not expected.strip() or not actor:
        raise HTTPException(503, 'Officer review is not configured on this server.')
    if not key or not compare_digest(key.encode(), expected.encode()):
        raise HTTPException(403, 'Valid officer credentials are required.')
    return actor


@app.get('/health')
def health():
    try:
        with store.connect() as conn:
            conn.execute('SELECT 1 FROM clausework_lab.cases LIMIT 0')
    except psycopg.Error:
        raise HTTPException(503, 'Case store is unavailable.') from None
    return {'status': 'ok'}


@app.get('/api/cases')
def list_cases():
    return store.cases()


@app.get('/api/departments/overview')
def department_overview(response: Response):
    response.headers['Cache-Control'] = 'no-store'
    return overview.overview()


@app.get('/api/departments/{department}/policies')
def department_policies(department: Literal['RBI', 'SEBI', 'IRDAI'], response: Response):
    response.headers['Cache-Control'] = 'no-store'
    return rule_changes.department_policies(department)


@app.get('/api/rule-baseline')
def rule_baseline():
    return rule_changes.baseline()


@app.get('/api/rule-changes')
def list_rule_changes(department: Literal['RBI', 'SEBI', 'IRDAI'] | None = None):
    return rule_changes.register(department)


@app.get('/api/rule-changes/{finding_id}')
def rule_comparison(finding_id: UUID):
    try:
        result = rule_changes.comparison(finding_id)
    except (ValueError, OSError, RuntimeError):
        raise HTTPException(409, 'The cited evidence snapshot could not be verified. Comparison withheld.') from None
    if result is None:
        raise HTTPException(404, 'Finding not found.')
    return result


@app.get('/api/rule-changes/{finding_id}/earlier-pdfs')
def earlier_pdf_options(finding_id: UUID):
    return rule_changes.earlier_pdfs(finding_id)


@app.get('/api/rule-changes/{finding_id}/earlier-pdfs/{case_id}')
def earlier_pdf_clauses(finding_id: UUID, case_id: UUID):
    try:
        result = rule_changes.earlier_pdfs(finding_id, case_id)
    except (ValueError, OSError, RuntimeError):
        raise HTTPException(409, 'Earlier PDF snapshot could not be verified.') from None
    if result is None:
        raise HTTPException(404, 'No eligible earlier PDF with this case ID.')
    return result


def intake_receipt(receipt):
    port = os.getenv('UPLOAD_INBOX_PORT', '')
    if port.isdecimal() and 0 < int(port) <= 65535:
        receipt['inbox_url'] = f'http://127.0.0.1:{port}/'
    return receipt


@app.post('/api/documents', status_code=202)
async def upload_document(request: Request, title: Annotated[str, Query(min_length=1, max_length=160)], issued: date, department: Literal['RBI','SEBI','IRDAI'],
                          reporting_unit: Annotated[str, Query(max_length=100)] = ''):
    if request.headers.get('content-type','').split(';')[0] != 'application/pdf':
        raise HTTPException(415, 'Select a PDF file.')
    body = bytearray()
    async for chunk in request.stream():
        if len(chunk) + len(body) > pdf_intake.LIMIT:
            raise HTTPException(413, 'Maximum PDF size is 5 MiB.')
        body.extend(chunk)
    try:
        receipt = await run_in_threadpool(pdf_intake.ingest, bytes(body), title, issued, reporting_unit=reporting_unit, department=department)
        return intake_receipt(receipt)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None


@app.get('/api/documents/{document}')
def original_pdf(document: str):
    with store.connect() as conn:
        row = conn.execute('SELECT body FROM clausework_lab.uploads WHERE document=%s',(document,)).fetchone()
    if not row:
        raise HTTPException(404, 'Uploaded PDF not found.')
    return Response(row['body'], media_type='application/pdf', headers={'Content-Disposition':'attachment; filename="source.pdf"','X-Content-Type-Options':'nosniff'})


class LinkedDocument(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    url: str = Field(max_length=2048)
    title: str = Field(min_length=1,max_length=160)
    issued: date
    department: Literal['RBI','SEBI','IRDAI']
    reporting_unit: str = Field(default='',max_length=100)


@app.post('/api/documents/from-website',status_code=202)
def linked_document(request: LinkedDocument):
    try:
        url = web_sources.official_url(request.url)
        receipt = pdf_intake.ingest(web_sources.fetch_bytes(url,pdf_intake.LIMIT),request.title,request.issued,url,request.reporting_unit,department=request.department)
        return intake_receipt(receipt)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None
    except httpx.HTTPError:
        raise HTTPException(502,'The regulator did not return the PDF. No case queued.') from None


@app.get('/api/cases/{id}/versions')
def case_versions(id: UUID, before: int | None = None):
    return store.versions('case', id, before)


@app.get('/api/cases/{id}/versions/{number}')
def case_version(id: UUID, number: int):
    record = store.version('case', id, number)
    if not record:
        raise HTTPException(404, 'Case version not found.')
    return record


@app.post('/api/events', status_code=202)
def create_event(request: EventRequest):
    try:
        fingerprint = corpus.fingerprint(request.document)
    except (OSError, KeyError, TypeError, ValueError):
        raise HTTPException(503, 'Runtime evidence could not be verified. No event was queued.') from None
    return store.event(request.document, fingerprint)


@app.post('/api/findings/{id}/review')
def review_finding(id: UUID, request: ReviewRequest, actor: Annotated[str, Depends(officer)]):
    try:
        return store.review(id, actor=actor, **request.model_dump())
    except LookupError:
        raise HTTPException(404, 'Finding not found.') from None
    except store.ReviewConflict as exc:
        raise HTTPException(409, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


class EmailReply(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=1,strict=True)
    text: str = Field(min_length=1,max_length=5500)
    delivery: Literal['demo','manual'] = 'demo'
    request_id: UUID | None = None


class InboxDecision(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=1,strict=True)
    text: str = Field(min_length=1,max_length=5500)


@app.post('/api/inbox-requests/{request_id}/findings/{id}/reply',status_code=202)
def mailbox_decision(request_id: UUID, id: UUID, request: InboxDecision, response: Response,
                     capture: Annotated[str,Header(alias='X-Mailpit-Message',pattern='^[A-Za-z0-9]{16,64}$')]):
    response.headers['Cache-Control'] = 'no-store'
    if os.getenv('DEMO_REVIEW_REPLIES')!='1' or os.getenv('DEMO_MAILBOX_SIGNOFF')!='1':
        raise HTTPException(404,'Local mailbox sign-off is not enabled.')
    with store.connect() as conn:
        parent=conn.execute('''SELECT recipient,updated_at FROM clausework_lab.upload_mail
            WHERE id=%s AND purpose='review' AND status='accepted' ''',(request_id,)).fetchone()
    try:
        if not parent or not review_replies.mailbox_request_matches(request_id,capture,parent['recipient'],parent['updated_at']):
            raise HTTPException(403,'Open the original department approval email in Mailpit to confirm this decision.')
    except (httpx.HTTPError,KeyError,ValueError,TypeError) as error:
        raise HTTPException(503,'Could not verify the original email with Mailpit. No reply was sent.') from error
    return queue_email_decision(id,request.revision,request.text,'local demo mailbox',False,request_id)


@app.post('/api/findings/{id}/email-reply',status_code=202)
def email_reply(id: UUID, request: EmailReply, response: Response, actor: Annotated[str,Depends(officer)]):
    response.headers['Cache-Control'] = 'no-store'
    if os.getenv('DEMO_REVIEW_REPLIES')!='1':
        raise HTTPException(404,'Email replies are not enabled.')
    return queue_email_decision(id,request.revision,request.text,actor,request.delivery=='manual',request.request_id)


def queue_email_decision(id,revision,text,actor,manual,request_id):
    try:
        return review_replies.authorize(id,revision,text,actor,manual,request_id=request_id)
    except LookupError as error:
        raise HTTPException(404,str(error)) from None
    except store.ReviewConflict as error:
        raise HTTPException(409,str(error)) from None
    except ValueError as error:
        raise HTTPException(422,str(error)) from None


@app.get('/api/inbox-requests/{id}')
def inbox_request(id: UUID, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    if os.getenv('DEMO_REVIEW_REPLIES')!='1':
        raise HTTPException(404,'Inbox replies are not enabled.')
    with store.connect() as conn:
        parent = conn.execute('''SELECT mail.recipient,mail.case_id,mail.updated_at,coalesce(upload.title,work.document) AS title
            FROM clausework_lab.upload_mail mail JOIN clausework_lab.cases work ON work.id=mail.case_id
            JOIN clausework_lab.dashboard_case_scope scope ON scope.id=work.id AND scope.department=mail.department
            LEFT JOIN clausework_lab.uploads upload ON upload.document=work.document
            WHERE mail.id=%s AND mail.purpose='review' AND mail.status='accepted'
            AND mail.recipient=lower(scope.department)||'-approver@example.test' ''',(id,)).fetchone()
        if not parent:
            raise HTTPException(404,'This message is not a delivered department approval request.')
        findings=conn.execute('''SELECT finding.id,finding.ordinal+1 AS number,finding.revision,finding.status,
            finding.payload->>'answer' AS answer, finding.payload->'citations' AS citations,
            EXISTS (SELECT 1 FROM clausework_lab.history h WHERE h.finding_id=finding.id AND h.created_at>%s) AS changed_since_mail
            FROM clausework_lab.findings finding WHERE finding.case_id=%s ORDER BY finding.ordinal''',(parent['updated_at'],parent['case_id'])).fetchall()
    return {'title':parent['title'],'case_id':parent['case_id'],'sender':parent['recipient'],'reply_to':review_replies.INTAKE,
            'mailbox_signoff':os.getenv('DEMO_MAILBOX_SIGNOFF')=='1','findings':findings}


@app.get('/api/email-replies/{id}')
def reply_status(id: UUID, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    with store.connect() as conn:
        row = conn.execute("SELECT CASE WHEN state IN ('queued','waiting') AND expires_at<=now() THEN 'expired' ELSE state END AS state,detail FROM clausework_lab.review_replies WHERE id=%s",(id,)).fetchone()
    if not row:
        raise HTTPException(404,'Reply receipt not found.')
    return row


@app.get('/api/tasks')
def list_tasks():
    return store.tasks()


class RoutingRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    recipients: list[Annotated[str,Field(min_length=3,max_length=254)]] = Field(max_length=50)
    revision: int = Field(ge=0,strict=True)


@app.get('/api/alert-recipients')
def alert_recipients(response: Response,actor: Annotated[str,Depends(officer)]):
    response.headers['Cache-Control']='private, no-store'
    return tickets.routing()


@app.put('/api/alert-recipients')
def set_alert_recipients(request: RoutingRequest,actor: Annotated[str,Depends(officer)]):
    try:
        return tickets.save_routing(request.recipients,request.revision,actor)
    except store.ReviewConflict as error:
        raise HTTPException(409,str(error)) from None
    except ValueError as error:
        raise HTTPException(422,str(error)) from None


@app.get('/api/tickets')
def list_tickets():
    return tickets.register()


@app.get('/api/tickets/{id}/history')
def ticket_history(id: UUID,before: int | None=None):
    return store.versions('ticket',id,before)


class TicketAction(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['start','resolve','queue_held','retry_failed']


@app.post('/api/tickets/{id}/actions')
def ticket_action(id: UUID,request: TicketAction,actor: Annotated[str,Depends(officer)]):
    try:
        return tickets.update(id,request.action,actor)
    except LookupError:
        raise HTTPException(404,'Ticket not found.') from None
    except store.ReviewConflict as error:
        raise HTTPException(409,str(error)) from None
