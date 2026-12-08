<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ArrowDown, ArrowUp, Close, Download, FolderAdd, Search } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import { normalizeApiError } from "../error-handling";
import type { RequestFn } from "../page-context";
import type {
  AssetExportColumn,
  AssetExportColumnGroup,
  AssetExportColumnsResponse,
  AssetExportFormat,
  AssetExportOptions,
  AssetReportTemplate,
} from "../types";
import FormDialogShell from "./FormDialogShell.vue";

type ReportScope = "filtered" | "selected";

interface BuiltinPreset {
  key: string;
  labelKey: string;
  filenameKey: string;
  columns: string[] | "ALL";
}

const MAX_SAVED_TEMPLATES = 20;

const BUILTIN_PRESETS: readonly BuiltinPreset[] = [
  {
    key: "full",
    labelKey: "assetReport.presetFull",
    filenameKey: "assetReport.presetFullFilename",
    columns: "ALL",
  },
  {
    key: "finance",
    labelKey: "assetReport.presetFinance",
    filenameKey: "assetReport.presetFinanceFilename",
    columns: [
      "asset_no",
      "name",
      "device_type",
      "owning_department",
      "status",
      "purchase_date",
      "supplier",
      "purchase_order_no",
      "purchase_amount",
      "depreciation_method",
      "depreciation_start_date",
      "depreciation_years",
      "original_value",
      "monthly_depreciation",
      "accumulated_depreciation",
      "net_book_value",
      "depreciation_status",
    ],
  },
  {
    key: "warranty",
    labelKey: "assetReport.presetWarranty",
    filenameKey: "assetReport.presetWarrantyFilename",
    columns: [
      "asset_no",
      "name",
      "manufacturer",
      "model_name",
      "serial_number",
      "status",
      "owning_department",
      "maintenance_provider",
      "maintenance_contract_no",
      "maintenance_start_date",
      "maintenance_expiry_date",
      "maintenance_notes",
    ],
  },
  {
    key: "datacenter",
    labelKey: "assetReport.presetDatacenter",
    filenameKey: "assetReport.presetDatacenterFilename",
    columns: [
      "asset_no",
      "name",
      "device_type",
      "manufacturer",
      "model_name",
      "serial_number",
      "status",
      "data_center",
      "server_room",
      "rack_code",
      "start_u",
      "end_u",
      "business_ip",
      "management_ip",
      "oob_ip",
    ],
  },
  {
    key: "assignment",
    labelKey: "assetReport.presetAssignment",
    filenameKey: "assetReport.presetAssignmentFilename",
    columns: [
      "asset_no",
      "name",
      "device_type",
      "model_name",
      "serial_number",
      "status",
      "owning_department",
      "assigned_person_name",
      "assigned_person_employee_no",
      "assigned_person_department",
      "assigned_person_contact",
      "tags",
    ],
  },
];

const LEDGER_COLUMN_MAP: Record<string, string[]> = {
  name: ["asset_no", "name"],
  asset_no: ["asset_no"],
  device_type: ["device_type"],
  manufacturer: ["manufacturer"],
  status: ["status"],
  data_center: ["data_center"],
  server_room: ["server_room"],
  rack_code: ["rack_code"],
  u_range: ["start_u", "end_u"],
  manufacturer_model: ["model_name", "model_text"],
  maintenance_expiry_date: ["maintenance_expiry_date"],
  purpose: ["purpose"],
  serial_number: ["serial_number"],
  assigned_person: ["assigned_person_name"],
  business_ip: ["business_ip"],
  management_ip: ["management_ip"],
  oob_ip: ["oob_ip"],
  purchase_date: ["purchase_date"],
  supplier: ["supplier"],
  purchase_order_no: ["purchase_order_no"],
  depreciation_net_book_value: ["net_book_value"],
  depreciation_accumulated_depreciation: ["accumulated_depreciation"],
  depreciation_status: ["depreciation_status"],
  maintenance_provider: ["maintenance_provider"],
  notes: ["notes"],
};

const props = defineProps<{
  modelValue: boolean;
  accountId?: number;
  request: RequestFn;
  exporting: boolean;
  totalFilteredCount: number;
  selectedAssetIds: number[];
  visibleLedgerColumns: string[];
  initialScope?: ReportScope;
  runExport: (options?: AssetExportOptions) => void | Promise<boolean>;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
}>();

