import {test, expect} from '@playwright/test';
import {createRequire} from 'node:module';

const require = createRequire(import.meta.url);
const first = 'Can we store customer data in Mossquill Desk?';
const second = 'What about invented examples there?';
const citation = {id:'P-24',document:'Handbook',locator:'§9',quote:'Use only invented examples.',line:15,version:'1.0',title:'Staff handbook',source_url:'/api/agents/sources/test/edition'};
const result = {status:'grounded',answer:citation.quote,citations:[citation],steps:['open_policy','cite_policy'],quality:{status:'ok',score:0,citation_valid:true,metrics:{'ragas.faithfulness':{score:0},'deepeval.answer_relevancy':{score:0.9}}}};

test('chronological chat, scoped context, independent metrics, navigation and reset', async({page})=>{
  const calls=[];let complete;
  await page.route('**/api/cases',route=>route.fulfill({json:[]}));
  await page.route('**/api/agents/policy',async route=>{
    calls.push(route.request().postDataJSON());
    if(calls.length===1) await new Promise(resolve=>{complete=resolve;});
    if(calls.length===3) return route.fulfill({status:503,json:{}});
    return route.fulfill({json:calls.length===1?result:{status:'clarify',citations:[],answer:'Which example?',quality:{status:'not_applicable'}}});
  });
  await page.goto('/#assistant');const composer=page.getByLabel('Message the policy assistant');
  await page.getByRole('button',{name:first}).click();await composer.press('Enter');
  await expect(page.getByRole('article',{name:'Your message'})).toHaveText('You'+first);
  await expect(page.getByText('Checking the approved handbook…')).toBeVisible();await expect.poll(()=>typeof complete).toBe('function');complete();
  const replies=page.getByRole('article',{name:'Assistant reply'});const metrics=replies.first().getByText('Response metrics',{exact:true});
  await expect(metrics).toBeVisible();await expect(page.getByText('Ragas faithfulness',{exact:true})).toBeHidden();await metrics.click();
  await expect(replies.first().getByText('Ragas faithfulness')).toBeVisible();await expect(replies.first().getByText('90%')).toBeVisible();await expect(replies.first().getByText('0%',{exact:true}).first()).toBeVisible();
  await composer.fill(second);await composer.press('Shift+Enter');await expect(composer).toHaveValue(second+'\n');await composer.press('Enter');
  await expect(replies).toHaveCount(2);await expect(replies.last().getByText('Which example?')).toBeVisible();expect(calls[1]).toEqual({question:second,context:[{question:first,citation_ids:['P-24']}]});
  await replies.last().getByText('Response metrics').click();await expect(replies.last().getByText('No grounded answer to score.')).toBeVisible();await expect(replies.first().locator('details[open]')).toHaveCount(1);
  const checkAlignment=async()=>{
    const user=await page.getByRole('article',{name:'Your message'}).first().boundingBox();
    const assistant=await replies.first().boundingBox();
    expect(user.x).toBeGreaterThan(assistant.x);
    expect(user.x+user.width).toBeGreaterThan(assistant.x+assistant.width);
  };
  await checkAlignment();
  await page.getByRole('navigation').getByRole('link',{name:'Add Source'}).click();await page.goBack();await expect(replies).toHaveCount(2);
  await page.setViewportSize({width:320,height:790});await checkAlignment();expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')});const violations=await page.evaluate(async()=>(await window.axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21aa']})).violations.map(issue=>issue.id));expect(violations).toEqual([]);
  await composer.fill('Another question?');await composer.press('Enter');await expect(replies.last().getByRole('alert')).toBeVisible();await replies.last().getByRole('button',{name:'Edit and retry'}).click();await expect(composer).toHaveValue('Another question?');
  await page.getByRole('button',{name:'New chat'}).click();await expect(replies).toHaveCount(0);await expect(composer).toHaveValue('');await composer.fill('Fresh question?');await composer.press('Enter');await expect.poll(()=>calls.length).toBe(4);expect(calls[3].context).toEqual([]);
});
