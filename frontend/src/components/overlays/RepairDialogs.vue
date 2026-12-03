<script setup lang="ts">
import { computed, ref } from "vue";
import type { FormInstance, FormRules } from "element-plus";
import { useI18n } from "vue-i18n";
import ActionDialogShell from "../ActionDialogShell.vue";
import AssetSelect from "../AssetSelect.vue";
import AssetSummary from "../AssetSummary.vue";
import AttachmentSection from "../AttachmentSection.vue";
import FieldHelp from "../FieldHelp.vue";
import FormDialogShell from "../FormDialogShell.vue";
import MoneyInput from "../MoneyInput.vue";
import PagedTable from "../PagedTable.vue";
import RepairRoundHistory from "../RepairRoundHistory.vue";
import SearchableSelect, { type SearchableSelectOption, type SearchableSelectValue } from "../SearchableSelect.vue";
import StatusTag from "../StatusTag.vue";
import {
  businessOptionLabel,
  businessOptionTone,
  spareUnitLabel,
} from "../../business-enums";
import type { useAssets } from "../../composables/useAssets";
import type { useRepairs } from "../../composables/useRepairs";
import { useUnsavedDialogGuard } from "../../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../../form-validation";
import type { AssetAttachmentContext, PageContext, RequestFn } from "../../page-context";
import { statusTone } from "../../status";
import { formatSystemDateTime, systemDatePickerFormat } from "../../system-settings";
import type { Asset, SparePart, SpareStock } from "../../types";

type AssetsState = ReturnType<typeof useAssets>;
type RepairsState = ReturnType<typeof useRepairs>;

const props = defineProps<{
  request: RequestFn;
  assetContext: PageContext;
  assets: AssetsState;
  repairs: RepairsState;
}>();

const { t } = useI18n();
const request = props.request;

const {
  showFaultModal,
  faultForm,
  faultSaving,
  faultError,
  faultFormErrors,
  createFault,
  showRepairModal,
  selectedFault,
  repairForm,
  repairTimeError,
  repairSaving,
  repairError,
  repairFormErrors,
  saveRepair,
  reopenRepair,
  chooseRepairRound,
  showRepairPartUsageModal,
  repairPartUsageForm,
  repairPartUsageItems,
  repairPartUsageHistoryMode,
  changeRepairPartUsageHistoryMode,
  repairPartUsagePage,
  repairPartUsagePageSize,
  repairPartUsageTotal,
  repairPartUsageLoading,
  repairPartUsageError,
  repairPartUsageSaving,
  repairPartUsageFormErrors,
  repairPartUsageOptions,
  repairPartUsageStocks,
  repairPartUsageStocksLoading,
  repairPartUsageSourceOptions,
  openRepairPartUsageModal,
  changeRepairPartUsageSource,
  changeRepairPartUsagePart,
  saveRepairPartUsage,
  retryRepairPartUsageHistory,
  changeRepairPartUsagePage,
} = props.repairs;

function mapSparePart(item: Record<string, unknown>): SearchableSelectOption {
  const part = item as unknown as SparePart;
  return {
    value: String(part.id),
    label: part.name,
    secondary: [part.code, part.model, part.manufacturer_name].filter(Boolean).join(" · "),
    data: part,
  };
}

function mapSpareStock(item: Record<string, unknown>): SearchableSelectOption {
  const stock = item as unknown as SpareStock;
  return {
    value: String(stock.id),
    label: [stock.data_center_name, stock.server_room_name || t("spare.centerStock")].filter(Boolean).join(" / "),
    secondary: `${stock.quantity} ${spareUnitLabel(repairPartUsageSelectedPart.value?.unit || "piece")}`,
    disabled: stock.quantity <= 0,
    data: stock,
  };
}

const repairCostValue = computed<string | null>({
  get: () => repairForm.value.cost || null,
  set: (value) => {
    repairForm.value.cost = value ?? "";
  },
});