const { t, locale } = useI18n();
const storageKey = props.accountId ? `infrix.asset-custom-report-templates.v2.${props.accountId}` : null;

const loadingColumns = ref(false);
const loadError = ref("");
const groups = ref<AssetExportColumnGroup[]>([]);
const allColumns = ref<AssetExportColumn[]>([]);
const loadedLocale = ref("");

const fieldKeyword = ref("");
const selectedColumns = ref<string[]>([]);
const format = ref<AssetExportFormat>("xlsx");
const scope = ref<ReportScope>("filtered");
const reportFilename = ref("");
const activePresetKey = ref<string>("full");
const templateName = ref("");
const showSaveTemplateInput = ref(false);
const savedTemplates = ref<AssetReportTemplate[]>(loadSavedTemplates());
const recentlyDeletedTemplate = ref<AssetReportTemplate | null>(null);

function loadSavedTemplates(): AssetReportTemplate[] {
  if (!storageKey || typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter(
        (item): item is AssetReportTemplate =>
          item &&
          typeof item.id === "string" &&
          typeof item.name === "string" &&
          Array.isArray(item.columns) &&
          (item.format === "xlsx" || item.format === "csv"),
      )
      .slice(0, MAX_SAVED_TEMPLATES);
  } catch {
    return [];
  }
}

function persistSavedTemplates(templates: AssetReportTemplate[]) {
  savedTemplates.value = templates;
  if (!storageKey || typeof window === "undefined") return;
  try {
    window.localStorage.setItem(storageKey, JSON.stringify(templates));
  } catch {
    // Ignore storage quota errors.
  }
}

const columnMap = computed(() => {
  const map = new Map<string, AssetExportColumn>();
  for (const col of allColumns.value) {
    map.set(col.key, col);
  }
  return map;
});

const selectedColumnSet = computed(() => new Set(selectedColumns.value));

const groupedColumns = computed(() => {
  const kw = fieldKeyword.value.trim().toLowerCase();
  return groups.value
    .map((group) => {
      const cols = allColumns.value.filter(
        (col) =>
          col.group === group.key &&
          (!kw || col.label.toLowerCase().includes(kw) || col.key.toLowerCase().includes(kw)),
      );
      const selectedCount = cols.filter((col) => selectedColumnSet.value.has(col.key)).length;
      return {
        ...group,
        columns: cols,
        selectedCount,
        allSelected: cols.length > 0 && selectedCount === cols.length,
      };
    })
    .filter((group) => group.columns.length > 0);
});

const selectedColumnItems = computed(() =>
  selectedColumns.value
    .map((key) => columnMap.value.get(key))
    .filter((item): item is AssetExportColumn => Boolean(item)),
);

const canUseSelectedScope = computed(() => props.selectedAssetIds.length > 0 && props.selectedAssetIds.length <= 500);

const canSubmit = computed(
  () => !props.exporting && !loadingColumns.value && !loadError.value &&
    selectedColumns.value.length > 0 && (scope.value === "filtered" || canUseSelectedScope.value),
);

async function fetchColumns(force = false) {
  const targetLocale = String(locale.value || "zh-CN");
  if (!force && allColumns.value.length && loadedLocale.value === targetLocale) return;
  loadingColumns.value = true;
  loadError.value = "";
  try {
    const data = await props.request<AssetExportColumnsResponse>(
      `/reports/assets/columns/?locale=${encodeURIComponent(targetLocale)}`,
    );
    groups.value = data.groups || [];
    allColumns.value = data.columns || [];
    loadedLocale.value = targetLocale;
    if (!selectedColumns.value.length) {
      applyPreset(BUILTIN_PRESETS[0]);
    } else {
      const valid = new Set(allColumns.value.map((col) => col.key));
      selectedColumns.value = selectedColumns.value.filter((key) => valid.has(key));
    }
  } catch (error) {
    loadError.value = normalizeApiError(error).message || t("assetReport.loadColumnsFailed");
  } finally {
    loadingColumns.value = false;
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return;
    fieldKeyword.value = "";
    showSaveTemplateInput.value = false;
    scope.value = props.initialScope ?? "filtered";
    void fetchColumns();
  },
  { immediate: true },
);

