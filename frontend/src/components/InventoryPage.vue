<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from "vue-router";
import {
  ArrowDown,
  ArrowLeft,
  CircleCheck,
  Download,
  Edit,
  Grid,
  MoreFilled,
  Tools,
  View,
} from "@element-plus/icons-vue";
import { ElMessageBox } from "element-plus/es/components/message-box/index.mjs";
import ActiveFilterBar, { type ActiveFilterChip } from "./ActiveFilterBar.vue";
import AssetQrScanner from "./AssetQrScanner.vue";
import InventoryFieldworkPanel from "./InventoryFieldworkPanel.vue";
import InventoryActionDialogs from "./inventory/InventoryActionDialogs.vue";
import InventoryTaskCreateDialog from "./inventory/InventoryTaskCreateDialog.vue";
import InventoryTaskList from "./inventory/InventoryTaskList.vue";
import PagedTable from "./PagedTable.vue";
import ResourceState from "./ResourceState.vue";
import SearchField from "./SearchField.vue";
import StatusTag from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageHeader from "./page/PageHeader.vue";
import PageSection from "./page/PageSection.vue";
import PageToolbar from "./page/PageToolbar.vue";
import { businessOptionLabel, INVENTORY_ITEM_STATUS_OPTIONS } from "../business-enums";
import { useInventory } from "../composables/useInventory";
import { useInventoryFieldwork } from "../composables/useInventoryFieldwork";
import type { InventoryContext } from "../page-context";
import { statusTone } from "../status";
import type { InventoryItem } from "../types";

const props = defineProps<{ context: InventoryContext }>();
const { t } = useI18n();
const context = props.context;
const can = context.can;
const openAssetDetail = context.openAssetDetail;

const itemTableRef = ref<{
  clearSelection: () => void;
  toggleRowSelection: (row: unknown, selected?: boolean) => void;
} | null>(null);
const inventoryItemsTable = ref<HTMLElement | null>(null);
const scannerRef = ref<{ focus: () => void; clearInput: () => void } | null>(null);
const fieldworkPanelRef = ref<{ focusSelected: () => Promise<void> } | null>(null);
const actionDialogsRef = ref<{
  confirmLeave: () => Promise<boolean>;
  hasUnsavedChanges: boolean;
} | null>(null);

const scanPopoverVisible = ref(false);
const scanReadyForNext = ref(false);
const selectionSyncing = ref(false);

const inventory = useInventory(context);
const fieldwork = useInventoryFieldwork(context, inventory, useRoute());
const { fieldMode } = fieldwork;

const {
  itemListLoading,
  itemListError,
  taskDetailError,
  taskCompleting,
  taskReopening,
  scannedNormalSaving,
  bulkResolutionSaving,
  bulkNormalSaving,
  activeTask,
  items,
  itemCount,
  itemPage,
  itemPageSize,
  itemSearch,
  itemStatus,
  itemResolutionStatus,
  scannedItemId,
  scanError,
  itemHasFilters,
  itemStatusOptions,
  itemResolutionStatusOptions,
  taskStatusLabel,
  formatDateTime,
  locationText,
  statusTagType,
  isExceptionStatus,
  resolutionStatusLabel,
  resolutionStatusTagType,
  resolutionActionLabel,
  canRecordInventory,
  canResolveInventoryAnomaly,
  selectedBatchItems,
  batchSelectionMode,
  isBatchSelectable,
  onBatchSelectionChange,
  batchSelectionModeFor,
  isBatchSelectableForMode,
  batchResolutionActionOptions,
  clearBatchSelection,
  taskScope,
  loadInitialData,
  loadItems,
  retryActiveTask,
  closeTask,
  completeTask,
  reopenTask,
  exportTask,
  exportingTaskId,
  openItem,
  changeItemPage,
  changeItemPageSize,
  resetItemFilters,
  locateScannedAsset,
  clearScannedAsset: clearScannedAssetState,
  confirmItemNormal,
  openResolution,
  openBulkResolution,
  openBulkNormal,
} = inventory;

async function leaveInventory() {
  if (!actionDialogsRef.value) return true;
  return actionDialogsRef.value.confirmLeave();
}
onBeforeRouteLeave(leaveInventory);
onBeforeRouteUpdate(leaveInventory);

