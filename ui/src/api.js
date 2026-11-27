import { parseCases, present } from './model.js';

export class ApiError extends Error {
  constructor(kind, status = 0) {
    super(kind);
    this.kind = kind;
    this.status = status;
  }
}

async function request(path, options = {}, format = 'json') {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      cache: 'no-store',
      redirect: 'error',
      signal: AbortSignal.timeout(12000),
    });
  } catch (error) {
    throw new ApiError(error.name === 'TimeoutError' ? 'timeout' : 'offline');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(body?.code === 'case_service_unreachable' ? 'offline' : 'http', response.status);
  }
  if (format === 'none') return;
  try {
    return await response.json();
  } catch {
    throw new ApiError('format');
  }
}

export async function fetchCases() {
  const payload = await request('/cases');
  try {
    return parseCases(payload);
  } catch {
    throw new ApiError('format');
  }
}

export async function queueDocument(document) {
  const response = await request('/events', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ document }),
  });
  if (!present(response?.id) || !present(response?.status)) throw new ApiError('format');
  return response;
}

export function reviewFinding(id, key, review) {
  return request(
    `/findings/${encodeURIComponent(id)}/review`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Officer-Key': key },
      body: JSON.stringify(review),
    },
    'none',
  );
}

export function readError(error) {
  if (error.kind === 'offline') return 'The case service could not be reached. Check the connection and try again.';
  if (error.kind === 'timeout') return 'The case service did not respond in time. Try refreshing the register.';
  if (error.kind === 'format') return 'The service returned an unreadable case register. No new data was loaded.';
  return `The case service returned an error (HTTP ${error.status}). Try refreshing the register.`;
}

export function writeError(error) {
  if ([401, 403].includes(error.status)) return 'Authorization was denied. Check your officer key and permissions.';
  if ([409, 412].includes(error.status))
    return 'The revision is no longer current. Refresh and inspect the latest finding before submitting again.';
  if ([400, 422].includes(error.status))
    return 'The service declined this request. Check the decision, note and evidence before trying again.';
  if (error.status >= 400 && error.status < 500)
    return `The service declined this request (HTTP ${error.status}). Refresh before retrying.`;
  return 'Delivery could not be confirmed. Refresh and check the register before sending again.';
}