watch(
  () => locale.value,
  () => {
    if (props.modelValue) void fetchColumns(true);
  },
);

function applyPreset(preset: BuiltinPreset) {
  const validKeys = new Set(allColumns.value.map((col) => col.key));
  if (preset.columns === "ALL") {
    selectedColumns.value = allColumns.value.map((col) => col.key);
    reportFilename.value = "";
  } else {
    selectedColumns.value = preset.columns.filter((key) => validKeys.has(key));
    reportFilename.value = t(preset.filenameKey);
  }
  activePresetKey.value = preset.key;
}

function matchCurrentLedgerColumns() {
  const validKeys = new Set(allColumns.value.map((col) => col.key));
  const next: string[] = [];
  const seen = new Set<string>();
  for (const colKey of props.visibleLedgerColumns) {
    const mapped = colKey.startsWith("custom:") ? [colKey] : (LEDGER_COLUMN_MAP[colKey] || [colKey]);
    for (const target of mapped) {
      if (validKeys.has(target) && !seen.has(target)) {
        seen.add(target);
        next.push(target);
      }
    }
  }
  if (!next.length && validKeys.has("asset_no")) next.push("asset_no");
  selectedColumns.value = next;
  activePresetKey.value = "ledger";
}

function applySavedTemplate(template: AssetReportTemplate) {
  const validKeys = new Set(allColumns.value.map((col) => col.key));
  selectedColumns.value = template.columns.filter((key) => validKeys.has(key));
  format.value = template.format;
  reportFilename.value = template.filename || template.name;
  activePresetKey.value = `saved:${template.id}`;
}

function openSaveTemplate() {
  templateName.value = reportFilename.value.trim() || "";
  showSaveTemplateInput.value = true;
}

function saveCurrentTemplate() {
  const name = templateName.value.trim();
  if (!name || !selectedColumns.value.length) return;
  const existingIndex = savedTemplates.value.findIndex((item) => item.name === name);
  const nextTemplate: AssetReportTemplate = {
    id: existingIndex >= 0 ? savedTemplates.value[existingIndex].id : `tpl_${Date.now()}`,
    name,
    columns: [...selectedColumns.value],
    format: format.value,
    filename: reportFilename.value.trim() || name,
  };
  const updated = [...savedTemplates.value];
  if (existingIndex >= 0) {
    updated.splice(existingIndex, 1, nextTemplate);
  } else {
    updated.unshift(nextTemplate);
  }
  persistSavedTemplates(updated.slice(0, MAX_SAVED_TEMPLATES));
  activePresetKey.value = `saved:${nextTemplate.id}`;
  showSaveTemplateInput.value = false;
  ElMessage.success(t("assetReport.templateSaved", { name }));
}

function deleteSavedTemplate(id: string) {
  const target = savedTemplates.value.find((item) => item.id === id) || null;
  const updated = savedTemplates.value.filter((item) => item.id !== id);
  persistSavedTemplates(updated);
  if (activePresetKey.value === `saved:${id}`) activePresetKey.value = "";
  recentlyDeletedTemplate.value = target;
}

function undoDeleteTemplate() {
  if (!recentlyDeletedTemplate.value) return;
  const restored = recentlyDeletedTemplate.value;
  const updated = [restored, ...savedTemplates.value.filter((item) => item.id !== restored.id)].slice(0, MAX_SAVED_TEMPLATES);
  persistSavedTemplates(updated);
  recentlyDeletedTemplate.value = null;
  ElMessage.success(t("assetReport.templateRestored", { name: restored.name }));
}

function toggleColumn(key: string, checked: boolean) {
  activePresetKey.value = "";
  if (checked) {
    if (!selectedColumnSet.value.has(key)) {
      selectedColumns.value = [...selectedColumns.value, key];
    }
  } else {
    selectedColumns.value = selectedColumns.value.filter((item) => item !== key);
  }
}

