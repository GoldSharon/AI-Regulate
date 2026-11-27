import {test, expect} from '@playwright/test';

test('AI agents are reachable without loading case data, and scan results and history stay with their sample', async ({page})=>{
  let caseReads=0;
  await page.route('**/api/cases',route=>{caseReads++;return route.fulfill({json:[]});});
  await page.route('**/api/agents/discovery/databases',route=>route.fulfill({json:[{id:'DEMO-DB-01',name:'Contact and service catalog'},{id:'DEMO-DB-02',name:'Insurance claims intake'}]}));
  const calls=[];
  await page.route('**/api/agents/discovery?source=*',route=>{
    const source=new URL(route.request().url()).searchParams.get('source'); calls.push([route.request().method(),source]);
    return route.fulfill({json:{database:source,status:source==='DEMO-DB-02'?'complete':'incomplete',fields:source==='DEMO-DB-02'?
      [{table:'claimants',column:'email',category:'contact'},{table:'claims',column:'status',category:'no_signal'}]:[{table:'contacts',column:'code',category:'unclear'}],steps:['inspect_tables','classify']}});
  });
  const history=[];
  await page.route('**/api/agents/discovery/versions?*',route=>{history.push(new URL(route.request().url()).searchParams.get('source'));return route.fulfill({json:[]});});
  await page.goto('/#assistant');
  const nav=page.getByRole('navigation',{name:'Main navigation'});
  await expect(nav.getByRole('link',{name:'Employee Q&A'})).toHaveAttribute('aria-current','page');
  await nav.getByRole('link',{name:'Personal-data discovery'}).click();
  const select=page.getByRole('combobox',{name:'Sample database'});
  await select.selectOption('DEMO-DB-02');
  await page.getByRole('button',{name:'Scan sample database'}).click();
  await expect(page.getByText(/1 of 2 fields flagged/)).toBeVisible();
  await expect(page.getByRole('region',{name:'Flagged for review'})).toContainText('claimants.email');
  await page.getByRole('button',{name:'View version history'}).click();
  await expect.poll(()=>history.at(-1)).toBe('DEMO-DB-02');
  await select.selectOption('DEMO-DB-01');
  await expect(page.getByText('claimants.email')).toHaveCount(0);
  await expect.poll(()=>history.at(-1)).toBe('DEMO-DB-01');
  await page.getByRole('button',{name:'Scan sample database'}).click();
  await expect(page.getByText(/No reliable flag count is available/)).toBeVisible();
  expect(calls).toEqual([['POST','DEMO-DB-02'],['POST','DEMO-DB-01']]);expect(caseReads).toBe(0);
});
