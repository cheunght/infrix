<script setup lang="ts">
import { computed, reactive, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import { fieldErrorsToText, normalizeApiError } from "../error-handling";
import type { RequestFn } from "../page-context";
import { formatSystemDate, systemDatePickerFormat } from "../system-settings";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import type { Asset, BatchMaintenanceRenewResponse, BatchMaintenanceRenewResult } from "../types";
import FormDialogShell from "./FormDialogShell.vue";

type RenewMode = "extend_months" | "fixed_date";

const props = defineProps<{
  modelValue: boolean;
  request: RequestFn;
  assets: Asset[];
}>();

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  renewed: [];
}>();

const { t } = useI18n();
const saving = ref(false);
const errorMessage = ref("");
const fieldErrors = ref<Record<string, string>>({});
const failedResults = ref<BatchMaintenanceRenewResult[]>([]);

const form = reactive<{
  mode: RenewMode;
  extend_months: number;
  expiry_date: string;
  start_date: string;
  provider: string;
  contract_no: string;
  notes: string;
}>({
  mode: "extend_months",
  extend_months: 12,
  expiry_date: "",
  start_date: "",
  provider: "",
  contract_no: "",
  notes: "",
});

const MONTH_PRESETS = [6, 12, 24, 36] as const;

const isSingle = computed(() => props.assets.length === 1);
const singleAsset = computed(() => (isSingle.value ? props.assets[0] : null));
const previewAssets = computed(() => props.assets.slice(0, 6));
const remainingAssetCount = computed(() => Math.max(0, props.assets.length - previewAssets.value.length));
const dateDisplayFormat = computed(() => systemDatePickerFormat());

function addCalendarMonths(isoDate: string, months: number): string {
  const parts = isoDate.split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return "";
  const [year, month, day] = parts;
  const zeroBasedMonth = month - 1 + months;
  const targetYear = year + Math.floor(zeroBasedMonth / 12);
  const targetMonth = ((zeroBasedMonth % 12) + 12) % 12;
  const lastDay = new Date(targetYear, targetMonth + 1, 0).getDate();
  const clampedDay = Math.min(day, lastDay);
  return `${targetYear}-${String(targetMonth + 1).padStart(2, "0")}-${String(clampedDay).padStart(2, "0")}`;
}

const projectedSingleExpiry = computed(() => {
  const target = singleAsset.value;
  if (!target) return "";
  if (form.mode === "fixed_date") {
    return form.expiry_date ? formatSystemDate(form.expiry_date) : "";
  }
  if (!Number.isInteger(form.extend_months) || form.extend_months < 1 || form.extend_months > 120) return "";
  const now = new Date();
  const todayIso = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  const currentExpiry = target.maintenance_expiry_date || "";
  const baseIso = currentExpiry && currentExpiry >= todayIso ? currentExpiry : (form.start_date || todayIso);
  const nextIso = addCalendarMonths(baseIso, form.extend_months);
  return nextIso ? formatSystemDate(nextIso) : "";
});

const renewDialogGuard = useUnsavedDialogGuard({
  visible: computed({
    get: () => props.modelValue,
    set: (val) => emit("update:modelValue", val),
  }),
  saving,
  snapshot: () => JSON.stringify(form),
  resetOn: [() => props.assets.map((item) => item.id).join(",")],
});

function resetForm() {
  errorMessage.value = "";
  fieldErrors.value = {};
  failedResults.value = [];
  form.mode = "extend_months";
  form.extend_months = 12;
  form.expiry_date = "";
  form.start_date = "";
  if (props.assets.length === 1) {
    const target = props.assets[0];
    form.provider = target.maintenance_provider || "";
    form.contract_no = target.maintenance_contract_no || "";
  } else {
    form.provider = "";
    form.contract_no = "";
  }
  form.notes = "";
}

watch(
  () => [props.modelValue, props.assets] as const,
  ([open]) => {
    if (open) resetForm();
  },
  { immediate: true },
);

