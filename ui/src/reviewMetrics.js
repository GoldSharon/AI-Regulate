import { sources, sourceTitle } from './model.js';

export const reviewStates = [
  {key:'awaiting_review',name:'Awaiting sign-off',color:'#b46612'},
  {key:'approved',name:'Signed off',color:'#29755b'},
  {key:'rejected',name:'Rejected',color:'#a34956'},
  {key:'other',name:'Other status',color:'#617687'},
];

function regulator(work) {
  if (sources[work.document]?.type === 'Historical RBI circulars') return 'RBI';
  if (sources[work.document]?.type === 'Fictional instruments') return 'Demo instruments';
  const host = work.source_host?.toLowerCase();
  for (const [name,domain] of [['RBI','rbi.org.in'],['SEBI','sebi.gov.in'],['IRDAI','irdai.gov.in']]) {
    if (host === domain || host?.endsWith('.'+domain)) return name;
  }
  return 'Issuer not recorded';
}

const tidy = (value,fallback) => typeof value === 'string' && value.trim() ? value.trim().replace(/\s+/g,' ') : fallback;
const empty = () => ({total:0,awaiting_review:0,approved:0,rejected:0,other:0});

export function reviewBreakdown(cases, dimension) {
  if (!Array.isArray(cases) || cases.some(work=>!Array.isArray(work.findings))) return null;
  const totals=empty(), groups=new Map(), rows=[];
  function group(label) {
    const key=label.toLowerCase();
    if (!groups.has(key)) groups.set(key,{key,label,counts:empty(),cases:new Map()});
    return groups.get(key);
  }
  for (const work of cases) {
    const issuer=regulator(work), unit=tidy(work.reporting_unit,'Unit not recorded');
    const source={id:work.id,title:work.title || sourceTitle(work.document),document:work.document,status:work.status};
    const shared=dimension==='issuer'?group(issuer):dimension==='unit'?group(unit):null;
    shared?.cases.set(work.id,source);
    for (const finding of work.findings) {
      const owner=tidy(finding.owner,'Unassigned'), bucket=shared || group(owner);
      const status=reviewStates.some(state=>state.key===finding.status)?finding.status:'other';
      bucket.cases.set(work.id,source); bucket.counts.total++; bucket.counts[status]++; totals.total++; totals[status]++;
      rows.push({finding,source,owner,issuer,unit,group:bucket.key,status});
    }
  }
  return {totals,rows,groups:[...groups.values()].sort((first,second)=>second.counts.total-first.counts.total || first.label.localeCompare(second.label))};
}
