<script setup lang="ts">
import { computed, onMounted, ref, toRefs, useId, watch } from "vue";
import { CopyDocument, Download, Link, Paperclip, Position } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import {
  formatSystemDate,
  formatSystemDateTime,
  systemDateKey,
} from "../system-settings";
import type {
  AssetAttachmentContext,
  AssetAuditHistoryContext,
  AssetInventoryHistoryContext,
  AssetResponsibilityContext,
  AssetResponsibilityHistoryContext,
} from "../page-context";
import type { AssetDetail, AssetNetwork, AssetServiceContractSummary, InventoryItem, ServiceContractAttachment } from "../types";
import { statusLabel, statusTone } from "../status";
import {
  businessOptionLabel,
  businessOptionTone,
  INVENTORY_ITEM_STATUS_OPTIONS,
  INVENTORY_RESOLUTION_STATUS_OPTIONS,
} from "../business-enums";
import {
  depreciationMethodLabel,
  depreciationStatusLabel,
  formatDepreciationProgress,
  formatMoneyDecimalString,
  formatResidualRate,
} from "../depreciation";
import StatusTag, { type StatusTagType } from "./StatusTag.vue";
import AssetInventoryHistory from "./AssetInventoryHistory.vue";
import AssetAuditHistory from "./AssetAuditHistory.vue";
import AssetResponsibilityActions from "./AssetResponsibilityActions.vue";
import AssetResponsibilityHistory from "./AssetResponsibilityHistory.vue";
import DynamicFieldDisplay from "./fields/DynamicFieldDisplay.vue";
import DetailSection from "./DetailSection.vue";
import DescriptionList from "./DescriptionList.vue";
import AttachmentSection from "./AttachmentSection.vue";
import PageTabs, { pageTabPanelAttrs, type PageTabItem } from "./page/PageTabs.vue";

const props = withDefaults(
  defineProps<{
    asset: AssetDetail | null;
    loading: boolean;
    error: string;
    variant?: "drawer" | "rack";
    showSummary?: boolean;
    descriptionColumns?: 1 | 2;
    retry?: () => void | Promise<void>;
    responsibilityContext?: AssetResponsibilityContext | null;
    responsibilityHistoryContext?: AssetResponsibilityHistoryContext | null;
    inventoryHistoryContext?: AssetInventoryHistoryContext | null;
    auditHistoryContext?: AssetAuditHistoryContext | null;
    attachmentContext?: AssetAttachmentContext | null;
    locateRack?: ((asset: AssetDetail) => void) | null;
  }>(),
  {
    variant: "drawer",
    descriptionColumns: 2,
  },
);

const { asset, loading, error, showSummary, descriptionColumns } =
  toRefs(props);
const { t } = useI18n();
const router = useRouter();
const contentRoot = ref<HTMLElement | null>(null);
onMounted(() => {
  if (props.variant !== "drawer") return;
  contentRoot.value?.closest(".el-drawer__body")?.scrollTo({ top: 0 });
});
const isDrawer = computed(() => props.variant === "drawer");
const activeDetailTab = ref("overview");
const panelId = useId();
const descriptionLayout = computed<"compact" | "horizontal">(() =>
  isDrawer.value ? "compact" : "horizontal",
);
const responsibilityActionContext = computed<AssetResponsibilityContext | null>(
  () => props.asset?.archived_at ? null : props.responsibilityContext || null,
);
const responsibilityHistoryContext =
  computed<AssetResponsibilityHistoryContext | null>(
    () => props.responsibilityHistoryContext || null,
  );
const inventoryHistoryContext = computed<AssetInventoryHistoryContext | null>(
  () => props.inventoryHistoryContext || null,
);
const auditHistoryContext = computed<AssetAuditHistoryContext | null>(
  () => props.auditHistoryContext || null,
);
const showResponsibilityHistory = computed(
  () =>
    responsibilityHistoryContext.value?.responsibilityHistoryCanView.value ===
    true,
);
const showInventoryHistory = computed(
  () => inventoryHistoryContext.value?.inventoryHistoryCanView.value === true,
);
const showAuditHistory = computed(
  () => auditHistoryContext.value?.assetAuditCanView.value === true,
);
const hasHistoryTab = computed(
  () =>
    Boolean(responsibilityHistoryContext.value && showResponsibilityHistory.value) ||
    Boolean(inventoryHistoryContext.value && showInventoryHistory.value) ||
    Boolean(auditHistoryContext.value && showAuditHistory.value) ||
    (props.asset?.inventory_records_count ?? 0) > 0,
);
const detailTabs = computed<PageTabItem[]>(() => {
  const tabs: PageTabItem[] = [
    { label: t("asset.overview"), value: "overview" },
    { label: t("asset.tabFinancial"), value: "financial" },
  ];
  if (props.attachmentContext?.canView) {
    tabs.push({ label: t("attachment.title"), value: "attachments" });
  }
  if (hasHistoryTab.value) {
    tabs.push({ label: t("asset.history"), value: "history" });
  }
  return tabs;
});
watch(
  () => props.asset?.id,
  () => {
    activeDetailTab.value = "overview";
  },
);
watch(detailTabs, (tabs) => {
  if (!tabs.some((tab) => tab.value === activeDetailTab.value)) {
    activeDetailTab.value = "overview";
  }
});

async function copyText(value: unknown) {
  const text = String(value ?? "").trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    ElMessage.success(t("common.copied"));
  } catch {
    ElMessage.error(t("common.copyFailed"));
  }
}