function toggleGroup(groupCols: AssetExportColumn[], selectAll: boolean) {
  activePresetKey.value = "";
  const groupKeys = new Set(groupCols.map((col) => col.key));
  if (selectAll) {
    const next = [...selectedColumns.value];
    for (const col of groupCols) {
      if (!selectedColumnSet.value.has(col.key)) next.push(col.key);
    }
    selectedColumns.value = next;
  } else {
    selectedColumns.value = selectedColumns.value.filter((key) => !groupKeys.has(key));
  }
}

function moveColumn(index: number, delta: -1 | 1) {
  const target = index + delta;
  if (target < 0 || target >= selectedColumns.value.length) return;
  const next = [...selectedColumns.value];
  const [moved] = next.splice(index, 1);
  next.splice(target, 0, moved);
  selectedColumns.value = next;
  activePresetKey.value = "";
}

function removeColumn(key: string) {
  selectedColumns.value = selectedColumns.value.filter((item) => item !== key);
  activePresetKey.value = "";
}

function clearSelectedColumns() {
  selectedColumns.value = [];
  activePresetKey.value = "";
}

async function handleExport() {
  if (!canSubmit.value) return;
  const isAllInDefaultOrder =
    selectedColumns.value.length === allColumns.value.length &&
    selectedColumns.value.every((key, idx) => allColumns.value[idx]?.key === key);

  const options: AssetExportOptions = {
    format: format.value,
    columns: isAllInDefaultOrder ? undefined : [...selectedColumns.value],
    ids: scope.value === "selected" ? [...props.selectedAssetIds] : undefined,
    filename: reportFilename.value.trim() || undefined,
  };
  const ok = await props.runExport(options);
  if (ok !== false) {
    emit("update:modelValue", false);
  }
}
</script>

