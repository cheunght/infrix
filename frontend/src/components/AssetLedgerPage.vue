<!-- UX Reference: standard data-list page. Reuse interaction patterns, not asset-specific fields. -->
<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import { ElMessageBox } from "element-plus/es/components/message-box/index.mjs";
import { ArrowDown, Check, CollectionTag, CopyDocument, Delete, Download, Edit, Filter, MoreFilled, Operation, Plus, Printer, RefreshLeft, Switch, Upload, User, Warning } from "@element-plus/icons-vue";
import type { Asset, AssetBatchAssignmentAction, AssetCustomFilter, CustomFieldFilterOperator, PersonOption } from "../types";
import PagedTable from "./PagedTable.vue";
import SearchField from "./SearchField.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import StatusTag from "./StatusTag.vue";
import ActiveFilterBar from "./ActiveFilterBar.vue";
import { statusTone } from "../status";
import ResourceState from "./ResourceState.vue";
import ActionDialogShell from "./ActionDialogShell.vue";
import TableIconButton from "./TableIconButton.vue";
import AssetQrDialog from "./AssetQrDialog.vue";
import AssetBatchCreateDialog from "./AssetBatchCreateDialog.vue";
import AssetCustomReportDialog from "./AssetCustomReportDialog.vue";
import BulkEditAssetDialog from "./BulkEditAssetDialog.vue";
import DynamicFieldDisplay from "./fields/DynamicFieldDisplay.vue";
import ToolbarIconButton from "./page/ToolbarIconButton.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";
import type { AssetLedgerContext } from "../page-context";
import { ASSET_STATUS_OPTIONS, businessOptionLabel, isAssetStatus } from "../business-enums";
import { systemDatePickerFormat } from "../system-settings";
import {
  ASSET_SORT_FIELD_MAP,
  CUSTOM_FIELD_FILTER_OPERATORS,
  MAX_DYNAMIC_ASSET_COLUMNS,
  MAX_DYNAMIC_ASSET_FILTERS,
  defaultCustomFieldFilterOperator,
} from "../composables/useAssets";

const props = defineProps<{ context: AssetLedgerContext }>();
const { t } = useI18n();
const context = props.context;
const {
  assetSearch,
  searchLedger,
  assetFilters,
  draftCustomFilters,
  assetFilterCustomFieldSchema,
  assetFilterCustomSchemaLoading,
  assetFilterCustomSchemaError,
  retryAssetFilterCustomSchema,
  assetListLoading,
  assetListError,
  refreshAssetList,
  setActionMessage,
  exportingAssets,
  resetAssetFilters,
  tags,
  manufacturers,
  dataCenters,
  deviceTypes,
  assetColumnOptions,
  assetDynamicColumnOptions,
  visibleAssetColumns,
  toggleAssetColumn,
  resetAssetColumns,
  visibleAssetColumnOptions,
  assetListCustomSchemaLoading,
  assetListCustomSchemaError,
  retryAssetListCustomSchema,
  appliedCustomFilters,
  tagListLoading,
  can,
  openNewAssetModal,
  selectedAssetIds,
  assetBatchDeleteSaving,
  assetBatchDeleteResult,
  showAssetBatchDeleteResult,
  assetBatchAssignmentSaving,
  assetBatchAssignmentError,
  assetBatchAssignmentResult,
  showAssetBatchAssignmentResult,
  assetLabelPrintLoading,
  batchAssignAssets,
  closeAssetBatchAssignmentResult,
  closeAssetBatchDeleteResult,
  deleteSelectedAssets,
  exportAssets,
  loadAllAssetsForLabels,
  registerFaultFromSelection,
  openFaultModal,
  returnAsset,
  openImportDialog,
  assets,
  handleElementAssetSelection,
  clearAssetSelection: clearSelectedAssets,
  openAssetDetail,
  showAssetDetail,
  detailAsset,
  assetValue,
  openAssetClone,
  openAssetEditor,
  deleteAsset,
  restoreAsset,
  assetPage,
  assetPageSize,
  assetCount,
  assetSortField,
  assetSortOrder,
  changeAssetSort,
  changeAssetPage,
  changeAssetPageSize,
} = context;

const assetTableRef = ref<{
  clearSelection: () => void;
  toggleRowSelection: (row: Asset, selected?: boolean, ignoreSelectable?: boolean) => void;
} | null>(null);
const showQrDialog = ref(false);
const qrDialogAssets = ref<Asset[]>([]);
const showBatchCreateDialog = ref(false);
const showReportDialog = ref(false);
const reportDialogScope = ref<"filtered" | "selected">("filtered");

function openReportDialog(scope: "filtered" | "selected" = "filtered") {
  if (!can("assets.export")) return;
  reportDialogScope.value = scope;
  showReportDialog.value = true;
}

const selectedQrAssets = computed(() => assets.value.filter((asset) => selectedAssetIds.value.includes(asset.id)));

const assetTableDefaultSort = computed(() => assetSortField.value && assetSortOrder.value
  ? { prop: assetSortField.value, order: assetSortOrder.value }
  : { prop: "", order: "" });

function assetRowClassName({ row }: { row: Asset }) {
  return showAssetDetail.value && detailAsset.value?.id === row.id
    ? "asset-ledger-row--active"
    : "";
}

const assetBatchDeleteFailures = computed(() =>
  (assetBatchDeleteResult.value?.results || []).filter((result) => !result.success),
);
const assetBatchAssignmentFailures = computed(() =>
  (assetBatchAssignmentResult.value?.results || []).filter((result) => !result.success),
);

const showBatchAssignmentDialog = ref(false);
const showBulkEditDialog = ref(false);
const batchAssignmentAction = ref<AssetBatchAssignmentAction>("assign");
const batchAssignmentTargetIds = ref<number[] | null>(null);
const batchAssignmentTargetPersonId = ref("");
const batchAssignmentReason = ref("");
const batchAssignmentFormError = ref("");

const activeAssignmentAssetIds = computed(() =>
  batchAssignmentTargetIds.value ?? selectedAssetIds.value,
);
const selectedAssetsForBatch = computed(() => selectedAssetIds.value.map((id) =>
  assets.value.find((asset) => asset.id === id) || ({ id, asset_no: `ID ${id}`, name: "" } as Asset),
));
const assignmentAssetsForDialog = computed(() => activeAssignmentAssetIds.value.map((id) =>
  assets.value.find((asset) => asset.id === id) || ({ id, asset_no: `ID ${id}`, name: "" } as Asset),
));
const batchAssignmentTitle = computed(() => t(
  batchAssignmentAction.value === "assign"
    ? "asset.batchAssignPerson"
    : batchAssignmentAction.value === "return"
      ? "asset.batchReturnAsset"
      : "asset.batchTransferPerson",
));
const batchAssignmentActionLabel = computed(() => t(
  batchAssignmentAction.value === "assign"
    ? "asset.assignPerson"
    : batchAssignmentAction.value === "return"
      ? "asset.returnAsset"
      : "asset.transferPerson",
));
const batchAssignmentSubmitLabel = computed(() => t("asset.batchAssignmentSubmit", {
  action: batchAssignmentActionLabel.value,
  count: activeAssignmentAssetIds.value.length,
}));
const batchAssignmentRequiresPerson = computed(() => batchAssignmentAction.value !== "return");
const batchAssignmentCanSubmit = computed(() => Boolean(
  activeAssignmentAssetIds.value.length &&
  activeAssignmentAssetIds.value.length <= 100 &&
  (!batchAssignmentRequiresPerson.value || (
    Number.isSafeInteger(Number(batchAssignmentTargetPersonId.value)) &&
    Number(batchAssignmentTargetPersonId.value) > 0
  )) &&
  !assetBatchAssignmentSaving.value,
));

function mapPerson(item: Record<string, unknown>): SearchableSelectOption {
  const person = item as unknown as PersonOption;
  return {
    value: String(person.id),
    label: person.display_name || person.name,
    secondary: [person.employee_no, person.department_name].filter(Boolean).join(" · "),
    data: person,
  };
}

function openBatchAssignment(action: AssetBatchAssignmentAction, explicitIds?: number[]) {
  const targetIds = explicitIds ?? selectedAssetIds.value;
  if (!can("assets.manage") || !targetIds.length || assetBatchAssignmentSaving.value) return;
  batchAssignmentTargetIds.value = explicitIds ? [...explicitIds] : null;
  batchAssignmentAction.value = action;
  batchAssignmentTargetPersonId.value = "";
  batchAssignmentReason.value = "";
  batchAssignmentFormError.value = "";
  context.assetBatchAssignmentError.value = "";
  showBatchAssignmentDialog.value = true;
  if (targetIds.length > 100) {
    context.assetBatchAssignmentError.value = t("asset.batchAssignmentLimit");
    return;
  }
}

