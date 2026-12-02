<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import { rackStatusLabel } from "../business-enums";
import { normalizeApiError } from "../error-handling";
import { statusLabel } from "../status";
import {
  buildRackPosterSvg,
  downloadRackPosterPng,
  downloadRackPosterSvg,
  printRackPosters,
  type RackPosterOptions,
} from "../rack-poster";
import type { RackSharedContext } from "../page-context";
import type { Rack } from "../types";
import FormDialogShell from "./FormDialogShell.vue";

type ExportFormat = "print" | "png" | "svg" | "excel";
type ExportScope = "current" | "filtered";

const MAX_PRINT_RACKS = 60;

const props = defineProps<{
  modelValue: boolean;
  context: RackSharedContext;
  currentRack: Rack | null;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
}>();

const { t } = useI18n();
const format = ref<ExportFormat>("print");
const scope = ref<ExportScope>("current");
const includeDeviceTable = ref(true);
const includeModelSerial = ref(true);
const includeFooter = ref(true);
const busy = ref(false);
const errorMessage = ref("");
const previewUrl = ref("");

const canExportExcel = computed(() => props.context.can("racks.export"));
const isVisualFormat = computed(() => format.value !== "excel");
const singleRackRestricted = computed(
  () => (format.value !== "print" || scope.value === "current") && Boolean(props.currentRack?.occupancy_restricted),
);

function buildPosterOptions(): RackPosterOptions {
  return {
    includeDeviceTable: includeDeviceTable.value,
    includeModelSerial: includeModelSerial.value,
    includeFooter: includeFooter.value,
    usedU: props.context.rackUsedU,
    utilization: props.context.rackUtilization,
    utilizationColor: props.context.rackUtilizationColor,
    labels: {
      statusLabel: (rack) => rackStatusLabel(rack.status, rack.is_active),
      assetStatusLabel: (status) => statusLabel(status),
      locationFallback: t("rack.unlinkedLocation"),
      ownerLabel: t("rack.owner"),
      capacityLine: (used, total, rate, free, reserved) =>
        t("rackExport.posterCapacity", { used, total, rate, free, reserved }),
      installedHeading: (count) => t("rackExport.posterInstalled", { count }),
      colU: t("rack.uPosition"),
      colDevice: t("common.name"),
      colModel: t("rackExport.posterModelCol"),
      colStatus: t("common.status"),
      emptyRack: t("rack.noInstalledDevices"),
      restrictedOccupancy: t("rackOverview.restrictedOccupancy"),
      legendDevice: t("rackExport.posterLegendDevice"),
      legendRepair: t("rackExport.posterLegendRepair"),
      legendReserved: t("rackExport.posterLegendReserved"),
      legendGap: t("rackExport.posterLegendGap"),
      reservedTag: t("rackReserve.active"),
      exportedAt: (time) => t("rackExport.posterExportedAt", { time }),
      notAvailable: t("common.notAvailable"),
    },
  };
}

function revokePreviewUrl() {
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value);
    previewUrl.value = "";
  }
}

function refreshPreview() {
  revokePreviewUrl();
  if (!props.modelValue || !isVisualFormat.value || !props.currentRack) return;
  const { svg } = buildRackPosterSvg(props.currentRack, buildPosterOptions());
  const blob = new Blob([svg], { type: "image/svg+xml;charset=utf-8" });
  previewUrl.value = URL.createObjectURL(blob);
}

watch(
  [
    () => props.modelValue,
    () => props.currentRack,
    format,
    includeDeviceTable,
    includeModelSerial,
    includeFooter,
  ],
  () => {
    if (props.modelValue) {
      errorMessage.value = "";
      if (!props.currentRack && format.value !== "excel") {
        scope.value = "filtered";
      }
    }
    refreshPreview();
  },
  { immediate: true },
);

onBeforeUnmount(revokePreviewUrl);

const scopeSummaryText = computed(() => {
  const dcName = props.context.dataCenters.value.find(
    (d) => d.id === props.context.selectedDataCenter.value,
  )?.name;
  const roomName = props.context.roomOptions.value.find(
    (r) => r.id === props.context.selectedRoom.value,
  )?.name;
  return [dcName, roomName].filter(Boolean).join(" / ") || t("rackOverview.allScope");
});

