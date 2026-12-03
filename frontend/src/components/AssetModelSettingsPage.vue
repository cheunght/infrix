<script setup lang="ts">
import { revisionHeaders } from "../revision";
import { computed, onBeforeUnmount, onMounted, proxyRefs, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { CircleCheck, CircleClose, CopyDocument, Delete, Edit, Filter } from "@element-plus/icons-vue";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { ApiError, isAbortError, pageItems, pageTotal, type PageResult } from "../api";
import { normalizeApiError } from "../error-handling";
import type { PageContext } from "../page-context";
import type { AssetModel, AssetModelImportPreview, CustomFieldSet, DictionaryItem } from "../types";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import SearchField from "./SearchField.vue";
import PagedTable from "./PagedTable.vue";
import StatusTag from "./StatusTag.vue";
import FormDialogShell from "./FormDialogShell.vue";
import TableIconButton from "./TableIconButton.vue";
import ToolbarIconButton from "./page/ToolbarIconButton.vue";
import ImportExportActions from "./page/ImportExportActions.vue";
import ActiveFilterBar, { type ActiveFilterChip } from "./ActiveFilterBar.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";
import ReferenceImportReview from "./ReferenceImportReview.vue";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../form-validation";

const props = defineProps<{ context: PageContext }>();
const { t } = useI18n();
const c = proxyRefs(props.context);

type ModelForm = {
  name: string;
  manufacturer: string;
  device_type: string;
  fieldset: string;
  model_number: string;
  default_warranty_months: number | null;
  expected_life_months: number | null;
  notes: string;
  is_active: boolean;
};

const emptyForm = (): ModelForm => ({
  name: "",
  manufacturer: "",
  device_type: "",
  fieldset: "",
  model_number: "",
  default_warranty_months: null,
  expected_life_months: null,
  notes: "",
  is_active: true,
});

const rows = ref<AssetModel[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const search = ref("");
const active = ref("");
const filterManufacturer = ref("");
const filterDeviceType = ref("");
const filterFieldset = ref("");
const loading = ref(false);
let loadRequestId = 0;
let loadController: AbortController | null = null;
onBeforeUnmount(() => {
  loadRequestId += 1;
  loadController?.abort();
  importRequestId += 1;
  importController?.abort();
});
const error = ref("");
const dialogError = ref("");
const actionId = ref<number | null>(null);
const saving = ref(false);
const showModal = ref(false);
const editing = ref<AssetModel | null>(null);
const form = ref<ModelForm>(emptyForm());
const formErrors = ref<Record<string, string>>({});
const formRef = ref<FormInstance>();
const manufacturers = ref<DictionaryItem[]>([]);
const deviceTypes = ref<DictionaryItem[]>([]);
const fieldsets = ref<CustomFieldSet[]>([]);
const exporting = ref(false);
const showImportModal = ref(false);
const importFile = ref<File | null>(null);
const importFileInput = ref<HTMLInputElement>();
const importPreview = ref<AssetModelImportPreview | null>(null);
const importPreviewing = ref(false);
const importing = ref(false);
const importError = ref("");
let importRequestId = 0;
let importController: AbortController | null = null;
const showModelFilters = ref(false);
const modelFilterDraft = reactive({ manufacturer: "", fieldset: "" });
const filterLabelMap = reactive({ manufacturer: "", deviceType: "", fieldset: "" });
const filterDraftLabelMap = reactive({ manufacturer: "", fieldset: "" });
const selectedMeta = reactive({
  manufacturerName: "",
  deviceTypeName: "",
  fieldsetName: "",
  inheritedFieldsetName: "",
});

function mapDictionary(item: Record<string, unknown>): SearchableSelectOption {
  const value = item as unknown as DictionaryItem;
  return { value: String(value.id), label: value.name, secondary: value.code || "", disabled: value.is_active === false, data: value };
}

function mapFieldset(item: Record<string, unknown>): SearchableSelectOption {
  const value = item as unknown as CustomFieldSet;
  return { value: String(value.id), label: value.name, secondary: value.description || "", disabled: value.is_active === false, data: value };
}

function keepDeviceTypeOption(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  const deviceType = selected?.data as (DictionaryItem & { default_fieldset_name?: string | null }) | undefined;
  selectedMeta.deviceTypeName = selected?.label || "";
  selectedMeta.inheritedFieldsetName = deviceType?.default_fieldset_name || "";
  if (deviceType && !deviceTypes.value.some((item) => item.id === deviceType.id)) {
    deviceTypes.value = [...deviceTypes.value, deviceType];
  }
}

function keepManufacturerOption(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  selectedMeta.manufacturerName = selected?.label || "";
}

function keepFieldsetOption(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  selectedMeta.fieldsetName = selected?.label || "";
}

const inheritedFieldsetName = computed(() => {
  const item = deviceTypes.value.find((entry) => String(entry.id) === form.value.device_type) as (DictionaryItem & { default_fieldset_name?: string }) | undefined;
  if (item) return item.default_fieldset_name || t("assetModel.unset");
  return selectedMeta.inheritedFieldsetName || t("assetModel.unset");
});

const selectedManufacturerOption = computed<SearchableSelectOption | null>(() => {
  if (!form.value.manufacturer) return null;
  const item = manufacturers.value.find((entry) => String(entry.id) === form.value.manufacturer);
  if (item) return mapDictionary(item as unknown as Record<string, unknown>);
  return selectedMeta.manufacturerName ? { value: form.value.manufacturer, label: selectedMeta.manufacturerName } : null;
});
const selectedDeviceTypeOption = computed<SearchableSelectOption | null>(() => {
  if (!form.value.device_type) return null;
  const item = deviceTypes.value.find((entry) => String(entry.id) === form.value.device_type);
  if (item) return mapDictionary(item as unknown as Record<string, unknown>);
  return selectedMeta.deviceTypeName ? { value: form.value.device_type, label: selectedMeta.deviceTypeName } : null;
});
const selectedFieldsetOption = computed<SearchableSelectOption | null>(() => {
  if (!form.value.fieldset) return null;
  const item = fieldsets.value.find((entry) => String(entry.id) === form.value.fieldset);
  if (item) return mapFieldset(item as unknown as Record<string, unknown>);
  return selectedMeta.fieldsetName ? { value: form.value.fieldset, label: selectedMeta.fieldsetName } : null;
});
const selectedFilterManufacturerOption = computed<SearchableSelectOption | null>(() => {
  if (!modelFilterDraft.manufacturer) return null;
  const item = manufacturers.value.find((entry) => String(entry.id) === modelFilterDraft.manufacturer);
  if (item) return mapDictionary(item as unknown as Record<string, unknown>);
  return filterDraftLabelMap.manufacturer ? { value: modelFilterDraft.manufacturer, label: filterDraftLabelMap.manufacturer } : null;
});
const selectedInlineDeviceTypeOption = computed<SearchableSelectOption | null>(() => {
  if (!filterDeviceType.value) return null;
  const item = deviceTypes.value.find((entry) => String(entry.id) === filterDeviceType.value);
  if (item) return mapDictionary(item as unknown as Record<string, unknown>);
  return filterLabelMap.deviceType ? { value: filterDeviceType.value, label: filterLabelMap.deviceType } : null;
});
const selectedFilterFieldsetOption = computed<SearchableSelectOption | null>(() => {
  if (!modelFilterDraft.fieldset) return null;
  const item = fieldsets.value.find((entry) => String(entry.id) === modelFilterDraft.fieldset);
  if (item) return mapFieldset(item as unknown as Record<string, unknown>);
  return filterDraftLabelMap.fieldset ? { value: modelFilterDraft.fieldset, label: filterDraftLabelMap.fieldset } : null;
});
const drawerFilterCount = computed(() =>
  Number(Boolean(filterManufacturer.value)) +
  Number(Boolean(filterFieldset.value)),
);

const activeFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (filterManufacturer.value) {
    chips.push({
      key: "manufacturer",
      label: `${t("assetModel.manufacturer")}: ${filterLabelMap.manufacturer || filterManufacturer.value}`,
    });
  }
  if (filterDeviceType.value) {
    chips.push({
      key: "deviceType",
      label: `${t("assetModel.category")}: ${filterLabelMap.deviceType || filterDeviceType.value}`,
    });
  }
  if (filterFieldset.value) {
    chips.push({
      key: "fieldset",
      label: `${t("assetModel.fieldset")}: ${filterLabelMap.fieldset || filterFieldset.value}`,
    });
  }
  if (active.value) {
    chips.push({
      key: "active",
      label: `${t("common.status")}: ${active.value === "true" ? t("status.active") : t("status.inactive")}`,
    });
  }
  return chips;
});

