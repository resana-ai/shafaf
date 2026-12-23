/** Browser-side calls go through the BFF (`/api/bff/*`), which adds the httpOnly session token; nothing else may reach the API. */

export interface ApiProblem {
  code?: string;
  title?: string;
  detail?: string | null;
  status?: number;
  trace_id?: string;
  errors?: { loc?: (string | number)[]; msg?: string }[];
  [key: string]: unknown;
}

export interface ApiResult<T> {
  ok: boolean;
  status: number;
  data: T | null;
  problem: ApiProblem | null;
}

export async function bff<T = unknown>(
  path: string,
  init: {
    method?: string;
    body?: unknown;
    form?: FormData;
    idempotencyKey?: string;
    headers?: Record<string, string>;
  } = {},
): Promise<ApiResult<T>> {
  const headers: Record<string, string> = { "Accept-Language": document.documentElement.lang || "fa", ...init.headers };
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (init.idempotencyKey) headers["Idempotency-Key"] = init.idempotencyKey;
  try {
    const response = await fetch(`/api/bff/${path.replace(/^\/+/, "")}`, {
      method: init.method ?? (init.body !== undefined || init.form ? "POST" : "GET"),
      headers,
      body: init.form ?? (init.body === undefined ? undefined : JSON.stringify(init.body)),
      credentials: "same-origin",
    });
    const kind = response.headers.get("content-type") ?? "";
    const json = response.status === 204 || !kind.includes("json") ? null : await response.json().catch(() => null);
    return {
      ok: response.ok,
      status: response.status,
      data: response.ok ? (json as T) : null,
      problem: response.ok ? null : (json as ApiProblem | null),
    };
  } catch {
    return { ok: false, status: 0, data: null, problem: { code: "network", title: "network" } };
  }
}

/** Field name -> message for a 422 validation problem. */
export function fieldErrors(problem: ApiProblem | null): Record<string, string> {
  const out: Record<string, string> = {};
  for (const error of problem?.errors ?? []) {
    const key = [...(error.loc ?? [])].reverse().find((part) => typeof part === "string" && part !== "body");
    if (typeof key === "string" && error.msg && !(key in out)) out[key] = error.msg;
  }
  return out;
}

export function newKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : String(Math.random()).slice(2);
}
