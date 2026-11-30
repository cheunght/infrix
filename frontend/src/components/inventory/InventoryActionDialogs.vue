<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { FormInstance, FormRules } from "element-plus";
import { ElMessageBox } from "element-plus/es/components/message-box/index.mjs";
import { useI18n } from "vue-i18n";
import ActionDialogShell from "../ActionDialogShell.vue";
import AssetSummary from "../AssetSummary.vue";
import FieldHelp from "../FieldHelp.vue";
import InventoryComparison from "../InventoryComparison.vue";
import SearchableSelect, { type SearchableSelectOption } from "../SearchableSelect.vue";
import StatusTag from "../StatusTag.vue";
import { businessOptionLabel, INVENTORY_ITEM_STATUS_OPTIONS } from "../../business-enums";
import type { useInventory } from "../../composables/useInventory";
import type { useInventoryFieldwork } from "../../composables/useInventoryFieldwork";
import { inventoryLocationText } from "../../inventory-location";
import type { InventoryContext } from "../../page-context";
import type { DataCenter, Rack } from "../../types";

type InventoryState = ReturnType<typeof useInventory>;
type FieldworkState = ReturnType<typeof useInventoryFieldwork>;

const props = defineProps<{
  context: InventoryContext;
  inventory: InventoryState;
  fieldwork: FieldworkState;
  focusFieldworkSelected?: () => Promise<void>;
}>();

const { t } = useI18n();
const can = props.context.can;
const openAssetDetail = props.context.openAssetDetail;
const { fieldMode } = props.fieldwork;

const itemFormRef = ref<FormInstance>();
const resolutionFormRef = ref<FormInstance>();
const bulkResolutionFormRef = ref<FormInstance>();

const {
  itemAuxError,
  itemSaving,
  resolutionSaving,
  scannedNormalSaving,
  resolutionLoading,
  resolutionNeedsReload,
  bulkResolutionSaving,
  bulkNormalSaving,
  itemDialogError,
  resolutionDialogError,
  bulkResolutionDialogError,
  bulkNormalDialogError,
  itemFormErrors,
  resolutionFormErrors,
  bulkResolutionFormErrors,
  showItemDialog,
  showResolutionDialog,
  showBulkResolutionDialog,
  showBulkNormalDialog,
  editingItem,
  resolutionItem,
  itemForm,
  resolutionForm,
  bulkResolutionAction,
  bulkResolutionCount,
  bulkResolutionForm,
  bulkResolutionResult,
  bulkNormalCount,
  bulkNormalResult,
  activeRacks,
  itemResultOptions,
  formatDateTime,
  locationText,
  statusTagType,
  resolutionStatusLabel,
  resolutionStatusTagType,
  resolutionActionLabel,
  hasCompleteActualLocation,
  resolutionActionOptions,
  canRecordInventory,
  canResolveInventoryAnomaly,
  changeItemStatus,
  changeItemPlacement,
  saveItem,
  saveItemAndNext,
  retryRackAuxData,
  closeResolutionDialog,
  saveResolution,
  reloadResolution,
  closeBulkResolutionDialog,
  saveBulkResolution,
  closeBulkNormalDialog,
  saveBulkNormal,
} = props.inventory;

const itemRules = computed<FormRules>(() => ({
  status: [{ required: true, message: t("validation.selectRequired", { field: t("inventory.result") }), trigger: "change" }],
}));

function mapDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const center = item as unknown as DataCenter;
  return { value: String(center.id), label: center.name, secondary: center.address || "", data: center };
}

function mapRack(item: Record<string, unknown>): SearchableSelectOption {
  const rack = item as unknown as Rack;
  return { value: String(rack.id), label: rack.code, secondary: [rack.server_room_name, rack.data_center_name].filter(Boolean).join(" · "), data: rack };
}

const selectedActualRackOption = computed(() => {
  const rack = activeRacks.value.find((item) => String(item.id) === itemForm.value.actual_rack);
  return rack ? mapRack(rack as unknown as Record<string, unknown>) : null;
});

const originalItemForm = ref("");
watch([showItemDialog, () => editingItem.value?.id], ([visible]) => {
  if (visible) originalItemForm.value = JSON.stringify(itemForm.value);
});
const itemFormDirty = computed(() => showItemDialog.value && JSON.stringify(itemForm.value) !== originalItemForm.value);

