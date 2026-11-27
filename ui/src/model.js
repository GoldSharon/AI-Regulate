export const sources = {
  'RBI-DEMO-1': { title: 'Contactless card authentication', edition: 'RBI / 2020', type: 'Historical RBI circulars' },
  'RBI-DEMO-2': { title: 'Digital payment disputes', edition: 'RBI / 2020', type: 'Historical RBI circulars' },
  'RBI-DEMO-3': { title: 'Return of property documents', edition: 'RBI / 2023 · Withdrawn', type: 'Historical RBI circulars', withdrawn: true },
  'DEMO-VA-01': { title: 'Supplier access and bulletin notices', edition: 'Fixture / Baseline', type: 'Fictional instruments' },
  'DEMO-VA-02': { title: 'Supplier access after termination', edition: 'Fixture / Amendment', type: 'Fictional instruments' },
  'DEMO-VA-03': { title: 'Monthly bulletin withdrawal', edition: 'Fixture / Withdrawal', type: 'Fictional instruments' },
};
export const documents = Object.keys(sources);
export const sourceTitle = (id) => sources[id]?.title ?? id;
export const attestation = 'Evidence checked:';
export const maxSnapshotAge = 5 * 60 * 1000;
export const present = (value) => typeof value === 'string' && value.trim().length > 0;
export const record = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
export const list = (value) => (Array.isArray(value) ? value.filter(record) : []);
export const readable = (value) => (present(value) ? value.replaceAll('_', ' ') : 'Not reported');
export const valueOr = (value, fallback = 'Not reported') => (present(value) ? value : fallback);
export const validRevision = (value) => Number.isSafeInteger(value) && value >= 0;

export function reviewOverview(cases) {
  let pending = 0;
  let signed = 0;
  let complete = Array.isArray(cases);
  let next = null;
  for (const item of cases ?? []) {
    if (!Array.isArray(item.findings)) complete = false;
    for (const finding of Array.isArray(item.findings) ? item.findings : []) {
      if (!present(finding?.status)) complete = false;
      if (finding?.status === 'awaiting_review') {
        pending++;
        if (!next && present(finding.id)) next = { caseId: item.id, findingId: finding.id };
      } else if (['approved', 'rejected'].includes(finding?.status)) signed++;
    }
  }
  return { cases: cases?.length ?? null, pending: complete ? pending : null, signed: complete ? signed : null, next };
}

export function parseCases(payload) {
  if (
    !Array.isArray(payload) ||
    payload.some((item) => !record(item) || !present(item.id) || !present(item.document) || !present(item.status)) ||
    new Set(payload.map((item) => item.id)).size !== payload.length
  ) {
    throw new Error('Invalid case register response.');
  }
  return payload;
}

export function scoreText(score) {
  return Number.isFinite(score) && score >= 0 && score <= 1 ? `${Math.round(score * 10000) / 100}%` : 'Unknown';
}

export function wasEdited(finding) {
  if (typeof finding.requires_attestation === 'boolean') return finding.requires_attestation;
  return (
    finding.verification?.judge === 'invalidated_by_edit' ||
    /edit|amend/i.test(finding.status || '') ||
    list(finding.history).some((item) => item.decision === 'edit')
  );
}

export function evidenceLabel(finding) {
  const citations = list(finding.citations);
  if (!Array.isArray(finding.citations)) return 'Evidence not reported';
  if (!finding.citations.length) return 'No citations supplied';
  if (
    citations.length !== finding.citations.length ||
    citations.some((item) => ![item.id, item.document, item.locator, item.quote].every(present))
  )
    return 'Partial citation details';
  if (finding.verification?.citations_valid === false) return 'Citation check failed';
  if (finding.verification?.citations_valid !== true) return 'Citation check not reported';
  return 'Citation check passed';
}

export function validateReview(finding, decision, note, answer, action, key, severity = finding.severity) {
  if (!validRevision(finding.revision) || !present(finding.id))
    return 'This finding is missing its ID or revision. Refresh before reviewing.';
  if (!present(key)) return 'Enter your officer key to submit this decision.';
  if (decision === 'approve' && evidenceLabel(finding) !== 'Citation check passed')
    return 'Approval needs complete citations and a successful citation check. Obtain verified evidence first.';
  if (
    decision === 'approve' &&
    wasEdited(finding) &&
    !(note.startsWith(attestation) && present(note.slice(attestation.length)))
  )
    return 'Begin the approval note with “Evidence checked:” and describe what you verified.';
  if (!present(note)) return 'Add a review note explaining your decision.';
  if (decision === 'edit' && !present(answer)) return 'Provide a revised answer before saving an edit.';
  if (decision === 'edit' && present(finding.action) && !present(action))
    return 'Do not clear an existing action. Describe the revised action instead.';
  if (decision === 'edit' && answer === finding.answer && action === finding.action && severity === finding.severity)
    return 'Change the answer, action or severity before saving an edit.';
  return '';
}

export function reviewPayload(decision, revision, note, answer, action, severity) {
  return { decision, revision, note, ...(present(answer) ? { answer } : {}), ...(present(action) ? { action } : {}), ...(decision==='edit' && severity ? {severity} : {}) };
}
