import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { chromium, expect } from '@playwright/test';

const base = new URL(process.env.DEMO_UI_URL || 'http://127.0.0.1:5185');
assert.ok(['127.0.0.1','localhost'].includes(base.hostname), 'Use a local demonstration service.');
const browser = await chromium.launch({executablePath:process.env.CHROME_BIN || undefined});
try {
  const page = await browser.newPage();
  await page.goto(`${base.origin}/#assistant`);
  await page.getByRole('button',{name:'Can we store customer data in Mossquill Desk?'}).click();
  const pending = page.waitForResponse(response => response.url()===`${base.origin}/api/agents/policy`, {timeout:360000});
  await page.getByRole('button',{name:'Send',exact:true}).click();
  const response = await pending;
  assert.equal(response.status(),200);
  const result = await response.json();
  assert.equal(result.status,'grounded');
  const [citation] = result.citations;
  assert.equal(citation.id,'P-24');
  assert.equal(result.answer,citation.quote);
  assert.equal(result.quality.citation_valid,true);
  const sourceLink = page.getByRole('link',{name:/Open original handbook/});
  await expect(sourceLink).toBeVisible();
  const opening = page.waitForEvent('popup');
  await sourceLink.click();
  const original = await opening;
  await expect(original.locator('body')).toContainText(citation.quote);
  const body = await (await page.request.get(original.url())).body();
  assert.equal(createHash('sha256').update(body).digest('hex'),citation.source_sha256);
  assert.equal(body.toString('utf8').split('\n')[citation.line-1], citation.quote);
  for (const metric of ['ragas.faithfulness','deepeval.answer_relevancy']) {
    assert.equal(result.quality.metrics[metric].status,'ok',`Live judge unavailable: ${metric}`);
    assert.ok(Number.isFinite(result.quality.metrics[metric].score));
  }
  await page.getByText('Response metrics',{exact:true}).click();
  await expect(page.getByRole('region',{name:'Answer quality'})).toContainText('Exact citation verified');
  await page.goto(`${base.origin}/#workbench`);
  await expect(page.getByRole('heading',{name:'Policy assistant metrics'})).toBeVisible();
  await expect(page.getByText('Mean advisory score')).toBeVisible();
  const stats = await (await page.request.get(`${base.origin}/api/agents/quality`)).json();
  assert.ok(stats.verified>=1 && stats.scored>=1);
  await page.goto(`${base.origin}/#discovery`);
  const scan = page.waitForResponse(reply=>reply.request().method()==='POST' && new URL(reply.url()).pathname==='/api/agents/discovery',{timeout:180000});
  await page.getByRole('button',{name:'Scan sample database'}).click();
  const discovery = await (await scan).json();
  assert.equal(discovery.status,'complete');
  assert.ok(discovery.fields.some(field=>['personal_identifier','contact','possibly_personal'].includes(field.category)));
  await page.goto(`${base.origin}/#monitor`);
  await expect(page.getByRole('heading',{name:'Feed health'})).toBeVisible();
  const monitor = await (await page.request.get(`${base.origin}/api/agents/monitor`)).json();
  assert.ok(monitor.sources.some(source=>source.last_success));
  console.log(JSON.stringify({source:citation.document,clause:citation.locator,line:citation.line,quality:result.quality,
    dashboard:stats,discovery_fields:discovery.fields.length,feeds:monitor.sources.map(source=>({source:source.source,available:!source.error && !!source.last_success}))},null,2));
} finally { await browser.close(); }
