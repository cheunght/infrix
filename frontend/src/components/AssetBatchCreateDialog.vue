<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Delete, Plus, Printer } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import type { InputInstance } from "element-plus";
import type {
  Asset,
  AssetBatchCreateResponse,
  AssetModel,
  AssetNextNoResponse,
  AssetStatus,
  CustomFieldSchema,
  DataCenter,
  DictionaryItem,
} from "../types";
import type { RequestFn } from "../page-context";
import { ASSET_STATUS_OPTIONS, businessOptionLabel } from "../business-enums";
import { defaultCustomFieldValue } from "../custom-field-validation";
import { normalizeApiError } from "../error-handling";
import { systemDatePickerFormat, systemSettingsState } from "../system-settings";
import MoneyInput from "./MoneyInput.vue";
import DynamicFieldRenderer from "./fields/DynamicFieldRenderer.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";

type BatchRow = {
  uid: number;
  asset_no: string;
  name: string;
  serial_number: string;
  business_ip: string;
  management_ip: string;
  oob_ip: string;
};

const props = defineProps<{
  modelValue: boolean;
  request: RequestFn;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  completed: [response: AssetBatchCreateResponse];
  "print-labels": [assets: Asset[]];
}>();

const { t } = useI18n();
let rowUid = 1;
const scanInputRef = ref<InputInstance>();
const scanValue = ref("");
const addCount = ref(5);
const submitting = ref(false);
const submitError = ref("");
const result = ref<AssetBatchCreateResponse | null>(null);
const previewAutoEnabled = ref(systemSettingsState.assetNoAutoEnabled);
const previewNumbers = ref<string[]>([]);
const customFields = ref<CustomFieldSchema[]>([]);
const customValues = ref<Record<string, unknown>>({});
const customFieldsLoading = ref(false);
const customFieldsError = ref("");
const customFieldsRefresh = ref(0);

const statusOptions = computed(() =>
  ASSET_STATUS_OPTIONS.filter((item) => item.value !== "repair" && item.value !== "retired"),
);

const common = reactive({
  asset_model: "",
  device_type: "",
  manufacturer: "",
  model_text: "",
  name_prefix: "",
  status: (systemSettingsState.defaultAssetStatus || "in_stock") as AssetStatus,
  asset_data_center: "",
  owning_department: "",
  warranty_months: "",
  purpose: "",
  purchase_date: "",
  supplier: "",
  purchase_order_no: "",
  purchase_amount: "",
  maintenance_provider: "",
  maintenance_expiry_date: "",
});

const rows = ref<BatchRow[]>([]);

const selectedModelName = ref("");

function createEmptyRow(serial = ""): BatchRow {
  return {
    uid: rowUid++,
    asset_no: "",
    name: "",
    serial_number: serial,
    business_ip: "",
    management_ip: "",
    oob_ip: "",
  };
}

function resetState() {
  common.asset_model = "";
  common.device_type = "";
  common.manufacturer = "";
  common.model_text = "";
  common.name_prefix = "";
  common.status = (systemSettingsState.defaultAssetStatus || "in_stock") as AssetStatus;
  common.asset_data_center = "";
  common.owning_department = "";
  common.warranty_months = "";
  common.purpose = "";
  common.purchase_date = "";
  common.supplier = "";
  common.purchase_order_no = "";
  common.purchase_amount = "";
  common.maintenance_provider = "";
  common.maintenance_expiry_date = "";
  rows.value = [createEmptyRow()];
  selectedModelName.value = "";
  scanValue.value = "";
  submitError.value = "";
  result.value = null;
  customValues.value = {};
}

