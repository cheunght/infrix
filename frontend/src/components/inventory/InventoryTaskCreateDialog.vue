<script setup lang="ts">
import { computed, ref } from "vue";
import type { FormInstance, FormRules } from "element-plus";
import { useI18n } from "vue-i18n";
import FieldHelp from "../FieldHelp.vue";
import FormDialogShell from "../FormDialogShell.vue";
import SearchableSelect, { type SearchableSelectOption } from "../SearchableSelect.vue";
import type { useInventory } from "../../composables/useInventory";
import type { InventoryContext } from "../../page-context";
import { systemDatePickerFormat } from "../../system-settings";
import { useUnsavedDialogGuard } from "../../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../../form-validation";
import type { DataCenter, InventoryInspector, ServerRoom } from "../../types";

type InventoryState = ReturnType<typeof useInventory>;

const props = defineProps<{
  context: InventoryContext;
  inventory: InventoryState;
}>();

const { t } = useI18n();
const taskFormRef = ref<FormInstance>();

const {
  auxLoading,
  taskAuxError,
  taskCreating,
  taskDialogError,
  taskFormErrors,
  activeTask,
  inspectors,
  showTaskDialog,
  scopePreview,
  scopePreviewLoading,
  scopePreviewError,
  taskForm,
  activeDataCenters,
  activeRooms,
  scopePreviewLabel,
  changeTaskDataCenter,
  changeTaskServerRoom,
  saveTask,
  retryScopePreview,
  closeTaskDialog,
  retryTaskAuxData,
} = props.inventory;

const taskRules = computed<FormRules>(() => ({
  name: [{ required: true, message: t("validation.required", { field: t("inventory.taskName") }), trigger: "blur" }],
  data_center: [{ required: true, message: t("validation.selectRequired", { field: t("inventory.scope") }), trigger: "change" }],
  start_at: [{ required: true, message: t("validation.selectRequired", { field: t("inventory.startTime") }), trigger: "change" }],
  end_at: [
    { required: true, message: t("validation.selectRequired", { field: t("inventory.endTime") }), trigger: "change" },
    {
      validator: (_rule, value, callback) => {
        if (value && taskForm.value.start_at && String(value) <= String(taskForm.value.start_at)) {
          callback(new Error(t("inventory.endTimeAfterStart")));
          return;
        }
        callback();
      },
      trigger: "change",
    },
  ],
}));
const taskRoomHelp = computed(() => t("inventory.wholeDataCenterHelp"));

function mapDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const center = item as unknown as DataCenter;
  return { value: String(center.id), label: center.name, secondary: center.address || "", data: center };
}

function mapRoom(item: Record<string, unknown>): SearchableSelectOption {
  const room = item as unknown as ServerRoom;
  return { value: String(room.id), label: room.name, secondary: room.data_center_name || "", data: room };
}

function mapInspector(item: Record<string, unknown>): SearchableSelectOption {
  const inspector = item as unknown as InventoryInspector;
  return { value: String(inspector.id), label: inspector.display_name || inspector.username, secondary: inspector.username, data: inspector };
}

function selectedOption<T extends Record<string, unknown>>(
  rows: T[],
  value: string,
  mapper: (item: Record<string, unknown>) => SearchableSelectOption,
): SearchableSelectOption | null {
  const row = rows.find((item) => String(item.id) === value);
  return row ? mapper(row) : null;
}

const selectedTaskDataCenterOption = computed(() => selectedOption(
  activeDataCenters.value as unknown as Record<string, unknown>[],
  taskForm.value.data_center,
  mapDataCenter,
));

const selectedTaskRoomOption = computed(() => selectedOption(
  activeRooms.value as unknown as Record<string, unknown>[],
  taskForm.value.server_room,
  mapRoom,
));

const selectedInspectorOption = computed(() => selectedOption(
  inspectors.value as unknown as Record<string, unknown>[],
  taskForm.value.inspector,
  mapInspector,
) || (
  activeTask.value && String(activeTask.value.inspector) === taskForm.value.inspector
    ? mapInspector({
      id: activeTask.value.inspector,
      username: activeTask.value.inspector_name,
      display_name: activeTask.value.inspector_name,
    })
    : null
));

