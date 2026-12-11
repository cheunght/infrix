<script setup lang="ts">
import { revisionHeaders } from "../revision";
import { computed, onBeforeUnmount, onMounted, proxyRefs, ref } from "vue";
import { useI18n } from "vue-i18n";
import { useRouter } from "vue-router";
import { ArrowDown, ArrowUp, CircleCheck, CircleClose, CopyDocument, Delete, Edit, Rank, Search } from "@element-plus/icons-vue";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { isAbortError, pageItems, pageTotal, type PageResult } from "../api";
import { normalizeApiError } from "../error-handling";
import { validateFormAndScroll } from "../form-validation";
import type { PageContext } from "../page-context";
import type { CustomField, CustomFieldSet, CustomFieldSetItem } from "../types";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import FormDialogShell from "./FormDialogShell.vue";
import PagedTable from "./PagedTable.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import SearchField from "./SearchField.vue";
import StatusTag from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";

const props = defineProps<{ context: PageContext }>();
const c = proxyRefs(props.context);
const { t } = useI18n();
const router = useRouter();

type FormState = { name: string; description: string; is_active: boolean; items: CustomFieldSetItem[] };
const emptyForm = (): FormState => ({ name: "", description: "", is_active: true, items: [] });
const rows = ref<CustomFieldSet[]>([]);
const fields = ref<CustomField[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const search = ref("");
const active = ref("");
const loading = ref(false);
let loadRequestId = 0;
let loadController: AbortController | null = null;
onBeforeUnmount(() => {
  loadRequestId += 1;
  loadController?.abort();
});
const saving = ref(false);
const error = ref("");
const dialogError = ref("");
const formErrors = ref<Record<string, string>>({});
const showModal = ref(false);
const editing = ref<CustomFieldSet | null>(null);
const form = ref<FormState>(emptyForm());
const formRef = ref<FormInstance>();
const draggedIndex = ref<number | null>(null);
const fieldSearch = ref("");
const canManage = computed(
  () => c.can("custom_fields.manage") && (c.hasGlobalWrite ? c.hasGlobalWrite() : true),
);

const availableFields = computed(() => {
  const selectedIds = new Set(form.value.items.map((item) => item.field));
  return fields.value.filter((field) => field.is_active && !selectedIds.has(field.id));
});
const filteredAvailableFields = computed(() => {
  const kw = fieldSearch.value.trim().toLowerCase();
  if (!kw) return availableFields.value;
  return availableFields.value.filter(
    (field) =>
      field.name.toLowerCase().includes(kw) ||
      field.key.toLowerCase().includes(kw),
  );
});

const rules = computed<FormRules>(() => ({
  name: [{ required: true, whitespace: true, message: t("customFieldSet.nameRequired"), trigger: "blur" }],
}));

const dialogGuard = useUnsavedDialogGuard({
  visible: showModal,
  saving,
  snapshot: () => JSON.stringify(form.value),
  resetOn: [() => editing.value?.id],
});

function handleFilterChange() {
  page.value = 1;
  void loadFieldsets();
}

function resetFilters() {
  search.value = "";
  active.value = "";
  page.value = 1;
  void loadFieldsets();
}

async function loadFieldsets() {
  const requestId = ++loadRequestId;
  loadController?.abort();
  const controller = new AbortController();
  loadController = controller;
  loading.value = true;
  error.value = "";
  const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value), is_active: active.value || "all" });
  if (search.value.trim()) params.set("search", search.value.trim());
  try {
    const payload = await c.request<PageResult<CustomFieldSet>>(`/custom-fieldsets/?${params}`, { signal: controller.signal });
    if (requestId !== loadRequestId || controller.signal.aborted) return;
    rows.value = pageItems(payload);
    total.value = pageTotal(payload);
  } catch (loadError) {
    if (requestId !== loadRequestId || controller.signal.aborted || isAbortError(loadError)) return;
    error.value = normalizeApiError(loadError).message;
  } finally {
    if (requestId === loadRequestId) {
      loading.value = false;
      loadController = null;
    }
  }
}

async function loadFields() {
  try {
    const loaded: CustomField[] = [];
    let nextPage = 1;
    let expectedTotal = 0;
    do {
      const payload = await c.request<PageResult<CustomField>>(`/custom-fields/?page=${nextPage}&page_size=100&is_active=all`);
      loaded.push(...pageItems(payload));
      expectedTotal = pageTotal(payload);
      nextPage += 1;
    } while (loaded.length < expectedTotal);
    fields.value = loaded;
  } catch (loadError) {
    fields.value = [];
    error.value = normalizeApiError(loadError).message;
  }
}

