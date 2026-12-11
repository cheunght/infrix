<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { formatSystemDateTime, systemDatePickerFormat } from "../system-settings";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { CopyDocument, Delete, Download, Edit, Filter, MoreFilled, Operation, Switch, Tickets, TopRight, Upload } from "@element-plus/icons-vue";
import PagedTable from "./PagedTable.vue";
import SearchField from "./SearchField.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import ResourceState from "./ResourceState.vue";
import ActionDialogShell from "./ActionDialogShell.vue";
import FieldHelp from "./FieldHelp.vue";
import FormDialogShell from "./FormDialogShell.vue";
import StatusTag from "./StatusTag.vue";
import ActiveFilterBar, { type ActiveFilterChip } from "./ActiveFilterBar.vue";
import TableIconButton from "./TableIconButton.vue";
import ToolbarIconButton from "./page/ToolbarIconButton.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";
import type { DataCenter, DictionaryItem, ServerRoom, SparePart, SparePartCategory, SpareStock, SpareTransaction } from "../types";
import type { SpareContext } from "../page-context";
import type { StockOperationType } from "../types";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../form-validation";
import {
  SPARE_UNIT_OPTIONS,
  STOCK_OPERATION_OPTIONS,
  STOCK_SOURCE_OPERATION_VALUES,
  STOCK_TARGET_OPERATION_VALUES,
  spareUnitLabel,
  stockOperationTone,
} from "../business-enums";

const props = defineProps<{ context: SpareContext }>();
const { t } = useI18n();
const context = props.context;
const {
  can, spareParts, sparePartCount, sparePage, sparePageSize, spareSearch, spareCategory, spareManufacturer, spareCategories,
  spareListDataCenter, spareListRoom, spareRooms, sparePartForm, editingSparePart, showSparePartModal,
  sparePartFormError, sparePartFormErrors,
  spareSaving, deletingSparePartId, spareListLoading, spareListError,
  exportingSpares,
  openSparePartModal, saveSparePart, deleteSparePart, searchSpareParts,
  resetSpareFilters, retrySpareList, changeSparePage, changeSparePageSize, exportSpareParts, exportSpareTransactions,
  openSpareOperation, spareOperationType, spareOperationForm, showSpareOperationModal,
  spareOperationSaving, spareOperationError, spareOperationFormErrors, spareOperationCurrentQuantity, spareOperationLocationLabel, spareOperationLocationLocked,
  saveSpareOperation, spareOperationLabel, dataCenters, manufacturers,
  stockLocations, stockLocationLoadingByPart, stockLocationErrorByPart, stockLocationTotalsByPart,
  stockLocationLoadedByPart, loadStockLocations: loadStockLocationsInContext, transactionRows, transactionCount,
  spareTransactionFilters,
  transactionPage, transactionPageSize, transactionLoading, transactionError, loadTransactions: loadTransactionsInContext,
  changeTransactionPage: changeTransactionPageInContext, changeTransactionPageSize: changeTransactionPageSizeInContext,
} = context;

function mapDictionary(item: Record<string, unknown>): SearchableSelectOption {
  const value = item as unknown as DictionaryItem;
  return { value: String(value.id), label: value.name, secondary: value.code || "", disabled: value.is_active === false, data: value };
}

function mapCategory(item: Record<string, unknown>): SearchableSelectOption {
  const value = item as unknown as SparePartCategory;
  return { value: String(value.id), label: value.name, secondary: value.code || "", disabled: value.is_active === false, data: value };
}

const canManageSpareCatalog = computed(
  () => can("spares.manage") && (context.hasGlobalWrite ? context.hasGlobalWrite() : true),
);
const isSpareOutOfStock = (part: { total_quantity?: number | null }) =>
  part.total_quantity != null && part.total_quantity <= 0;

function mapDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const value = item as unknown as DataCenter;
  return { value: String(value.id), label: value.name, secondary: value.address || "", disabled: value.is_active === false, data: value };
}

function mapRoom(item: Record<string, unknown>): SearchableSelectOption {
  const value = item as unknown as ServerRoom;
  return { value: String(value.id), label: value.name, secondary: value.data_center_name || "", disabled: value.is_active === false, data: value };
}

function optionFrom<T extends { id: number }>(rows: T[], id: string, mapper: (item: Record<string, unknown>) => SearchableSelectOption) {
  const row = rows.find((item) => String(item.id) === id);
  return row ? mapper(row as unknown as Record<string, unknown>) : null;
}

const manufacturerOptions = computed(() => {
  const currentId = String(sparePartForm.value.manufacturer || "");
  return (manufacturers.value as DictionaryItem[]).filter((item) => item.is_active || String(item.id) === currentId);
});
const activeSpareCategories = computed(() => {
  const currentId = String(sparePartForm.value.category || "");
  return (spareCategories.value as SparePartCategory[]).filter((item) => item.is_active || String(item.id) === currentId);
});
const activeDataCenters = computed(() => (dataCenters.value as DataCenter[]).filter((item) => item.is_active));
const selectedCategoryOption = computed(() => optionFrom(spareCategories.value as SparePartCategory[], sparePartForm.value.category, mapCategory));
const selectedManufacturerOption = computed(() => optionFrom(manufacturers.value as DictionaryItem[], sparePartForm.value.manufacturer, mapDictionary));
const selectedInitialDataCenterOption = computed(() => optionFrom(dataCenters.value as DataCenter[], sparePartForm.value.initial_data_center, mapDataCenter));
const selectedInitialRoomOption = computed(() => optionFrom(spareRooms.value as ServerRoom[], sparePartForm.value.initial_server_room, mapRoom));
const selectedSourceDataCenterOption = computed(() => optionFrom(dataCenters.value as DataCenter[], spareOperationForm.value.source_data_center, mapDataCenter));
const selectedSourceRoomOption = computed(() => optionFrom(spareRooms.value as ServerRoom[], spareOperationForm.value.source_server_room, mapRoom));
const selectedTargetDataCenterOption = computed(() => optionFrom(dataCenters.value as DataCenter[], spareOperationForm.value.target_data_center, mapDataCenter));
const selectedTargetRoomOption = computed(() => optionFrom(spareRooms.value as ServerRoom[], spareOperationForm.value.target_server_room, mapRoom));
const hasSpareFilters = computed(() => Boolean(
  spareSearch.value.trim() || spareCategory.value || spareManufacturer.value || spareListDataCenter.value || spareListRoom.value,
));
const activeSpareFilterCount = computed(() =>
  Number(Boolean(spareCategory.value)) +
  Number(Boolean(spareManufacturer.value)) +
  Number(Boolean(spareListDataCenter.value)) +
  Number(Boolean(spareListRoom.value)),
);
const filterLabelMap = reactive({ category: "", manufacturer: "", dataCenter: "", room: "" });
const filterDraftLabelMap = reactive({ category: "", manufacturer: "", dataCenter: "", room: "" });
const activeSpareFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (spareCategory.value) {
    const item = (spareCategories.value as SparePartCategory[]).find((row) => String(row.id) === spareCategory.value);
    chips.push({ key: "category", label: `${t("spare.spareType")}: ${filterLabelMap.category || item?.name || spareCategory.value}` });
  }
  if (spareManufacturer.value) {
    const item = (manufacturers.value as DictionaryItem[]).find((row) => String(row.id) === spareManufacturer.value);
    chips.push({ key: "manufacturer", label: `${t("asset.manufacturer")}: ${filterLabelMap.manufacturer || item?.name || spareManufacturer.value}` });
  }
  if (spareListDataCenter.value) {
    const item = (dataCenters.value as DataCenter[]).find((row) => String(row.id) === spareListDataCenter.value);
    chips.push({ key: "dataCenter", label: `${t("common.dataCenter")}: ${filterLabelMap.dataCenter || item?.name || spareListDataCenter.value}` });
  }
  if (spareListRoom.value) {
    const item = (spareRooms.value as ServerRoom[]).find((row) => String(row.id) === spareListRoom.value);
    chips.push({ key: "room", label: `${t("common.room")}: ${filterLabelMap.room || item?.name || spareListRoom.value}` });
  }
  return chips;
});

