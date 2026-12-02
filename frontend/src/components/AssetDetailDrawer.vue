<!-- UX Reference: standard detail drawer. Reuse interaction patterns, not asset-specific fields. -->
<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { CopyDocument, Delete, Edit, Grid, MoreFilled, Warning } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import AssetDetailContent from "./AssetDetailContent.vue";
import AssetQrDialog from "./AssetQrDialog.vue";
import type { AssetDetail } from "../types";
import type {
  AssetAttachmentContext,
  AssetAuditHistoryContext,
  AssetInventoryHistoryContext,
  AssetResponsibilityContext,
  AssetResponsibilityHistoryContext,
} from "../page-context";
import { statusLabel, statusTone } from "../status";
import StatusTag from "./StatusTag.vue";

const props = defineProps<{
  modelValue: boolean;
  asset: AssetDetail | null;
  loading: boolean;
  error: string;
  canEdit?: boolean;
  canDispose?: boolean;
  canReportFault?: boolean;
  retry?: () => void | Promise<void>;
  responsibilityContext?: AssetResponsibilityContext | null;
  responsibilityHistoryContext?: AssetResponsibilityHistoryContext | null;
  inventoryHistoryContext?: AssetInventoryHistoryContext | null;
  auditHistoryContext?: AssetAuditHistoryContext | null;
  attachmentContext?: AssetAttachmentContext | null;
  locateRack?: ((asset: AssetDetail) => void) | null;
}>();
const { t } = useI18n();
const showQrDialog = ref(false);
watch(
  () => props.asset?.id,
  () => {
    showQrDialog.value = false;
  },
);

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  closed: [];
  edit: [];
  dispose: [];
  "report-fault": [];
}>();

const assetSummarySubline = computed(() => {
  const asset = props.asset;
  if (!asset) return "";
  const model = asset.model_name || asset.model_text || "";
  return [asset.device_type_name, asset.manufacturer_name, model].filter(Boolean).join(" · ");
});

const hasSecondaryActions = computed(() => {
  const asset = props.asset;
  if (!asset || asset.archived_at || asset.status === "retired") return false;
  return Boolean(props.canReportFault || props.canDispose);
});

async function copyAssetNo() {
  const value = props.asset?.asset_no?.trim();
  if (!value) return;
  try {
    await navigator.clipboard.writeText(value);
    ElMessage.success(t("common.copied"));
  } catch {
    ElMessage.error(t("common.copyFailed"));
  }
}

function handleMoreCommand(command: string) {
  if (command === "report-fault") emit("report-fault");
  else if (command === "dispose") emit("dispose");
}
</script>