function pickFilterOption(
  field: "manufacturer" | "fieldset",
  option: SearchableSelectOption | SearchableSelectOption[] | null,
) {
  const selected = Array.isArray(option) ? option[0] : option;
  filterDraftLabelMap[field] = selected?.label || "";
}

function handleInlineDeviceTypeSelect(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  filterLabelMap.deviceType = selected?.label || "";
}

function handleInlineDeviceTypeChange(value: string | number | (string | number)[] | null | undefined) {
  const next = typeof value === "string" || typeof value === "number" ? String(value) : "";
  filterDeviceType.value = next;
  if (!next) filterLabelMap.deviceType = "";
  searchModels();
}

function openModelAssets(model: AssetModel) {
  if (!c.can("assets.view")) return;
  const query: Record<string, string> = { model: model.name };
  if (model.manufacturer) query.manufacturer = String(model.manufacturer);
  c.goToAssets(query);
}

function removeFilterChip(key: string) {
  if (key === "manufacturer") {
    filterManufacturer.value = "";
    filterLabelMap.manufacturer = "";
  } else if (key === "deviceType") {
    filterDeviceType.value = "";
    filterLabelMap.deviceType = "";
  } else if (key === "fieldset") {
    filterFieldset.value = "";
    filterLabelMap.fieldset = "";
  } else if (key === "active") {
    active.value = "";
  }
  searchModels();
}