function closeBatchAssignment() {
  if (assetBatchAssignmentSaving.value) return;
  showBatchAssignmentDialog.value = false;
  batchAssignmentTargetIds.value = null;
  batchAssignmentFormError.value = "";
  context.assetBatchAssignmentError.value = "";
}

function handleBatchPersonUpdate(value: unknown) {
  const selected = Array.isArray(value) ? value[0] : value;
  batchAssignmentTargetPersonId.value = selected == null ? "" : String(selected);
  batchAssignmentFormError.value = "";
}

async function submitBatchAssignment() {
  if (!batchAssignmentCanSubmit.value) {
    if (batchAssignmentRequiresPerson.value) batchAssignmentFormError.value = t("asset.selectPerson");
    return;
  }
  batchAssignmentFormError.value = "";
  const isSingleRow = batchAssignmentTargetIds.value !== null;
  const targetPersonId = batchAssignmentRequiresPerson.value ? Number(batchAssignmentTargetPersonId.value) : null;
  const completed = await batchAssignAssets(
    batchAssignmentAction.value,
    [...activeAssignmentAssetIds.value],
    targetPersonId,
    batchAssignmentReason.value,
  );
  if (completed) {
    closeBatchAssignment();
    if (!isSingleRow) {
      await nextTick();
      const selectedIds = new Set(selectedAssetIds.value);
      assetTableRef.value?.clearSelection();
      for (const asset of assets.value) {
        if (selectedIds.has(asset.id)) assetTableRef.value?.toggleRowSelection(asset, true);
      }
    }
  }
}

type QuickStatusKey = "all" | "in_use" | "in_stock" | "repair" | "idle" | "retired" | "expiring" | "archived";

const activeQuickStatus = computed<QuickStatusKey>(() => {
  if (assetFilters.archived) return "archived";
  if (assetFilters.warranty === "within_30_days" && !assetFilters.status) return "expiring";
  if (assetFilters.status) return assetFilters.status as QuickStatusKey;
  return "all";
});

const quickStatusPills = computed<Array<{ key: QuickStatusKey; label: string; dot?: string }>>(() => [
  { key: "all", label: t("asset.viewAllAssets") },
  { key: "in_use", label: businessOptionLabel(ASSET_STATUS_OPTIONS, "in_use"), dot: "success" },
  { key: "in_stock", label: businessOptionLabel(ASSET_STATUS_OPTIONS, "in_stock"), dot: "primary" },
  { key: "repair", label: businessOptionLabel(ASSET_STATUS_OPTIONS, "repair"), dot: "warning" },
  { key: "idle", label: businessOptionLabel(ASSET_STATUS_OPTIONS, "idle"), dot: "info" },
  { key: "retired", label: businessOptionLabel(ASSET_STATUS_OPTIONS, "retired"), dot: "neutral" },
  { key: "expiring", label: t("asset.quickExpiring30d"), dot: "danger" },
  { key: "archived", label: t("asset.archivedAssets") },
]);

function selectQuickStatus(key: QuickStatusKey) {
  if (key === "archived") {
    assetFilters.archived = true;
    assetFilters.status = "";
    assetFilters.warranty = "";
  } else if (key === "expiring") {
    assetFilters.archived = false;
    assetFilters.status = "";
    assetFilters.warranty = "within_30_days";
  } else if (key === "all") {
    assetFilters.archived = false;
    assetFilters.status = "";
    if (assetFilters.warranty === "within_30_days") assetFilters.warranty = "";
  } else {
    assetFilters.archived = false;
    assetFilters.status = key;
    if (assetFilters.warranty === "within_30_days") assetFilters.warranty = "";
  }
  savedViewsPopoverVisible.value = false;
  void searchLedger();
}

type TableDensity = "default" | "small";
const DENSITY_STORAGE_KEY = "infrix.asset.density.v1";
const tableDensity = ref<TableDensity>(
  typeof window !== "undefined" && window.localStorage.getItem(DENSITY_STORAGE_KEY) === "small" ? "small" : "default",
);

function setTableDensity(density: TableDensity) {
  tableDensity.value = density;
  try {
    window.localStorage.setItem(DENSITY_STORAGE_KEY, density);
  } catch {
    // Ignore storage quota errors.
  }
}

interface SavedLedgerView {
  id: string;
  name: string;
  search: string;
  archived: boolean;
  status: string;
  deviceType: string;
  tag: string[];
  manufacturer: string;
  model: string;
  dataCenter: string;
  warranty: string;
  customFilters: AssetCustomFilter[];
}

const SAVED_VIEWS_PREFIX = "infrix.asset.saved-views.v1";
const savedViewsStorageKey = computed(() => {
  const user = context.currentUsername?.value?.trim();
  return user ? `${SAVED_VIEWS_PREFIX}:${user}` : SAVED_VIEWS_PREFIX;
});
const savedViews = ref<SavedLedgerView[]>([]);
const newViewName = ref("");
const savedViewsPopoverVisible = ref(false);
const savedViewInputRef = ref<{ focus?: () => void } | null>(null);

function normalizeCustomFiltersKey(items: AssetCustomFilter[] | undefined): string {
  return JSON.stringify(
    (items || []).map((item) => ({
      fieldKey: item.fieldKey || "",
      operator: item.operator || "",
      value: item.value || "",
    })),
  );
}

function savedViewMatchesCurrent(view: SavedLedgerView): boolean {
  const currentTags = [...assetFilters.tag].sort().join(",");
  const viewTags = [...(Array.isArray(view.tag) ? view.tag : [])].sort().join(",");
  return (
    (view.search || "").trim() === assetSearch.value.trim() &&
    Boolean(view.archived) === Boolean(assetFilters.archived) &&
    (view.status || "") === (assetFilters.status || "") &&
    (view.deviceType || "") === (assetFilters.deviceType || "") &&
    viewTags === currentTags &&
    (view.manufacturer || "") === (assetFilters.manufacturer || "") &&
    (view.model || "").trim() === assetFilters.model.trim() &&
    (view.dataCenter || "") === (assetFilters.dataCenter || "") &&
    (view.warranty || "") === (assetFilters.warranty || "") &&
    normalizeCustomFiltersKey(view.customFilters) === normalizeCustomFiltersKey(appliedCustomFilters.value)
  );
}

const activeSavedView = computed<SavedLedgerView | null>(
  () => savedViews.value.find((view) => savedViewMatchesCurrent(view)) || null,
);

const activePresetView = computed(
  () => quickStatusPills.value.find((pill) => pill.key === activeQuickStatus.value) || quickStatusPills.value[0],
);

const activeViewTriggerLabel = computed(() => (
  activeSavedView.value ? activeSavedView.value.name : activePresetView.value.label
));

function openSaveViewPrompt() {
  savedViewsPopoverVisible.value = true;
  void nextTick(() => {
    savedViewInputRef.value?.focus?.();
  });
}

function loadSavedViews(storageKey: string): SavedLedgerView[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is SavedLedgerView => Boolean(item && typeof item.id === "string" && typeof item.name === "string")).slice(0, 15);
  } catch {
    return [];
  }
}

watch(
  savedViewsStorageKey,
  (key) => {
    savedViews.value = loadSavedViews(key);
  },
  { immediate: true },
);

function persistSavedViews(next: SavedLedgerView[]) {
  savedViews.value = next;
  try {
    window.localStorage.setItem(savedViewsStorageKey.value, JSON.stringify(next));
  } catch {
    // Ignore storage errors.
  }
}

function saveCurrentView() {
  const name = newViewName.value.trim();
  if (!name) return;
  const view: SavedLedgerView = {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    name,
    search: assetSearch.value.trim(),
    archived: Boolean(assetFilters.archived),
    status: assetFilters.status || "",
    deviceType: assetFilters.deviceType || "",
    tag: [...assetFilters.tag],
    manufacturer: assetFilters.manufacturer || "",
    model: assetFilters.model || "",
    dataCenter: assetFilters.dataCenter || "",
    warranty: assetFilters.warranty || "",
    customFilters: appliedCustomFilters.value.map((item) => ({ ...item })),
  };
  persistSavedViews([view, ...savedViews.value.filter((item) => item.name !== name)].slice(0, 15));
  newViewName.value = "";
  ElMessage.success(t("asset.savedViewCreated", { name }));
}