const repairPartUsageAvailableSourceOptions = computed(() =>
  repairPartUsageSourceOptions.filter(
    (option) => option.value !== "internal_stock" || props.assetContext.can("spares.manage"),
  ),
);

const faultSelectedAsset = computed<Asset | null>(() => {
  const assetId = Number(faultForm.value.asset);
  if (!Number.isInteger(assetId) || assetId <= 0) return null;
  return props.assets.assets.value.find((asset) => asset.id === assetId) || null;
});

const repairAssetSummary = computed(() => {
  const fault = selectedFault.value;
  if (!fault) return null;
  const asset = props.assets.assets.value.find((item) => item.id === fault.asset);
  return asset
    ? { ...asset, asset_no: fault.asset_no, name: fault.asset_name }
    : fault;
});

const repairFaultSummary = computed(() => {
  const fault = selectedFault.value;
  return fault?.reason?.trim() || fault?.description?.trim() || t("overlay.faultRecord");
});

const repairFaultDescription = computed(() => {
  const fault = selectedFault.value;
  const reason = fault?.reason?.trim() || "";
  const description = fault?.description?.trim() || "";
  return reason && description && reason !== description ? description : "";
});

const repairFaultStatusTone = computed(() => statusTone(selectedFault.value?.is_closed ? "completed" : "repair"));
const repairFaultStatusLabel = computed(() => selectedFault.value?.is_closed ? t("status.closed") : t("status.open"));
const repairCanManage = computed(() => props.assetContext.can("faults.manage"));
const repairFinishedAtHelp = computed(() => t("overlay.repairFinishedAtHelp"));

const repairAttachmentContext = computed<AssetAttachmentContext>(() => ({
  request,
  download: props.assetContext.downloadFile,
  confirmAction: props.assetContext.confirmAction,
  canView: props.assetContext.can("faults.view"),
  canManage: props.assetContext.can("faults.manage") && !selectedFault.value?.repair?.finished_at && selectedFault.value?.repair?.is_current !== false,
}));

const repairReadOnly = computed(() => Boolean(selectedFault.value?.is_closed || selectedFault.value?.repair?.finished_at || selectedFault.value?.repair?.is_current === false) || !repairCanManage.value);
const repairCanSubmit = computed(() => Boolean(selectedFault.value && !repairReadOnly.value));
const repairCanReopen = computed(() => Boolean(
  selectedFault.value?.is_closed && selectedFault.value.repair && selectedFault.value.repair.is_current !== false && repairCanManage.value,
));
const repairPartUsageCanManage = computed(() => Boolean(
  selectedFault.value && !selectedFault.value.is_closed && !selectedFault.value.repair?.finished_at && selectedFault.value.repair?.is_current !== false && repairCanManage.value,
));
const repairPartUsageSelectedPart = computed(() => {
  const partId = Number(repairPartUsageForm.value.spare_part_id);
  return repairPartUsageOptions.value.find((part) => part.id === partId) || null;
});
const repairPartUsageSelectedStock = computed(() => {
  const stockId = Number(repairPartUsageForm.value.spare_stock_id);
  return repairPartUsageStocks.value.find((stock) => stock.id === stockId) || null;
});

function keepRepairPartOption(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  const part = selected?.data as SparePart | undefined;
  if (part && !repairPartUsageOptions.value.some((item) => item.id === part.id)) {
    repairPartUsageOptions.value = [...repairPartUsageOptions.value, part];
  }
}

function updateRepairPartUsagePart(value: SearchableSelectValue | SearchableSelectValue[] | null | undefined) {
  changeRepairPartUsagePart(Array.isArray(value) ? value[0] : value);
}

function keepRepairStockOption(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  const stock = selected?.data as SpareStock | undefined;
  if (stock && !repairPartUsageStocks.value.some((item) => item.id === stock.id)) {
    repairPartUsageStocks.value = [...repairPartUsageStocks.value, stock];
  }
}