const inventoryWritePending = computed(() =>
  itemSaving.value || scannedNormalSaving.value || resolutionSaving.value || bulkNormalSaving.value || bulkResolutionSaving.value,
);

const originalResolutionForm = ref("");
watch(showResolutionDialog, (visible) => {
  if (visible) originalResolutionForm.value = JSON.stringify(resolutionForm.value);
});
const resolutionFormDirty = computed(() =>
  showResolutionDialog.value &&
  resolutionItem.value?.resolution_status !== "resolved" &&
  JSON.stringify(resolutionForm.value) !== originalResolutionForm.value,
);

const hasUnsavedChanges = computed(() => itemFormDirty.value || resolutionFormDirty.value || inventoryWritePending.value);

async function confirmResolutionClose() {
  if (resolutionSaving.value) return false;
  if (!resolutionFormDirty.value) return true;
  return Boolean(await ElMessageBox.confirm(t("inventory.reviewDiscardChanges"), t("common.confirm"), {
    type: "warning", confirmButtonText: t("common.confirm"), cancelButtonText: t("common.cancel"),
  }).catch(() => false));
}

async function cancelResolution() {
  if (await confirmResolutionClose()) closeResolutionDialog();
}

async function confirmItemClose() {
  if (itemSaving.value) return false;
  if (!itemFormDirty.value) return true;
  return Boolean(await ElMessageBox.confirm(t("inventory.fieldDiscardChanges"), t("common.confirm"), {
    type: "warning", confirmButtonText: t("common.confirm"), cancelButtonText: t("common.cancel"),
  }).catch(() => false));
}

async function closeItemDialog() {
  if (await confirmItemClose()) showItemDialog.value = false;
}

async function confirmLeave() {
  if (inventoryWritePending.value) return false;
  if (!await confirmResolutionClose()) return false;
  closeResolutionDialog();
  if (!await confirmItemClose()) return false;
  showItemDialog.value = false;
  return true;
}

const actualStartUValue = computed<number | null>({
  get: () => {
    const value = Number(itemForm.value.actual_start_u);
    return itemForm.value.actual_start_u && Number.isFinite(value) ? value : null;
  },
  set: (value) => {
    itemForm.value.actual_start_u = value == null ? "" : String(value);
  },
});

const actualEndUValue = computed<number | null>({
  get: () => {
    const value = Number(itemForm.value.actual_end_u);
    return itemForm.value.actual_end_u && Number.isFinite(value) ? value : null;
  },
  set: (value) => {
    itemForm.value.actual_end_u = value == null ? "" : String(value);
  },
});

const itemCanSave = computed(() => Boolean(
  canRecordInventory(editingItem.value) &&
  itemForm.value.status &&
  !itemSaving.value,
));

const resolutionOptions = computed(() => resolutionActionOptions(resolutionItem.value));
const resolutionReadOnly = computed(() => !canResolveInventoryAnomaly(resolutionItem.value));
const resolutionUpdateSelected = computed(() => resolutionForm.value.action === "update_asset");
const resolutionLocationIncomplete = computed(() => Boolean(
  resolutionItem.value?.status === "location_mismatch" &&
  !hasCompleteActualLocation(resolutionItem.value),
));
const resolutionCanSave = computed(() => Boolean(
  resolutionItem.value?.resolution_status === "pending" &&
  canResolveInventoryAnomaly(resolutionItem.value) &&
  resolutionForm.value.action &&
  !resolutionSaving.value && !resolutionLoading.value && !resolutionNeedsReload.value &&
  (resolutionForm.value.action !== "update_asset" || Boolean(resolutionItem.value?.asset_revision)),
));

const resolutionRules = computed<FormRules>(() => ({
  action: [{ required: true, message: t("validation.selectRequired", { field: t("inventory.processMethod") }), trigger: "change" }],
  note: resolutionForm.value.action === "ignore"
    ? [{ required: true, message: t("inventory.ignoreNoteRequired"), trigger: "blur" }]
    : [],
}));

const bulkResolutionFailures = computed(() =>
  (bulkResolutionResult.value?.results || []).filter((result) => !result.success),
);
const bulkResolutionNotice = computed(() => ({
  keep_asset: t("inventory.keepAssetNotice"),
  ignore: t("inventory.ignoreNotice"),
  confirm_missing: t("inventory.confirmMissingNotice"),
} as Record<string, string>)[bulkResolutionAction.value] || "");