async function applySavedView(view: SavedLedgerView) {
  assetSearch.value = view.search || "";
  assetFilters.archived = Boolean(view.archived);
  assetFilters.status = (isAssetStatus(view.status) ? view.status : "") as typeof assetFilters.status;
  assetFilters.deviceType = view.deviceType || "";
  assetFilters.tag = Array.isArray(view.tag) ? [...view.tag] : [];
  assetFilters.manufacturer = view.manufacturer || "";
  assetFilters.model = view.model || "";
  assetFilters.dataCenter = view.dataCenter || "";
  assetFilters.warranty = view.warranty || "";
  draftCustomFilters.value = (view.customFilters || []).map((item) => ({ ...item }));
  savedViewsPopoverVisible.value = false;
  await context.applyAssetCustomFilters(draftCustomFilters.value);
}

function deleteSavedView(id: string) {
  persistSavedViews(savedViews.value.filter((item) => item.id !== id));
}

async function handleRowReturnAsset(row: Asset) {
  if (!can("assets.manage") || !returnAsset || !row.assigned_person || row.status === "retired") return;
  try {
    const result = (await ElMessageBox.prompt(
      t("asset.quickReturnPrompt", { asset: `${row.asset_no} · ${assetName(row)}` }),
      t("asset.returnAsset"),
      {
        confirmButtonText: t("asset.returnAsset"),
        cancelButtonText: t("common.cancel"),
        inputPlaceholder: t("common.reason"),
      },
    )) as { value?: string } | string;
    const reason = typeof result === "object" && result !== null ? String(result.value ?? "").trim() : "";
    const ok = await returnAsset(row.id, reason);
    if (ok) await refreshAssetList();
  } catch {
    // User cancelled prompt.
  }
}

function handleRowCommand(row: Asset, command: string) {
  if (command === "assign") {
    openBatchAssignment("assign", [row.id]);
  } else if (command === "transfer") {
    openBatchAssignment("transfer", [row.id]);
  } else if (command === "return") {
    void handleRowReturnAsset(row);
  } else if (command === "fault") {
    openFaultModal?.(row.id);
  } else if (command === "qr") {
    qrDialogAssets.value = [row];
    showQrDialog.value = true;
  } else if (command === "archive") {
    void deleteAsset(row);
  }
}

function handleAssetRowClick(row: Asset, _column: unknown, event: Event) {
  if (!can("assets.view")) return;
  const target = event?.target as HTMLElement | null;
  if (target?.closest("button, a, input, label, .el-checkbox, .el-dropdown, .ep-table-actions")) return;
  if (typeof window !== "undefined" && window.getSelection()?.toString().trim()) return;
  void openAssetDetail(row.id);
}

function openBulkEdit() {
  if (!can("assets.manage") || !selectedAssetIds.value.length || selectedAssetIds.value.length > 100) return;
  showBulkEditDialog.value = true;
}

async function handleBulkEditCompleted(response: import("../types").AssetBulkEditResponse) {
  const failedIds = new Set(response.results.filter((item) => !item.success).map((item) => item.id));
  selectedAssetIds.value = [];
  const refreshed = await refreshAssetList();
  if (!refreshed) {
    setActionMessage(t("asset.bulkEditRefreshFailed"), "error");
  }
  selectedAssetIds.value = assets.value.filter((asset) => failedIds.has(asset.id)).map((asset) => asset.id);
  await nextTick();
  assetTableRef.value?.clearSelection();
  for (const asset of assets.value) {
    if (failedIds.has(asset.id)) assetTableRef.value?.toggleRowSelection(asset, true);
  }
}

async function handleBulkEditUnknown() {
  const refreshed = await refreshAssetList();
  setActionMessage(
    t(refreshed ? "asset.bulkEditNetworkUnknown" : "asset.bulkEditNetworkRefreshFailed"),
    "error",
  );
}

watch(selectedAssetIds, (ids) => {
  if (!ids.length) assetTableRef.value?.clearSelection();
});

const activeTags = computed(() => tags.value.filter((item) => item.is_active));
const activeDeviceTypes = computed(() => deviceTypes.value.filter((item) => item.is_active));
const activeManufacturers = computed(() => manufacturers.value.filter((item) => item.is_active));
const activeDataCenters = computed(() => dataCenters.value.filter((item) => item.is_active !== false));

function mapLedgerDictionaryOption(item: Record<string, unknown>): SearchableSelectOption {
  return {
    value: String(item.id ?? ""),
    label: String(item.name ?? ""),
    secondary: String(item.code ?? ""),
    data: item,
  };
}

function mapLedgerTagOption(item: Record<string, unknown>): SearchableSelectOption {
  return {
    value: String(item.id ?? ""),
    label: String(item.name ?? ""),
    secondary: item.is_active === false ? t("status.inactive") : "",
    disabled: item.is_active === false,
    data: item,
  };
}

function mapLedgerDataCenterOption(item: Record<string, unknown>): SearchableSelectOption {
  return {
    value: String(item.id ?? ""),
    label: String(item.name ?? ""),
    secondary: String(item.address ?? ""),
    data: item,
  };
}

const selectedDeviceTypeOption = computed<SearchableSelectOption | null>(() => {
  const item = activeDeviceTypes.value.find((entry) => String(entry.id) === advancedFilters.deviceType);
  return item ? mapLedgerDictionaryOption(item as unknown as Record<string, unknown>) : null;
});
const selectedTagOptions = computed<SearchableSelectOption[]>(() => activeTags.value
  .filter((item) => advancedFilters.tag.includes(String(item.id)))
  .map((item) => mapLedgerTagOption(item as unknown as Record<string, unknown>)));
const selectedManufacturerOption = computed<SearchableSelectOption | null>(() => {
  const item = activeManufacturers.value.find((entry) => String(entry.id) === advancedFilters.manufacturer);
  return item ? mapLedgerDictionaryOption(item as unknown as Record<string, unknown>) : null;
});
const selectedDataCenterOption = computed<SearchableSelectOption | null>(() => {
  const item = activeDataCenters.value.find((entry) => String(entry.id) === advancedFilters.dataCenter);
  return item ? mapLedgerDataCenterOption(item as unknown as Record<string, unknown>) : null;
});
const hasAssetFilters = computed(() => Boolean(
  assetSearch.value.trim() ||
  assetFilters.archived ||
  assetFilters.status ||
  assetFilters.deviceType ||
  assetFilters.tag.length ||
  assetFilters.manufacturer ||
  assetFilters.model.trim() ||
  assetFilters.dataCenter ||
  assetFilters.warranty ||
  appliedCustomFilters.value.length,
));
const assetColumnMinWidths: Record<string, number> = {
  name: 165,
  device_type: 96,
  manufacturer: 104,
  status: 96,
  data_center: 120,
  server_room: 110,
  rack_code: 88,
  u_range: 80,
  assigned_person: 96,
  manufacturer_model: 120,
  serial_number: 130,
  maintenance_expiry_date: 128,
  maintenance_provider: 148,
};
const assetColumnWidths: Record<string, number> = { status: 90, manufacturer: 140 };

function assetColumnMinWidth(column: { key: string; width?: number }): number {
  return column.width || assetColumnMinWidths[column.key] || 120;
}

function assetSortFieldForColumn(columnKey: string) {
  return Object.prototype.hasOwnProperty.call(ASSET_SORT_FIELD_MAP, columnKey)
    ? columnKey as keyof typeof ASSET_SORT_FIELD_MAP
    : undefined;
}

function dynamicAssetValue(asset: Asset, columnKey: string): unknown {
  return asset.custom_values?.[columnKey.slice("custom:".length)];
}

function dynamicColumnDisabled(columnKey: string): boolean {
  return !visibleAssetColumns.value.includes(columnKey) &&
    visibleAssetColumns.value.filter((key) => key.startsWith("custom:")).length >= MAX_DYNAMIC_ASSET_COLUMNS;
}

function assetName(asset: Asset): string {
  const name = assetValue(asset, "name").trim();
  return name && name !== "—" ? name : asset.asset_no || t("asset.unlisted");
}