<template>
  <FormDialogShell
    :model-value="modelValue"
    :title="t('assetReport.title')"
    :description="t('assetReport.description')"
    :error="loadError"
    size="large"
    :saving="exporting"
    :show-close="!exporting"
    :close-on-click-modal="false"
    :close-on-press-escape="!exporting"
    :close-disabled="exporting"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-loading="loadingColumns" class="report-builder">
      <section class="report-presets">
        <div class="report-presets__row">
          <span class="report-presets__label">{{ t('assetReport.builtinPresets') }}</span>
          <div class="report-presets__chips">
            <el-button
              v-for="preset in BUILTIN_PRESETS"
              :key="preset.key"
              size="small"
              :type="activePresetKey === preset.key ? 'primary' : 'default'"
              :plain="activePresetKey !== preset.key"
              :disabled="exporting || loadingColumns"
              @click="applyPreset(preset)"
            >
              {{ t(preset.labelKey) }}
            </el-button>
            <el-button
              size="small"
              :type="activePresetKey === 'ledger' ? 'primary' : 'default'"
              :plain="activePresetKey !== 'ledger'"
              :disabled="exporting || loadingColumns"
              @click="matchCurrentLedgerColumns"
            >
              {{ t('assetReport.matchTableColumns') }}
            </el-button>
          </div>
        </div>

        <div v-if="savedTemplates.length || showSaveTemplateInput || recentlyDeletedTemplate" class="report-presets__row">
          <span class="report-presets__label">{{ t('assetReport.savedTemplates') }}</span>
          <div class="report-presets__chips">
            <el-tag
              v-for="tpl in savedTemplates"
              :key="tpl.id"
              class="report-saved-tag"
              :type="activePresetKey === `saved:${tpl.id}` ? 'primary' : 'info'"
              :effect="activePresetKey === `saved:${tpl.id}` ? 'dark' : 'plain'"
              closable
              @click="applySavedTemplate(tpl)"
              @close="deleteSavedTemplate(tpl.id)"
            >
              {{ tpl.name }} ({{ tpl.columns.length }})
            </el-tag>
            <span v-if="recentlyDeletedTemplate" class="report-undo-inline">
              <span>{{ t('assetReport.templateDeletedHint', { name: recentlyDeletedTemplate.name }) }}</span>
              <el-button link type="primary" size="small" @click="undoDeleteTemplate">{{ t('assetReport.undoDelete') }}</el-button>
            </span>
          </div>
        </div>
      </section>

      <div class="report-builder__grid">
        <section class="report-pane report-pane--fields">
          <div class="report-pane__header">
            <strong>{{ t('assetReport.availableFields') }}</strong>
            <el-input
              v-model="fieldKeyword"
              size="small"
              clearable
              :prefix-icon="Search"
              :placeholder="t('assetReport.searchFieldsPlaceholder')"
              class="report-field-search"
            />
          </div>
          <div class="report-groups-scroll">
            <div v-for="group in groupedColumns" :key="group.key" class="report-group">
              <div class="report-group__header">
                <span class="report-group__title">
                  {{ group.label }}
                  <small>({{ group.selectedCount }}/{{ group.columns.length }})</small>
                </span>
                <el-button
                  link
                  type="primary"
                  size="small"
                  :disabled="exporting"
                  @click="toggleGroup(group.columns, !group.allSelected)"
                >
                  {{ group.allSelected ? t('assetReport.unselectGroup') : t('assetReport.selectGroup') }}
                </el-button>
              </div>
              <div class="report-group__grid">
                <el-checkbox
                  v-for="col in group.columns"
                  :key="col.key"
                  :model-value="selectedColumnSet.has(col.key)"
                  :disabled="exporting"
                  @update:model-value="toggleColumn(col.key, Boolean($event))"
                >
                  <span class="report-field-label" :title="col.label">{{ col.label }}</span>
                </el-checkbox>
              </div>
            </div>
            <el-empty v-if="!loadingColumns && !groupedColumns.length" :image-size="44" :description="t('assetReport.noMatchingFields')" />
          </div>
        </section>

        <section class="report-pane report-pane--config">
          <el-form label-position="top" class="report-config-form" @submit.prevent="handleExport">
            <el-form-item :label="t('assetReport.scopeLabel')">
              <el-radio-group v-model="scope" :disabled="exporting" class="report-scope-group">
                <el-radio value="filtered">
                  {{ t('assetReport.scopeFiltered', { count: totalFilteredCount }) }}
                </el-radio>
                <el-radio v-if="scope === 'selected' || selectedAssetIds.length" value="selected" :disabled="!canUseSelectedScope">
                  {{ t('assetReport.scopeSelected', { count: selectedAssetIds.length }) }}
                </el-radio>
              </el-radio-group>
            </el-form-item>

            <div class="report-config-row">
              <el-form-item :label="t('assetReport.formatLabel')">
                <el-radio-group v-model="format" size="small" :disabled="exporting">
                  <el-radio-button value="xlsx">Excel (.xlsx)</el-radio-button>
                  <el-radio-button value="csv">CSV (.csv)</el-radio-button>
                </el-radio-group>
              </el-form-item>
              <el-form-item :label="t('assetReport.filenameLabel')" class="report-filename-item">
                <el-input
                  v-model="reportFilename"
                  size="small"
                  maxlength="80"
                  clearable
                  :disabled="exporting"
                  :placeholder="t('assetReport.filenamePlaceholder')"
                />
              </el-form-item>
            </div>
          </el-form>

          <div class="report-selected">
            <div class="report-selected__header">
              <strong>{{ t('assetReport.selectedColumns', { count: selectedColumnItems.length }) }}</strong>
              <el-button
                v-if="selectedColumnItems.length"
                link
                type="danger"
                size="small"
                :disabled="exporting"
                @click="clearSelectedColumns"
              >
                {{ t('assetReport.clearSelected') }}
              </el-button>
            </div>
            <div v-if="selectedColumnItems.length" class="report-selected__list">
              <div v-for="(col, index) in selectedColumnItems" :key="col.key" class="report-selected__item">
                <span class="report-selected__index">{{ index + 1 }}</span>
                <span class="report-selected__name" :title="col.label">{{ col.label }}</span>
                <span class="report-selected__actions">
                  <el-button
                    text
                    size="small"
                    :icon="ArrowUp"
                    :disabled="exporting || index === 0"
                    :aria-label="t('assetReport.moveUp')"
                    @click="moveColumn(index, -1)"
                  />
                  <el-button
                    text
                    size="small"
                    :icon="ArrowDown"
                    :disabled="exporting || index === selectedColumnItems.length - 1"
                    :aria-label="t('assetReport.moveDown')"
                    @click="moveColumn(index, 1)"
                  />
                  <el-button
                    text
                    size="small"
                    :icon="Close"
                    :disabled="exporting"
                    :aria-label="t('common.delete')"
                    @click="removeColumn(col.key)"
                  />
                </span>
              </div>
            </div>
            <el-empty v-else :image-size="40" :description="t('assetReport.selectAtLeastOne')" />
          </div>
        </section>
      </div>
    </div>

    <template #footer>
      <div class="report-footer">
        <div class="report-footer__save">
          <template v-if="showSaveTemplateInput">
            <el-input
              v-model="templateName"
              size="small"
              maxlength="40"
              :placeholder="t('assetReport.templateNamePlaceholder')"
              class="report-template-input"
              @keyup.enter="saveCurrentTemplate"
            />
            <el-button size="small" type="primary" plain :disabled="!templateName.trim() || !selectedColumns.length" @click="saveCurrentTemplate">
              {{ t('common.save') }}
            </el-button>
            <el-button size="small" text @click="showSaveTemplateInput = false">{{ t('common.cancel') }}</el-button>
          </template>
          <el-button
            v-else
            size="small"
            plain
            :icon="FolderAdd"
            :disabled="exporting || !selectedColumns.length"
            @click="openSaveTemplate"
          >
            {{ t('assetReport.saveAsTemplate') }}
          </el-button>
        </div>
        <div class="report-footer__actions">
          <el-button :disabled="exporting" @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
          <el-button
            type="primary"
            :icon="Download"
            :loading="exporting"
            :disabled="!canSubmit"
            @click="handleExport"
          >
            {{ format === 'csv' ? t('assetReport.exportCsv') : t('assetReport.exportExcel') }}
          </el-button>
        </div>
      </div>
    </template>
  </FormDialogShell>