function resetAllFilters() {
  search.value = "";
  active.value = "";
  filterManufacturer.value = "";
  filterDeviceType.value = "";
  filterFieldset.value = "";
  filterLabelMap.manufacturer = "";
  filterLabelMap.deviceType = "";
  filterLabelMap.fieldset = "";
  searchModels();
}

const canManage = computed(() => c.canManageReferences());
const canExport = computed(() => c.can("settings.manage"));
const formRules = computed<FormRules>(() => ({
  name: [{ required: true, whitespace: true, message: t("assetModel.nameRequired"), trigger: "blur" }],
  manufacturer: [{ required: true, message: t("assetModel.manufacturerRequired"), trigger: "change" }],
  device_type: [{ required: true, message: t("assetModel.deviceTypeRequired"), trigger: "change" }],
  default_warranty_months: [{ validator: (_rule, value, callback) => validateMonths(value, callback), trigger: ["blur", "change"] }],
  expected_life_months: [{ validator: (_rule, value, callback) => validateMonths(value, callback), trigger: ["blur", "change"] }],
}));

function validateMonths(value: unknown, callback: (error?: Error) => void) {
  if (value === null || value === undefined || value === "") return callback();
  const number = Number(value);
  if (!Number.isInteger(number) || number < 0) return callback(new Error(t("assetModel.monthsInvalid")));
  callback();
}

function monthText(value: number | null | undefined): string {
  return value == null ? t("assetModel.unset") : `${value} ${t("common.months")}`;
}

async function loadModels(): Promise<boolean> {
  if (!c.can("settings.view")) return false;
  const requestId = ++loadRequestId;
  loadController?.abort();
  const controller = new AbortController();
  loadController = controller;
  loading.value = true;
  error.value = "";
  const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value), is_active: active.value || "all" });
  if (search.value.trim()) params.set("search", search.value.trim());
  if (filterManufacturer.value) params.set("manufacturer", filterManufacturer.value);
  if (filterDeviceType.value) params.set("device_type", filterDeviceType.value);
  if (filterFieldset.value) params.set("fieldset", filterFieldset.value);
  try {
    const payload = await c.request<PageResult<AssetModel>>(`/asset-models/?${params.toString()}`, { signal: controller.signal });
    if (requestId !== loadRequestId || controller.signal.aborted) return false;
    rows.value = pageItems(payload);
    total.value = pageTotal(payload);
    return true;
  } catch (loadError) {
    if (requestId !== loadRequestId || controller.signal.aborted || isAbortError(loadError)) return false;
    const normalized = normalizeApiError(loadError);
    error.value = normalized.kind === "unknown" ? t("assetModel.loadFailed") : normalized.message;
    rows.value = [];
    total.value = 0;
    return false;
  } finally {
    if (requestId === loadRequestId) {
      loading.value = false;
      loadController = null;
    }
  }
}

async function loadAll() {
  await loadModels();
}

function searchModels() {
  page.value = 1;
  void loadModels();
}

function changePage(next: number) {
  page.value = next;
  void loadModels();
}

function changePageSize(next: number) {
  pageSize.value = next;
  page.value = 1;
  void loadModels();
}

function openModal(model?: AssetModel) {
  if (!canManage.value) return;
  editing.value = model || null;
  form.value = model
    ? {
        name: model.name,
        manufacturer: model.manufacturer == null ? "" : String(model.manufacturer),
        device_type: model.device_type == null ? "" : String(model.device_type),
        fieldset: model.fieldset == null ? "" : String(model.fieldset),
        model_number: model.model_number || "",
        default_warranty_months: model.default_warranty_months,
        expected_life_months: model.expected_life_months,
        notes: model.notes || "",
        is_active: model.is_active,
      }
    : emptyForm();
  selectedMeta.manufacturerName = model?.manufacturer_name || "";
  selectedMeta.deviceTypeName = model?.device_type_name || "";
  selectedMeta.fieldsetName = model?.fieldset_name || "";
  selectedMeta.inheritedFieldsetName = model && !model.fieldset ? (model.effective_fieldset?.name || "") : "";
  formErrors.value = {};
  dialogError.value = "";
  showModal.value = true;
}

