"""Integration tests. LAB_TEST_DATABASE_URL must permit creating a disposable database."""

import json
import os
import unittest
import httpx
from concurrent.futures import ThreadPoolExecutor
from email.message import EmailMessage
from threading import Barrier, Event
from unittest.mock import patch
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from lab import agent_api, api, corpus, mailer, monitor, review_replies, store, tickets, upload_mail, web_sources


DOCUMENT = 'DEMO-VA-01'
KEY = 'store-test-officer-secret'


def draft(kind='gap', **changes):
    quote = 'Review active supplier accounts weekly.'
    return dict({'kind': kind, 'answer': 'Weekly review applies.', 'actor': 'Operations', 'deadline': 'Weekly',
                 'severity': 'medium', 'owner': 'Operations', 'action': 'Document the weekly review.',
                 'citations': [{'id': 'DEMO-VA-01 §4.2', 'document': DOCUMENT, 'locator': 'p. 1, §4.2', 'quote': quote}],
                 'verification': {'citations_valid': True, 'judge': 'supported'}, 'trust': {'score': 0.95},
                 'question': 'Who needs to act?', 'contexts': [quote]}, **changes)


def simultaneous(function, arguments):
    barrier = Barrier(len(arguments))

    def start(argument):
        barrier.wait(timeout=10)
        return function(argument)

    with ThreadPoolExecutor(max_workers=len(arguments)) as pool:
        return list(pool.map(start, arguments))