async function refreshPreviews() {
  const count = Math.max(1, Math.min(100, rows.value.length || 1));
  const params = new URLSearchParams({ count: String(count) });
  if (common.asset_model) params.set("asset_model", common.asset_model);
  else if (common.device_type) params.set("device_type", common.device_type);
  if (common.asset_data_center) params.set("data_center", common.asset_data_center);
  try {
    const data = await props.request<AssetNextNoResponse>(`/assets/next-asset-no/?${params.toString()}`);
    if (data) {
      previewAutoEnabled.value = Boolean(data.enabled);
      previewNumbers.value = data.previews || [];
    }
  } catch {
    previewNumbers.value = [];
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      resetState();
      void refreshPreviews();
      void nextTick(() => scanInputRef.value?.focus());
    }
  },
);

watch(
  () => [common.asset_model, common.device_type, common.asset_data_center, rows.value.length],
  () => {
    if (props.modelValue && !result.value) {
      void refreshPreviews();
    }
  },
);

watch(
  [() => props.modelValue && !result.value, () => common.asset_model, () => common.device_type, customFieldsRefresh],
  async ([open, model, deviceType], _previous, onCleanup) => {
    customFields.value = [];
    customFieldsError.value = "";
    customFieldsLoading.value = open;
    if (!open) return;
    const controller = new AbortController();
    onCleanup(() => controller.abort());
    const params = new URLSearchParams();
    if (model) params.set("asset_model", model);
    else if (deviceType) params.set("device_type", deviceType);
    try {
      const schema = await props.request<CustomFieldSchema[]>(
        `/custom-fields/schema/${params.size ? `?${params}` : ""}`, { signal: controller.signal },
      );
      if (controller.signal.aborted) return;
      const fields = schema.filter((field) => field.is_active !== false && (field.required || field.form_visible !== false));
      const previous = customValues.value;
      customValues.value = Object.fromEntries(fields.flatMap((field) => {
        const value = Object.prototype.hasOwnProperty.call(previous, field.key)
          ? previous[field.key]
          : defaultCustomFieldValue(field);
        if (value !== undefined) return [[field.key, value]];
        return field.required && field.field_type === "boolean" ? [[field.key, false]] : [];
      }));
      customFields.value = fields;
    } catch {
      if (!controller.signal.aborted) customFieldsError.value = t("asset.extendedFieldsLoadFailed");
    } finally {
      if (!controller.signal.aborted) customFieldsLoading.value = false;
    }
  },
  { immediate: true },
);

function mapAssetModel(item: Record<string, unknown>): SearchableSelectOption {
  const model = item as unknown as AssetModel;
  return {
    value: String(model.id),
    label: model.name,
    secondary: [model.model_number, model.manufacturer_name, model.device_type_name].filter(Boolean).join(" · "),
    data: model,
  };
}

function mapDictionary(item: Record<string, unknown>): SearchableSelectOption {
  const dict = item as unknown as DictionaryItem;
  return { value: String(dict.id), label: dict.name, secondary: dict.code || "", data: dict };
}

function mapDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const center = item as unknown as DataCenter;
  return { value: String(center.id), label: center.name, secondary: center.address || "", data: center };
}

function mapDepartment(item: Record<string, unknown>): SearchableSelectOption {
  return { value: String(item.id), label: String(item.name) };
}

function handleModelSelect(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const picked = Array.isArray(option) ? option[0] : option;
  const model = picked?.data as AssetModel | undefined;
  selectedModelName.value = model?.name || "";
  if (!model) {
    common.warranty_months = "";
    return;
  }
  common.device_type = model.device_type ? String(model.device_type) : "";
  common.manufacturer = model.manufacturer ? String(model.manufacturer) : "";
  common.model_text = "";
  common.warranty_months = model.default_warranty_months != null
    ? String(model.default_warranty_months)
    : "";
}

