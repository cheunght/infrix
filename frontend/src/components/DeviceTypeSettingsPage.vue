<script setup lang="ts">
import { revisionHeaders } from "../revision";
import { computed, onBeforeUnmount, onMounted, proxyRefs, ref } from "vue";
import { useI18n } from "vue-i18n";
import { CircleCheck, CircleClose, Delete, Edit } from "@element-plus/icons-vue";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { isAbortError, pageItems, pageTotal, type PageResult } from "../api";
import { normalizeApiError } from "../error-handling";
import type { PageContext } from "../page-context";
import type { CustomFieldSet, DictionaryItem } from "../types";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../form-validation";
import FormDialogShell from "./FormDialogShell.vue";
import PagedTable from "./PagedTable.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import SearchField from "./SearchField.vue";
import StatusTag from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";

const props = defineProps<{ context: PageContext }>();
const c = proxyRefs(props.context);
const { t } = useI18n();

const COLOR_PRESETS = [
  "#1677EF",
  "#2F855A",
  "#D97706",
  "#DC2626",
  "#7C3AED",
  "#0891B2",
  "#4F46E5",
  "#64748B",
];

type FormState = { name: string; color: string; default_fieldset: string; is_active: boolean };
const emptyForm = (): FormState => ({ name: "", color: "#1677EF", default_fieldset: "", is_active: true });
const rows = ref<DictionaryItem[]>([]);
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
const error = ref("");
const dialogError = ref("");
const saving = ref(false);
const actionId = ref<number | null>(null);
const showModal = ref(false);
const editing = ref<DictionaryItem | null>(null);
const selectedFieldsetLabel = ref("");
const form = ref<FormState>(emptyForm());
const formErrors = ref<Record<string, string>>({});
const formRef = ref<FormInstance>();
const canManage = computed(() => c.can("settings.manage"));
const selectedFieldsetOption = computed<SearchableSelectOption | null>(() => {
  if (!form.value.default_fieldset) return null;
  const label = selectedFieldsetLabel.value || (editing.value && String(editing.value.default_fieldset ?? "") === form.value.default_fieldset ? editing.value.default_fieldset_name : "");
  return label ? { value: form.value.default_fieldset, label } : null;
});

function handleFieldsetSelect(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  selectedFieldsetLabel.value = selected?.label || "";
}

function openDeviceTypeAssets(row: DictionaryItem) {
  if (!c.can("assets.view")) return;
  c.goToAssets({ device_type: String(row.id) });
}