function oobConsoleUrl(address: unknown): string {
  const clean = String(address ?? "").trim();
  if (!clean) return "";
  if (/^https?:\/\//i.test(clean)) return clean;
  const host = clean.includes(":") && !clean.startsWith("[") ? `[${clean}]` : clean;
  return `https://${host}`;
}

type DetailField = {
  key: string;
  label: string;
  raw: unknown;
  value: string;
  empty?: boolean;
  wide?: boolean;
  className?: string;
  title?: string;
};

type ProcurementRecord = NonNullable<
  AssetDetail["procurement_records"]
>[number];
type MaintenanceRecord = NonNullable<
  AssetDetail["maintenance_contracts"]
>[number];
type MaintenanceState = {
  label: string;
  status: string;
  type: StatusTagType;
  daysRemaining: number;
};

function hasContent(value: unknown): boolean {
  if (Array.isArray(value)) return value.length > 0;
  if (value === null || value === undefined) return false;
  if (typeof value === "string") return value.trim().length > 0;
  return true;
}

function displayValue(value: unknown): string {
  if (!hasContent(value)) return t("common.notAvailable");
  if (Array.isArray(value))
    return value.map((item) => displayValue(item)).join("、");
  if (typeof value === "boolean")
    return value ? t("common.yes") : t("common.no");
  return String(value);
}

function makeField(
  key: string,
  label: string,
  raw: unknown,
  formatter: (value: unknown) => string = displayValue,
): DetailField {
  const empty = !hasContent(raw);
  const value = empty ? t("common.notAvailable") : formatter(raw);
  return {
    key,
    label,
    raw,
    value,
    empty,
    title: value,
  };
}

function formatDate(value: unknown): string {
  if (!hasContent(value)) return t("common.notAvailable");
  return formatSystemDate(String(value)) || t("common.notAvailable");
}

function formatDateTime(value: unknown): string {
  if (!hasContent(value)) return t("common.notAvailable");
  return formatSystemDateTime(String(value)) || String(value);
}

function formatU(value: unknown): string {
  return hasContent(value) ? `U${value}` : t("common.notAvailable");
}

function formatUnits(value: unknown): string {
  return hasContent(value) ? `${value}U` : t("common.notAvailable");
}

function inventoryStatusType(status: string): StatusTagType {
  return businessOptionTone(INVENTORY_ITEM_STATUS_OPTIONS, status, "info");
}

function inventoryRecordLabel(record: InventoryItem): string {
  const itemStatusLabel = businessOptionLabel(
    INVENTORY_ITEM_STATUS_OPTIONS,
    record.status,
  );
  const resolution =
    record.resolution_status === "not_required"
      ? ""
      : businessOptionLabel(
          INVENTORY_RESOLUTION_STATUS_OPTIONS,
          record.resolution_status,
        );
  return [itemStatusLabel, resolution].filter(Boolean).join(" · ");
}

function roleLabel(role: string): string {
  return (
    (
      {
        business: t("asset.businessIp"),
        management: t("asset.managementIp"),
        oob: t("asset.oobIp"),
      } as Record<string, string>
    )[role] || role
  );
}

function networkStatusLabel(value: unknown): string {
  if (!hasContent(value)) return t("common.notAvailable");
  if (value === "active") return t("status.active");
  if (value === "inactive") return t("status.inactive");
  return String(value);
}

const basicFields = computed<DetailField[]>(() => {
  const current = asset.value;
  if (!current) return [];
  const fields = isDrawer.value
    ? [
        makeField(
          "device-type",
          t("asset.deviceType"),
          current.device_type_name,
        ),
        makeField(
          "manufacturer",
          t("asset.manufacturer"),
          current.manufacturer_name,
        ),
        makeField(
          "model",
          t("asset.model"),
          current.model_name || current.model_text,
        ),
        makeField(
          "model-number",
          t("asset.modelNumber"),
          current.model_number || current.asset_model?.model_number,
        ),
        makeField(
          "warranty-months",
          t("asset.warrantyMonths"),
          current.warranty_months,
          (value) => `${value} ${t("common.months")}`,
        ),
        makeField(
          "serial-number",
          t("asset.serialNumber"),
          current.serial_number,
        ),
        makeField("purpose", t("asset.purpose"), current.purpose),
      ]
    : [
        makeField(
          "device-type",
          t("asset.deviceType"),
          current.device_type_name,
        ),
        makeField(
          "manufacturer",
          t("asset.manufacturer"),
          current.manufacturer_name,
        ),
        makeField(
          "model",
          t("asset.model"),
          current.model_name || current.model_text,
        ),
        makeField(
          "serial-number",
          t("asset.serialNumber"),
          current.serial_number,
        ),
        makeField("purpose", t("asset.purpose"), current.purpose),
        makeField("owning-department", t("asset.owningDepartment"), current.owning_department_name),
      ];
  if (isDrawer.value && current.asset_model?.default_warranty_months != null) {
    fields.splice(
      fields.findIndex((field) => field.key === "warranty-months") + 1,
      0,
      makeField(
        "model-default-warranty",
        t("asset.defaultWarranty"),
        current.asset_model.default_warranty_months,
        (value) => `${value} ${t("common.months")}`,
      ),
    );
  }
  if (isDrawer.value && current.asset_model?.expected_life_months != null) {
    fields.splice(
      fields.findIndex((field) => field.key === "model-default-warranty" || field.key === "warranty-months") + 1,
      0,
      makeField(
        "expected-life",
        t("asset.expectedLife"),
        current.asset_model.expected_life_months,
        (value) => `${value} ${t("common.months")}`,
      ),
    );
  }
  if (!isDrawer.value && !props.responsibilityContext) {
    fields.push(
      makeField(
        "assigned-person",
        t("asset.assignedPerson"),
        current.assigned_person?.display_name,
      ),
    );
  }
  return fields;
});

const locationFields = computed<DetailField[]>(() => {
  const current = asset.value;
  if (!current) return [];
  const rack = current.rack_allocation;
  const dataCenter =
    rack?.data_center || current.asset_data_center_name || current.data_center;
  if (isDrawer.value) {
    const fields = [
      {
        ...makeField(
          "location",
          t("asset.location"),
          [
            dataCenter,
            rack?.server_room || current.server_room,
            rack?.rack_code || current.rack_code,
          ]
            .filter(hasContent)
            .join(" / "),
        ),
        wide: true,
      },
      makeField(
        "location-status",
        t("asset.locationStatus"),
        rack ? t("asset.mounted") : t("asset.unmounted"),
      ),
      makeField("u-range", t("asset.uRange"), rackPositionLabel(current)),
      makeField("occupied-u", t("asset.occupiedU"), rack?.units, formatUnits),
      makeField(
        "owning-department",
        t("asset.owningDepartment"),
        current.owning_department_name,
      ),
    ];
    if (!props.responsibilityContext)
      fields.push(
        makeField(
          "assigned-person",
          t("asset.assignedPerson"),
          current.assigned_person?.display_name,
        ),
      );
    return fields;
  }
  return [
    makeField(
      "location-status",
      t("asset.locationStatus"),
      rack ? t("asset.mounted") : t("asset.unmounted"),
    ),
    makeField("data-center", t("common.dataCenter"), dataCenter),
    makeField("server-room", t("asset.room"), rack?.server_room),
    makeField("rack", t("asset.rack"), rack?.rack_code),
    makeField("start-u", t("asset.startU"), rack?.start_u, formatU),
    makeField("end-u", t("asset.endU"), rack?.end_u, formatU),
    makeField("occupied-u", t("asset.occupiedU"), rack?.units, formatUnits),
  ];
});

const networkRows = computed<AssetNetwork[]>(
  () => asset.value?.network_addresses || [],
);

function rackPositionLabel(current: AssetDetail): string {
  const rack = current.rack_allocation;
  if (!rack) return displayValue(current.u_range);
  if (rack.start_u === rack.end_u) return formatU(rack.start_u);
  return `${formatU(rack.start_u)}–${formatU(rack.end_u)}`;
}

const emptyNetworkFields = computed<DetailField[]>(() => [
  makeField("network-address", t("asset.networkAddress"), null),
]);

const procurementRecords = computed(
  () => asset.value?.procurement_records || [],
);
const maintenanceRecords = computed(
  () => asset.value?.maintenance_contracts || [],
);
const linkedServiceContracts = computed<AssetServiceContractSummary[]>(
  () => asset.value?.service_contracts || [],
);

function serviceContractTone(sc: AssetServiceContractSummary): StatusTagType {
  if (sc.status === "terminated") return "info";
  if (sc.status === "expired" || (sc.days_remaining !== null && sc.days_remaining < 0)) return "danger";
  if (sc.days_remaining !== null && sc.days_remaining <= 30) return "warning";
  return "success";
}

function serviceContractLabel(sc: AssetServiceContractSummary): string {
  if (sc.status === "terminated") return t("contract.statusTerminated");
  if (sc.status === "expired" || (sc.days_remaining !== null && sc.days_remaining < 0)) return t("contract.statusExpired");
  if (sc.days_remaining !== null && sc.days_remaining <= 30) return t("contract.expiringSoon");
  return t("contract.statusActive");
}

function serviceContractDaysText(days: number | null): string {
  if (days === null || days === undefined) return "";
  if (days < 0) return t("contract.overdueDays", { count: Math.abs(days) });
  if (days === 0) return t("contract.dueToday");
  return t("contract.remainingDays", { count: days });
}

function openContractsPage() {
  void router.push({ name: "repairs", query: { tab: "contracts" } });
}

async function downloadContractAttachment(file: ServiceContractAttachment) {
  if (!props.attachmentContext?.download) return;
  try {
    await props.attachmentContext.download(file.download_url, file.original_filename);
  } catch {
    ElMessage.error(t("common.downloadFailed"));
  }
}
const procurementRecordCount = computed(() => {
  if (procurementRecords.value.length) return procurementRecords.value.length;
  const current = asset.value;
  return current &&
    [current.purchase_date, current.supplier, current.purchase_order_no].some(
      hasContent,
    )
    ? 1
    : 0;
});

function itemCount(count: number): string {
  return t("units.item", count);
}

function procurementRecordFields(
  record: ProcurementRecord | null,
): DetailField[] {
  const current = asset.value;
  return [
    makeField(
      "purchase-date",
      t("asset.purchaseDate"),
      record?.purchase_date || current?.purchase_date,
      formatDate,
    ),
    makeField(
      "supplier",
      t("asset.supplier"),
      record?.supplier || current?.supplier,
    ),
    makeField(
      "purchase-order",
      t("asset.purchaseOrder"),
      record?.order_no || current?.purchase_order_no,
    ),
    makeField(
      "purchase-amount",
      t("asset.purchaseAmount"),
      record?.amount,
      formatMoneyDecimalString,
    ),
    {
      ...makeField(
        "procurement-notes",
        t("asset.procurementNotes"),
        record?.notes,
      ),
      wide: true,
    },
  ];
}

function maintenanceStateFor(expiry: unknown): MaintenanceState | null {
  if (!hasContent(expiry)) return null;
  const dateText = String(expiry).slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dateText)) return null;
  const expiryDate = new Date(`${dateText}T00:00:00Z`);
  const todayKey = systemDateKey();
  const todayStart = todayKey ? new Date(`${todayKey}T00:00:00Z`) : null;
  if (
    Number.isNaN(expiryDate.getTime()) ||
    !todayStart ||
    Number.isNaN(todayStart.getTime())
  )
    return null;
  const daysRemaining = Math.round(
    (expiryDate.getTime() - todayStart.getTime()) / 86400000,
  );
  if (daysRemaining < 0)
    return {
      label: t("status.expired"),
      status: "expired",
      type: "danger",
      daysRemaining,
    };
  if (daysRemaining <= 30)
    return {
      label: t("status.expiring"),
      status: "expiring",
      type: "warning",
      daysRemaining,
    };
  return {
    label: t("status.normal"),
    status: "normal",
    type: "success",
    daysRemaining,
  };
}