const staticAssetColumnLabelKeys: Record<string, string> = {
  name: "asset.identity",
  asset_no: "asset.code",
  device_type: "asset.deviceType",
  manufacturer: "asset.manufacturer",
  manufacturer_model: "asset.model",
  purpose: "asset.purpose",
  assigned_person: "asset.assignedPerson",
  status: "asset.status",
  serial_number: "asset.serialNumber",
  data_center: "location.dataCenter",
  server_room: "location.room",
  rack_code: "asset.rack",
  u_range: "asset.uPosition",
  business_ip: "asset.businessIp",
  management_ip: "asset.managementIp",
  oob_ip: "asset.oobIp",
  purchase_date: "asset.purchaseDate",
  supplier: "asset.supplier",
  purchase_order_no: "asset.purchaseOrder",
  depreciation_net_book_value: "asset.netBookValue",
  depreciation_accumulated_depreciation: "asset.accumulatedDepreciation",
  depreciation_status: "asset.depreciationStatus",
  maintenance_provider: "asset.maintenanceProvider",
  maintenance_expiry_date: "asset.maintenanceExpiry",
  notes: "common.notes",
};

function assetColumnLabel(column: { key: string; label: string }): string {
  const key = staticAssetColumnLabelKeys[column.key];
  return key ? t(key) : column.label;
}

const showAdvancedFilters = ref(false);
const advancedFilters = reactive({
  deviceType: "",
  tag: [] as string[],
  manufacturer: "",
  model: "",
  dataCenter: "",
  warranty: "",
});

const activeFilterCount = computed(() =>
  Number(Boolean(assetFilters.deviceType)) +
  Number(assetFilters.tag.length > 0) +
  Number(Boolean(assetFilters.manufacturer)) +
  Number(Boolean(assetFilters.model.trim())) +
  Number(Boolean(assetFilters.dataCenter)) +
  Number(Boolean(assetFilters.warranty)) +
  appliedCustomFilters.value.length,
);

const customFilterFields = computed(() => assetFilterCustomFieldSchema.value.filter((field) => field.is_active !== false && field.filterable));
const customFilterOperators = (filter: AssetCustomFilter): CustomFieldFilterOperator[] => {
  const field = customFilterFields.value.find((item) => item.key === filter.fieldKey);
  return field ? CUSTOM_FIELD_FILTER_OPERATORS[field.field_type] : ["contains", "eq"];
};
const customFieldForFilter = (filter: AssetCustomFilter) => customFilterFields.value.find((field) => field.key === filter.fieldKey);

function formatCustomFilterChipValue(field: ReturnType<typeof customFieldForFilter>, value: string): string {
  if (!field) return value;
  if (field.field_type === "boolean") {
    if (value === "true") return t("common.yes");
    if (value === "false") return t("common.no");
  }
  if (field.field_type === "select" || field.field_type === "multiselect") {
    const matched = (field.options || []).find((option) => option.value === value);
    if (matched) return matched.label;
  }
  return value;
}

function customFilterSelectOptions(filter: AssetCustomFilter) {
  const field = customFieldForFilter(filter);
  return (field?.options || []).filter((option) => option.is_active !== false);
}

const activeFilterChips = computed(() => {
  const chips: Array<{ key: string; label: string }> = [];
  if (assetSearch.value.trim()) chips.push({ key: "search", label: `${t("common.search")}：${assetSearch.value.trim()}` });
  if (assetFilters.deviceType) chips.push({ key: "deviceType", label: `${t("asset.deviceType")}：${activeDeviceTypes.value.find((item) => String(item.id) === assetFilters.deviceType)?.name || assetFilters.deviceType}` });
  if (assetFilters.tag.length) chips.push({ key: "tag", label: `${t("asset.tag")}：${activeTags.value.filter((item) => assetFilters.tag.includes(String(item.id))).map((item) => item.name).join(", ") || assetFilters.tag.join(", ")}` });
  if (assetFilters.manufacturer) chips.push({ key: "manufacturer", label: `${t("asset.manufacturer")}：${activeManufacturers.value.find((item) => String(item.id) === assetFilters.manufacturer)?.name || assetFilters.manufacturer}` });
  if (assetFilters.model.trim()) chips.push({ key: "model", label: `${t("asset.model")}：${assetFilters.model.trim()}` });
  if (assetFilters.dataCenter) chips.push({ key: "dataCenter", label: `${t("location.dataCenter")}：${activeDataCenters.value.find((item) => String(item.id) === assetFilters.dataCenter)?.name || assetFilters.dataCenter}` });
  if (assetFilters.warranty && !(assetFilters.warranty === "within_30_days" && !assetFilters.status && !assetFilters.archived)) {
    chips.push({ key: "warranty", label: `${t("asset.warranty")}：${t(`asset.${assetFilters.warranty}`)}` });
  }
  appliedCustomFilters.value.forEach((filter, index) => {
    const field = customFieldForFilter(filter);
    chips.push({
      key: `custom:${index}`,
      label: `${field?.name || filter.fieldKey} ${t(`asset.operator.${filter.operator}`)}：${formatCustomFilterChipValue(field, filter.value)}`,
    });
  });
  return chips;
});

async function removeFilterChip(key: string) {
  if (key === "search") assetSearch.value = "";
  else if (key === "status") assetFilters.status = "";
  else if (key === "deviceType") assetFilters.deviceType = "";
  else if (key === "tag") assetFilters.tag = [];
  else if (key === "manufacturer") assetFilters.manufacturer = "";
  else if (key === "model") assetFilters.model = "";
  else if (key === "dataCenter") assetFilters.dataCenter = "";
  else if (key === "warranty") assetFilters.warranty = "";
  else if (key.startsWith("custom:")) {
    const index = Number(key.slice("custom:".length));
    await context.applyAssetCustomFilters(appliedCustomFilters.value.filter((_filter, filterIndex) => filterIndex !== index));
    return;
  }
  await searchLedger();
}

function openAdvancedFilters() {
  advancedFilters.deviceType = assetFilters.deviceType;
  advancedFilters.tag = [...assetFilters.tag];
  advancedFilters.manufacturer = assetFilters.manufacturer;
  advancedFilters.model = assetFilters.model;
  advancedFilters.dataCenter = assetFilters.dataCenter;
  advancedFilters.warranty = assetFilters.warranty;
  draftCustomFilters.value = appliedCustomFilters.value.map((filter) => ({ ...filter }));
  showAdvancedFilters.value = true;
  if (!assetFilterCustomFieldSchema.value.length && !assetFilterCustomSchemaLoading.value) void retryAssetFilterCustomSchema();
}

function addCustomFilter() {
  if (draftCustomFilters.value.length >= MAX_DYNAMIC_ASSET_FILTERS) return;
  draftCustomFilters.value.push({ fieldKey: "", operator: "contains", value: "" });
}

function removeCustomFilter(index: number) {
  draftCustomFilters.value.splice(index, 1);
}

function updateCustomFilterField(filter: AssetCustomFilter) {
  const field = customFieldForFilter(filter);
  filter.operator = field ? defaultCustomFieldFilterOperator(field.field_type) : "contains";
  filter.value = "";
}

async function applyAdvancedFilters() {
  assetFilters.deviceType = advancedFilters.deviceType;
  assetFilters.tag = [...advancedFilters.tag];
  assetFilters.manufacturer = advancedFilters.manufacturer;
  assetFilters.model = advancedFilters.model.trim();
  assetFilters.dataCenter = advancedFilters.dataCenter;
  assetFilters.warranty = advancedFilters.warranty;
  await context.applyAssetCustomFilters(draftCustomFilters.value);
  showAdvancedFilters.value = false;
}

function clearAdvancedFilters() {
  advancedFilters.deviceType = "";
  advancedFilters.tag = [];
  advancedFilters.manufacturer = "";
  advancedFilters.model = "";
  advancedFilters.dataCenter = "";
  advancedFilters.warranty = "";
  draftCustomFilters.value = [];
}

function clearAssetSelection() {
  clearSelectedAssets();
}

function openSelectedQrDialog() {
  if (!selectedQrAssets.value.length) return;
  qrDialogAssets.value = [...selectedQrAssets.value];
  showQrDialog.value = true;
}

async function openAllQrDialog() {
  const allAssets = await loadAllAssetsForLabels();
  if (!allAssets?.length) return;
  qrDialogAssets.value = allAssets;
  showQrDialog.value = true;
}

function openBatchCreateDialog() {
  if (!can("assets.manage")) return;
  showBatchCreateDialog.value = true;
}

async function handleBatchCreateCompleted(response: import("../types").AssetBatchCreateResponse) {
  if (response.succeeded > 0) {
    await refreshAssetList();
  }
}

function openBatchCreatedLabels(createdAssets: Asset[]) {
  if (!createdAssets.length) return;
  qrDialogAssets.value = createdAssets;
  showQrDialog.value = true;
}
</script>