async function loadAll() {
  await Promise.all([loadFieldsets(), loadFields()]);
}

const fieldsById = computed(() => new Map(fields.value.map((field) => [field.id, field])));

const existingGroupSuggestions = computed(() => {
  const groups = new Set<string>();
  for (const item of form.value.items) {
    const g = item.group?.trim();
    if (g) groups.add(g);
  }
  for (const fs of rows.value) {
    for (const item of fs.items || []) {
      const g = item.group?.trim();
      if (g) groups.add(g);
    }
  }
  return Array.from(groups).sort((a, b) => a.localeCompare(b));
});

function fieldTypeLabel(type?: CustomField["field_type"]): string {
  if (!type) return "";
  const map: Record<CustomField["field_type"], string> = {
    text: t("customField.singleLineText"),
    textarea: t("customField.multiLineText"),
    number: t("customField.number"),
    date: t("customField.date"),
    select: t("customField.select"),
    multiselect: t("customField.multiSelect"),
    boolean: t("customField.boolean"),
  };
  return map[type] || type;
}

function itemFieldMeta(item: CustomFieldSetItem) {
  return fieldsById.value.get(item.field) || null;
}

function isItemFormHidden(item: CustomFieldSetItem): boolean {
  const meta = itemFieldMeta(item);
  if (meta) return meta.form_visible === false;
  return item.field_form_visible === false;
}

function isItemGlobal(item: CustomFieldSetItem): boolean {
  const meta = itemFieldMeta(item);
  if (meta) return meta.is_global === true;
  return item.field_is_global === true;
}

function goToCustomFields() {
  showModal.value = false;
  void router.push({ name: "asset-configuration", query: { tab: "custom-fields" } });
}

function openModal(fieldset?: CustomFieldSet) {
  editing.value = fieldset || null;
  form.value = fieldset ? {
    name: fieldset.name,
    description: fieldset.description || "",
    is_active: fieldset.is_active,
    items: fieldset.items.map((item, index) => ({ ...item, sort_order: index })),
  } : emptyForm();
  formErrors.value = {};
  dialogError.value = "";
  fieldSearch.value = "";
  showModal.value = true;
}

function cloneFieldset(fieldset: CustomFieldSet) {
  editing.value = null;
  const activeFieldIds = new Set(fields.value.filter((field) => field.is_active).map((field) => field.id));
  const copiedItems = fieldset.items
    .filter((item) => !fields.value.length || activeFieldIds.has(item.field))
    .map((item, index) => ({
      field: item.field,
      field_key: item.field_key,
      field_name: item.field_name,
      field_type: item.field_type,
      field_is_active: true,
      field_form_visible: item.field_form_visible,
      field_is_global: item.field_is_global,
      required: item.required,
      group: item.group || "",
      sort_order: index,
    }));
  form.value = {
    name: `${fieldset.name} (${t("customFieldSet.copySuffix")})`.slice(0, 120),
    description: fieldset.description || "",
    is_active: true,
    items: copiedItems,
  };
  formErrors.value = {};
  dialogError.value = "";
  fieldSearch.value = "";
  showModal.value = true;
}

function selected(fieldId: number) {
  return form.value.items.some((item) => item.field === fieldId);
}

function toggleField(field: CustomField, checked: boolean) {
  if (checked) {
    form.value.items.push({
      field: field.id,
      field_key: field.key,
      field_name: field.name,
      field_type: field.field_type,
      field_is_active: field.is_active,
      field_form_visible: field.form_visible,
      field_is_global: field.is_global,
      required: false,
      group: field.is_global ? (field.global_group || "") : "",
      sort_order: form.value.items.length,
    });
  } else {
    form.value.items = form.value.items.filter((item) => item.field !== field.id);
  }
  normalizeOrder();
}

function normalizeOrder() {
  form.value.items.forEach((item, index) => { item.sort_order = index; });
}

function move(index: number, offset: number) {
  const target = index + offset;
  if (target < 0 || target >= form.value.items.length) return;
  const [item] = form.value.items.splice(index, 1);
  form.value.items.splice(target, 0, item);
  normalizeOrder();
}

function dropAt(index: number) {
  if (draggedIndex.value == null || draggedIndex.value === index) return;
  const [item] = form.value.items.splice(draggedIndex.value, 1);
  form.value.items.splice(index, 0, item);
  draggedIndex.value = null;
  normalizeOrder();
}

function fieldName(item: CustomFieldSetItem) {
  return item.field_name || fields.value.find((field) => field.id === item.field)?.name || `#${item.field}`;
}

