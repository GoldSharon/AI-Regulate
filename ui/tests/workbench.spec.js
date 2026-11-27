import { expect, test } from '@playwright/test';
import { createRequire } from 'node:module';
import { mkdir } from 'node:fs/promises';

const require = createRequire(import.meta.url);
const caseId = 'cdffc691-67ff-44e7-b881-000000000001';
const findingId = '784591fb-5e82-457f-83d8-000000000002';
const source = 'DEMO-VA-02';
const baseFinding = {
  id: findingId,
  answer: 'Test interpretation',
  action: 'Inspect the source',
  kind: 'gap',
  actor: 'Test institution',
  status: 'awaiting_review',
  revision: 1,
  severity: 'low',
  owner: 'Test owner',
  deadline: 'Not specified',
  citations: [{ id: 'source-12', document: source, locator: 'Section 12', quote: 'Test source passage.' }],
  verification: { citations_valid: true, judge: 'supported' },
  trust: { score: null },
  history: [],
};
const makeCase = (finding = baseFinding) => ({
  id: caseId,
  document: source,
  status: 'awaiting_review',
  steps: [{ tool: 'read', outcome: 'Checked source record' }],
  findings: [finding],
  note: null,
});
const reviewUrl = `**/api/findings/${findingId}/review`;
const json = (route, data, status = 200) => route.fulfill({ json: data, status });
const dataRoute = async (page, getCases) => page.route('**/api/cases', (route) => json(route, getCases()));
const openFile = (page) => page.goto(`/#case/${caseId}`);

test('email reply pins one finding revision and waits for recorded delivery',async({page})=>{
  await dataRoute(page,()=>[{...makeCase(),email_review_available:true}]);
  await page.goto(`/#case/${caseId}/finding/${findingId}/reply/9`);
  await expect(page.getByText(/revision is no longer pending/)).toBeVisible();
  await expect(page.getByRole('button',{name:'Send reply via Mailpit'})).toHaveCount(0);
  await page.goto(`/#case/${caseId}/finding/${findingId}/reply/1`);
  let applied=false;
  await page.route('**/api/findings/*/email-reply',route=>{
    expect(route.request().headers()['x-officer-key']).toBe('test-key');
    expect(route.request().postDataJSON()).toEqual({revision:1,text:'Rejected',delivery:'demo'});
    return json(route,{id:'receipt',state:'queued'},202);
  });
  await page.route('**/api/email-replies/receipt',route=>json(route,{state:applied?'applied':'waiting'}));
  await page.getByLabel('Reply message').fill('Rejected');
  await page.getByLabel('Officer key for email reply').fill('test-key');
  await page.getByRole('button',{name:'Send reply via Mailpit'}).click();
  await expect(page.getByText(/Waiting for the authorized reply/)).toBeVisible();
  applied=true;
  await expect(page.getByText(/Email decision recorded/)).toBeVisible();
});