function openFieldsetsTab() {
  if (!c.can("custom_fields.view")) return;
  c.openAssetConfiguration("fieldsets");
}
const rules = computed<FormRules>(() => ({
  name: [{ required: true, whitespace: true, message: t("overlay.enterName"), trigger: "blur" }],
  color: [{ pattern: /^#[0-9A-Fa-f]{6}$/, message: t("overlay.colorInvalid"), trigger: ["blur", "change"] }],
}));

const dialogGuard = useUnsavedDialogGuard({
  visible: showModal,
  saving,
  snapshot: () => JSON.stringify(form.value),
  resetOn: [() => editing.value?.id],
});

function handleFilterChange() {
  page.value = 1;
  void loadRows();
}

function resetFilters() {
  search.value = "";
  active.value = "";
  page.value = 1;
  void loadRows();
}

function mapFieldset(item: Record<string, unknown>): SearchableSelectOption {
  const fieldset = item as unknown as CustomFieldSet;
  return { value: String(fieldset.id), label: fieldset.name, secondary: fieldset.description || "", data: fieldset };
}

function handleColorPick(value: string | null) {
  if (value) form.value.color = value.toUpperCase();
}

async function loadRows() {
  const requestId = ++loadRequestId;
  loadController?.abort();
  const controller = new AbortController();
  loadController = controller;
  loading.value = true;
  error.value = "";
  const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value), is_active: active.value || "all" });
  if (search.value.trim()) params.set("search", search.value.trim());
  try {
    const payload = await c.request<PageResult<DictionaryItem>>(`/device-types/?${params}`, { signal: controller.signal });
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

function openModal(row?: DictionaryItem) {
  editing.value = row || null;
  selectedFieldsetLabel.value = row?.default_fieldset_name || "";
  form.value = row ? {
    name: row.name,
    color: row.color || "#1677EF",
    default_fieldset: row.default_fieldset == null ? "" : String(row.default_fieldset),
    is_active: row.is_active,
  } : emptyForm();
  formErrors.value = {};
  dialogError.value = "";
  showModal.value = true;
}

async function save() {
  if (!canManage.value || saving.value) return;
  if (!(await validateFormAndScroll(formRef.value))) return;
  saving.value = true;
  formErrors.value = {};
  dialogError.value = "";
  try {
    await c.request(editing.value ? `/device-types/${editing.value.id}/` : "/device-types/", {
      method: editing.value ? "PATCH" : "POST",
      headers: revisionHeaders(editing.value),
      body: JSON.stringify({
        name: form.value.name.trim(),
        color: form.value.color.trim().toUpperCase(),
        default_fieldset: form.value.default_fieldset ? Number(form.value.default_fieldset) : null,
        is_active: form.value.is_active,
      }),
    });
    showModal.value = false;
    ElMessage.success(t("common.saveSuccess"));
    await loadRows();
  } catch (saveError) {
    const normalized = normalizeApiError(saveError);
    formErrors.value = Object.fromEntries(Object.entries(normalized.fieldErrors).map(([key, messages]) => [key, messages.join("；")]));
    if (!Object.keys(formErrors.value).length) dialogError.value = normalized.message;
  } finally {
    saving.value = false;
  }
}

async function toggle(row: DictionaryItem) {
  if (!canManage.value || actionId.value) return;
  actionId.value = row.id;
  try {
    await c.request(`/device-types/${row.id}/`, { method: "PATCH", headers: revisionHeaders(row), body: JSON.stringify({ is_active: !row.is_active }) });
    ElMessage.success(t("common.operationSuccess"));
    await loadRows();
  } catch (actionError) { error.value = normalizeApiError(actionError).message; }
  finally { actionId.value = null; }
}

async function remove(row: DictionaryItem) {
  if (!canManage.value || actionId.value || (row.assets_count || 0) > 0) return;
  if (!(await c.confirmAction(t("settings.dictionaryDeleteConfirm", { item: t("settings.deviceType"), name: row.name })))) return;
  actionId.value = row.id;
  try {
    await c.request(`/device-types/${row.id}/`, { method: "DELETE" });
    ElMessage.success(t("common.operationSuccess"));
    await loadRows();
  } catch (actionError) { error.value = normalizeApiError(actionError).message; }
  finally { actionId.value = null; }
}

onMounted(() => { void loadRows(); });
</script>

<template>
  <PageContainer>
    <template #toolbar>
      <PageToolbar>
        <template #search>
          <SearchField
            :aria-label="t('settings.deviceTypeListSearchPlaceholder')"
            v-model="search"
            :loading="loading"
            :placeholder="t('settings.deviceTypeListSearchPlaceholder')"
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
          <el-button type="primary" :disabled="saving" @click="openModal()">{{ t('settings.addType') }}</el-button>
        </template>
      </PageToolbar>
    </template>
    <PageContent surface>
      <el-alert v-if="error" :title="error" type="error" show-icon :closable="false">
        <template #default><el-button link type="danger" @click="loadRows">{{ t('common.retry') }}</el-button></template>
      </el-alert>
      <PagedTable v-else v-model:current-page="page" v-model:page-size="pageSize" :total="total" @update:current-page="(value) => { page = value; loadRows(); }" @update:page-size="(value) => { pageSize = value; page = 1; loadRows(); }">
        <el-table v-loading="loading" :data="rows" table-layout="fixed">
          <template #empty>
            <span v-if="loading">{{ t('common.loadingData') }}</span>
            <el-empty v-else :image-size="56" :description="search.trim() || active ? t('settings.noMatchingDictionary', { item: t('settings.deviceType') }) : t('settings.noDictionary', { item: t('settings.deviceType') })">
              <el-button v-if="search.trim() || active" link type="primary" @click="resetFilters">{{ t('common.clearFilters') }}</el-button>
            </el-empty>
          </template>
          <el-table-column prop="name" :label="t('settings.deviceType')" min-width="155" show-overflow-tooltip>
            <template #default="{ row }">
              <span class="device-type-name-cell">
                <span class="color-chip" :style="{ background: row.color || '#1677EF' }" aria-hidden="true" />
                <strong>{{ row.name }}</strong>
              </span>
            </template>
          </el-table-column>
          <el-table-column :label="t('settings.color')" width="104">
            <template #default="{ row }">
              <code class="config-code-pill">{{ (row.color || '#1677EF').toUpperCase() }}</code>
            </template>
          </el-table-column>
          <el-table-column prop="default_fieldset_name" :label="t('settings.defaultFieldset')" min-width="145" show-overflow-tooltip>
            <template #default="{ row }">
              <el-button
                v-if="row.default_fieldset_name && c.can('custom_fields.view')"
                link
                type="primary"
                class="config-link-cell"
                @click="openFieldsetsTab"
              >
                {{ row.default_fieldset_name }}
              </el-button>
              <span v-else>{{ row.default_fieldset_name || t('settings.noDefaultFieldset') }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="assets_count" :label="t('settings.assetCount')" width="96" align="center">
            <template #default="{ row }">
              <el-button
                v-if="(row.assets_count || 0) > 0 && c.can('assets.view')"
                link
                type="primary"
                class="config-count-link"
                @click="openDeviceTypeAssets(row)"
              >
                {{ row.assets_count }}
              </el-button>
              <span v-else class="config-count-muted">{{ row.assets_count || 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column prop="custom_fields_count" :label="t('customField.fieldsCount')" width="96" align="center" />
          <el-table-column :label="t('common.status')" width="94">
            <template #default="{ row }">
              <StatusTag :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" />
            </template>
          </el-table-column>
          <el-table-column v-if="canManage" :label="t('common.operation')" width="120" fixed="right">
            <template #default="{ row }">
              <div class="ep-table-actions">
                <el-button-group>
                  <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" :disabled="actionId === row.id" @click="openModal(row)" />
                  <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" :disabled="actionId === row.id" @click="toggle(row)" />
                  <TableIconButton
                    :icon="Delete"
                    :label="(row.assets_count || 0) > 0 ? t('customFieldSet.deleteBlocked') : t('common.delete')"
                    type="danger"
                    :disabled="actionId === row.id || (row.assets_count || 0) > 0"
                    @click="remove(row)"
                  />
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
    :title="editing ? t('common.edit') : t('settings.addType')"
    :saving="saving"
    :show-close="!saving"
    :close-disabled="saving"
    :close-on-click-modal="false"
    :close-on-press-escape="!saving"
    :confirm-close="dialogGuard.confirmClose"
  >
    <el-alert v-if="dialogError" :title="dialogError" type="error" show-icon :closable="false" class="config-dialog-error" />
    <el-form ref="formRef" :model="form" :rules="rules" class="horizontal-form" label-position="right" @submit.prevent="save">
      <el-form-item :label="t('settings.deviceType')" prop="name" required :error="formErrors.name">
        <el-input v-model="form.name" maxlength="120" />
      </el-form-item>
      <el-form-item :label="t('settings.color')" prop="color" :error="formErrors.color">
        <div class="device-type-color-input">
          <el-color-picker :model-value="form.color" :predefine="COLOR_PRESETS" @update:model-value="handleColorPick" />
          <el-input v-model="form.color" maxlength="7" />
        </div>
      </el-form-item>
      <el-form-item :label="t('settings.defaultFieldset')" prop="default_fieldset" :error="formErrors.default_fieldset">
        <SearchableSelect
          v-model="form.default_fieldset"
          :request="c.request"
          endpoint="/custom-fieldsets/"
          :map-option="mapFieldset"
          :base-query="{ is_active: true }"
          :selected-option="selectedFieldsetOption"
          clearable
          @select="handleFieldsetSelect"
        />
      </el-form-item>
      <el-form-item :label="t('common.status')"><el-switch v-model="form.is_active" /></el-form-item>
    </el-form>
    <template #footer>
      <el-button :disabled="saving" @click="dialogGuard.requestClose()">{{ t('common.cancel') }}</el-button>
      <el-button type="primary" :loading="saving" @click="save">{{ editing ? t('common.save') : t('common.create') }}</el-button>
    </template>
  </FormDialogShell>
</template>

<style scoped>
.config-inline-select {
  width: 132px;
}

.config-dialog-error {
  margin-bottom: 14px;
}

.device-type-name-cell {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.device-type-name-cell strong {
  font-weight: 500;
  color: var(--el-text-color-primary);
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

.device-type-color-input {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
}

.config-link-cell {
  max-width: 100%;
  justify-content: flex-start;
  height: auto;
  padding: 0;
  font-weight: 500;
}

.config-link-cell :deep(span) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.config-count-link {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

.config-count-muted {
  font-variant-numeric: tabular-nums;
  color: var(--el-text-color-secondary);
}
</style>