function cloneModel(model: AssetModel) {
  if (!canManage.value) return;
  editing.value = null;
  form.value = {
    name: `${model.name} (${t("customFieldSet.copySuffix")})`.slice(0, 160),
    manufacturer: model.manufacturer == null ? "" : String(model.manufacturer),
    device_type: model.device_type == null ? "" : String(model.device_type),
    fieldset: model.fieldset == null ? "" : String(model.fieldset),
    model_number: "",
    default_warranty_months: model.default_warranty_months,
    expected_life_months: model.expected_life_months,
    notes: model.notes || "",
    is_active: true,
  };
  selectedMeta.manufacturerName = model.manufacturer_name || "";
  selectedMeta.deviceTypeName = model.device_type_name || "";
  selectedMeta.fieldsetName = model.fieldset_name || "";
  selectedMeta.inheritedFieldsetName = !model.fieldset ? (model.effective_fieldset?.name || "") : "";
  formErrors.value = {};
  dialogError.value = "";
  showModal.value = true;
}

function fieldError(field: string): string {
  return formErrors.value[field] || "";
}

function openFieldsetManagement() {
  c.openAssetConfiguration("fieldsets");
}

function openDeviceTypeManagement() {
  c.openAssetConfiguration("device-types");
}

function openManufacturerManagement() {
  c.openDictionarySection("manufacturers");
}

function openModelFilters() {
  modelFilterDraft.manufacturer = filterManufacturer.value;
  modelFilterDraft.fieldset = filterFieldset.value;
  filterDraftLabelMap.manufacturer = filterLabelMap.manufacturer;
  filterDraftLabelMap.fieldset = filterLabelMap.fieldset;
  showModelFilters.value = true;
}

function clearModelFilters() {
  modelFilterDraft.manufacturer = "";
  modelFilterDraft.fieldset = "";
  filterDraftLabelMap.manufacturer = "";
  filterDraftLabelMap.fieldset = "";
}

function applyModelFilters() {
  filterManufacturer.value = modelFilterDraft.manufacturer;
  filterFieldset.value = modelFilterDraft.fieldset;
  filterLabelMap.manufacturer = modelFilterDraft.manufacturer ? filterDraftLabelMap.manufacturer : "";
  filterLabelMap.fieldset = modelFilterDraft.fieldset ? filterDraftLabelMap.fieldset : "";
  searchModels();
  showModelFilters.value = false;
}

async function saveModel() {
  if (!canManage.value || saving.value) return;
  if (!(await validateFormAndScroll(formRef.value))) return;
  saving.value = true;
  formErrors.value = {};
  dialogError.value = "";
  try {
    const body = {
      name: form.value.name.trim(),
      manufacturer: Number(form.value.manufacturer),
      device_type: Number(form.value.device_type),
      fieldset: form.value.fieldset ? Number(form.value.fieldset) : null,
      model_number: form.value.model_number.trim(),
      default_warranty_months: form.value.default_warranty_months,
      expected_life_months: form.value.expected_life_months,
      notes: form.value.notes.trim(),
      is_active: form.value.is_active,
    };
    await c.request(editing.value ? `/asset-models/${editing.value.id}/` : "/asset-models/", {
      method: editing.value ? "PATCH" : "POST",
      headers: revisionHeaders(editing.value),
      body: JSON.stringify(body),
    });
    showModal.value = false;
    ElMessage.success(t("assetModel.saved"));
    await loadModels();
  } catch (saveError) {
    const normalized = normalizeApiError(saveError);
    formErrors.value = Object.fromEntries(Object.entries(normalized.fieldErrors).map(([key, messages]) => [key, messages.join("；")]));
    if (!Object.keys(formErrors.value).length) dialogError.value = normalized.kind === "unknown" ? t("assetModel.saveFailed") : normalized.message;
  } finally {
    saving.value = false;
  }
}

async function toggleModel(model: AssetModel) {
  if (!canManage.value || actionId.value) return;
  actionId.value = model.id;
  try {
    await c.request(`/asset-models/${model.id}/`, {
      method: "PATCH",
      headers: revisionHeaders(model),
      body: JSON.stringify({ is_active: !model.is_active }),
    });
    ElMessage.success(t("assetModel.toggled"));
    await loadModels();
  } catch (toggleError) {
    error.value = normalizeApiError(toggleError).message || t("assetModel.saveFailed");
  } finally {
    actionId.value = null;
  }
}