@unittest.skipUnless(os.getenv('LAB_TEST_DATABASE_URL'), 'Set LAB_TEST_DATABASE_URL for real PostgreSQL/pgvector tests')
class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = os.environ['LAB_TEST_DATABASE_URL']
        name = 'cw_store_test_' + uuid4().hex
        admin = psycopg.connect(url, autocommit=True)
        cls.addClassCleanup(admin.close)
        admin.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        cls.addClassCleanup(admin.execute, sql.SQL('DROP DATABASE {}').format(sql.Identifier(name)))
        cls.enterClassContext(patch.dict(os.environ, DATABASE_URL=make_conninfo(url, dbname=name),
                                         LEASE_SECONDS='120', OFFICER_KEY=KEY, OFFICER_ID='test-officer'))
        cls.client = cls.enterClassContext(TestClient(api.app))

    def setUp(self):
        with store.connect() as conn:
            conn.execute('TRUNCATE clausework_lab.cases CASCADE')

    def handoff(self, *findings, **options):
        store.event(DOCUMENT, 'pinned-snapshot')
        claim = store.claim()
        self.assertTrue(store.finish(claim['id'], claim['token'], list(findings), [], **options))
        return self.client.get('/api/cases').json()[0]

    def review(self, item, decision='approve', note='Read the supporting evidence.', **changes):
        return self.client.post(f"/api/findings/{item['id']}/review", headers={'X-Officer-Key': KEY},
                                json={'revision': item['revision'], 'decision': decision, 'note': note, **changes})

    def test_source_center_pdf_to_worker_evidence(self):
        body = (corpus.ROOT/'sources/DEMO-VA-01.pdf').read_bytes()
        url = '/api/documents?title=Uploaded+circular&issued=2026-06-01&department=RBI&reporting_unit=SBI'
        upload = lambda data: self.client.post(url,content=data,headers={'Content-Type':'application/pdf'})
        self.assertEqual(upload(b'%PDF-unreadable').status_code,422)
        self.assertEqual(upload(b'x'*(5*1024*1024+1)).status_code,413)
        first = upload(body)
        self.assertEqual(first.status_code,202,first.text)
        receipt = first.json()
        self.assertEqual(upload(body).json(),receipt)
        self.assertEqual(self.client.get('/api/documents/'+receipt['document']).content,body)
        case = store.claim()
        manifest,index,fingerprint = corpus.load_document(case['document'])
        evidence = corpus.Corpus(case['document'],manifest,index)
        self.assertEqual(case['fingerprint'],fingerprint)
        self.assertTrue(all(evidence.records[key]['locator'].startswith('PDF p.') for key in evidence.focal))
        self.assertTrue({'MOCK-POL','MOCK-REG'} <= {row['document'] for row in evidence.records.values()})
        self.assertEqual(store.cases()[0]['title'],'Uploaded circular')
        self.assertEqual(store.cases()[0]['reporting_unit'],'SBI')
        self.assertEqual(self.client.post(url.replace('unit=SBI','unit=Other'),content=body,headers={'Content-Type':'application/pdf'}).status_code,422)
        self.assertEqual(self.client.post(url.replace('2026-06-01','2026-05-01'),content=body,headers={'Content-Type':'application/pdf'}).status_code,422)
        target = 'https://www.rbi.org.in/example.pdf'
        with patch.object(web_sources,'fetch_bytes',return_value=body) as fetch:
            self.assertEqual(self.client.post('/api/documents/from-website',json={'url':target,'issued':'2026-06-01','title':'Second receipt','department':'RBI'}).json()['id'],case['id'])
            self.assertEqual(self.client.post('/api/documents/from-website',json={'url':'http://localhost/local.pdf','issued':'2026-06-01','title':'Bad','department':'RBI'}).status_code,422)
            fetch.assert_called_once()

    def test_department_overview_uses_measured_inventory_and_current_reviews(self):
        def snapshot():
            response = self.client.get('/api/departments/overview')
            self.assertEqual(response.headers['cache-control'], 'no-store')
            return response.json()

        self.assertEqual(snapshot()['totals']['sources'], 0)
        case = self.handoff(draft(severity='high'), draft('changed', severity='informational'),
                            inventory=[{'duties': [{'id': 'first'}, {'id': 'second'}, {'id': 'unmapped'}]}])
        before = snapshot()
        self.assertEqual(before['unassigned_findings'], 2)
        self.assertEqual(before['totals']['new_obligations'], 3)
        self.assertEqual(before['departments']['IRDAI']['findings'], 0)
        with store.connect() as conn:
            conn.execute('INSERT INTO clausework_lab.case_departments VALUES (%s,%s)', (case['id'], 'IRDAI'))
        observed = snapshot()['departments']['IRDAI']
        self.assertEqual((observed['pending'], observed['high'], observed['low'], observed['still_open']), (2,1,0,0))
        self.assertIsNone(observed['sensitive_fields'])
        self.assertEqual(self.review(case['findings'][0]).status_code, 200)
        self.assertEqual(self.review(case['findings'][1], decision='reject').status_code, 200)
        reviewed = snapshot()['departments']['IRDAI']
        self.assertEqual((reviewed['approved'],reviewed['rejected'],reviewed['pending'],reviewed['still_open']), (1,1,0,1))
        ticket = tickets.register()[0]['id']
        tickets.update(ticket, 'start', 'test-officer')
        tickets.update(ticket, 'resolve', 'test-officer')
        self.assertEqual(snapshot()['totals']['still_open'], 0)
        store.event('RBI-DEMO-2', 'pinned-rbi')
        incomplete = snapshot()
        self.assertEqual(incomplete['departments']['RBI']['sources'], 1)
        self.assertIsNone(incomplete['departments']['RBI']['new_obligations'])
        self.assertIsNone(incomplete['totals']['new_obligations'])
        self.assertEqual(incomplete['unassigned_findings'], 0)
        with store.connect() as conn:
            conn.execute("UPDATE clausework_lab.cases SET created_at=now()-interval '31 days'")
        self.assertEqual(snapshot()['totals']['new_obligations'], 0)

    def test_rule_comparisons_reopen_pinned_sources_and_do_not_change_policy(self):
        policy = self.client.get('/api/rule-baseline').json()
        self.assertIn('P-17', {entry['id'] for entry in policy})
        self.assertNotIn('DEMO-P24', {entry['document'] for entry in policy})
        document = 'DEMO-VA-02'
        manifest, index, digest = corpus.load_document(document)
        records = corpus.Corpus(document, manifest, index).records
        def cite(key):
            row = records[key]
            return {**{name: row[name] for name in ('id','document','locator','source_sha256')},
                    'quote':row['text'], 'start':0, 'end':len(row['text'])}
        cited = [cite(key) for key in ('DEMO-VA-02 §2.1','P-17','C-17','DEMO-VA-01 §4.2','DEMO-VA-01 §6.1')]
        case = store.event(document, digest)
        claim = store.claim()
        self.assertTrue(store.finish(claim['id'], claim['token'], [draft('changed', citations=cited),
            draft('covered', citations=cited[:3]+cited[-1:]), draft(citations=[{**cited[0], 'end':1}, *cited[1:]])], []))
        with store.connect() as conn:
            conn.execute('INSERT INTO clausework_lab.case_departments VALUES (%s,%s)', (case['id'], 'SEBI'))
        url = '/api/rule-changes'
        rows = self.client.get(url+'?department=SEBI').json()
        self.assertEqual(len(rows), 3)
        self.assertEqual(self.client.get(url+'?department=RBI').json(), [])
        detail_url = url+'/'+rows[0]['id']
        detail = self.client.get(detail_url).json()
        self.assertEqual([item['id'] for item in detail['prior']], ['DEMO-VA-01 §4.2'])
        self.assertIn('7 days', detail['prior'][0]['quote'])
        self.assertIn('24 hours', detail['incoming'][0]['quote'])
        self.assertEqual([item['id'] for item in detail['policies']], ['P-17'])
        self.assertEqual(self.client.get(url+'/'+rows[1]['id']).json()['prior'], [])
        self.assertEqual(self.client.get(url+'/'+rows[2]['id']).status_code, 409)
        self.assertEqual(self.client.get(url+'/'+str(uuid4())).status_code, 404)
        self.assertEqual(self.review(detail, decision='reject').status_code, 200)
        self.assertEqual(self.client.get(detail_url).json()['status'], 'rejected')
        policies_url = '/api/departments/SEBI/policies'
        listed = self.client.get(policies_url)
        self.assertEqual(listed.headers['cache-control'], 'no-store')
        self.assertEqual(listed.json()['withheld_findings'], 1)
        linked, = listed.json()['policies']
        self.assertEqual((linked['id'], linked['text'], linked['locator']), ('P-17', records['P-17']['text'], records['P-17']['locator']))
        self.assertEqual([(item['id'], item['status'], item['locators']) for item in linked['findings']],
                         [(rows[0]['id'], 'rejected', [cited[0]['locator']]), (rows[1]['id'], 'awaiting_review', [cited[0]['locator']])])
        for department in ('RBI', 'IRDAI'):
            self.assertEqual(self.client.get(f'/api/departments/{department}/policies').json(), {'policies': [], 'withheld_findings': 0})
        self.assertEqual(self.client.get('/api/departments/UNKNOWN/policies').status_code, 422)
        self.assertEqual(policy, self.client.get('/api/rule-baseline').json())
        with store.connect() as conn:
            conn.execute('UPDATE clausework_lab.cases SET fingerprint=%s WHERE id=%s', ('mismatch', case['id']))
        self.assertEqual(self.client.get(detail_url).status_code, 409)
        self.assertEqual(self.client.get(policies_url).json(), {'policies': [], 'withheld_findings': 3})

    def test_earlier_pdf_comparison_requires_older_date_and_compatible_department(self):
        def upload(name, date, department='RBI'):
            response = self.client.post(f'/api/documents?title={name}&issued={date}&department={department}',
                content=(corpus.ROOT / f'sources/{name}.pdf').read_bytes()+b'\n', headers={'Content-Type':'application/pdf'})
            self.assertEqual(response.status_code, 202)
            return response.json()
        new = upload('DEMO-VA-02','2026-02-16')
        claim = store.claim()
        self.assertEqual(new['id'], claim['id'])
        self.assertTrue(store.finish(claim['id'], claim['token'], [draft()], []))
        old = upload('DEMO-VA-01','2026-01-05')
        url = '/api/rule-changes/'+self.client.get('/api/rule-changes').json()[0]['id']+'/earlier-pdfs'
        self.assertEqual([src['id'] for src in self.client.get(url).json()], [old['id']])
        excerpts = self.client.get(url+'/'+old['id']).json()
        self.assertTrue(any('7 days' in part['quote'] for part in excerpts))
        self.assertTrue(all(part['document']==old['document'] for part in excerpts))
        self.assertEqual(self.client.get(url+'/'+new['id']).status_code, 404)
        other = self.client.post('/api/documents?title=Other&issued=2026-01-04&department=IRDAI',
            content=(corpus.ROOT/'sources/DEMO-VA-01.pdf').read_bytes()+b'\n\n',headers={'Content-Type':'application/pdf'}).json()
        self.assertEqual([src['id'] for src in self.client.get(url).json()], [old['id']])
        self.assertEqual(self.client.get(url+'/'+other['id']).status_code, 404)

    def test_upload_mail_is_scoped_deduplicated_and_separate_from_approval(self):
        body = (corpus.ROOT/'sources/DEMO-VA-01.pdf').read_bytes()+b'\n% upload notification fixture\n'
        url = '/api/documents?title=Fictional+intake&issued=2026-06-01'
        def upload(department, data):
            return self.client.post(url+department, content=data, headers={'Content-Type':'application/pdf'})
        self.assertEqual(upload('',body).status_code,422)
        self.assertEqual(upload('&department=unknown',body).status_code,422)
        self.assertEqual(upload('&department=RBI',b'%PDF-unreadable').status_code,422)
        self.assertFalse(upload_mail.dispatch({},lambda *_: self.fail('Invalid input sent mail')))
        receipts = []
        for index, dept in enumerate(('RBI','SEBI','IRDAI')):
            data = body+b'\n'*index
            first = upload('&department='+dept,data)
            self.assertEqual(first.status_code,202,first.text)
            receipt = first.json(); receipts.append(receipt)
            self.assertEqual(receipt['notification'],{'recipient':dept.lower()+'@example.test','department':dept,'status':'queued'})
            self.assertEqual(upload('&department='+dept,data).json()['id'],receipt['id'])
        self.assertEqual(upload('&department=IRDAI',body).status_code,422)
        messages = []
        def capture(job, _):
            with patch.object(mailer,'send_message', side_effect=lambda message,*_: messages.append(message) or 'accepted'):
                return upload_mail.deliver(job,{'host':'127.0.0.1','mode':'local','sender':'intake@example.test','url':'http://127.0.0.1:8790'})
        for receipt in receipts:
            self.assertTrue(upload_mail.dispatch({},capture))
        self.assertFalse(upload_mail.dispatch({},capture))
        self.assertFalse(mailer.dispatch({'test':True},lambda *_:self.fail('Upload sent a ticket alert')))
        for receipt, message in zip(receipts,messages):
            self.assertEqual(str(message['To']),receipt['notification']['recipient'])
            self.assertIn('/#case/'+receipt['id'],message.get_content())
        self.assertEqual(upload('&department=RBI',body).json()['notification']['status'],'accepted')
        self.assertFalse(upload_mail.dispatch({},capture))

        for receipt in receipts:
            claim = store.claim()
            self.assertEqual(claim['id'],receipt['id'])
            self.assertTrue(store.finish(claim['id'],claim['token'],[draft(),draft()],[]))
        del messages[:]
        for receipt in receipts:
            self.assertTrue(upload_mail.dispatch({},capture))
        expected = {item['notification']['department'].lower()+'-approver@example.test':item for item in receipts}
        self.assertEqual({str(message['To']) for message in messages},set(expected))
        self.assertEqual(len({message['Message-ID'] for message in messages}),3)
        for message in messages:
            receipt = expected[str(message['To'])]
            self.assertIn('Approval requested:',message['Subject'])
            self.assertIn('/#case/'+receipt['id'],message.get_content())
            self.assertIn('sign-off at notification time: 2',message.get_content())
            self.assertIsNone(message['Cc']); self.assertIsNone(message['Bcc'])
        self.assertEqual(upload('&department=RBI',body).json()['notification']['recipient'],'rbi@example.test')
        store.initialize()
        self.assertFalse(upload_mail.dispatch({},capture))
        self.assertFalse(mailer.dispatch({'test':True},lambda *_:self.fail('Pending findings triggered a ticket alert')))

    def email_case(self, config=None):
        case = self.handoff(draft(severity='high'),draft(),draft(verification={'citations_valid':False}))
        with store.connect() as conn:
            conn.execute("INSERT INTO clausework_lab.case_departments VALUES (%s,'SEBI')",(case['id'],))
        self.assertTrue(upload_mail.dispatch(config,upload_mail.deliver if config else lambda *_:'accepted'))
        return case, '/api/findings/'+case['findings'][0]['id']+'/email-reply'

    @patch.dict(os.environ, DEMO_REVIEW_REPLIES='1')
    def test_inbox_only_resolves_delivered_approval_requests(self):
        case, url = self.email_case()
        with store.connect() as conn:
            parent=conn.execute("SELECT id FROM clausework_lab.upload_mail WHERE case_id=%s AND purpose='review'",(case['id'],)).fetchone()['id']
            receipt=conn.execute("INSERT INTO clausework_lab.upload_mail(case_id,department,recipient,purpose,status) VALUES (%s,'SEBI','sebi@example.test','upload','accepted') RETURNING id",(case['id'],)).fetchone()['id']
        path='/api/inbox-requests/'+str(parent)
        current=self.client.get(path)
        self.assertEqual(current.status_code,200,current.text)
        self.assertEqual(current.json()['case_id'],case['id'])
        self.assertEqual(current.json()['sender'],'sebi-approver@example.test')
        self.assertEqual(current.json()['reply_to'],review_replies.INTAKE)
        decision = {'revision':1,'text':'Rejected','request_id':str(receipt)}
        self.assertEqual(self.client.post(url,headers={'X-Officer-Key':KEY},json=decision).status_code,404)
        self.assertEqual([row['number'] for row in current.json()['findings']],[1,2,3])
        self.assertEqual(self.client.get('/api/inbox-requests/'+str(receipt)).status_code,404)
        self.assertEqual(self.review(case['findings'][0],decision='edit',answer='Revised interpretation').status_code,200)
        self.assertTrue(self.client.get(path).json()['findings'][0]['changed_since_mail'])
        self.assertEqual(self.client.post(url,headers={'X-Officer-Key':KEY},json={**decision,'revision':2,'request_id':str(parent)}).status_code,409)
        with patch.dict(os.environ, DEMO_REVIEW_REPLIES='0'):
            self.assertEqual(self.client.get(path).status_code,404)

    @patch.dict(os.environ, DEMO_REVIEW_REPLIES='1')
    def test_officer_email_reply_guards_and_replay(self):
        case, url = self.email_case()
        headers = {'X-Officer-Key':KEY}
        request = {'revision':1,'text':'Approved','delivery':'manual'}
        self.assertEqual(self.client.post(url,json=request).status_code,403)
        self.assertEqual(self.client.post(url,headers=headers,json={**request,'text':'probably approved'}).status_code,422)
        self.assertEqual(self.client.post(url.replace(case['findings'][0]['id'],case['findings'][2]['id']),headers=headers,json=request).status_code,422)
        response = self.client.post(url,headers=headers,json=request)
        self.assertEqual(response.status_code,202,response.text)
        reply = response.json()
        self.assertEqual(self.client.post(url,headers=headers,json=request).status_code,409)
        with store.connect() as conn:
            job = conn.execute('SELECT reply.*,mail.recipient FROM clausework_lab.review_replies reply JOIN clausework_lab.upload_mail mail ON mail.id=reply.request_id WHERE reply.id=%s',(reply['id'],)).fetchone()
        def wire(body=reply['body'],sender=reply['sender'],parent=review_replies.parent_id(job)):
            message=EmailMessage();message['From']=sender;message['To']=reply['recipient'];message['In-Reply-To']=parent;message.set_content(body);return message.as_bytes()
        for raw in (wire('Approved'),wire(reply['body'].replace('Approved','Rejected')),wire(sender='rbi-approver@example.test'),wire(parent='<other@example.test>'),wire('> '+reply['body'].replace('\n','\n> '))):
            self.assertFalse(review_replies.matches(raw,job))
        self.assertTrue(review_replies.matches(wire(reply['body']+'\n\n> Previous message'),job))
        self.assertEqual(self.review(case['findings'][0],decision='edit',answer='Changed wording').status_code,200)
        self.assertTrue(review_replies.dispatch({},receive=lambda _:'captured'))
        self.assertEqual(self.client.get('/api/email-replies/'+reply['id']).json()['state'],'blocked')
        self.assertFalse(review_replies.dispatch({},receive=lambda _:self.fail('Reprocessed stale mail')))
        self.assertEqual(self.client.post(url,headers=headers,json={**request,'revision':2}).status_code,422)
        self.assertFalse(store.tasks())
        self.assertEqual(self.client.get('/api/cases').json()[0]['findings'][0]['status'],'awaiting_review')
        fresh=self.client.post(url,headers=headers,json={**request,'revision':2,'text':'Rejected'}).json()
        with store.connect() as conn:
            conn.execute("UPDATE clausework_lab.review_replies SET expires_at=now()-interval '1 second' WHERE id=%s",(fresh['id'],))
        self.assertEqual(self.client.get('/api/email-replies/'+fresh['id']).json()['state'],'expired')
        self.assertFalse(review_replies.dispatch({},receive=lambda _:self.fail('Accepted an expired code')))

    @unittest.skipUnless(os.getenv('LAB_TEST_REPLY_MAILPIT')=='1','Requires a disposable loopback Mailpit')
    @patch.dict(os.environ, DEMO_REVIEW_REPLIES='1')
    def test_real_threaded_reply_decisions(self):
        config=dict(host='127.0.0.1',port=1025,mode='local',sender=review_replies.INTAKE,url='http://127.0.0.1:8790',user='',password='')
        case, _ = self.email_case(config)
        with store.connect() as conn:
            parent_id = str(conn.execute("SELECT id FROM clausework_lab.upload_mail WHERE case_id=%s AND purpose='review'",(case['id'],)).fetchone()['id'])
        for finding,word,status in zip(case['findings'],['Approved','Rejected'],['approved','rejected']):
            manual = word=='Rejected'
            response=self.client.post('/api/findings/'+finding['id']+'/email-reply',headers={'X-Officer-Key':KEY},json={'revision':1,'text':word+'\nRead the cited clause.','delivery':'manual' if manual else 'demo','request_id':parent_id})
            self.assertEqual(response.status_code,202,response.text)
            receipt='/api/email-replies/'+response.json()['id']
            self.assertEqual(self.client.get(receipt).json()['state'],'waiting' if manual else 'queued')
            if manual:
                authorized = response.json()
                with store.connect() as conn:
                    parent = conn.execute('SELECT request_id FROM clausework_lab.review_replies WHERE id=%s',(authorized['id'],)).fetchone()
                message = EmailMessage(); message['From']=authorized['sender']; message['To']=authorized['recipient']; message['In-Reply-To']=review_replies.parent_id(parent)
                message['Subject']='Re: Department approval'; message.set_content(authorized['body']+'\n\n> Original request')
                self.assertEqual(mailer.send_message(message,authorized['recipient'],config),'accepted')
            self.assertTrue(review_replies.dispatch(config))
            self.assertEqual(self.client.get(receipt).json(),{'state':'applied','detail':None})
            current=next(item for item in store.cases()[0]['findings'] if item['id']==finding['id'])
            self.assertEqual((current['revision'],current['status'],current['citations']),(2,status,finding['citations']))
            self.assertEqual(current['history'][0]['actor'],'test-officer (email: sebi-approver@example.test)')
            self.assertEqual(current['history'][0]['note'],'Read the cited clause.')
            self.assertFalse(review_replies.dispatch(config))
        self.assertEqual(len(store.tasks()),1)
        self.assertEqual(store.cases()[0]['findings'][2]['status'],'awaiting_review')

    @unittest.skipUnless(os.getenv('LAB_TEST_REPLY_MAILPIT')=='1','Requires a disposable loopback Mailpit')
    @patch.dict(os.environ, DEMO_REVIEW_REPLIES='1', DEMO_MAILBOX_SIGNOFF='1')
    def test_keyless_local_mailbox_decisions(self):
        config=dict(host='127.0.0.1',port=1025,mode='local',sender=review_replies.INTAKE,url='http://127.0.0.1:8790',user='',password='')
        case, regular_url=self.email_case(config)
        with store.connect() as conn:
            parent=conn.execute("SELECT id FROM clausework_lab.upload_mail WHERE case_id=%s AND purpose='review'",(case['id'],)).fetchone()['id']
        message=httpx.get('http://127.0.0.1:8025/api/v1/search',params={'query':f'message-id:{parent}@example.test'}).raise_for_status().json()['messages'][0]
        headers={'X-Mailpit-Message':message['ID']}
        request={'revision':1,'text':'Approved'}
        path=f'/api/inbox-requests/{parent}/findings/'
        url=path+case['findings'][0]['id']+'/reply'
        self.assertEqual(self.client.post(regular_url,headers=headers,json=request).status_code,403)
        self.assertEqual(self.client.post(url,json=request).status_code,422)
        self.assertEqual(self.client.post(url,headers={'X-Mailpit-Message':'NotTheOriginalCapture'},json=request).status_code,403)
        with patch.dict(os.environ, DEMO_MAILBOX_SIGNOFF='0'):
            self.assertEqual(self.client.post(url,headers=headers,json=request).status_code,404)
        self.assertEqual(self.client.post(path+case['findings'][2]['id']+'/reply',headers=headers,json=request).status_code,422)
        for finding,word in zip(case['findings'],['Approved','Rejected']):
            url=path+finding['id']+'/reply'
            payload={**request,'text':word}
            reply=self.client.post(url,headers=headers,json=payload)
            self.assertEqual(reply.status_code,202,reply.text)
            self.assertTrue(review_replies.dispatch(config))
            self.assertEqual(self.client.get('/api/email-replies/'+reply.json()['id']).json()['state'],'applied')
            record=next(item for item in store.cases()[0]['findings'] if item['id']==finding['id'])
            self.assertEqual((record['status'],record['citations']),(word.lower(),finding['citations']))
            self.assertEqual(record['history'][0]['actor'],'local demo mailbox (email: sebi-approver@example.test)')
            self.assertEqual(self.client.post(url,headers=headers,json=payload).status_code,409)

    def test_review_mail_skips_unassigned_and_does_not_retry_after_decision(self):
        self.handoff(draft())
        self.assertFalse(upload_mail.dispatch({},lambda *_:self.fail('Unassigned case sent mail')))
        work = store.event('RBI-DEMO-1','approver-test')
        claim = store.claim()
        self.assertTrue(store.finish(work['id'],claim['token'],[draft()],[]))
        self.assertTrue(upload_mail.dispatch({},lambda job,_:'failed'))
        case = next(case for case in store.cases() if case['id']==work['id'])
        self.assertEqual(self.review(case['findings'][0],decision='reject').status_code,200)
        with store.connect() as conn:
            conn.execute("UPDATE clausework_lab.upload_mail SET updated_at=now()-interval '1 minute' WHERE case_id=%s",(work['id'],))
        self.assertTrue(upload_mail.dispatch({},lambda *_:self.fail('Resolved case sent a stale request')))
        with store.connect() as conn:
            self.assertEqual(conn.execute('SELECT status FROM clausework_lab.upload_mail WHERE case_id=%s',(work['id'],)).fetchone()['status'],'cancelled')

    def test_snapshot_reports_only_checks_in_progress(self):
        site=monitor.add_site('Concurrency fixture','https://irdai.gov.in/concurrency',True,60)['source']
        started,finish=Event(),Event()
        def fetch(source):
            started.set()
            self.assertTrue(finish.wait(10))
            return b'<html><a href="/files/test.pdf">Test circular</a></html>'
        def active():
            return {row['source'] for row in monitor.snapshot()['sources'] if row['scanning']}
        self.assertFalse(active())
        with ThreadPoolExecutor(max_workers=1) as pool:
            check=pool.submit(monitor.poll,site,fetch,True)
            try:
                self.assertTrue(started.wait(5))
                self.assertEqual(active(),{site})
            finally:
                finish.set()
            self.assertEqual(check.result()['status'],'checked')
        self.assertFalse(active())

    def test_website_manual_schedule_baseline_and_new_publication(self):
        listing = 'https://irdai.gov.in/demo-listing'
        first = b'<html><a href="/files/a.pdf">First circular</a></html>'
        second = b'<html><a href="/files/a.pdf">First circular</a><a href="/files/b.pdf">New circular</a></html>'
        with TestClient(agent_api.app) as desk:
            config = {'name':'Demo regulator','url':listing,'automatic':False,'interval_minutes':5}
            saved = desk.post('/api/agents/websites',json=config).json()
            key = saved['source']; path='/api/agents/websites/'+key+'/fetch'
            self.assertEqual(monitor.poll(key,lambda _:self.fail('Manual site scheduled'),scheduled=True)['status'],'not_due')
            with patch.object(web_sources,'fetch_bytes',return_value=first):
                self.assertEqual(desk.post(path).json(),{'status':'checked','observed':1,'new':0,'baseline':True})
            self.assertEqual(desk.post('/api/agents/websites',json={**config,'automatic':True}).json()['source'],key)
            self.assertEqual(monitor.poll(key,lambda _:self.fail('Polled before due'),scheduled=True)['status'],'not_due')
            with store.connect() as conn:
                conn.execute("UPDATE clausework_lab.feed_state SET checked_at=now()-interval '1 hour' WHERE source=%s",(key,))
            self.assertEqual(monitor.poll(key,lambda _:second,scheduled=True)['new'],1)
            self.assertEqual(monitor.poll(key,lambda _:second)['new'],0)
            self.assertEqual(monitor.poll(key,lambda _:b'<html>Access denied</html>')['status'],'failed')
            snap=desk.get('/api/agents/monitor').json()
            self.assertEqual([row['baseline'] for row in snap['items'] if row['source']==key],[False,True])
            self.assertEqual(desk.get('/api/agents/feed/versions',params={'source':key}).json()[0]['event'],'check_failed')
            self.assertEqual(desk.post(path.replace(key,'unknown')).status_code,404)
            self.assertEqual(desk.post('/api/agents/websites',json={**config,'url':'https://example.org/'}).status_code,422)

    def test_events_verify_manifest_allowlist_replay_and_claim_fingerprint(self):
        self.assertEqual(self.client.get('/health').status_code, 200)
        for body in ({'document': '../other'}, {'document': DOCUMENT, 'fingerprint': 'injected'}):
            self.assertEqual(self.client.post('/api/events', json=body).status_code, 422)
        with patch.object(corpus, 'fingerprint', side_effect=ValueError('checksum mismatch')):
            self.assertEqual(self.client.post('/api/events', json={'document': DOCUMENT}).status_code, 503)
        self.assertEqual(store.cases(), [])
        replies = simultaneous(lambda doc: self.client.post('/api/events', json={'document': doc}), [DOCUMENT] * 4)
        self.assertEqual({reply.status_code for reply in replies}, {202})
        self.assertEqual(len({reply.json()['id'] for reply in replies}), 1)
        claim = store.claim()
        self.assertEqual(claim['fingerprint'], corpus.fingerprint(DOCUMENT))
        self.assertEqual(claim['document'], DOCUMENT)
        self.assertEqual(self.client.post('/api/events', json={'document': DOCUMENT}).json(),
                         {'id': claim['id'], 'status': 'processing'})
        store.event('DEMO-VA-02', claim['fingerprint'])
        store.event(DOCUMENT, 'new-snapshot')
        self.assertEqual(len(store.cases()), 3)
        for private_field in ('token', 'lease_token', 'lease_until'):
            self.assertNotIn(private_field, store.cases()[0])

    def test_skip_locked_renew_expire_reclaim_and_fence(self):
        first = store.event(DOCUMENT, 'snapshot-a')
        second = store.event(DOCUMENT, 'snapshot-b')
        with store.connect() as blocker:
            blocker.execute('SELECT id FROM clausework_lab.cases WHERE id = %s FOR UPDATE', (first['id'],))
            self.assertEqual(store.claim()['id'], second['id'])
        claim = store.claim()
        self.assertIsNone(store.claim())
        with store.connect() as conn:
            conn.execute("UPDATE clausework_lab.cases SET lease_until = now() + interval '5 seconds' WHERE id = %s",
                         (claim['id'],))
        self.assertFalse(store.renew(claim['id'], 'wrong-token'))
        self.assertTrue(store.renew(claim['id'], claim['token']))
        with store.connect() as conn:
            extended = conn.execute("SELECT lease_until > now() + interval '110 seconds' AS ok "
                                    'FROM clausework_lab.cases WHERE id = %s', (claim['id'],)).fetchone()
            self.assertTrue(extended['ok'])
            conn.execute("UPDATE clausework_lab.cases SET lease_until = now() - interval '1 second' WHERE id = %s",
                         (claim['id'],))
        self.assertFalse(store.renew(claim['id'], claim['token']))
        self.assertFalse(store.finish(claim['id'], claim['token'], [draft()], []))
        reclaimed = store.claim()
        self.assertEqual(reclaimed['id'], first['id'])
        self.assertNotEqual(reclaimed['token'], claim['token'])
        self.assertFalse(store.renew(claim['id'], claim['token']))
        self.assertFalse(store.finish(claim['id'], claim['token'], [], [], status='failed'))
        self.assertTrue(store.finish(reclaimed['id'], reclaimed['token'], [draft()], []))
        self.assertFalse(store.renew(reclaimed['id'], reclaimed['token']))
        self.assertFalse(store.finish(reclaimed['id'], reclaimed['token'], [], [], status='failed'))
        self.assertEqual(len(next(row for row in store.cases() if row['id'] == first['id'])['findings']), 1)

    def test_failure_empty_and_partial_outputs(self):
        for status in ('needs_evidence', 'failed', 'awaiting_review'):
            with self.subTest(status=status):
                store.event(DOCUMENT, status)
                work = store.claim()
                self.assertTrue(store.finish(work['id'], work['token'], [] if status == 'awaiting_review' else [draft()],
                                            [{'tool': 'read', 'outcome': 'Unavailable: ' + KEY, 'arguments': KEY}],
                                            note='No evidence: ' + KEY, status=status))
                case = self.client.get('/api/cases').json()[0]
                self.assertEqual(case['status'], 'needs_evidence' if status == 'awaiting_review' else status)
                self.assertEqual(case['findings'], [])
                self.assertEqual(case['steps'], [{'tool': 'read', 'outcome': 'Unavailable: [redacted]'}])
                self.assertNotIn(KEY, json.dumps(case))
        partial = self.handoff(draft(), note='A second clause still needs evidence.')
        self.assertEqual(partial['status'], 'awaiting_review')
        self.assertTrue(partial['note'])
        self.assertEqual(len(partial['findings']), 1)
        self.assertEqual(store.tasks(), [])

    def test_heartbeat_waiting_on_lock_cannot_revive_expired_claim(self):
        store.event(DOCUMENT, 'snapshot')
        work = store.claim()
        with store.connect() as conn:
            conn.execute("UPDATE clausework_lab.cases SET lease_until = clock_timestamp() + interval '300 milliseconds' "
                         'WHERE id = %s', (work['id'],))
        with ThreadPoolExecutor(max_workers=1) as pool:
            with store.connect() as blocker:
                blocker.execute('SELECT id FROM clausework_lab.cases WHERE id = %s FOR UPDATE', (work['id'],))
                heartbeat = pool.submit(store.renew, work['id'], work['token'])
                blocker.execute('SELECT pg_sleep(0.4)')
            self.assertFalse(heartbeat.result(timeout=5))
        self.assertNotEqual(store.claim()['token'], work['token'])

    def test_finish_rolls_back_incomplete_batch(self):
        store.event(DOCUMENT, 'snapshot')
        work = store.claim()
        with self.assertRaises(ValueError):
            store.finish(work['id'], work['token'], [draft(), draft(kind='unexpected')], [{'tool': 'read', 'outcome': 'ok'}])
        case = store.cases()[0]
        self.assertEqual((case['status'], case['findings'], case['steps']), ('processing', [], []))
        self.assertTrue(store.finish(work['id'], work['token'], [], [], status='failed'))

    def test_all_verified_kinds_can_be_approved_only_actionable_gap_creates_task(self):
        case = self.handoff(draft('covered'), draft('changed'), draft('gap', owner=''),
                            draft('gap', action='No action required.'), draft('gap'))
        results = simultaneous(self.review, case['findings'])
        self.assertEqual([(result.status_code, result.json()['status']) for result in results], [(200, 'approved')] * 5)
        case = store.cases()[0]
        self.assertEqual(case['status'], 'reviewed')
        self.assertEqual(len(case['history']), 5)
        self.assertTrue(all(finding['revision'] == 2 and len(finding['history']) == 1 for finding in case['findings']))
        tasks = self.client.get('/api/tasks').json()
        self.assertEqual([(task['finding_id'], task['owner'], task['action']) for task in tasks],
                         [(case['findings'][4]['id'], 'Operations', 'Document the weekly review.')])

    def test_replay_and_same_revision_race_commit_once(self):
        item = self.handoff(draft(), draft())['findings'][0]
        results = simultaneous(self.review, [item] * 3)
        self.assertEqual(sorted(reply.status_code for reply in results), [200, 409, 409])
        case = store.cases()[0]
        self.assertEqual(case['status'], 'awaiting_review')
        self.assertEqual(self.review(case['findings'][0]).status_code, 409)
        self.assertEqual(case['findings'][1]['revision'], 1)
        self.assertEqual(len(case['history']), 1)
        self.assertEqual(len(store.tasks()), 1)
        self.assertEqual(self.review(case['findings'][1], 'reject').status_code, 200)
        self.assertEqual(len(store.tasks()), 1)
        self.assertEqual(store.cases()[0]['status'], 'reviewed')

    def test_edit_invalidates_trust_and_judge_requires_explicit_attestation(self):
        item = self.handoff(draft())['findings'][0]
        self.assertEqual(self.review(item, action='Changed during approval.').status_code, 422)
        self.assertEqual(self.review(item, 'edit', answer=item['answer']).status_code, 422)
        self.assertEqual(self.review(item, 'edit', action='  ').status_code, 422)
        self.assertEqual(self.review(item, 'edit', answer='A revised interpretation.', action='Notify the control owner.').status_code, 200)
        self.assertEqual(self.review(item).status_code, 409)
        current = store.cases()[0]['findings'][0]
        self.assertTrue(current['requires_attestation'])
        self.assertEqual(current['status'], 'awaiting_review')
        self.assertEqual(current['verification']['judge'], 'invalidated_by_edit')
        self.assertNotIn('score', current['trust'])
        for note in ('Reviewed.', 'Evidence checked:   ', 'It says Evidence checked: weekly'):
            response = self.review(current, note=note)
            self.assertEqual(response.status_code, 422)
            self.assertIn('Evidence checked:', response.json()['detail'])
        self.assertEqual(store.tasks(), [])
        note = 'Evidence checked: compared the focal clause and approved control.'
        self.assertEqual(self.review(current, note=note).status_code, 200)
        case = store.cases()[0]
        self.assertEqual([entry['decision'] for entry in case['history']], ['edit', 'approve'])
        self.assertEqual(case['history'][0]['before']['verification']['judge'], 'supported')
        self.assertEqual(case['history'][1]['actor'], 'test-officer')
        self.assertEqual(case['history'][1]['note'], note)
        self.assertEqual(store.tasks()[0]['action'], 'Notify the control owner.')

    def test_failed_verification_cannot_be_approved_even_after_edit(self):
        items = self.handoff(draft(verification={'citations_valid': False, 'judge': 'supported'}),
                             draft('changed', verification={'citations_valid': True, 'judge': 'unsupported'}),
                             draft('covered', citations=[]))['findings']
        for item in items:
            self.assertEqual(self.review(item).status_code, 422)
            edited = self.review(item, 'edit', answer='Reworded.').json()
            self.assertEqual(self.review(edited, note='Evidence checked: read the source.').status_code, 422)
            self.assertEqual(self.review(edited, 'reject').status_code, 200)
        self.assertEqual(store.tasks(), [])

    def test_attested_edited_non_gaps_are_approved_without_tasks(self):
        for item in self.handoff(draft('covered'), draft('changed'))['findings']:
            edited = self.review(item, 'edit', answer='Updated based on the cited control.').json()
            self.assertEqual(self.review(edited).status_code, 422)
            self.assertEqual(self.review(edited, note='Evidence checked: reread the cited control.').status_code, 200)
        self.assertEqual(store.cases()[0]['status'], 'reviewed')
        self.assertEqual(store.tasks(), [])

    def test_review_authentication_shape_and_revision(self):
        item = self.handoff(draft())['findings'][0]
        path = f"/api/findings/{item['id']}/review"
        body = {'decision': 'approve', 'note': 'Reviewed.', 'revision': item['revision']}
        for headers in ({}, {'X-Officer-Key': 'incorrect'}):
            self.assertEqual(self.client.post(path, headers=headers, json=body).status_code, 403)
        for key in ('OFFICER_KEY', 'OFFICER_ID'):
            with patch.dict(os.environ, {key: ''}):
                self.assertEqual(self.client.post(path, headers={'X-Officer-Key': KEY}, json=body).status_code, 503)
        for changes in ({'actor': 'impersonated'}, {'revision': True}, {'revision': 0}, {'note': ' '}, {'decision': 'dispatch'}):
            self.assertEqual(self.client.post(path, headers={'X-Officer-Key': KEY}, json={**body, **changes}).status_code, 422)
        self.assertEqual(self.review(dict(item, id=str(uuid4()))).status_code, 404)
        self.assertEqual(self.review(dict(item, revision=99)).status_code, 409)
        self.assertEqual(store.cases()[0]['history'], [])
        self.assertEqual(store.tasks(), [])

    def test_audit_failure_rolls_back_decision_and_task(self):
        item = self.handoff(draft(severity='high'))['findings'][0]
        with store.connect() as conn:
            conn.execute("ALTER TABLE clausework_lab.history ADD CONSTRAINT test_reject_note CHECK (note <> 'fault')")
        try:
            with self.assertRaises(psycopg.errors.CheckViolation):
                store.review(item['id'], 'test-officer', 'approve', item['revision'], 'fault')
        finally:
            with store.connect() as conn:
                conn.execute('ALTER TABLE clausework_lab.history DROP CONSTRAINT test_reject_note')
        self.assertEqual(store.cases()[0]['findings'][0]['revision'], item['revision'])
        self.assertEqual(store.cases()[0]['history'], [])
        self.assertEqual(store.tasks(), [])
        self.assertEqual(tickets.register(),[])
        with store.connect() as conn:
            self.assertEqual(conn.execute('SELECT count(*) AS n FROM clausework_lab.ticket_mail').fetchone()['n'],0)

    def test_ticket_approved_high_only_with_routing_retry_and_history(self):
        hdr={'X-Officer-Key':KEY}; path='/api/alert-recipients'
        self.assertEqual(self.client.get(path).status_code,403)
        def configure(recipients):
            rev=self.client.get(path,headers=hdr).json()['revision'];return self.client.put(path,headers=hdr,json={'recipients':recipients,'revision':rev})
        self.assertEqual(configure(['bad\r\nBcc: other@example.test']).status_code,422)
        self.assertEqual(configure(['Risk@example.test','risk@EXAMPLE.TEST','other@example.test']).json()['recipients'],['Risk@example.test','other@example.test'])
        severe,rejected,normal=self.handoff(draft('changed'),draft('changed',severity='high'),draft())['findings']
        self.assertEqual(self.review(severe,severity='high').status_code,422)
        updated=self.review(severe,'edit',severity='high').json()
        self.assertEqual(self.review(updated).status_code,422)
        self.assertEqual(self.review(rejected,'reject').status_code,200)
        self.assertEqual(self.review(normal).status_code,200)
        self.assertFalse(mailer.dispatch({'test':True},lambda *_:self.fail('Premature email')))
        note='Evidence checked: opened the revised rule.'
        results=simultaneous(lambda item:self.review(item,note=note),[updated]*2)
        self.assertEqual(sorted(reply.status_code for reply in results),[200,409])
        ticket=next(row for row in self.client.get('/api/tickets').json() if row['escalate']);self.assertEqual(ticket['mail'],{'queued':2})
        self.assertEqual(ticket['approved_revision'],3);self.assertEqual(ticket['severity'],'high');self.assertNotIn('@example.test',json.dumps(ticket))
        configure(['later@example.test']); delivered=[]
        def send(job,config):
            delivered.append(job);return 'failed' if len(delivered)==1 else 'accepted'
        self.assertTrue(mailer.dispatch({'test':True},send));self.assertTrue(mailer.dispatch({'test':True},send));self.assertFalse(mailer.dispatch({'test':True},send))
        self.assertEqual({job['recipient'] for job in delivered},{'Risk@example.test','other@example.test'})
        url='/api/tickets/'+ticket['id']+'/actions';action=lambda value:self.client.post(url,json={'action':value},headers=hdr)
        self.assertEqual(self.client.post(url,json={'action':'retry_failed'}).status_code,403)
        self.assertEqual(action('retry_failed').status_code,200);self.assertTrue(mailer.dispatch({'test':True},lambda *_:'uncertain'))
        self.assertEqual(action('retry_failed').status_code,409);self.assertEqual(action('queue_held').status_code,409)
        self.assertEqual(action('resolve').status_code,409);self.assertEqual(action('start').status_code,200);self.assertEqual(action('resolve').status_code,200)
        row=next(row for row in tickets.register() if row['escalate']);self.assertEqual((row['status'],row['mail']),('resolved',{'accepted':1,'uncertain':1}))
        events=self.client.get('/api/tickets/'+ticket['id']+'/history').json();self.assertEqual(events[0]['event'],'ticket_resolved');self.assertIn('mail_accepted',[entry['event'] for entry in events])

    def test_held_high_ticket_requires_explicit_release_and_smtp_acceptance(self):
        from email import policy
        from email.parser import BytesParser
        from socketserver import StreamRequestHandler,TCPServer
        from threading import Thread
        tickets.save_routing([],tickets.routing()['revision'],'test-officer')
        finding=self.handoff(draft('changed',severity='high'))['findings'][0]
        self.assertEqual(self.review(finding).status_code,200)
        ticket=tickets.register()[0];self.assertEqual(ticket['mail'],{}); self.assertFalse(mailer.dispatch(None))
        tickets.save_routing(['local@example.test'],tickets.routing()['revision'],'test-officer')
        self.assertFalse(mailer.dispatch({'test':True},lambda *_:self.fail('Held email must not send')))
        tickets.update(ticket['id'],'queue_held','test-officer'); messages=[]
        class Capture(StreamRequestHandler):
            def handle(self):
                self.wfile.write(b'220 local test sink\r\n')
                while line:=self.rfile.readline():
                    if line.split()[0].upper()==b'DATA':
                        self.wfile.write(b'354 send message\r\n'); body=b''.join(iter(self.rfile.readline,b'.\r\n'))
                        messages.append(BytesParser(policy=policy.default).parsebytes(body))
                    self.wfile.write(b'250 OK\r\n')
        with TCPServer(('127.0.0.1',0),Capture) as server, patch.dict(os.environ,SMTP_HOST='127.0.0.1',SMTP_PORT=str(server.server_address[1]),SMTP_FROM='desk@example.test',SMTP_SECURITY='local',SMTP_USERNAME='',SMTP_PASSWORD='',TICKET_APP_URL='https://example.test'):
            thread=Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                self.assertTrue(mailer.dispatch(mailer.settings()));self.assertFalse(mailer.dispatch(mailer.settings()))
            finally:
                server.shutdown();thread.join(2)
        self.assertEqual(len(messages),1);self.assertEqual(messages[0]['To'],'local@example.test');self.assertIn('[HIGH]',messages[0]['Subject'])
        self.assertIn('p. 1, §4.2',messages[0].get_content());self.assertIn('/finding/'+finding['id'],messages[0].get_content());self.assertEqual(tickets.register()[0]['mail'],{'accepted':1})

    @unittest.skipUnless(os.getenv('LAB_TEST_MAILPIT') == '1', 'Requires the local demo inbox override')
    def test_local_mailpit_signoff(self):
        import httpx

        config = mailer.settings()
        self.assertIsNotNone(config)
        self.assertEqual((config['host'], config['port'], config['mode'], config['sender']),
                         ('127.0.0.1', 1025, 'local', 'clausework-alerts@example.test'))
        recipient = f'smoke-{uuid4().hex}@example.test'
        tickets.save_routing([recipient], tickets.routing()['revision'], 'test-officer')
        rejected, approved = self.handoff(draft('changed', severity='high'), draft('changed', severity='high'))['findings']
        with httpx.Client(base_url='http://127.0.0.1:8025/api/v1/', trust_env=False, timeout=5) as inbox:
            def matching():
                response = inbox.get('search', params={'query': 'to:' + recipient})
                return response.raise_for_status().json()['messages']

            self.assertEqual(matching(), [])
            self.assertEqual(self.review(rejected, decision='reject').status_code, 200)
            self.assertFalse(mailer.dispatch(config))
            self.assertEqual(matching(), [])
            self.assertEqual(self.review(approved).status_code, 200)
            self.assertTrue(mailer.dispatch(config))
            self.assertFalse(mailer.dispatch(config))
            received = matching()
            self.assertEqual(len(received), 1)
            message_id = received[0]['ID']
            try:
                message = inbox.get('message/' + message_id).raise_for_status().json()
                ticket, = tickets.register()
                self.assertEqual(message['To'][0]['Address'], recipient)
                self.assertEqual(message['From']['Address'], config['sender'])
                self.assertIn(ticket['id'], message['Subject'])
                self.assertIn('DEMO-VA-01 · p. 1, §4.2', message['Text'])
                self.assertIn('/finding/' + approved['id'], message['Text'])
                self.assertEqual(ticket['mail'], {'accepted': 1})
            finally:
                inbox.request('DELETE', 'messages', json={'IDs': [message_id]}).raise_for_status()

    def test_case_versions_are_atomic_immutable_and_not_finding_revisions(self):
        case = store.event(DOCUMENT, 'hash-v1')
        case_id = case['id']
        claim = store.claim()
        base = f'/api/cases/{case_id}/versions'
        get = lambda number: self.client.get(f'{base}/{number}').json()['snapshot']
        self.assertTrue(store.renew(case_id, claim['token']))
        store.event(DOCUMENT, 'hash-v1')
        inventory = [{'clause': '4.2', 'duties': []}]
        steps = [{'tool': 'inventory', 'outcome': '1 unit'}]
        store.checkpoint(case_id, claim['token'], inventory, steps, [])
        store.checkpoint(case_id, claim['token'], inventory, steps, [draft()])
        with self.assertRaises(store.ReviewConflict):
            store.checkpoint(case_id, 'stale', [], [], [])
        store.finish(case_id, claim['token'], [draft()], steps, inventory=inventory)
        original = get(5)
        item = original['findings'][0]
        edit = self.review(item, 'edit', answer='Read evidence again.').json()
        self.assertEqual(self.review(item).status_code, 409)
        self.assertEqual(self.review(edit, note='Evidence checked: read clause 4.2').status_code, 200)
        expected = ['case_queued','processing','inventory_recorded','case_updated','awaiting_review','officer_edit','officer_approve']
        self.assertEqual([entry['event'] for entry in self.client.get(base).json()][::-1], expected)
        self.assertEqual(len(self.client.get(base+'?before=4').json()), 3)
        self.assertEqual(get(5), original)
        self.assertEqual(get(3)['inventory'], inventory)
        self.assertEqual(get(4)['work_drafts'], [draft()])
        self.assertEqual(get(6)['tasks'], [])
        self.assertEqual(get(6)['findings'][0]['trust'], {'status':'invalidated_by_edit'})
        latest = get(7)
        self.assertEqual((latest['status'], latest['findings'][0]['revision'], len(latest['tasks']), len(latest['history'])), ('reviewed',3,1,2))
        self.assertEqual(item['citations'], latest['findings'][0]['citations'])
        self.assertNotIn(claim['token'], json.dumps(get(2)))
        for statement in ('DELETE FROM', 'TRUNCATE', 'UPDATE'):
            query = statement+' clausework_lab.versions'+(" SET actor='other'" if statement == 'UPDATE' else '')
            with self.assertRaises(psycopg.errors.RaiseException), store.connect() as conn:
                conn.execute(query)
        self.assertEqual(self.client.get(base+'/99').status_code, 404)
        self.assertEqual(self.client.post(base+'/2', json={}).status_code, 405)
        store.initialize()
        self.assertEqual(get(7), latest)
        self.assertEqual(len(self.client.get(base).json()), 7)

    def test_existing_record_gets_one_honest_baseline(self):
        with store.connect() as conn:
            conn.execute('ALTER TABLE clausework_lab.cases DISABLE TRIGGER case_insert_version')
            case_id = conn.execute('INSERT INTO clausework_lab.cases(document,fingerprint) VALUES (%s,%s) RETURNING id', (DOCUMENT,'old')).fetchone()['id']
            conn.execute('ALTER TABLE clausework_lab.cases ENABLE TRIGGER case_insert_version')
        store.initialize()
        store.initialize()
        self.assertEqual([row['event'] for row in store.versions('case',case_id)], ['migration_baseline'])

    def test_version_write_failure_rolls_back_signoff(self):
        case = self.handoff(draft())
        item = case['findings'][0]
        with store.connect() as conn:
            conn.execute("ALTER TABLE clausework_lab.versions ADD CONSTRAINT test_version_failure CHECK (event <> 'officer_approve') NOT VALID")
        try:
            with self.assertRaises(psycopg.errors.CheckViolation):
                store.review(item['id'], 'officer', 'approve', 1, 'Checked source.')
        finally:
            with store.connect() as conn:
                conn.execute('ALTER TABLE clausework_lab.versions DROP CONSTRAINT test_version_failure')
        self.assertEqual(store.cases()[0]['findings'][0]['revision'], 1)
        self.assertEqual(store.tasks(), [])
        self.assertEqual(store.versions('case',case['id'])[0]['event'], 'awaiting_review')

    def test_discovery_summary_uses_only_the_latest_completed_sample_scan(self):
        stream = str(uuid4())
        other = str(uuid4())
        with patch.object(agent_api.assistants, 'SAMPLES', {stream:'First',other:'Second'}), TestClient(agent_api.app) as desk:
            def summary():
                result = desk.get('/api/agents/discovery/summary')
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.headers['cache-control'], 'no-store')
                return result.json()

            def finish(*categories, status='complete'):
                fields = [{'table': 'sample', 'column': f'field{index}', 'category': category} for index, category in enumerate(categories)]
                store.agent_version('discovery', stream, 'run_finished', {'status': status, 'fields': fields})

            self.assertEqual(summary(), {'database': None, 'sensitive_fields': None, 'version': None})
            finish('unclear', status='incomplete')
            self.assertIsNone(summary()['sensitive_fields'])
            finish('contact', 'personal_identifier', 'possibly_personal', 'no_signal', 'unclear')
            flagged = {'database': stream, 'sensitive_fields': 3, 'version': 2}
            self.assertEqual(summary(), flagged)
            finish('unclear', status='incomplete')
            store.agent_version('discovery', stream, 'run_failed', {'status': 'unavailable'})
            self.assertEqual(summary(), flagged)
            finish('no_signal')
            self.assertEqual(summary(), {'database': stream, 'sensitive_fields': 0, 'version': 5})
            store.agent_version('discovery', other, 'run_finished', {'status':'complete','fields':[{'category':'contact'}]})
            self.assertEqual(summary(), {'database': other, 'sensitive_fields': 1, 'version': 1})
            self.assertEqual(len(desk.get('/api/agents/discovery/versions',params={'source':other}).json()),1)
            self.assertEqual(desk.get('/api/agents/discovery/versions/2',params={'source':other}).status_code,404)
            self.assertEqual(desk.post('/api/agents/discovery?source=unlisted').status_code,422)
            self.assertEqual(desk.get('/api/agents/discovery/versions?source=unlisted').status_code,422)

    def test_private_agent_runs_and_feed_revisions(self):
        headers = {'X-History-Key': str(uuid4())}
        question = 'Do not persist this employee question'
        citation = agent_api.assistants.policies()['P-24']
        with TestClient(agent_api.app) as desk, patch.dict(os.environ, POLICY_EVAL_LIVE='0'), patch.object(agent_api.provider, 'azure_client'), patch.object(agent_api.assistants, 'policy_answer', return_value={'status':'grounded','answer':citation['quote'],'citations':[citation]}):
            policy = '/api/agents/policy'
            self.assertEqual(desk.post(policy, headers=headers, json={'question':question}).status_code, 200)
            self.assertEqual(desk.get(policy+'/versions').status_code, 403)
            self.assertEqual(desk.get(policy+'/versions', headers={'X-History-Key':str(uuid4())}).json(), [])
            answer = desk.get(policy+'/versions/2', headers=headers).json()
            self.assertEqual(answer['snapshot']['answer'], citation['quote'])
            self.assertIn(citation['quote'], desk.get(citation['source_url']).text.splitlines()[citation['line']-1])
            self.assertEqual(desk.get(citation['source_url'].replace('DEMO-HB-01','DEMO-P24')).status_code, 404)
            self.assertEqual(desk.get(citation['source_url']+'wrong').status_code, 404)
            operating = agent_api.assistants.policies()['P-201']
            self.assertEqual(desk.get(operating['source_url']).text.splitlines()[operating['line']-1].split('\t')[2], operating['quote'])
            self.assertIsNone(answer['snapshot']['quality']['score'])
            stats = desk.get('/api/agents/quality').json()
            self.assertEqual((stats['grounded'],stats['verified'],stats['scored'],stats['relevancy']), (1,1,0,None))
            self.assertNotIn(question, json.dumps(answer))
            with patch.object(agent_api.assistants, 'policy_answer', side_effect=RuntimeError):
                self.assertEqual(desk.post(policy, headers=headers, json={'question':question}).status_code, 503)
            self.assertEqual(desk.get(policy+'/versions/2', headers=headers).json(), answer)
            self.assertEqual(desk.get(policy+'/versions/4', headers=headers).json()['event'], 'run_failed')
            with patch.object(agent_api.assistants, 'discover', return_value={'status':'complete','fields':[]}):
                self.assertEqual(desk.post('/api/agents/discovery').status_code, 200)
                self.assertEqual(desk.get('/api/agents/discovery/versions/2').json()['snapshot']['fields'], [])
            for title in ('First notice', 'Corrected notice', None):
                body = (f'<rss><channel><item><title>{title}</title><link>https://www.rbi.org.in/scripts/NotificationUser.aspx?Id=1</link></item></channel></rss>' if title else 'bad XML').encode()
                monitor.poll('RBI', lambda _: body)
            feed = '/api/agents/feed/versions'
            first, amended, failed = [desk.get(f'{feed}/{number}?source=RBI').json()['snapshot'] for number in (1,2,3)]
            self.assertEqual([first['items'][0]['title'], amended['items'][0]['title']], ['First notice','Corrected notice'])
            self.assertEqual(amended['items'], failed['items'])
            self.assertEqual(first['observed_ids'], ['1'])
            self.assertIsNotNone(failed['error'])
