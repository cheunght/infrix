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
import ActiveFilterBar, { type ActiveFilterChip } from "./ActiveFilterBar.vue";
import PagedTable from "./PagedTable.vue";
import PageContainer from "./page/PageContainer.vue";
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
const summaryError = ref("");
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

let summaryController: AbortController | null = null;
let summaryRequestId = 0;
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
  const reqId = ++summaryRequestId;
  summaryController?.abort();
  const controller = new AbortController();
  summaryController = controller;
  summaryLoading.value = true;
  summaryError.value = "";
  try {
    const data = await props.request<MaintenanceSummary>("/assets/maintenance-summary/", {
      signal: controller.signal,
    });
    if (reqId !== summaryRequestId || controller.signal.aborted) return;
    summary.value = data;
  } catch (error) {
    if (reqId !== summaryRequestId || controller.signal.aborted || isAbortError(error)) return;
    summaryError.value = normalizeApiError(error).message || t("warranty.summaryLoadFailed");
  } finally {
    if (reqId === summaryRequestId) {
      summaryLoading.value = false;
      if (summaryController === controller) summaryController = null;
    }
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
    if (String(provider.value ?? "").trim()) params.set("maintenance_provider", String(provider.value ?? "").trim());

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

function selectBucket(target: WarrantyBucket) {
  if (bucket.value === target) return;
  bucket.value = target;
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

const hasFilters = computed(() => Boolean(search.value.trim() || bucket.value || String(provider.value ?? "").trim()));

const activeWarrantyFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (search.value.trim()) {
    chips.push({ key: "search", label: `${t("common.search")}: ${search.value.trim()}` });
  }
  if (bucket.value) {
    const matched = bucketFilters.value.find((item) => item.key === bucket.value);
    chips.push({ key: "bucket", label: `${t("warranty.expiryStatus")}: ${matched?.label || bucket.value}` });
  }
  const providerValue = String(provider.value ?? "").trim();
  if (providerValue) {
    chips.push({ key: "provider", label: `${t("warranty.providerLabel")}: ${providerValue}` });
  }
  return chips;
});

function removeWarrantyFilterChip(key: string) {
  if (key === "search") search.value = "";
  else if (key === "bucket") bucket.value = "";
  else if (key === "provider") provider.value = "";
  applyFilters();
}