const canSubmit = computed(() => {
  if (saving.value || !props.assets.length) return false;
  if (form.mode === "extend_months") {
    return Number.isInteger(form.extend_months) && form.extend_months >= 1 && form.extend_months <= 120;
  }
  return Boolean(form.expiry_date);
});

async function submitRenew() {
  if (!canSubmit.value) return;
  saving.value = true;
  errorMessage.value = "";
  fieldErrors.value = {};
  failedResults.value = [];

  try {
    const payload: Record<string, unknown> = {
      ids: props.assets.map((item) => item.id),
      mode: form.mode,
    };
    if (form.mode === "extend_months") {
      payload.extend_months = form.extend_months;
    } else {
      payload.expiry_date = form.expiry_date;
    }
    if (form.start_date) payload.start_date = form.start_date;
    if (form.provider.trim()) payload.provider = form.provider.trim();
    if (form.contract_no.trim()) payload.contract_no = form.contract_no.trim();
    if (form.notes.trim()) payload.notes = form.notes.trim();

    const response = await props.request<BatchMaintenanceRenewResponse>("/assets/batch-maintenance-renew/", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (response.succeeded > 0) {
      emit("renewed");
    }
    if (response.failed > 0) {
      failedResults.value = response.results.filter((item) => !item.success);
      errorMessage.value = t("warranty.renewPartialFailure", {
        succeeded: response.succeeded,
        failed: response.failed,
      });
      return;
    }
    ElMessage.success(t("warranty.renewSuccess", { count: response.succeeded }));
    emit("update:modelValue", false);
  } catch (error) {
    const normalized = normalizeApiError(error);
    fieldErrors.value = fieldErrorsToText(normalized.fieldErrors, [
      "extend_months",
      "expiry_date",
      "start_date",
      "provider",
      "contract_no",
      "notes",
    ]);
    errorMessage.value = Object.keys(fieldErrors.value).length
      ? ""
      : (normalized.message || t("warranty.renewFailed"));
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <FormDialogShell
    :model-value="modelValue"
    :title="isSingle ? t('warranty.renewSingleTitle') : t('warranty.renewBatchTitle', { count: assets.length })"
    :description="t('warranty.renewDescription')"
    :error="errorMessage"
    size="medium"
    :saving="saving"
    :show-close="!saving"
    :close-on-click-modal="false"
    :close-on-press-escape="!saving"
    :close-disabled="saving"
    :confirm-close="renewDialogGuard.confirmClose"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="assets.length" class="renew-targets">
      <template v-if="singleAsset">
        <div class="renew-single-summary">
          <strong>{{ singleAsset.asset_no }} · {{ singleAsset.name }}</strong>
          <span class="renew-single-dates">
            <span>
              {{ t('warranty.currentExpiry') }}:
              {{ singleAsset.maintenance_expiry_date ? formatSystemDate(singleAsset.maintenance_expiry_date) : t('warranty.statusNone') }}
            </span>
            <span v-if="projectedSingleExpiry" class="renew-single-projected">
              → {{ t('warranty.projectedExpiry') }}: {{ projectedSingleExpiry }}
            </span>
          </span>
        </div>
      </template>
      <template v-else>
        <div class="renew-target-chips">
          <el-tag v-for="asset in previewAssets" :key="asset.id" size="small" type="info" effect="plain">
            {{ asset.asset_no }}
          </el-tag>
          <el-tag v-if="remainingAssetCount > 0" size="small" type="info" effect="plain">
            +{{ remainingAssetCount }}
          </el-tag>
        </div>
      </template>
    </div>

    <el-alert
      v-if="failedResults.length"
      class="renew-failures"
      type="warning"
      show-icon
      :closable="false"
      :title="t('warranty.failedListTitle')"
    >
      <ul class="renew-failure-list">
        <li v-for="item in failedResults" :key="item.id">
          <strong>{{ item.asset_no }}</strong>: {{ item.reason }}
        </li>
      </ul>
    </el-alert>

    <el-form label-position="top" @submit.prevent="submitRenew">
      <el-form-item :label="t('warranty.renewModeLabel')">
        <el-radio-group v-model="form.mode" :disabled="saving">
          <el-radio-button value="extend_months">{{ t('warranty.modeExtendMonths') }}</el-radio-button>
          <el-radio-button value="fixed_date">{{ t('warranty.modeFixedDate') }}</el-radio-button>
        </el-radio-group>
      </el-form-item>

      <el-form-item
        v-if="form.mode === 'extend_months'"
        :label="t('warranty.extendMonthsLabel')"
        :error="fieldErrors.extend_months"
        required
      >
        <div class="renew-month-row">
          <div class="renew-month-presets">
            <el-button
              v-for="months in MONTH_PRESETS"
              :key="months"
              size="small"
              :type="form.extend_months === months ? 'primary' : 'default'"
              :plain="form.extend_months !== months"
              :disabled="saving"
              @click="form.extend_months = months"
            >
              {{ t('warranty.presetMonths', { months }) }}
            </el-button>
          </div>
          <el-input-number
            v-model="form.extend_months"
            :min="1"
            :max="120"
            :step="1"
            :disabled="saving"
            controls-position="right"
          />
        </div>
        <p class="form-hint renew-hint">{{ t('warranty.extendMonthsHint') }}</p>
      </el-form-item>

      <el-form-item
        v-else
        :label="t('warranty.fixedExpiryLabel')"
        :error="fieldErrors.expiry_date"
        required
      >
        <el-date-picker
          v-model="form.expiry_date"
          type="date"
          value-format="YYYY-MM-DD"
          :format="dateDisplayFormat"
          :placeholder="t('warranty.fixedExpiryPlaceholder')"
          :disabled="saving"
          style="width: 100%"
        />
      </el-form-item>

      <div class="renew-form-grid">
        <el-form-item :label="t('warranty.providerLabel')" :error="fieldErrors.provider">
          <el-input
            v-model="form.provider"
            :disabled="saving"
            maxlength="160"
            clearable
            :placeholder="isSingle ? t('warranty.providerPlaceholder') : t('warranty.keepExistingPlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('warranty.contractNoLabel')" :error="fieldErrors.contract_no">
          <el-input
            v-model="form.contract_no"
            :disabled="saving"
            maxlength="100"
            clearable
            :placeholder="isSingle ? t('warranty.contractNoPlaceholder') : t('warranty.keepExistingPlaceholder')"
          />
        </el-form-item>
      </div>

      <el-form-item :label="t('warranty.startDateLabel')" :error="fieldErrors.start_date">
        <el-date-picker
          v-model="form.start_date"
          type="date"
          value-format="YYYY-MM-DD"
          :format="dateDisplayFormat"
          :placeholder="t('warranty.startDatePlaceholder')"
          :disabled="saving"
          clearable
          style="width: 100%"
        />
      </el-form-item>

      <el-form-item :label="t('warranty.notesLabel')" :error="fieldErrors.notes">
        <el-input
          v-model="form.notes"
          type="textarea"
          :rows="2"
          maxlength="2000"
          show-word-limit
          :disabled="saving"
          :placeholder="t('warranty.notesPlaceholder')"
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button :disabled="saving" @click="renewDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="saving" :disabled="!canSubmit" @click="submitRenew">
        {{ t('warranty.confirmRenew') }}
      </el-button>
    </template>
  </FormDialogShell>
</template>

<style scoped>
.renew-targets {
  margin-bottom: 14px;
  padding: 10px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-md);
  background: var(--el-fill-color-light);
}

.renew-single-summary {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 6px 12px;
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.renew-single-dates {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-variant-numeric: tabular-nums;
}

.renew-single-projected {
  color: var(--el-color-primary);
  font-weight: 600;
}

.renew-single-summary strong {
  font-size: var(--font-size-base);
  color: var(--el-text-color-primary);
}

.renew-target-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.renew-failures {
  margin-bottom: 14px;
}

.renew-failure-list {
  margin: 6px 0 0;
  padding-left: 16px;
  font-size: var(--font-size-xs);
}

.renew-month-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  width: 100%;
}

.renew-month-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.renew-hint {
  margin: 6px 0 0;
}

.renew-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 14px;
}

@media (max-width: 600px) {
  .renew-form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