function pickSpareFilterOption(
  field: "category" | "manufacturer" | "dataCenter" | "room",
  option: SearchableSelectOption | SearchableSelectOption[] | null,
) {
  const selected = Array.isArray(option) ? option[0] : option;
  filterDraftLabelMap[field] = selected?.label || "";
  if (field === "dataCenter") {
    spareFilterDraft.room = "";
    filterDraftLabelMap.room = "";
  }
}

function removeSpareFilterChip(key: string) {
  if (key === "category") {
    spareCategory.value = "";
    filterLabelMap.category = "";
  } else if (key === "manufacturer") {
    spareManufacturer.value = "";
    filterLabelMap.manufacturer = "";
  } else if (key === "dataCenter") {
    spareListDataCenter.value = "";
    spareListRoom.value = "";
    filterLabelMap.dataCenter = "";
    filterLabelMap.room = "";
  } else if (key === "room") {
    spareListRoom.value = "";
    filterLabelMap.room = "";
  }
  searchSpareParts();
}

function handleResetSpareFilters() {
  filterLabelMap.category = "";
  filterLabelMap.manufacturer = "";
  filterLabelMap.dataCenter = "";
  filterLabelMap.room = "";
  resetSpareFilters();
}

function spareSecondaryMeta(row: SparePart): string {
  return [row.category_name, row.model].filter(Boolean).join(" · ");
}

async function copySpareCode(code: string) {
  const value = String(code || "").trim();
  if (!value) return;
  try {
    await navigator.clipboard.writeText(value);
    ElMessage.success(t("common.copied"));
  } catch {
    ElMessage.error(t("common.copyFailed"));
  }
}

function handleSpareRowCommand(row: SparePart, command: string) {
  if (command === "edit") openSparePartModal(row);
  else if (command === "transfer") openSpareOperation(row, "transfer");
  else if (command === "adjustment") openSpareOperation(row, "adjustment");
  else if (command === "scrap") openSpareOperation(row, "scrap");
  else if (command === "delete") deleteSparePart(row);
}
const selectedFilterCategoryOption = computed(() => optionFrom(spareCategories.value as SparePartCategory[], spareFilterDraft.category, mapCategory));
const selectedFilterManufacturerOption = computed(() => optionFrom(manufacturers.value as DictionaryItem[], spareFilterDraft.manufacturer, mapDictionary));
const selectedFilterDataCenterOption = computed(() => optionFrom(dataCenters.value as DataCenter[], spareFilterDraft.dataCenter, mapDataCenter));
const selectedFilterRoomOption = computed(() => optionFrom(spareRooms.value as ServerRoom[], spareFilterDraft.room, mapRoom));
const transactionDateRange = computed<[string, string] | null>({
  get() {
    if (!spareTransactionFilters.value.start && !spareTransactionFilters.value.end) return null;
    return [spareTransactionFilters.value.start, spareTransactionFilters.value.end];
  },
  set(value) {
    spareTransactionFilters.value.start = value?.[0] || "";
    spareTransactionFilters.value.end = value?.[1] || "";
    applyTransactionFilters();
  },
});
const transactionEmpty = computed(() => !transactionLoading.value && !transactionError.value && transactionRows.value.length === 0);

const expandedRows = ref<number[]>([]);
const transactionDrawerOpen = ref(false);
const transactionPart = ref<SparePart | null>(null);
const showSpareFilters = ref(false);
const spareFilterDraft = reactive({ category: "", manufacturer: "", dataCenter: "", room: "" });
const sparePartFormRef = ref<FormInstance>();
const sparePartRules = computed<FormRules>(() => ({
  code: [{ required: true, whitespace: true, message: t("validation.required", { field: t("spare.spareCode") }), trigger: "blur" }],
  name: [{ required: true, whitespace: true, message: t("validation.required", { field: t("spare.spareName") }), trigger: "blur" }],
  category: [{ required: true, message: t("validation.selectRequired", { field: t("spare.spareType") }), trigger: "change" }],
  unit: [{ required: true, message: t("validation.selectRequired", { field: t("spare.unit") }), trigger: "change" }],
  initial_data_center: [{
    validator: (_rule, value, callback) => {
      if (Number(sparePartForm.value.initial_quantity || 0) > 0 && !value) {
        callback(new Error(t("validation.selectRequired", { field: t("spare.initialDataCenter") })));
        return;
      }
      callback();
    },
    trigger: "change",
  }],
}));

const selectedOperation = computed<StockOperationType>(() => spareOperationType.value || "inbound");
const selectedPart = computed(() => transactionPart.value);
const spareUnitLocked = computed(() => Boolean(editingSparePart.value?.has_stock_movements));
const operationPart = computed(() => (spareParts.value as SparePart[]).find((item) => String(item.id) === String(spareOperationForm.value.part)) || null);
const operationCurrentQuantity = computed(() => {
  if (spareOperationCurrentQuantity.value !== null) return Number(spareOperationCurrentQuantity.value);
  return Number(operationPart.value?.total_quantity ?? 0);
});
const operationInventoryLabel = computed(() => {
  const part = operationPart.value;
  if (!part) return t("common.notAvailable");
  return `${operationCurrentQuantity.value} ${spareUnitLabel(part.unit)}`;
});
const adjustmentQuantityValue = computed<number | null>({
  get() {
    const raw = spareOperationForm.value.adjustment_quantity;
    if (raw === "" || raw === null || raw === undefined) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  },
  set(value) {
    spareOperationForm.value.adjustment_quantity = value == null ? "" : String(value);
  },
});
const operationQuantityValue = computed<number | null>({
  get() {
    const raw = spareOperationForm.value.quantity;
    if (raw === "" || raw === null || raw === undefined) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  },
  set(value) {
    spareOperationForm.value.quantity = value == null ? "" : String(value);
  },
});
const showSourceLocation = computed(() => STOCK_SOURCE_OPERATION_VALUES.includes(selectedOperation.value));
const showTargetLocation = computed(() => STOCK_TARGET_OPERATION_VALUES.includes(selectedOperation.value) && selectedOperation.value !== "initial");
const showQuantity = computed(() => selectedOperation.value !== "adjustment");
const sourceLocationLocked = computed(() => spareOperationLocationLocked.value && showSourceLocation.value);
const targetLocationLocked = computed(() => spareOperationLocationLocked.value && showTargetLocation.value && selectedOperation.value !== "transfer");
const operationMax = computed(() => {
  if (STOCK_SOURCE_OPERATION_VALUES.includes(selectedOperation.value) && spareOperationCurrentQuantity.value !== null) {
    return Math.max(0, Number(spareOperationCurrentQuantity.value));
  }
  return undefined;
});
const operationQuantityHelp = computed(() => operationMax.value === undefined ? "" : t("spare.maxOperation", { count: operationMax.value }));
const adjustmentMin = computed(() => -Math.max(0, operationCurrentQuantity.value));
const adjustmentAfterQuantity = computed(() => operationCurrentQuantity.value + Number(adjustmentQuantityValue.value ?? 0));
const adjustmentQuantityHelp = computed(() => t("spare.adjustmentPositive"));