function warnUnsaved(event: BeforeUnloadEvent) {
  if (actionDialogsRef.value?.hasUnsavedChanges) {
    event.preventDefault();
    event.returnValue = "";
  }
}
onMounted(() => window.addEventListener("beforeunload", warnUnsaved));
onBeforeUnmount(() => window.removeEventListener("beforeunload", warnUnsaved));

const scannedAssetLabel = computed(() => {
  const item = items.value.find((candidate) => candidate.id === scannedItemId.value);
  if (item && scanReadyForNext.value) {
    return t("inventory.scannedNormalReadyForNext", { asset: item.asset_no });
  }
  return item ? t("inventory.scannedAssetLocated", { asset: item.asset_no }) : "";
});
const scannedItem = computed(() => items.value.find((item) => item.id === scannedItemId.value) || null);
const scannedItemHint = computed(() => {
  const item = scannedItem.value;
  if (!item) return "";
  return item.status === "pending"
    ? t("inventory.scanPendingHint")
    : t("inventory.scanAlreadyCheckedHint");
});

const activeItemFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (itemStatus.value) {
    chips.push({
      key: "status",
      label: `${t("inventory.result")}: ${businessOptionLabel(INVENTORY_ITEM_STATUS_OPTIONS, itemStatus.value)}`,
    });
  }
  if (itemResolutionStatus.value) {
    chips.push({
      key: "resolutionStatus",
      label: `${t("inventory.processStatus")}: ${resolutionStatusLabel(itemResolutionStatus.value)}`,
    });
  }
  return chips;
});

function handleInlineItemFilterChange() {
  itemPage.value = 1;
  void loadItems();
}

function removeItemFilterChip(key: string) {
  if (key === "status") itemStatus.value = "";
  else if (key === "resolutionStatus") itemResolutionStatus.value = "";
  itemPage.value = 1;
  void loadItems();
}

const activeSummaryFilter = computed<"all" | "normal" | "exception" | "pending" | null>(() => {
  if (!itemStatus.value && !itemResolutionStatus.value) return "all";
  if (itemStatus.value === "normal" && !itemResolutionStatus.value) return "normal";
  if (itemStatus.value === "pending" && !itemResolutionStatus.value) return "pending";
  if (!itemStatus.value && itemResolutionStatus.value) return "exception";
  return null;
});

function applySummaryFilter(preset: "all" | "normal" | "exception" | "pending") {
  if (preset === "all") {
    itemStatus.value = "";
    itemResolutionStatus.value = "";
  } else if (preset === "normal") {
    itemStatus.value = activeSummaryFilter.value === "normal" ? "" : "normal";
    itemResolutionStatus.value = "";
  } else if (preset === "pending") {
    itemStatus.value = activeSummaryFilter.value === "pending" ? "" : "pending";
    itemResolutionStatus.value = "";
  } else if (preset === "exception") {
    if (activeSummaryFilter.value === "exception") {
      itemStatus.value = "";
      itemResolutionStatus.value = "";
    } else {
      itemStatus.value = "";
      itemResolutionStatus.value =
        (activeTask.value?.summary.resolution_pending ?? 0) > 0 ? "pending" : "resolved";
    }
  }
  itemPage.value = 1;
  void loadItems();
}

const showBatchSelectionColumn = computed(() => Boolean(
  can("inventory.manage") &&
  (canRecordInventory() || items.value.some((item) => canResolveInventoryAnomaly(item))),
));
const batchResolutionOptions = computed(() => batchResolutionActionOptions());

function handleActiveTaskAction(command: string) {
  if (command === "reopen") void reopenTask();
}

function itemPrimaryAction(item: InventoryItem) {
  if (canRecordInventory(item)) {
    if (item.status === "pending") return "confirm";
    if (isExceptionStatus(item.status) && item.resolution_status === "pending") return "resolve";
    if (isExceptionStatus(item.status) && item.resolution_status === "resolved" && can("inventory.view")) return "view";
    return "edit";
  }
  if (canResolveInventoryAnomaly(item)) return "resolve";
  if (isExceptionStatus(item.status) && item.resolution_status === "resolved" && can("inventory.view")) {
    return "view";
  }
  return "";
}

function itemCanEditException(item: InventoryItem) {
  return Boolean(
    canRecordInventory(item) &&
    isExceptionStatus(item.status) &&
    item.resolution_status === "pending",
  );
}

