import {test, expect} from '@playwright/test';

const sites = [
  {source:'RBI', name:'RBI notifications', url:'https://www.rbi.org.in/notifications_rss.xml', automatic:true,interval_minutes:60,checked_at:'2026-11-27T22:51:50Z'},
  {source:'SEBI', name:'SEBI circulars', url:'https://www.sebi.gov.in/sebirss.xml', automatic:true},
  {source:'manual', name:'Manual source', url:'https://irdai.gov.in/', automatic:false},
];
const publications = [
  {source:'RBI', title:'Payment systems notice', url:'https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=123'},
  {source:'SEBI', title:'Settlement circular', url:'https://www.sebi.gov.in/legal/circulars/settlement.pdf'},
];
const region = page=>page.getByRole('region',{name:'Actively Scanned Website'});

for (const width of [320,1440]) test(`website rows open only their own publications at ${width}px`, async ({page})=>{
  await page.setViewportSize({width,height:900});
  await page.route('**/api/agents/monitor',route=>route.fulfill({json:{sources:sites,items:publications,publications:2}}));
  await page.goto('/#dashboard');
  const list = region(page);
  const rbi = list.getByRole('button',{name:/RBI notifications/});
  const sebi = list.getByRole('button',{name:/SEBI circulars/});
  await expect(list.getByRole('link',{name:sites[0].name})).toHaveAttribute('href',sites[0].url);
  await expect(list.getByRole('link',{name:sites[1].name})).toHaveAttribute('href',sites[1].url);
  await expect(list.getByRole('link',{name:sites[2].name})).toHaveCount(0);
  await rbi.focus(); await page.keyboard.press('Enter');
  await expect(rbi).toHaveAttribute('aria-expanded','true');
  await expect(list.getByRole('link',{name:publications[0].title})).toHaveAttribute('href',publications[0].url);
  await sebi.click();
  await expect(rbi).toHaveAttribute('aria-expanded','false');
  await expect(list.getByRole('link',{name:publications[1].title})).toHaveAttribute('href',publications[1].url);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await sebi.click(); await expect(list.getByRole('link',{name:publications[1].title})).toHaveCount(0);
});

test('a site can open older files beyond the shared recent feed', async ({page})=>{
  await page.route('**/api/agents/monitor',route=>route.fulfill({json:{sources:sites,items:[publications[0]],publications:101}}));
  await page.route('**/api/agents/feed/versions?source=SEBI',route=>route.fulfill({json:[{version:7}]}));
  const archived = Array.from({length:21},(_,index)=>({...publications[1],title:`Archived circular ${index+1}`,url:`${publications[1].url}?id=${index+1}`,first_seen:'2026-01-01'}));
  await page.route('**/api/agents/feed/versions/7?source=SEBI',route=>route.fulfill({json:{snapshot:{items:archived}}}));
  await page.goto('/#dashboard');
  const list = region(page);
  await list.getByRole('button',{name:/SEBI circulars/}).click();
  await expect(list.getByRole('link',{name:/Archived circular/})).toHaveCount(20);
  await list.getByRole('button',{name:'Show more publications'}).click();
  await expect(list.getByRole('link',{name:'Archived circular 21'})).toBeVisible();
});

test('distinguishes a failed check, an empty site, and an unavailable monitor', async ({page})=>{
  let response = {json:{sources:[sites[0],{...sites[1],error:'check failed'}],items:[],publications:0}};
  await page.clock.install();
  await page.route('**/api/agents/monitor',route=>route.fulfill(response));
  await page.goto('/#dashboard');
  const list = region(page);
  await list.getByRole('button',{name:/SEBI circulars/}).click();
  await expect(list.getByText(/The last check failed/)).toBeVisible();
  await list.getByRole('button',{name:/RBI notifications/}).click();
  await expect(list.getByText('No publications recorded yet.')).toBeVisible();
  response = {json:{sources:[sites[2]],items:[],publications:0}};
  await page.clock.fastForward(61000);
  await expect(list.getByText('Manual only · Not yet checked')).toBeVisible();
  await expect(list.getByText('1 registered · 0 on automatic monitoring')).toBeVisible();
  response = {status:503}; await page.clock.fastForward(61000);
  await expect(list.getByRole('status')).toContainText('Couldn’t load monitored websites.');
});

test('refresh reveals additional registrations and a running check outside the preview',async({page})=>{
  let sources=sites.slice(0,2);
  await page.route('**/api/agents/monitor',route=>route.fulfill({json:{sources,items:[],publications:0}}));
  await page.goto('/#dashboard');const list=region(page);
  await expect(list.getByText('No scan in progress.')).toBeVisible();
  await expect(list.getByRole('link',{name:/More websites/})).toHaveCount(0);
  sources=[...sources,{...sites[2],scanning:true},{source:'more',name:'Insurance notices',url:'https://irdai.gov.in/notices',automatic:false}];
  await list.getByRole('button',{name:'Refresh sources'}).click();
  await expect(list.getByText('Scanning now: Manual source')).toBeVisible();
  await expect(list.getByRole('listitem')).toHaveCount(2);
  await list.getByRole('link',{name:'More websites (2)'}).click();
  await expect(page).toHaveURL(/#sources\/websites$/);
  await expect(page.getByRole('heading',{name:'Registered websites'})).toBeFocused();
  await expect(page.getByRole('link',{name:'Insurance notices'})).toHaveAttribute('href',sources[3].url);
});

test('dashboard can fetch a site, edit its schedule and open its history',async({page})=>{
  let site={...sites[0]};let release;
  const gate=new Promise(resolve=>{release=resolve;});
  await page.route('**/api/agents/monitor',route=>route.fulfill({json:{sources:[site],items:[],publications:0}}));
  await page.route('**/api/agents/websites/RBI/fetch',async route=>{await gate;await route.fulfill({json:{status:'checked',observed:3,new:1}});});
  await page.route('**/api/agents/websites',route=>{site={...site,...route.request().postDataJSON()};return route.fulfill({json:site});});
  await page.route('**/api/agents/feed/versions?source=RBI',route=>route.fulfill({json:[]}));
  await page.goto('/#dashboard');const list=region(page);
  await list.getByRole('button',{name:'Fetch now'}).click();
  await expect(list.getByText('Scanning now: RBI notifications')).toBeVisible();release();
  await expect(list.getByText(/3 notices observed · 1 new/)).toBeVisible();
  await list.getByRole('button',{name:'Edit settings'}).click();
  await list.getByLabel('Fetch mode').selectOption('manual');await list.getByRole('button',{name:'Save website'}).click();
  await expect(list.getByText(/Manual only · Last checked/)).toBeVisible();
  await list.getByRole('button',{name:'Check history'}).click();
  await expect(list.getByRole('button',{name:'Check history'})).toHaveAttribute('aria-expanded','true');
});