const repairPartUsageQuantity = computed<number | null>({
  get: () => repairPartUsageForm.value.quantity,
  set: (value) => {
    repairPartUsageForm.value.quantity = value == null ? null : Number(value);
  },
});

const repairPartUsageStockImpact = computed(() => {
  const stock = repairPartUsageSelectedStock.value;
  const quantity = Number(repairPartUsageForm.value.quantity || 0);
  if (!stock || !quantity) return "";
  return t("repair.partUsageStockImpact", {
    current: stock.quantity,
    remaining: Math.max(stock.quantity - quantity, 0),
    unit: spareUnitLabel(repairPartUsageSelectedPart.value?.unit || "piece"),
  });
});

const repairDialogTitle = computed(() => {
  if (!selectedFault.value) return t("overlay.repairRecord");
  if (selectedFault.value.is_closed || selectedFault.value.repair?.finished_at) return t("repair.viewResult");
  return selectedFault.value.repair ? t("repair.process") : t("repair.start");
});

const repairDialogDescription = computed(() => {
  if (selectedFault.value?.is_closed || selectedFault.value?.repair?.finished_at || selectedFault.value?.repair?.is_current === false) return t("overlay.repairClosedDescription");
  if (!repairCanManage.value) return t("overlay.repairReadOnlyDescription");
  return t("overlay.repairEditDescription");
});

const faultFormRef = ref<FormInstance>();
const repairFormRef = ref<FormInstance>();
const repairPartUsageFormRef = ref<FormInstance>();

const faultFormRules = computed<FormRules>(() => ({
  asset: [{ required: true, message: t("overlay.selectRelatedAsset"), trigger: "change" }],
  occurred_at: [{ required: true, message: t("overlay.selectFaultTime"), trigger: "change" }],
}));

const repairTimeRule = {
  validator: (_rule: unknown, _value: unknown, callback: (error?: Error) => void) => {
    const error = repairTimeError();
    if (error) {
      callback(new Error(error));
      return;
    }
    callback();
  },
  trigger: ["change", "blur"],
};

const repairFormRules = computed<FormRules>(() => ({
  started_at: [repairTimeRule],
  finished_at: [repairTimeRule],
}));

const repairPartUsageFormRules = computed<FormRules>(() => ({
  source: [{ required: true, message: t("repair.partUsageSourceRequired"), trigger: "change" }],
  spare_part_id: [
    {
      validator: (_rule: unknown, value: unknown, callback: (error?: Error) => void) => {
        if (repairPartUsageForm.value.source === "internal_stock" && !String(value || "").trim()) {
          callback(new Error(t("repair.partUsagePartRequired")));
          return;
        }
        callback();
      },
      trigger: "change",
    },
  ],
  part_name: [
    {
      validator: (_rule: unknown, value: unknown, callback: (error?: Error) => void) => {
        if (repairPartUsageForm.value.source === "vendor_provided" && !String(value || "").trim()) {
          callback(new Error(t("repair.partUsageNameRequired")));
          return;
        }
        callback();
      },
      trigger: ["change", "blur"],
    },
  ],
  spare_stock_id: [
    {
      validator: (_rule: unknown, value: unknown, callback: (error?: Error) => void) => {
        if (repairPartUsageForm.value.source === "internal_stock" && !String(value || "").trim()) {
          callback(new Error(t("repair.partUsageStockRequired")));
          return;
        }
        callback();
      },
      trigger: "change",
    },
  ],
  quantity: [
    {
      validator: (_rule: unknown, value: unknown, callback: (error?: Error) => void) => {
        const quantity = Number(value);
        if (!Number.isInteger(quantity) || quantity < 1) {
          callback(new Error(t("repair.partUsageQuantityInvalid")));
          return;
        }
        const stock = repairPartUsageSelectedStock.value;
        if (repairPartUsageForm.value.source === "internal_stock" && stock && quantity > stock.quantity) {
          callback(new Error(t("repair.partUsageQuantityExceedsStock")));
          return;
        }
        callback();
      },
      trigger: ["change", "blur"],
    },
  ],
}));