const scopePreviewWarnings = computed(() => {
  const preview = scopePreview.value;
  if (!preview) return [];
  const warnings: string[] = [];
  if (preview.unracked > 0) {
    warnings.push(t("inventory.unmountedWarning", { count: preview.unracked }));
  }
  if (preview.retired > 0) {
    warnings.push(t("inventory.retiredWarning", { count: preview.retired }));
  }
  if (preview.unassigned > 0) {
    warnings.push(t("inventory.unassignedWarning", { count: preview.unassigned }));
  }
  if (preview.inactive_location > 0) {
    warnings.push(t("inventory.inactiveLocationWarning", { count: preview.inactive_location }));
  }
  if (preview.total > preview.max_assets) {
    warnings.push(t("inventory.scopeLimitExceeded", {
      count: preview.total,
      limit: preview.max_assets,
    }));
  }
  return Array.from(new Set(warnings));
});

async function submitTask() {
  if (!(await validateFormAndScroll(taskFormRef.value))) return;
  await saveTask();
}

const taskDialogGuard = useUnsavedDialogGuard({
  visible: showTaskDialog,
  saving: taskCreating,
  loading: auxLoading,
  snapshot: () => JSON.stringify(taskForm.value),
});
</script>

<template>
  <FormDialogShell
    v-model="showTaskDialog"
    :title="t('inventory.addTask')"
    size="large"
    :loading="auxLoading || scopePreviewLoading"
    :saving="taskCreating"
    :error="taskDialogError"
    :show-close="!taskCreating"
    :close-on-click-modal="false"
    :close-on-press-escape="!taskCreating"
    :close-disabled="taskCreating"
    :confirm-close="taskDialogGuard.confirmClose"
    @close="closeTaskDialog"
  >
    <el-alert v-if="taskAuxError" :title="taskAuxError" type="error" show-icon :closable="false" class="inventory-alert">
      <template #default>
        <el-button link type="primary" @click="retryTaskAuxData">{{ t('common.retry') }}</el-button>
      </template>
    </el-alert>
    <el-form ref="taskFormRef" class="dialog-grid-form inventory-task-form" :model="taskForm" :rules="taskRules" :validate-on-rule-change="false" label-position="top" @submit.prevent="submitTask">
      <div class="dialog-grid-form__grid">
        <el-form-item class="dialog-grid-form__field--full" :label="t('inventory.taskName')" prop="name" :error="taskFormErrors.name"><el-input v-model="taskForm.name" :placeholder="t('inventory.taskNamePlaceholder')" /></el-form-item>
        <el-form-item :label="t('inventory.scope')" prop="data_center" :error="taskFormErrors.data_center"><SearchableSelect v-model="taskForm.data_center" :request="context.request" endpoint="/data-centers/" :map-option="mapDataCenter" :static-options="[{ value: 'all_assets', label: t('inventory.allAssets') }]" :selected-option="selectedTaskDataCenterOption" :base-query="{ is_active: true }" :placeholder="t('inventory.selectDataCenterHint')" :aria-label="t('inventory.scope')" @select="changeTaskDataCenter" /></el-form-item>
        <el-form-item :label="t('common.room')" :error="taskFormErrors.server_room">
          <SearchableSelect v-model="taskForm.server_room" :request="context.request" endpoint="/server-rooms/" :map-option="mapRoom" :selected-option="selectedTaskRoomOption" :base-query="{ data_center: taskForm.data_center === 'all_assets' ? undefined : taskForm.data_center, is_active: true }" clearable :disabled="taskForm.data_center === 'all_assets' || Boolean(taskAuxError)" :placeholder="t('inventory.wholeDataCenter')" :aria-label="t('common.room')" @select="changeTaskServerRoom" />
          <FieldHelp :text="taskRoomHelp" />
        </el-form-item>
      </div>
      <section class="inventory-scope-preview" aria-live="polite">
        <div class="inventory-scope-preview__header">
          <strong>{{ t('inventory.taskRange') }}</strong>
          <el-button v-if="scopePreviewError" link type="primary" @click="retryScopePreview">{{ t('common.retry') }}</el-button>
        </div>
        <template v-if="scopePreviewLoading">
          <div class="inventory-scope-preview__state">{{ t('inventory.rangeLoading') }}</div>
        </template>
        <template v-else-if="scopePreviewError">
          <div class="inventory-scope-preview__state inventory-scope-preview__state--error">{{ t('inventory.rangeLoadFailed') }}</div>
        </template>
        <template v-else-if="scopePreview">
          <div class="inventory-scope-preview__scope">{{ scopePreviewLabel(scopePreview) }}</div>
          <div class="inventory-scope-preview__total"><strong>{{ scopePreview.total }}</strong><span>{{ t('inventory.rangeAssets') }}</span></div>
          <p class="inventory-scope-preview__help">{{ t('inventory.maxAssetsPerTask', { count: scopePreview.max_assets }) }}</p>
          <div class="inventory-scope-preview__stats">
            <span>{{ t('inventory.mounted') }}<strong>{{ scopePreview.racked }}</strong></span>
            <span>{{ t('inventory.unmounted') }}<strong>{{ scopePreview.unracked }}</strong></span>
            <span>{{ t('status.retired') }}<strong>{{ scopePreview.retired }}</strong></span>
          </div>
          <div v-if="scopePreview.total === 0" class="inventory-scope-preview__state inventory-scope-preview__state--warning">{{ t('inventory.noInventoryAssets') }}</div>
          <ul v-if="scopePreviewWarnings.length" class="inventory-scope-preview__warnings">
            <li v-for="warning in scopePreviewWarnings" :key="warning">{{ warning }}</li>
          </ul>
          <p v-if="scopePreview.scope === 'all_assets'" class="inventory-scope-preview__help">{{ t('inventory.allAssetsIncludes') }}</p>
          <p v-else class="inventory-scope-preview__help">
            {{ scopePreview.includes_unracked ? t('inventory.wholeCenterIncludesUnmounted') : t('inventory.roomIncludesMounted') }}
          </p>
          <p v-if="scopePreview.scope !== 'all_assets'" class="inventory-scope-preview__help">{{ t('inventory.inactiveExcluded') }}</p>
          <p class="inventory-scope-preview__help">{{ t('inventory.snapshotNotice') }}</p>
        </template>
        <div v-else class="inventory-scope-preview__state">{{ t('inventory.selectDataCenterHint') }}</div>
      </section>
      <div class="dialog-grid-form__grid">
        <el-form-item class="dialog-grid-form__field--full" :label="t('inventory.inspector')" :error="taskFormErrors.inspector"><SearchableSelect v-model="taskForm.inspector" :request="context.request" endpoint="/inventory-inspectors/" :map-option="mapInspector" :selected-option="selectedInspectorOption" clearable :placeholder="t('inventory.defaultCurrentUser')" :aria-label="t('inventory.inspector')" /></el-form-item>
        <el-form-item :label="t('inventory.startTime')" prop="start_at" :error="taskFormErrors.start_at"><el-date-picker v-model="taskForm.start_at" type="datetime" :format="systemDatePickerFormat(true, true)" value-format="YYYY-MM-DDTHH:mm:ss" /></el-form-item>
        <el-form-item :label="t('inventory.endTime')" prop="end_at" :error="taskFormErrors.end_at"><el-date-picker v-model="taskForm.end_at" type="datetime" :format="systemDatePickerFormat(true, true)" value-format="YYYY-MM-DDTHH:mm:ss" /></el-form-item>
        <el-form-item class="dialog-grid-form__field--full" :label="t('common.notes')" :error="taskFormErrors.notes"><el-input v-model="taskForm.notes" type="textarea" :rows="3" /></el-form-item>
      </div>
    </el-form>
    <template #footer>
      <el-button :disabled="taskCreating" @click="taskDialogGuard.requestClose(closeTaskDialog)">{{ t('common.cancel') }}</el-button>
      <el-button
        type="primary"
        :loading="taskCreating"
        :disabled="taskCreating || scopePreviewLoading || Boolean(scopePreviewError) || !scopePreview || scopePreview.total <= 0 || scopePreview.total > scopePreview.max_assets"
        @click="submitTask"
      >{{ t('common.create') }}</el-button>
    </template>
  </FormDialogShell>
</template>