function itemPrimaryActionLabel(item: InventoryItem) {
  switch (itemPrimaryAction(item)) {
    case "confirm": return t("inventory.confirmInventory");
    case "resolve": return t("inventory.process");
    case "view": return t("inventory.viewResolution");
    case "edit": return t("inventory.editResult");
    default: return "";
  }
}

function itemPrimaryActionIcon(item: InventoryItem) {
  switch (itemPrimaryAction(item)) {
    case "confirm": return CircleCheck;
    case "resolve": return Tools;
    case "view": return View;
    case "edit": return Edit;
    default: return View;
  }
}

function itemPrimaryActionType(item: InventoryItem) {
  return itemPrimaryAction(item) === "resolve" ? "warning" : "primary";
}

function openPrimaryItemAction(item: InventoryItem) {
  if (itemPrimaryAction(item) === "resolve" || itemPrimaryAction(item) === "view") {
    return openResolution(item);
  }
  return openItem(item);
}

async function handleAssetScan(value: string) {
  scanReadyForNext.value = false;
  const found = await locateScannedAsset(value);
  if (!found) return;
  scannerRef.value?.clearInput();
  await nextTick();
  inventoryItemsTable.value
    ?.querySelector<HTMLElement>("tr.inventory-item-row--scanned")
    ?.scrollIntoView({ block: "nearest" });
}

async function confirmScannedItemNormal() {
  const item = scannedItem.value;
  if (!item || item.status !== "pending") return;
  const confirmed = await ElMessageBox.confirm(
    t("inventory.scanConfirmNormalMessage", { asset: item.asset_no }),
    t("inventory.scanConfirmNormalTitle"),
    {
      type: "success",
      confirmButtonText: t("inventory.confirmScannedNormal"),
      cancelButtonText: t("common.cancel"),
    },
  ).catch(() => false);
  if (!confirmed) return;
  const saved = await confirmItemNormal(item);
  if (!saved) return;

  scanReadyForNext.value = true;
  scannerRef.value?.clearInput();
  await nextTick();
  scannerRef.value?.focus();
}

function openScannedItemResult() {
  const item = scannedItem.value;
  if (!item) return;
  scanReadyForNext.value = false;
  scanPopoverVisible.value = false;
  void openItem(item);
}

function openScannedItemAction() {
  const item = scannedItem.value;
  if (!item) return;
  scanReadyForNext.value = false;
  scanPopoverVisible.value = false;
  void openPrimaryItemAction(item);
}

function focusAssetScanner() {
  void nextTick(() => scannerRef.value?.focus());
}

function clearScannedAsset() {
  scanReadyForNext.value = false;
  clearScannedAssetState();
}

function inventoryRowClassName({ row }: { row: InventoryItem }) {
  return row.id === scannedItemId.value ? "inventory-item-row--scanned" : "";
}

function handleBatchSelectionChange(rows: unknown[]) {
  if (selectionSyncing.value) return;
  onBatchSelectionChange(rows as typeof selectedBatchItems.value);
}

function handleBatchSelectAll(rows: unknown[]) {
  if (selectionSyncing.value) return;
  const typedRows = rows as typeof selectedBatchItems.value;
  const mode = batchSelectionMode.value || typedRows.map(batchSelectionModeFor).find(Boolean) || null;
  if (!mode) {
    onBatchSelectionChange([]);
    return;
  }
  const allowedRows = typedRows.filter((item) => isBatchSelectableForMode(item, mode));
  onBatchSelectionChange(allowedRows);
  if (allowedRows.length === typedRows.length) return;

  selectionSyncing.value = true;
  itemTableRef.value?.clearSelection();
  void nextTick(() => {
    allowedRows.forEach((item) => itemTableRef.value?.toggleRowSelection(item, true));
    selectionSyncing.value = false;
  });
}

async function focusFieldworkSelected() {
  await fieldworkPanelRef.value?.focusSelected();
}

watch(items, () => {
  itemTableRef.value?.clearSelection();
  clearBatchSelection();
});

onMounted(async () => {
  await loadInitialData();
});
</script>

