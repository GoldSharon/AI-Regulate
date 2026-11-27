(() => {
  const loader = document.currentScript;
  const app = document.createElement('script');
  app.src = '/dist/app.js' + new URL(loader.src).search;
  app.nonce = loader.nonce;
  document.body.append(app);
  if (window.top !== window.self) return;
  const officerOrigin = loader.dataset.officerOrigin;
  const actions = document.createElement('div');
  actions.className = 'd-flex align-items-center flex-wrap gap-2 my-2 border-top pt-2 d-print-none';
  actions.setAttribute('role','group');
  actions.setAttribute('aria-label','Finding decision');
  const label = document.createElement('strong');
  label.className = 'small me-1'; label.textContent = 'Finding decision'; actions.append(label);
  for (const [choice,style] of [['Accept','btn-success'],['Decline','btn-outline-danger']]) {
    const button = document.createElement('button');
    button.type='button'; button.className=`btn ${style}`; button.textContent=choice;
    button.setAttribute('aria-haspopup','dialog');
    button.addEventListener('click',()=>openDialog(choice,button)); actions.append(button);
  }
  let currentPath, requestId, dialog;
  function closeDialog() {
    dialog?.close();
  }
  function openDialog(choice,button) {
    if (!requestId || dialog || currentPath !== location.pathname) return;
    dialog = document.createElement('dialog');
    const caption=`${choice} a finding`;
    dialog.setAttribute('aria-label', caption);
    dialog.style.cssText = 'width:min(42rem,96vw);max-width:96vw;padding:0;border:1px solid #b5c5d3;border-radius:.65rem;box-shadow:0 1rem 4rem #1234;';
    const bar = document.createElement('div');
    bar.className = 'd-flex align-items-center justify-content-between border-bottom px-3 py-2';
    const title = document.createElement('strong');
    title.textContent = caption;
    const closer = document.createElement('button');
    closer.type = 'button'; closer.className = 'btn btn-sm btn-outline-secondary'; closer.textContent = 'Close';
    closer.addEventListener('click',closeDialog); bar.append(title,closer);
    const frame = document.createElement('iframe');
    frame.src = `${officerOrigin}/inbox-reply?${new URLSearchParams({request:requestId,decision:choice.toLowerCase()})}#${new URLSearchParams({message:currentPath.split('/')[2]})}`;
    frame.title = 'Clausework officer reply';
    frame.style.cssText = 'display:block;width:100%;height:min(40rem,78dvh);border:0';
    dialog.append(bar,frame); document.body.append(dialog);
    dialog.addEventListener('close', () => { dialog.remove(); dialog=null; button.focus(); }, {once:true});
    dialog.showModal();
  }
  function mount() {
    const headers = document.querySelector('#message-view table.messageHeaders');
    if (requestId && headers && actions.previousElementSibling!==headers) headers.after(actions);
  }
  async function sync() {
    const path=location.pathname;
    if (path===currentPath) { mount(); return; }
    currentPath=path; requestId=null; actions.remove(); closeDialog();
    const message = /^\/view\/([A-Za-z0-9]+)\/?$/.exec(path);
    if (!message) return;
    try {
      const response=await fetch(`/api/v1/message/${message[1]}/headers`,{cache:'no-store'});
      if (!response.ok) return;
      const headers=await response.json();
      const parent=/^<([\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12})@example\.test>$/.exec(headers['Message-Id']?.[0]);
      if (path!==location.pathname || !parent || headers.From?.[0]!=='clausework-intake@example.test' || headers.To?.length!==1 || !/^(rbi|sebi|irdai)-approver@example\.test$/.test(headers.To[0])) return;
      requestId=parent[1]; mount();
    } catch { return; }
  }
  new MutationObserver(sync).observe(document.getElementById('app'),{childList:true,subtree:true});
  window.addEventListener('popstate',sync); sync();
})();
