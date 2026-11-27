import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const [mode, findingId] = process.argv.slice(2);
const url = new URL(process.env.LAB_UI_URL || 'http://127.0.0.1:8790');
assert.equal(url.hostname, '127.0.0.1', 'Use a disposable loopback demonstration server only.');
assert.equal(process.env.LAB_DISPOSABLE_REVIEW, '1', 'Set LAB_DISPOSABLE_REVIEW=1 only for a disposable demo database.');
assert.ok(['reject', 'edit-approve'].includes(mode) && findingId && process.env.OFFICER_KEY);
const get = async (path) => { const res = await fetch(new URL(path, url)); assert.ok(res.ok); return res.json(); };
const before = await get('/api/cases');
const caseItem = before.find((candidate) => candidate.findings.some((item) => item.id === findingId));
assert.ok(caseItem?.document.startsWith('RBI-DEMO-'));
const finding = caseItem.findings.find((item) => item.id === findingId);
assert.equal(finding.status, 'awaiting_review');
assert.equal(finding.revision, 1);
if (mode === 'edit-approve') assert.equal(finding.kind, 'gap');
const tasksBefore = (await get('/api/tasks')).length;
const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN || undefined, headless: true });
try {
  const page = await browser.newPage();
  await page.goto(new URL(`/#case/${caseItem.id}`, url).href);
  if (caseItem.findings.length > 1) await page.getByLabel('Select finding').selectOption(findingId);
  const submit = async (decision, note, button) => {
    await page.locator(`label:has(input[value="${decision}"])`).click();
    if (decision === 'edit') {
      await page.getByLabel('Proposed action').fill(finding.action + ' Retain dated evidence of the control-owner review.');
    }
    await page.getByLabel('Review note').fill(note);
    await page.getByLabel('Officer key', {exact:true}).fill(process.env.OFFICER_KEY);
    const response = page.waitForResponse((result) => result.url().endsWith(`/api/findings/${findingId}/review`));
    await page.getByRole('button', {name:button}).click();
    assert.equal((await response).status(), 200);
    await page.getByText(new RegExp(`${decision === 'edit' ? 'Edit saved for' : 'Decision recorded for'} ${findingId}`)).waitFor();
  };
  if (mode === 'reject') {
    await submit('reject', process.env.LAB_REVIEW_NOTE || 'Synthetic officer declines the proposed interpretation after checking the cited evidence.', 'Reject finding');
  } else {
    await submit('edit', 'Synthetic workflow verification: require evidence retention in the action.', 'Save edit for re-review');
    assert.equal((await get('/api/tasks')).length, tasksBefore);
    await submit('approve', 'Evidence checked: synthetic officer compared the cited PDF clause, approved procedure and control row before accepting the revised demo task.', 'Approve finding');
  }
  const after = (await get('/api/cases')).find((item) => item.id === caseItem.id).findings.find((item) => item.id === findingId);
  assert.equal(after.status, mode === 'reject' ? 'rejected' : 'approved');
  assert.deepEqual(after.history.map((event) => event.decision), mode === 'reject' ? ['reject'] : ['edit', 'approve']);
  const stale = await fetch(new URL(`/api/findings/${findingId}/review`,url), {method:'POST', headers:{'Content-Type':'application/json','X-Officer-Key':process.env.OFFICER_KEY}, body:JSON.stringify({decision:'approve',revision:1,note:'Replay stale decision in disposable test.'})});
  assert.equal(stale.status, 409);
  const tasks = await get('/api/tasks');
  assert.equal(tasks.length - tasksBefore, mode === 'reject' ? 0 : 1);
  assert.equal(tasks.filter((task) => task.finding_id === findingId).length, mode === 'reject' ? 0 : 1);
  console.log(JSON.stringify({case:caseItem.id, document:caseItem.document, finding:findingId, ui:mode, revision:after.revision,
    history:after.history.map((event) => event.decision), stale_status:stale.status, task_delta:tasks.length-tasksBefore}));
} finally { await browser.close(); }