<template>
  <div class="infrix-page">
    <InventoryTaskList v-if="!activeTask" :context="context" :inventory="inventory" />

    <PageContainer v-else>
      <template #header>
        <PageHeader
          :title="activeTask.name"
          :description="taskScope(activeTask) + ' · ' + t('inventory.inspector') + ': ' + activeTask.inspector_name + (activeTask.completed_at ? ' · ' + t('inventory.completedAt') + ' ' + formatDateTime(activeTask.completed_at) : '')"
        >
          <template #leading>
            <el-button link :icon="ArrowLeft" @click="closeTask">{{ t('common.back') }}</el-button>
          </template>
          <template #actions>
            <el-button :disabled="fieldwork.busy.value" :type="fieldMode ? 'primary' : 'default'" :plain="fieldMode" @click="fieldwork.setMode(!fieldMode)">{{ t(fieldMode ? 'inventory.tableMode' : 'inventory.fieldMode') }}</el-button>
            <StatusTag :tone="statusTone(activeTask.status)" :label="taskStatusLabel(activeTask.status)" />
            <el-button
              v-if="can('inventory.export')"
              :icon="Download"
              :aria-label="t('common.export')"
              :loading="exportingTaskId === activeTask.id"
              :disabled="exportingTaskId !== null"
              @click="exportTask()"
            >{{ t('common.export') }}</el-button>
            <el-tooltip
              v-if="can('inventory.manage') && activeTask.status === 'in_progress'"
              :disabled="activeTask.summary.pending === 0"
              :content="t('inventory.pendingCannotComplete', { count: activeTask.summary.pending })"
              placement="bottom"
            >
              <span class="inventory-complete-wrap">
                <el-button
                  type="primary"
                  :loading="taskCompleting"
                  :disabled="taskCompleting || activeTask.summary.pending > 0"
                  @click="completeTask"
                >
                  {{ t('inventory.completeTask') }}
                </el-button>
              </span>
            </el-tooltip>
            <el-dropdown
              v-if="can('inventory.manage') && activeTask.status === 'completed'"
              trigger="click"
              @command="handleActiveTaskAction"
            >
              <el-button class="inventory-more-action">
                {{ t('common.more') }}<el-icon class="el-icon--right"><MoreFilled /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="reopen" :disabled="taskReopening">{{ t('inventory.reopenTask') }}</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
        </PageHeader>
      </template>
      <PageContent>
        <el-alert v-if="taskDetailError" :title="taskDetailError" type="error" show-icon :closable="false" class="inventory-alert" />
        <div v-if="taskDetailError" class="inventory-retry-row">
          <el-button link type="primary" @click="retryActiveTask">{{ t('inventory.retryTask') }}</el-button>
        </div>
        <PageSection v-if="!fieldMode" :title="t('inventory.taskSummary')">
          <section class="inventory-summary-strip" :aria-label="t('inventory.taskSummary')">
            <button
              type="button"
              class="inventory-summary-metric inventory-summary-metric--interactive"
              :class="{ 'is-active': activeSummaryFilter === 'all' }"
              @click="applySummaryFilter('all')"
            >
              <span>{{ t('inventory.totalAssets') }}</span>
              <strong>{{ activeTask.summary.total }}</strong>
            </button>
            <div class="inventory-summary-metric">
              <span>{{ t('inventory.checked') }}</span>
              <strong>{{ activeTask.summary.checked }}</strong>
            </div>
            <button
              type="button"
              class="inventory-summary-metric inventory-summary-metric--interactive"
              :class="{ 'is-active': activeSummaryFilter === 'normal' }"
              @click="applySummaryFilter('normal')"
            >
              <span>{{ t('status.normal') }}</span>
              <strong>{{ activeTask.summary.normal }}</strong>
            </button>
            <button
              type="button"
              class="inventory-summary-metric inventory-summary-metric--interactive inventory-summary-metric--warning"
              :class="{ 'is-active': activeSummaryFilter === 'exception' }"
              @click="applySummaryFilter('exception')"
            >
              <span>{{ t('inventory.exception') }}</span>
              <strong>{{ activeTask.summary.exceptions }}</strong>
            </button>
            <button
              type="button"
              class="inventory-summary-metric inventory-summary-metric--interactive"
              :class="{ 'is-active': activeSummaryFilter === 'pending' }"
              @click="applySummaryFilter('pending')"
            >
              <span>{{ t('inventory.notCheckedShort') }}</span>
              <strong>{{ activeTask.summary.pending }}</strong>
            </button>
            <div class="inventory-summary-progress">
              <div class="inventory-summary-progress__header">
                <span>{{ t('inventory.completion') }}</span>
                <strong>{{ activeTask.summary.checked }} / {{ activeTask.summary.total }} ({{ Math.round(activeTask.summary.completion_rate) }}%)</strong>
              </div>
              <small>{{ t('inventory.unresolvedExceptions', { count: activeTask.summary.resolution_pending }) }}</small>
              <el-progress
                :percentage="activeTask.summary.completion_rate"
                :status="activeTask.summary.completion_rate >= 100 ? 'success' : undefined"
                :stroke-width="6"
                :show-text="false"
              />
            </div>
          </section>
        </PageSection>
        <section v-else class="inventory-field-task-progress" :aria-label="t('inventory.taskSummary')">
          <strong>{{ t('inventory.fieldTaskProgress') }} {{ activeTask.summary.checked }} / {{ activeTask.summary.total }}</strong>
          <span>{{ t('inventory.unresolvedExceptions', { count: activeTask.summary.resolution_pending }) }}</span>
          <el-progress :percentage="activeTask.summary.completion_rate" :stroke-width="4" :show-text="false" />
        </section>
        <PageSection v-if="fieldMode" class="inventory-field-section" :title="t('inventory.fieldMode')">
          <InventoryFieldworkPanel ref="fieldworkPanelRef" :inventory="inventory" :fieldwork="fieldwork" />
        </PageSection>
        <PageSection v-else :title="t('inventory.inventoryDevices')">
          <PageToolbar>
            <template #search>
              <SearchField v-model="itemSearch" :placeholder="t('inventory.taskAssetSearchPlaceholder')" :aria-label="t('inventory.taskAssetSearchPlaceholder')" @search="() => { itemPage = 1; loadItems(); }" />
            </template>
            <template #filters>
              <div class="page-toolbar__filter-group">
                <el-select
                  v-model="itemStatus"
                  clearable
                  class="toolbar-filter--sm"
                  :placeholder="t('inventory.allInventoryResults')"
                  :aria-label="t('inventory.result')"
                  @change="handleInlineItemFilterChange"
                >
                  <el-option v-for="item in itemStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
                </el-select>
                <el-select
                  v-model="itemResolutionStatus"
                  clearable
                  class="toolbar-filter--sm"
                  :placeholder="t('inventory.allResolutionStatuses')"
                  :aria-label="t('inventory.processStatus')"
                  @change="handleInlineItemFilterChange"
                >
                  <el-option v-for="item in itemResolutionStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
                </el-select>
              </div>
            </template>
            <template v-if="activeTask.status === 'in_progress'" #actions>
              <el-popover v-if="activeTask.status === 'in_progress'" v-model:visible="scanPopoverVisible" placement="bottom-end" :width="380" trigger="click" @show="focusAssetScanner">
                <template #reference>
                  <el-button
                    :icon="Grid"
                    :aria-label="t('inventory.scanAsset')"
                  >{{ t('inventory.scanAsset') }}</el-button>
                </template>
                <AssetQrScanner
                  ref="scannerRef"
                  compact
                  :loading="itemListLoading"
                  :result="scannedAssetLabel"
                  :error="scanError"
                  @scan="handleAssetScan"
                  @clear="clearScannedAsset"
                >
                  <template #actions>
                    <div v-if="scannedItem" class="inventory-scan-actions">
                      <div class="inventory-scan-actions__summary">
                        <StatusTag :tone="statusTagType(scannedItem.status)" :label="businessOptionLabel(INVENTORY_ITEM_STATUS_OPTIONS, scannedItem.status)" />
                        <span class="inventory-scan-actions__asset">{{ scannedItem.asset_no }}</span>
                        <span class="inventory-scan-actions__hint">{{ scannedItemHint }}</span>
                      </div>
                      <div class="inventory-scan-actions__buttons">
                        <el-button
                          v-if="canRecordInventory(scannedItem) && scannedItem.status === 'pending'"
                          type="primary"
                          :loading="scannedNormalSaving"
                          :disabled="scannedNormalSaving"
                          @click="confirmScannedItemNormal"
                        >
                          {{ t('inventory.confirmScannedNormal') }}
                        </el-button>
                        <el-button
                          v-if="canRecordInventory(scannedItem) && scannedItem.status === 'pending'"
                          :disabled="scannedNormalSaving"
                          @click="openScannedItemResult"
                        >
                          {{ t('inventory.recordResult') }}
                        </el-button>
                        <el-button
                          v-else-if="itemPrimaryAction(scannedItem)"
                          :type="itemPrimaryActionType(scannedItem)"
                          @click="openScannedItemAction"
                        >
                          {{ itemPrimaryActionLabel(scannedItem) }}
                        </el-button>
                      </div>
                    </div>
                  </template>
                </AssetQrScanner>
              </el-popover>
            </template>
          </PageToolbar>
          <ActiveFilterBar
            class="inventory-active-filters"
            :chips="activeItemFilterChips"
            @remove="removeItemFilterChip"
            @clear="resetItemFilters"
          />
          <div v-if="selectedBatchItems.length" class="inventory-batch-bar" role="status" aria-live="polite">
            <span>{{ t('common.selectedItems', { count: selectedBatchItems.length }) }}</span>
            <el-button
              v-if="batchSelectionMode === 'inventory'"
              type="primary"
              plain
              :loading="bulkNormalSaving"
              :disabled="bulkNormalSaving"
              @click="openBulkNormal"
            >
              {{ t('inventory.markNormal') }}
            </el-button>
            <el-dropdown v-else trigger="click" @command="openBulkResolution">
              <el-button type="primary" plain :loading="bulkResolutionSaving" :disabled="bulkResolutionSaving">
                {{ t('inventory.bulkProcess') }}<el-icon class="el-icon--right"><ArrowDown /></el-icon>
              </el-button>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item v-for="option in batchResolutionOptions" :key="option.value" :command="option.value">
                    {{ option.label }}
                  </el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </div>
          <ResourceState :error="itemListError && !items.length ? itemListError : ''" @retry="() => loadItems()">
            <template #error="{ error }">
              <el-alert :title="t('inventory.itemLoadFailed')" :description="error" type="error" show-icon :closable="false" />
              <el-button link type="primary" @click="loadItems">{{ t('inventory.retryItems') }}</el-button>
            </template>
            <el-alert v-if="itemListError" :title="itemListError" type="error" show-icon :closable="false" class="inventory-alert" />
            <div v-if="itemListError" class="inventory-retry-row">
              <el-button link type="primary" @click="() => loadItems()">{{ t('inventory.retryItems') }}</el-button>
            </div>
            <div ref="inventoryItemsTable" class="inventory-items-table">
              <PagedTable v-model:current-page="itemPage" v-model:page-size="itemPageSize" :total="itemCount" :page-sizes="[20, 50, 100]" @update:current-page="changeItemPage" @update:page-size="changeItemPageSize">
                <el-table
                  ref="itemTableRef"
                  v-loading="itemListLoading"
                  :data="items"
                  row-key="id"
                  table-layout="fixed"
                  :row-class-name="inventoryRowClassName"
                  @selection-change="handleBatchSelectionChange"
                  @select-all="handleBatchSelectAll"
                >
                  <template #empty>
                    <span v-if="itemListLoading">{{ t('common.loadingData') }}</span>
                    <el-empty v-else :image-size="56" :description="itemHasFilters ? t('inventory.noMatchingItems') : t('inventory.noItems')">
                      <el-button v-if="itemHasFilters" link type="primary" @click="resetItemFilters">{{ t('common.clearFilters') }}</el-button>
                    </el-empty>
                  </template>
                  <el-table-column v-if="showBatchSelectionColumn" type="selection" width="48" :selectable="isBatchSelectable" />
                  <el-table-column :label="t('asset.title')" min-width="230">
                    <template #default="{ row }">
                      <div class="inventory-asset-identity">
                        <el-button link type="primary" class="inventory-asset-cell" @click.stop="openAssetDetail(row.asset)">
                          {{ row.asset_name }}
                        </el-button>
                        <code class="inventory-asset-code">{{ row.asset_no }}</code>
                      </div>
                    </template>
                  </el-table-column>
                  <el-table-column :label="t('inventory.accountLocation')" min-width="220" show-overflow-tooltip>
                    <template #default="{ row }">{{ locationText(row) }}</template>
                  </el-table-column>
                  <el-table-column :label="t('inventory.result')" width="124">
                    <template #default="{ row }"><StatusTag :tone="statusTagType(row.status)" :label="businessOptionLabel(INVENTORY_ITEM_STATUS_OPTIONS, row.status)" /></template>
                  </el-table-column>
                  <el-table-column :label="t('inventory.exception')" width="104">
                    <template #default="{ row }">
                      <StatusTag
                        v-if="isExceptionStatus(row.status)"
                        :tone="resolutionStatusTagType(row.resolution_status)"
                        :label="resolutionStatusLabel(row.resolution_status)"
                      />
                      <span v-else>—</span>
                    </template>
                  </el-table-column>
                  <el-table-column :label="t('inventory.processResult')" width="136" show-overflow-tooltip>
                    <template #default="{ row }">
                      {{ row.resolution_status === 'resolved' ? resolutionActionLabel(row.resolution_action) : '—' }}
                    </template>
                  </el-table-column>
                  <el-table-column :label="t('common.operation')" fixed="right" width="104">
                    <template #default="{ row }">
                      <div class="ep-table-actions">
                        <el-button-group>
                          <TableIconButton
                            v-if="itemPrimaryAction(row)"
                            :icon="itemPrimaryActionIcon(row)"
                            :label="itemPrimaryActionLabel(row)"
                            :type="itemPrimaryActionType(row)"
                            @click="openPrimaryItemAction(row)"
                          />
                          <TableIconButton
                            v-if="itemCanEditException(row)"
                            :icon="Edit"
                            :label="t('inventory.editResult')"
                            type="primary"
                            @click="openItem(row)"
                          />
                        </el-button-group>
                        <span v-if="!itemPrimaryAction(row) && !itemCanEditException(row)">—</span>
                      </div>
                    </template>
                  </el-table-column>
                </el-table>
              </PagedTable>
            </div>
          </ResourceState>
        </PageSection>
      </PageContent>
    </PageContainer>

    <InventoryTaskCreateDialog :context="context" :inventory="inventory" />
    <InventoryActionDialogs
      ref="actionDialogsRef"
      :context="context"
      :inventory="inventory"
      :fieldwork="fieldwork"
      :focus-fieldwork-selected="focusFieldworkSelected"
    />
  </div>
