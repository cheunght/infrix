<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { RefreshRight } from "@element-plus/icons-vue";
import { isAbortError, pageItems, pageTotal, type PageResult } from "../api";
import { normalizeApiError } from "../error-handling";
import type { CapabilityFn, RequestFn } from "../page-context";
import { formatSystemDate } from "../system-settings";
import type { Asset, MaintenanceSummary } from "../types";
import BatchMaintenanceRenewDialog from "./BatchMaintenanceRenewDialog.vue";
import PagedTable from "./PagedTable.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import ResourceState from "./ResourceState.vue";
import SearchField from "./SearchField.vue";
import StatusTag, { type StatusTagType } from "./StatusTag.vue";

type WarrantyBucket = "" | "expired" | "within_30_days" | "within_90_days" | "active" | "none";

const VALID_BUCKETS = new Set<WarrantyBucket>(["", "expired", "within_30_days", "within_90_days", "active", "none"]);

const props = defineProps<{
  can: CapabilityFn;
  request: RequestFn;
  openAssetDetail: (assetId: number) => void | Promise<void>;
}>();

const { t } = useI18n();
const route = useRoute();
const router = useRouter();

const summary = ref<MaintenanceSummary | null>(null);
const summaryLoading = ref(false);
const rows = ref<Asset[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const loading = ref(false);
const errorMessage = ref("");

const search = ref("");
const bucket = ref<WarrantyBucket>("");
const provider = ref("");
const ordering = ref("maintenance_expiry");

const tableRef = ref<{ clearSelection: () => void } | null>(null);
const selectedRows = ref<Asset[]>([]);
const renewDialogOpen = ref(false);
const renewTargets = ref<Asset[]>([]);

let listController: AbortController | null = null;
let listRequestId = 0;

function readQueryBucket(): WarrantyBucket {
  const raw = typeof route.query.warranty === "string" ? route.query.warranty : "";
  return VALID_BUCKETS.has(raw as WarrantyBucket) ? (raw as WarrantyBucket) : "";
}

function syncRouteWarrantyQuery(nextBucket: WarrantyBucket) {
  const current = typeof route.query.warranty === "string" ? route.query.warranty : "";
  if (current === nextBucket) return;
  const nextQuery = { ...route.query };
  if (nextBucket) nextQuery.warranty = nextBucket;
  else delete nextQuery.warranty;
  void router.replace({ query: nextQuery });
}

async function loadSummary() {
  summaryLoading.value = true;
  try {
    summary.value = await props.request<MaintenanceSummary>("/assets/maintenance-summary/");
  } catch {
    // Keep previous summary or null silently; table error banner handles hard failures.
  } finally {
    summaryLoading.value = false;
  }
}

async function loadAssets(targetPage = page.value) {
  const reqId = ++listRequestId;
  listController?.abort();
  const controller = new AbortController();
  listController = controller;
  loading.value = true;
  errorMessage.value = "";

  try {
    const params = new URLSearchParams({
      compact: "1",
      page: String(targetPage),
      page_size: String(pageSize.value),
      ordering: ordering.value,
    });
    if (search.value.trim()) params.set("search", search.value.trim());
    if (bucket.value) params.set("warranty", bucket.value);
    if (provider.value.trim()) params.set("maintenance_provider", provider.value.trim());

    const payload = await props.request<PageResult<Asset> | Asset[]>(`/assets/?${params.toString()}`, {
      signal: controller.signal,
    });
    if (reqId !== listRequestId) return;
    rows.value = pageItems(payload);
    total.value = pageTotal(payload);
    page.value = targetPage;
    selectedRows.value = [];
    tableRef.value?.clearSelection();
  } catch (error) {
    if (reqId !== listRequestId || isAbortError(error)) return;
    errorMessage.value = normalizeApiError(error).message || t("warranty.loadFailed");
  } finally {
    if (reqId === listRequestId) {
      loading.value = false;
      if (listController === controller) listController = null;
    }
  }
}

function applyFilters() {
  page.value = 1;
  syncRouteWarrantyQuery(bucket.value);
  void loadAssets(1);
}

function toggleBucket(target: Exclude<WarrantyBucket, "">) {
  bucket.value = bucket.value === target ? "" : target;
  applyFilters();
}

function resetFilters() {
  search.value = "";
  bucket.value = "";
  provider.value = "";
  ordering.value = "maintenance_expiry";
  applyFilters();
}

function handlePageChange(nextPage: number) {
  void loadAssets(nextPage);
}

function handlePageSizeChange(nextSize: number) {
  pageSize.value = nextSize;
  page.value = 1;
  void loadAssets(1);
}

function handleSelectionChange(selection: Asset[]) {
  selectedRows.value = selection;
}

function isRowSelectable(row: Asset) {
  return row.status !== "retired";
}

function openBatchRenew() {
  if (!selectedRows.value.length) return;
  renewTargets.value = [...selectedRows.value];
  renewDialogOpen.value = true;
}

function openSingleRenew(row: Asset) {
  if (row.status === "retired") return;
  renewTargets.value = [row];
  renewDialogOpen.value = true;
}

function handleRenewed() {
  void loadSummary();
  void loadAssets(page.value);
}

function daysUntilExpiry(expiryDate: string | null | undefined): number | null {
  if (!expiryDate) return null;
  const parts = expiryDate.split("-").map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
  const target = new Date(parts[0], parts[1] - 1, parts[2]);
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  return Math.round((target.getTime() - today.getTime()) / 86400000);
}

function expiryBadge(asset: Asset): { label: string; tone: StatusTagType } {
  const days = daysUntilExpiry(asset.maintenance_expiry_date);
  if (days === null) {
    return { label: t("warranty.statusNone"), tone: "info" };
  }
  if (days < 0) {
    return { label: t("warranty.overdueDays", { days: Math.abs(days) }), tone: "danger" };
  }
  if (days === 0) {
    return { label: t("warranty.expiresToday"), tone: "warning" };
  }
  if (days <= 30) {
    return { label: t("warranty.remainingDays", { days }), tone: "warning" };
  }
  if (days <= 90) {
    return { label: t("warranty.remainingDays", { days }), tone: "info" };
  }
  return { label: t("warranty.statusActive"), tone: "success" };
}

function periodText(asset: Asset): string {
  const start = asset.maintenance_start_date ? formatSystemDate(asset.maintenance_start_date) : "";
  const end = asset.maintenance_expiry_date ? formatSystemDate(asset.maintenance_expiry_date) : "";
  if (start && end) return `${start} ~ ${end}`;
  if (end) return `~ ${end}`;
  if (start) return `${start} ~`;
  return "—";
}

function modelText(asset: Asset): string {
  return asset.model_name || asset.model_text || asset.device_type_name || "—";
}

const hasFilters = computed(() => Boolean(search.value.trim() || bucket.value || provider.value.trim()));

const summaryCards = computed(() => {
  const data = summary.value;
  return [
    { key: "expired" as const, label: t("warranty.bucketExpired"), count: data?.expired ?? 0, tone: "danger" },
    { key: "within_30_days" as const, label: t("warranty.bucket30Days"), count: data?.within_30_days ?? 0, tone: "warning" },
    { key: "within_90_days" as const, label: t("warranty.bucket90Days"), count: data?.within_90_days ?? 0, tone: "primary" },
    { key: "active" as const, label: t("warranty.bucketActive"), count: data?.active ?? 0, tone: "success" },
    { key: "none" as const, label: t("warranty.bucketNone"), count: data?.none ?? 0, tone: "neutral" },
  ];
});

watch(
  () => route.query.warranty,
  () => {
    const queryBucket = readQueryBucket();
    if (queryBucket !== bucket.value) {
      bucket.value = queryBucket;
      page.value = 1;
      void loadAssets(1);
    }
  },
);

onMounted(() => {
  bucket.value = readQueryBucket();
  void loadSummary();
  void loadAssets(1);
});

onBeforeUnmount(() => {
  listController?.abort();
});
</script>

<template>
  <div class="warranty-panel">
    <section class="warranty-kpi-strip" :aria-busy="summaryLoading">
      <button
        v-for="card in summaryCards"
        :key="card.key"
        type="button"
        class="warranty-kpi-card"
        :class="[`warranty-kpi-card--${card.tone}`, { 'is-active': bucket === card.key }]"
        @click="toggleBucket(card.key)"
      >
        <span class="warranty-kpi-card__label">{{ card.label }}</span>
        <strong class="warranty-kpi-card__value">{{ summary ? card.count : '—' }}</strong>
      </button>
    </section>

    <PageToolbar>
      <template #search>
        <SearchField
          v-model="search"
          :placeholder="t('warranty.searchPlaceholder')"
          :aria-label="t('warranty.searchPlaceholder')"
          :loading="loading"
          @search="applyFilters"
        />
      </template>
      <template #filters>
        <div class="page-toolbar__filter-group">
          <el-select
            v-model="bucket"
            class="toolbar-filter--sm"
            :placeholder="t('warranty.allBuckets')"
            clearable
            @change="applyFilters"
          >
            <el-option :label="t('warranty.bucketExpired')" value="expired" />
            <el-option :label="t('warranty.bucket30Days')" value="within_30_days" />
            <el-option :label="t('warranty.bucket90Days')" value="within_90_days" />
            <el-option :label="t('warranty.bucketActive')" value="active" />
            <el-option :label="t('warranty.bucketNone')" value="none" />
          </el-select>
          <el-select
            v-if="summary?.providers?.length"
            v-model="provider"
            class="toolbar-filter--md"
            :placeholder="t('warranty.allProviders')"
            clearable
            filterable
            @change="applyFilters"
          >
            <el-option
              v-for="item in summary.providers"
              :key="item.name"
              :label="`${item.name} (${item.count})`"
              :value="item.name"
            />
          </el-select>
          <el-select v-model="ordering" class="toolbar-filter--sm" @change="applyFilters">
            <el-option :label="t('warranty.sortExpiryAsc')" value="maintenance_expiry" />
            <el-option :label="t('warranty.sortExpiryDesc')" value="-maintenance_expiry" />
            <el-option :label="t('warranty.sortAssetNo')" value="asset_no" />
          </el-select>
        </div>
      </template>
      <template v-if="can('assets.manage')" #primary>
        <el-button
          type="primary"
          class="page-primary-action"
          :icon="RefreshRight"
          :disabled="!selectedRows.length"
          @click="openBatchRenew"
        >
          {{
            selectedRows.length
              ? t('warranty.batchRenewWithCount', { count: selectedRows.length })
              : t('warranty.batchRenew')
          }}
        </el-button>
      </template>
    </PageToolbar>

    <PageContent surface>
      <ResourceState :error="errorMessage && !rows.length ? errorMessage : ''" @retry="loadAssets(page)">
        <template #error="{ error }">
          <el-alert :title="t('warranty.loadFailed')" :description="error" type="error" show-icon :closable="false" />
          <el-button link type="primary" @click="loadAssets(page)">{{ t('common.retry') }}</el-button>
        </template>
        <PagedTable
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          @update:current-page="handlePageChange"
          @update:page-size="handlePageSizeChange"
        >
          <el-table
            ref="tableRef"
            v-loading="loading"
            :data="rows"
            table-layout="fixed"
            row-key="id"
            @selection-change="handleSelectionChange"
          >
            <template #empty>
              <span v-if="loading">{{ t('common.loadingData') }}</span>
              <el-empty v-else :image-size="56" :description="hasFilters ? t('warranty.emptyFiltered') : t('warranty.empty')">
                <el-button v-if="hasFilters" link type="primary" @click="resetFilters">{{ t('common.clearFilters') }}</el-button>
              </el-empty>
            </template>
            <el-table-column
              v-if="can('assets.manage')"
              type="selection"
              width="44"
              :selectable="isRowSelectable"
            />
            <el-table-column :label="t('repair.asset')" min-width="210">
              <template #default="{ row }">
                <div class="warranty-cell-stack">
                  <el-button link type="primary" class="warranty-asset-link" @click="openAssetDetail(row.id)">
                    {{ row.asset_no }} · {{ row.name }}
                  </el-button>
                  <span class="warranty-cell-sub">{{ modelText(row) }}<template v-if="row.serial_number"> · {{ row.serial_number }}</template></span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('warranty.providerAndContract')" min-width="190">
              <template #default="{ row }">
                <div class="warranty-cell-stack">
                  <span>{{ row.maintenance_provider || '—' }}</span>
                  <span v-if="row.maintenance_contract_no" class="warranty-cell-sub">{{ row.maintenance_contract_no }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('warranty.period')" width="215">
              <template #default="{ row }">{{ periodText(row) }}</template>
            </el-table-column>
            <el-table-column :label="t('warranty.expiryStatus')" width="140">
              <template #default="{ row }">
                <StatusTag :tone="expiryBadge(row).tone" :label="expiryBadge(row).label" />
              </template>
            </el-table-column>
            <el-table-column v-if="can('assets.manage')" :label="t('common.operation')" fixed="right" width="90">
              <template #default="{ row }">
                <el-button
                  link
                  type="primary"
                  :disabled="row.status === 'retired'"
                  @click="openSingleRenew(row)"
                >
                  {{ t('warranty.renewAction') }}
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </PagedTable>
      </ResourceState>
    </PageContent>

    <BatchMaintenanceRenewDialog
      v-model="renewDialogOpen"
      :request="request"
      :assets="renewTargets"
      @renewed="handleRenewed"
    />
  </div>
</template>

<style scoped>
.warranty-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.warranty-kpi-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.warranty-kpi-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-light);
  border-left-width: 3px;
  border-radius: var(--radius-md);
  background: var(--el-bg-color);
  cursor: pointer;
  text-align: left;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease;
}

.warranty-kpi-card:hover {
  border-color: var(--el-color-primary-light-5);
}

.warranty-kpi-card.is-active {
  background: var(--el-color-primary-light-9);
  border-color: var(--el-color-primary);
  box-shadow: 0 0 0 1px var(--el-color-primary-light-5);
}

.warranty-kpi-card--danger {
  border-left-color: var(--el-color-danger);
}

.warranty-kpi-card--warning {
  border-left-color: var(--el-color-warning);
}

.warranty-kpi-card--primary {
  border-left-color: var(--el-color-primary);
}

.warranty-kpi-card--success {
  border-left-color: var(--el-color-success);
}

.warranty-kpi-card--neutral {
  border-left-color: var(--el-text-color-placeholder);
}

.warranty-kpi-card__label {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.warranty-kpi-card__value {
  font-size: var(--font-size-lg);
  font-weight: 700;
  color: var(--el-text-color-primary);
  line-height: 1.2;
}

.warranty-cell-stack {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.warranty-asset-link {
  justify-content: flex-start;
  padding: 0;
  height: auto;
  font-weight: 500;
  white-space: normal;
  text-align: left;
}

.warranty-cell-sub {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 960px) {
  .warranty-kpi-strip {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 600px) {
  .warranty-kpi-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