const primaryMaintenanceRecord = computed<MaintenanceRecord | null>(() => {
  const list = maintenanceRecords.value;
  if (!list.length) return null;
  const withExpiry = list.filter((item) => hasContent(item.expiry_date));
  if (!withExpiry.length) return list[0];
  return [...withExpiry].sort((a, b) =>
    String(b.expiry_date || "").localeCompare(String(a.expiry_date || "")),
  )[0];
});

const primaryMaintenanceState = computed<MaintenanceState | null>(() =>
  primaryMaintenanceRecord.value
    ? maintenanceStateFor(primaryMaintenanceRecord.value.expiry_date)
    : null,
);

const maintenanceSummaryDate = computed(() => {
  const record = primaryMaintenanceRecord.value;
  if (!record) return t("asset.unregistered");
  const state = primaryMaintenanceState.value;
  const expiryText = hasContent(record.expiry_date)
    ? formatDate(record.expiry_date)
    : "";
  const extra =
    maintenanceRecords.value.length > 1
      ? ` (${itemCount(maintenanceRecords.value.length)})`
      : "";
  if (state && state.status === "expiring") {
    return `${[t("asset.daysRemainingShort", { days: state.daysRemaining }), expiryText].filter(Boolean).join(" · ")}${extra}`;
  }
  return `${expiryText || itemCount(maintenanceRecords.value.length)}${extra}`;
});