const repairSubmitLabel = computed(() => {
  if (!selectedFault.value?.repair) return t("repair.start");
  return repairForm.value.finished_at.trim() ? t("overlay.completeRepair") : t("overlay.saveRepair");
});

const faultDialogGuard = useUnsavedDialogGuard({
  visible: showFaultModal,
  saving: faultSaving,
  snapshot: () => JSON.stringify(faultForm.value),
});

const repairDialogGuard = useUnsavedDialogGuard({
  visible: showRepairModal,
  saving: repairSaving,
  snapshot: () => (repairReadOnly.value ? "" : JSON.stringify(repairForm.value)),
  resetOn: [() => selectedFault.value?.id, () => selectedFault.value?.repair?.id, repairReadOnly],
});

const partUsageDialogGuard = useUnsavedDialogGuard({
  visible: showRepairPartUsageModal,
  saving: repairPartUsageSaving,
  snapshot: () => JSON.stringify(repairPartUsageForm.value),
  resetOn: [() => selectedFault.value?.repair?.id],
});

async function submitFault() {
  if (!(await validateFormAndScroll(faultFormRef.value))) return;
  await createFault();
}

async function submitRepair() {
  if (repairReadOnly.value) return;
  if (!(await validateFormAndScroll(repairFormRef.value))) return;
  await saveRepair();
}

async function submitRepairPartUsage() {
  if (!(await validateFormAndScroll(repairPartUsageFormRef.value))) return;
  await saveRepairPartUsage();
}

function repairPartUsageOptionLabel(part: { code: string; name: string; model?: string }) {
  return [part.code, part.name, part.model].filter(Boolean).join(" · ");
}

function repairPartUsageOrigin(row: {
  source: string;
  stock_data_center_name: string;
  stock_server_room_name: string;
  vendor_name: string;
}) {
  if (row.source === "internal_stock") {
    return [row.stock_data_center_name, row.stock_server_room_name || t("spare.centerStock")].filter(Boolean).join(" / ") || t("common.notAvailable");
  }
  return row.vendor_name || t("common.notAvailable");
}

function formatRepairDateTime(value: string | null | undefined): string {
  if (!value) return t("common.notAvailable");
  return formatSystemDateTime(value) || t("common.notAvailable");
}
</script>