function addScannedSerial() {
  const serial = scanValue.value.trim();
  if (!serial) return;
  if (rows.value.some((row) => row.serial_number.trim().toLowerCase() === serial.toLowerCase())) {
    ElMessage.warning(t("assetBatchCreate.duplicateSerial", { serial }));
    scanValue.value = "";
    return;
  }
  const firstEmpty = rows.value.find(
    (row) => !row.serial_number.trim() && !row.asset_no.trim() && !row.name.trim(),
  );
  if (firstEmpty) {
    firstEmpty.serial_number = serial;
  } else {
    if (rows.value.length >= 100) {
      ElMessage.warning(t("assetBatchCreate.maxRowsReached"));
      return;
    }
    rows.value.push(createEmptyRow(serial));
  }
  scanValue.value = "";
}

function appendBlankRows() {
  const remaining = Math.max(0, 100 - rows.value.length);
  const count = Math.min(remaining, Math.max(1, Math.min(100, Number(addCount.value) || 1)));
  if (!count) {
    ElMessage.warning(t("assetBatchCreate.maxRowsReached"));
    return;
  }
  for (let i = 0; i < count; i += 1) {
    rows.value.push(createEmptyRow());
  }
}

function fillPreviewAssetNos() {
  if (!previewNumbers.value.length) return;
  let cursor = 0;
  for (const row of rows.value) {
    if (!row.asset_no.trim() && cursor < previewNumbers.value.length) {
      row.asset_no = previewNumbers.value[cursor];
      cursor += 1;
    }
  }
}

function removeRow(uid: number) {
  if (rows.value.length <= 1) {
    rows.value = [createEmptyRow()];
    return;
  }
  rows.value = rows.value.filter((item) => item.uid !== uid);
}

function autoPreviewForRow(index: number): string {
  return previewNumbers.value[index] || "";
}

function autoNamePlaceholder(index: number): string {
  const num = String(index + 1).padStart(2, "0");
  if (common.name_prefix.trim()) return `${common.name_prefix.trim()}${num}`;
  if (selectedModelName.value) return `${selectedModelName.value}-${num}`;
  if (common.model_text.trim()) return `${common.model_text.trim()}-${num}`;
  return `${t("assetBatchCreate.defaultAssetName")}-${num}`;
}

const canSubmit = computed(() => {
  if (submitting.value || !rows.value.length || rows.value.length > 100) return false;
  if (customFieldsLoading.value || customFieldsError.value) return false;
  if (customFields.value.some((field) => {
    const value = customValues.value[field.key];
    return field.required && (value == null || (typeof value === "string" && !value.trim()) ||
      (Array.isArray(value) && !value.length));
  })) return false;
  if (!common.asset_model && !common.device_type) return false;
  if (!previewAutoEnabled.value && rows.value.some((row) => !row.asset_no.trim())) return false;
  return true;
});

async function submitBatchCreate() {
  if (!canSubmit.value) {
    if (!common.asset_model && !common.device_type) {
      submitError.value = t("assetBatchCreate.modelOrTypeRequired");
    } else if (!previewAutoEnabled.value && rows.value.some((row) => !row.asset_no.trim())) {
      submitError.value = t("assetBatchCreate.assetNoRequiredWhenAutoDisabled");
    }
    return;
  }
  submitting.value = true;
  submitError.value = "";
  try {
    const configuration: Record<string, unknown> = {};
    if (common.purchase_date) configuration.purchase_date = common.purchase_date;
    if (common.supplier.trim()) configuration.supplier = common.supplier.trim();
    if (common.purchase_order_no.trim()) configuration.purchase_order_no = common.purchase_order_no.trim();
    if (common.purchase_amount.trim()) configuration.purchase_amount = common.purchase_amount.trim();
    if (common.maintenance_provider.trim()) configuration.maintenance_provider = common.maintenance_provider.trim();
    if (common.maintenance_expiry_date) configuration.maintenance_expiry_date = common.maintenance_expiry_date;

    const payload = {
      common: {
        name_prefix: common.name_prefix.trim(),
        asset_model: common.asset_model ? Number(common.asset_model) : null,
        device_type: common.asset_model ? null : (common.device_type ? Number(common.device_type) : null),
        manufacturer: common.asset_model ? null : (common.manufacturer ? Number(common.manufacturer) : null),
        model_text: common.asset_model ? "" : common.model_text.trim(),
        status: common.status,
        asset_data_center: common.asset_data_center ? Number(common.asset_data_center) : null,
        owning_department: common.owning_department ? Number(common.owning_department) : null,
        warranty_months: common.warranty_months.trim() ? Number(common.warranty_months) : null,
        purpose: common.purpose.trim(),
        ...(Object.keys(customValues.value).length ? { custom_values: customValues.value } : {}),
        ...(Object.keys(configuration).length ? { configuration } : {}),
      },
      items: rows.value.map((row) => ({
        asset_no: row.asset_no.trim(),
        name: row.name.trim(),
        serial_number: row.serial_number.trim(),
        business_ip: row.business_ip.trim(),
        management_ip: row.management_ip.trim(),
        oob_ip: row.oob_ip.trim(),
      })),
    };
    const response = await props.request<AssetBatchCreateResponse>("/assets/batch-create/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    if (response) {
      result.value = response;
      emit("completed", response);
    }
  } catch (error) {
    submitError.value = normalizeApiError(error).message || t("assetBatchCreate.submitFailed");
  } finally {
    submitting.value = false;
  }
}