async function deleteModel(model: AssetModel) {
  if (!canManage.value || actionId.value || (model.assets_count || 0) > 0) return;
  if (!(await c.confirmAction(t("assetModel.deleteConfirm", { name: model.name })))) return;
  actionId.value = model.id;
  try {
    await c.request(`/asset-models/${model.id}/`, { method: "DELETE" });
    ElMessage.success(t("assetModel.deleted"));
    await loadModels();
  } catch (deleteError) {
    error.value = normalizeApiError(deleteError).message || t("assetModel.deleteFailed");
  } finally {
    actionId.value = null;
  }
}

function openImport() {
  if (!canManage.value || importing.value || importPreviewing.value) return;
  importController?.abort();
  importRequestId += 1;
  importFile.value = null;
  importPreview.value = null;
  importError.value = "";
  showImportModal.value = true;
}

function importRequestErrorText(error: unknown, fallback: string): string {
  const normalized = normalizeApiError(error);
  const fieldMessage = Object.values(normalized.fieldErrors).flat().join("；");
  return fieldMessage || normalized.nonFieldErrors.join("；") || normalized.message || fallback;
}

async function chooseImportFile(event: Event) {
  if (!canManage.value || importing.value || importPreviewing.value) return;
  const selected = (event.target as HTMLInputElement).files?.[0] || null;
  if (!selected) return;
  importFile.value = selected;
  importPreview.value = null;
  importError.value = "";
  const body = new FormData();
  body.append("file", selected);
  importController?.abort();
  const controller = new AbortController();
  importController = controller;
  const requestId = ++importRequestId;
  importPreviewing.value = true;
  try {
    const preview = await c.request<AssetModelImportPreview>("/asset-models/import/preview/", { method: "POST", body, signal: controller.signal });
    if (controller.signal.aborted || requestId !== importRequestId) return;
    importPreview.value = preview;
  } catch (previewError) {
    if (isAbortError(previewError) || requestId !== importRequestId) return;
    importError.value = importRequestErrorText(previewError, t("assetModel.previewFailed"));
  } finally {
    if (requestId === importRequestId) {
      importPreviewing.value = false;
      importController = null;
      if (importFileInput.value) importFileInput.value.value = "";
    }
  }
}

async function confirmImport() {
  if (!canManage.value || !importFile.value || !importPreview.value?.valid || importPreview.value.invalid || importing.value || importPreviewing.value) return;
  const body = new FormData();
  body.append("file", importFile.value);
  importController?.abort();
  const controller = new AbortController();
  importController = controller;
  const requestId = ++importRequestId;
  importing.value = true;
  importError.value = "";
  try {
    const result = await c.request<{ created: number }>("/asset-models/import/", { method: "POST", body, signal: controller.signal });
    if (controller.signal.aborted || requestId !== importRequestId) return;
    showImportModal.value = false;
    ElMessage.success(t("assetModel.importSuccess", { count: result.created }));
    const refreshed = await loadModels();
    if (!refreshed && !controller.signal.aborted && requestId === importRequestId) ElMessage.warning(t("common.refreshFailed"));
  } catch (commitError) {
    if (isAbortError(commitError) || requestId !== importRequestId) return;
    const details = commitError instanceof ApiError ? commitError.details : null;
    if (details && typeof details === "object" && "preview" in details) {
      const latest = (details as { preview?: AssetModelImportPreview }).preview;
      if (latest && Array.isArray(latest.rows)) importPreview.value = latest;
    }
    importError.value = importRequestErrorText(commitError, t("assetModel.importFailed"));
  } finally {
    if (requestId === importRequestId) { importing.value = false; importController = null; }
  }
}

async function downloadTemplate() {
  if (!canManage.value) return;
  try {
    await c.downloadFile("/asset-models/import/template/", "infrix-asset-model-import.xlsx");
  } catch (downloadError) {
    importError.value = normalizeApiError(downloadError).message || t("assetModel.importFailed");
  }
}

async function exportModels() {
  if (!canExport.value || exporting.value) return;
  exporting.value = true;
  const params = new URLSearchParams();
  if (search.value.trim()) params.set("search", search.value.trim());
  if (active.value) params.set("is_active", active.value);
  if (filterManufacturer.value) params.set("manufacturer", filterManufacturer.value);
  if (filterDeviceType.value) params.set("device_type", filterDeviceType.value);
  if (filterFieldset.value) params.set("fieldset", filterFieldset.value);
  try {
    await c.downloadFile(`/reports/asset-models/export/${params.size ? `?${params}` : ""}`, "infrix-asset-models.xlsx");
  } catch (exportError) {
    error.value = normalizeApiError(exportError).message || t("assetModel.exportFailed");
  } finally {
    exporting.value = false;
  }
}

const modelDialogGuard = useUnsavedDialogGuard({
  visible: showModal,
  saving,
  snapshot: () => JSON.stringify(form.value),
  resetOn: [() => editing.value?.id],
});