<template>
  <el-drawer
    :model-value="modelValue"
    class="asset-detail-drawer"
    size="min(880px, 94vw)"
    show-close
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
    @closed="emit('closed')"
  >
    <template #header>
      <div class="asset-drawer-heading">
        <div class="asset-drawer-identity">
          <div class="asset-drawer-title-row">
            <h2
              class="el-drawer__title asset-drawer-title"
              :title="asset?.name || t('asset.assetDetail')"
            >
              {{ asset?.name || t("asset.assetDetail") }}
            </h2>
            <el-tag v-if="asset?.archived_at" type="info">{{ t("asset.archivedAssets") }}</el-tag>
            <StatusTag
              v-if="asset"
              :tone="statusTone(asset.status)"
              :label="statusLabel(asset.status)"
            />
          </div>
          <div v-if="asset && (asset.asset_no || assetSummarySubline)" class="asset-drawer-meta">
            <button
              v-if="asset.asset_no"
              type="button"
              class="asset-copy-chip"
              :title="t('common.copyValue', { value: asset.asset_no })"
              @click="copyAssetNo"
            >
              <span>{{ asset.asset_no }}</span>
              <el-icon aria-hidden="true"><CopyDocument /></el-icon>
            </button>
            <span v-if="assetSummarySubline" class="asset-drawer-subline" :title="assetSummarySubline">
              {{ assetSummarySubline }}
            </span>
          </div>
        </div>
        <div v-if="asset" class="asset-drawer-actions">
          <el-button
            v-if="canEdit && !asset?.archived_at"
            text
            type="primary"
            :icon="Edit"
            :disabled="loading"
            @click="emit('edit')"
            >{{ t("common.edit") }}</el-button
          >
          <el-button
            text
            type="primary"
            :icon="Grid"
            :disabled="loading"
            @click="showQrDialog = true"
            >{{ t("asset.printLabels") }}</el-button
          >
          <el-dropdown
            v-if="hasSecondaryActions"
            trigger="click"
            placement="bottom-end"
            @command="handleMoreCommand"
          >
            <el-button text :icon="MoreFilled" :aria-label="t('common.more')" :disabled="loading" />
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-if="canReportFault && !asset.archived_at && asset.status !== 'retired'"
                  command="report-fault"
                  :icon="Warning"
                >
                  {{ t("asset.registerFault") }}
                </el-dropdown-item>
                <el-dropdown-item
                  v-if="canDispose && !asset.archived_at && asset.status !== 'retired'"
                  command="dispose"
                  :icon="Delete"
                  :divided="Boolean(canReportFault)"
                  class="infrix-dropdown-item--danger"
                >
                  {{ t("asset.disposeAsset") }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </div>
    </template>
    <AssetDetailContent
      :key="asset?.id ?? 'loading'"
      variant="drawer"
      :asset="asset"
      :loading="loading"
      :error="error"
      :retry="retry"
      :show-summary="false"
      :responsibility-context="responsibilityContext"
      :responsibility-history-context="responsibilityHistoryContext"
      :inventory-history-context="inventoryHistoryContext"
      :audit-history-context="auditHistoryContext"
      :attachment-context="attachmentContext"
      :locate-rack="locateRack"
    />
  </el-drawer>
  <AssetQrDialog v-if="asset" v-model="showQrDialog" :assets="[asset]" />
</template>

<style>
.asset-detail-drawer .asset-history-record {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  padding: 14px 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
  overflow-wrap: anywhere;
}
.asset-detail-drawer .asset-history-record strong,
.asset-detail-drawer .asset-history-record p {
  flex-basis: 100%;
  margin: 0;
}
.asset-detail-drawer .asset-history-record strong {
  font-weight: 500;
}
.asset-detail-drawer .asset-history-record span,
.asset-detail-drawer .asset-history-record time {
  color: var(--el-text-color-secondary);
}
.asset-detail-drawer .el-drawer__header {
  margin-bottom: 0;
  padding: 20px 24px 16px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.asset-detail-drawer .el-drawer__body {
  padding: 8px 24px 24px;
}
.asset-detail-drawer .asset-drawer-heading {
  flex-wrap: wrap;
}
.asset-detail-drawer .asset-drawer-identity {
  flex: 1 1 260px;
}
.asset-detail-drawer .asset-drawer-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
  margin-top: 6px;
}
.asset-detail-drawer .asset-copy-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 2px 7px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--radius-sm);
  background: var(--el-fill-color-light);
  color: var(--el-text-color-primary);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: var(--font-size-xs);
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease;
}
.asset-detail-drawer .asset-copy-chip:hover {
  border-color: var(--el-color-primary-light-5);
  color: var(--el-color-primary);
}
.asset-detail-drawer .asset-drawer-subline {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.asset-detail-drawer .detail-section-shell {
  border-bottom: 1px solid var(--el-border-color-lighter);
  padding: 18px 0;
}
.asset-detail-drawer .detail-section-shell--collapsible {
  padding: 0;
  border-bottom: 0;
}
.asset-detail-drawer .detail-section-shell h3 {
  font-size: var(--font-size-base);
  font-weight: 600;
}
.asset-detail-drawer .el-descriptions {
  font-size: var(--font-size-base);
  font-weight: 400;
}
.asset-detail-drawer .asset-responsibility-panel {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px 24px;
  margin-top: 12px;
}
.asset-detail-drawer .asset-responsibility-panel__owner {
  justify-content: flex-start;
  padding: 0;
  border: 0;
  background: none;
}
.asset-detail-drawer .asset-responsibility-panel__owner strong {
  font-weight: 400;
  white-space: normal;
  overflow-wrap: anywhere;
}
.asset-detail-drawer .asset-responsibility-panel__actions {
  margin-left: auto;
}
.asset-network-list {
  display: grid;
  gap: 4px;
}
.asset-network-row {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr) auto;
  align-items: center;
  gap: 6px 16px;
  padding: 8px 0;
  font-size: var(--font-size-base);
  overflow-wrap: anywhere;
}
.asset-network-row > * {
  min-width: 0;
}
.asset-network-row + .asset-network-row {
  border-top: 1px solid var(--el-border-color-lighter);
}
.asset-network-row__address {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.asset-network-row__flags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}
.asset-network-row p {
  grid-column: 2 / -1;
  margin: 0;
  white-space: pre-wrap;
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}
.asset-inline-copy {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 2px 4px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--el-text-color-placeholder);
  cursor: pointer;
  transition: color 0.15s ease, background-color 0.15s ease;
}
.asset-inline-copy:hover {
  color: var(--el-color-primary);
  background: var(--el-fill-color-light);
}
.asset-detail-drawer .asset-detail-section-meta {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.asset-detail-drawer .asset-detail-section-summary {
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  font-weight: 400;
}
.asset-detail-drawer .asset-detail-tab-section {
  padding: 18px 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.asset-detail-footnote,
.asset-detail-footer {
  margin: 0;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  font-weight: 400;
  line-height: 1.6;
}
.asset-detail-footer {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
  padding-top: 18px;
}
@media (max-width: 767px) {
  .asset-detail-drawer {
    width: 100% !important;
  }
  .asset-detail-drawer .el-drawer__header {
    padding: 16px;
    align-items: flex-start;
  }
  .asset-detail-drawer .el-drawer__body {
    padding: 4px 16px 16px;
  }
  .asset-detail-drawer .asset-drawer-identity {
    flex-basis: 100%;
  }
  .asset-network-row {
    grid-template-columns: 80px minmax(0, 1fr);
  }
  .asset-network-row__flags {
    grid-column: 2;
  }
  .asset-detail-drawer .asset-responsibility-panel__actions {
    margin-left: 0;
  }
}
</style>
