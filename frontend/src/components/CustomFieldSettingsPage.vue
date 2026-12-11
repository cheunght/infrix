<script setup lang="ts">
import { computed, proxyRefs, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { CircleCheck, CircleClose, Delete, Edit, Plus } from "@element-plus/icons-vue";
import type { FormInstance, FormRules } from "element-plus";
import type { CustomFieldContext } from "../page-context";
import type { CustomField, CustomFieldFormat, CustomFieldValidationConfig } from "../types";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import SearchField from "./SearchField.vue";
import StatusTag from "./StatusTag.vue";
import PagedTable from "./PagedTable.vue";
import FieldHelp from "./FieldHelp.vue";
import FormDialogShell from "./FormDialogShell.vue";
import TableIconButton from "./TableIconButton.vue";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../form-validation";
import { systemDatePickerFormat } from "../system-settings";
import {
  decimalStorageIssue,
  customFieldFormatMatches,
  customFieldFormatPatternError,
  isCustomFieldFormat,
  isValidIsoDate,
  CUSTOM_FIELD_NUMBER_MAX_DECIMAL_PLACES,
} from "../custom-field-validation";

const props = defineProps<{ context: CustomFieldContext }>();
const { t } = useI18n();
const c = proxyRefs(props.context);
const canManageFields = computed(
  () => c.can("custom_fields.manage") && (c.hasGlobalWrite ? c.hasGlobalWrite() : true),
);
const customFieldFormRef = ref<FormInstance>();
const customFieldOptionFormRef = ref<FormInstance>();
const keyManuallyEdited = ref(false);
const validationConfig = computed(() => c.customFieldForm.validation_config as CustomFieldValidationConfig);

const hasListFilters = computed(() =>
  Boolean(c.customFieldActive || c.customFieldSearch.trim() || c.customFieldType || c.customFieldGlobal),
);

function clearListFilters() {
  c.customFieldActive = "";
  c.customFieldSearch = "";
  c.customFieldType = "";
  c.customFieldGlobal = "";
  void c.refreshCustomFieldList();
}

const customFieldOptionSortOrderValue = computed<number | null>({
  get: () => {
    const value = Number(c.customFieldOptionForm.sort_order);
    return Number.isFinite(value) ? value : null;
  },
  set: (value) => {
    if (value != null) c.customFieldOptionForm.sort_order = value;
  },
});

const customFieldValidationKeysByType: Record<string, string[]> = {
  text: ["format", "pattern", "min_length", "max_length"],
  textarea: ["format", "pattern", "min_length", "max_length"],
  number: [],
  date: [],
  multiselect: ["min_items", "max_items"],
  select: [],
  boolean: [],
};

const customFieldFormatOptions = computed<Array<{ value: CustomFieldFormat; label: string }>>(() => [
  { value: "any", label: t("customField.formatAny") },
  { value: "alpha", label: t("customField.formatAlpha") },
  { value: "alpha_numeric", label: t("customField.formatAlphaNumeric") },
  { value: "alpha_dash", label: t("customField.formatAlphaDash") },
  { value: "numeric", label: t("customField.formatNumeric") },
  { value: "email", label: t("customField.formatEmail") },
  { value: "url", label: t("customField.formatUrl") },
  { value: "date", label: t("customField.formatDate") },
  { value: "ip", label: t("customField.formatIp") },
  { value: "ipv4", label: t("customField.formatIpv4") },
  { value: "ipv6", label: t("customField.formatIpv6") },
  { value: "mac", label: t("customField.formatMac") },
  { value: "regex", label: t("customField.formatRegex") },
]);

const customFieldFormat = computed<CustomFieldFormat>({
  get: () => (isCustomFieldFormat(validationConfig.value.format) ? validationConfig.value.format : "any"),
  set: (value) => {
    const config = validationConfig.value as unknown as Record<string, unknown>;
    config.format = value;
    if (value !== "regex") delete config.pattern;
  },
});

const isCustomFieldOptionType = computed(() => ["select", "multiselect"].includes(c.customFieldForm.field_type));
const supportsValidationRules = computed(() =>
  ["text", "textarea", "multiselect"].includes(c.customFieldForm.field_type),
);

const selectableDefaultOptions = computed(() => {
  if (!isCustomFieldOptionType.value) return [];
  if (c.editingCustomField) {
    return (c.editingCustomField.options || [])
      .filter((option) => option.is_active)
      .map((option) => ({ value: option.value, label: option.label }));
  }
  return (c.customFieldForm.initial_options || [])
    .filter((option) => option.is_active !== false && option.value.trim() && option.label.trim())
    .map((option) => ({ value: option.value.trim(), label: option.label.trim() }));
});

const customFieldDefaultValueDisabled = computed(
  () => isCustomFieldOptionType.value && !selectableDefaultOptions.value.length,
);

const numberDefaultValue = computed<number | null>({
  get: () => {
    const raw = String(c.customFieldForm.default_value || "").trim();
    if (!raw) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  },
  set: (value) => {
    c.customFieldForm.default_value = value == null || Number.isNaN(value) ? "" : String(value);
  },
});

const multiselectDefaultValue = computed<string[]>({
  get: () => {
    const raw = String(c.customFieldForm.default_value || "").trim();
    if (!raw) return [];
    try {
      const parsed: unknown = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
    } catch {
      return [];
    }
  },
  set: (values) => {
    c.customFieldForm.default_value = values.length ? JSON.stringify(values) : "";
  },
});

const customFieldKeyHelp = computed(() => t("customField.keyHelp"));
const customFieldDefaultHelp = computed(() =>
  customFieldDefaultValueDisabled.value ? t("customField.defaultDisabledHelp") : t("customField.defaultHelp"),
);
const customFieldPlaceholderHelp = computed(() => t("customField.placeholderHelp"));
const listVisibleHelp = computed(() => t("customField.listVisibleHelp"));
const filterableHelp = computed(() => t("customField.filterableHelp"));

function activeCustomFieldOptionValues() {
  return new Set(selectableDefaultOptions.value.map((option) => option.value));
}

function optionSummary(field: CustomField): string {
  const options = field.options || [];
  const preview = options.slice(0, 2).map((option) => option.label).join("、");
  return t("customField.optionSummary", { count: options.length, preview: preview ? ` · ${preview}` : "" });
}

function suggestKeyFromName(name: string): string {
  const normalized = name
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  if (normalized && /^[a-z]/.test(normalized)) {
    return normalized.slice(0, 80);
  }
  if (normalized) {
    return `f_${normalized}`.slice(0, 80);
  }
  return "";
}

function handleFieldNameInput(value: string) {
  if (c.editingCustomField || keyManuallyEdited.value) return;
  const suggested = suggestKeyFromName(value);
  if (suggested) c.customFieldForm.key = suggested;
}

function generateKeySuggestion() {
  if (c.editingCustomField) return;
  const fromName = suggestKeyFromName(c.customFieldForm.name);
  const suffix = Math.random().toString(36).slice(2, 6);
  c.customFieldForm.key = fromName || `field_${suffix}`;
  keyManuallyEdited.value = true;
}

const manuallyEditedInitialOptions = new WeakSet<object>();

function addInitialOption() {
  const nextIndex = c.customFieldForm.initial_options.length + 1;
  c.customFieldForm.initial_options.push({
    value: "",
    label: "",
    sort_order: nextIndex - 1,
    is_active: true,
  });
}

function handleInitialOptionLabelInput(index: number, label: string) {
  const option = c.customFieldForm.initial_options[index];
  if (!option || manuallyEditedInitialOptions.has(option)) return;
  option.value = suggestKeyFromName(label);
}

function handleInitialOptionValueInput(index: number, value: string) {
  const option = c.customFieldForm.initial_options[index];
  if (!option) return;
  if (value.trim()) manuallyEditedInitialOptions.add(option);
  else manuallyEditedInitialOptions.delete(option);
}

function removeInitialOption(index: number) {
  const [removed] = c.customFieldForm.initial_options.splice(index, 1);
  if (!removed) return;
  const removedVal = removed.value.trim();
  if (!removedVal) return;
  if (c.customFieldForm.field_type === "select" && c.customFieldForm.default_value === removedVal) {
    c.customFieldForm.default_value = "";
  } else if (c.customFieldForm.field_type === "multiselect") {
    const next = multiselectDefaultValue.value.filter((item) => item !== removedVal);
    multiselectDefaultValue.value = next;
  }
}

watch(
  () => c.showCustomFieldModal,
  (open) => {
    if (open) {
      keyManuallyEdited.value = Boolean(c.editingCustomField || c.customFieldForm.key);
    }
  },
);

watch(
  () => c.customFieldForm.form_visible,
  (visible) => {
    if (!visible && c.customFieldForm.global_required) {
      c.customFieldForm.global_required = false;
    }
  },
);

watch(
  () => c.customFieldForm.is_global,
  (isGlobal) => {
    if (!isGlobal && c.customFieldForm.global_required) {
      c.customFieldForm.global_required = false;
    }
  },
);

const fieldDialogGuard = useUnsavedDialogGuard({
  visible: computed({
    get: () => c.showCustomFieldModal,
    set: (val) => {
      c.showCustomFieldModal = val;
    },
  }),
  saving: computed(() => c.customFieldSaving),
  snapshot: () => JSON.stringify(c.customFieldForm),
  resetOn: [() => c.editingCustomField?.id],
});

const customFieldFormRules = computed<FormRules>(() => ({
  key: [
    { required: true, message: t("customField.requiredKey"), trigger: "blur" },
    { pattern: /^[a-z][a-z0-9_]*$/, message: t("customField.keyPattern"), trigger: ["blur", "change"] },
    { max: 80, message: t("customField.keyMax"), trigger: "blur" },
  ],
  name: [
    { required: true, whitespace: true, message: t("customField.nameRequired"), trigger: "blur" },
    { max: 120, message: t("customField.nameMax"), trigger: "blur" },
  ],
  field_type: [{ required: true, message: t("customField.typeRequired"), trigger: "change" }],
  initial_options: [{
    validator: (_rule, _value, callback) => {
      if (c.editingCustomField || !isCustomFieldOptionType.value) {
        callback();
        return;
      }
      const seen = new Set<string>();
      for (const option of c.customFieldForm.initial_options) {
        const val = option.value.trim();
        const label = option.label.trim();
        if (!val && !label) continue;
        if (!val) {
          callback(new Error(t("customField.stableRequired")));
          return;
        }
        if (!label) {
          callback(new Error(t("customField.displayRequired")));
          return;
        }
        if (seen.has(val)) {
          callback(new Error(t("customField.duplicateOptionValue", { value: val })));
          return;
        }
        seen.add(val);
      }
      callback();
    },
    trigger: ["blur", "change"],
  }],
  default_value: [{
    validator: (_rule, value, callback) => {
      const normalized = String(value ?? "").trim();
      if (!normalized) {
        callback();
        return;
      }
      const type = c.customFieldForm.field_type;
      const config = validationConfig.value;
      if (type === "text" || type === "textarea") {
        if (!customFieldFormatMatches(normalized, customFieldFormat.value, config.pattern)) {
          callback(new Error(t("customField.defaultFormat")));
          return;
        }
        if (config.min_length != null && normalized.length < config.min_length) {
          callback(new Error(t("customField.defaultMinLength", { count: config.min_length })));
          return;
        }
        if (config.max_length != null && normalized.length > config.max_length) {
          callback(new Error(t("customField.defaultMaxLength", { count: config.max_length })));
          return;
        }
      }
      if (type === "number") {
        const issue = decimalStorageIssue(normalized);
        if (issue === "invalid") {
          callback(new Error(t("customField.numberDefault")));
          return;
        }
        if (issue === "integer") {
          callback(new Error(t("customField.numberDefaultInteger")));
          return;
        }
        if (issue === "precision") {
          callback(new Error(t("customField.numberDefaultPrecision", { count: CUSTOM_FIELD_NUMBER_MAX_DECIMAL_PLACES })));
          return;
        }
      }
      if (type === "date") {
        if (!isValidIsoDate(normalized)) {
          callback(new Error(t("customField.dateDefault")));
          return;
        }
      }
      if (type === "boolean" && !["true", "false"].includes(normalized)) {
        callback(new Error(t("customField.booleanDefault")));
        return;
      }
      if (type === "select" && !activeCustomFieldOptionValues().has(normalized)) {
        callback(new Error(t("customField.defaultOption")));
        return;
      }
      if (type === "multiselect") {
        let values: unknown;
        try {
          values = JSON.parse(normalized);
        } catch {
          callback(new Error(t("customField.multiselectDefault")));
          return;
        }
        if (!Array.isArray(values) || values.some((item) => typeof item !== "string")) {
          callback(new Error(t("customField.multiselectDefault")));
          return;
        }
        if (config.min_items != null && values.length < config.min_items) {
          callback(new Error(t("customField.defaultMinItems", { count: config.min_items })));
          return;
        }
        if (config.max_items != null && values.length > config.max_items) {
          callback(new Error(t("customField.defaultMaxItems", { count: config.max_items })));
          return;
        }
        const options = activeCustomFieldOptionValues();
        if (values.some((item) => !options.has(item))) {
          callback(new Error(t("customField.defaultOption")));
          return;
        }
      }
      callback();
    },
    trigger: ["blur", "change"],
  }],
  validation_config: [{
    validator: (_rule, _value, callback) => {
      const config = validationConfig.value;
      const type = c.customFieldForm.field_type;
      const integerKeys = type === "text" || type === "textarea"
        ? ["min_length", "max_length"]
        : type === "multiselect"
          ? ["min_items", "max_items"]
          : [];
      for (const key of integerKeys) {
        const value = config[key as keyof CustomFieldValidationConfig];
        if (value === undefined || value === null || value === "") continue;
        if (!Number.isInteger(Number(value)) || Number(value) < 0) {
          callback(new Error(t("customField.nonNegativeInteger")));
          return;
        }
      }
      if (type === "text" || type === "textarea") {
        if (!isCustomFieldFormat(config.format || "any")) {
          callback(new Error(t("customField.invalidFormat")));
          return;
        }
        if (config.format === "regex") {
          const patternError = customFieldFormatPatternError(config.pattern);
          if (patternError === "required") {
            callback(new Error(t("customField.regexRequired")));
            return;
          }
          if (patternError === "too_long" || patternError === "invalid") {
            callback(new Error(t("customField.regexInvalid")));
            return;
          }
        } else if (config.pattern) {
          callback(new Error(t("customField.regexFormatOnly")));
          return;
        }
      }
      const minKey = type === "text" || type === "textarea" ? "min_length" : type === "multiselect" ? "min_items" : "";
      const maxKey = type === "text" || type === "textarea" ? "max_length" : type === "multiselect" ? "max_items" : "";
      const minValue = minKey ? config[minKey as keyof CustomFieldValidationConfig] : undefined;
      const maxValue = maxKey ? config[maxKey as keyof CustomFieldValidationConfig] : undefined;
      if (minKey && maxKey && minValue !== undefined && minValue !== null && minValue !== "" && maxValue !== undefined && maxValue !== null && maxValue !== "" && Number(minValue) > Number(maxValue)) {
        callback(new Error(t("customField.minGreaterThanMax")));
        return;
      }
      callback();
    },
    trigger: ["blur", "change"],
  }],
}));

function openCreateCustomField() {
  c.openCustomFieldModal();
}

function openEditCustomField(field: CustomField) {
  c.openCustomFieldModal(field);
}

function handleCustomFieldTypeChange(type: string) {
  const allowedKeys = new Set(customFieldValidationKeysByType[type] || []);
  const config = c.customFieldForm.validation_config || {};
  c.customFieldForm.validation_config = Object.fromEntries(
    Object.entries(config).filter(([key]) => allowedKeys.has(key)),
  );
  c.customFieldForm.default_value = "";
  if (["select", "multiselect"].includes(type) && !c.editingCustomField && !c.customFieldForm.initial_options.length) {
    addInitialOption();
  }
  customFieldFormRef.value?.clearValidate(["validation_config", "default_value", "initial_options"]);
}

function deleteTooltip(row: CustomField): string {
  if (row.is_global) return t("customField.globalDeleteBlocked");
  if ((row.assets_count || 0) > 0 || (row.fieldsets_count || 0) > 0) return t("customFieldSet.deleteBlocked");
  return t("common.delete");
}

function isDeleteDisabled(row: CustomField): boolean {
  return c.customFieldActionId === row.id || Boolean(row.is_global) || (row.assets_count || 0) > 0 || (row.fieldsets_count || 0) > 0;
}

const customFieldOptionFormRules = computed<FormRules>(() => ({
  value: [
    { required: true, whitespace: true, message: t("customField.stableRequired"), trigger: "blur" },
    { max: 120, message: t("customField.stableMax"), trigger: "blur" },
  ],
  label: [
    { required: true, whitespace: true, message: t("customField.displayRequired"), trigger: "blur" },
    { max: 120, message: t("customField.displayMax"), trigger: "blur" },
  ],
  sort_order: [{
    validator: (_rule, value, callback) => {
      const numeric = Number(value);
      if (!Number.isInteger(numeric) || numeric < 0) callback(new Error(t("customField.orderRequired")));
      else callback();
    },
    trigger: ["blur", "change"],
  }],
}));

async function submitCustomField() {
  if (!(await validateFormAndScroll(customFieldFormRef.value))) return;
  await c.saveCustomField();
}

async function submitCustomFieldOption() {
  if (!(await validateFormAndScroll(customFieldOptionFormRef.value))) return;
  await c.saveCustomFieldOption();
}
</script>

<template>
  <PageContainer>
    <template #toolbar>
      <PageToolbar class="settings-content-toolbar">
        <template #search>
          <SearchField
            :aria-label="t('customField.listSearchPlaceholder')"
            v-model="c.customFieldSearch"
            :loading="c.customFieldListLoading"
            :placeholder="t('customField.listSearchPlaceholder')"
            @search="c.refreshCustomFieldList"
          />
        </template>
        <template #filters>
          <el-select
            v-model="c.customFieldType"
            clearable
            class="toolbar-filter--sm config-inline-select"
            :placeholder="t('common.type')"
            :aria-label="t('common.type')"
            @change="c.refreshCustomFieldList()"
          >
            <el-option :label="t('customField.singleLineText')" value="text" />
            <el-option :label="t('customField.multiLineText')" value="textarea" />
            <el-option :label="t('customField.number')" value="number" />
            <el-option :label="t('customField.date')" value="date" />
            <el-option :label="t('customField.select')" value="select" />
            <el-option :label="t('customField.multiSelect')" value="multiselect" />
            <el-option :label="t('customField.boolean')" value="boolean" />
          </el-select>
          <el-select
            v-model="c.customFieldGlobal"
            clearable
            class="toolbar-filter--sm config-inline-select"
            :placeholder="t('customField.scopeFilter')"
            :aria-label="t('customField.scopeFilter')"
            @change="c.refreshCustomFieldList()"
          >
            <el-option :label="t('customField.scopeGlobal')" value="true" />
            <el-option :label="t('customField.scopeFieldset')" value="false" />
          </el-select>
          <el-select
            v-model="c.customFieldActive"
            clearable
            class="toolbar-filter--sm config-inline-select"
            :placeholder="t('common.status')"
            :aria-label="t('common.status')"
            @change="c.refreshCustomFieldList()"
          >
            <el-option :label="t('status.active')" value="true" />
            <el-option :label="t('status.inactive')" value="false" />
          </el-select>
        </template>
        <template v-if="canManageFields" #primary>
          <el-button v-if="canManageFields" class="page-primary-action" type="primary" :disabled="c.customFieldSaving" @click="openCreateCustomField">{{ t('customField.add') }}</el-button>
        </template>
      </PageToolbar>
    </template>
    <PageContent surface>
      <el-alert v-if="c.customFieldListError" :title="t('customField.loadFailed')" type="error" show-icon :closable="false">
        <template #default>
          <span>{{ c.customFieldListError }}</span>
          <el-button link type="danger" :loading="c.customFieldListLoading" @click="c.retryCustomFieldList">{{ t('customField.retry') }}</el-button>
        </template>
      </el-alert>
      <PagedTable
        v-else
        v-model:current-page="c.customFieldPage"
        v-model:page-size="c.customFieldPageSize"
        :total="c.customFieldCount"
        @update:current-page="c.changeCustomFieldPage"
        @update:page-size="c.changeCustomFieldPageSize"
      >
        <el-table class="settings-custom-field-table" v-loading="c.customFieldListLoading" :data="c.customFieldTableItems" table-layout="fixed">
          <template #empty>
            <span v-if="c.customFieldListLoading">{{ t('common.loadingData') }}</span>
            <el-empty v-else :image-size="56" :description="hasListFilters ? t('customField.noMatching') : t('customField.noFields')">
              <el-button v-if="hasListFilters" link type="primary" @click="clearListFilters">{{ t('common.clearFilters') }}</el-button>
            </el-empty>
          </template>
          <el-table-column prop="name" :label="t('customField.fieldName')" min-width="110" show-overflow-tooltip />
          <el-table-column prop="key" :label="t('customField.code')" min-width="100" show-overflow-tooltip>
            <template #default="{ row }">
              <code class="config-code-pill">{{ row.key }}</code>
            </template>
          </el-table-column>
          <el-table-column prop="field_type_label" :label="t('common.type')" width="96">
            <template #default="{ row }">
              <el-tag size="small" effect="plain" type="info">{{ row.field_type_label }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('customField.scopeFilter')" width="128">
            <template #default="{ row }">
              <el-tag v-if="row.is_global" size="small" type="primary" effect="light">
                {{ row.global_required ? t('customField.scopeGlobalRequired') : t('customField.scopeGlobal') }}
              </el-tag>
              <el-tag v-else size="small" type="info" effect="plain">{{ t('customField.scopeFieldset') }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('customField.options')" min-width="100">
            <template #default="{ row }">
              <template v-if="['select','multiselect'].includes(row.field_type)">
                <span class="custom-field-option-summary">{{ optionSummary(row) }}</span>
                <el-button v-if="canManageFields" link type="primary" :disabled="c.customFieldOptionLoading" @click="c.openCustomFieldOptionModal(row)">{{ t('customField.manageOptions') }}</el-button>
              </template>
              <span v-else>—</span>
            </template>
          </el-table-column>
          <el-table-column prop="fieldsets_count" :label="t('customField.referencedFieldsets')" width="102" align="center" />
          <el-table-column prop="assets_count" :label="t('customField.referencedAssets')" width="106" align="center" />
          <el-table-column :label="t('common.status')" width="92">
            <template #default="{ row }">
              <StatusTag size="small" :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" />
            </template>
          </el-table-column>
          <el-table-column v-if="canManageFields" :label="t('common.operation')" width="120" fixed="right">
            <template #default="{ row }">
              <div class="ep-table-actions">
                <el-button-group>
                  <TableIconButton
                    :icon="Edit"
                    :label="t('common.edit')"
                    type="primary"
                    :disabled="c.customFieldActionId === row.id || c.customFieldSaving"
                    @click="openEditCustomField(row)"
                  />
                  <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" :disabled="c.customFieldActionId === row.id" @click="c.toggleCustomField(row)" />
                  <TableIconButton :icon="Delete" :label="deleteTooltip(row)" type="danger" :disabled="isDeleteDisabled(row)" @click="c.deleteCustomField(row)" />
                </el-button-group>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </PagedTable>
    </PageContent>
  </PageContainer>

  <FormDialogShell
    v-model="c.showCustomFieldModal"
    class="custom-field-dialog"
    :title="c.editingCustomField ? t('customField.editTitle') : t('customField.createTitle')"
    size="large"
    :saving="c.customFieldSaving"
    :show-close="!c.customFieldSaving"
    :close-disabled="c.customFieldSaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!c.customFieldSaving"
    :confirm-close="fieldDialogGuard.confirmClose"
  >
    <el-form ref="customFieldFormRef" class="horizontal-form custom-field-form" :model="c.customFieldForm" :rules="customFieldFormRules" label-position="right" :validate-on-rule-change="false" @submit.prevent="submitCustomField">
      <section class="form-dialog__section custom-field-form-section custom-field-form-section--basic">
        <h3 class="form-dialog__section-title">{{ t('customField.definition') }}</h3>
        <div class="horizontal-form__rows">
          <el-form-item :label="t('customField.fieldName')" prop="name" required :error="c.customFieldFormErrors.name">
            <el-input v-model="c.customFieldForm.name" maxlength="120" @input="handleFieldNameInput" />
          </el-form-item>
          <el-form-item :label="t('customField.fieldCode')" prop="key" required :error="c.customFieldFormErrors.key">
            <div class="custom-field-key-row">
              <el-input
                v-model="c.customFieldForm.key"
                :disabled="!!c.editingCustomField"
                :placeholder="t('customField.keyPlaceholder')"
                @input="keyManuallyEdited = true"
              />
              <el-button v-if="!c.editingCustomField" link type="primary" @click="generateKeySuggestion">
                {{ t('customField.generateKey') }}
              </el-button>
            </div>
            <FieldHelp :text="customFieldKeyHelp" />
          </el-form-item>
          <el-form-item :label="t('customField.fieldType')" prop="field_type" required :error="c.customFieldFormErrors.field_type">
            <el-select v-model="c.customFieldForm.field_type" :disabled="!!c.editingCustomField" @change="handleCustomFieldTypeChange">
              <el-option :label="t('customField.singleLineText')" value="text" />
              <el-option :label="t('customField.multiLineText')" value="textarea" />
              <el-option :label="t('customField.number')" value="number" />
              <el-option :label="t('customField.date')" value="date" />
              <el-option :label="t('customField.select')" value="select" />
              <el-option :label="t('customField.multiSelect')" value="multiselect" />
              <el-option :label="t('customField.boolean')" value="boolean" />
            </el-select>
          </el-form-item>
        </div>
      </section>

      <section class="form-dialog__section custom-field-form-section">
        <h3 class="form-dialog__section-title">{{ t('customField.scopeSection') }}</h3>
        <div class="horizontal-form__rows">
          <el-form-item :label="t('customField.applyGlobally')" prop="is_global" :error="c.customFieldFormErrors.is_global">
            <div class="custom-field-switch-row">
              <el-switch v-model="c.customFieldForm.is_global" />
              <span class="custom-field-switch-hint">{{ t('customField.applyGloballyHelp') }}</span>
            </div>
          </el-form-item>
          <template v-if="c.customFieldForm.is_global">
            <el-form-item :label="t('customField.globalGroup')" prop="global_group" :error="c.customFieldFormErrors.global_group">
              <el-input v-model="c.customFieldForm.global_group" maxlength="80" :placeholder="t('customField.globalGroupPlaceholder')" />
            </el-form-item>
            <el-form-item :label="t('customField.globalSortOrder')" prop="global_sort_order" :error="c.customFieldFormErrors.global_sort_order">
              <el-input-number v-model="c.customFieldForm.global_sort_order" :min="0" :step="1" :precision="0" />
            </el-form-item>
            <el-form-item :label="t('customField.globalRequired')" prop="global_required" :error="c.customFieldFormErrors.global_required">
              <el-checkbox v-model="c.customFieldForm.global_required" :disabled="!c.customFieldForm.form_visible">
                {{ t('customField.globalRequiredLabel') }}
              </el-checkbox>
              <FieldHelp v-if="!c.customFieldForm.form_visible" :text="t('customField.hiddenCannotBeRequired')" />
            </el-form-item>
          </template>
        </div>
      </section>

      <section v-if="isCustomFieldOptionType" class="form-dialog__section custom-field-form-section">
        <div class="custom-field-section-head">
          <h3 class="form-dialog__section-title">{{ t('customField.options') }}</h3>
          <el-button v-if="!c.editingCustomField" link type="primary" :icon="Plus" @click="addInitialOption">
            {{ t('customField.addOptionRow') }}
          </el-button>
          <el-button v-else link type="primary" @click="c.openCustomFieldOptionModal(c.editingCustomField)">
            {{ t('customField.manageOptions') }}
          </el-button>
        </div>
        <el-form-item v-if="!c.editingCustomField" prop="initial_options" :error="c.customFieldFormErrors.initial_options" label-width="0">
          <div v-if="c.customFieldForm.initial_options.length" class="custom-field-initial-options">
            <div v-for="(opt, idx) in c.customFieldForm.initial_options" :key="idx" class="custom-field-initial-option-row">
              <el-input
                v-model="opt.label"
                maxlength="120"
                :placeholder="t('customField.displayName')"
                @input="handleInitialOptionLabelInput(idx, String($event))"
              />
              <el-input
                v-model="opt.value"
                maxlength="120"
                :placeholder="t('customField.stableValue')"
                @input="handleInitialOptionValueInput(idx, String($event))"
              />
              <TableIconButton :icon="Delete" :label="t('common.delete')" type="danger" @click="removeInitialOption(idx)" />
            </div>
          </div>
          <p v-else class="custom-field-muted-note">{{ t('customField.initialOptionsEmpty') }}</p>
        </el-form-item>
        <div v-else class="custom-field-existing-options-preview">
          <el-tag v-for="opt in (c.editingCustomField.options || [])" :key="opt.id" size="small" :type="opt.is_active ? 'info' : 'warning'" effect="plain">
            {{ opt.label }} ({{ opt.value }})
          </el-tag>
          <span v-if="!(c.editingCustomField.options || []).length" class="custom-field-muted-note">{{ t('customField.noOptions') }}</span>
        </div>
      </section>

      <section class="form-dialog__section custom-field-form-section">
        <h3 class="form-dialog__section-title">{{ t('customField.inputConfig') }}</h3>
        <div class="horizontal-form__rows">
          <el-form-item :label="t('customField.defaultValue')" prop="default_value" :error="c.customFieldFormErrors.default_value">
            <el-select
              v-if="c.customFieldForm.field_type === 'boolean'"
              v-model="c.customFieldForm.default_value"
              clearable
              value-on-clear=""
              :placeholder="t('customField.defaultBooleanPlaceholder')"
            >
              <el-option :label="t('common.yes')" value="true" />
              <el-option :label="t('common.no')" value="false" />
            </el-select>
            <el-date-picker
              v-else-if="c.customFieldForm.field_type === 'date'"
              v-model="c.customFieldForm.default_value"
              type="date"
              value-format="YYYY-MM-DD"
              :format="systemDatePickerFormat()"
              clearable
              value-on-clear=""
              :placeholder="t('customField.defaultDatePlaceholder')"
            />
            <el-input-number
              v-else-if="c.customFieldForm.field_type === 'number'"
              v-model="numberDefaultValue"
              :controls="false"
              :precision="2"
              :value-on-clear="null"
              :placeholder="t('customField.defaultNumberPlaceholder')"
            />
            <el-select
              v-else-if="c.customFieldForm.field_type === 'select'"
              v-model="c.customFieldForm.default_value"
              clearable
              value-on-clear=""
              :disabled="customFieldDefaultValueDisabled"
              :placeholder="customFieldDefaultValueDisabled ? t('customField.defaultDisabledHelp') : t('common.select')"
            >
              <el-option v-for="opt in selectableDefaultOptions" :key="opt.value" :label="`${opt.label} (${opt.value})`" :value="opt.value" />
            </el-select>
            <el-select
              v-else-if="c.customFieldForm.field_type === 'multiselect'"
              v-model="multiselectDefaultValue"
              multiple
              clearable
              collapse-tags
              :disabled="customFieldDefaultValueDisabled"
              :placeholder="customFieldDefaultValueDisabled ? t('customField.defaultDisabledHelp') : t('common.select')"
            >
              <el-option v-for="opt in selectableDefaultOptions" :key="opt.value" :label="`${opt.label} (${opt.value})`" :value="opt.value" />
            </el-select>
            <el-input
              v-else-if="c.customFieldForm.field_type === 'textarea'"
              v-model="c.customFieldForm.default_value"
              type="textarea"
              :rows="2"
              maxlength="255"
            />
            <el-input v-else v-model="c.customFieldForm.default_value" maxlength="255" />
            <FieldHelp :text="customFieldDefaultHelp" />
          </el-form-item>
          <el-form-item :label="t('customField.inputPlaceholder')" prop="placeholder" :error="c.customFieldFormErrors.placeholder">
            <el-input v-model="c.customFieldForm.placeholder" maxlength="255" :placeholder="t('customField.inputHintPlaceholder')" />
            <FieldHelp :text="customFieldPlaceholderHelp" />
          </el-form-item>
          <el-form-item :label="t('customField.helpText')" prop="help_text" :error="c.customFieldFormErrors.help_text">
            <el-input v-model="c.customFieldForm.help_text" type="textarea" :rows="2" maxlength="1000" show-word-limit :placeholder="t('customField.helpTextPlaceholder')" />
          </el-form-item>
        </div>
      </section>

      <section v-if="supportsValidationRules" class="form-dialog__section custom-field-form-section">
        <h3 class="form-dialog__section-title">{{ t('customField.validationSection') }}</h3>
        <el-form-item prop="validation_config" :error="c.customFieldFormErrors.validation_config" label-width="0">
          <div v-if="c.customFieldForm.field_type === 'text' || c.customFieldForm.field_type === 'textarea'" class="custom-field-validation-grid">
            <div class="custom-field-validation-cell">
              <label class="custom-field-validation-label">{{ t('customField.formatRule') }}</label>
              <el-select v-model="customFieldFormat">
                <el-option v-for="opt in customFieldFormatOptions" :key="opt.value" :label="opt.label" :value="opt.value" />
              </el-select>
            </div>
            <div v-if="customFieldFormat === 'regex'" class="custom-field-validation-cell custom-field-validation-cell--wide">
              <label class="custom-field-validation-label">{{ t('customField.regexPattern') }}</label>
              <el-input v-model="validationConfig.pattern" maxlength="500" :placeholder="t('customField.regexPlaceholder')" />
            </div>
            <div class="custom-field-validation-cell">
              <label class="custom-field-validation-label">{{ t('customField.minLength') }}</label>
              <el-input-number v-model="validationConfig.min_length" :min="0" :step="1" :precision="0" :value-on-clear="undefined" />
            </div>
            <div class="custom-field-validation-cell">
              <label class="custom-field-validation-label">{{ t('customField.maxLength') }}</label>
              <el-input-number v-model="validationConfig.max_length" :min="0" :step="1" :precision="0" :value-on-clear="undefined" />
            </div>
          </div>
          <div v-else-if="c.customFieldForm.field_type === 'multiselect'" class="custom-field-validation-grid">
            <div class="custom-field-validation-cell">
              <label class="custom-field-validation-label">{{ t('customField.minItems') }}</label>
              <el-input-number v-model="validationConfig.min_items" :min="0" :step="1" :precision="0" :value-on-clear="undefined" />
            </div>
            <div class="custom-field-validation-cell">
              <label class="custom-field-validation-label">{{ t('customField.maxItems') }}</label>
              <el-input-number v-model="validationConfig.max_items" :min="0" :step="1" :precision="0" :value-on-clear="undefined" />
            </div>
          </div>
        </el-form-item>
      </section>

      <section class="form-dialog__section custom-field-form-section">
        <h3 class="form-dialog__section-title">{{ t('customField.displayConfig') }}</h3>
        <div class="custom-field-status-strip">
          <span class="custom-field-status-strip__label">{{ t('common.status') }}</span>
          <el-switch v-model="c.customFieldForm.is_active" :active-text="t('status.active')" :inactive-text="t('status.inactive')" />
        </div>
        <div class="custom-field-visibility-row">
          <el-checkbox v-model="c.customFieldForm.form_visible">{{ t('customField.formVisible') }}</el-checkbox>
          <el-checkbox v-model="c.customFieldForm.detail_visible">{{ t('customField.detailVisible') }}</el-checkbox>
          <div class="custom-field-visibility-option">
            <div class="custom-field-visibility-control">
              <el-checkbox v-model="c.customFieldForm.list_visible">{{ t('customField.listVisible') }}</el-checkbox>
            </div>
            <FieldHelp :text="listVisibleHelp" />
          </div>
          <div class="custom-field-visibility-option">
            <div class="custom-field-visibility-control">
              <el-checkbox v-model="c.customFieldForm.filterable">{{ t('customField.filterable') }}</el-checkbox>
            </div>
            <FieldHelp :text="filterableHelp" />
          </div>
        </div>
      </section>
    </el-form>
    <template #footer>
      <el-button :disabled="c.customFieldSaving" @click="fieldDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="c.customFieldSaving" :disabled="c.customFieldSaving" @click="submitCustomField">{{ c.editingCustomField ? t('common.save') : t('common.create') }}</el-button>
    </template>
  </FormDialogShell>

  <FormDialogShell v-model="c.showCustomFieldOptionModal" class="custom-field-option-dialog" :title="t('customField.optionTitle') + (c.editingCustomField ? `: ${c.editingCustomField.name}` : '')" size="medium" :saving="c.customFieldOptionSaving" :show-close="!c.customFieldOptionSaving" :close-disabled="c.customFieldOptionSaving" :close-on-click-modal="false" :close-on-press-escape="!c.customFieldOptionSaving">
    <section class="form-dialog__section">
      <h3 class="form-dialog__section-title">{{ t('customField.existingOptions') }}</h3>
      <el-alert v-if="c.customFieldOptionError" :title="t('customField.optionLoadFailed')" type="error" show-icon :closable="false">
        <template #default>
          <span>{{ c.customFieldOptionError }}</span>
          <el-button link type="danger" :loading="c.customFieldOptionLoading" @click="c.retryCustomFieldOptions">{{ t('customField.retry') }}</el-button>
        </template>
      </el-alert>
      <PagedTable
        v-else
        v-model:current-page="c.customFieldOptionPage"
        v-model:page-size="c.customFieldOptionPageSize"
        :total="c.customFieldOptionTotal"
        @update:current-page="c.changeCustomFieldOptionPage"
        @update:page-size="c.changeCustomFieldOptionPageSize"
      >
        <el-table v-loading="c.customFieldOptionLoading" :data="c.editingCustomField?.options || []" size="small">
          <template #empty><el-empty :image-size="48" :description="t('customField.noOptions')" /></template>
          <el-table-column prop="value" :label="t('customField.stableValue')" /><el-table-column prop="label" :label="t('customField.displayName')" /><el-table-column prop="sort_order" :label="t('customField.order')" width="70" align="center" /><el-table-column :label="t('common.status')" width="80"><template #default="{ row }"><StatusTag size="small" :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" /></template></el-table-column>
          <el-table-column :label="t('common.operation')" width="84">
            <template #default="{ row }">
              <div class="ep-table-actions">
                <el-button-group>
                  <TableIconButton
                    :icon="Edit"
                    :label="t('common.edit')"
                    type="primary"
                    :disabled="c.customFieldOptionActionId === row.id || c.customFieldOptionSaving"
                    @click="c.openCustomFieldOptionModal(c.editingCustomField, row)"
                  />
                  <TableIconButton :icon="Delete" :label="t('common.delete')" type="danger" :disabled="c.customFieldOptionActionId === row.id || c.customFieldOptionSaving" @click="c.deleteCustomFieldOption(row)" />
                </el-button-group>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </PagedTable>
    </section>
    <section class="form-dialog__section custom-field-option-form-section">
      <div class="custom-field-section-head">
        <h3 class="form-dialog__section-title">
          {{ c.editingCustomFieldOption ? t('customField.editOptionInfo') : t('customField.optionInfo') }}
        </h3>
        <el-button
          v-if="c.editingCustomFieldOption"
          link
          type="primary"
          :disabled="c.customFieldOptionSaving"
          @click="c.openCustomFieldOptionModal(c.editingCustomField)"
        >
          {{ t('customField.cancelEditOption') }}
        </el-button>
      </div>
      <el-form ref="customFieldOptionFormRef" :model="c.customFieldOptionForm" :rules="customFieldOptionFormRules" label-position="right" class="horizontal-form horizontal-form__rows" :validate-on-rule-change="false" @submit.prevent="submitCustomFieldOption">
        <el-form-item :label="t('customField.stableValue')" prop="value" required :error="c.customFieldOptionFormErrors.value"><el-input v-model="c.customFieldOptionForm.value" maxlength="120" /></el-form-item>
        <el-form-item :label="t('customField.displayName')" prop="label" required :error="c.customFieldOptionFormErrors.label"><el-input v-model="c.customFieldOptionForm.label" maxlength="120" /></el-form-item>
        <el-form-item :label="t('customField.order')" prop="sort_order" :error="c.customFieldOptionFormErrors.sort_order"><el-input-number v-model="customFieldOptionSortOrderValue" :min="0" :step="1" :precision="0" :value-on-clear="null" :aria-label="t('customField.order')" /></el-form-item>
        <el-form-item :label="t('common.status')">
          <el-select v-model="c.customFieldOptionForm.is_active" :aria-label="t('common.status')">
            <el-option :label="t('status.active')" :value="true" />
            <el-option :label="t('status.inactive')" :value="false" />
          </el-select>
        </el-form-item>
      </el-form>
    </section>
    <template #footer><el-button :disabled="c.customFieldOptionSaving" @click="c.showCustomFieldOptionModal = false">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="c.customFieldOptionSaving" :disabled="c.customFieldOptionSaving" @click="submitCustomFieldOption">{{ c.editingCustomFieldOption ? t('common.save') : t('common.create') }}</el-button></template>
  </FormDialogShell>
</template>

<style scoped>
.config-inline-select {
  width: 132px;
}

.config-code-pill {
  display: inline-block;
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--el-fill-color-light);
  color: var(--el-text-color-secondary);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: var(--font-size-xs);
}

.custom-field-key-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.custom-field-switch-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.custom-field-switch-hint {
  font-size: 12.5px;
  color: var(--el-text-color-secondary);
  line-height: 1.4;
}

.custom-field-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.custom-field-section-head .form-dialog__section-title {
  margin-bottom: 0;
}

.custom-field-initial-options {
  display: grid;
  gap: 8px;
  width: 100%;
}

.custom-field-initial-option-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
}

.custom-field-existing-options-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
}

.custom-field-muted-note {
  margin: 0;
  font-size: 12.5px;
  color: var(--el-text-color-secondary);
}

.custom-field-validation-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  width: 100%;
}

.custom-field-validation-cell {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.custom-field-validation-cell--wide {
  grid-column: span 2;
}

.custom-field-validation-label {
  font-size: 12.5px;
  color: var(--el-text-color-secondary);
  line-height: 1.4;
}

.custom-field-status-strip {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.custom-field-status-strip__label {
  font-size: 13px;
  font-weight: 500;
  color: var(--el-text-color-regular);
}

@media (max-width: 720px) {
  .custom-field-validation-grid {
    grid-template-columns: 1fr;
  }

  .custom-field-validation-cell--wide {
    grid-column: span 1;
  }
}
</style>