const procurementSummaryText = computed(() => {
  const list = procurementRecords.value;
  if (list.length) {
    const first = list[0];
    const parts = [
      hasContent(first.amount) ? formatMoneyDecimalString(first.amount) : "",
      hasContent(first.purchase_date) ? formatDate(first.purchase_date) : "",
    ].filter(Boolean);
    if (!parts.length && hasContent(first.supplier)) {
      parts.push(String(first.supplier));
    }
    const base = parts.join(" · ") || itemCount(list.length);
    return list.length > 1 ? `${base} (${itemCount(list.length)})` : base;
  }
  if (procurementRecordCount.value > 0) {
    const current = asset.value;
    return (
      [
        hasContent(current?.purchase_date)
          ? formatDate(current?.purchase_date)
          : "",
        hasContent(current?.supplier) ? String(current?.supplier) : "",
      ]
        .filter(Boolean)
        .join(" · ") || itemCount(1)
    );
  }
  return t("asset.unregistered");
});

const depreciationNetSummary = computed(() => {
  if (depreciationStatus.value === "unconfigured") return "";
  const net = depreciation.value?.net_book_value;
  if (!hasContent(net)) return "";
  return `${t("asset.netBookValue")} ${formatMoneyDecimalString(net)}`;
});

function maintenanceStatusText(value: unknown): string {
  return maintenanceStateFor(value)?.label || displayValue(value);
}

function maintenanceRecordFields(
  record: MaintenanceRecord | null,
): DetailField[] {
  return [
    makeField(
      "maintenance-provider",
      t("asset.maintenanceProvider"),
      record?.provider,
    ),
    makeField(
      "maintenance-contract",
      t("asset.maintenanceContract"),
      record?.contract_no,
    ),
    makeField(
      "maintenance-start",
      t("asset.maintenanceStart"),
      record?.start_date,
      formatDate,
    ),
    makeField(
      "maintenance-expiry",
      t("asset.maintenanceExpiry"),
      record?.expiry_date,
      formatDate,
    ),
    makeField(
      "maintenance-status",
      t("asset.maintenanceStatus"),
      record?.expiry_date,
      maintenanceStatusText,
    ),
    {
      ...makeField(
        "maintenance-notes",
        t("asset.maintenanceNotes"),
        record?.notes,
      ),
      wide: true,
    },
  ];
}

const depreciation = computed(() => asset.value?.depreciation || null);
const depreciationStatus = computed(
  () => depreciation.value?.status || "unconfigured",
);

function depreciationStatusTone(status: string): StatusTagType {
  if (status === "depreciating") return "success";
  if (status === "not_started") return "warning";
  if (status === "fully_depreciated") return "info";
  return "neutral";
}

const depreciationFields = computed<DetailField[]>(() => {
  const current = depreciation.value;
  return [
    makeField(
      "depreciation-status",
      t("asset.depreciationStatus"),
      depreciationStatus.value,
      (value) => depreciationStatusLabel(String(value)),
    ),
    makeField(
      "depreciation-method",
      t("asset.depreciationMethod"),
      current?.method,
      (value) => depreciationMethodLabel(String(value)),
    ),
    makeField(
      "depreciation-start",
      t("asset.depreciationStart"),
      current?.start_date,
      formatDate,
    ),
    makeField(
      "depreciation-years",
      t("asset.depreciationYears"),
      current?.years,
      (value) => `${value} ${t("common.years")}`,
    ),
    makeField(
      "depreciation-rate",
      t("asset.residualRate"),
      current?.residual_rate,
      formatResidualRate,
    ),
    makeField(
      "depreciation-original",
      t("asset.originalValue"),
      current?.original_value,
      formatMoneyDecimalString,
    ),
    makeField(
      "depreciation-residual-value",
      t("asset.estimatedResidual"),
      current?.residual_value,
      formatMoneyDecimalString,
    ),
    makeField(
      "depreciation-monthly",
      t("asset.monthlyDepreciation"),
      current?.monthly_depreciation,
      formatMoneyDecimalString,
    ),
    makeField(
      "depreciation-accumulated",
      t("asset.accumulatedDepreciation"),
      current?.accumulated_depreciation,
      formatMoneyDecimalString,
    ),
    makeField(
      "depreciation-net",
      t("asset.netBookValue"),
      current?.net_book_value,
      formatMoneyDecimalString,
    ),
    makeField(
      "depreciation-elapsed-months",
      t("asset.elapsedMonths"),
      current?.elapsed_months,
      (value) => `${value} ${t("common.months")}`,
    ),
    makeField(
      "depreciation-total-months",
      t("asset.totalMonths"),
      current?.total_months,
      (value) => `${value} ${t("common.months")}`,
    ),
    makeField(
      "depreciation-progress",
      t("asset.depreciationProgress"),
      current?.progress,
      (value) =>
        formatDepreciationProgress(
          value,
          current?.elapsed_months,
          current?.total_months,
        ),
    ),
  ];
});

type AssetCustomField = NonNullable<AssetDetail["custom_fields"]>[number];
type DynamicFieldGroup = { name: string; fields: AssetCustomField[] };

function groupCurrentFields(fields: AssetCustomField[]): DynamicFieldGroup[] {
  const groups = new Map<string, AssetCustomField[]>();
  for (const field of fields) {
    const name = field.group?.trim() || t("asset.otherInfo");
    const group = groups.get(name) || [];
    group.push(field);
    groups.set(name, group);
  }
  return Array.from(groups, ([name, groupFields]) => ({
    name,
    fields: groupFields,
  }));
}

const currentFieldGroups = computed<DynamicFieldGroup[]>(() => {
  const fields = (asset.value?.custom_fields || []).filter((field) => field.detail_visible !== false);
  return groupCurrentFields(fields);
});
const customFieldCount = computed(() =>
  currentFieldGroups.value.reduce(
    (total, group) => total + group.fields.length,
    0,
  ),
);

function fieldLabel(field: AssetCustomField): string {
  const base = field.name || field.key;
  const badges = [
    field.is_global ? t("customField.scopeGlobal") : "",
    field.is_active === false ? t("status.inactive") : "",
  ].filter(Boolean);
  return badges.length ? `${base} (${badges.join(" · ")})` : base;
}

function dynamicFieldItems(fields: AssetCustomField[]): DetailField[] {
  return fields.map((field) => ({
    key: `field-${field.id}`,
    label: fieldLabel(field),
    raw: field.value,
    value: displayValue(field.value),
    empty: !hasContent(field.value),
    wide: field.field_type === "textarea" || field.field_type === "multiselect",
  }));
}