test('dashboard lands on metrics and supports website configuration, fetch and PDF intake',async({page})=>{
  await dataRoute(page,()=>[makeCase()]);
  let sites=[];
  await page.route('**/api/tasks',route=>json(route,[]));
  await page.route('**/api/agents/quality',route=>json(route,{answers:0,scored:0,grounded:0,failed:0,verified:0,relevancy_n:0,faithfulness_n:0}));
  await page.route('**/api/agents/monitor',route=>json(route,{sources:sites,items:[],new_publications:0}));
  await page.route('**/api/agents/websites',route=>{const data=route.request().postDataJSON();sites=[{...data,source:'demo'}];return json(route,sites[0]);});
  await page.route('**/api/agents/websites/demo/fetch',route=>json(route,{status:'checked',baseline:true,observed:2,new:0}));
  await page.route('**/api/documents?*',route=>{expect(route.request().headers()['content-type']).toBe('application/pdf');expect(new URL(route.request().url()).searchParams.get('department')).toBe('SEBI');return json(route,{id:caseId,status:'queued',notification:{recipient:'sebi@example.test',status:'queued'},inbox_url:'http://127.0.0.1:8026/'},202);});
  await page.goto('/');await expect(page.getByRole('heading',{name:'Compliance dashboard'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Departments'})).toBeVisible();await expect(page.getByRole('link',{name:'Open RBI dashboard'})).toBeVisible();
  await page.setViewportSize({width:320,height:850});await noOverflow(page);await accessibility(page);
  await page.getByRole('link',{name:'Add a source'}).click();
  const sourceTypes=page.getByRole('group',{name:'Source type'});
  await expect(sourceTypes.getByRole('button')).toHaveText(['PDF document','Regulator website']);
  await sourceTypes.getByRole('button',{name:'Regulator website'}).click();
  await page.getByLabel('Website name').fill('RBI source');await page.getByLabel('Regulator website URL').fill('https://www.rbi.org.in/notices');
  await page.getByLabel('Fetch mode').selectOption('auto');await page.getByLabel('Check interval').fill('15');await page.getByRole('button',{name:'Save website'}).click();
  await expect(page.getByText(/automatic checks every 15 minutes/)).toBeVisible();await page.getByRole('button',{name:'Fetch now'}).click();await expect(page.getByText(/initial baseline recorded/)).toBeVisible();
  await page.getByRole('button',{name:'Edit settings'}).click();await page.getByLabel('Fetch mode').selectOption('manual');await page.getByRole('button',{name:'Save website'}).click();await expect(page.getByText(/manual fetch only/)).toBeVisible();
  await page.getByRole('button',{name:'PDF document'}).click();await page.getByLabel('PDF file').setInputFiles({name:'Demo.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-test')});await page.getByLabel('Issue date').fill('2026-01-12');
  for (const department of ['RBI','IRDAI','SEBI']) {
    await page.getByLabel('Receiving department').selectOption(department);
    await expect(page.locator('#department-mail-help')).toContainText(`${department.toLowerCase()}-approver@example.test receives a separate review link`);
  }
  await page.getByRole('button',{name:'Add PDF and queue case'}).click();
  await expect(page.getByText(/Upload email for sebi@example.test: queued/)).toBeVisible();await expect(page.getByRole('link',{name:'Open upload inbox'})).toHaveAttribute('href','http://127.0.0.1:8026/');
  await expect(page.getByRole('link',{name:'Open case'})).toHaveAttribute('href',`#case/${caseId}`);await noOverflow(page);await accessibility(page);
});

test('retained case versions compare without providing review actions', async ({ page }) => {
  await dataRoute(page, () => [makeCase()]);
  const versions = [2,1].map(version => ({ version, event: version === 1 ? 'migration_baseline' : 'officer_edit', actor: 'Officer', recorded_at:'2026-11-27T12:00:00Z' }));
  const base = `**/api/cases/${caseId}/versions`;
  await page.route(base+'?*', route => json(route, versions));
  for (const row of versions) await page.route(`${base}/${row.version}?*`, route => json(route, { ...row, snapshot: {
    ...makeCase({...baseFinding, answer: row.version === 1 ? 'First wording.' : 'Revised wording.'}), history:[], tasks:[], work_drafts:[], inventory:[]
  }}));
  await openFile(page);
  await page.getByRole('link', { name:'Version history' }).click();
  await expect(page.getByText('Viewing v2')).toBeVisible();
  await page.getByLabel('Compare with').selectOption('1');
  await expect(page.getByRole('heading', {name:'Changes from v1 to v2'})).toBeVisible();
  await expect(page.getByText('First wording.', {exact:true})).toBeVisible();
  await page.getByLabel('Saved version').selectOption('1');
  await expect(page.getByText(/First retained snapshot/)).toBeVisible();
  await page.getByRole('link', {name:'Link to this version'}).click();
  await page.reload();
  await expect(page.getByText('Viewing v1')).toBeVisible();
  await expect(page.getByRole('button', {name:'Approve finding'})).toHaveCount(0);
  await page.setViewportSize({width:320,height:800});
  await noOverflow(page);
  await accessibility(page);
  await page.getByRole('link', {name:'Back to live case'}).click();
  await expect(submit(page)).toBeVisible();
});
const refresh = (page) => page.getByRole('button', { name: 'Refresh cases' }).click();
const submit = (page) => page.getByRole('button', { name: 'Approve finding' });
async function fields(page, note) {
  await page.getByLabel('Review note', { exact: true }).fill(note);
  await page.getByLabel('Officer key', { exact: true }).fill('QA-only-transient-key');
}
async function noOverflow(page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}
async function accessibility(page) {
  await page.addScriptTag({ path: require.resolve('axe-core/axe.min.js') });
  const results = await page.evaluate(async () =>
    window.axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'] } }),
  );
  expect(results.violations.map((issue) => [issue.id, issue.nodes.map((node) => node.target)])).toEqual([]);
}

test('loading, offline, server error, malformed response and empty are distinct', async ({ page }) => {
  let respond;
  await page.route(
    '**/api/cases',
    (route) =>
      new Promise((resolve) => {
        respond = async (body, status) => {
          await json(route, body, status);
          resolve();
        };
      }),
  );
  await page.goto('/#workbench');
  await expect(page.getByText('Loading case register')).toBeVisible();
  await respond({ code: 'case_service_unreachable' }, 503);
  respond = null;
  await expect(page.getByText('Case service offline')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Queue case' })).toBeDisabled();
  for (const [body, status, text] of [
    [{}, 500, 'HTTP 500'],
    [{ cases: [] }, 200, 'unreadable case register'],
    [[], 200, 'No cases yet'],
  ]) {
    const request = page.waitForRequest('**/api/cases');
    await page.getByRole('button', { name: 'Try again' }).click();
    await request;
    await expect.poll(() => respond !== null).toBe(true);
    await respond(body, status);
    await expect(page.getByText(text, { exact: false }).first()).toBeVisible();
    respond = null;
  }
});

test('queue accepts only allowed documents, shows a receipt, and does not invent a case', async ({ page }) => {
  let reads = 0;
  await dataRoute(page, () => {
    reads++;
    return [];
  });
  let sent;
  await page.route('**/api/events', async (route) => {
    sent = route.request().postDataJSON();
    expect(route.request().headers()['x-officer-key']).toBeUndefined();
    await json(route, { id: caseId, status: 'queued' }, 202);
  });
  await page.goto('/#workbench');
  const select = page.getByLabel('Source document', { exact: true });
  expect(await select.locator('option').evaluateAll((options) => options.map((option) => option.value))).toEqual(['RBI-DEMO-1', 'RBI-DEMO-2', 'RBI-DEMO-3', 'DEMO-VA-01', 'DEMO-VA-02', 'DEMO-VA-03']);
  await select.selectOption({ label: 'Return of property documents (withdrawn)' });
  await expect(page.getByText('Withdrawn source. Use for historical analysis only.')).toBeVisible();
  await select.selectOption('DEMO-VA-03');
  await page.getByRole('button', { name: 'Queue case' }).click();
  await expect(page.getByText(/Queue receipt for DEMO-VA-03/)).toContainText(caseId);
  await expect(page.getByText('No cases yet')).toBeVisible();
  expect(sent).toEqual({ document: 'DEMO-VA-03' });
  expect(reads).toBe(2);
});

test('triage shortcut opens the exact pending finding, and missing links cannot review another', async ({ page }) => {
  const record = { ...makeCase(), document: 'RBI-DEMO-2', findings: [{ ...baseFinding, id: 'closed', status: 'approved' }, baseFinding] };
  await dataRoute(page, () => [record]);
  await page.goto('/#workbench');
  await page.getByLabel('Search by document or case ID').fill('payment disputes');
  await expect(page.getByRole('button', { name: /Digital payment disputes/ })).toBeVisible();
  await page.getByRole('link', { name: 'Open next review' }).click();
  await expect(page.getByLabel('Select finding')).toHaveValue(findingId);
  await expect(submit(page)).toBeEnabled();
  await page.goto(`/#case/${caseId}/finding/not-in-register`);
  await expect(page.getByRole('heading', { name: 'Finding unavailable' })).toBeVisible();
  await expect(submit(page)).toHaveCount(0);
});

test('uncertain intake delivery pauses writes and never retries the event automatically', async ({ page }) => {
  let posts = 0;
  let unblock;
  await dataRoute(page, () => []);
  await page.route('**/api/events', async (route) => {
    posts++;
    await new Promise((resolve) => {
      unblock = resolve;
    });
    await route.abort('connectionreset');
  });
  await page.goto('/#workbench');
  await page.getByRole('button', { name: 'Queue case' }).click();
  await expect(page.getByRole('button', { name: 'Queuing…' })).toBeDisabled();
  unblock();
  await expect(page.getByText(/Delivery could not be confirmed/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Queue case' })).toBeDisabled();
  await refresh(page);
  await expect(page.getByRole('button', { name: 'Queue case' })).toBeEnabled();
  expect(posts).toBe(1);
});

for (const kind of ['covered', 'changed']) {
  test(`verified ${kind} can be signed off without an owner or task`, async ({ page }) => {
    const finding = { ...baseFinding, kind, owner: '', action: '' };
    await dataRoute(page, () => [makeCase(finding)]);
    let posts = 0;
    await page.route(reviewUrl, async (route) => {
      const req = route.request();
      expect(req.headers()['x-officer-key']).toBe('QA-only-transient-key');
      expect(req.postDataJSON()).toEqual({
        decision: 'approve',
        revision: 1,
        note: 'Sources checked.',
        answer: finding.answer,
      });
      posts++;
      finding.status = 'approved';
      finding.revision++;
      await route.fulfill({ status: 204 });
    });
    await page.route('**/api/tasks', () => {
      throw new Error('The client must not dispatch a task.');
    });
    await openFile(page);
    await fields(page, 'Sources checked.');
    await submit(page).click();
    await expect(page.getByText(/This revision is approved/)).toBeVisible();
    expect(posts).toBe(1);
    expect(await page.evaluate(() => [localStorage.length, sessionStorage.length, document.cookie])).toEqual([
      0,
      0,
      '',
    ]);
  });
}

test('material non-gap edit stays pending and requires a human attestation on the new revision', async ({ page }) => {
  let finding = { ...baseFinding, kind: 'changed' };
  await dataRoute(page, () => [makeCase(finding)]);
  const reviews = [];
  await page.route(reviewUrl, async (route) => {
    const body = route.request().postDataJSON();
    reviews.push(body);
    finding = {
      ...finding,
      answer: body.answer,
      action: body.action,
      revision: finding.revision + 1,
      status: body.decision === 'edit' ? 'awaiting_review' : 'approved',
      requires_attestation: body.decision === 'edit',
      verification: { citations_valid: true, judge: 'invalidated_by_edit' },
      history: [
        ...finding.history,
        { revision: finding.revision + 1, actor: 'QA officer', decision: body.decision, note: body.note },
      ],
    };
    await json(route, {});
  });
  await openFile(page);
  await page.getByText('edit', { exact: true }).click();
  await page.getByLabel('Revised answer').fill('Amended interpretation.');
  await fields(page, 'Clarified scope.');
  await page.getByRole('button', { name: 'Save edit for re-review' }).click();
  await expect(page.getByText(/Edited finding: check/)).toBeVisible();
  await expect(page.getByLabel('Officer key', { exact: true })).toHaveValue('');
  await fields(page, 'Reviewed');
  await submit(page).click();
  await expect(page.getByText(/Begin the approval note/)).toBeVisible();
  expect(reviews).toHaveLength(1);
  await page.getByLabel('Review note', { exact: true }).fill('Evidence checked: compared section 12.');
  await submit(page).click();
  await expect(page.getByText(/This revision is approved/)).toBeVisible();
  expect(reviews.map((item) => [item.decision, item.revision, item.answer])).toEqual([
    ['edit', 1, 'Amended interpretation.'],
    ['approve', 2, 'Amended interpretation.'],
  ]);
});

test('conflict locks stale drafts; refreshed revision replaces them; reject sends canonical strings', async ({
  page,
}) => {
  const finding = { ...baseFinding };
  await dataRoute(page, () => [makeCase(finding)]);
  let posts = 0;
  await page.route(reviewUrl, async (route) => {
    posts++;
    if (posts === 1) {
      finding.revision = 2;
      await json(route, {}, 409);
    } else {
      expect(route.request().postDataJSON()).toEqual({
        decision: 'reject',
        revision: 2,
        note: 'Unsupported.',
        action: finding.action,
        answer: finding.answer,
      });
      finding.status = 'rejected';
      await json(route, {});
    }
  });
  await openFile(page);
  await fields(page, 'Reviewed.');
  await submit(page).click();
  await expect(page.getByText(/revision is no longer current/)).toBeVisible();
  await expect(submit(page)).toBeDisabled();
  await refresh(page);
  await expect(page.getByLabel('Review note')).toHaveValue('');
  await page.getByText('edit', { exact: true }).click();
  await page.getByLabel('Revised answer').fill('Discarded draft');
  await page.getByText('reject', { exact: true }).click();
  await fields(page, 'Unsupported.');
  await page.getByRole('button', { name: 'Reject finding' }).click();
  await expect(page.getByText(/This revision is rejected/)).toBeVisible();
});

test('failed refresh preserves snapshot; recovery replaces it; five-minute expiry does not poll', async ({ page }) => {
  let failing = false;
  let reads = 0;
  await page.clock.install();
  await page.route('**/api/cases', (route) => {
    reads++;
    return json(route, failing ? {} : [makeCase()], failing ? 500 : 200);
  });
  await page.goto('/#workbench');
  await expect(page.getByRole('button', { name: new RegExp(source) })).toBeVisible();
  failing = true;
  await refresh(page);
  await expect(page.getByText(/Stale snapshot/)).toBeVisible();
  await expect(page.getByRole('button', { name: new RegExp(source) })).toBeVisible();
  failing = false;
  await refresh(page);
  await expect(page.getByText(/Stale snapshot/)).toHaveCount(0);
  await page.clock.fastForward('05:01');
  await expect(page.getByText(/Stale snapshot/)).toBeVisible();
  await expect(page.getByRole('button', { name: 'Queue case' })).toBeDisabled();
  expect(reads).toBe(3);
});

test('partial citations and unknown trust cannot be mistaken for verified evidence', async ({ page }) => {
  const partial = { ...baseFinding, citations: [{ id: 'partial', locator: '§ 1' }], trust: { score: null } };
  await dataRoute(page, () => [
    {
      ...makeCase(partial),
      note: 'The source passage was withheld.',
      findings: [partial, { ...baseFinding, id: 'other', trust: { score: 0 } }],
    },
  ]);
  await openFile(page);
  await expect(page.getByText('Quote not supplied.')).toBeVisible();
  await expect(page.getByText('Partial citation details')).toBeVisible();
  await expect(page.getByText('Unknown', { exact: true })).toBeVisible();
  await expect(submit(page)).toBeDisabled();
  await expect(page.getByText(/source passage was withheld/)).toBeVisible();
  await page.getByLabel('Select finding').selectOption('other');
  await expect(page.getByText('0%', { exact: true })).toBeVisible();
  await expect(submit(page)).toBeEnabled();
});

test('denied review clears the key, keeps the note, and cannot submit twice while pending', async ({ page }) => {
  await dataRoute(page, () => [makeCase()]);
  let unblock;
  await page.route(reviewUrl, async (route) => {
    await new Promise((resolve) => {
      unblock = resolve;
    });
    await json(route, {}, 403);
  });
  await openFile(page);
  await fields(page, 'Reviewed.');
  await submit(page).click();
  await expect(page.getByRole('button', { name: 'Submitting…' })).toBeDisabled();
  await expect(page.getByLabel('Officer key', { exact: true })).toHaveValue('');
  unblock();
  await expect(page.getByText(/Authorization was denied/)).toBeVisible();
  await expect(page.getByLabel('Review note')).toHaveValue('Reviewed.');
});

test('desktop sidebar links focus real sections, retain filters and support browser history', async ({ page }) => {
  await dataRoute(page, () => [makeCase()]);
  await page.goto('/#register');
  const nav = page.getByRole('navigation', { name: 'Main navigation' });
  await expect(page.getByRole('heading', { name: 'Case register', exact: true })).toBeFocused();
  await page.getByLabel('Search by document or case ID').fill(source);
  await nav.getByRole('link', { name: 'Add Source' }).click();
  await expect(page.getByRole('heading', { name: 'Add Source' })).toBeFocused();
  await page.goBack();
  await expect(page.getByRole('heading', { name: 'Case register', exact: true })).toBeFocused();
  await expect(page.getByLabel('Search by document or case ID')).toHaveValue(source);
});

test('mobile drawer supports dismissal, cross-page shortcuts and desktop resize', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await dataRoute(page, () => [makeCase()]);
  await openFile(page);
  const menu = page.getByRole('button', { name: 'Open navigation' });
  const drawer = page.getByRole('dialog', { name: 'Workspace navigation' });
  await menu.click();
  await expect(drawer).toBeVisible();
  await expect(menu).toHaveAttribute('aria-expanded', 'true');
  await page.locator('#review-note').evaluate((field) => field.focus());
  expect(await drawer.evaluate((element) => element.matches(':modal') && element.contains(document.activeElement))).toBe(true);
  await accessibility(page);
  await page.keyboard.press('Escape');
  await expect(drawer).toHaveCount(0);
  await expect(menu).toBeFocused();
  await menu.click();
  await drawer.getByRole('link', { name: 'Add Source' }).click();
  await expect(drawer).toHaveCount(0);
  await expect(page.getByRole('heading', { name: 'Add Source' })).toBeFocused();
  await menu.click();
  await page.setViewportSize({ width: 1280, height: 850 });
  await expect(drawer).toHaveCount(0);
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Add Source' })).toHaveAttribute('aria-current', 'page');
});

for (const width of [320, 1440]) {
  test(`keyboard navigation, search, filters, long text and rendered accessibility at ${width}px`, async ({ page }) => {
    await mkdir('qa-output', { recursive: true });
    await page.setViewportSize({ width, height: 900 });
    const item = makeCase({ ...baseFinding, answer: 'Scope'.repeat(90) });
    await dataRoute(page, () => [
      item,
      { ...item, id: 'test-case-2', document: 'DEMO-VA-03', status: 'queued', findings: [], steps: [] },
    ]);
    await page.goto('/#workbench');
    await expect(page.getByRole('button', { name: new RegExp(source) })).toBeVisible();
    await page.keyboard.press('Tab');
    await expect(page.getByText('Skip to content')).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
    await accessibility(page);
    await noOverflow(page);
    await page.screenshot({ path: `qa-output/register-${width}.png`, fullPage: true });
    await page.getByLabel('Search by document or case ID').fill('no match');
    await expect(page.getByText('No matching cases')).toBeVisible();
    await page.getByRole('button', { name: 'Clear filters' }).click();
    await page.getByLabel('Filter by case status').selectOption('queued');
    await expect(page.getByRole('button', { name: new RegExp(source) })).toHaveCount(0);
    await page.getByLabel('Filter by case status').selectOption('');
    await page.getByRole('button', { name: new RegExp(source) }).click();
    await expect(page.getByText('Test source passage.')).toBeVisible();
    await noOverflow(page);
    await accessibility(page);
    await page.screenshot({ path: `qa-output/finding-${width}.png`, fullPage: true });
    await page.getByLabel('Review note').focus();
    await page.keyboard.press('Tab');
    await expect(page.getByLabel('Officer key', { exact: true })).toBeFocused();
    expect(
      await page.getByLabel('Officer key', { exact: true }).evaluate((input) => getComputedStyle(input).outlineStyle),
    ).toBe('solid');
    if (width < 1024) await page.getByRole('button', { name: 'Open navigation' }).click();
    await page.getByRole('navigation').getByRole('link', { name: 'Dashboard', exact:true }).click();
    await expect(page.getByRole('heading',{name:'Compliance dashboard'})).toBeVisible();
    await noOverflow(page);
  });
}
