import { i18n } from "./i18n";
import { prepareIdempotency } from "./idempotency";

export const apiBase = import.meta.env.VITE_API_BASE || "/api/v1";

export type PageResult<T> = {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
};

export function pageItems<T>(payload: PageResult<T> | T[] | null | undefined): T[] {
  if (!payload) return [];
  return Array.isArray(payload) ? payload : payload.results;
}

export function pageTotal<T>(payload: PageResult<T> | T[] | null | undefined): number {
  if (!payload) return 0;
  return Array.isArray(payload) ? payload.length : payload.count;
}

const FIELD_LABEL_KEYS: Record<string, string> = {
  asset_no: "asset.code",
  name: "common.name",
  manufacturer: "asset.manufacturer",
  device_type: "common.deviceType",
  serial_number: "asset.serialNumber",
  configuration: "common.details",
  room: "common.room",
  rack: "rack.rackCode",
  occurred_at: "repair.occurredAt",
  reported_at: "repair.reportedAt",
  started_at: "overlay.repairStartedAt",
  finished_at: "overlay.repairFinishedAt",
  source: "repair.partUsageSource",
  spare_part_id: "repair.partUsagePart",
  spare_stock_id: "repair.partUsageStock",
  vendor_name: "repair.partUsageVendor",
  quantity: "repair.partUsageQuantity",
  used_count: "license.usedCount",
  authorized_count: "license.authorizedCount",
  data_center: "common.dataCenter",
  server_room: "common.room",
  start_at: "inventory.startTime",
  end_at: "inventory.endTime",
  actual_rack: "inventory.actualRack",
  actual_start_u: "inventory.actualStartU",
  actual_end_u: "inventory.actualEndU",
  status: "common.status",
  notes: "common.notes",
};

const tr = (key: string): string => String(i18n.global.t(key));

