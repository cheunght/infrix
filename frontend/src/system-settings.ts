import { reactive } from "vue";
import { currentLocale } from "./i18n";
import type { AssetStatus, CurrencyCode, DateFormat, SystemLocale, SystemSettings, SystemSettingsSnapshot } from "./types";

function detectedTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

/** Small shared snapshot for defaults consumed by more than one composable. */
export const systemSettingsState = reactive({
  defaultPageSize: 50,
  defaultAssetStatus: "in_stock" as AssetStatus,
  defaultLocale: "zh-CN" as SystemLocale,
  timezone: detectedTimeZone(),
  dateFormat: "YYYY-MM-DD" as DateFormat,
  currency: "CNY" as CurrencyCode,
  assetNoAutoEnabled: false,
  assetNoPrefix: "AST",
  assetNoPattern: "{PREFIX}-{YYYY}-{SEQ}",
  assetNoSeqDigits: 4,
  assetNoNextSeq: 1,
  assetNoResetPolicy: "never" as "never" | "yearly" | "monthly",
  defaultDepreciationYears: 5,
  defaultResidualRate: 5,
  defaultRackTotalU: 45,
  passwordMinLength: 8,
  loaded: false,
});

export const currencySymbols: Record<CurrencyCode, string> = {
  CNY: "¥",
  USD: "$",
  EUR: "€",
  GBP: "£",
  JPY: "¥",
  HKD: "HK$",
};

function safeTimeZone(value: string): string {
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: value }).format();
    return value;
  } catch {
    return detectedTimeZone();
  }
}

function dateParts(value: string | number | Date, includeTime: boolean) {
  const dateOnly = typeof value === "string" && /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (dateOnly && !includeTime) {
    // Date-only API values are calendar dates, not UTC instants.  Reading
    // them through `new Date()` would roll the displayed day for valid
    // positive-offset zones such as Pacific/Kiritimati.
    return { year: dateOnly[1], month: dateOnly[2], day: dateOnly[3] };
  }
  const source = value instanceof Date
    ? value
    : dateOnly
      ? new Date(`${value}T12:00:00Z`)
      : new Date(value);
  if (Number.isNaN(source.getTime())) return null;
  const parts = new Intl.DateTimeFormat(currentLocale.value, {
    timeZone: safeTimeZone(systemSettingsState.timezone),
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    ...(includeTime
      ? { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, hourCycle: "h23" }
      : {}),
  }).formatToParts(source);
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]));
  return values;
}

export function systemDateKey(value: string | number | Date = new Date()): string {
  const parts = dateParts(value, false);
  if (!parts?.year || !parts.month || !parts.day) return "";
  return `${parts.year}-${parts.month}-${parts.day}`;
}

export function formatSystemDate(value: string | number | Date | null | undefined): string {
  if (value === null || value === undefined || String(value).trim() === "") return "";
  const parts = dateParts(value, false);
  if (!parts) return String(value);
  if (systemSettingsState.dateFormat === "DD/MM/YYYY") {
    return `${parts.day}/${parts.month}/${parts.year}`;
  }
  if (systemSettingsState.dateFormat === "MM/DD/YYYY") {
    return `${parts.month}/${parts.day}/${parts.year}`;
  }
  return `${parts.year}-${parts.month}-${parts.day}`;
}

export function formatSystemDateTime(
  value: string | number | Date | null | undefined,
  includeSeconds = false,
): string {
  if (value === null || value === undefined || String(value).trim() === "") return "";
  const parts = dateParts(value, true);
  if (!parts) return String(value);
  return `${formatSystemDate(value)} ${parts.hour}:${parts.minute}${includeSeconds ? `:${parts.second}` : ""}`;
}

export function systemDateTimeInputValue(
  value: string | number | Date = new Date(),
  includeSeconds = false,
): string {
  const parts = dateParts(value, true);
  if (!parts?.year || !parts.month || !parts.day || !parts.hour || !parts.minute) return "";
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}${includeSeconds ? `:${parts.second}` : ""}`;
}

export function systemDatePickerFormat(
  includeTime = false,
  includeSeconds = false,
): string {
  const dateFormat = systemSettingsState.dateFormat;
  if (!includeTime) return dateFormat;
  return `${dateFormat} HH:mm${includeSeconds ? ":ss" : ""}`;
}

export function currencySymbol(value: CurrencyCode = systemSettingsState.currency): string {
  return currencySymbols[value] || currencySymbols.CNY;
}

export function applySystemSettings(settings: SystemSettingsSnapshot | SystemSettings): void {
  const grouped = "general" in settings;
  const general = grouped ? settings.general : settings;
  const security = grouped ? settings.security : settings;
  const runtime = grouped ? settings.runtime : settings;
  if (Number.isFinite(general.default_page_size)) {
    systemSettingsState.defaultPageSize = general.default_page_size;
  }
  if (typeof general.default_asset_status === "string") {
    systemSettingsState.defaultAssetStatus = general.default_asset_status;
  }
  if (general.default_locale === "zh-CN" || general.default_locale === "en-US") {
    systemSettingsState.defaultLocale = general.default_locale;
  }
  if (typeof runtime.timezone === "string" && runtime.timezone.trim()) {
    systemSettingsState.timezone = safeTimeZone(runtime.timezone.trim());
  }
  if (["YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY"].includes(general.date_format)) {
    systemSettingsState.dateFormat = general.date_format;
  }
  if (general.currency in currencySymbols) {
    systemSettingsState.currency = general.currency;
  }
  if (typeof general.asset_no_auto_enabled === "boolean") {
    systemSettingsState.assetNoAutoEnabled = general.asset_no_auto_enabled;
  }
  if (typeof general.asset_no_prefix === "string") {
    systemSettingsState.assetNoPrefix = general.asset_no_prefix;
  }
  if (typeof general.asset_no_pattern === "string" && general.asset_no_pattern.trim()) {
    systemSettingsState.assetNoPattern = general.asset_no_pattern;
  }
  if (Number.isFinite(general.asset_no_seq_digits)) {
    systemSettingsState.assetNoSeqDigits = general.asset_no_seq_digits;
  }
  if (Number.isFinite(general.asset_no_next_seq)) {
    systemSettingsState.assetNoNextSeq = general.asset_no_next_seq;
  }
  if (general.asset_no_reset_policy === "never" || general.asset_no_reset_policy === "yearly" || general.asset_no_reset_policy === "monthly") {
    systemSettingsState.assetNoResetPolicy = general.asset_no_reset_policy;
  }
  if (Number.isFinite(general.default_depreciation_years) && general.default_depreciation_years >= 1) {
    systemSettingsState.defaultDepreciationYears = general.default_depreciation_years;
  }
  if (Number.isFinite(general.default_residual_rate) && general.default_residual_rate >= 0) {
    systemSettingsState.defaultResidualRate = general.default_residual_rate;
  }
  if (Number.isFinite(general.default_rack_total_u) && general.default_rack_total_u >= 1) {
    systemSettingsState.defaultRackTotalU = general.default_rack_total_u;
  }
  if (Number.isFinite(security.password_min_length)) {
    systemSettingsState.passwordMinLength = Math.max(8, security.password_min_length);
  }
  systemSettingsState.loaded = true;
}