<template>
  <PageContainer class="infrix-page">
      <template #toolbar>
        <PageToolbar class="asset-ledger-toolbar">
          <template #search>
            <SearchField
              v-model="assetSearch"
              :placeholder="t('asset.ledgerSearchPlaceholder')"
              :aria-label="t('asset.ledgerSearchPlaceholder')"
              @search="searchLedger"
            />
          </template>
          <template #filters>
            <div class="page-toolbar__filter-group">
              <el-popover
                v-model:visible="savedViewsPopoverVisible"
                placement="bottom-start"
                :width="284"
                trigger="click"
              >
                <template #reference>
                  <el-button
                    class="ledger-view-trigger"
                    :class="{ 'is-filtered': Boolean(activeSavedView) || activeQuickStatus !== 'all' }"
                    :aria-label="t('asset.savedViews')"
                  >
                    <el-icon v-if="activeSavedView" class="ledger-view-trigger__icon" aria-hidden="true"><CollectionTag /></el-icon>
                    <span
                      v-else-if="activePresetView.dot"
                      class="ledger-view-dot"
                      :class="`is-${activePresetView.dot}`"
                      aria-hidden="true"
                    />
                    <span class="ledger-view-trigger__label">{{ activeViewTriggerLabel }}</span>
                    <el-icon class="el-icon--right" aria-hidden="true"><ArrowDown /></el-icon>
                  </el-button>
                </template>
                <div class="ledger-view-menu">
                  <div class="ledger-view-menu__section">
                    <div class="ledger-view-menu__title">{{ t('asset.presetViews') }}</div>
                    <div class="ledger-view-menu__list">
                      <button
                        v-for="pill in quickStatusPills"
                        :key="pill.key"
                        type="button"
                        class="ledger-view-menu__item"
                        :class="{ 'is-active': !activeSavedView && activeQuickStatus === pill.key }"
                        @click="selectQuickStatus(pill.key)"
                      >
                        <span class="ledger-view-menu__item-main">
                          <span
                            class="ledger-view-dot"
                            :class="pill.dot ? `is-${pill.dot}` : 'is-all'"
                            aria-hidden="true"
                          />
                          <span>{{ pill.label }}</span>
                        </span>
                        <el-icon v-if="!activeSavedView && activeQuickStatus === pill.key" class="ledger-view-menu__check" aria-hidden="true"><Check /></el-icon>
                      </button>
                    </div>
                  </div>
                  <div class="ledger-view-menu__section">
                    <div class="ledger-view-menu__title">{{ t('asset.myViews') }}</div>
                    <div v-if="savedViews.length" class="ledger-view-menu__list ledger-view-menu__list--saved">
                      <div
                        v-for="view in savedViews"
                        :key="view.id"
                        class="ledger-view-menu__saved-row"
                        :class="{ 'is-active': activeSavedView?.id === view.id }"
                      >
                        <button
                          type="button"
                          class="ledger-view-menu__saved-btn"
                          @click="applySavedView(view)"
                        >
                          <el-icon class="ledger-view-menu__saved-icon" aria-hidden="true"><CollectionTag /></el-icon>
                          <span class="ledger-view-menu__saved-name">{{ view.name }}</span>
                          <el-icon v-if="activeSavedView?.id === view.id" class="ledger-view-menu__check" aria-hidden="true"><Check /></el-icon>
                        </button>
                        <TableIconButton :icon="Delete" :label="t('common.delete')" type="danger" @click="deleteSavedView(view.id)" />
                      </div>
                    </div>
                    <p v-else class="ledger-saved-views__empty">{{ t('asset.savedViewsEmpty') }}</p>
                  </div>
                  <div class="ledger-view-menu__footer">
                    <div class="ledger-saved-views__create">
                      <el-input
                        ref="savedViewInputRef"
                        v-model="newViewName"
                        size="small"
                        maxlength="40"
                        :disabled="!hasAssetFilters"
                        :placeholder="hasAssetFilters ? t('asset.savedViewPlaceholder') : t('asset.savedViewNeedFilters')"
                        @keyup.enter="saveCurrentView"
                      />
                      <el-button
                        size="small"
                        type="primary"
                        :disabled="!hasAssetFilters || !newViewName.trim()"
                        @click="saveCurrentView"
                      >
                        {{ t('common.save') }}
                      </el-button>
                    </div>
                  </div>
                </div>
              </el-popover>
              <ToolbarIconButton
                :icon="Filter"
                :label="t('asset.moreFilters')"
                :badge="activeFilterCount"
                @click="openAdvancedFilters"
              />
            </div>
          </template>
          <template #actions>
            <div class="asset-ledger-action-group asset-ledger-action-group--view" role="group" :aria-label="t('asset.viewTools')">
                <el-popover placement="bottom" trigger="click" :width="256">
                  <template #reference>
                    <el-button
                      :icon="Operation"
                      :aria-label="t('asset.columnSettings')"
                    >{{ t('asset.columnSettings') }}</el-button>
                  </template>
                  <div class="ep-column-list">
                    <div class="asset-column-density-row">
                      <span class="asset-column-density-row__label">{{ t('asset.densityLabel') }}</span>
                      <div class="ledger-density-toggle" role="group" :aria-label="t('asset.densityLabel')">
                        <button
                          type="button"
                          class="ledger-density-btn"
                          :class="{ 'is-active': tableDensity === 'default' }"
                          :aria-pressed="tableDensity === 'default'"
                          @click="setTableDensity('default')"
                        >{{ t('asset.densityDefault') }}</button>
                        <button
                          type="button"
                          class="ledger-density-btn"
                          :class="{ 'is-active': tableDensity === 'small' }"
                          :aria-pressed="tableDensity === 'small'"
                          @click="setTableDensity('small')"
                        >{{ t('asset.densityCompact') }}</button>
                      </div>
                    </div>
                    <el-button link type="primary" @click="resetAssetColumns">{{ t('asset.restoreColumns') }}</el-button>
                    <div class="asset-column-section">
                      <div class="asset-column-section__title">{{ t('asset.basicFields') }}</div>
                      <el-checkbox v-for="column in assetColumnOptions" :key="column.key" :model-value="visibleAssetColumns.includes(column.key)" :disabled="column.required" :title="column.required ? t('asset.coreFieldFixed') : undefined" @change="toggleAssetColumn(column.key)">{{ assetColumnLabel(column) }}<span v-if="column.required" class="asset-ledger-column-fixed">{{ t('asset.coreFieldFixed') }}</span></el-checkbox>
                    </div>
                    <div class="asset-column-section">
                      <div class="asset-column-section__title">{{ t('asset.extendedFields') }}</div>
                      <div v-if="assetListCustomSchemaLoading" class="asset-column-section__state">{{ t('asset.loadingExtendedColumns') }}</div>
                      <div v-else-if="assetListCustomSchemaError" class="asset-column-section__state asset-column-section__state--error">
                        <span>{{ t('asset.extendedColumnsLoadFailed') }}</span>
                        <el-button link type="primary" @click="retryAssetListCustomSchema">{{ t('common.retry') }}</el-button>
                      </div>
                      <template v-else>
                        <el-checkbox v-for="column in assetDynamicColumnOptions" :key="column.key" :model-value="visibleAssetColumns.includes(column.key)" :disabled="dynamicColumnDisabled(column.key)" :title="[column.scopeLabel, column.field?.help_text].filter(Boolean).join(' · ') || undefined" @change="toggleAssetColumn(column.key)">
                          <span>{{ column.label }}</span>
                          <span v-if="column.scopeLabel" class="asset-column-option-scope">（{{ column.scopeLabel }}）</span>
                        </el-checkbox>
                        <div v-if="!assetDynamicColumnOptions.length" class="asset-column-section__state">{{ t('asset.noExtendedColumns') }}</div>
                      </template>
                    </div>
                  </div>
                </el-popover>
                <el-button
                  v-if="can('assets.export')"
                  :icon="Download"
                  :loading="exportingAssets"
                  :disabled="exportingAssets"
                  @click="openReportDialog('filtered')"
                >{{ t('asset.exportData') }}</el-button>
                <el-dropdown
                  v-if="can('assets.manage') || (can('assets.view') && assetCount)"
                  trigger="click"
                  placement="bottom-end"
                >
                  <el-button :loading="assetLabelPrintLoading">
                    {{ t('common.tools') }}
                    <el-icon class="el-icon--right"><ArrowDown /></el-icon>
                  </el-button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item v-if="can('assets.manage')" :icon="CopyDocument" @click="openBatchCreateDialog">
                        {{ t('assetBatchCreate.menuAction') }}
                      </el-dropdown-item>
                      <el-dropdown-item v-if="can('assets.manage')" :icon="Upload" @click="openImportDialog">
                        {{ t('common.import') }}
                      </el-dropdown-item>
                      <el-dropdown-item
                        v-if="can('assets.view') && assetCount"
                        :icon="Printer"
                        :disabled="assetLabelPrintLoading"
                        @click="openAllQrDialog"
                      >
                        {{ t('asset.printFilteredLabels', { count: assetCount }) }}
                      </el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
            </div>
          </template>
          <template v-if="can('assets.manage')" #primary>
            <el-button class="page-primary-action" type="primary" @click="openNewAssetModal">{{ t('asset.addAsset') }}</el-button>
          </template>
        </PageToolbar>
      </template>
      <PageContent surface>
        <div v-if="selectedAssetIds.length" class="asset-selection-bar" role="region" :aria-label="t('asset.batchActions')">
          <div class="asset-selection-bar__summary">
            <strong>{{ t('common.selectedItems', { count: selectedAssetIds.length }) }}</strong>
            <span>{{ t('asset.currentPageSelection') }}</span>
          </div>
          <div class="asset-selection-bar__actions">
            <el-tooltip
              :disabled="selectedAssetIds.length <= 100"
              :content="t('asset.batchLimitTooltip', { max: 100 })"
              placement="top"
            >
              <span class="asset-selection-bar__batch-group">
                <el-button v-if="can('assets.manage') && !assetFilters.archived" type="primary" plain :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving || selectedAssetIds.length > 100" @click="openBatchAssignment('assign')">{{ t('asset.batchAssignPerson') }}</el-button>
                <el-button v-if="can('assets.manage') && !assetFilters.archived" type="primary" plain :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving || selectedAssetIds.length > 100" @click="openBatchAssignment('transfer')">{{ t('asset.batchTransferPerson') }}</el-button>
                <el-button v-if="can('assets.manage') && !assetFilters.archived" type="primary" plain :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving || selectedAssetIds.length > 100" @click="openBatchAssignment('return')">{{ t('asset.batchReturnAsset') }}</el-button>
                <el-button v-if="can('assets.manage') && !assetFilters.archived" type="primary" plain :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving || selectedAssetIds.length > 100" @click="openBulkEdit">{{ t('asset.bulkEdit') }}</el-button>
              </span>
            </el-tooltip>
            <el-button :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving || !selectedQrAssets.length" @click="openSelectedQrDialog">{{ t('asset.printLabels') }}</el-button>
            <el-button v-if="can('assets.export')" :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving || exportingAssets || selectedAssetIds.length > 500" @click="openReportDialog('selected')">{{ t('assetReport.exportSelected') }}</el-button>
            <el-button v-if="can('faults.manage') && !assetFilters.archived && selectedAssetIds.length === 1" :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving" @click="registerFaultFromSelection">{{ t('asset.registerFault') }}</el-button>
            <el-button v-if="can('assets.manage') && !assetFilters.archived" type="danger" plain :loading="assetBatchDeleteSaving" :disabled="assetBatchAssignmentSaving" @click="deleteSelectedAssets">{{ t('asset.deleteAsset') }}</el-button>
            <el-button link :disabled="assetBatchDeleteSaving || assetBatchAssignmentSaving" @click="clearAssetSelection">{{ t('common.cancel') }}</el-button>
          </div>
        </div>
        <ActiveFilterBar
          :chips="activeFilterChips"
          @remove="removeFilterChip"
          @clear="resetAssetFilters"
        >
          <template v-if="hasAssetFilters && !activeSavedView" #actions>
            <el-button link type="primary" size="small" @click="openSaveViewPrompt">
              <el-icon aria-hidden="true"><CollectionTag /></el-icon>
              <span>{{ t('asset.saveAsView') }}</span>
            </el-button>
          </template>
        </ActiveFilterBar>
        <ResourceState :error="assetListError" @retry="searchLedger">
          <template #error="{ error }">
            <el-alert :title="t('common.dataLoadFailed')" :description="error" type="error" show-icon :closable="false" />
            <el-button link type="primary" @click="searchLedger">{{ t('common.retry') }}</el-button>
          </template>
          <PagedTable v-model:current-page="assetPage" v-model:page-size="assetPageSize" :total="assetCount" @update:current-page="changeAssetPage" @update:page-size="changeAssetPageSize">
          <el-table
            ref="assetTableRef"
            class="asset-ledger-table"
            :class="{ 'asset-ledger-table--clickable': can('assets.view') }"
            v-loading="assetListLoading"
            :data="assets"
            :size="tableDensity"
            :default-sort="assetTableDefaultSort"
            :row-class-name="assetRowClassName"
            row-key="id"
            @selection-change="handleElementAssetSelection"
            @sort-change="changeAssetSort"
            @row-click="handleAssetRowClick"
          >
            <template #empty>
              <span v-if="assetListLoading">{{ t('common.loadingData') }}</span>
              <el-empty v-else :image-size="56" :description="hasAssetFilters ? t('asset.noMatchingAssets') : t('asset.noAssetsShort')">
                <el-button v-if="hasAssetFilters" link type="primary" @click="resetAssetFilters">{{ t('common.clearFilters') }}</el-button>
                <div v-else-if="can('assets.manage') && !assetFilters.archived" class="empty-state-actions">
                  <el-button type="primary" size="small" @click="openNewAssetModal">{{ t('asset.addAsset') }}</el-button>
                  <el-button size="small" @click="openImportDialog">{{ t('common.import') }}</el-button>
                </div>
              </el-empty>
            </template>
            <el-table-column type="selection" width="44" />
            <el-table-column
              v-for="column in visibleAssetColumnOptions"
              :key="column.key"
              :label="assetColumnLabel(column)"
              :prop="column.key"
              :width="assetColumnWidths[column.key]"
              :min-width="assetColumnMinWidth(column)"
              :class-name="column.key === 'status' ? 'asset-ledger-status-cell' : undefined"
              :fixed="column.key === 'name' ? 'left' : undefined"
              :show-overflow-tooltip="column.key !== 'name' && !column.dynamic"
              :sortable="assetSortFieldForColumn(column.key) ? 'custom' : false"
            >
              <template #header><span>{{ assetColumnLabel(column) }}</span></template>
              <template #default="{ row }">
                <template v-if="column.key === 'name'">
                  <el-button link type="primary" class="asset-identity-cell" :aria-label="t('asset.viewAsset') + ' ' + assetName(row)" @click.stop="openAssetDetail(row.id)">
                    <span class="asset-identity-cell__name">{{ assetName(row) }}</span>
                  </el-button>
                </template>
                <StatusTag v-else-if="column.key === 'status'" size="small" :tone="statusTone(row.status)" :label="String(assetValue(row, column.key))" />
                <DynamicFieldDisplay v-else-if="column.dynamic && column.field" class="asset-ledger-dynamic-cell" :field="column.field" :value="dynamicAssetValue(row, column.key)" />
                <span v-else-if="column.key === 'asset_no'" class="asset-number-cell">{{ assetValue(row, column.key) }}</span>
                <span v-else-if="column.key === 'u_range'" class="asset-number-cell">{{ assetValue(row, column.key) }}</span>
                <span v-else>{{ assetValue(row, column.key) }}</span>
              </template>
            </el-table-column>
            <el-table-column v-if="can('assets.manage') || can('faults.manage')" :label="t('common.operation')" fixed="right" width="120">
              <template #default="{ row }">
                <div class="ep-table-actions">
                  <el-button v-if="row.archived_at && can('assets.manage')" link type="primary" @click="restoreAsset(row)">{{ t("asset.restoreAsset") }}</el-button>
                  <span v-else-if="row.archived_at">—</span>
                  <el-button-group v-else>
                    <TableIconButton v-if="can('assets.manage')" :icon="Edit" :label="t('common.edit')" type="primary" @click="openAssetEditor(row.id)" />
                    <TableIconButton v-if="can('assets.manage')" :icon="CopyDocument" :label="t('asset.cloneAsset')" @click="openAssetClone(row.id)" />
                    <el-dropdown trigger="click" placement="bottom-end" @command="(cmd: string) => handleRowCommand(row, cmd)">
                      <el-button class="table-icon-action" link :icon="MoreFilled" :aria-label="t('common.moreActions')" @click.stop />
                      <template #dropdown>
                        <el-dropdown-menu>
                          <el-dropdown-item v-if="can('assets.manage') && !row.assigned_person && row.status !== 'retired'" :icon="User" command="assign">
                            {{ t('asset.assignPerson') }}
                          </el-dropdown-item>
                          <el-dropdown-item v-if="can('assets.manage') && row.assigned_person && row.status !== 'retired'" :icon="Switch" command="transfer">
                            {{ t('asset.transferPerson') }}
                          </el-dropdown-item>
                          <el-dropdown-item v-if="can('assets.manage') && row.assigned_person && row.status !== 'retired'" :icon="RefreshLeft" command="return">
                            {{ t('asset.returnAsset') }}
                          </el-dropdown-item>
                          <el-dropdown-item v-if="can('faults.manage') && row.status !== 'retired'" :icon="Warning" command="fault">
                            {{ t('asset.registerFault') }}
                          </el-dropdown-item>
                          <el-dropdown-item v-if="can('assets.view')" :icon="Printer" command="qr">
                            {{ t('asset.printLabels') }}
                          </el-dropdown-item>
                          <el-dropdown-item v-if="can('assets.manage')" :icon="Delete" command="archive" divided class="infrix-dropdown-item--danger">
                            {{ t('asset.deleteAsset') }}
                          </el-dropdown-item>
                        </el-dropdown-menu>
                      </template>
                    </el-dropdown>
                  </el-button-group>
                </div>
              </template>
            </el-table-column>
          </el-table>
          </PagedTable>
        </ResourceState>
      </PageContent>
  </PageContainer>

  <el-drawer v-model="showAdvancedFilters" :title="t('asset.moreFilters')" size="min(420px, 94vw)" append-to-body>
    <div class="asset-filter-drawer">
      <el-form label-position="top">
        <el-form-item :label="t('asset.deviceType')">
          <SearchableSelect
            v-model="advancedFilters.deviceType"
            :request="context.request"
            endpoint="/device-types/"
            :map-option="mapLedgerDictionaryOption"
            :selected-option="selectedDeviceTypeOption"
            :base-query="{ is_active: true }"
            :placeholder="t('asset.deviceType')"
            :aria-label="t('asset.deviceType')"
            clearable
          />
        </el-form-item>
        <el-form-item :label="t('asset.tag')">
          <SearchableSelect
            v-model="advancedFilters.tag"
            :request="context.request"
            endpoint="/tags/"
            :map-option="mapLedgerTagOption"
            :selected-options="selectedTagOptions"
            :base-query="{ is_active: true }"
            :placeholder="t('asset.tag')"
            :aria-label="t('asset.tag')"
            multiple
            clearable
            collapse-tags
            :max-collapse-tags="2"
          />
        </el-form-item>
        <el-form-item :label="t('asset.manufacturer')">
          <SearchableSelect
            v-model="advancedFilters.manufacturer"
            :request="context.request"
            endpoint="/manufacturers/"
            :map-option="mapLedgerDictionaryOption"
            :selected-option="selectedManufacturerOption"
            :base-query="{ is_active: true }"
            :placeholder="t('asset.manufacturer')"
            :aria-label="t('asset.manufacturer')"
            clearable
          />
        </el-form-item>
        <el-form-item :label="t('asset.model')">
          <el-input v-model="advancedFilters.model" clearable :placeholder="t('asset.modelFilterPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('location.dataCenter')">
          <SearchableSelect
            v-model="advancedFilters.dataCenter"
            :request="context.request"
            endpoint="/data-centers/"
            :map-option="mapLedgerDataCenterOption"
            :selected-option="selectedDataCenterOption"
            :base-query="{ is_active: true }"
            :placeholder="t('location.dataCenter')"
            :aria-label="t('location.dataCenter')"
            clearable
          />
        </el-form-item>
        <el-form-item :label="t('asset.warranty')">
          <el-select v-model="advancedFilters.warranty" clearable class="asset-filter-drawer__control">
            <el-option :label="t('asset.within_30_days')" value="within_30_days" />
            <el-option :label="t('asset.expired')" value="expired" />
          </el-select>
        </el-form-item>
      </el-form>

      <section class="asset-filter-drawer__custom">
        <div class="asset-filter-drawer__section-heading">
          <h3>{{ t('asset.customFilters') }}</h3>
          <el-button link type="primary" :disabled="draftCustomFilters.length >= MAX_DYNAMIC_ASSET_FILTERS || !customFilterFields.length" @click="addCustomFilter">
            <el-icon aria-hidden="true"><Plus /></el-icon>{{ t('asset.addFilter') }}
          </el-button>
        </div>
        <el-alert v-if="assetFilterCustomSchemaError" :title="assetFilterCustomSchemaError" type="error" show-icon :closable="false">
          <template #default><el-button link type="danger" :loading="assetFilterCustomSchemaLoading" @click="retryAssetFilterCustomSchema">{{ t('common.retry') }}</el-button></template>
        </el-alert>
        <el-skeleton v-else-if="assetFilterCustomSchemaLoading" :rows="3" animated />
        <el-empty v-else-if="!customFilterFields.length" :image-size="48" :description="t('asset.noFilterFields')" />
        <div v-else class="asset-filter-drawer__custom-list">
          <div v-for="(filter, index) in draftCustomFilters" :key="`${index}-${filter.fieldKey}`" class="asset-filter-drawer__custom-row">
            <el-select v-model="filter.fieldKey" filterable :placeholder="t('asset.customField')" @change="updateCustomFilterField(filter)">
              <el-option v-for="field in customFilterFields" :key="field.key" :label="field.name" :value="field.key" />
            </el-select>
            <el-select v-model="filter.operator" :aria-label="t('asset.filterOperator')">
              <el-option v-for="operator in customFilterOperators(filter)" :key="operator" :label="t(`asset.operator.${operator}`)" :value="operator" />
            </el-select>
            <el-select
              v-if="customFieldForFilter(filter)?.field_type === 'boolean'"
              v-model="filter.value"
              clearable
              value-on-clear=""
              :placeholder="t('asset.filterValue')"
            >
              <el-option :label="t('common.yes')" value="true" />
              <el-option :label="t('common.no')" value="false" />
            </el-select>
            <el-date-picker
              v-else-if="customFieldForFilter(filter)?.field_type === 'date'"
              v-model="filter.value"
              type="date"
              value-format="YYYY-MM-DD"
              :format="systemDatePickerFormat()"
              clearable
              value-on-clear=""
              :placeholder="t('asset.filterValue')"
            />
            <el-select
              v-else-if="['select', 'multiselect'].includes(customFieldForFilter(filter)?.field_type || '')"
              v-model="filter.value"
              filterable
              clearable
              value-on-clear=""
              :placeholder="t('asset.filterValue')"
            >
              <el-option
                v-for="opt in customFilterSelectOptions(filter)"
                :key="opt.value"
                :label="opt.label"
                :value="opt.value"
              />
            </el-select>
            <el-input v-else v-model="filter.value" clearable :placeholder="t('asset.filterValue')" @keyup.enter="applyAdvancedFilters" />
            <el-button text type="danger" :aria-label="t('common.delete')" @click="removeCustomFilter(index)"><el-icon><Delete /></el-icon></el-button>
          </div>
        </div>
      </section>
    </div>
    <template #footer>
      <div class="asset-filter-drawer__footer">
        <el-button @click="clearAdvancedFilters">{{ t('asset.clearAdvancedFilters') }}</el-button>
        <el-button @click="showAdvancedFilters = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="applyAdvancedFilters">{{ t('asset.applyFilters') }}</el-button>
      </div>
    </template>
  </el-drawer>

  <ActionDialogShell
    v-model="showAssetBatchDeleteResult"
    :title="t('asset.deleteResult')"
    :description="t('asset.deleteResultDescription')"
    size="medium"
    :close-disabled="assetBatchDeleteSaving"
    @close="closeAssetBatchDeleteResult"
  >
    <section v-if="assetBatchDeleteResult" class="action-dialog__result">
      <el-alert
        type="warning"
        :closable="false"
        :title="t('asset.deleteSummary', { succeeded: assetBatchDeleteResult.succeeded, failed: assetBatchDeleteResult.failed })"
      />
      <el-table v-if="assetBatchDeleteFailures.length" :data="assetBatchDeleteFailures" table-layout="fixed" class="batch-result-table">
        <el-table-column prop="asset_no" :label="t('asset.code')" min-width="180" />
        <el-table-column prop="reason" :label="t('asset.failedReason')" min-width="300" show-overflow-tooltip />
      </el-table>
    </section>
    <template #footer>
      <el-button :disabled="assetBatchDeleteSaving" @click="closeAssetBatchDeleteResult">{{ t('common.close') }}</el-button>
    </template>
  </ActionDialogShell>

  <ActionDialogShell
    v-model="showBatchAssignmentDialog"
    :title="batchAssignmentTitle"
    :description="t('asset.batchAssignmentDescription', { count: activeAssignmentAssetIds.length })"
    size="medium"
    :pending="assetBatchAssignmentSaving"
    :close-disabled="assetBatchAssignmentSaving"
    @close="closeBatchAssignment"
  >
    <el-alert
      v-if="assetBatchAssignmentError"
      :title="t('asset.batchAssignmentFailed')"
      :description="assetBatchAssignmentError"
      type="error"
      :closable="false"
      show-icon
      class="action-dialog__alert"
    />
    <dl class="asset-batch-assignment__summary">
      <div>
        <dt>{{ t('asset.batchAssignmentSelected') }}</dt>
        <dd>
          <div class="asset-batch-assignment__asset-list">
            <el-tag v-for="asset in assignmentAssetsForDialog" :key="asset.id" type="info">
              {{ asset.asset_no || `ID ${asset.id}` }}
            </el-tag>
          </div>
        </dd>
      </div>
    </dl>
    <el-form label-position="top" @submit.prevent="submitBatchAssignment">
      <el-alert
        v-if="!batchAssignmentRequiresPerson"
        type="info"
        :closable="false"
        show-icon
        :title="t('asset.batchReturnHint')"
        class="action-dialog__alert"
      />
      <el-form-item
        v-else
        :label="t('asset.batchAssignmentTarget')"
        required
        :error="batchAssignmentFormError"
      >
        <SearchableSelect
          :model-value="batchAssignmentTargetPersonId"
          :request="context.request"
          endpoint="/people/"
          :map-option="mapPerson"
          :base-query="{ is_active: true }"
          :placeholder="t('asset.selectPerson')"
          :aria-label="t('asset.batchAssignmentTarget')"
          @update:model-value="handleBatchPersonUpdate"
        />
      </el-form-item>
      <el-form-item :label="t('asset.batchAssignmentReason')">
        <el-input
          v-model="batchAssignmentReason"
          type="textarea"
          :rows="3"
          maxlength="2000"
          show-word-limit
          :placeholder="t('common.reason')"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button :disabled="assetBatchAssignmentSaving" @click="closeBatchAssignment">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="assetBatchAssignmentSaving" :disabled="!batchAssignmentCanSubmit" @click="submitBatchAssignment">
        {{ batchAssignmentSubmitLabel }}
      </el-button>
    </template>
  </ActionDialogShell>

  <ActionDialogShell
    v-model="showAssetBatchAssignmentResult"
    :title="t('asset.batchAssignmentResult')"
    :description="t('asset.batchAssignmentResultDescription')"
    size="medium"
    :close-disabled="assetBatchAssignmentSaving"
    @close="closeAssetBatchAssignmentResult"
  >
    <section v-if="assetBatchAssignmentResult" class="action-dialog__result">
      <el-alert
        :type="assetBatchAssignmentResult.failed ? 'warning' : 'success'"
        :closable="false"
        :title="t('asset.batchAssignmentSummary', { succeeded: assetBatchAssignmentResult.succeeded, failed: assetBatchAssignmentResult.failed })"
      />
      <el-table v-if="assetBatchAssignmentFailures.length" :data="assetBatchAssignmentFailures" table-layout="fixed" class="batch-result-table">
        <el-table-column prop="asset_no" :label="t('asset.batchAssignmentResultAsset')" min-width="180" />
        <el-table-column prop="reason" :label="t('asset.batchAssignmentResultReason')" min-width="300" show-overflow-tooltip />
      </el-table>
    </section>
    <template #footer>
      <el-button :disabled="assetBatchAssignmentSaving" @click="closeAssetBatchAssignmentResult">{{ t('common.close') }}</el-button>
    </template>
  </ActionDialogShell>
  <BulkEditAssetDialog
    v-model="showBulkEditDialog"
    :selected-assets="selectedAssetsForBatch"
    :request="context.request"
    :can="can"
    @completed="handleBulkEditCompleted"
    @unknown="handleBulkEditUnknown"
  />
  <AssetQrDialog v-model="showQrDialog" :assets="qrDialogAssets" />
  <AssetBatchCreateDialog
    v-model="showBatchCreateDialog"
    :request="context.request"
    @completed="handleBatchCreateCompleted"
    @print-labels="openBatchCreatedLabels"
  />
  <AssetCustomReportDialog
    v-if="can('assets.export')"
    :key="context.currentAccountId?.value"
    v-model="showReportDialog"
    :account-id="context.currentAccountId?.value"
    :request="context.request"
    :exporting="exportingAssets"
    :total-filtered-count="assetCount"
    :selected-asset-ids="selectedAssetIds"
    :visible-ledger-columns="visibleAssetColumns"
    :initial-scope="reportDialogScope"
    :run-export="exportAssets"
  />