const tags = computed(() => asset.value?.tags || []);
const emptyTagsFields = computed<DetailField[]>(() => [
  makeField("tags", t("asset.tags"), null),
]);

const systemFields = computed<DetailField[]>(() => [
  makeField(
    "created-at",
    t("asset.createdAt"),
    asset.value?.created_at,
    formatDateTime,
  ),
  makeField(
    "updated-at",
    t("asset.updatedAt"),
    asset.value?.updated_at,
    formatDateTime,
  ),
]);

const disposalFields = computed<DetailField[]>(() => {
  const disposal = asset.value?.disposal;
  return [
    makeField("disposed-on", t("asset.disposedOn"), disposal?.disposed_on, formatDate),
    makeField("disposal-reason", t("asset.disposalReason"), disposal?.reason),
    makeField("disposal-method", t("asset.disposalMethod"), disposal?.method),
    makeField("disposal-operator", t("asset.disposalOperator"), disposal?.operator_name),
    makeField("disposal-notes", t("asset.disposalNotes"), disposal?.notes),
  ];
});

const inventoryRecordCount = computed(
  () => asset.value?.inventory_records_count ?? 0,
);
const latestInventoryRecord = computed(
  () => asset.value?.latest_inventory_record || null,
);
const relatedRecordFields = computed<DetailField[]>(() => [
  makeField(
    "inventory-count",
    t("asset.inventoryRecords"),
    inventoryRecordCount.value,
    (value) => t("units.item", Number(value)),
  ),
  makeField(
    "latest-inventory",
    t("asset.recentInventory"),
    latestInventoryRecord.value?.checked_at,
    formatDateTime,
  ),
]);

function recordTitle(label: string, index: number, total: number): string {
  return total > 1 ? `${label} ${index + 1}` : label;
}

function retryDetail() {
  void props.retry?.();
}
</script>

