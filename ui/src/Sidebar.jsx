import { useEffect, useRef, useState } from 'react';
import { Icon } from './Visuals.jsx';

const groups = [
  ['Workspace', [['dashboard', 'grid', 'Dashboard'], ['sources','file','Add Source']]],
  ['Departments', [['dept/RBI', 'bank', 'RBI'], ['dept/SEBI', 'chart', 'SEBI'], ['dept/IRDAI', 'shield', 'IRDAI']]],
  ['AI agents', [['assistant', 'chat', 'Employee Q&A'], ['discovery', 'search', 'Personal-data discovery']]],
];

function Brand({ onClick, light = false }) {
  return (
    <a href="#dashboard" onClick={onClick} aria-label="Clausework Lab dashboard" className="inline-flex min-h-11 items-center gap-2.5 rounded-md">
      <img src="/mark.svg" alt="" width="35" height="35" className={light ? '' : 'rounded-lg ring-1 ring-[#496275]'} />
      <span className="text-xl font-bold tracking-[-.045em]">Clausework<span className={`ml-1 font-normal ${light ? 'text-muted' : 'text-[#bccdd9]'}`}>Lab</span></span>
    </a>
  );
}

function Navigation({ active, onLink, onClose }) {
  return (
    <div className="rail-surface">
      <div className="flex items-center justify-between gap-2 border-b border-white/15 px-5 py-5">
        <Brand onClick={onLink} />
        {onClose && <button type="button" onClick={onClose} aria-label="Close navigation" className="rail-dismiss"><Icon name="close" /></button>}
      </div>
      <nav aria-label="Main navigation" className="flex-1 space-y-8 px-3 py-7">
        {groups.map(([label, links]) => (
          <div key={label}>
            <p className="eyebrow mb-2 px-3 text-[#a5bccb]">{label}</p>
            <ul className="space-y-1">
              {links.map(([key, icon, text]) => (
                <li key={key}>
                  <a href={`#${key}`} onClick={onLink} aria-current={active === key ? 'page' : undefined} className="rail-link">
                    <Icon name={icon} size={17} /><span>{text}</span>
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="mx-4 flex items-center gap-3 border-t border-white/15 px-1 py-5">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg border border-white/20 text-[#d3e4ef]"><Icon name="shield" size={18} /></span>
        <p className="text-sm font-semibold">Compliance workspace</p>
      </div>
    </div>
  );
}

export function Sidebar({ route, focusRoute }) {
  const dialog = useRef(null);
  const [open, setOpen] = useState(false);
  const active = route.startsWith('#case/') ? 'register' : route==='#sources/websites' ? 'sources' : route.slice(1) || 'dashboard';
  useEffect(() => {
    const desktop = window.matchMedia('(min-width: 1024px)');
    const close = () => { if (dialog.current?.open) dialog.current.close(); };
    const resize = () => { if (desktop.matches) close(); };
    desktop.addEventListener('change', resize);
    window.addEventListener('hashchange', close);
    return () => {
      desktop.removeEventListener('change', resize);
      window.removeEventListener('hashchange', close);
    };
  }, []);
  const onLink = (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (dialog.current?.open) dialog.current.close();
    if (event.currentTarget.hash === location.hash) {
      event.preventDefault();
      focusRoute(location.hash);
    }
  };
  return (
    <>
      <aside aria-label="Workspace sidebar" className="sticky top-0 hidden h-dvh min-h-0 lg:block">
        <Navigation {...{ active, onLink }} />
      </aside>
      <header className="flex items-center justify-between gap-3 border-b border-line bg-white px-4 py-2 sm:px-8 lg:hidden">
        <Brand light onClick={onLink} />
        <button type="button" aria-label="Open navigation" aria-controls="workspace-drawer" aria-expanded={open} onClick={() => { dialog.current.showModal(); setOpen(true); }} className="btn-light"><Icon name="menu" size={17} />Menu</button>
      </header>
      <dialog id="workspace-drawer" ref={dialog} aria-label="Workspace navigation" onClose={() => setOpen(false)} onClick={(event) => { if (event.target === dialog.current) dialog.current.close(); }} className="rail-dialog">
        <Navigation {...{ active, onLink }} onClose={() => dialog.current.close()} />
      </dialog>
    </>
  );
}