</template>

<style scoped>
.inventory-complete-wrap { display: inline-flex; }
.inventory-summary-metric--interactive {
  border: 1px solid transparent;
  border-radius: var(--radius-md);
  background: transparent;
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}
.inventory-summary-metric--interactive:hover,
.inventory-summary-metric--interactive:focus-visible {
  border-color: var(--el-border-color-light);
  background: var(--el-fill-color-light);
  outline: none;
}
.inventory-summary-metric--interactive.is-active {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-color-primary-light-9);
}
.inventory-active-filters { margin-top: var(--space-sm); margin-bottom: 0; }
.inventory-asset-identity { display: grid; gap: 2px; min-width: 0; }
.inventory-asset-code { display: inline-block; width: fit-content; padding: 0 5px; border-radius: var(--radius-sm); background: var(--el-fill-color-light); color: var(--el-text-color-secondary); font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 11px; line-height: 17px; }
.inventory-field-task-progress { display: grid; grid-template-columns: 1fr auto; gap: 8px 12px; font-size: 12px; padding: 12px 0; }
.inventory-field-task-progress > span { color: var(--el-text-color-secondary); }
.inventory-field-task-progress > .el-progress { grid-column: 1 / -1; }
@media (max-width: 760px) {
  :deep(.inventory-field-section > .page-section__header) { display: none; }
}

:deep(.inventory-item-row--scanned > td) {
  background: var(--el-color-primary-light-9) !important;
}

:deep(.inventory-item-row--scanned > td:first-child) {
  box-shadow: inset 3px 0 0 var(--el-color-primary);
}

.inventory-items-table {
  margin-top: var(--space-md);
}

:deep(.inventory-scan-actions) {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-sm);
  padding-top: var(--space-sm);
  border-top: 1px solid var(--el-border-color-lighter);
}

:deep(.inventory-scan-actions__summary),
:deep(.inventory-scan-actions__buttons) {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: var(--space-sm);
}

:deep(.inventory-scan-actions__summary) {
  flex: 1 1 auto;
}

:deep(.inventory-scan-actions__asset) {
  overflow: hidden;
  color: var(--el-text-color-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

:deep(.inventory-scan-actions__hint) {
  overflow: hidden;
  color: var(--el-text-color-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

:deep(.inventory-scan-actions__buttons) {
  flex: 0 0 auto;
  flex-wrap: wrap;
  justify-content: flex-end;
}
</style>