onMounted(() => void loadAll());
</script>

<template>
  <PageContainer>
    <template #toolbar>
      <PageToolbar>
        <template #search>
          <SearchField v-model="search" :loading="loading" :placeholder="t('assetModel.listSearchPlaceholder')" :aria-label="t('assetModel.listSearchPlaceholder')" @search="searchModels" />
        </template>
        <template #filters>
          <SearchableSelect
            class="toolbar-filter--md config-inline-select config-inline-select--wide"
            :model-value="filterDeviceType"
            :request="c.request"
            endpoint="/device-types/"
            :map-option="mapDictionary"
            :base-query="{ is_active: 'all' }"
            :selected-option="selectedInlineDeviceTypeOption"
            :placeholder="t('assetModel.category')"
            :aria-label="t('assetModel.category')"
            clearable
            @update:model-value="handleInlineDeviceTypeChange"
            @select="handleInlineDeviceTypeSelect"
          />
          <el-select
            v-model="active"
            clearable
            class="toolbar-filter--sm config-inline-select"
            :placeholder="t('common.status')"
            :aria-label="t('common.status')"
            @change="searchModels"
          >
            <el-option :label="t('status.active')" value="true" />
            <el-option :label="t('status.inactive')" value="false" />
          </el-select>
          <ToolbarIconButton :icon="Filter" :label="t('asset.moreFilters')" :badge="drawerFilterCount" @click="openModelFilters" />
        </template>
        <template v-if="canExport" #actions>
          <ImportExportActions :can-import="canManage" :can-export="canExport" :exporting="exporting" @import="openImport" @export="exportModels" />
        </template>
        <template v-if="canManage" #primary>
          <el-button type="primary" :disabled="saving" @click="openModal()">{{ t('assetModel.add') }}</el-button>
        </template>
      </PageToolbar>
    </template>
    <PageContent surface>
      <ActiveFilterBar :chips="activeFilterChips" @remove="removeFilterChip" @clear="resetAllFilters" />
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false">
        <template #default><el-button link type="danger" :loading="loading" @click="loadAll">{{ t('common.retry') }}</el-button></template>
      </el-alert>
      <PagedTable v-else v-model:current-page="page" v-model:page-size="pageSize" :total="total" @update:current-page="changePage" @update:page-size="changePageSize">
        <el-table v-loading="loading" :data="rows" table-layout="fixed">
          <template #empty>
            <span v-if="loading">{{ t('common.loadingData') }}</span>
            <el-empty v-else :image-size="56" :description="search.trim() || active || filterManufacturer || filterDeviceType || filterFieldset ? t('assetModel.noMatch') : t('assetModel.empty')">
              <el-button v-if="search.trim() || active || filterManufacturer || filterDeviceType || filterFieldset" link type="primary" @click="resetAllFilters">{{ t('common.clearFilters') }}</el-button>
            </el-empty>
          </template>
          <el-table-column :label="t('assetModel.name')" min-width="140">
            <template #default="{ row }">
              <div class="asset-model-cell">
                <strong :title="row.name">{{ row.name }}</strong>
                <code v-if="row.model_number" class="config-code-pill" :title="row.model_number">{{ row.model_number }}</code>
                <span v-else>{{ t('assetModel.unset') }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="manufacturer_name" :label="t('assetModel.manufacturer')" min-width="92" show-overflow-tooltip />
          <el-table-column prop="device_type_name" :label="t('assetModel.category')" min-width="92" show-overflow-tooltip />
          <el-table-column :label="t('assetModel.fieldset')" min-width="120">
            <template #default="{ row }">
              <div class="asset-model-cell">
                <strong :title="row.effective_fieldset?.name || ''">{{ row.effective_fieldset?.name || t('assetModel.unset') }}</strong>
                <span v-if="row.effective_fieldset">{{ row.fieldset ? t('assetModel.fieldsetSpecified') : t('assetModel.fieldsetInherited') }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('assetModel.lifecycleDefaults')" min-width="136">
            <template #default="{ row }">
              <div class="asset-model-cell">
                <span>{{ t('assetModel.warrantyShort') }}：{{ monthText(row.default_warranty_months) }}</span>
                <span>{{ t('assetModel.lifeShort') }}：{{ monthText(row.expected_life_months) }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('assetModel.assetsCount')" width="104" align="center">
            <template #default="{ row }">
              <el-button
                v-if="(row.assets_count || 0) > 0 && c.can('assets.view')"
                link
                type="primary"
                class="config-count-link"
                @click="openModelAssets(row)"
              >
                {{ row.assets_count }}
              </el-button>
              <span v-else class="config-count-muted">{{ row.assets_count || 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('assetModel.status')" width="94"><template #default="{ row }"><StatusTag :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" /></template></el-table-column>
          <el-table-column v-if="canManage" :label="t('common.operation')" width="152" fixed="right">
            <template #default="{ row }">
              <div class="ep-table-actions">
                <el-button-group>
                  <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" :disabled="actionId === row.id || saving" @click="openModal(row)" />
                  <TableIconButton :icon="CopyDocument" :label="t('assetModel.clone')" :disabled="actionId === row.id || saving" @click="cloneModel(row)" />
                  <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" :disabled="actionId === row.id" @click="toggleModel(row)" />
                  <TableIconButton :icon="Delete" :label="(row.assets_count || 0) > 0 ? t('customFieldSet.deleteBlocked') : t('common.delete')" type="danger" :disabled="actionId === row.id || (row.assets_count || 0) > 0" @click="deleteModel(row)" />
                </el-button-group>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </PagedTable>
    </PageContent>
  </PageContainer>

  <el-drawer v-model="showModelFilters" :title="t('asset.moreFilters')" size="min(360px, 94vw)" append-to-body>
    <div class="filter-drawer-form">
      <el-form label-position="top">
        <el-form-item :label="t('assetModel.manufacturer')">
          <SearchableSelect
            v-model="modelFilterDraft.manufacturer"
            :request="c.request"
            endpoint="/manufacturers/"
            :map-option="mapDictionary"
            :base-query="{ is_active: 'all' }"
            :selected-option="selectedFilterManufacturerOption"
            :placeholder="t('assetModel.manufacturer')"
            @select="pickFilterOption('manufacturer', $event)"
          />
        </el-form-item>
        <el-form-item :label="t('assetModel.fieldset')">
          <SearchableSelect
            v-model="modelFilterDraft.fieldset"
            :request="c.request"
            endpoint="/custom-fieldsets/"
            :map-option="mapFieldset"
            :base-query="{ is_active: 'all' }"
            :selected-option="selectedFilterFieldsetOption"
            :placeholder="t('assetModel.fieldset')"
            @select="pickFilterOption('fieldset', $event)"
          />
        </el-form-item>
      </el-form>
    </div>
    <template #footer>
      <div class="filter-drawer__footer">
        <el-button @click="clearModelFilters">{{ t('common.clearFilters') }}</el-button>
        <el-button @click="showModelFilters = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="applyModelFilters">{{ t('asset.applyFilters') }}</el-button>
      </div>
    </template>
  </el-drawer>

  <FormDialogShell v-model="showModal" :title="editing ? t('assetModel.editTitle') : t('assetModel.createTitle')" :description="t('assetModel.description')" size="large" :saving="saving" :show-close="!saving" :close-disabled="saving" :close-on-click-modal="false" :close-on-press-escape="!saving" :confirm-close="modelDialogGuard.confirmClose">
    <el-alert v-if="dialogError" :title="dialogError" type="error" show-icon :closable="false" class="config-dialog-error" />
    <el-form ref="formRef" class="dialog-grid-form" :model="form" :rules="formRules" label-position="top" :validate-on-rule-change="false" @submit.prevent="saveModel">
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t('assetModel.title') }}</h3>
        <div class="dialog-grid-form__grid">
          <el-form-item :label="t('assetModel.name')" prop="name" required :error="fieldError('name')"><el-input v-model="form.name" maxlength="160" /></el-form-item>
          <el-form-item :label="t('assetModel.modelNumber')" :error="fieldError('model_number')"><el-input v-model="form.model_number" maxlength="160" /></el-form-item>
          <el-form-item :label="t('assetModel.manufacturer')" prop="manufacturer" required :error="fieldError('manufacturer')"><SearchableSelect v-model="form.manufacturer" :request="c.request" endpoint="/manufacturers/" :map-option="mapDictionary" :base-query="{ is_active: true }" :selected-option="selectedManufacturerOption" :placeholder="t('assetModel.unset')" @select="keepManufacturerOption" /><el-button class="dialog-grid-form__field-link" link type="primary" size="small" @click="openManufacturerManagement">{{ t('assetModel.manageManufacturers') }}</el-button></el-form-item>
          <el-form-item :label="t('assetModel.category')" prop="device_type" required :error="fieldError('device_type')"><SearchableSelect v-model="form.device_type" :request="c.request" endpoint="/device-types/" :map-option="mapDictionary" :base-query="{ is_active: true }" :selected-option="selectedDeviceTypeOption" :placeholder="t('assetModel.unset')" @select="keepDeviceTypeOption" /><el-button class="dialog-grid-form__field-link" link type="primary" size="small" @click="openDeviceTypeManagement">{{ t('assetModel.manageDeviceTypes') }}</el-button></el-form-item>
          <el-form-item :label="t('assetModel.fieldset')" :error="fieldError('fieldset')"><SearchableSelect v-model="form.fieldset" :request="c.request" endpoint="/custom-fieldsets/" :map-option="mapFieldset" :base-query="{ is_active: true }" :selected-option="selectedFieldsetOption" clearable :placeholder="t('assetModel.inheritFieldset')" @select="keepFieldsetOption" /><div v-if="!form.fieldset && form.device_type" class="asset-model-inherited-hint">{{ t('assetModel.inheritedFieldsetHint', { name: inheritedFieldsetName }) }}</div><el-button class="dialog-grid-form__field-link" link type="primary" size="small" @click="openFieldsetManagement">{{ t('assetModel.manageFieldsets') }}</el-button></el-form-item>
          <el-form-item :label="t('assetModel.status')"><el-select v-model="form.is_active"><el-option :label="t('status.active')" :value="true" /><el-option :label="t('status.inactive')" :value="false" /></el-select></el-form-item>
          <el-form-item :label="t('assetModel.defaultWarranty')" prop="default_warranty_months" :error="fieldError('default_warranty_months')"><el-input-number v-model="form.default_warranty_months" :min="0" :precision="0" :step="1" :value-on-clear="null" /></el-form-item>
          <el-form-item :label="t('assetModel.expectedLife')" prop="expected_life_months" :error="fieldError('expected_life_months')"><el-input-number v-model="form.expected_life_months" :min="0" :precision="0" :step="1" :value-on-clear="null" /></el-form-item>
          <el-form-item class="dialog-grid-form__field--full" :label="t('common.notes')" :error="fieldError('notes')"><el-input v-model="form.notes" type="textarea" :rows="3" /></el-form-item>
        </div>
      </section>
    </el-form>
    <template #footer><el-button :disabled="saving" @click="modelDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="saving" :disabled="saving || !canManage" @click="saveModel">{{ editing ? t('common.save') : t('common.create') }}</el-button></template>
  </FormDialogShell>

  <FormDialogShell v-model="showImportModal" :title="t('assetModel.importTitle')" :description="t('assetModel.importHint')" size="large" :saving="importing || importPreviewing" :close-disabled="importing || importPreviewing">
    <div class="asset-model-import">
      <input ref="importFileInput" class="asset-model-import__input" type="file" accept=".xlsx" @change="chooseImportFile" />
      <div class="asset-model-import__actions">
        <el-button :loading="importPreviewing" :disabled="importing" @click="importFileInput?.click()">{{ t('assetModel.chooseFile') }}</el-button>
        <el-button link type="primary" :disabled="importing" @click="downloadTemplate">{{ t('assetModel.downloadTemplate') }}</el-button>
        <span v-if="importFile">{{ importFile.name }}</span>
      </div>
      <el-alert v-if="importError" :title="importError" type="error" show-icon :closable="false" />
      <template v-if="importPreview">
        <ReferenceImportReview kind="model" :preview="importPreview" :disabled="importing || importPreviewing" />
      </template>
    </div>
    <template #footer><el-button :disabled="importing || importPreviewing" @click="showImportModal = false">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="importing" :disabled="!importPreview?.valid || !!importPreview.invalid || importPreviewing" @click="confirmImport">{{ t('assetModel.import') }}</el-button></template>
  </FormDialogShell>
</template>

<style scoped>
.config-inline-select { width: 120px; }
.config-inline-select--wide { width: 168px; }
.config-code-pill { display: inline-block; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding: 1px 6px; border-radius: var(--radius-sm); background: var(--el-fill-color-light); color: var(--el-text-color-secondary); font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: var(--font-size-xs); width: fit-content; }
.config-count-link { font-variant-numeric: tabular-nums; font-weight: 600; }
.config-count-muted { font-variant-numeric: tabular-nums; color: var(--el-text-color-secondary); }
.config-dialog-error { margin-bottom: 14px; }
.asset-model-inherited-hint { flex: 0 0 100%; margin-top: 6px; color: var(--el-text-color-secondary); font-size: 12px; line-height: 1.5; }
.asset-model-cell { display: grid; gap: 3px; min-width: 0; line-height: 1.35; }
.asset-model-cell strong, .asset-model-cell span { min-width: 0; overflow-wrap: anywhere; }
.asset-model-cell strong { font-weight: 600; color: var(--el-text-color-primary); }
.asset-model-cell span { color: var(--el-text-color-secondary); font-size: 12px; }
.asset-model-import { display: grid; gap: 14px; min-width: 0; }
.asset-model-import__input { display: none; }
.asset-model-import__actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; min-width: 0; }
.asset-model-import__actions span { min-width: 0; color: var(--el-text-color-secondary); overflow-wrap: anywhere; }
</style>