function parseErrorDetails(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

function errorCode(details: unknown): string | undefined {
  if (details && typeof details === "object" && "code" in details && typeof details.code === "string") {
    return details.code;
  }
  return undefined;
}

function authenticationExpired(status: number, details: unknown): boolean {
  return status === 401 || (status === 403 && ["not_authenticated", "authentication_failed"].includes(errorCode(details) || ""));
}

export function flattenError(value: unknown): string {
  if (Array.isArray(value))
    return value.map(flattenError).filter(Boolean).join("；");
  if (value && typeof value === "object")
    return Object.entries(value)
      .map(([key, item]) => `${FIELD_LABEL_KEYS[key] ? tr(FIELD_LABEL_KEYS[key]) : key}：${flattenError(item)}`)
      .join("；");
  return String(value ?? "");
}

export class ApiError extends Error {
  status: number;
  details: unknown;
  retryAfterMs = 0;

  constructor(status: number, message: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.details = details;
  }
}

export function isAbortError(error: unknown): boolean {
  return Boolean(
    error &&
      typeof error === "object" &&
      "name" in error &&
      (error as { name?: unknown }).name === "AbortError",
  );
}

export type DownloadOptions = RequestInit & {
  filename?: string;
  onUnauthorized?: () => void;
};

/** Remove list-only controls before an export request is sent. */
export function buildExportQuery(params: URLSearchParams): string {
  const exportParams = new URLSearchParams(params);
  exportParams.delete("page");
  exportParams.delete("page_size");
  exportParams.delete("compact");
  exportParams.delete("custom_columns");
  return exportParams.toString();
}

/** Download an authenticated file without navigating away from the SPA. */
export async function downloadFile(path: string, options: DownloadOptions = {}): Promise<void> {
  const { filename, onUnauthorized, ...requestOptions } = options;
  const response = await fetch(`${apiBase}${path}`, {
    ...requestOptions,
    credentials: "include",
  });
  if (!response.ok) {
    const text = await response.text();
    const details = parseErrorDetails(text);
    let message = statusMessage(response.status);
    if (authenticationExpired(response.status, details)) {
      onUnauthorized?.();
      message = tr("api.sessionExpired");
    } else if (response.status === 503 && errorCode(details) === "maintenance_in_progress") {
      message = tr("api.maintenanceInProgress");
    }
    const failure = new ApiError(response.status, message, details);
    const retryAfter = response.headers.get("Retry-After");
    failure.retryAfterMs = retryAfter ? (/^\d+$/.test(retryAfter) ? Number(retryAfter) * 1000 : Math.max(0, Date.parse(retryAfter) - Date.now())) : 0;
    throw failure;
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") || "";
  const encodedName = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  const plainName = disposition.match(/filename(?!\*)="?([^";]+)"?/i)?.[1];
  let serverFilename = plainName;
  if (encodedName) {
    try {
      serverFilename = decodeURIComponent(encodedName);
    } catch {
      // Fall back to the ASCII filename when a malformed header is returned.
    }
  }
  const resolvedName = serverFilename || filename || "download";
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = resolvedName;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function createRequestCoordinator() {
  const controllers = new Map<string, AbortController>();
  return {
    next(key: string) {
      controllers.get(key)?.abort();
      const controller = new AbortController();
      controllers.set(key, controller);
      return controller;
    },
    cancel(key: string) {
      controllers.get(key)?.abort();
      controllers.delete(key);
    },
    cancelAll() {
      controllers.forEach((controller) => controller.abort());
      controllers.clear();
    },
  };
}

function statusMessage(status: number): string {
  if (status === 400) return tr("api.invalidRequest");
  if (status === 401) return tr("api.sessionExpired");
  if (status === 403) return tr("api.forbidden");
  if (status === 404) return tr("api.resourceNotFound");
  if (status >= 500) return String(i18n.global.t("api.serverError", { status }));
  return String(i18n.global.t("api.requestFailed", { status }));
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit,
  getCsrfToken: () => string,
  refreshCsrf: () => Promise<void>,
  onUnauthorized: () => void,
  retryCsrf = true,
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (typeof options.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const csrfToken = getCsrfToken();
  if (options.method && options.method !== "GET" && csrfToken)
    headers.set("X-CSRFToken", csrfToken);
  const completeMutation = await prepareIdempotency(path, options, headers);
  const response = await fetch(`${apiBase}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  if (!response.ok) {
    const text = await response.text();
    const details = parseErrorDetails(text);
    const code = errorCode(details);
    if (response.status === 403 && retryCsrf &&
      (code === "csrf_failed" || (!code && text.includes("CSRF")))) {
      await refreshCsrf();
      return apiRequest(
        path,
        options,
        getCsrfToken,
        refreshCsrf,
        onUnauthorized,
        false,
      );
    }
    let message = statusMessage(response.status);
    if (authenticationExpired(response.status, details)) {
      onUnauthorized();
      message = tr("api.sessionExpired");
    } else if (response.status === 503 && code === "maintenance_in_progress") {
      message = tr("api.maintenanceInProgress");
    } else if (code === "resource_revision_conflict") {
      message = tr("api.resourceRevisionConflict");
    } else if (code === "resource_revision_required") {
      message = tr("api.resourceRevisionRequired");
    } else if (details && typeof details === "object") {
      message = flattenError("detail" in details ? details.detail : details) || message;
    }
    if (response.status >= 400 && response.status < 500) completeMutation();
    const failure = new ApiError(response.status, message, details);
    const retryAfter = response.headers.get("Retry-After");
    failure.retryAfterMs = retryAfter ? (/^\d+$/.test(retryAfter) ? Number(retryAfter) * 1000 : Math.max(0, Date.parse(retryAfter) - Date.now())) : 0;
    throw failure;
  }
  if (response.status === 204) {
    completeMutation();
    return undefined as T;
  }
  const result = await response.json() as T;
  completeMutation();
  return result;
}