</template>

<style scoped>
.ledger-view-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 210px;
}

.ledger-view-trigger.is-filtered {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}

.ledger-view-trigger__icon {
  flex: 0 0 auto;
  font-size: 14px;
}

.ledger-view-trigger__label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ledger-view-dot {
  flex: 0 0 auto;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.ledger-view-dot.is-all { background: var(--el-border-color-darker); }
.ledger-view-dot.is-success { background: var(--el-color-success); }
.ledger-view-dot.is-primary { background: var(--el-color-primary); }
.ledger-view-dot.is-warning { background: var(--el-color-warning); }
.ledger-view-dot.is-info { background: #8b5cf6; }
.ledger-view-dot.is-neutral { background: var(--el-text-color-placeholder); }
.ledger-view-dot.is-danger { background: var(--el-color-danger); }

.ledger-view-menu {
  display: grid;
  gap: 10px;
}

.ledger-view-menu__section {
  display: grid;
  gap: 4px;
}

.ledger-view-menu__title {
  padding: 0 6px;
  font-size: 11px;
  font-weight: 600;
  color: var(--el-text-color-secondary);
}

.ledger-view-menu__list {
  display: grid;
  gap: 2px;
}

.ledger-view-menu__list--saved {
  max-height: 168px;
  overflow-y: auto;
}

.ledger-view-menu__item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 6px 8px;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--el-text-color-regular);
  font: inherit;
  font-size: var(--font-size-xs);
  line-height: 18px;
  text-align: left;
  cursor: pointer;
}