function removeField(index: number) {
  form.value.items.splice(index, 1);
  normalizeOrder();
}

async function save() {
  if (!canManage.value || saving.value || !(await validateFormAndScroll(formRef.value))) return;
  saving.value = true;
  formErrors.value = {};
  dialogError.value = "";
  try {
    const body = {
      name: form.value.name.trim(),
      description: form.value.description.trim(),
      is_active: form.value.is_active,
      items: form.value.items.map((item, index) => ({
        field: item.field,
        required: item.required,
        group: String(item.group ?? "").trim(),
        sort_order: index,
      })),
    };
    await c.request<CustomFieldSet>(editing.value ? `/custom-fieldsets/${editing.value.id}/` : "/custom-fieldsets/", {
      method: editing.value ? "PATCH" : "POST",
      headers: revisionHeaders(editing.value),
      body: JSON.stringify(body),
    });
    showModal.value = false;
    ElMessage.success(t("common.saveSuccess"));
    await loadFieldsets();
  } catch (saveError) {
    const normalized = normalizeApiError(saveError);
    formErrors.value = Object.fromEntries(Object.entries(normalized.fieldErrors).map(([key, messages]) => [key, messages.join("；")]));
    if (!Object.keys(formErrors.value).length) dialogError.value = normalized.message || t("customFieldSet.saveFailed");
  } finally {
    saving.value = false;
  }
}

async function toggleStatus(fieldset: CustomFieldSet) {
  if (!canManage.value) return;
  try {
    await c.request(`/custom-fieldsets/${fieldset.id}/`, { method: "PATCH", headers: revisionHeaders(fieldset), body: JSON.stringify({ is_active: !fieldset.is_active }) });
    ElMessage.success(t("common.operationSuccess"));
    await loadFieldsets();
  } catch (actionError) { error.value = normalizeApiError(actionError).message; }
}

async function remove(fieldset: CustomFieldSet) {
  if (!canManage.value || fieldset.models_count || fieldset.device_types_count) return;
  if (!(await c.confirmAction(t("customFieldSet.deleteConfirm", { name: fieldset.name })))) return;
  try {
    await c.request(`/custom-fieldsets/${fieldset.id}/`, { method: "DELETE" });
    ElMessage.success(t("common.operationSuccess"));
    await loadFieldsets();
  } catch (actionError) { error.value = normalizeApiError(actionError).message; }
}

onMounted(() => void loadAll());
</script>