const bucketFilters = computed(() => {
  const data = summary.value;
  return [
    { key: "" as WarrantyBucket, label: t("warranty.bucketAll"), count: data?.total_assets, dot: "" },
    { key: "expired" as WarrantyBucket, label: t("warranty.bucketExpired"), count: data?.expired, dot: "danger" },
    { key: "within_30_days" as WarrantyBucket, label: t("warranty.bucket30Days"), count: data?.within_30_days, dot: "warning" },
    { key: "within_90_days" as WarrantyBucket, label: t("warranty.bucket90Days"), count: data?.within_90_days, dot: "primary" },
    { key: "active" as WarrantyBucket, label: t("warranty.bucketActive"), count: data?.active, dot: "success" },
    { key: "none" as WarrantyBucket, label: t("warranty.bucketNone"), count: data?.none, dot: "" },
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
  summaryController?.abort();
  listController?.abort();
});
</script>

<template>
  <PageContainer>
    <template #toolbar>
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
              v-if="summary?.providers?.length"
              v-model="provider"
              class="toolbar-filter--md"
              :placeholder="t('warranty.allProviders')"
              clearable
              value-on-clear=""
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
          <el-tooltip
            :disabled="selectedRows.length > 0"
            :content="t('warranty.selectAtLeastOneHint')"
            placement="bottom"
          >
            <span class="warranty-tooltip-wrap">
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
            </span>
          </el-tooltip>
        </template>
      </PageToolbar>
    </template>

    <PageContent surface>
      <el-alert
        v-if="summaryError"
        type="warning"
        show-icon
        :closable="false"
        :title="summaryError"
        class="warranty-summary-alert"
      >
        <template #default>
          <el-button link type="primary" :loading="summaryLoading" @click="loadSummary">{{ t('common.retry') }}</el-button>
        </template>
      </el-alert>

      <div class="warranty-bucket-strip" role="tablist" :aria-busy="summaryLoading">
        <button
          v-for="item in bucketFilters"
          :key="item.key || 'all'"
          type="button"
          role="tab"
          :aria-selected="bucket === item.key"
          class="warranty-bucket-pill"
          :class="{ 'is-active': bucket === item.key }"
          @click="selectBucket(item.key)"
        >
          <span v-if="item.dot" class="warranty-bucket-pill__dot" :class="`is-${item.dot}`" aria-hidden="true" />
          <span>{{ item.label }}</span>
          <span v-if="item.count !== undefined" class="warranty-bucket-pill__count">{{ item.count }}</span>
        </button>
      </div>

      <ActiveFilterBar
        :chips="activeWarrantyFilterChips"
        @remove="removeWarrantyFilterChip"
        @clear="resetFilters"
      />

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
                  <span class="warranty-cell-main" :title="row.maintenance_provider || ''">{{ row.maintenance_provider || '—' }}</span>
                  <span v-if="row.maintenance_contract_no" class="warranty-cell-sub" :title="row.maintenance_contract_no">{{ row.maintenance_contract_no }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('warranty.period')" width="215">
              <template #default="{ row }"><span class="warranty-tabular">{{ periodText(row) }}</span></template>
            </el-table-column>
            <el-table-column :label="t('warranty.expiryStatus')" width="140">
              <template #default="{ row }">
                <StatusTag :tone="expiryBadge(row).tone" :label="expiryBadge(row).label" />
              </template>
            </el-table-column>
            <el-table-column v-if="can('assets.manage')" :label="t('common.operation')" fixed="right" width="90">
              <template #default="{ row }">
                <el-tooltip
                  :disabled="row.status !== 'retired'"
                  :content="t('warranty.retiredCannotRenew')"
                  placement="left"
                >
                  <span class="warranty-tooltip-wrap">
                    <el-button
                      link
                      type="primary"
                      :disabled="row.status === 'retired'"
                      @click="openSingleRenew(row)"
                    >
                      {{ t('warranty.renewAction') }}
                    </el-button>
                  </span>
                </el-tooltip>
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
  </PageContainer>
</template>

<style scoped>
.warranty-tooltip-wrap {
  display: inline-flex;
}

.warranty-summary-alert {
  margin-bottom: 12px;
}

.warranty-bucket-strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.warranty-bucket-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 11px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--radius-pill);
  background: var(--el-bg-color);
  font-size: var(--font-size-xs);
  color: var(--el-text-color-regular);
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease, color 0.15s ease;
}

.warranty-bucket-pill:hover {
  border-color: var(--el-color-primary-light-5);
  color: var(--el-color-primary);
}

.warranty-bucket-pill.is-active {
  border-color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  font-weight: 600;
}

.warranty-bucket-pill__dot {
  width: 6px;
  height: 6px;
  border-radius: var(--radius-pill);
  flex-shrink: 0;
}

.warranty-bucket-pill__dot.is-danger {
  background: var(--el-color-danger);
}

.warranty-bucket-pill__dot.is-warning {
  background: var(--el-color-warning);
}

.warranty-bucket-pill__dot.is-primary {
  background: var(--el-color-primary);
}

.warranty-bucket-pill__dot.is-success {
  background: var(--el-color-success);
}

.warranty-bucket-pill__count {
  font-variant-numeric: tabular-nums;
  color: var(--el-text-color-secondary);
}

.warranty-bucket-pill.is-active .warranty-bucket-pill__count {
  color: var(--el-color-primary);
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

.warranty-cell-main,
.warranty-cell-sub {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.warranty-cell-sub {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.warranty-tabular {
  font-variant-numeric: tabular-nums;
}
</style>