.ledger-view-menu__item:hover {
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
}

.ledger-view-menu__item.is-active {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-weight: 600;
}

.ledger-view-menu__item-main {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.ledger-view-menu__check {
  flex: 0 0 auto;
  color: var(--el-color-primary);
  font-size: 13px;
}

.ledger-view-menu__saved-row {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 2px 4px 2px 0;
  border-radius: var(--radius-sm);
}

.ledger-view-menu__saved-row:hover {
  background: var(--el-fill-color-light);
}

.ledger-view-menu__saved-row.is-active {
  background: var(--el-color-primary-light-9);
}

.ledger-view-menu__saved-btn {
  display: flex;
  flex: 1 1 auto;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 4px 6px 4px 8px;
  border: 0;
  background: transparent;
  color: var(--el-text-color-regular);
  font: inherit;
  font-size: var(--font-size-xs);
  line-height: 18px;
  text-align: left;
  cursor: pointer;
}

.ledger-view-menu__saved-row.is-active .ledger-view-menu__saved-btn {
  color: var(--el-color-primary);
  font-weight: 600;
}

.ledger-view-menu__saved-icon {
  flex: 0 0 auto;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.ledger-view-menu__saved-row.is-active .ledger-view-menu__saved-icon {
  color: var(--el-color-primary);
}

.ledger-view-menu__saved-name {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ledger-view-menu__footer {
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.ledger-saved-views__create {
  display: flex;
  gap: 6px;
}

.ledger-saved-views__empty {
  margin: 2px 6px;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
}

.asset-column-density-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.asset-column-density-row__label {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-secondary);
}

.ledger-density-toggle {
  display: inline-flex;
  padding: 2px;
  border-radius: var(--radius-sm);
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
}

.ledger-density-btn {
  padding: 2px 8px;
  border: 0;
  border-radius: 3px;
  background: transparent;
  color: var(--el-text-color-secondary);
  font: inherit;
  font-size: var(--font-size-xs);
  line-height: 18px;
  cursor: pointer;
}

.ledger-density-btn.is-active {
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}

:deep(.asset-ledger-table--clickable .el-table__body tr) {
  cursor: pointer;
}

.asset-selection-bar__batch-group {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 8px;
}

.empty-state-actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
</style>