<template>
  <PageContainer>
    <template #toolbar>
      <PageToolbar>
        <template #search>
          <SearchField
            :aria-label="t('customFieldSet.listSearchPlaceholder')"
            v-model="search"
            :loading="loading"
            :placeholder="t('customFieldSet.listSearchPlaceholder')"
            @search="handleFilterChange"
          />
        </template>
        <template #filters>
          <el-select
            v-model="active"
            clearable
            class="toolbar-filter--sm config-inline-select"
            :placeholder="t('common.status')"
            :aria-label="t('common.status')"
            @change="handleFilterChange"
          >
            <el-option :label="t('status.active')" value="true" />
            <el-option :label="t('status.inactive')" value="false" />
          </el-select>
        </template>
        <template v-if="canManage" #primary>
          <el-button type="primary" @click="openModal()">{{ t('customFieldSet.add') }}</el-button>
        </template>
      </PageToolbar>
    </template>
    <PageContent surface>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false">
        <template #default><el-button link type="danger" @click="loadAll">{{ t('common.retry') }}</el-button></template>
      </el-alert>
      <PagedTable v-else v-model:current-page="page" v-model:page-size="pageSize" :total="total" @update:current-page="loadFieldsets" @update:page-size="page = 1; loadFieldsets()">
        <el-table v-loading="loading" :data="rows" table-layout="fixed">
          <template #empty>
            <span v-if="loading">{{ t('common.loadingData') }}</span>
            <el-empty v-else :image-size="56" :description="search.trim() || active ? t('customFieldSet.noMatch') : t('customFieldSet.empty')">
              <el-button v-if="search.trim() || active" link type="primary" @click="resetFilters">{{ t('common.clearFilters') }}</el-button>
            </el-empty>
          </template>
          <el-table-column prop="name" :label="t('common.name')" min-width="130" show-overflow-tooltip />
          <el-table-column prop="description" :label="t('common.description')" min-width="130" show-overflow-tooltip>
            <template #default="{ row }">{{ row.description || t('common.notAvailable') }}</template>
          </el-table-column>
          <el-table-column :label="t('customFieldSet.fieldsCount')" width="84" align="center"><template #default="{ row }">{{ row.items.length }}</template></el-table-column>
          <el-table-column prop="models_count" :label="t('customFieldSet.modelsCount')" width="92" align="center" />
          <el-table-column prop="device_types_count" :label="t('customFieldSet.deviceTypesCount')" width="132" align="center" />
          <el-table-column prop="assets_count" :label="t('customFieldSet.assetsCount')" width="92" align="center" />
          <el-table-column :label="t('common.status')" width="94">
            <template #default="{ row }">
              <StatusTag :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" />
            </template>
          </el-table-column>
          <el-table-column v-if="canManage" :label="t('common.operation')" width="152" fixed="right">
            <template #default="{ row }">
              <div class="ep-table-actions">
                <el-button-group>
                  <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" @click="openModal(row)" />
                  <TableIconButton :icon="CopyDocument" :label="t('customFieldSet.clone')" @click="cloneFieldset(row)" />
                  <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" @click="toggleStatus(row)" />
                  <TableIconButton :icon="Delete" :label="row.models_count || row.device_types_count ? t('customFieldSet.deleteBlocked') : t('common.delete')" type="danger" :disabled="row.models_count > 0 || row.device_types_count > 0" @click="remove(row)" />
                </el-button-group>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </PagedTable>
    </PageContent>
  </PageContainer>

  <FormDialogShell
    v-model="showModal"
    :title="editing ? t('customFieldSet.edit') : t('customFieldSet.create')"
    :description="t('customFieldSet.help')"
    size="large"
    :saving="saving"
    :show-close="!saving"
    :close-disabled="saving"
    :close-on-click-modal="false"
    :close-on-press-escape="!saving"
    :confirm-close="dialogGuard.confirmClose"
  >
    <el-alert v-if="dialogError" :title="dialogError" type="error" show-icon :closable="false" class="config-dialog-error" />
    <el-form ref="formRef" :model="form" :rules="rules" class="horizontal-form" label-position="right" @submit.prevent="save">
      <section class="form-dialog__section">
        <div class="horizontal-form__rows">
          <el-form-item :label="t('common.name')" prop="name" required :error="formErrors.name"><el-input v-model="form.name" maxlength="120" /></el-form-item>
          <el-form-item :label="t('common.description')" :error="formErrors.description"><el-input v-model="form.description" type="textarea" :rows="2" /></el-form-item>
          <el-form-item :label="t('common.status')"><el-switch v-model="form.is_active" /></el-form-item>
        </div>
      </section>
      <section class="form-dialog__section">
        <div class="fieldset-section-header">
          <h3 class="form-dialog__section-title">{{ t('customFieldSet.members') }}</h3>
          <el-input
            v-if="availableFields.length > 4"
            v-model="fieldSearch"
            size="small"
            clearable
            class="fieldset-field-search"
            :prefix-icon="Search"
            :placeholder="t('assetReport.searchFieldsPlaceholder')"
          />
        </div>
        <div v-if="filteredAvailableFields.length" class="fieldset-library">
          <el-checkbox v-for="field in filteredAvailableFields" :key="field.id" :model-value="selected(field.id)" @change="toggleField(field, Boolean($event))">
            <span class="fieldset-library__label">
              <span>{{ field.name }}</span>
              <span class="fieldset-library__code">{{ field.key }}</span>
              <el-tag size="small" effect="plain" type="info">{{ fieldTypeLabel(field.field_type) }}</el-tag>
              <el-tag v-if="field.is_global" size="small" effect="light" type="primary">{{ t('customField.scopeGlobal') }}</el-tag>
            </span>
          </el-checkbox>
        </div>
        <div v-else class="fieldset-library__empty">
          <span>{{ fieldSearch.trim() ? t('assetReport.noMatchingFields') : !fields.length ? t('customFieldSet.noAvailableFields') : t('customFieldSet.allFieldsSelected') }}</span>
          <el-button v-if="!fields.length && !fieldSearch.trim()" link type="primary" @click="goToCustomFields">
            {{ t('customFieldSet.goCreateFields') }}
          </el-button>
        </div>
      </section>
      <section v-if="form.items.length" class="form-dialog__section">
        <h3 class="form-dialog__section-title">
          {{ t('customFieldSet.orderAndRules') }}
          <span class="fieldset-count-badge">{{ form.items.length }}</span>
        </h3>
        <div class="fieldset-items">
          <div v-for="(item, index) in form.items" :key="item.field" class="fieldset-item" @dragover.prevent @drop="dropAt(index)">
            <button type="button" class="fieldset-item__handle" :aria-label="t('customFieldSet.dragToReorder')" draggable="true" @dragstart="draggedIndex = index">
              <el-icon aria-hidden="true"><Rank /></el-icon>
            </button>
            <div class="fieldset-item__identity">
              <div class="fieldset-item__name-row">
                <strong>{{ fieldName(item) }}</strong>
                <el-tag v-if="item.field_type || itemFieldMeta(item)?.field_type" size="small" effect="plain" type="info">
                  {{ fieldTypeLabel(item.field_type || itemFieldMeta(item)?.field_type) }}
                </el-tag>
                <el-tooltip v-if="isItemGlobal(item)" :content="t('customFieldSet.globalOverrideHint')" placement="top">
                  <el-tag size="small" effect="light" type="primary">{{ t('customField.scopeGlobal') }}</el-tag>
                </el-tooltip>
              </div>
              <span>{{ itemFieldMeta(item)?.key || item.field_key }}</span>
            </div>
            <el-select
              v-model="item.group"
              filterable
              allow-create
              default-first-option
              clearable
              value-on-clear=""
              :reserve-keyword="false"
              :placeholder="t('customFieldSet.group')"
            >
              <el-option v-for="groupName in existingGroupSuggestions" :key="groupName" :label="groupName" :value="groupName" />
            </el-select>
            <el-tooltip :disabled="!isItemFormHidden(item)" :content="t('customField.hiddenCannotBeRequired')" placement="top">
              <el-checkbox v-model="item.required" :disabled="isItemFormHidden(item)">{{ t('customFieldSet.required') }}</el-checkbox>
            </el-tooltip>
            <div class="ep-table-actions">
              <TableIconButton :icon="ArrowUp" :label="t('customFieldSet.moveUp')" :disabled="index === 0" @click="move(index, -1)" />
              <TableIconButton :icon="ArrowDown" :label="t('customFieldSet.moveDown')" :disabled="index === form.items.length - 1" @click="move(index, 1)" />
              <TableIconButton :icon="Delete" :label="t('common.delete')" type="danger" @click="removeField(index)" />
            </div>
          </div>
        </div>
      </section>
    </el-form>
    <template #footer>
      <el-button :disabled="saving" @click="dialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="saving" @click="save">{{ editing ? t('common.save') : t('common.create') }}</el-button>
    </template>
  </FormDialogShell>
