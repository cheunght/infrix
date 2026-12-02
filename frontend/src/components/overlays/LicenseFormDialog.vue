<script setup lang="ts">
import { computed, ref } from "vue";
import type { FormInstance, FormRules } from "element-plus";
import { useI18n } from "vue-i18n";
import FieldHelp from "../FieldHelp.vue";
import FormDialogShell from "../FormDialogShell.vue";
import SearchableSelect, { type SearchableSelectOption } from "../SearchableSelect.vue";
import type { useLicenses } from "../../composables/useLicenses";
import type { RequestFn } from "../../page-context";
import { systemDatePickerFormat } from "../../system-settings";
import { useUnsavedDialogGuard } from "../../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../../form-validation";

type LicensesState = ReturnType<typeof useLicenses>;

const props = defineProps<{
  request: RequestFn;
  licenses: LicensesState;
}>();

const { t } = useI18n();

const {
  showLicenseModal,
  editingLicense,
  licenseForm,
  licenseFormError,
  licenseFormErrors,
  licenseManufacturerOptions,
  licenseSaving,
  clearLicenseFormErrors,
  saveLicense,
} = props.licenses;

function mapLicenseManufacturer(item: Record<string, unknown>): SearchableSelectOption {
  return {
    value: String(item.id ?? ""),
    label: String(item.name ?? ""),
    secondary: item.is_active === false ? t("status.inactive") : String(item.code ?? ""),
    disabled: item.is_active === false,
    data: item,
  };
}

const selectedLicenseManufacturerOption = computed<SearchableSelectOption | null>(() => {
  const manufacturer = licenseManufacturerOptions.value.find(
    (item) => String(item.id) === licenseForm.value.manufacturer_id,
  );
  return manufacturer ? mapLicenseManufacturer(manufacturer as unknown as Record<string, unknown>) : null;
});

function numberFromText(value: unknown): number | null {
  const text = String(value ?? "").trim();
  if (!text) return null;
  const parsed = Number(text);
  return Number.isFinite(parsed) ? parsed : null;
}

const authorizedCountValue = computed<number | null>({
  get: () => numberFromText(licenseForm.value.authorized_count),
  set: (value) => {
    licenseForm.value.authorized_count = value == null ? "" : String(value);
  },
});

const usedCountValue = computed<number | null>({
  get: () => numberFromText(licenseForm.value.used_count),
  set: (value) => {
    licenseForm.value.used_count = value == null ? "" : String(value);
  },
});

const usedCountHelp = computed(() => t("overlay.usedCountHelp"));
const expiryDateHelp = computed(() => t("overlay.expiryDateHelp"));

const overLimitDelta = computed(() => {
  const auth = authorizedCountValue.value;
  const used = usedCountValue.value;
  if (auth == null || used == null) return 0;
  return used > auth ? used - auth : 0;
});

const usagePreviewText = computed(() => {
  const auth = authorizedCountValue.value;
  const used = usedCountValue.value;
  if (auth == null || used == null || auth <= 0 || used > auth) return "";
  const rate = ((used / auth) * 100).toFixed(1);
  return t("license.usagePreview", { rate, remaining: auth - used });
});

const licenseFormRef = ref<FormInstance>();
const licenseFormRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t("overlay.enterSoftwareName"), trigger: "blur" }],
  authorized_count: [
    { required: true, message: t("overlay.enterAuthorizedCount"), trigger: "blur" },
    {
      validator: (_rule, value, callback) => {
        if (!/^\d+$/.test(String(value ?? "").trim())) {
          callback(new Error(t("overlay.authorizedCountInteger")));
          return;
        }
        callback();
      },
      trigger: "blur",
    },
  ],
  used_count: [
    { required: true, message: t("overlay.enterUsedCount"), trigger: "blur" },
    {
      validator: (_rule, value, callback) => {
        const used = String(value ?? "").trim();
        if (!/^\d+$/.test(used)) {
          callback(new Error(t("overlay.usedCountInteger")));
          return;
        }
        callback();
      },
      trigger: "blur",
    },
  ],
}));

async function submitLicense() {
  if (!(await validateFormAndScroll(licenseFormRef.value))) return;
  await saveLicense();
}