function formatAdjustmentQuantity(value: string) {
  const normalized = String(value ?? "").replace(/^\+/, "");
  return normalized && Number(normalized) > 0 ? `+${normalized}` : normalized;
}

function parseAdjustmentQuantity(value: string) {
  return value.replace(/^\+/, "");
}

const operationCannotOperate = computed(() => {
  if (STOCK_SOURCE_OPERATION_VALUES.includes(selectedOperation.value)) return operationMax.value === 0;
  if (selectedOperation.value === "adjustment") {
    const delta = adjustmentQuantityValue.value;
    return delta === null || !Number.isInteger(delta) || delta === 0 || adjustmentAfterQuantity.value < 0;
  }
  return false;
});
const operationWarningTitle = computed(() => {
  if (selectedOperation.value === "adjustment") {
    const delta = adjustmentQuantityValue.value;
    if (delta === null) return t("spare.enterAdjustment");
    if (!Number.isInteger(delta)) return t("spare.integerAdjustment");
    if (delta === 0) return t("spare.zeroAdjustment");
    if (adjustmentAfterQuantity.value < 0) return t("spare.negativeStock");
  }
  return t("spare.operationUnavailable");
});

function roomsFor(dataCenterId: string) {
  return (spareRooms.value as ServerRoom[]).filter((room) => String(room.data_center) === String(dataCenterId) && room.is_active);
}
function locationLabel(dataCenterName?: string | null, roomName?: string | null) {
  if (!dataCenterName) return t("common.notAvailable");
  return roomName ? `${dataCenterName} / ${roomName}` : `${dataCenterName} (${t("spare.centerStock")})`;
}
function stockLocationLabel(stock: SpareStock) { return locationLabel(stock.data_center_name, stock.server_room_name); }
function transactionQuantityLabel(row: SpareTransaction) {
  const delta = row.quantity_delta;
  return `${delta > 0 ? "+" : ""}${delta} ${spareUnitLabel(row.unit)}`;
}
function transactionDateTime(value: string) {
  return value ? formatSystemDateTime(value) || t("common.notAvailable") : t("common.notAvailable");
}
function applyTransactionFilters() {
  transactionPage.value = 1;
  if (transactionPart.value) void loadTransactions();
}
function resetTransactionFilters() {
  spareTransactionFilters.value.operation_type = "";
  spareTransactionFilters.value.start = "";
  spareTransactionFilters.value.end = "";
  applyTransactionFilters();
}
function stocksFor(part: SparePart) { return stockLocations.value[part.id] || []; }
function stockLocationRetry(partId: number) { void loadStockLocationsInContext(partId); }
async function loadStockLocations(partId: number) { await loadStockLocationsInContext(partId); }
async function handleExpandChange(row: SparePart, rows: SparePart[]) {
  expandedRows.value = rows.map((item) => item.id);
  if (rows.some((item) => item.id === row.id) && !stockLocationLoadedByPart.value[row.id]) await loadStockLocations(row.id);
}
function openLocationOperation(part: SparePart, operation: StockOperationType, stock: SpareStock) {
  openSpareOperation(part, operation, { data_center: stock.data_center, server_room: stock.server_room, quantity: stock.quantity, label: stockLocationLabel(stock) });
}
function onInitialDataCenterChange() { sparePartForm.value.initial_server_room = ""; }
function onOperationSourceCenterChange() { spareOperationForm.value.source_server_room = ""; }
function onOperationTargetCenterChange() { spareOperationForm.value.target_server_room = ""; }
function openSpareFilters() {
  spareFilterDraft.category = spareCategory.value;
  spareFilterDraft.manufacturer = spareManufacturer.value;
  spareFilterDraft.dataCenter = spareListDataCenter.value;
  spareFilterDraft.room = spareListRoom.value;
  filterDraftLabelMap.category = filterLabelMap.category;
  filterDraftLabelMap.manufacturer = filterLabelMap.manufacturer;
  filterDraftLabelMap.dataCenter = filterLabelMap.dataCenter;
  filterDraftLabelMap.room = filterLabelMap.room;
  showSpareFilters.value = true;
}
function clearSpareFilterDraft() {
  spareFilterDraft.category = "";
  spareFilterDraft.manufacturer = "";
  spareFilterDraft.dataCenter = "";
  spareFilterDraft.room = "";
  filterDraftLabelMap.category = "";
  filterDraftLabelMap.manufacturer = "";
  filterDraftLabelMap.dataCenter = "";
  filterDraftLabelMap.room = "";
}
function clearSpareFilterRoomIfNeeded() {
  if (!spareFilterDraft.dataCenter || !spareFilterDraft.room) return;
  const room = (spareRooms.value as ServerRoom[]).find((item) => String(item.id) === spareFilterDraft.room);
  if (room && String(room.data_center) !== spareFilterDraft.dataCenter) {
    spareFilterDraft.room = "";
    filterDraftLabelMap.room = "";
  }
}
function applySpareFilters() {
  clearSpareFilterRoomIfNeeded();
  spareCategory.value = spareFilterDraft.category;
  spareManufacturer.value = spareFilterDraft.manufacturer;
  spareListDataCenter.value = spareFilterDraft.dataCenter;
  spareListRoom.value = spareFilterDraft.room;
  filterLabelMap.category = spareFilterDraft.category ? filterDraftLabelMap.category : "";
  filterLabelMap.manufacturer = spareFilterDraft.manufacturer ? filterDraftLabelMap.manufacturer : "";
  filterLabelMap.dataCenter = spareFilterDraft.dataCenter ? filterDraftLabelMap.dataCenter : "";
  filterLabelMap.room = spareFilterDraft.room ? filterDraftLabelMap.room : "";
  searchSpareParts();
  showSpareFilters.value = false;
}
async function loadTransactions() {
  if (transactionPart.value) await loadTransactionsInContext(transactionPart.value.id);
}
function openTransactionDrawer(part: SparePart) {
  transactionPart.value = part;
  transactionRows.value = [];
  transactionCount.value = 0;
  transactionPage.value = 1;
  spareTransactionFilters.value = { part: String(part.id), operation_type: "", start: "", end: "" };
  transactionDrawerOpen.value = true;
  void loadTransactions();
}
function retryTransactions() { void loadTransactions(); }
function changeTransactionPage(page: number) {
  if (transactionPart.value) changeTransactionPageInContext(page, transactionPart.value.id);
}
function changeTransactionPageSize(size: number) {
  if (transactionPart.value) changeTransactionPageSizeInContext(size, transactionPart.value.id);
}
function refreshExpandedPart() {
  expandedRows.value.forEach((partId) => loadStockLocations(partId));
  if (transactionDrawerOpen.value) void loadTransactions();
}
async function handleSaveSparePart() {
  if (!(await validateFormAndScroll(sparePartFormRef.value))) return;
  await saveSparePart();
}
function handleSparePartModalOpened() { nextTick(() => sparePartFormRef.value?.clearValidate()); }
const sparePartDialogGuard = useUnsavedDialogGuard({
  visible: showSparePartModal,
  saving: spareSaving,
  snapshot: () => JSON.stringify(sparePartForm.value),
  resetOn: [() => editingSparePart.value?.id],
});
watch(showSpareOperationModal, (open, wasOpen) => { if (!open && wasOpen) refreshExpandedPart(); });
</script>