<template>
  <div
    class="drawer-content asset-detail-content"
    :aria-busy="loading"
    ref="contentRoot"
    :class="`asset-detail-content--${variant}`"
  >
    <div
      v-if="loading && !asset"
      class="drawer-state asset-detail-state"
      role="status"
      aria-live="polite"
    >
      <el-skeleton :rows="8" animated />
    </div>
    <div
      v-else-if="error"
      class="drawer-state drawer-error asset-detail-state"
      role="alert"
    >
      <strong>{{ t("asset.assetDetailLoadFailed") }}</strong>
      <span>{{ error }}</span>
      <el-button v-if="retry" type="primary" plain @click="retryDetail">{{
        t("common.retry")
      }}</el-button>
    </div>
    <template v-else-if="asset">
      <PageTabs
        v-if="isDrawer"
        v-model="activeDetailTab"
        :items="detailTabs"
        :panel-id="panelId"
      />
      <div v-bind="isDrawer ? pageTabPanelAttrs(panelId, activeDetailTab) : undefined">
      <template v-if="!isDrawer || activeDetailTab === 'overview'">
      <div v-if="showSummary !== false" class="asset-detail-summary">
        <div>
          <span>{{ t("asset.name") }}</span>
          <strong :title="displayValue(asset.name)">{{
            displayValue(asset.name)
          }}</strong>
        </div>
        <div>
          <span>{{ t("asset.code") }}</span>
          <strong :title="displayValue(asset.asset_no)">{{
            displayValue(asset.asset_no)
          }}</strong>
        </div>
        <div>
          <span>{{ t("asset.status") }}</span>
          <StatusTag
            :tone="statusTone(asset.status)"
            :label="statusLabel(asset.status)"
          />
        </div>
      </div>

      <DetailSection
        :title="t(isDrawer ? 'asset.deviceInfo' : 'asset.basicInfo')"
      >
        <DescriptionList
          class="asset-detail-description-list"
          :items="basicFields"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        >
          <template v-if="isDrawer" #value-serial-number="{ item }">
            <span v-if="!item.empty" class="asset-network-row__address">
              <span class="asset-detail-technical">{{ item.value }}</span>
              <button
                type="button"
                class="asset-inline-copy"
                :title="t('common.copyValue', { value: item.value })"
                :aria-label="t('common.copyValue', { value: item.value })"
                @click="copyText(item.raw)"
              >
                <el-icon aria-hidden="true"><CopyDocument /></el-icon>
              </button>
            </span>
            <span v-else class="asset-detail-empty-value">{{ item.value }}</span>
          </template>
        </DescriptionList>
      </DetailSection>

      <DetailSection v-if="asset.status === 'retired'" :title="t('asset.disposalInfo')">
        <el-alert
          v-if="asset.disposal_status === 'legacy'"
          :title="t('asset.legacyRetired')"
          type="info"
          :closable="false"
          show-icon
        />
        <DescriptionList
          v-else
          class="asset-detail-description-list"
          :items="disposalFields"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        />
      </DetailSection>

      <DetailSection :title="t('asset.locationOwnership')">
        <DescriptionList
          class="asset-detail-description-list"
          :items="locationFields"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        >
          <template
            v-if="isDrawer && locateRack && asset.rack_allocation?.rack"
            #value-location="{ item }"
          >
            <el-button
              link
              type="primary"
              class="asset-detail-location-link"
              :title="t('asset.locateInRackView')"
              @click="locateRack(asset)"
            >
              <span>{{ item.value }}</span>
              <el-icon class="asset-detail-location-link__icon" aria-hidden="true"><Position /></el-icon>
            </el-button>
          </template>
        </DescriptionList>
        <AssetResponsibilityActions
          v-if="isDrawer && responsibilityActionContext"
          :asset="asset"
          :context="responsibilityActionContext"
        />
      </DetailSection>

      <DetailSection :title="t('asset.network')">
        <div v-if="isDrawer && networkRows.length" class="asset-network-list">
          <article
            v-for="network in networkRows"
            :key="network.id"
            class="asset-network-row"
          >
            <span>{{ displayValue(roleLabel(network.role)) }}</span>
            <span class="asset-network-row__address">
              <span class="asset-detail-technical">{{
                displayValue(network.address)
              }}</span>
              <button
                v-if="hasContent(network.address)"
                type="button"
                class="asset-inline-copy"
                :title="t('common.copyValue', { value: network.address })"
                :aria-label="t('common.copyValue', { value: network.address })"
                @click="copyText(network.address)"
              >
                <el-icon aria-hidden="true"><CopyDocument /></el-icon>
              </button>
              <a
                v-if="network.role === 'oob' && hasContent(network.address)"
                :href="oobConsoleUrl(network.address)"
                target="_blank"
                rel="noopener noreferrer"
                class="asset-inline-copy"
                :title="t('mobileScan.openBmc')"
                :aria-label="t('mobileScan.openBmc')"
              >
                <el-icon aria-hidden="true"><Link /></el-icon>
              </a>
            </span>
            <span
              v-if="network.is_primary || (network.status && network.status !== 'active')"
              class="asset-network-row__flags"
            >
              <el-tag v-if="network.is_primary" size="small">{{
                t("asset.networkPrimary")
              }}</el-tag>
              <span v-if="network.status && network.status !== 'active'">{{
                networkStatusLabel(network.status)
              }}</span>
            </span>
            <p v-if="hasContent(network.notes)">{{ network.notes }}</p>
          </article>
        </div>
        <p v-else-if="isDrawer" class="asset-detail-footnote">
          {{ t("asset.noNetworkRecords") }}
        </p>
        <el-table
          v-else-if="networkRows.length"
          :data="networkRows"
          class="asset-detail-record-table"
          size="small"
          border
          row-key="id"
        >
          <el-table-column
            prop="role"
            :label="t('asset.networkRole')"
            min-width="116"
          >
            <template #default="{ row }">{{ roleLabel(row.role) }}</template>
          </el-table-column>
          <el-table-column
            prop="address"
            :label="t('asset.networkAddress')"
            min-width="150"
            show-overflow-tooltip
          />
          <el-table-column
            prop="is_primary"
            :label="t('asset.networkPrimary')"
            width="90"
          >
            <template #default="{ row }">
              <el-tag v-if="row.is_primary" type="success" size="small">{{
                t("common.yes")
              }}</el-tag>
              <span v-else>{{ t("common.no") }}</span>
            </template>
          </el-table-column>
          <el-table-column
            prop="status"
            :label="t('asset.networkStatus')"
            width="90"
          >
            <template #default="{ row }">{{
              networkStatusLabel(row.status)
            }}</template>
          </el-table-column>
          <el-table-column
            prop="notes"
            :label="t('asset.networkNotes')"
            min-width="160"
            show-overflow-tooltip
          />
        </el-table>
        <DescriptionList
          v-else
          class="asset-detail-description-list"
          :items="emptyNetworkFields"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        />
      </DetailSection>

      <DetailSection
        v-if="!isDrawer && responsibilityActionContext"
        :title="t('asset.assignedPerson')"
      >
        <AssetResponsibilityActions
          :asset="asset"
          :context="responsibilityActionContext"
        />
      </DetailSection>

      <AssetResponsibilityHistory
        v-if="
          !isDrawer && responsibilityHistoryContext && showResponsibilityHistory
        "
        :context="responsibilityHistoryContext"
        :collapsible="false"
      />
      <template v-if="!isDrawer">
        <DetailSection
          :title="t('asset.procurementInfo')"
          :collapsible="false"
          :summary="procurementSummaryText"
        >
          <div
            v-if="procurementRecords.length"
            class="asset-detail-record-list"
          >
            <article
              v-for="(record, index) in procurementRecords"
              :key="record.id"
              class="asset-detail-record-card"
            >
              <h4 class="asset-detail-record-card__title">
                {{
                  recordTitle(
                    t("asset.procurementInfo"),
                    index,
                    procurementRecords.length,
                  )
                }}
              </h4>
              <DescriptionList
                class="asset-detail-description-list"
                :items="procurementRecordFields(record)"
                :columns="descriptionColumns"
                :layout="descriptionLayout"
              />
            </article>
          </div>
          <DescriptionList
            v-else
            class="asset-detail-description-list"
            :items="procurementRecordFields(null)"
            :columns="descriptionColumns"
            :layout="descriptionLayout"
          />
        </DetailSection>

        <DetailSection
          :title="t('asset.maintenanceInfo')"
          :collapsible="false"
          :summary="maintenanceSummaryDate"
        >
          <div
            v-if="maintenanceRecords.length"
            class="asset-detail-record-list"
          >
            <article
              v-for="(record, index) in maintenanceRecords"
              :key="record.id"
              class="asset-detail-record-card"
            >
              <h4 class="asset-detail-record-card__title">
                {{
                  recordTitle(
                    t("asset.maintenanceInfo"),
                    index,
                    maintenanceRecords.length,
                  )
                }}
              </h4>
              <DescriptionList
                class="asset-detail-description-list"
                :items="maintenanceRecordFields(record)"
                :columns="descriptionColumns"
                :layout="descriptionLayout"
              >
                <template #value-maintenance-status="{ item }">
                  <StatusTag
                    v-if="maintenanceStateFor(item.raw)"
                    :tone="maintenanceStateFor(item.raw)!.type"
                    :label="maintenanceStateFor(item.raw)!.label"
                  />
                  <span v-else class="asset-detail-empty-value">{{
                    item.value
                  }}</span>
                </template>
              </DescriptionList>
            </article>
          </div>
          <DescriptionList
            v-else
            class="asset-detail-description-list"
            :items="maintenanceRecordFields(null)"
            :columns="descriptionColumns"
            :layout="descriptionLayout"
          >
            <template #value-maintenance-status="{ item }">
              <StatusTag
                v-if="maintenanceStateFor(item.raw)"
                :tone="maintenanceStateFor(item.raw)!.type"
                :label="maintenanceStateFor(item.raw)!.label"
              />
              <span v-else class="asset-detail-empty-value">{{
                item.value
              }}</span>
            </template>
          </DescriptionList>
        </DetailSection>

        <DetailSection
          :title="t('asset.depreciation')"
          :collapsible="false"
          :summary="depreciationStatusLabel(depreciationStatus)"
        >
          <DescriptionList
            class="asset-detail-description-list"
            :items="depreciationFields"
            :columns="descriptionColumns"
            :layout="descriptionLayout"
          >
            <template #value-depreciation-status>
              <StatusTag
                :tone="depreciationStatusTone(depreciationStatus)"
                :label="depreciationStatusLabel(depreciationStatus)"
              />
            </template>
          </DescriptionList>
        </DetailSection>
      </template>

      <DetailSection
        v-if="!isDrawer || tags.length"
        :title="t('asset.tags')"
        :collapsible="false"
        :summary="itemCount(tags.length)"
      >
        <div v-if="tags.length" class="asset-detail-tags">
          <el-tag
            v-for="tag in tags"
            :key="tag.id"
            :type="tag.is_active ? undefined : 'info'"
          >
            {{ tag.name
            }}<template v-if="!tag.is_active">
              ({{ t("status.inactive") }})</template
            >
          </el-tag>
        </div>
        <DescriptionList
          v-else
          class="asset-detail-description-list"
          :items="emptyTagsFields"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        />
      </DetailSection>

      <DetailSection
        v-if="!isDrawer || customFieldCount"
        :title="t('asset.customFields')"
        :collapsible="false"
        :summary="itemCount(customFieldCount)"
      >
        <div
          v-if="currentFieldGroups.length"
          class="asset-detail-custom-groups"
        >
          <section
            v-for="group in currentFieldGroups"
            :key="group.name"
            class="asset-detail-custom-group"
          >
            <h4>{{ group.name }}</h4>
            <DescriptionList
              class="asset-detail-description-list"
              :items="dynamicFieldItems(group.fields)"
              :columns="descriptionColumns"
              :layout="descriptionLayout"
            >
              <template
                v-for="field in group.fields"
                #[`value-field-${field.id}`]
              >
                <DynamicFieldDisplay :field="field" :value="field.value" />
              </template>
            </DescriptionList>
          </section>
        </div>
        <DescriptionList
          v-else
          class="asset-detail-description-list"
          :items="[
            makeField('custom-fields-empty', t('asset.customFields'), null),
          ]"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        />
      </DetailSection>

      <DetailSection
        v-if="!isDrawer || hasContent(asset.notes)"
        :title="t('common.notes')"
      >
        <p
          :class="[
            'detail-notes',
            { 'asset-detail-empty-value': !hasContent(asset.notes) },
          ]"
        >
          {{ displayValue(asset.notes) }}
        </p>
      </DetailSection>

      <DetailSection v-if="!isDrawer" :title="t('asset.systemInfo')">
        <DescriptionList
          class="asset-detail-description-list"
          :items="systemFields"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        />
      </DetailSection>

      <DetailSection
        v-if="!isDrawer"
        :title="t('asset.relatedRecords')"
        :collapsible="false"
        :summary="itemCount(inventoryRecordCount)"
      >
        <DescriptionList
          class="asset-detail-description-list"
          :items="relatedRecordFields"
          :columns="descriptionColumns"
          :layout="descriptionLayout"
        >
          <template #value-latest-inventory="{ item }">
            <span class="asset-detail-inline-value">
              <StatusTag
                v-if="latestInventoryRecord"
                :tone="inventoryStatusType(latestInventoryRecord.status)"
                :label="inventoryRecordLabel(latestInventoryRecord)"
              />
              <span v-if="latestInventoryRecord">{{
                formatDateTime(latestInventoryRecord.checked_at)
              }}</span>
              <span v-else class="asset-detail-empty-value">{{
                item.value
              }}</span>
            </span>
          </template>
        </DescriptionList>
      </DetailSection>

      <AssetInventoryHistory
        v-if="!isDrawer && inventoryHistoryContext && showInventoryHistory"
        :context="inventoryHistoryContext"
        :collapsible="false"
        :compact="false"
      />
      </template>

      <template v-if="isDrawer && activeDetailTab === 'financial'">
        <DetailSection :title="t('asset.maintenanceInfo')" :collapsible="false">
          <template #action>
            <div class="asset-detail-section-meta">
              <StatusTag
                v-if="primaryMaintenanceState"
                :tone="primaryMaintenanceState.type"
                :label="primaryMaintenanceState.label"
              />
              <span class="asset-detail-section-summary">{{ maintenanceSummaryDate }}</span>
            </div>
          </template>
          <div
            v-if="maintenanceRecords.length"
            class="asset-detail-record-list"
          >
            <article
              v-for="(record, index) in maintenanceRecords"
              :key="record.id"
              class="asset-detail-record-card"
            >
              <h4 v-if="maintenanceRecords.length > 1" class="asset-detail-record-card__title">
                {{
                  recordTitle(
                    t("asset.maintenanceInfo"),
                    index,
                    maintenanceRecords.length,
                  )
                }}
              </h4>
              <DescriptionList
                class="asset-detail-description-list"
                :items="maintenanceRecordFields(record)"
                :columns="descriptionColumns"
                :layout="descriptionLayout"
              >
                <template #value-maintenance-status="{ item }">
                  <StatusTag
                    v-if="maintenanceStateFor(item.raw)"
                    :tone="maintenanceStateFor(item.raw)!.type"
                    :label="maintenanceStateFor(item.raw)!.label"
                  />
                  <span v-else class="asset-detail-empty-value">{{
                    item.value
                  }}</span>
                </template>
              </DescriptionList>
            </article>
          </div>
          <p v-else class="asset-detail-footnote">
            {{ t("asset.noMaintenanceRecords") }}
          </p>
        </DetailSection>

        <DetailSection
          v-if="linkedServiceContracts.length"
          :title="t('contract.linkedSectionTitle')"
          :collapsible="false"
        >
          <template #action>
            <el-button link type="primary" size="small" @click="openContractsPage">
              {{ t("contract.manageContracts") }}
            </el-button>
          </template>
          <div class="asset-detail-record-list">
            <article
              v-for="sc in linkedServiceContracts"
              :key="sc.id"
              class="asset-detail-record-card asset-service-contract-card"
            >
              <div class="asset-service-contract-card__head">
                <div class="asset-service-contract-card__title">
                  <strong>{{ sc.name }}</strong>
                  <span class="asset-service-contract-card__no">{{ sc.contract_no }}</span>
                </div>
                <StatusTag :tone="serviceContractTone(sc)" :label="serviceContractLabel(sc)" />
              </div>
              <div class="asset-service-contract-card__meta">
                <span>{{ sc.resolved_provider_name || t("common.notAvailable") }}</span>
                <span v-if="sc.sla_level">SLA: {{ sc.sla_level }}</span>
                <span v-if="sc.start_date || sc.expiry_date">
                  {{ sc.start_date ? formatDate(sc.start_date) : "—" }} ~ {{ sc.expiry_date ? formatDate(sc.expiry_date) : "—" }}
                </span>
                <span v-if="sc.days_remaining !== null && sc.status !== 'terminated'">
                  {{ serviceContractDaysText(sc.days_remaining) }}
                </span>
              </div>
              <div v-if="sc.attachments.length" class="asset-service-contract-card__files">
                <button
                  v-for="file in sc.attachments"
                  :key="file.id"
                  type="button"
                  class="asset-service-contract-file"
                  :disabled="!attachmentContext?.download"
                  @click="downloadContractAttachment(file)"
                >
                  <el-icon aria-hidden="true"><Paperclip /></el-icon>
                  <span>{{ file.original_filename }}</span>
                  <el-icon v-if="attachmentContext?.download" aria-hidden="true"><Download /></el-icon>
                </button>
              </div>
            </article>
          </div>
        </DetailSection>

        <DetailSection :title="t('asset.procurementInfo')" :collapsible="false">
          <template #action>
            <span class="asset-detail-section-summary">{{ procurementSummaryText }}</span>
          </template>
          <div
            v-if="procurementRecords.length"
            class="asset-detail-record-list"
          >
            <article
              v-for="(record, index) in procurementRecords"
              :key="record.id"
              class="asset-detail-record-card"
            >
              <h4 v-if="procurementRecords.length > 1" class="asset-detail-record-card__title">
                {{
                  recordTitle(
                    t("asset.procurementInfo"),
                    index,
                    procurementRecords.length,
                  )
                }}
              </h4>
              <DescriptionList
                class="asset-detail-description-list"
                :items="procurementRecordFields(record)"
                :columns="descriptionColumns"
                :layout="descriptionLayout"
              />
            </article>
          </div>
          <p v-else-if="!procurementRecordCount" class="asset-detail-footnote">
            {{ t("asset.noProcurementRecords") }}
          </p>
          <DescriptionList
            v-else
            class="asset-detail-description-list"
            :items="procurementRecordFields(null)"
            :columns="descriptionColumns"
            :layout="descriptionLayout"
          />
        </DetailSection>

        <DetailSection :title="t('asset.depreciation')" :collapsible="false">
          <template #action>
            <div class="asset-detail-section-meta">
              <span v-if="depreciationNetSummary" class="asset-detail-section-summary">{{
                depreciationNetSummary
              }}</span>
              <StatusTag
                :tone="depreciationStatusTone(depreciationStatus)"
                :label="depreciationStatusLabel(depreciationStatus)"
              />
            </div>
          </template>
          <p
            v-if="depreciationStatus === 'unconfigured'"
            class="asset-detail-footnote"
          >
            {{ depreciationStatusLabel(depreciationStatus) }}
          </p>
          <DescriptionList
            v-else
            class="asset-detail-description-list"
            :items="depreciationFields"
            :columns="descriptionColumns"
            :layout="descriptionLayout"
          >
            <template #value-depreciation-status>
              <StatusTag
                :tone="depreciationStatusTone(depreciationStatus)"
                :label="depreciationStatusLabel(depreciationStatus)"
              />
            </template>
          </DescriptionList>
        </DetailSection>
      </template>

      <div
        v-if="isDrawer && activeDetailTab === 'attachments' && attachmentContext?.canView"
        class="asset-detail-tab-section"
      >
        <AttachmentSection
          :asset-id="asset.id"
          scope="asset"
          :request="attachmentContext.request"
          :download="attachmentContext.download"
          :confirm-action="attachmentContext.confirmAction"
          :can-view="attachmentContext.canView"
          :can-manage="attachmentContext.canManage && !asset?.archived_at"
          :show-heading="false"
        />
      </div>

      <template v-if="isDrawer && activeDetailTab === 'history'">
        <AssetResponsibilityHistory
          v-if="responsibilityHistoryContext && showResponsibilityHistory"
          class="asset-detail-responsibility-history"
          compact
          :context="responsibilityHistoryContext"
          :collapsible="showAuditHistory"
        />

        <AssetInventoryHistory
          v-if="inventoryHistoryContext && showInventoryHistory"
          class="asset-detail-history"
          :context="inventoryHistoryContext"
          :collapsible="showAuditHistory"
          compact
        >
          <DescriptionList
            v-if="inventoryRecordCount > 0"
            :items="relatedRecordFields.slice(1)"
            :columns="1"
            layout="compact"
          >
            <template #value-latest-inventory="{ item }">
              <span class="asset-detail-inline-value">
                <StatusTag
                  v-if="latestInventoryRecord"
                  :tone="inventoryStatusType(latestInventoryRecord.status)"
                  :label="inventoryRecordLabel(latestInventoryRecord)"
                />
                <span>{{ item.value }}</span>
              </span>
            </template>
          </DescriptionList>
        </AssetInventoryHistory>

        <DetailSection
          v-else-if="inventoryRecordCount > 0"
          class="asset-detail-history"
          :title="t('asset.inventoryRecords')"
          :collapsible="showAuditHistory"
          :summary="itemCount(inventoryRecordCount)"
        >
          <DescriptionList
            class="asset-detail-description-list"
            :items="relatedRecordFields"
            :columns="descriptionColumns"
            :layout="descriptionLayout"
          >
            <template #value-latest-inventory="{ item }">
              <span class="asset-detail-inline-value">
                <StatusTag
                  v-if="latestInventoryRecord"
                  :tone="inventoryStatusType(latestInventoryRecord.status)"
                  :label="inventoryRecordLabel(latestInventoryRecord)"
                />
                <span v-if="latestInventoryRecord">{{
                  formatDateTime(latestInventoryRecord.checked_at)
                }}</span>
                <span v-else class="asset-detail-empty-value">{{
                  item.value
                }}</span>
              </span>
            </template>
          </DescriptionList>
        </DetailSection>

        <AssetAuditHistory
          v-if="auditHistoryContext && showAuditHistory"
          :context="auditHistoryContext"
          :collapsible="false"
        />
      </template>

      <AssetAuditHistory
        v-if="!isDrawer && auditHistoryContext && showAuditHistory"
        :context="auditHistoryContext"
        :collapsible="false"
      />
      </div>

      <footer v-if="isDrawer" class="asset-detail-footer">
        <span v-for="field in systemFields" :key="field.key"
          >{{ field.label }} · {{ field.value }}</span
        >
      </footer>
    </template>
  </div>
</template>