</template>

<style scoped>
.report-builder {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.report-presets {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-md);
  background: var(--el-fill-color-light);
}

.report-presets__row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.report-presets__label {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-secondary);
  min-width: 68px;
}

.report-presets__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.report-saved-tag {
  cursor: pointer;
}

.report-undo-inline {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.report-builder__grid {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(270px, 1fr);
  gap: 16px;
  align-items: stretch;
}

.report-pane {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--radius-md);
  background: var(--el-bg-color);
  min-width: 0;
}

.report-pane__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.report-pane__header strong {
  font-size: var(--font-size-base);
  color: var(--el-text-color-primary);
  white-space: nowrap;
}

.report-field-search {
  max-width: 210px;
}

.report-groups-scroll {
  max-height: 370px;
  overflow-y: auto;
  padding-right: 4px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.report-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--el-border-color-extra-light);
}

.report-group:last-child {
  border-bottom: none;
  padding-bottom: 0;
}

.report-group__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.report-group__title {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.report-group__title small {
  font-weight: 400;
  color: var(--el-text-color-secondary);
}

.report-group__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px 10px;
}

.report-group__grid :deep(.el-checkbox) {
  height: auto;
  margin-right: 0;
  min-width: 0;
}

.report-group__grid :deep(.el-checkbox__label) {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--font-size-xs);
}

.report-field-label {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.report-config-form :deep(.el-form-item) {
  margin-bottom: 10px;
}

.report-scope-group {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
}

.report-scope-group :deep(.el-radio) {
  height: auto;
  margin-right: 0;
}

.report-config-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 10px;
  align-items: end;
}

.report-selected {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
  min-height: 0;
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.report-selected__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.report-selected__header strong {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.report-selected__list {
  max-height: 215px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-right: 2px;
}

.report-selected__item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: var(--radius-sm);
  background: var(--el-fill-color-light);
  font-size: var(--font-size-xs);
}

.report-selected__index {
  width: 20px;
  text-align: center;
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}

.report-selected__name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--el-text-color-primary);
}

.report-selected__actions {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
}

.report-selected__actions :deep(.el-button) {
  padding: 2px 4px;
  margin-left: 0;
}

.report-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  flex-wrap: wrap;
}

.report-footer__save {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.report-template-input {
  width: 180px;
}

.report-footer__actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

@media (max-width: 840px) {
  .report-builder__grid {
    grid-template-columns: 1fr;
  }

  .report-config-row {
    grid-template-columns: 1fr;
  }
}
</style>