<template>
  <div class="infrix-page spare-page">
    <PageContainer>
      <template #toolbar>
        <PageToolbar>
          <template #search>
            <SearchField v-model="spareSearch" :placeholder="t('spare.listSearchPlaceholder')" :aria-label="t('spare.listSearchPlaceholder')" :loading="spareListLoading" @search="searchSpareParts" />
          </template>
          <template #filters>
            <ToolbarIconButton :icon="Filter" :label="t('asset.moreFilters')" :badge="activeSpareFilterCount" @click="openSpareFilters" />
          </template>
          <template v-if="can('spares.export')" #actions>
            <el-button
              v-if="can('spares.export')"
              :icon="Download"
              :aria-label="t('asset.exportData')"
              :loading="exportingSpares"
              :disabled="exportingSpares"
              @click="exportSpareParts"
            >{{ t('asset.exportData') }}</el-button>
          </template>
          <template v-if="canManageSpareCatalog" #primary>
            <el-button v-if="canManageSpareCatalog" class="page-primary-action" type="primary" @click="openSparePartModal()">{{ t('spare.addSpare') }}</el-button>
          </template>
        </PageToolbar>
      </template>
      <PageContent surface class="spare-list-content">
        <ActiveFilterBar
          :chips="activeSpareFilterChips"
          @remove="removeSpareFilterChip"
          @clear="handleResetSpareFilters"
        />
        <ResourceState :error="spareListError" @retry="retrySpareList">
          <template #error="{ error }">
            <el-alert :title="t('common.dataLoadFailed')" :description="error" type="error" show-icon :closable="false" />
            <el-button link type="primary" :loading="spareListLoading" @click="retrySpareList">{{ t('common.retry') }}</el-button>
          </template>
          <PagedTable v-model:current-page="sparePage" v-model:page-size="sparePageSize" :total="sparePartCount" @update:current-page="changeSparePage" @update:page-size="changeSparePageSize">
          <el-table class="spare-table" table-layout="fixed" v-loading="spareListLoading" :data="spareParts" row-key="id" @expand-change="handleExpandChange">
            <template #empty>
              <span v-if="spareListLoading">{{ t('common.loadingData') }}</span>
              <el-empty v-else :image-size="56" :description="hasSpareFilters ? t('spare.noMatchingSpares') : t('spare.noSpares')">
                <el-button v-if="hasSpareFilters" link type="primary" @click="handleResetSpareFilters">{{ t('common.clearFilters') }}</el-button>
                <el-button v-else-if="canManageSpareCatalog" type="primary" size="small" @click="openSparePartModal()">{{ t('spare.addSpare') }}</el-button>
              </el-empty>
            </template>
            <el-table-column type="expand" width="46">
              <template #default="{ row }">
                <div class="spare-location-panel">
                  <div class="spare-location-header"><strong>{{ t('spare.stockLocation') }}</strong></div>
                  <el-skeleton v-if="stockLocationLoadingByPart[row.id]" :rows="2" animated />
                  <div v-else-if="stockLocationErrorByPart[row.id]" class="spare-inline-error" role="alert"><span>{{ t('spare.stockLocationLoadFailed') }}: {{ stockLocationErrorByPart[row.id] }}</span><el-button link type="primary" @click="stockLocationRetry(row.id)">{{ t('common.retry') }}</el-button></div>
                  <div v-else-if="stockLocationLoadedByPart[row.id] && stocksFor(row).length" class="spare-location-list">
                    <div v-for="stock in stocksFor(row)" :key="stock.id" class="spare-location-row">
                      <div class="spare-location-main"><strong>{{ stockLocationLabel(stock) }}</strong><span class="form-hint">{{ t('spare.updatedAt') }}: {{ stock.updated_at ? (formatSystemDateTime(stock.updated_at) || t('common.notAvailable')) : t('common.notAvailable') }}</span></div>
                      <el-tag :type="stock.quantity > 0 ? 'success' : 'info'" class="spare-location-quantity">{{ stock.quantity }} {{ spareUnitLabel(row.unit) }}</el-tag>
                      <div class="ep-table-actions">
                        <TableIconButton :icon="Tickets" :label="t('spare.viewTransactions')" type="primary" @click="openTransactionDrawer(row)" />
                        <el-dropdown v-if="can('spares.manage')" trigger="click" placement="bottom-end">
                          <el-button link :icon="MoreFilled" :aria-label="t('common.more')" :title="t('common.more')" @click.stop />
                          <template #dropdown>
                            <el-dropdown-menu>
                              <el-dropdown-item @click="openLocationOperation(row, 'inbound', stock)">{{ t('spare.inbound') }}</el-dropdown-item>
                              <el-dropdown-item :disabled="stock.quantity <= 0" @click="openLocationOperation(row, 'outbound', stock)">{{ t('spare.outbound') }}</el-dropdown-item>
                              <el-dropdown-item @click="openLocationOperation(row, 'transfer', stock)">{{ t('spare.transfer') }}</el-dropdown-item>
                              <el-dropdown-item @click="openLocationOperation(row, 'adjustment', stock)">{{ t('spare.adjustStock') }}</el-dropdown-item>
                              <el-dropdown-item class="infrix-dropdown-item--danger" :disabled="stock.quantity <= 0" @click="openLocationOperation(row, 'scrap', stock)">{{ t('spare.scrap') }}</el-dropdown-item>
                            </el-dropdown-menu>
                          </template>
                        </el-dropdown>
                      </div>
                    </div>
                    <div v-if="(stockLocationTotalsByPart[row.id] || 0) > stocksFor(row).length" class="spare-location-total-hint">{{ t('spare.currentLocations', { shown: stocksFor(row).length, total: stockLocationTotalsByPart[row.id] }) }}</div>
                  </div>
                  <el-empty v-else-if="stockLocationLoadedByPart[row.id]" :image-size="48" :description="t('spare.noStockLocations')"><TableIconButton v-if="can('spares.manage')" :icon="Upload" :label="t('spare.registerInbound')" type="primary" @click="openSpareOperation(row, 'inbound')" /></el-empty>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('spare.listName')" min-width="240">
              <template #default="{ row }">
                <div class="spare-identity-cell">
                  <el-button link type="primary" class="spare-identity-cell__name" @click="openTransactionDrawer(row)">
                    {{ row.name }}
                  </el-button>
                  <div class="spare-identity-cell__meta">
                    <code v-if="row.code" class="spare-code-pill">{{ row.code }}</code>
                    <span v-if="spareSecondaryMeta(row)">{{ spareSecondaryMeta(row) }}</span>
                  </div>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('spare.manufacturer')" min-width="130" show-overflow-tooltip>
              <template #default="{ row }">{{ row.manufacturer_name || t('common.notAvailable') }}</template>
            </el-table-column>
            <el-table-column :label="t('spare.storageLocation')" min-width="180" show-overflow-tooltip>
              <template #default="{ row }">{{ row.storage_location || t('common.notAvailable') }}</template>
            </el-table-column>
            <el-table-column :label="t('spare.globalStockQuantity')" width="150" align="center">
              <template #default="{ row }">
                <div class="spare-stock-cell">
                  <div class="spare-stock-cell__top">
                    <strong>{{ row.total_quantity == null ? t('dataScope.notAuthorized') : `${row.total_quantity} ${spareUnitLabel(row.unit)}` }}</strong>
                    <StatusTag v-if="row.is_low_stock" size="small" tone="warning" :label="t('spare.lowStock')" />
                  </div>
                  <span v-if="row.safety_stock > 0" class="spare-stock-cell__safety">
                    {{ t('spare.safetyStock') }} {{ row.safety_stock }}
                  </span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('common.operation')" fixed="right" width="148">
              <template #default="{ row }">
                <div class="ep-table-actions">
                  <el-button-group>
                    <TableIconButton
                      v-if="can('spares.manage')"
                      :icon="Upload"
                      :label="t('spare.inbound')"
                      type="primary"
                      :disabled="deletingSparePartId === row.id"
                      @click="openSpareOperation(row, 'inbound')"
                    />
                    <TableIconButton
                      v-if="can('spares.manage')"
                      :icon="TopRight"
                      :label="isSpareOutOfStock(row) ? t('spare.outOfStock') : t('spare.outbound')"
                      :disabled="deletingSparePartId === row.id || isSpareOutOfStock(row)"
                      @click="openSpareOperation(row, 'outbound')"
                    />
                    <TableIconButton
                      :icon="Tickets"
                      :label="t('spare.viewTransactions')"
                      @click="openTransactionDrawer(row)"
                    />
                  </el-button-group>
                  <el-dropdown
                    v-if="can('spares.manage')"
                    trigger="click"
                    placement="bottom-end"
                    @command="handleSpareRowCommand(row, $event)"
                  >
                    <el-button link :icon="MoreFilled" :aria-label="t('common.more')" :title="t('common.more')" :disabled="deletingSparePartId === row.id" @click.stop />
                    <template #dropdown>
                      <el-dropdown-menu>
                        <el-dropdown-item v-if="canManageSpareCatalog" command="edit" :icon="Edit">{{ t('common.edit') }}</el-dropdown-item>
                        <el-dropdown-item command="transfer" :icon="Switch">{{ t('spare.transfer') }}</el-dropdown-item>
                        <el-dropdown-item command="adjustment" :icon="Operation">{{ t('spare.adjustStock') }}</el-dropdown-item>
                        <el-dropdown-item command="scrap" :disabled="isSpareOutOfStock(row)" class="infrix-dropdown-item--danger">{{ t('spare.scrap') }}</el-dropdown-item>
                        <el-dropdown-item v-if="canManageSpareCatalog" command="delete" :icon="Delete" divided class="infrix-dropdown-item--danger">{{ t('common.delete') }}</el-dropdown-item>
                      </el-dropdown-menu>
                    </template>
                  </el-dropdown>
                </div>
              </template>
            </el-table-column>
          </el-table>
          </PagedTable>
        </ResourceState>
      </PageContent>
    </PageContainer>

    <el-drawer v-model="showSpareFilters" :title="t('asset.moreFilters')" size="min(360px, 94vw)" append-to-body>
      <el-form label-position="top">
        <el-form-item :label="t('spare.spareType')">
          <SearchableSelect
            v-model="spareFilterDraft.category"
            :request="context.request"
            endpoint="/spare-part-categories/"
            :map-option="mapCategory"
            :selected-option="selectedFilterCategoryOption"
            :base-query="{ is_active: 'all' }"
            :placeholder="t('spare.spareType')"
            clearable
            @select="pickSpareFilterOption('category', $event)"
          />
        </el-form-item>
        <el-form-item :label="t('spare.manufacturer')">
          <SearchableSelect
            v-model="spareFilterDraft.manufacturer"
            :request="context.request"
            endpoint="/manufacturers/"
            :map-option="mapDictionary"
            :selected-option="selectedFilterManufacturerOption"
            :base-query="{ is_active: 'all' }"
            :placeholder="t('spare.manufacturer')"
            clearable
            @select="pickSpareFilterOption('manufacturer', $event)"
          />
        </el-form-item>
        <el-form-item :label="t('common.dataCenter')">
          <SearchableSelect
            v-model="spareFilterDraft.dataCenter"
            :request="context.request"
            endpoint="/data-centers/"
            :map-option="mapDataCenter"
            :selected-option="selectedFilterDataCenterOption"
            :base-query="{ is_active: 'all' }"
            :placeholder="t('common.dataCenter')"
            clearable
            @select="pickSpareFilterOption('dataCenter', $event)"
          />
        </el-form-item>
        <el-form-item :label="t('common.room')">
          <SearchableSelect
            v-model="spareFilterDraft.room"
            :request="context.request"
            endpoint="/server-rooms/"
            :map-option="mapRoom"
            :selected-option="selectedFilterRoomOption"
            :base-query="{ data_center: spareFilterDraft.dataCenter, is_active: 'all' }"
            :placeholder="t('common.room')"
            clearable
            @select="pickSpareFilterOption('room', $event)"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <div class="page-filter-drawer__footer">
          <el-button @click="clearSpareFilterDraft">{{ t('common.clearFilters') }}</el-button>
          <el-button @click="showSpareFilters = false">{{ t('common.cancel') }}</el-button>
          <el-button type="primary" @click="applySpareFilters">{{ t('asset.applyFilters') }}</el-button>
        </div>
      </template>
    </el-drawer>

    <FormDialogShell
      v-model="showSparePartModal"
      :title="editingSparePart ? t('spare.editSpare') : t('spare.addSpare')"
      size="large"
      :saving="spareSaving"
      :error="sparePartFormError"
      :close-on-click-modal="false"
      :close-on-press-escape="!spareSaving"
      :show-close="!spareSaving"
      :close-disabled="spareSaving"
      :confirm-close="sparePartDialogGuard.confirmClose"
      @open="handleSparePartModalOpened"
    >
      <el-form ref="sparePartFormRef" class="dialog-grid-form" :model="sparePartForm" :rules="sparePartRules" label-position="top" @submit.prevent="handleSaveSparePart">
        <section class="form-dialog__section">
          <h3 class="form-dialog__section-title">{{ t('spare.basicInfo') }}</h3>
          <div class="dialog-grid-form__grid">
            <el-form-item :label="t('spare.spareCode')" prop="code" :error="sparePartFormErrors.code"><el-input v-model="sparePartForm.code" :disabled="Boolean(editingSparePart)" :placeholder="t('validation.required', { field: t('spare.spareCode') })" /></el-form-item>
            <el-form-item :label="t('spare.spareName')" prop="name" :error="sparePartFormErrors.name"><el-input v-model="sparePartForm.name" /></el-form-item>
            <el-form-item :label="t('spare.spareType')" prop="category" :error="sparePartFormErrors.category"><SearchableSelect v-model="sparePartForm.category" :request="context.request" endpoint="/spare-part-categories/" :map-option="mapCategory" :selected-option="selectedCategoryOption" :base-query="{ is_active: true }" :placeholder="t('validation.selectRequired', { field: t('spare.spareType') })" /></el-form-item>
            <el-form-item :label="t('spare.manufacturer')" prop="manufacturer" :error="sparePartFormErrors.manufacturer"><SearchableSelect v-model="sparePartForm.manufacturer" :request="context.request" endpoint="/manufacturers/" :map-option="mapDictionary" :selected-option="selectedManufacturerOption" :base-query="{ is_active: true }" clearable :placeholder="t('spare.unlinkedManufacturer')" /></el-form-item>
            <el-form-item :label="t('asset.model')" prop="model" :error="sparePartFormErrors.model"><el-input v-model="sparePartForm.model" /></el-form-item>
            <el-form-item :label="t('spare.specification')" prop="specification" :error="sparePartFormErrors.specification"><el-input v-model="sparePartForm.specification" /></el-form-item>
            <el-form-item :label="t('spare.unit')" prop="unit" :error="sparePartFormErrors.unit">
              <el-select v-model="sparePartForm.unit" :placeholder="t('validation.selectRequired', { field: t('spare.unit') })" :disabled="spareUnitLocked">
                <el-option v-for="unit in SPARE_UNIT_OPTIONS" :key="unit.value" :label="spareUnitLabel(unit.value)" :value="unit.value" />
              </el-select>
              <FieldHelp v-if="spareUnitLocked" :text="t('spare.unitLocked')" />
            </el-form-item>
          </div>
        </section>
        <section class="form-dialog__section">
          <h3 class="form-dialog__section-title">{{ t('spare.stockInfo') }}</h3>
          <div class="dialog-grid-form__grid">
            <el-form-item v-if="!editingSparePart" :label="t('spare.initialStock')" prop="initial_quantity" :error="sparePartFormErrors.initial_quantity"><el-input-number v-model="sparePartForm.initial_quantity" :min="0" :step="1" :value-on-clear="null" :aria-label="t('spare.initialStock')"><template #suffix>{{ spareUnitLabel(sparePartForm.unit) }}</template></el-input-number><FieldHelp :text="t('spare.initialStockHint')" /></el-form-item>
            <el-form-item v-else :label="t('spare.currentStock')"><el-input :model-value="`${sparePartForm.current_quantity} ${spareUnitLabel(sparePartForm.unit)}`" disabled /></el-form-item>
            <el-form-item :label="t('spare.safetyStock')" prop="safety_stock" :error="sparePartFormErrors.safety_stock"><el-input-number v-model="sparePartForm.safety_stock" :min="0" :step="1" :value-on-clear="null" :aria-label="t('spare.safetyStock')"><template #suffix>{{ spareUnitLabel(sparePartForm.unit) }}</template></el-input-number><FieldHelp :text="t('spare.safetyStockHint')" /></el-form-item>
            <el-form-item v-if="!editingSparePart && Number(sparePartForm.initial_quantity || 0) > 0" :label="t('spare.initialDataCenter')" prop="initial_data_center" required :error="sparePartFormErrors.initial_data_center"><SearchableSelect v-model="sparePartForm.initial_data_center" :request="context.request" endpoint="/data-centers/" :map-option="mapDataCenter" :selected-option="selectedInitialDataCenterOption" :base-query="{ is_active: true }" :placeholder="t('validation.selectRequired', { field: t('spare.initialDataCenter') })" @select="onInitialDataCenterChange" /></el-form-item>
            <el-form-item v-if="!editingSparePart && Number(sparePartForm.initial_quantity || 0) > 0" :label="t('spare.initialRoom')" prop="initial_server_room" :error="sparePartFormErrors.initial_server_room"><SearchableSelect v-model="sparePartForm.initial_server_room" :request="context.request" endpoint="/server-rooms/" :map-option="mapRoom" :selected-option="selectedInitialRoomOption" :base-query="{ data_center: sparePartForm.initial_data_center, is_active: true }" :placeholder="t('spare.centerStock')" clearable /></el-form-item>
            <el-form-item class="dialog-grid-form__field--full" :label="t('spare.storageLocation')" prop="storage_location" :error="sparePartFormErrors.storage_location"><el-input v-model="sparePartForm.storage_location" :placeholder="t('spare.storageLocationPlaceholder')" /></el-form-item>
          </div>
        </section>
        <section class="form-dialog__section">
          <h3 class="form-dialog__section-title">{{ t('spare.otherInfo') }}</h3>
          <div class="dialog-grid-form__grid">
            <el-form-item class="dialog-grid-form__field--full" :label="t('common.notes')" prop="notes" :error="sparePartFormErrors.notes"><el-input v-model="sparePartForm.notes" type="textarea" :rows="2" /></el-form-item>
          </div>
        </section>
      </el-form>
      <template #footer>
        <el-button :disabled="spareSaving" @click="sparePartDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="spareSaving" :disabled="spareSaving" @click="handleSaveSparePart">{{ editingSparePart ? t('common.save') : t('common.create') }}</el-button>
      </template>
    </FormDialogShell>

    <ActionDialogShell
      v-model="showSpareOperationModal"
      :title="`${spareOperationLabel(spareOperationType)}${t('spare.stockQuantity')}`"
      size="medium"
      :pending="spareOperationSaving"
      :error="spareOperationError"
      :close-disabled="spareOperationSaving"
    >
      <el-form :model="spareOperationForm" label-position="top" @submit.prevent="saveSpareOperation">
        <el-alert v-if="operationPart && selectedOperation !== 'adjustment'" class="spare-operation-context" type="info" :closable="false">{{ t('spare.currentInventory', { inventory: operationInventoryLabel }) }}<span v-if="spareOperationLocationLabel"> · {{ t('spare.currentStockLocation', { location: spareOperationLocationLabel }) }}</span></el-alert>
        <el-form-item :label="t('spare.spareName')" prop="part" :error="spareOperationFormErrors.part"><el-input :model-value="operationPart?.name || t('common.notAvailable')" disabled /></el-form-item>
        <el-form-item v-if="selectedOperation === 'adjustment'" :label="t('spare.currentStock')">
          <el-input :model-value="operationInventoryLabel" disabled />
        </el-form-item>
        <el-form-item v-if="selectedOperation === 'adjustment'" :label="t('spare.adjustmentQuantity')" prop="adjustment_quantity" required :error="spareOperationFormErrors.adjustment_quantity">
          <el-input-number v-model="adjustmentQuantityValue" :min="adjustmentMin" :step="1" :precision="0" :value-on-clear="null" :formatter="formatAdjustmentQuantity" :parser="parseAdjustmentQuantity" :aria-label="t('spare.adjustmentQuantity')">
            <template #suffix>{{ operationPart ? spareUnitLabel(operationPart.unit) : '' }}</template>
          </el-input-number>
          <FieldHelp :text="adjustmentQuantityHelp" />
        </el-form-item>
        <el-form-item v-if="selectedOperation === 'adjustment'" :label="t('spare.afterAdjustment')">
          <el-input :model-value="`${adjustmentAfterQuantity} ${operationPart ? spareUnitLabel(operationPart.unit) : ''}`" disabled />
        </el-form-item>
        <el-form-item v-if="showQuantity" :label="t('spare.operationQuantity')" prop="quantity" required :error="spareOperationFormErrors.quantity">
          <el-input-number
            v-model="operationQuantityValue"
            :min="1"
            :max="operationMax"
            :step="1"
            :precision="0"
            :value-on-clear="null"
            :aria-label="t('spare.operationQuantity')"
          >
            <template #suffix>{{ operationPart ? spareUnitLabel(operationPart.unit) : '' }}</template>
          </el-input-number>
          <FieldHelp v-if="operationQuantityHelp" :text="operationQuantityHelp" />
        </el-form-item>
        <div v-if="showSourceLocation" class="form-grid"><el-form-item :label="t('spare.sourceDataCenter')" prop="source_data_center" required :error="spareOperationFormErrors.source_data_center"><SearchableSelect v-model="spareOperationForm.source_data_center" :request="context.request" endpoint="/data-centers/" :map-option="mapDataCenter" :selected-option="selectedSourceDataCenterOption" :base-query="{ is_active: true }" :disabled="sourceLocationLocked" :placeholder="t('common.select')" @select="onOperationSourceCenterChange" /></el-form-item><el-form-item :label="t('spare.sourceRoom')" prop="source_server_room" :error="spareOperationFormErrors.source_server_room"><SearchableSelect v-model="spareOperationForm.source_server_room" :request="context.request" endpoint="/server-rooms/" :map-option="mapRoom" :selected-option="selectedSourceRoomOption" :base-query="{ data_center: spareOperationForm.source_data_center, is_active: true }" :disabled="sourceLocationLocked" :placeholder="t('spare.centerStock')" clearable /></el-form-item></div>
        <div v-if="showTargetLocation" class="form-grid"><el-form-item :label="selectedOperation === 'adjustment' ? t('spare.inventoryDataCenter') : t('spare.targetDataCenter')" prop="target_data_center" required :error="spareOperationFormErrors.target_data_center"><SearchableSelect v-model="spareOperationForm.target_data_center" :request="context.request" endpoint="/data-centers/" :map-option="mapDataCenter" :selected-option="selectedTargetDataCenterOption" :base-query="{ is_active: true }" :disabled="targetLocationLocked" :placeholder="t('common.select')" @select="onOperationTargetCenterChange" /></el-form-item><el-form-item :label="selectedOperation === 'adjustment' ? t('spare.inventoryRoom') : t('spare.targetRoom')" prop="target_server_room" :error="spareOperationFormErrors.target_server_room"><SearchableSelect v-model="spareOperationForm.target_server_room" :request="context.request" endpoint="/server-rooms/" :map-option="mapRoom" :selected-option="selectedTargetRoomOption" :base-query="{ data_center: spareOperationForm.target_data_center, is_active: true }" :disabled="targetLocationLocked" :placeholder="t('spare.centerStock')" clearable /></el-form-item></div>
        <el-alert v-if="operationCannotOperate" class="spare-operation-context" type="warning" :closable="false" :title="operationWarningTitle" /><div class="form-grid"><el-form-item :label="t('spare.referencePurpose')" prop="reference" :error="spareOperationFormErrors.reference"><el-input v-model="spareOperationForm.reference" /></el-form-item><el-form-item :label="t('common.notes')" prop="notes" :error="spareOperationFormErrors.notes"><el-input v-model="spareOperationForm.notes" /></el-form-item></div>
      </el-form>
      <template #footer><el-button :disabled="spareOperationSaving" @click="showSpareOperationModal = false">{{ t('common.cancel') }}</el-button><el-button type="primary" :disabled="operationCannotOperate || spareOperationSaving" :loading="spareOperationSaving" @click="saveSpareOperation">{{ t('spare.saveTransaction') }}</el-button></template>
    </ActionDialogShell>

    <el-drawer v-model="transactionDrawerOpen" :title="t('spare.transactionTitle')" size="min(720px, 94vw)" append-to-body destroy-on-close>
      <div v-if="selectedPart" class="spare-transaction-drawer-title">
        <div class="spare-transaction-drawer-identity">
          <strong>{{ selectedPart.name }}</strong>
          <div class="spare-transaction-drawer-meta">
            <button
              v-if="selectedPart.code"
              type="button"
              class="spare-copy-chip"
              :title="t('common.copyValue', { value: selectedPart.code })"
              @click="copySpareCode(selectedPart.code)"
            >
              <span>{{ selectedPart.code }}</span>
              <el-icon aria-hidden="true"><CopyDocument /></el-icon>
            </button>
            <span class="form-hint">{{ selectedPart.category_name }} · {{ spareUnitLabel(selectedPart.unit) }}</span>
          </div>
        </div>
        <div class="spare-transaction-drawer-actions">
          <el-button v-if="can('spares.manage')" size="small" type="primary" plain :icon="Upload" @click="openSpareOperation(selectedPart, 'inbound')">{{ t('spare.inbound') }}</el-button>
          <el-button v-if="can('spares.manage')" size="small" :icon="TopRight" :disabled="isSpareOutOfStock(selectedPart)" @click="openSpareOperation(selectedPart, 'outbound')">{{ t('spare.outbound') }}</el-button>
          <el-button v-if="can('spares.export')" size="small" :icon="Download" :loading="exportingSpares" :disabled="exportingSpares" @click="exportSpareTransactions(selectedPart.id)">{{ t('spare.exportTransactions') }}</el-button>
        </div>
      </div>
      <div v-if="selectedPart" class="spare-detail-summary">
        <div><span>{{ t('spare.spareCode') }}</span><strong>{{ selectedPart.code }}</strong></div>
        <div><span>{{ t('spare.spareType') }}</span><strong>{{ selectedPart.category_name }}</strong></div>
        <div><span>{{ t('spare.manufacturer') }}</span><strong>{{ selectedPart.manufacturer_name || t('spare.unlinkedManufacturer') }}</strong></div>
        <div><span>{{ t('asset.model') }}</span><strong>{{ selectedPart.model || t('common.notAvailable') }}</strong></div>
        <div><span>{{ t('spare.specification') }}</span><strong>{{ selectedPart.specification || t('common.notAvailable') }}</strong></div>
        <div><span>{{ t('spare.currentStock') }}</span><strong>{{ selectedPart.total_quantity == null ? t('dataScope.notAuthorized') : `${selectedPart.total_quantity} ${spareUnitLabel(selectedPart.unit)}` }}</strong></div>
        <div><span>{{ t('spare.safetyStock') }}</span><strong>{{ selectedPart.safety_stock }} {{ spareUnitLabel(selectedPart.unit) }}</strong></div>
        <div><span>{{ t('spare.storageLocation') }}</span><strong>{{ selectedPart.storage_location || t('common.notAvailable') }}</strong></div>
        <div class="spare-detail-summary__notes"><span>{{ t('common.notes') }}</span><strong>{{ selectedPart.notes || t('common.notAvailable') }}</strong></div>
      </div>
      <div class="spare-transaction-filters">
        <el-select v-model="spareTransactionFilters.operation_type" class="spare-transaction-type-filter" :placeholder="t('spare.allStockTypes')" clearable @change="applyTransactionFilters">
          <el-option :label="t('spare.allStockTypes')" value="" />
          <el-option v-for="option in STOCK_OPERATION_OPTIONS" :key="option.value" :label="spareOperationLabel(option.value)" :value="option.value" />
        </el-select>
        <el-date-picker v-model="transactionDateRange" class="spare-transaction-date-filter" type="daterange" :format="systemDatePickerFormat()" value-format="YYYY-MM-DD" :start-placeholder="t('spare.startDate')" :end-placeholder="t('spare.endDate')" :range-separator="t('spare.to')" clearable />
        <el-button v-if="spareTransactionFilters.operation_type || spareTransactionFilters.start || spareTransactionFilters.end" link type="primary" @click="resetTransactionFilters">{{ t('common.reset') }}</el-button>
      </div>
      <ResourceState :loading="transactionLoading" :error="transactionError" :empty="transactionEmpty" :empty-text="t('spare.noTransactions')" @retry="retryTransactions">
        <template #error="{ error }">
          <div class="spare-inline-error spare-transaction-error" role="alert"><span>{{ t('spare.transactionLoadFailed') }}: {{ error }}</span><el-button link type="primary" :loading="transactionLoading" @click="retryTransactions">{{ t('common.retry') }}</el-button></div>
        </template>
        <el-table :data="transactionRows">
          <el-table-column :label="t('common.time')" width="145"><template #default="{ row }">{{ transactionDateTime(row.created_at) }}</template></el-table-column>
          <el-table-column :label="t('common.type')" width="86" align="center"><template #default="{ row }"><StatusTag size="small" :tone="stockOperationTone(row.operation_type)" :label="spareOperationLabel(row.operation_type)" /></template></el-table-column>
          <el-table-column :label="t('spare.changeQuantity')" width="92" align="right"><template #default="{ row }"><span class="spare-ledger-delta" :class="{ 'is-positive': row.quantity_delta > 0, 'is-negative': row.quantity_delta < 0 }">{{ transactionQuantityLabel(row) }}</span></template></el-table-column>
          <el-table-column :label="t('spare.changedBefore')" width="82" align="right"><template #default="{ row }">{{ row.before_quantity }} {{ spareUnitLabel(row.unit) }}</template></el-table-column>
          <el-table-column :label="t('spare.changedAfter')" width="82" align="right"><template #default="{ row }">{{ row.after_quantity }} {{ spareUnitLabel(row.unit) }}</template></el-table-column>
          <el-table-column prop="operator_name" :label="t('spare.operator')" width="100" show-overflow-tooltip />
          <el-table-column :label="t('common.reason')" min-width="140" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="spare-ledger-reason">{{ row.reference || row.notes || t('common.notAvailable') }}</span>
            </template>
          </el-table-column>
        </el-table>
        <PagedTable v-model:current-page="transactionPage" v-model:page-size="transactionPageSize" :total="transactionCount" @update:current-page="changeTransactionPage" @update:page-size="changeTransactionPageSize" />
      </ResourceState>
    </el-drawer>
  </div>