const actionLabel = computed(() => {
  if (format.value === "print") return t("rackExport.actionPrint");
  if (format.value === "png") return t("rackExport.actionPng");
  if (format.value === "svg") return t("rackExport.actionSvg");
  return t("rackExport.actionExcel");
});

const canSubmit = computed(() => {
  if (busy.value || props.context.exportingRackLayout.value) return false;
  if (format.value === "excel") return canExportExcel.value;
  if (format.value === "png" || format.value === "svg") return Boolean(props.currentRack);
  if (format.value === "print") {
    return scope.value === "filtered" || Boolean(props.currentRack);
  }
  return false;
});

async function fetchFilteredRacks(): Promise<Rack[]> {
  const collected: Rack[] = [];
  let page = 1;
  while (collected.length < MAX_PRINT_RACKS) {
    const params = new URLSearchParams({
      page: String(page),
      page_size: "50",
    });
    if (props.context.selectedDataCenter.value !== null) {
      params.set("room__data_center", String(props.context.selectedDataCenter.value));
    }
    if (props.context.selectedRoom.value !== null) {
      params.set("room", String(props.context.selectedRoom.value));
    }
    if (props.context.selectedRack.value.trim()) {
      params.set("search", props.context.selectedRack.value.trim());
    }
    if (props.context.selectedRackDeviceTypeId.value) {
      params.set("device_type", props.context.selectedRackDeviceTypeId.value);
    }
    const payload = await props.context.request<{ results?: Rack[]; count?: number; next?: string | null } | Rack[]>(
      `/racks/?${params.toString()}`,
    );
    if (Array.isArray(payload)) {
      collected.push(...payload.slice(0, MAX_PRINT_RACKS - collected.length));
      break;
    }
    const rows = payload.results || [];
    collected.push(...rows.slice(0, MAX_PRINT_RACKS - collected.length));
    if (!rows.length || !payload.next) break;
    page += 1;
  }
  return collected;
}

