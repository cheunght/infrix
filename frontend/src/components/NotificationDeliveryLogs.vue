<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import PagedTable from "./PagedTable.vue";
import StatusTag from "./StatusTag.vue";
import type { SettingsContext } from "../page-context";
import { isAbortError, pageItems, pageTotal, type PageResult } from "../api";
import { formatSystemDate } from "../system-settings";
import { normalizeApiError } from "../error-handling";

const props = defineProps<{ context: SettingsContext }>();
const { t } = useI18n();

type NotificationDelivery = {
  id: number;
  delivery_type: string;
  window_date: string;
  status: string;
  attempts: number;
  attempted_at: string | null;
  sent_at: string | null;
  recipient_count: number;
  error_code: string;
};

const rows = ref<NotificationDelivery[]>([]);
const page = ref(1);
const pageSize = ref(20);
const total = ref(0);
const statusFilter = ref("");
const busy = ref(false);
const error = ref("");
let generation = 0;
let requestController: AbortController | null = null;

onBeforeUnmount(() => {
  generation += 1;
  requestController?.abort();
});

async function load(allowPageClamp = true) {
  const current = ++generation;
  requestController?.abort();
  const controller = new AbortController();
  requestController = controller;
  busy.value = true;
  error.value = "";
  try {
    const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) });
    if (statusFilter.value) params.set("status", statusFilter.value);
    const result = await props.context.request<PageResult<NotificationDelivery> | NotificationDelivery[]>(
      `/notification-deliveries/?${params.toString()}`,
      { signal: controller.signal },
    );
    if (current !== generation) return;
    const nextTotal = pageTotal(result);
    const maxPage = Math.max(1, Math.ceil(nextTotal / pageSize.value));
    if (page.value > maxPage) {
      page.value = maxPage;
      if (allowPageClamp) await load(false);
      return;
    }
    rows.value = pageItems(result);
    total.value = nextTotal;
  } catch (cause) {
    if (current === generation && !isAbortError(cause)) {
      error.value = normalizeApiError(cause).message;
      rows.value = [];
      total.value = 0;
    }
  } finally {
    if (current === generation) {
      busy.value = false;
      requestController = null;
    }
  }
}

const hasStatusFilter = computed(() => Boolean(statusFilter.value));

function state(value: string | undefined) {
  return t(`operations.${value || "unavailable"}`);
}

function deliveryStatusTone(value: string | undefined): "success" | "danger" | "warning" | "info" {
  if (value === "sent") return "success";
  if (value === "failed") return "danger";
  if (value === "sending" || value === "pending" || value === "unknown") return "warning";
  return "info";
}

function clearStatusFilter() {
  changeStatus("");
}

function deliveryFailure(value: string | undefined) {
  if (!value) return "—";
  const key = `operations.error_${value}`;
  const translated = String(t(key));
  return translated === key ? value : translated;
}

function windowDate(value: string) {
  return formatSystemDate(value) || value;
}

function changePage(value: number) {
  page.value = value;
  load();
}

function changePageSize(value: number) {
  pageSize.value = value;
  page.value = 1;
  load();
}

function changeStatus(value: string | undefined) {
  statusFilter.value = value || "";
  page.value = 1;
  load();
}

onMounted(load);

defineExpose({ busy, statusFilter, load, changeStatus });
</script>

<template>
  <div class="settings-maintenance notification-delivery">
    <div class="settings-maintenance__intro">
      <p>{{ t("settings.mailDeliveryDescription") }}</p>
    </div>
    <el-alert v-if="error" :title="t('common.dataLoadFailed')" type="error" show-icon :closable="false">
      <template #default>
        <span>{{ error }}</span>
        <el-button link type="danger" :loading="busy" @click="load()">{{ t("common.retry") }}</el-button>
      </template>
    </el-alert>
    <el-table v-else class="notification-delivery__table" v-loading="busy" :data="rows" table-layout="fixed">
      <template #empty>
        <span v-if="busy">{{ t("common.loadingData") }}</span>
        <el-empty
          v-else
          :image-size="56"
          :description="hasStatusFilter ? t('operations.noMatchingDeliveries') : t('operations.noDeliveries')"
        >
          <el-button v-if="hasStatusFilter" link type="primary" @click="clearStatusFilter">{{ t("common.clearFilters") }}</el-button>
        </el-empty>
      </template>
      <el-table-column :label="t('operations.deliveryType')" min-width="140" show-overflow-tooltip>
        <template #default="{ row }">{{ row.delivery_type === "daily_digest" ? t("operations.dailyDigest") : row.delivery_type }}</template>
      </el-table-column>
      <el-table-column prop="window_date" :label="t('operations.deliveryDate')" width="128">
        <template #default="{ row }"><span class="delivery-tabular">{{ windowDate(row.window_date) }}</span></template>
      </el-table-column>
      <el-table-column :label="t('common.status')" width="144">
        <template #default="{ row }">
          <StatusTag :tone="deliveryStatusTone(row.status)" :label="state(row.status)" />
        </template>
      </el-table-column>
      <el-table-column prop="attempts" :label="t('operations.attempts')" width="96" align="center">
        <template #default="{ row }"><span class="delivery-tabular">{{ row.attempts }}</span></template>
      </el-table-column>
      <el-table-column prop="recipient_count" :label="t('operations.recipientCount')" width="96" align="center">
        <template #default="{ row }"><span class="delivery-tabular">{{ row.recipient_count }}</span></template>
      </el-table-column>
      <el-table-column :label="t('operations.failureReason')" min-width="180" show-overflow-tooltip>
        <template #default="{ row }">{{ deliveryFailure(row.error_code) }}</template>
      </el-table-column>
      <el-table-column :label="t('operations.attemptedAt')" min-width="172">
        <template #default="{ row }"><span class="delivery-tabular">{{ props.context.formatDateTime(row.attempted_at) }}</span></template>
      </el-table-column>
      <el-table-column :label="t('operations.sentAt')" min-width="172">
        <template #default="{ row }"><span class="delivery-tabular">{{ props.context.formatDateTime(row.sent_at) }}</span></template>
      </el-table-column>
    </el-table>
    <PagedTable
      v-if="!error"
      v-model:current-page="page"
      v-model:page-size="pageSize"
      :total="total"
      :page-sizes="[20, 50, 100]"
      @update:current-page="changePage"
      @update:page-size="changePageSize"
    />
  </div>
</template>

<style scoped>
.delivery-tabular {
  font-variant-numeric: tabular-nums;
}
</style>
