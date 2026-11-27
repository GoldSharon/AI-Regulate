import {test, expect} from '@playwright/test';
import {createRequire} from 'node:module';

const require = createRequire(import.meta.url);
const empty = {sources:0, findings:0, new_obligations:0, pending:0, still_open:0, approved:0, rejected:0, sensitive_fields:null, high:0,medium:0,low:0};
const rbi = {...empty, sources:1, findings:2, new_obligations:3, pending:2, high:1, medium:1};
const result = () => ({departments:{RBI:{...rbi}, SEBI:{...empty},IRDAI:{...empty}},totals:{...rbi,pending:3,findings:3},unassigned_findings:1});

test('dashboard refreshes decisions silently and opens the selected department', async ({page}) => {
  const snapshot = result(); let available=true;
  await page.clock.install();
  await page.route('**/api/departments/overview',route=>available ? route.fulfill({json:snapshot}) : route.fulfill({status:503}));
  await page.route('**/api/agents/discovery/summary',route=>route.fulfill({json:{sensitive_fields:2,version:8}}));
  await page.route('**/api/rule-changes?department=*',route=>route.fulfill({json:[]}));
  await page.route('**/api/cases', () => {throw Error('Dashboard requested the full register');});
  await page.goto('/#dashboard');
  const nav = page.getByRole('navigation',{name:'Main navigation'});
  await expect(nav.getByRole('link')).toHaveText(['Dashboard','Add Source','RBI','SEBI','IRDAI','Employee Q&A','Personal-data discovery']);
  const card = page.getByRole('article').filter({has:page.getByRole('link',{name:'Open RBI dashboard'})});
  const row = (label) => card.locator('dl > div').filter({has:page.getByText(label,{exact:true})}).locator('dd');
  const labels = ['Pending','Approved','Rejected'];
  const summary = page.getByRole('region',{name:'Summary'});
  await expect(summary.locator('dt')).toHaveText([...labels,'Sensitive data fields']);
  await expect(summary.locator('dd')).toHaveText(['3','0','0',/2\s*Latest completed scan · v8/]);
  await expect(card.locator('dt')).toHaveText(labels);
  await expect(row('Pending')).toHaveText('2');
  await expect(page.getByText('Severity',{exact:true})).toHaveCount(0);
  await expect(page.getByText(/Findings with no assigned department/)).toBeVisible();
  snapshot.departments.RBI.pending--; snapshot.departments.RBI.approved++;snapshot.totals.pending--;snapshot.totals.approved++;
  await page.clock.fastForward(11000);
  await expect(row('Pending')).toHaveText('1');
  await expect(row('Approved')).toHaveText('1');
  available=false;await page.clock.fastForward(11000);
  await expect(row('Pending')).toContainText('Not available');
  available=true;await page.clock.fastForward(11000);await expect(row('Pending')).toHaveText('1');
  await card.getByRole('link').click();await expect(page).toHaveURL(/#dept\/RBI$/);
  await expect(page.getByRole('heading',{level:1,name:'RBI dashboard'})).toBeFocused();
  await expect(summary.locator('dt')).toHaveText(labels);
  await expect(summary.locator('dd')).toHaveText(['1','1','0']);
  await expect(nav.getByRole('link',{name:'RBI',exact:true})).toHaveAttribute('aria-current','page');
  await nav.getByRole('link',{name:'SEBI'}).click();await expect(page.getByText('No sources have been assigned to SEBI yet.')).toBeVisible();
});

test('sensitive fields distinguishes no scan, no flags and an unavailable scan service', async ({page}) => {
  await page.clock.install();
  await page.route('**/api/departments/overview',route=>route.fulfill({json:result()}));
  let scan = {sensitive_fields:null,version:null};
  await page.route('**/api/agents/discovery/summary',route=>scan ? route.fulfill({json:scan}) : route.fulfill({status:503}));
  await page.goto('/#dashboard');
  const summary = page.getByRole('region',{name:'Summary'});
  const value = summary.locator('dd').last();
  await expect(value).toContainText('No completed scan yet');
  await expect(value).toContainText('Not available');
  scan = {sensitive_fields:0,version:2};
  await page.clock.fastForward(11000);
  await expect(value).toHaveText(/0\s*Latest completed scan · v2/);
  scan = null;
  await page.clock.fastForward(11000);
  await expect(value).toContainText('Scan count unavailable');
  await expect(value).toContainText('Not available');
  await expect(summary.locator('dd').first()).toHaveText('3');
  await summary.getByRole('link',{name:'Sensitive data fields'}).click();
  await expect(page.getByRole('heading',{level:1,name:'Personal-data discovery'})).toBeVisible();
});

test('each department lists its findings inline and filters them by review status', async ({page}) => {
  await page.route('**/api/departments/overview', route => route.fulfill({json:result()}));
  const states = [['awaiting_review','Pending'],['approved','Approved'],['rejected','Rejected']];
  const findings = Object.fromEntries(['RBI','SEBI','IRDAI'].map(code => [code, states.map(([status,label],index) => ({
    id:`aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaa${index}`, number:index+1, title:`${code} policy ${index+1}`, department:code,
    kind:'gap', severity:'medium', owner:'Operations', locator:`§${index+1}`, summary:`${label} finding for ${code}.`, status,
  }))]));
  await page.route('**/api/rule-changes?department=*',route => route.fulfill({json:findings[new URL(route.request().url()).searchParams.get('department')]}));
  await page.route('**/api/departments/*/policies',route => {
    const code = new URL(route.request().url()).pathname.split('/')[3];
    return route.fulfill({json:{withheld_findings:0,policies:[{id:'P-1',title:`${code} policy manual`,handbook:'Internal handbook',document:'HB',source_sha256:'test',text:`Approved wording for ${code}.`,locator:'§8',findings:findings[code].map(row=>({...row,locators:[row.locator]}))}]}});
  });
  await page.goto('/#dashboard');
  const compare = page.getByRole('link',{name:'Compare rules'});
  await expect(page.getByRole('heading',{name:'Departments'})).toBeVisible();
  await expect(page.getByRole('main').getByRole('link',{name:'Add a source'})).toBeVisible();
  await expect(page.getByRole('combobox',{name:'Status'})).toHaveCount(0);
  for (const code of ['RBI','SEBI','IRDAI']) {
    await page.getByRole('link',{name:`Open ${code} dashboard`}).click();
    const section = page.getByRole('region',{name:`${code} findings`});
    const filter = section.getByRole('combobox',{name:'Status'});
    await expect(compare).toHaveCount(0);
    await expect(filter.getByRole('option')).toHaveText(['All','Pending','Approved','Rejected']);
    await expect(filter).toHaveValue('all');
    await expect(section.getByRole('listitem')).toHaveCount(3);
    for (const row of findings[code]) {
      await filter.selectOption(row.status);
      await expect(section.getByRole('listitem')).toHaveCount(1);
      await expect(section.getByRole('link',{name:new RegExp(row.title)})).toHaveAttribute('href',`#changes/${code}/${row.id}`);
    }
    await expect(page.getByRole('main').getByRole('link',{name:'Add a source'})).toHaveCount(0);
    await page.getByRole('button',{name:'List policies'}).click();
    const policies = page.getByRole('region',{name:`${code} policies`});
    await expect(policies.getByRole('heading',{name:`P-1 · ${code} policy manual`})).toBeVisible();
    await expect(policies.getByText(`Approved wording for ${code}.`)).toBeVisible();
    await expect(policies.getByText('Policy source: Internal handbook · HB · §8')).toBeVisible();
    await expect(policies.getByRole('heading',{name:'Related findings'})).toHaveCount(0);
    await expect(policies.locator('a[href^="#changes/"]')).toHaveCount(0);
    await expect(policies.getByText(/^Regulatory clause:/)).toHaveCount(0);
    await expect(policies.getByText(/^(Pending|Approved|Rejected)$/)).toHaveCount(0);
    await expect(page.getByRole('region',{name:'Summary'}).getByText('Pending',{exact:true})).toBeVisible();
    await page.getByRole('button',{name:'Back',exact:true}).click();
    await expect(filter).toHaveValue('rejected');
    await expect(section.getByRole('listitem')).toHaveCount(1);
    await filter.selectOption('all');
    await expect(section.getByRole('listitem')).toHaveCount(3);
    await page.getByRole('link',{name:'All departments'}).click();
  }
});

test('department policy list handles unavailable or unverified evidence without exposing another department', async ({page})=>{
  await page.clock.install();
  await page.route('**/api/departments/overview',route=>route.fulfill({json:result()}));
  await page.route('**/api/rule-changes?department=*',route=>route.fulfill({json:[]}));
  let available=false;
  await page.route('**/api/departments/RBI/policies',route=>available ? route.fulfill({json:{policies:[],withheld_findings:1}}) : route.fulfill({status:503}));
  await page.goto('/#dept/RBI');
  await page.getByRole('button',{name:'List policies'}).click();
  await expect(page.getByText(/Couldn’t load policies/)).toBeVisible();
  await expect(page.getByText(/No verified policy links/)).toHaveCount(0);
  available=true; await page.clock.fastForward(61000);
  await expect(page.getByText('No verified policy links for RBI yet.')).toBeVisible();
  await expect(page.getByText(/some citations could not be verified/)).toBeVisible();
  await page.getByRole('navigation',{name:'Main navigation'}).getByRole('link',{name:'SEBI'}).click();
  await expect(page.getByRole('heading',{name:'SEBI findings'})).toBeVisible();
  await expect(page.getByRole('button',{name:'List policies'})).toBeVisible();
  await expect(page.getByText('No verified policy links for RBI yet.')).toHaveCount(0);
});

test('department findings update without clearing the selected status', async ({page}) => {
  await page.clock.install();
  const row = {id:'aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa',number:1,title:'Card policy',kind:'gap',severity:'medium',status:'awaiting_review'};
  await page.route('**/api/departments/overview', route=>route.fulfill({json:result()}));
  let failed=true;
  await page.route('**/api/rule-changes?department=RBI', route=>failed ? route.fulfill({status:503}) : route.fulfill({json:[row]}));
  await page.goto('/#dept/RBI');
  const section=page.getByRole('region',{name:'RBI findings'});
  await expect(section.getByRole('status')).toContainText('Couldn’t load findings');
  failed=false;
  await page.clock.fastForward(11000);
  await expect(section.getByRole('link')).toHaveCount(1);
  await section.getByRole('combobox').selectOption('approved');
  await expect(section.getByRole('status')).toHaveText('No approved findings for RBI.');
  row.status='approved';
  await page.clock.fastForward(11000);
  await expect(section.getByRole('combobox')).toHaveValue('approved');
  await expect(section.getByRole('link')).toContainText('Approved');
});

for (const width of [320,1440]) test(`accessible dashboard layout at ${width}px`, async ({page}) => {
  await page.setViewportSize({width,height:850});await page.route('**/api/departments/overview',route=>route.fulfill({json:result()}));
  await page.goto('/');await expect(page.getByRole('link',{name:'Open IRDAI dashboard'})).toBeVisible();
  await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
  expect(await page.evaluate(async ()=>(await window.axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21aa']})).violations.map(v=>v.id))).toEqual([]);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await expect(page.getByRole('button',{name:'Refresh cases'})).toHaveCount(0);
});
