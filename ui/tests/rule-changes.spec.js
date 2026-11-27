import { test, expect } from '@playwright/test';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const id = 'aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa';
const caseId = 'bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb';
const section = (document, locator, quote) => ({id:document+' '+locator, document, title:document, locator, quote});
const incoming = section('New circular','§2','Remove access within 24 hours of termination.');
const prior = {...section('Earlier circular','§1','Remove access within 7 days of termination.'), relation:'amends_in_part', amended_by:incoming.id};
const policy = section('Staff handbook','§8','Remove access in the next weekly run.');
const finding = {id, case_id:caseId, revision:1, status:'awaiting_review', kind:'changed', severity:'high', owner:'Identity Operations', deadline:'Within 24 hours', score:0.85, title:'Supplier access after termination', action:'Switch to a termination-triggered review.', answer:'The weekly run cannot guarantee the new 24-hour limit.', policies:[policy], incoming:[incoming], prior:[prior]};

for (const width of [320,1440]) test(`compares the baseline with a cited amendment at ${width}px`, async ({page}) => {
  await page.setViewportSize({width, height:850});
  await page.route('**/api/rule-baseline', route=>route.fulfill({json:[{...policy,text:policy.quote}]}));
  await page.route('**/api/rule-changes?department=RBI', route=>route.fulfill({json:[{...finding,number:1,summary:finding.answer,department:'RBI',locator:'§2'}]}));
  await page.route('**/api/rule-changes/'+id, route=>route.fulfill({json:finding}));
  await page.goto('/#changes/RBI');
  await page.getByText('1. Inspect the approved policy baseline').click();
  await expect(page.getByText(policy.quote)).toBeVisible();
  await page.getByRole('combobox',{name:'Impact'}).selectOption('gap');
  await expect(page.getByText('No findings match this impact.')).toBeVisible();
  await page.getByRole('combobox',{name:'Impact'}).selectOption('changed');
  await page.getByRole('link',{name:/Supplier access after termination/}).click();
  await expect(page.getByRole('heading',{name:'Rule comparison',exact:true})).toBeFocused();
  await page.getByRole('checkbox',{name:/Highlight wording/}).check();
  await expect(page.locator('blockquote').filter({hasText:'7 days'})).toHaveText(prior.quote);
  await expect(page.locator('mark').filter({hasText:'24'})).toBeVisible();
  await expect(page.getByText(policy.quote)).toBeVisible();
  await expect(page.getByRole('link',{name:'Open officer review'})).toHaveAttribute('href',`#case/${caseId}/finding/${id}`);
  await expect(page.getByRole('link',{name:'Back to findings'})).toHaveAttribute('href','#dept/RBI');
  await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});
  expect(await page.evaluate(async ()=>(await window.axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21aa']})).violations.map(item=>item.id))).toEqual([]);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});

test('withholds unverified evidence and never invents a predecessor', async ({page})=>{
  let failed = true;
  await page.route('**/api/rule-changes/'+id, route=>failed ? route.fulfill({status:409}) : route.fulfill({json:{...finding,kind:'gap',prior:[]}}));
  await page.goto('/#changes/'+id);
  await expect(page.getByText(/original evidence could not be verified/)).toBeVisible();
  await expect(page.getByRole('link',{name:'Open officer review'})).toHaveCount(0);
  failed=false; await page.getByRole('button',{name:'Try again'}).click();
  await expect(page.getByText(/No earlier regulatory clause is verified/)).toBeVisible();
  await expect(page.getByRole('checkbox')).toHaveCount(0);
  await expect(page.getByText(incoming.quote)).toBeVisible();
});

test('compares two uploaded passages without implying an amendment', async ({page})=>{
  const base = '**/api/rule-changes/'+id;
  await page.route(base, route=>route.fulfill({json:{...finding,document:'PDF-new',kind:'gap',prior:[]}}));
  await page.route(base+'/earlier-pdfs', route=>route.fulfill({json:[{id:caseId,title:'Original rule',issued:'2026-01-05'}]}));
  await page.route(base+'/earlier-pdfs/'+caseId, route=>route.fulfill({json:[prior]}));
  await page.goto('/#changes/'+id);
  await page.getByText('Compare with an earlier uploaded PDF').click();
  await page.getByRole('combobox',{name:'Earlier PDF',exact:true}).selectOption(caseId);
  await page.getByRole('combobox',{name:'Earlier passage',exact:true}).selectOption(prior.id);
  await expect(page.getByRole('heading',{name:'Selected earlier wording'})).toBeVisible();
  await expect(page.locator('mark').filter({hasText:'24'})).toBeVisible();
  await expect(page.getByText(/not part of the finding’s verified amendment history/)).toBeVisible();
  await expect(page.getByRole('heading',{name:'Earlier regulatory rule'})).toHaveCount(0);
});