const bulkResolutionRules = computed<FormRules>(() => ({
  note: bulkResolutionAction.value === "ignore"
    ? [{ required: true, message: t("inventory.ignoreNoteRequired"), trigger: "blur" }]
    : [],
}));

const bulkNormalFailures = computed(() =>
  (bulkNormalResult.value?.results || []).filter((result) => !result.success),
);

async function submitItem() {
  const valid = await itemFormRef.value?.validate().catch(() => false);
  if (valid === false) return;
  const before = props.fieldwork.capturePosition();
  if (await saveItem()) {
    if (fieldMode.value) await props.fieldwork.afterSave(before);
  }
}

async function submitItemAndNext() {
  const valid = await itemFormRef.value?.validate().catch(() => false);
  if (valid === false) return;
  if (fieldMode.value) {
    const before = props.fieldwork.capturePosition();
    if (await saveItem()) await props.fieldwork.afterSave(before, true);
  } else {
    await saveItemAndNext();
  }
}

async function submitResolution(advance = false) {
  const valid = await resolutionFormRef.value?.validate().catch(() => false);
  if (valid === false) return;
  const before = props.fieldwork.capturePosition();
  if (await saveResolution()) {
    if (fieldMode.value) {
      await props.fieldwork.afterSave(before, advance);
      await props.focusFieldworkSelected?.();
    }
  }
}

async function submitBulkResolution() {
  const valid = await bulkResolutionFormRef.value?.validate().catch(() => false);
  if (valid === false) return;
  await saveBulkResolution();
}

defineExpose({
  confirmLeave,
  hasUnsavedChanges,
});
</script>