</template>

<style scoped>
.config-inline-select { width: 132px; }
.config-dialog-error { margin-bottom: 14px; }
.fieldset-section-header { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
.fieldset-section-header .form-dialog__section-title { margin-bottom: 0; }
.fieldset-field-search { width: 220px; }
.fieldset-count-badge { display: inline-flex; align-items: center; justify-content: center; margin-left: 6px; padding: 0 7px; border-radius: 999px; background: var(--el-fill-color-light); color: var(--el-text-color-secondary); font-size: var(--font-size-xs); font-weight: 500; line-height: 18px; }
.fieldset-library { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 18px; max-height: 220px; overflow-y: auto; padding: 10px 12px; border: 1px solid var(--el-border-color-lighter); border-radius: var(--radius-md); background: var(--el-fill-color-lighter); }
.fieldset-library__label { display: inline-flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.fieldset-library__empty { display: flex; align-items: center; justify-content: center; gap: 8px; margin: 0; padding: 12px; border-radius: var(--radius-md); background: var(--el-fill-color-lighter); color: var(--el-text-color-secondary); font-size: var(--font-size-xs); text-align: center; }
.fieldset-library__code, .fieldset-item__identity span { color: var(--el-text-color-secondary); font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: var(--font-size-xs); }
.fieldset-items { display: grid; gap: 8px; }
.fieldset-item { display: grid; grid-template-columns: 28px minmax(180px, 1.2fr) minmax(150px, .8fr) auto auto; align-items: center; gap: 12px; padding: 10px 12px; border: 1px solid var(--el-border-color-lighter); border-radius: var(--radius-md); background: var(--el-fill-color-blank); }
.fieldset-item__identity { min-width: 0; display: grid; gap: 2px; }
.fieldset-item__name-row { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; }
.fieldset-item__handle { display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px; padding: 0; border: 0; border-radius: var(--radius-sm); color: var(--el-text-color-secondary); background: transparent; cursor: grab; }
.fieldset-item__handle:focus-visible, .fieldset-item__handle:hover { color: var(--el-color-primary); background: var(--el-color-primary-light-9); outline: none; }
@media (max-width: 720px) { .fieldset-library { grid-template-columns: 1fr; } .fieldset-item { grid-template-columns: 1fr; } .fieldset-section-header { flex-direction: column; align-items: stretch; } .fieldset-field-search { width: 100%; } }
</style>