function clearLicenseValidation() {
  clearLicenseFormErrors();
  licenseFormRef.value?.clearValidate();
}

const licenseDialogGuard = useUnsavedDialogGuard({
  visible: showLicenseModal,
  saving: licenseSaving,
  snapshot: () => JSON.stringify(licenseForm.value),
  resetOn: [() => editingLicense.value?.id],
});
</script>

<template>
  <FormDialogShell
    v-model="showLicenseModal"
    :title="editingLicense ? t('overlay.editLicense') : t('overlay.addLicense')"
    size="large"
    :saving="licenseSaving"
    :error="licenseFormError"
    :show-close="!licenseSaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!licenseSaving"
    :close-disabled="licenseSaving"
    :confirm-close="licenseDialogGuard.confirmClose"
    @open="clearLicenseValidation"
  >
    <el-form
      ref="licenseFormRef"
      :model="licenseForm"
      :rules="licenseFormRules"
      label-position="top"
      class="dialog-grid-form"
      :validate-on-rule-change="false"
      @submit.prevent="submitLicense"
    >
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t('overlay.basicInformation') }}</h3>
        <div class="dialog-grid-form__grid">
          <el-form-item :label="t('license.softwareName')" prop="name" required :error="licenseFormErrors.name">
            <el-input v-model="licenseForm.name" maxlength="160" :validate-event="false" />
          </el-form-item>
          <el-form-item :label="t('license.licenseType')" prop="license_type" :error="licenseFormErrors.license_type">
            <el-input v-model="licenseForm.license_type" maxlength="80" :placeholder="t('overlay.licenseTypePlaceholder')" :validate-event="false" />
          </el-form-item>
          <el-form-item :label="t('license.authorizedCount')" prop="authorized_count" required :error="licenseFormErrors.authorized_count">
            <el-input-number v-model="authorizedCountValue" :min="0" :step="1" :precision="0" :value-on-clear="null" :aria-label="t('license.authorizedCount')">
              <template #suffix>{{ t('common.units') }}</template>
            </el-input-number>
          </el-form-item>
          <el-form-item :label="t('license.usedCount')" prop="used_count" required :error="licenseFormErrors.used_count">
            <el-input-number v-model="usedCountValue" :min="0" :step="1" :precision="0" :value-on-clear="null" :aria-label="t('license.usedCount')">
              <template #suffix>{{ t('common.units') }}</template>
            </el-input-number>
            <FieldHelp :text="usagePreviewText || usedCountHelp" />
          </el-form-item>
          <el-alert
            v-if="overLimitDelta > 0"
            class="dialog-grid-form__field--full"
            type="warning"
            show-icon
            :closable="false"
            :title="t('license.overLimitWarning', { count: overLimitDelta })"
          />
          <el-form-item :label="t('license.vendor')" prop="manufacturer_id" :error="licenseFormErrors.manufacturer_id">
            <SearchableSelect
              v-model="licenseForm.manufacturer_id"
              :request="request"
              endpoint="/manufacturers/"
              :map-option="mapLicenseManufacturer"
              :selected-option="selectedLicenseManufacturerOption"
              :base-query="{ is_active: 'all' }"
              clearable
              :placeholder="t('assetForm.unlinkedManufacturer')"
              :aria-label="t('license.vendor')"
            />
          </el-form-item>
          <el-form-item :label="t('license.expiryDate')" prop="expiry_date" :error="licenseFormErrors.expiry_date">
            <el-date-picker v-model="licenseForm.expiry_date" type="date" :format="systemDatePickerFormat()" value-format="YYYY-MM-DD" :validate-event="false" />
            <FieldHelp :text="expiryDateHelp" />
          </el-form-item>
          <el-form-item class="dialog-grid-form__field--full" :label="t('common.notes')" prop="notes" :error="licenseFormErrors.notes">
            <el-input v-model="licenseForm.notes" type="textarea" :rows="3" :validate-event="false" />
          </el-form-item>
        </div>
      </section>
    </el-form>
    <template #footer>
      <el-button :disabled="licenseSaving" @click="licenseDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="licenseSaving" :disabled="licenseSaving" @click="submitLicense">{{ editingLicense ? t('common.save') : t('common.create') }}</el-button>
    </template>
  </FormDialogShell>
</template>