</template>

<style scoped>
.spare-list-content { min-width: 0; }
.spare-identity-cell { display: grid; gap: 3px; min-width: 0; }
.spare-identity-cell__name { justify-content: flex-start; padding: 0; height: auto; font-weight: 600; text-align: left; }
.spare-identity-cell__name :deep(span) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.spare-identity-cell__meta { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; color: var(--el-text-color-secondary); font-size: var(--font-size-xs); line-height: 18px; }
.spare-code-pill { display: inline-block; padding: 0 5px; border-radius: var(--radius-sm); background: var(--el-fill-color-light); color: var(--el-text-color-secondary); font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; }
.spare-stock-cell { display: inline-flex; flex-direction: column; align-items: center; gap: 2px; font-variant-numeric: tabular-nums; }
.spare-stock-cell__top { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
.spare-stock-cell__safety { color: var(--el-text-color-secondary); font-size: 11px; line-height: 16px; }
.spare-location-total-hint { padding-top: 2px; color: var(--el-text-color-secondary); font-size: var(--font-size-xs); }
.spare-inline-error {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 12px;
  margin: 8px 0 0;
  padding: 8px 10px;
  border: 1px solid var(--el-color-danger-light-5);
  border-radius: var(--el-border-radius-base);
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
  font-size: var(--font-size-xs);
}
.spare-inline-error .el-button { margin-left: auto; }
.spare-transaction-error { margin-bottom: 12px; }
.spare-transaction-drawer-title { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 14px; }
.spare-transaction-drawer-identity { display: grid; gap: 4px; min-width: 0; }
.spare-transaction-drawer-identity strong { font-size: 16px; line-height: 22px; color: var(--el-text-color-primary); }
.spare-transaction-drawer-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.spare-copy-chip { display: inline-flex; align-items: center; gap: 4px; padding: 1px 6px; border: 1px solid var(--el-border-color-light); border-radius: var(--radius-sm); background: var(--el-fill-color-light); color: var(--el-text-color-primary); font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: var(--font-size-xs); cursor: pointer; transition: border-color 0.14s ease, color 0.14s ease; }
.spare-copy-chip:hover { border-color: var(--el-color-primary-light-5); color: var(--el-color-primary); }
.spare-transaction-drawer-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.spare-transaction-filters { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 14px 0 12px; }
.spare-transaction-type-filter { width: 128px; }
.spare-transaction-date-filter { width: 252px; }
.spare-ledger-delta { font-variant-numeric: tabular-nums; font-weight: 600; }
.spare-ledger-delta.is-positive { color: var(--el-color-success); }
.spare-ledger-delta.is-negative { color: var(--el-color-warning); }
.spare-ledger-reason { display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.spare-detail-summary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 18px;
  margin: 16px 0;
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-extra-light);
}
.spare-detail-summary > div { display: grid; gap: 2px; min-width: 0; }
.spare-detail-summary span { color: var(--el-text-color-secondary); font-size: var(--font-size-xs); }
.spare-detail-summary strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.spare-detail-summary__notes { grid-column: 1 / -1; }
.spare-detail-summary__notes strong { white-space: normal; overflow-wrap: anywhere; }

@media (max-width: 640px) {
  .spare-inline-error { align-items: flex-start; flex-direction: column; }
  .spare-inline-error .el-button { margin-left: 0; }
  .spare-transaction-date-filter { width: 100%; }
}
</style>
