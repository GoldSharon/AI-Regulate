import { expect, test } from '@playwright/test';

for(const [choice,confirmation,word] of [['accept','Confirm acceptance','Approved'],['decline','Confirm decline','Rejected']]) {
test(`inbox ${choice} uses the current thread without typing a decision`,async({page})=>{
  const request='aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa';
  const capture='DemoMailpitCapture12345';
  const sample={id:'one',number:1,revision:1,status:'awaiting_review',answer:'Check the claim notice.',citations:[{document:'Demo circular',locator:'§1',quote:'Send the notice.'}]};
  const findings=[sample,{...sample,id:'two',number:2,revision:2,changed_since_mail:true}];
  await page.route(`**/api/inbox-requests/${request}`,route=>route.fulfill({json:{case_id:'case',sender:'irdai-approver@example.test',title:'Claims review',mailbox_signoff:true,findings}}));
  await page.route(`**/api/inbox-requests/${request}/findings/one/reply`,route=>{
    expect(route.request().postDataJSON()).toEqual({revision:1,text:word});
    expect(route.request().headers()['x-mailpit-message']).toBe(capture);
    expect(route.request().headers()['x-officer-key']).toBeUndefined();
    return route.fulfill({status:202,json:{id:'receipt',state:'queued'}});
  });
  await page.route('**/api/email-replies/receipt',route=>route.fulfill({json:{state:'applied'}}));
  await page.goto(`/inbox-reply?request=${request}&decision=${choice}#message=${capture}`);
  await expect(page.getByText('Reply from: irdai-approver@example.test')).toBeVisible();
  const select=page.getByLabel('Finding to reply to');
  await expect(select).toHaveValue('');await expect(page.getByRole('button',{name:confirmation})).toHaveCount(0);
  await select.selectOption('two');await expect(page.getByText(/edited after the email/)).toBeVisible();
  await select.selectOption('one');await page.getByText('Cited clauses',{exact:true}).click();
  await expect(page.getByText('Send the notice.',{exact:false})).toBeVisible();
  await expect(page.getByLabel('Reply message')).toHaveCount(0);
  await expect(page.getByLabel('Officer key for email reply')).toHaveCount(0);
  await page.getByRole('button',{name:confirmation,exact:true}).click();await expect(page.getByText(/Email decision recorded/)).toBeVisible();
});
}
