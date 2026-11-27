import test from 'node:test';
import assert from 'node:assert/strict';
import { portfolio, taskDeadlines } from '../src/portfolio.js';
import { reviewBreakdown } from '../src/reviewMetrics.js';

test('review counts reconcile across departments, institutions and source issuers',()=>{
  const cases=[{id:'first',document:'RBI-DEMO-2',reporting_unit:' SBI ',findings:[{id:'a',owner:'Credit',status:'awaiting_review'},{id:'b',owner:'credit',status:'approved'}]},
    {id:'second',document:'PDF-test',source_host:'www.sebi.gov.in',reporting_unit:'sbi',findings:[{id:'c',owner:'',status:'rejected'},{id:'d',owner:'Credit',status:'unknown'}]},
    {id:'third',document:'PDF-file',title:'SBI title is not attribution',findings:[]}];
  assert.equal(reviewBreakdown(null,'team'),null);assert.equal(reviewBreakdown([{id:'missing'}],'unit'),null);
  for(const mode of ['team','unit','issuer']){
    const {rows,totals,groups}=reviewBreakdown(cases,mode);assert.deepEqual(totals,{total:4,awaiting_review:1,approved:1,rejected:1,other:1});assert.equal(rows.length,4);assert.equal(groups.reduce((count,group)=>count+group.counts.total,0),4);
  }
  assert.deepEqual(reviewBreakdown(cases,'team').groups.map(group=>group.label),['Credit','Unassigned']);
  assert.deepEqual(reviewBreakdown(cases,'unit').groups.map(group=>[group.label,group.counts.total]),[['SBI',4],['Unit not recorded',0]]);
  assert.deepEqual(reviewBreakdown(cases,'issuer').groups.map(group=>group.label),['RBI','SEBI','Issuer not recorded']);
  assert.equal(reviewBreakdown([],'team').totals.total,0);
});

test('only open tasks with real absolute dates count as overdue; today is not overdue',()=>{
  assert.equal(taskDeadlines(null,[]),null);
  const findings=['2026-11-26','2026-11-27','within 2 days','2026-02-31','2025-01-01'].map((deadline,id)=>({id,deadline}));
  const tasks=findings.map(({id})=>({finding_id:id,status:id===4?'closed':'open'}));
  assert.deepEqual(taskDeadlines([{findings}],tasks,'2026-11-27'),{open:4,dated:2,overdue:1});
});

test('portfolio separates extracted duties, mapped drafts, rejected gaps and observed scores',()=>{
  assert.equal(portfolio(null),null);
  const result=portfolio([{inventory:[{duties:[{mapping:'drafted'},{mapping:'unresolved'}]}],findings:[
    {kind:'gap',severity:'high',status:'approved',trust:{score:0}}, {kind:'gap',severity:'high',status:'rejected',trust:{score:null}},
    {kind:'covered',status:'awaiting_review',trust:{score:1},verification:{citations_valid:true},citations:[{quote:'text',locator:'§1'}]}]}]);
  assert.deepEqual([result.duties,result.mapped,result.gaps,result.high,result.verified,result.pending,result.approved,result.rejected,result.confidence,result.scored],[2,1,1,1,1,1,1,1,0.5,2]);
});
import { evidenceLabel, parseCases, reviewOverview, reviewPayload, scoreText, validateReview, wasEdited } from '../src/model.js';

const finding = {
  id: 'f1',
  revision: 2,
  answer: 'Unchanged',
  action: '',
  owner: '',
  citations: [{ id: 'c', document: 'd', locator: 'l', quote: 'q' }],
  verification: { citations_valid: true },
};

test('overview distinguishes unknown from zero and links only to a pending finding', () => {
  assert.deepEqual(reviewOverview(null), { cases: null, pending: null, signed: null, next: null });
  assert.deepEqual(reviewOverview([]), { cases: 0, pending: 0, signed: 0, next: null });
  const item = { id: 'c1', findings: [{ status: 'approved' }, { status: 'rejected' }, { id: 'f3', status: 'awaiting_review' }] };
  assert.deepEqual(reviewOverview([item]), { cases: 1, pending: 1, signed: 2, next: { caseId: 'c1', findingId: 'f3' } });
  assert.equal(reviewOverview([item, { findings: 'malformed' }]).pending, null);
});

test('unknown trust is distinct from a genuine zero or one', () => {
  for (const score of [null, undefined, NaN, -1, 1.1, '0']) assert.equal(scoreText(score), 'Unknown');
  assert.deepEqual([0, 0.125, 1].map(scoreText), ['0%', '12.5%', '100%']);
});
test('only valid case arrays represent a snapshot, and only [] means empty', () => {
  assert.deepEqual(parseCases([]), []);
  const item = { id: 'a', document: 'Demo', status: 'queued' };
  assert.deepEqual(parseCases([item]), [item]);
  for (const payload of [null, {}, [null], [{}], [item, item]]) assert.throws(() => parseCases(payload));
});
test('partial evidence never inherits an all-clear from the boolean', () => {
  assert.equal(evidenceLabel(finding), 'Citation check passed');
  for (const change of [
    { citations: null },
    { citations: [] },
    { citations: [{}] },
    { citations: [null] },
    { verification: {} },
    { verification: { citations_valid: false } },
  ])
    assert.notEqual(evidenceLabel({ ...finding, ...change }), 'Citation check passed');
});
test('attestation flag is authoritative, with history and invalidated-judge fallbacks', () => {
  assert.equal(wasEdited({ requires_attestation: true }), true);
  assert.equal(wasEdited({ requires_attestation: false, history: [{ decision: 'edit' }] }), false);
  assert.equal(wasEdited({ history: [{ decision: 'edit' }] }), true);
  assert.equal(wasEdited({ verification: { judge: 'invalidated_by_edit' } }), true);
});
test('covered, changed and gap use the same revision and evidence rules', () => {
  for (const kind of ['covered', 'changed', 'gap']) {
    const edited = { ...finding, kind, requires_attestation: true };
    assert.equal(validateReview({ ...finding, kind }, 'approve', 'Reviewed', 'Unchanged', '', 'key'), '');
    for (const note of ['Reviewed', 'Evidence checked:', 'evidence checked: source', ' Evidence checked: source'])
      assert.match(validateReview(edited, 'approve', note, 'Unchanged', '', 'key'), /Begin the approval note/);
    assert.equal(validateReview(edited, 'approve', 'Evidence checked: locator 1', 'Unchanged', '', 'key'), '');
    assert.equal(validateReview(edited, 'reject', 'Not supported', 'Unchanged', '', 'key'), '');
  }
});
test('no fabricated action, no edit through sign-off, no blank key or revision', () => {
  assert.deepEqual(reviewPayload('approve', 2, 'Reviewed', 'Unchanged', ''), {
    decision: 'approve',
    revision: 2,
    note: 'Reviewed',
    answer: 'Unchanged',
  });
  assert.equal(validateReview(finding, 'edit', 'Corrected', 'New answer', '', 'key'), '');
  assert.match(validateReview(finding, 'edit', 'Corrected', 'Unchanged', '', 'key'), /Change the answer/);
  assert.match(validateReview(finding, 'approve', 'Reviewed', 'Unchanged', '', ''), /officer key/);
  assert.match(
    validateReview({ ...finding, revision: null }, 'approve', 'Reviewed', 'Unchanged', '', 'key'),
    /revision/,
  );
});