<template>
  <ActionDialogShell
    v-model="showItemDialog"
    :title="t('inventory.confirmInventory')"
    size="medium"
    :pending="itemSaving"
    :error="itemDialogError"
    :close-disabled="itemSaving"
    :confirm-close="confirmItemClose"
  >
    <el-alert v-if="itemAuxError" :title="itemAuxError" type="error" show-icon :closable="false" class="inventory-alert">
      <template #default>
        <el-button link type="primary" @click="retryRackAuxData">{{ t('inventory.retryRacks') }}</el-button>
      </template>
    </el-alert>
    <AssetSummary v-if="editingItem" :asset="editingItem" compact :show-status="false" />
    <el-form :key="editingItem?.id ?? 'inventory-item-form'" ref="itemFormRef" :model="itemForm" :rules="itemRules" :validate-on-rule-change="false" label-position="top" class="inventory-item-form">
      <el-form-item :label="t('inventory.result')" prop="status" :error="itemFormErrors.status"><el-select v-model="itemForm.status" :placeholder="t('inventory.selectInventoryResult')" @change="changeItemStatus"><el-option v-for="item in itemResultOptions" :key="item.value" :label="item.label" :value="item.value" /></el-select></el-form-item>
      <el-alert v-if="itemForm.status === 'normal'" :title="t('inventory.resultNormalHint')" type="success" :closable="false" show-icon />
      <div v-if="itemForm.status && itemForm.status !== 'not_found'" class="form-grid">
        <el-form-item :label="t('inventory.placementType')" :error="itemFormErrors.actual_placement"><el-select v-model="itemForm.actual_placement" :disabled="itemForm.status === 'normal'" @change="changeItemPlacement"><el-option value="" :label="t('inventory.placementUnknown')" /><el-option value="mounted" :label="t('inventory.placementMounted')" /><el-option value="data_center" :label="t('inventory.placementDataCenter')" /><el-option value="unlocated" :label="t('inventory.placementUnlocated')" /></el-select><FieldHelp v-if="itemForm.actual_placement === 'unlocated'" :text="t('inventory.unlocatedCorrectionHelp')" /><FieldHelp v-else-if="itemForm.actual_placement === 'data_center'" :text="t('inventory.directCenterCorrectionHelp')" /></el-form-item>
        <el-form-item v-if="itemForm.actual_placement === 'data_center'" :label="t('inventory.actualDataCenter')" :error="itemFormErrors.actual_data_center_id"><SearchableSelect v-model="itemForm.actual_data_center_id" :request="context.request" endpoint="/data-centers/" :map-option="mapDataCenter" :base-query="{ is_active: true }" :selected-option="itemForm.actual_data_center_id ? { value: itemForm.actual_data_center_id, label: editingItem?.actual_data_center || editingItem?.system_data_center || '' } : null" :disabled="itemForm.status === 'normal'" /></el-form-item>
        <template v-if="itemForm.actual_placement === 'mounted'">
          <el-form-item :label="t('inventory.actualRack')" :error="itemFormErrors.actual_rack"><SearchableSelect v-model="itemForm.actual_rack" :request="context.request" endpoint="/racks/" :map-option="mapRack" :selected-option="selectedActualRackOption" :base-query="{ is_active: true, status: 'in_use' }" clearable :disabled="Boolean(itemAuxError) || itemForm.status === 'normal'" :placeholder="t('inventory.notMountedPlaceholder')" :aria-label="t('inventory.actualRack')" /></el-form-item>
          <el-form-item :label="t('inventory.actualStartU')" :error="itemFormErrors.actual_start_u"><el-input-number v-model="actualStartUValue" :min="1" :step="1" :precision="0" :value-on-clear="null" :aria-label="t('inventory.actualStartU')" :disabled="itemForm.status === 'normal'"><template #suffix>U</template></el-input-number></el-form-item>
          <el-form-item :label="t('inventory.actualEndU')" :error="itemFormErrors.actual_end_u"><el-input-number v-model="actualEndUValue" :min="1" :step="1" :precision="0" :value-on-clear="null" :aria-label="t('inventory.actualEndU')" :disabled="itemForm.status === 'normal'"><template #suffix>U</template></el-input-number></el-form-item>
        </template>
      </div>
      <el-form-item :label="t('common.notes')" :error="itemFormErrors.notes"><el-input v-model="itemForm.notes" type="textarea" :rows="3" :placeholder="t('inventory.mismatchNotePlaceholder')" /></el-form-item>
    </el-form>
    <template #footer><el-button :disabled="itemSaving" @click="closeItemDialog">{{ t('common.cancel') }}</el-button><el-button :disabled="!itemCanSave" @click="submitItem">{{ t('common.save') }}</el-button><el-button type="primary" :loading="itemSaving" :disabled="!itemCanSave" @click="submitItemAndNext">{{ t('inventory.saveAndNext') }}</el-button></template>
  </ActionDialogShell>

  <ActionDialogShell
    v-model="showResolutionDialog"
    :title="t('inventory.processException')"
    class="inventory-resolution-dialog"
    size="large"
    :pending="resolutionSaving"
    :error="resolutionDialogError"
    :close-disabled="resolutionSaving"
    :confirm-close="confirmResolutionClose"
    @close="closeResolutionDialog"
  >
    <el-skeleton v-if="resolutionLoading" animated :rows="5" />
    <template v-else-if="resolutionItem">
      <section class="action-dialog__summary inventory-resolution-summary">
        <div class="inventory-resolution-summary__header">
          <AssetSummary class="inventory-resolution-asset__main" :asset="resolutionItem" compact :show-status="false" />
          <el-button v-if="can('assets.view')" link type="primary" @click="openAssetDetail(resolutionItem.asset)">{{ t('inventory.viewAssetDetails') }}</el-button>
        </div>
        <div class="inventory-resolution-summary__facts">
          <div>
            <span>{{ t('inventory.result') }}</span>
            <StatusTag :tone="statusTagType(resolutionItem.status)" :label="businessOptionLabel(INVENTORY_ITEM_STATUS_OPTIONS, resolutionItem.status)" />
          </div>
          <div><span>{{ t('inventory.checkedAt') }}</span><strong>{{ resolutionItem.checked_by_name || '—' }} · {{ formatDateTime(resolutionItem.checked_at) }}</strong></div>
        </div>
      </section>
      <InventoryComparison :item="resolutionItem" />
      <el-alert v-if="resolutionItem.current_location?.changed" type="warning" :closable="false" :title="t('inventory.reviewLedgerChanged')" />
      <el-alert v-if="resolutionItem.actual_location_snapshot?.source === 'legacy_backfill'" type="info" :closable="false" :title="t('inventory.legacyLocationExplanation')" />

      <template v-if="resolutionItem.resolution_status === 'resolved'">
        <section class="inventory-resolution-section inventory-resolution-readonly">
          <div class="inventory-resolution-section__title">{{ t('inventory.processResult') }}</div>
          <div class="inventory-resolution-readonly__grid">
            <div><span>{{ t('inventory.processStatus') }}</span><StatusTag :tone="resolutionStatusTagType(resolutionItem.resolution_status)" :label="resolutionStatusLabel(resolutionItem.resolution_status)" /></div>
            <div><span>{{ t('inventory.processMethod') }}</span><strong>{{ resolutionActionLabel(resolutionItem.resolution_action) }}</strong></div>
            <div><span>{{ t('inventory.processor') }}</span><strong>{{ resolutionItem.resolved_by_name || '—' }}</strong></div>
            <div><span>{{ t('inventory.processTime') }}</span><strong>{{ formatDateTime(resolutionItem.resolved_at) }}</strong></div>
          </div>
          <div class="inventory-resolution-readonly__note"><span>{{ t('inventory.processNote') }}</span><p>{{ resolutionItem.resolution_note || '—' }}</p></div>
          <el-alert v-if="resolutionItem.resolution_action === 'update_asset'" type="success" :closable="false" :title="t('inventory.assetLocationUpdated')" />
        </section>
      </template>

      <el-form
        v-else-if="!resolutionReadOnly"
        ref="resolutionFormRef"
        :model="resolutionForm"
        :rules="resolutionRules"
        :validate-on-rule-change="false"
        label-position="top"
        class="inventory-resolution-form"
      >
        <el-form-item :label="t('inventory.processMethod')" prop="action" :error="resolutionFormErrors.action">
          <el-select v-model="resolutionForm.action" :placeholder="t('validation.selectRequired', { field: t('inventory.processMethod') })" :disabled="resolutionSaving || resolutionNeedsReload">
            <el-option v-for="option in resolutionOptions" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-alert v-if="resolutionLocationIncomplete" type="info" :closable="false" :title="t('inventory.resolutionMissingLocation')" />
        <el-alert v-if="resolutionUpdateSelected" type="warning" :closable="false" :title="t('inventory.resolutionUpdateWarning')">
          <div class="inventory-resolution-change">
            <div><span>{{ t('inventory.updateBefore') }}</span><strong>{{ inventoryLocationText(resolutionItem, 'current') }}</strong></div>
            <div><span>{{ t('inventory.updateAfter') }}</span><strong>{{ locationText(resolutionItem, true) }}</strong></div>
          </div>
        </el-alert>
        <el-alert v-else-if="resolutionForm.action" type="info" :closable="false" :title="t(resolutionForm.action === 'confirm_missing' ? 'inventory.confirmMissingNotice' : resolutionForm.action === 'ignore' ? 'inventory.ignoreNotice' : 'inventory.keepAssetNotice')" />
        <el-form-item :label="t('inventory.processNote')" prop="note" :error="resolutionFormErrors.note">
          <el-input v-model="resolutionForm.note" type="textarea" :rows="3" :disabled="resolutionSaving" :placeholder="t('inventory.processNotePlaceholder')" />
        </el-form-item>
      </el-form>
      <el-alert v-else type="info" :closable="false" :title="t('inventory.fieldReadOnly')" />
    </template>
    <template #footer>
      <el-button :disabled="resolutionSaving" @click="cancelResolution">{{ resolutionReadOnly ? t('common.close') : t('common.cancel') }}</el-button>
      <el-button v-if="resolutionNeedsReload" :loading="resolutionLoading" :disabled="resolutionSaving" @click="reloadResolution">{{ t('inventory.reviewReload') }}</el-button>
      <el-button v-if="!resolutionReadOnly" :loading="resolutionSaving" :disabled="!resolutionCanSave" @click="submitResolution()">{{ t('inventory.confirmProcess') }}</el-button>
      <el-button v-if="!resolutionReadOnly && fieldMode" type="primary" :loading="resolutionSaving" :disabled="!resolutionCanSave" @click="submitResolution(true)">{{ t('inventory.reviewProcessNext') }}</el-button>
    </template>
  </ActionDialogShell>

  <ActionDialogShell
    v-model="showBulkResolutionDialog"
    :title="t('inventory.bulkProcess')"
    class="inventory-bulk-resolution-dialog"
    size="medium"
    :pending="bulkResolutionSaving"
    :error="bulkResolutionDialogError"
    :close-disabled="bulkResolutionSaving"
    @close="closeBulkResolutionDialog"
  >
    <template v-if="bulkResolutionResult">
      <section class="action-dialog__result">
        <el-alert
          :type="bulkResolutionResult.failed ? 'warning' : 'success'"
          :closable="false"
          :title="t('inventory.bulkProcessSummary', { succeeded: bulkResolutionResult.succeeded, failed: bulkResolutionResult.failed })"
        />
        <section v-if="bulkResolutionFailures.length" class="inventory-bulk-resolution-failures">
          <div class="inventory-resolution-section__title">{{ t('common.failedDetails') }}</div>
          <div v-for="failure in bulkResolutionFailures" :key="failure.item_id" class="inventory-bulk-resolution-failure">
            <strong>{{ failure.asset_no }}</strong>
            <span>{{ failure.reason }}</span>
          </div>
        </section>
      </section>
    </template>
    <el-form
      v-else
      ref="bulkResolutionFormRef"
      :model="bulkResolutionForm"
      :rules="bulkResolutionRules"
      :validate-on-rule-change="false"
      label-position="top"
      class="inventory-bulk-resolution-form"
    >
      <div class="action-dialog__summary inventory-bulk-resolution-meta">
        <span>{{ t('inventory.processedCount') }}</span>
        <strong>{{ bulkResolutionCount }}</strong>
        <span>{{ t('inventory.processMethod') }}</span>
        <strong>{{ resolutionActionLabel(bulkResolutionAction) }}</strong>
      </div>
      <el-alert v-if="bulkResolutionNotice" type="info" :closable="false" :title="bulkResolutionNotice" />
      <el-form-item :label="t('inventory.processNote')" prop="note" :error="bulkResolutionFormErrors.note">
        <el-input
          v-model="bulkResolutionForm.note"
          type="textarea"
          :rows="3"
          :disabled="bulkResolutionSaving"
          :placeholder="bulkResolutionAction === 'ignore' ? t('inventory.bulkIgnorePlaceholder') : t('inventory.bulkProcessPlaceholder')"
        />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button :disabled="bulkResolutionSaving" @click="closeBulkResolutionDialog">
        {{ bulkResolutionResult ? t('common.close') : t('common.cancel') }}
      </el-button>
      <el-button v-if="!bulkResolutionResult" type="primary" :loading="bulkResolutionSaving" :disabled="bulkResolutionSaving" @click="submitBulkResolution">
        {{ t('inventory.confirmProcess') }}
      </el-button>
    </template>
  </ActionDialogShell>

  <ActionDialogShell
    v-model="showBulkNormalDialog"
    :title="t('inventory.markNormal')"
    :description="t('inventory.markNormalDescription')"
    class="inventory-bulk-normal-dialog"
    size="medium"
    :pending="bulkNormalSaving"
    :error="bulkNormalDialogError"
    :close-disabled="bulkNormalSaving"
    @close="closeBulkNormalDialog"
  >
    <template v-if="bulkNormalResult">
      <section class="action-dialog__result">
        <el-alert
          :type="bulkNormalResult.failed ? 'warning' : 'success'"
          :closable="false"
          :title="t('inventory.markNormalSummary', { succeeded: bulkNormalResult.succeeded, failed: bulkNormalResult.failed })"
        />
        <section v-if="bulkNormalFailures.length" class="inventory-bulk-resolution-failures">
          <div class="inventory-resolution-section__title">{{ t('common.failedDetails') }}</div>
          <div v-for="failure in bulkNormalFailures" :key="failure.item_id" class="inventory-bulk-resolution-failure">
            <strong>{{ failure.asset_no }}</strong>
            <span>{{ failure.reason }}</span>
          </div>
        </section>
      </section>
    </template>
    <template v-else>
      <div class="action-dialog__summary inventory-bulk-normal-summary">
        <span>{{ t('inventory.selectedDevices') }}</span>
        <strong>{{ t('units.device', bulkNormalCount) }}</strong>
        <span>{{ t('inventory.processMethod') }}</span>
        <strong>{{ t('inventory.markNormalAction') }}</strong>
      </div>
      <el-alert
        type="info"
        :closable="false"
        :title="t('inventory.markNormalConfirm')"
      />
      <p class="inventory-bulk-normal-help">{{ t('inventory.markNormalHelp') }}</p>
    </template>
    <template #footer>
      <el-button :disabled="bulkNormalSaving" @click="closeBulkNormalDialog">
        {{ bulkNormalResult ? t('common.close') : t('common.cancel') }}
      </el-button>
      <el-button v-if="!bulkNormalResult" type="primary" :loading="bulkNormalSaving" :disabled="bulkNormalSaving" @click="saveBulkNormal">
        {{ t('inventory.confirmMarkNormal') }}
      </el-button>
    </template>
  </ActionDialogShell>
</template>