<template>
  <FormDialogShell
    v-model="showFaultModal"
    class="repair-dialog repair-dialog--fault"
    :title="t('repair.addFault')"
    size="medium"
    :saving="faultSaving"
    :error="faultError"
    :show-close="!faultSaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!faultSaving"
    :close-disabled="faultSaving"
    :confirm-close="faultDialogGuard.confirmClose"
  >
    <el-form ref="faultFormRef" class="horizontal-form fault-form" :model="faultForm" :rules="faultFormRules" label-position="right" :validate-on-rule-change="false" @submit.prevent="submitFault">
      <div class="horizontal-form__rows">
        <el-form-item :label="t('repair.asset')" prop="asset" required :validate-event="false" :error="faultFormErrors.asset">
          <AssetSelect
            v-model="faultForm.asset"
            :request="request"
            :selected-asset="faultSelectedAsset"
            :placeholder="t('assetSelect.placeholder')"
          />
        </el-form-item>
        <el-form-item :label="t('repair.occurredAt')" prop="occurred_at" required :validate-event="false" :error="faultFormErrors.occurred_at"><el-date-picker v-model="faultForm.occurred_at" type="datetime" :format="systemDatePickerFormat(true)" value-format="YYYY-MM-DDTHH:mm" /></el-form-item>
        <el-form-item :label="t('overlay.faultReason')" :error="faultFormErrors.reason"><el-input v-model="faultForm.reason" :placeholder="t('overlay.faultReasonPlaceholder')" /></el-form-item>
        <el-form-item :label="t('overlay.faultDescription')" :error="faultFormErrors.description"><el-input v-model="faultForm.description" type="textarea" :rows="4" :placeholder="t('overlay.faultDescriptionPlaceholder')" /></el-form-item>
      </div>
    </el-form>
    <template #footer>
      <el-button :disabled="faultSaving" @click="faultDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="faultSaving" :disabled="faultSaving" @click="submitFault">{{ t('common.create') }}</el-button>
    </template>
  </FormDialogShell>

  <ActionDialogShell
    v-model="showRepairModal"
    class="repair-dialog repair-dialog--action"
    :title="repairDialogTitle"
    :description="repairDialogDescription"
    size="medium"
    :pending="repairSaving"
    :error="repairError"
    :show-close="!repairSaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!repairSaving"
    :close-disabled="repairSaving"
    :confirm-close="repairDialogGuard.confirmClose"
  >
    <RepairRoundHistory v-if="selectedFault" :fault="selectedFault" :request="request" @select="chooseRepairRound" />
    <el-form ref="repairFormRef" class="repair-action-form" :class="{ 'repair-action-form--readonly': repairReadOnly }" :model="repairForm" :rules="repairFormRules" label-position="top" :validate-on-rule-change="false">
      <div v-if="selectedFault" class="repair-action-context">
        <div class="repair-action-context__heading">
          <div class="repair-action-context__fault">
            <span class="repair-action-context__label">{{ t('repair.fault') }}</span>
            <strong :title="repairFaultSummary">{{ repairFaultSummary }}</strong>
          </div>
          <StatusTag :tone="repairFaultStatusTone" :label="repairFaultStatusLabel" />
        </div>
        <div class="repair-action-context__meta">
          {{ t('overlay.occurredAtValue', { value: formatRepairDateTime(selectedFault.occurred_at) }) }}
        </div>
        <p v-if="repairFaultDescription" class="repair-action-context__description">{{ repairFaultDescription }}</p>
      </div>
      <AssetSummary v-if="repairAssetSummary" :asset="repairAssetSummary" compact :show-status="true" :show-location="true" />
      <section class="repair-part-usage-panel" :aria-labelledby="'repair-part-usage-title'">
        <div class="repair-part-usage-panel__header">
          <div>
            <h3 id="repair-part-usage-title" class="repair-part-usage-panel__title">{{ t('repair.partUsageHistory') }}</h3>
            <p class="repair-part-usage-panel__hint">{{ t('repair.partUsageHistoryHint') }}</p>
          </div>
          <el-button v-if="repairPartUsageCanManage" type="primary" plain size="small" @click="openRepairPartUsageModal">
            {{ t('repair.recordPartUsage') }}
          </el-button>
        </div>
        <el-radio-group :model-value="repairPartUsageHistoryMode" @update:model-value="changeRepairPartUsageHistoryMode($event as 'selected' | 'legacy' | 'all')">
          <el-radio-button value="selected">{{ t('repairRounds.selectedUsage') }}</el-radio-button>
          <el-radio-button value="legacy">{{ t('repairRounds.legacyUsage') }}</el-radio-button>
          <el-radio-button value="all">{{ t('repairRounds.allUsage') }}</el-radio-button>
        </el-radio-group>
        <el-alert v-if="repairPartUsageError" type="error" :closable="false" show-icon>
          <template #default>
            <div class="repair-part-usage-panel__error">
              <span>{{ repairPartUsageError }}</span>
              <el-button link type="danger" @click="retryRepairPartUsageHistory">{{ t('common.retry') }}</el-button>
            </div>
          </template>
        </el-alert>
        <div v-if="repairPartUsageLoading" class="repair-part-usage-panel__loading">{{ t('common.loading') }}</div>
        <PagedTable
          v-if="repairPartUsageItems.length || repairPartUsageLoading"
          class="repair-part-usage-paged-table"
          :current-page="repairPartUsagePage"
          :page-size="repairPartUsagePageSize"
          :total="repairPartUsageTotal"
          :disabled="repairPartUsageLoading"
          hide-on-single-page
          layout="prev, pager, next"
          @update:current-page="changeRepairPartUsagePage"
        >
          <table
            v-if="!repairPartUsageLoading"
            class="repair-part-usage-table"
            :aria-label="t('repair.partUsageHistory')"
          >
            <colgroup>
              <col class="repair-part-usage-table__part-column" />
              <col class="repair-part-usage-table__source-column" />
              <col class="repair-part-usage-table__quantity-column" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col">{{ t('repair.partUsagePart') }}</th>
                <th scope="col">{{ t('repair.partUsageSource') }}</th>
                <th scope="col" class="repair-part-usage-table__quantity">{{ t('repair.partUsageQuantity') }}</th>
              </tr>
            </thead>
            <tbody>
              <template v-for="row in repairPartUsageItems" :key="row.id">
                <tr>
                  <td>
                    <div class="repair-part-usage-table__part" :title="repairPartUsageOptionLabel({ code: row.part_code, name: row.part_name, model: row.part_model })">
                      <strong>{{ row.part_name || row.part_code || t('common.notAvailable') }}</strong>
                      <span v-if="row.part_code || row.part_model">
                        {{ row.part_code }}<template v-if="row.part_code && row.part_model"> · </template>{{ row.part_model }}
                      </span>
                    </div>
                  </td>
                  <td>
                    <div class="repair-part-usage-table__source">
                      <StatusTag :tone="businessOptionTone(repairPartUsageSourceOptions, row.source)" :label="businessOptionLabel(repairPartUsageSourceOptions, row.source)" />
                      <span class="repair-part-usage-table__origin" :title="repairPartUsageOrigin(row)">{{ repairPartUsageOrigin(row) }}</span>
                    </div>
                  </td>
                  <td class="repair-part-usage-table__quantity">{{ row.quantity }} {{ spareUnitLabel(row.unit) }}</td>
                </tr>
                <tr class="repair-part-usage-table__meta-row">
                  <td colspan="3">
                    <div class="repair-part-usage-table__meta">
                      <span class="repair-part-usage-table__meta-item">
                        <span class="repair-part-usage-table__meta-label">{{ t('repair.partUsageTime') }}</span>
                        <time class="repair-part-usage-table__meta-value" :datetime="row.created_at">{{ formatRepairDateTime(row.created_at) }}</time>
                      </span>
                      <span class="repair-part-usage-table__meta-item">
                        <span class="repair-part-usage-table__meta-label">{{ t('repair.partUsageOperator') }}</span>
                        <span class="repair-part-usage-table__meta-value">{{ row.operator_name || t('common.notAvailable') }}</span>
                      </span>
                    </div>
                  </td>
                </tr>
                <tr v-if="row.notes" class="repair-part-usage-table__notes-row">
                  <td colspan="3">
                    <div class="repair-part-usage-table__notes">
                      <span class="repair-part-usage-table__meta-label">{{ t('common.notes') }}</span>
                      <span class="repair-part-usage-table__meta-value">{{ row.notes }}</span>
                    </div>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </PagedTable>
        <el-empty v-else-if="!repairPartUsageError" :description="t('repair.noPartUsage')" :image-size="56" />
      </section>
      <el-form-item :label="t('overlay.repairProvider')" :error="repairFormErrors.provider"><el-input v-model="repairForm.provider" :readonly="repairReadOnly" :placeholder="t('overlay.repairProviderPlaceholder')" /></el-form-item>
      <el-form-item :label="t('overlay.repairStartedAt')" prop="started_at" :error="repairFormErrors.started_at"><el-date-picker v-model="repairForm.started_at" type="datetime" :format="systemDatePickerFormat(true)" value-format="YYYY-MM-DDTHH:mm" :disabled="repairReadOnly" /></el-form-item>
      <el-form-item :label="t('overlay.repairFinishedAt')" prop="finished_at" :error="repairFormErrors.finished_at">
        <el-date-picker v-model="repairForm.finished_at" type="datetime" :format="systemDatePickerFormat(true)" value-format="YYYY-MM-DDTHH:mm" :disabled="repairReadOnly" />
        <FieldHelp v-if="!repairReadOnly" :text="repairFinishedAtHelp" />
      </el-form-item>
      <el-form-item :label="t('overlay.repairCost')" :error="repairFormErrors.cost">
        <MoneyInput v-model="repairCostValue" :readonly="repairReadOnly" :placeholder="t('overlay.repairCostPlaceholder')" />
      </el-form-item>
      <el-form-item :label="t('common.notes')" :error="repairFormErrors.notes"><el-input v-model="repairForm.notes" type="textarea" :rows="4" :readonly="repairReadOnly" :placeholder="t('overlay.repairNotesPlaceholder')" /></el-form-item>
      <AttachmentSection
        v-if="selectedFault?.repair && repairAttachmentContext.canView"
        :asset-id="selectedFault.asset"
        :repair-id="selectedFault.repair.id"
        scope="repair"
        :request="repairAttachmentContext.request"
        :download="repairAttachmentContext.download"
        :confirm-action="repairAttachmentContext.confirmAction"
        :can-view="repairAttachmentContext.canView"
        :can-manage="repairAttachmentContext.canManage && !repairReadOnly"
      />
    </el-form>
    <template #footer>
      <el-button :disabled="repairSaving" @click="repairDialogGuard.requestClose()">{{ repairReadOnly ? t('common.close') : t('common.cancel') }}</el-button>
      <el-button v-if="repairCanReopen" type="primary" :loading="repairSaving" :disabled="repairSaving" @click="reopenRepair">{{ t('repair.reopen') }}</el-button>
      <el-button v-if="repairCanSubmit" type="primary" :loading="repairSaving" :disabled="repairSaving" @click="submitRepair">{{ repairSubmitLabel }}</el-button>
    </template>
  </ActionDialogShell>

  <ActionDialogShell
    v-model="showRepairPartUsageModal"
    class="repair-dialog repair-dialog--part-usage"
    :title="t('repair.recordPartUsage')"
    size="medium"
    :pending="repairPartUsageSaving"
    :error="repairPartUsageError"
    :show-close="!repairPartUsageSaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!repairPartUsageSaving"
    :close-disabled="repairPartUsageSaving"
    :confirm-close="partUsageDialogGuard.confirmClose"
  >
    <el-form
      ref="repairPartUsageFormRef"
      class="repair-part-usage-form"
      :model="repairPartUsageForm"
      :rules="repairPartUsageFormRules"
      label-position="top"
      :validate-on-rule-change="false"
      @submit.prevent="submitRepairPartUsage"
    >
      <el-alert :title="t('repair.partUsageImmutableHint')" type="info" :closable="false" show-icon />
      <el-alert
        :title="t(repairPartUsageForm.source === 'internal_stock' ? 'repair.partUsageInternalImpact' : 'repair.partUsageVendorImpact')"
        :type="repairPartUsageForm.source === 'internal_stock' ? 'warning' : 'info'"
        :closable="false"
        show-icon
      />
      <el-form-item :label="t('repair.partUsageSource')" prop="source" required :error="repairPartUsageFormErrors.source">
        <el-select v-model="repairPartUsageForm.source" class="repair-part-usage-form__wide" @change="changeRepairPartUsageSource">
          <el-option
            v-for="option in repairPartUsageAvailableSourceOptions"
            :key="option.value"
            :label="businessOptionLabel(repairPartUsageAvailableSourceOptions, option.value)"
            :value="option.value"
          />
        </el-select>
      </el-form-item>
      <template v-if="repairPartUsageForm.source === 'internal_stock'">
        <el-form-item :label="t('repair.partUsagePart')" prop="spare_part_id" required :error="repairPartUsageFormErrors.spare_part_id">
          <SearchableSelect
            v-model="repairPartUsageForm.spare_part_id"
            class="repair-part-usage-form__wide"
            :request="request"
            endpoint="/spare-parts/"
            :map-option="mapSparePart"
            :selected-option="repairPartUsageSelectedPart ? mapSparePart(repairPartUsageSelectedPart as unknown as Record<string, unknown>) : null"
            :base-query="{ is_active: true }"
            clearable
            :placeholder="t('repair.partUsagePartPlaceholder')"
            @update:model-value="updateRepairPartUsagePart"
            @select="keepRepairPartOption"
          />
        </el-form-item>
        <el-form-item :label="t('repair.partUsageStock')" prop="spare_stock_id" required :error="repairPartUsageFormErrors.spare_stock_id">
          <SearchableSelect
            v-model="repairPartUsageForm.spare_stock_id"
            class="repair-part-usage-form__wide"
            :request="request"
            endpoint="/spare-stocks/"
            :map-option="mapSpareStock"
            :selected-option="repairPartUsageSelectedStock ? mapSpareStock(repairPartUsageSelectedStock as unknown as Record<string, unknown>) : null"
            :base-query="{ part: repairPartUsageForm.spare_part_id }"
            clearable
            :disabled="!repairPartUsageForm.spare_part_id || repairPartUsageStocksLoading"
            :placeholder="repairPartUsageForm.spare_part_id ? t('repair.partUsageStockPlaceholder') : t('repair.partUsageSelectPartFirst')"
            @select="keepRepairStockOption"
          />
        </el-form-item>
      </template>
      <template v-else>
        <el-form-item :label="t('repair.partUsageName')" prop="part_name" required :error="repairPartUsageFormErrors.part_name">
          <el-input v-model="repairPartUsageForm.part_name" maxlength="160" :placeholder="t('repair.partUsageNamePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('repair.partUsageModel')" prop="part_model" :error="repairPartUsageFormErrors.part_model">
          <el-input v-model="repairPartUsageForm.part_model" maxlength="160" :placeholder="t('repair.partUsageModelPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('repair.partUsageCode')" prop="part_code" :error="repairPartUsageFormErrors.part_code">
          <el-input v-model="repairPartUsageForm.part_code" maxlength="80" :placeholder="t('repair.partUsageCodePlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('repair.partUsageVendor')" prop="vendor_name" :error="repairPartUsageFormErrors.vendor_name">
          <el-input v-model="repairPartUsageForm.vendor_name" maxlength="160" :placeholder="t('repair.partUsageVendorPlaceholder')" />
        </el-form-item>
      </template>
      <el-form-item :label="t('repair.partUsageQuantity')" prop="quantity" required :error="repairPartUsageFormErrors.quantity">
        <el-input-number
          v-model="repairPartUsageQuantity"
          :min="1"
          :max="repairPartUsageForm.source === 'internal_stock' && repairPartUsageSelectedStock ? repairPartUsageSelectedStock.quantity : undefined"
          :step="1"
          :precision="0"
          :value-on-clear="null"
          :disabled="repairPartUsageForm.source === 'internal_stock' && !repairPartUsageSelectedStock"
        />
      </el-form-item>
      <el-alert v-if="repairPartUsageStockImpact" :title="repairPartUsageStockImpact" type="warning" :closable="false" show-icon />
      <el-form-item :label="t('common.notes')" prop="notes" :error="repairPartUsageFormErrors.notes">
        <el-input v-model="repairPartUsageForm.notes" type="textarea" :rows="3" maxlength="2000" :placeholder="t('repair.partUsageNotesPlaceholder')" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button :disabled="repairPartUsageSaving" @click="partUsageDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="repairPartUsageSaving" :disabled="repairPartUsageSaving" @click="submitRepairPartUsage">{{ t('common.save') }}</el-button>
    </template>
  </ActionDialogShell>
</template>