async function runExport() {
  if (!canSubmit.value) return;
  busy.value = true;
  errorMessage.value = "";
  try {
    if (format.value === "excel") {
      await props.context.exportRackLayout();
      emit("update:modelValue", false);
      return;
    }

    const posterOptions = buildPosterOptions();
    if (format.value === "png" && props.currentRack) {
      await downloadRackPosterPng(props.currentRack, posterOptions, 2);
      ElMessage.success(t("common.downloadStarted"));
      emit("update:modelValue", false);
      return;
    }
    if (format.value === "svg" && props.currentRack) {
      downloadRackPosterSvg(props.currentRack, posterOptions);
      ElMessage.success(t("common.downloadStarted"));
      emit("update:modelValue", false);
      return;
    }
    if (format.value === "print") {
      const targetRacks =
        scope.value === "current" && props.currentRack
          ? [props.currentRack]
          : await fetchFilteredRacks();
      if (!targetRacks.length) {
        errorMessage.value = t("rackOverview.emptyTitle");
        return;
      }
      const title =
        targetRacks.length === 1
          ? `${targetRacks[0].code} - ${t("rackExport.title")}`
          : `${scopeSummaryText.value} - ${t("rackExport.title")}`;
      printRackPosters(targetRacks, posterOptions, title);
      emit("update:modelValue", false);
    }
  } catch (error) {
    errorMessage.value = normalizeApiError(error).message || t("rackExport.exportFailed");
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <FormDialogShell
    :model-value="modelValue"
    :title="t('rackExport.title')"
    :description="t('rackExport.description')"
    :error="errorMessage"
    size="large"
    :saving="busy || context.exportingRackLayout.value"
    :show-close="!busy"
    :close-on-click-modal="!busy"
    :close-on-press-escape="!busy"
    :close-disabled="busy"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="rack-export-layout">
      <el-form label-position="top" class="rack-export-form" @submit.prevent="runExport">
        <el-form-item :label="t('rackExport.formatLabel')">
          <el-radio-group v-model="format" :disabled="busy" class="rack-export-formats">
            <el-radio-button value="print">{{ t('rackExport.formatPrint') }}</el-radio-button>
            <el-radio-button value="png">{{ t('rackExport.formatPng') }}</el-radio-button>
            <el-radio-button value="svg">{{ t('rackExport.formatSvg') }}</el-radio-button>
            <el-radio-button v-if="canExportExcel" value="excel">{{ t('rackExport.formatExcel') }}</el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-form-item v-if="format === 'print'" :label="t('rackExport.scopeLabel')">
          <el-radio-group v-model="scope" :disabled="busy" class="rack-export-scope">
            <el-radio value="current" :disabled="!currentRack">
              {{ currentRack ? t('rackExport.scopeCurrent', { code: currentRack.code }) : t('rackExport.noCurrentRack') }}
            </el-radio>
            <el-radio value="filtered">
              {{ t('rackExport.scopeFiltered') }} ({{ scopeSummaryText }})
            </el-radio>
          </el-radio-group>
        </el-form-item>

        <p v-else-if="format === 'png' || format === 'svg'" class="form-hint rack-export-hint">
          {{ currentRack ? t('rackExport.scopeSingleOnlyHint', { code: currentRack.code }) : t('rackExport.noCurrentRack') }}
        </p>
        <p v-else class="form-hint rack-export-hint">
          {{ t('rackExport.scopeExcelHint') }} ({{ scopeSummaryText }})
        </p>

        <el-form-item v-if="isVisualFormat" :label="t('rackExport.optionsLabel')">
          <div class="rack-export-options">
            <el-checkbox v-model="includeDeviceTable" :disabled="busy || singleRackRestricted">
              {{ t('rackExport.includeDeviceTable') }}
            </el-checkbox>
            <el-checkbox
              v-model="includeModelSerial"
              :disabled="busy || !includeDeviceTable || singleRackRestricted"
            >
              {{ t('rackExport.includeModelSerial') }}
            </el-checkbox>
            <el-checkbox v-model="includeFooter" :disabled="busy">
              {{ t('rackExport.includeFooter') }}
            </el-checkbox>
          </div>
        </el-form-item>

        <el-alert
          v-if="isVisualFormat && singleRackRestricted"
          type="info"
          show-icon
          :closable="false"
          :title="t('rackExport.previewRestricted')"
        />
      </el-form>

      <div class="rack-export-preview">
        <div class="rack-export-preview__label">{{ t('rackExport.previewLabel') }}</div>
        <div v-if="isVisualFormat && previewUrl" class="rack-export-preview__canvas">
          <img :src="previewUrl" :alt="currentRack?.code || t('rackExport.title')" />
        </div>
        <div v-else-if="format === 'excel'" class="rack-export-preview__excel">
          <strong>{{ t('rackExport.excelPreviewTitle') }}</strong>
          <p>{{ t('rackExport.excelPreviewDesc') }}</p>
        </div>
        <el-empty v-else :image-size="48" :description="t('rackExport.noCurrentRack')" />
      </div>
    </div>

    <template #footer>
      <el-button :disabled="busy" @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
      <el-button
        type="primary"
        :loading="busy || context.exportingRackLayout.value"
        :disabled="!canSubmit"
        @click="runExport"
      >
        {{ actionLabel }}
      </el-button>
    </template>
  </FormDialogShell>
</template>

<style scoped>
.rack-export-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(260px, 340px);
  gap: 20px;
  align-items: start;
}

.rack-export-formats {
  display: flex;
  flex-wrap: wrap;
}

.rack-export-scope {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.rack-export-scope :deep(.el-radio) {
  height: auto;
  margin-right: 0;
  white-space: normal;
  line-height: 1.45;
}

.rack-export-options {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.rack-export-options :deep(.el-checkbox) {
  height: auto;
  margin-right: 0;
}

.rack-export-hint {
  margin: 0 0 16px;
}

.rack-export-preview {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--radius-md);
  background: var(--el-fill-color-light);
}

.rack-export-preview__label {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-secondary);
}

.rack-export-preview__canvas {
  max-height: 380px;
  overflow: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-sm);
  background: #ffffff;
  padding: 6px;
}

.rack-export-preview__canvas img {
  display: block;
  width: 100%;
  height: auto;
}

.rack-export-preview__excel {
  display: grid;
  gap: 8px;
  padding: 20px 14px;
  border: 1px dashed var(--el-border-color);
  border-radius: var(--radius-sm);
  background: #ffffff;
}

.rack-export-preview__excel strong {
  font-size: var(--font-size-base);
  color: var(--el-text-color-primary);
}

.rack-export-preview__excel p {
  margin: 0;
  font-size: var(--font-size-xs);
  line-height: 1.6;
  color: var(--el-text-color-secondary);
}

@media (max-width: 760px) {
  .rack-export-layout {
    grid-template-columns: 1fr;
  }
}
</style>
