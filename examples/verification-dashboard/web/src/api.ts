import {
  identityHeader, listMethod, listPath, updateMethod, updatePath,
  type ListResult, type UpdateBody, type UpdateResult,
} from './contract.generated.ts';

export type Identity = 'atlas' | 'beacon';

async function request<Result>(
  identity: Identity,
  url: string,
  options: RequestInit,
): Promise<Result> {
  const headers = new Headers(options.headers);
  headers.set(identityHeader, identity);
  const response = await fetch(url, { ...options, headers });
  if (!response.ok) {
    throw new Error(`Request failed (${response.status})`);
  }
  return response.json() as Promise<Result>;
}

export function listRuns(identity: Identity, signal?: AbortSignal) {
  return request<ListResult>(identity, listPath, { method: listMethod, signal });
}

export function saveStatus(identity: Identity, id: string, body: UpdateBody) {
  return request<UpdateResult>(identity, updatePath.replace('{run_id}', encodeURIComponent(id)), {
    method: updateMethod,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}
