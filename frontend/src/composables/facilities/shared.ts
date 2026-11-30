import { watch, type Ref } from "vue";
import { isAbortError } from "../../api";
import {
  clearFieldError,
  fieldErrorsToText,
  normalizeApiError,
  type ActionMessageType,
} from "../../error-handling";
import type { AssetDetail, Page } from "../../types";
import type { RackSection } from "../../router";
import type { CapabilityFn, RequestFn } from "../../page-context";
import { i18n } from "../../i18n";

export const tr = (key: string, params?: Record<string, unknown>): string =>
  String(params ? i18n.global.t(key, params) : i18n.global.t(key));

export interface FacilitiesApi {
  request: RequestFn;
  beginLoad: () => number;
  isCurrentLoad: (version: number) => boolean;
  download: (path: string, filename?: string) => Promise<void>;
}

export interface FacilitiesDeps extends FacilitiesApi {
  can: CapabilityFn;
  page: Ref<Page>;
  rackSection: Ref<RackSection>;
  showAssetDetail: Ref<boolean>;
  detailAsset: Ref<AssetDetail | null>;
  viewportHeight: Ref<number>;
  actionMessage: Ref<string>;
  actionMessageType: Ref<ActionMessageType | null>;
  closeAssetDetail: () => void;
  openRackAssetDetail: (assetId: number, rackId: number) => void | Promise<void>;
  reload: () => void | Promise<void>;
  confirmAction: (message: string) => Promise<boolean>;
  clearRouteQuery?: (keys: string[]) => boolean;
  updateRouteQuery?: (updates: Record<string, string | undefined>) => boolean;
}

export function createFacilityHelpers(deps: Pick<FacilitiesDeps, "request" | "isCurrentLoad" | "actionMessage" | "actionMessageType">) {
  function setActionMessage(message: string, type: ActionMessageType = "success") {
    deps.actionMessageType.value = type;
    deps.actionMessage.value = message;
  }

  function errorMessage(error: unknown, fallback: string) {
    const normalized = normalizeApiError(error);
    return normalized.kind === "unknown" ? fallback : normalized.message;
  }

  function setActionError(error: unknown, fallback: string): string {
    const message = errorMessage(error, fallback);
    setActionMessage(message, "error");
    return message;
  }

  function requestErrorMessage(error: unknown, fallback: string) {
    if (isAbortError(error)) return "";
    return errorMessage(error, fallback);
  }

  function watchFormFieldErrors<T extends object>(
    form: Ref<T>,
    errors: Ref<Record<string, string>>,
    fields: readonly string[],
  ) {
    for (const field of fields) {
      watch(
        () => (form.value as Record<string, unknown>)[field],
        () => {
          if (errors.value[field]) errors.value = clearFieldError(errors.value, field);
        },
      );
    }
  }

  function extractFormErrors(error: unknown, fields: readonly string[]) {
    return fieldErrorsToText(normalizeApiError(error).fieldErrors, fields);
  }

  type PagedPayload<T> = {
    results?: T[];
    count?: number;
    next?: string | null;
  } | T[];

  async function loadAllPages<T>(basePath: string, version: number): Promise<T[]> {
    const rows: T[] = [];
    let pageNumber = 1;
    while (deps.isCurrentLoad(version)) {
      const separator = basePath.includes("?") ? "&" : "?";
      const result = await deps.request<PagedPayload<T>>(
        `${basePath}${separator}page=${pageNumber}`,
      );
      if (!deps.isCurrentLoad(version)) return rows;
      if (Array.isArray(result)) {
        rows.push(...result);
        return rows;
      }
      const pageRows = result.results || [];
      rows.push(...pageRows);
      const total = typeof result.count === "number" ? result.count : null;
      const hasMore = result.next !== undefined
        ? Boolean(result.next)
        : total !== null && rows.length < total;
      if (!pageRows.length || !hasMore) return rows;
      pageNumber += 1;
    }
    return rows;
  }

  return {
    setActionMessage,
    errorMessage,
    setActionError,
    requestErrorMessage,
    watchFormFieldErrors,
    extractFormErrors,
    loadAllPages,
  };
}

export type FacilityHelpers = ReturnType<typeof createFacilityHelpers>;
