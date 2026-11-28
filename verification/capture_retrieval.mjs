import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {chromium} from '../ui/node_modules/playwright/index.mjs';

const directory = new URL('../docs/judge/', import.meta.url);
const receipt = JSON.parse(await readFile(new URL('retrieval-receipts.json', directory))).runs[0];
const base = new URL(process.env.LANGWATCH_ENDPOINT);
assert.ok(base.protocol === 'https:' || ['localhost', '127.0.0.1'].includes(base.hostname));
assert.ok(!base.username && !base.password);
const tracePath = `/api/v1/traces/${receipt.trace_id}?format=digest`;
const result = await fetch(new URL(tracePath, base), {redirect: 'error', headers: {'X-Auth-Token': process.env.LANGWATCH_API_KEY}});
assert.equal(result.status, 200);
const digest = await result.json();
assert.equal(digest.trace_id, receipt.trace_id);
const lines = digest.formatted_trace.split('\n');
const context = lines.find(line => line.trimStart().startsWith('rag.contexts: '));
assert.deepEqual(JSON.parse(context.split('rag.contexts: ')[1]), receipt.chunks.map(chunk => ({document_id:chunk.document, chunk_id:chunk.id, content:chunk.text})));
const selected = [lines.find(line => line.includes('benchmark.retrieval.access (')), lines.find(line => line.trim() === `input: ${receipt.question}`), context];
for (const [metric, score] of Object.entries(receipt.metrics)) {
  const measurement = lines.find(line => line.trimStart().startsWith(`app.eval.${metric}.score: `));
  assert.equal(Number(measurement.split(': ').at(-1)), score);
  selected.push(measurement);
}
assert.ok(selected.every(Boolean));
const browser = await chromium.launch({executablePath: process.env.CHROME_BIN || undefined});
try {
  const page = await browser.newPage({viewport:{width:1280, height:960}, deviceScaleFactor:1.25});
  const screenshot = (element, name) => element.screenshot({path:fileURLToPath(new URL(`screens/${name}.png`, directory))});
  await page.goto('http://127.0.0.1:18879/observability.html');
  await page.getByText(receipt.trace_id, {exact:true}).waitFor();
  await screenshot(page.locator('#cw-architecture-map'), 'architecture');
  await screenshot(page.locator('#query-access'), 'retrieval');
  await page.setContent('<meta charset="utf-8"><style>*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui;color:#142b3d}article{padding:32px;background:#f3f6f8}h1{margin:0;font-size:28px}p{color:#415b6b}pre{padding:18px;border:1px solid #bfd0d7;background:white;border-radius:6px;font:16px/1.6 monospace;white-space:pre-wrap;overflow-wrap:anywhere}code{color:#215655}</style><article><h1>LangWatch trace digest</h1><p>Verbatim lines from the project API’s formatted_trace, with long lines wrapped. Other attributes omitted.</p><code></code><pre></pre></article>');
  await page.locator('code').evaluate((node, text) => {node.textContent = text;}, `GET ${tracePath}`);
  await page.locator('pre').evaluate((node, text) => {node.textContent = text;}, selected.join('\n\n'));
  await screenshot(page.locator('article'), 'langwatch-digest');
} finally {
  await browser.close();
}