function close() {
  if (submitting.value) return;
  emit("update:modelValue", false);
}

function printCreatedLabels() {
  if (!result.value?.created_assets?.length) return;
  emit("print-labels", result.value.created_assets);
  emit("update:modelValue", false);
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    :title="t('assetBatchCreate.title')"
    width="min(1040px, 95vw)"
    destroy-on-close
    :close-on-click-modal="false"
    :close-on-press-escape="!submitting"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="result" class="batch-create-result">
      <el-alert
        :type="result.failed ? (result.succeeded ? 'warning' : 'error') : 'success'"
        :title="t('assetBatchCreate.resultSummary', { succeeded: result.succeeded, failed: result.failed, requested: result.requested })"
        show-icon
        :closable="false"
      />
      <el-table :data="result.results" border size="small" max-height="360">
        <el-table-column prop="index" :label="t('assetBatchCreate.rowIndex')" width="64" />
        <el-table-column prop="asset_no" :label="t('asset.code')" min-width="150" />
        <el-table-column prop="name" :label="t('asset.name')" min-width="160" />
        <el-table-column prop="serial_number" :label="t('asset.serialNumber')" min-width="150" />
        <el-table-column :label="t('assetBatchCreate.resultColumn')" width="96">
          <template #default="{ row }">
            <el-tag :type="row.success ? 'success' : 'danger'" size="small">
              {{ row.success ? t('assetBatchCreate.statusSucceeded') : t('assetBatchCreate.statusFailed') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="reason" :label="t('common.reason')" min-width="200" />
      </el-table>
    </div>

    <div v-else class="batch-create-body">
      <el-alert
        v-if="!previewAutoEnabled"
        type="info"
        show-icon
        :closable="false"
        :title="t('assetBatchCreate.autoNumberDisabledNotice')"
      />
      <el-alert
        v-if="submitError"
        type="error"
        show-icon
        :closable="false"
        :title="submitError"
      />

      <section class="batch-create-section">
        <h4 class="batch-create-section__title">{{ t('assetBatchCreate.commonSection') }}</h4>
        <el-form label-position="top" size="small" class="batch-create-common-grid">
          <el-form-item :label="t('assetForm.assetModel')">
            <SearchableSelect
              v-model="common.asset_model"
              :request="request"
              endpoint="/asset-models/"
              :map-option="mapAssetModel"
              :base-query="{ is_active: true }"
              :placeholder="t('assetForm.selectAssetModel')"
              @select="handleModelSelect"
            />
          </el-form-item>
          <el-form-item v-if="!common.asset_model" :label="t('asset.deviceType')" required>
            <SearchableSelect
              v-model="common.device_type"
              :request="request"
              endpoint="/device-types/"
              :map-option="mapDictionary"
              :base-query="{ is_active: true }"
              :placeholder="t('assetBatchCreate.selectDeviceType')"
            />
          </el-form-item>
          <el-form-item v-if="!common.asset_model" :label="t('asset.manufacturer')">
            <SearchableSelect
              v-model="common.manufacturer"
              :request="request"
              endpoint="/manufacturers/"
              :map-option="mapDictionary"
              :base-query="{ is_active: true }"
              :placeholder="t('assetBatchCreate.selectManufacturer')"
            />
          </el-form-item>
          <el-form-item v-if="!common.asset_model" :label="t('asset.model')">
            <el-input v-model="common.model_text" :placeholder="t('assetForm.modelPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('assetBatchCreate.namePrefix')">
            <el-input v-model="common.name_prefix" :placeholder="t('assetBatchCreate.namePrefixPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('asset.status')">
            <el-select v-model="common.status" style="width: 100%">
              <el-option v-for="option in statusOptions" :key="option.value" :label="businessOptionLabel(statusOptions, option.value)" :value="option.value" />
            </el-select>
          </el-form-item>
          <el-form-item :label="t('location.dataCenter')">
            <SearchableSelect
              v-model="common.asset_data_center"
              :request="request"
              endpoint="/data-centers/"
              :map-option="mapDataCenter"
              :base-query="{ is_active: true }"
              :placeholder="t('assetBatchCreate.selectDataCenter')"
            />
          </el-form-item>
          <el-form-item :label="t('asset.owningDepartment')">
            <SearchableSelect
              v-model="common.owning_department"
              :request="request"
              endpoint="/departments/"
              :map-option="mapDepartment"
              :placeholder="t('assetForm.selectDepartment')"
            />
          </el-form-item>
          <el-form-item :label="t('asset.purchaseDate')">
            <el-date-picker
              v-model="common.purchase_date"
              type="date"
              value-format="YYYY-MM-DD"
              :format="systemDatePickerFormat()"
              style="width: 100%"
            />
          </el-form-item>
          <el-form-item :label="t('asset.supplier')">
            <el-input v-model="common.supplier" />
          </el-form-item>
          <el-form-item :label="t('asset.purchaseAmount')">
            <MoneyInput v-model="common.purchase_amount" />
          </el-form-item>
          <el-form-item :label="t('assetBatchCreate.maintenanceExpiryDate')">
            <el-date-picker
              v-model="common.maintenance_expiry_date"
              type="date"
              value-format="YYYY-MM-DD"
              :format="systemDatePickerFormat()"
              style="width: 100%"
            />
          </el-form-item>
        </el-form>
      </section>

      <section v-if="customFieldsLoading || customFieldsError || customFields.length" class="batch-create-section">
        <h4 class="batch-create-section__title">{{ t('asset.customFields') }}</h4>
        <el-skeleton v-if="customFieldsLoading" :rows="1" animated />
        <el-alert v-else-if="customFieldsError" :title="customFieldsError" type="error" :closable="false" show-icon>
          <el-button link type="primary" @click="customFieldsRefresh += 1">{{ t('common.retry') }}</el-button>
        </el-alert>
        <el-form v-else label-position="top" size="small" class="batch-create-common-grid">
          <el-form-item v-for="field in customFields" :key="field.id" :label="field.name" :required="field.required">
            <DynamicFieldRenderer v-model="customValues[field.key]" :field="field" :disabled="submitting" />
          </el-form-item>
        </el-form>
      </section>

      <section class="batch-create-section">
        <div class="batch-create-rows-toolbar">
          <div class="batch-create-scan">
            <el-input
              ref="scanInputRef"
              v-model="scanValue"
              size="small"
              clearable
              :placeholder="t('assetBatchCreate.scanSerialPlaceholder')"
              @keyup.enter="addScannedSerial"
            >
              <template #append>
                <el-button @click="addScannedSerial">{{ t('assetBatchCreate.addScanned') }}</el-button>
              </template>
            </el-input>
          </div>
          <div class="batch-create-quick-add">
            <el-input-number v-model="addCount" size="small" :min="1" :max="50" controls-position="right" style="width: 82px" />
            <el-button size="small" :icon="Plus" @click="appendBlankRows">{{ t('assetBatchCreate.appendRows') }}</el-button>
            <el-button v-if="previewNumbers.length" size="small" @click="fillPreviewAssetNos">{{ t('assetBatchCreate.fillPreviewNos') }}</el-button>
          </div>
        </div>

        <el-table :data="rows" border size="small" max-height="300" class="batch-create-table">
          <el-table-column type="index" width="44" />
          <el-table-column :label="t('asset.code')" min-width="155">
            <template #default="{ row, $index }">
              <el-input
                v-model="row.asset_no"
                size="small"
                :placeholder="previewAutoEnabled
                  ? (autoPreviewForRow($index) ? t('assetBatchCreate.autoPlaceholder', { preview: autoPreviewForRow($index) }) : t('assetBatchCreate.autoShort'))
                  : t('assetBatchCreate.requiredPlaceholder')"
              />
            </template>
          </el-table-column>
          <el-table-column :label="t('asset.name')" min-width="150">
            <template #default="{ row, $index }">
              <el-input v-model="row.name" size="small" :placeholder="autoNamePlaceholder($index)" />
            </template>
          </el-table-column>
          <el-table-column :label="t('asset.serialNumber')" min-width="150">
            <template #default="{ row }">
              <el-input v-model="row.serial_number" size="small" :placeholder="t('assetBatchCreate.serialPlaceholder')" />
            </template>
          </el-table-column>
          <el-table-column :label="t('asset.managementIp')" min-width="125">
            <template #default="{ row }">
              <el-input v-model="row.management_ip" size="small" placeholder="10.0.x.x" />
            </template>
          </el-table-column>
          <el-table-column :label="t('asset.oobIp')" min-width="125">
            <template #default="{ row }">
              <el-input v-model="row.oob_ip" size="small" placeholder="BMC / iDRAC" />
            </template>
          </el-table-column>
          <el-table-column :label="t('asset.businessIp')" min-width="125">
            <template #default="{ row }">
              <el-input v-model="row.business_ip" size="small" placeholder="192.168.x.x" />
            </template>
          </el-table-column>
          <el-table-column width="52" align="center">
            <template #default="{ row }">
              <el-button link type="danger" :icon="Delete" :aria-label="t('common.delete')" @click="removeRow(row.uid)" />
            </template>
          </el-table-column>
        </el-table>
      </section>
    </div>

    <template #footer>
      <template v-if="result">
        <el-button @click="close">{{ t('common.close') }}</el-button>
        <el-button
          v-if="result.created_assets?.length"
          type="primary"
          :icon="Printer"
          @click="printCreatedLabels"
        >
          {{ t('assetBatchCreate.printCreatedLabels', { count: result.created_assets.length }) }}
        </el-button>
      </template>
      <template v-else>
        <el-button :disabled="submitting" @click="close">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="submitting" :disabled="!canSubmit" @click="submitBatchCreate">
          {{ t('assetBatchCreate.submitAction', { count: rows.length }) }}
        </el-button>
      </template>
    </template>
  </el-dialog>
</template>

<style scoped>
.batch-create-body,
.batch-create-result {
  display: grid;
  gap: 14px;
}

.batch-create-section {
  display: grid;
  gap: 10px;
}

.batch-create-section__title {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.batch-create-common-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0 12px;
}

.batch-create-common-grid :deep(.el-form-item) {
  margin-bottom: 10px;
}

.batch-create-rows-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.batch-create-scan {
  flex: 1 1 320px;
  min-width: 240px;
}

.batch-create-quick-add {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.batch-create-table {
  width: 100%;
}

@media (max-width: 860px) {
  .batch-create-common-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
