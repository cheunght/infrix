<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ArrowDown, ArrowUp, QuestionFilled } from "@element-plus/icons-vue";
import { isAbortError } from "../api";
import { normalizeApiError } from "../error-handling";
import type { RequestFn } from "../page-context";
import { currencySymbol } from "../system-settings";
import type { RepairAnalyticsSummary } from "../types";

const props = defineProps<{
  request: RequestFn;
  keyword: string;
  status: string;
  start: string;
  end: string;
  refreshToken: number;
}>();

const emit = defineEmits<{
  "filter-model": [term: string];
}>();

const { t } = useI18n();
const summary = ref<RepairAnalyticsSummary | null>(null);
const loading = ref(false);
const summaryError = ref("");
const detailsExpanded = ref(false);
let controller: AbortController | null = null;
let reqSeq = 0;

async function loadSummary() {
  const seq = ++reqSeq;
  controller?.abort();
  const nextController = new AbortController();
  controller = nextController;
  loading.value = true;
  summaryError.value = "";

  try {
    const params = new URLSearchParams();
    if (props.keyword.trim()) params.set("search", props.keyword.trim());
    if (props.status) params.set("is_closed", props.status);
    if (props.start) params.set("start", props.start);
    if (props.end) params.set("end", props.end);
    const query = params.toString();
    const url = query ? `/fault-events/summary/?${query}` : "/fault-events/summary/";
    const data = await props.request<RepairAnalyticsSummary>(url, { signal: nextController.signal });
    if (seq !== reqSeq || nextController.signal.aborted) return;
    summary.value = data && Array.isArray(data.top_models) && Array.isArray(data.monthly_trend) ? data : null;
  } catch (error) {
    if (seq !== reqSeq || isAbortError(error)) return;
    summary.value = null;
    summaryError.value = normalizeApiError(error).message || t("repairAnalytics.loadFailed");
  } finally {
    if (seq === reqSeq) {
      loading.value = false;
      if (controller === nextController) controller = null;
    }
  }
}

watch(
  () => [props.keyword, props.status, props.start, props.end, props.refreshToken] as const,
  () => {
    void loadSummary();
  },
  { immediate: true },
);

onBeforeUnmount(() => {
  controller?.abort();
});

function formatMoney(raw: string | null | undefined): string {
  if (raw === null || raw === undefined || raw === "") return "—";
  const num = Number(raw);
  if (Number.isNaN(num)) return "—";
  return `${currencySymbol()}${num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

const mttrText = computed(() => {
  const hours = summary.value?.avg_mttr_hours;
  if (hours === null || hours === undefined) return "—";
  if (hours >= 48) {
    return t("repairAnalytics.mttrDays", { value: (hours / 24).toFixed(1) });
  }
  return t("repairAnalytics.mttrHours", { value: hours.toFixed(1) });
});

const hasDetails = computed(() =>
  Boolean(summary.value && (summary.value.top_models.length || summary.value.monthly_trend.length)),
);

const shouldRender = computed(() =>
  Boolean(summaryError.value || (summary.value && summary.value.total_faults > 0)),
);

const maxModelFaults = computed(() => {
  const items = summary.value?.top_models || [];
  return Math.max(1, ...items.map((item) => item.fault_count));
});

const maxMonthFaults = computed(() => {
  const items = summary.value?.monthly_trend || [];
  return Math.max(1, ...items.map((item) => item.fault_count));
});
</script>

<template>
  <section v-if="shouldRender" class="repair-summary-strip" :aria-busy="loading">
    <el-alert
      v-if="summaryError"
      type="warning"
      show-icon
      :closable="false"
      :title="summaryError"
      class="repair-summary-strip__alert"
    >
      <template #default>
        <el-button link type="primary" :loading="loading" @click="loadSummary">{{ t('common.retry') }}</el-button>
      </template>
    </el-alert>

    <template v-else-if="summary">
      <div class="repair-summary-strip__row">
        <div class="repair-summary-strip__metrics">
          <span class="repair-summary-metric">
            <span class="repair-summary-metric__label">{{ t('repairAnalytics.totalFaults') }}</span>
            <strong>{{ summary.total_faults }}</strong>
            <span class="repair-summary-metric__meta">({{ t('repairAnalytics.faultBreakdown', { open: summary.open_faults, closed: summary.closed_faults }) }})</span>
          </span>
          <span class="repair-summary-divider" aria-hidden="true" />
          <span class="repair-summary-metric">
            <span class="repair-summary-metric__label">{{ t('repairAnalytics.totalCost') }}</span>
            <strong>{{ formatMoney(summary.total_cost) }}</strong>
            <span v-if="summary.avg_cost" class="repair-summary-metric__meta">({{ t('repairAnalytics.avgCost', { value: formatMoney(summary.avg_cost) }) }})</span>
          </span>
          <span class="repair-summary-divider" aria-hidden="true" />
          <span class="repair-summary-metric">
            <span class="repair-summary-metric__label repair-summary-metric__label--tip">
              {{ t('repairAnalytics.avgMttr') }}
              <el-tooltip :content="t('repairAnalytics.mttrTooltip')" placement="top">
                <el-icon class="repair-summary-metric__tip-icon" :aria-label="t('repairAnalytics.mttrTooltip')"><QuestionFilled /></el-icon>
              </el-tooltip>
            </span>
            <strong>{{ mttrText }}</strong>
          </span>
          <span class="repair-summary-divider" aria-hidden="true" />
          <span class="repair-summary-metric">
            <span class="repair-summary-metric__label">{{ t('repairAnalytics.partsConsumed') }}</span>
            <strong>{{ summary.total_part_usages }}</strong>
          </span>
        </div>

        <el-button
          v-if="hasDetails"
          link
          type="primary"
          size="small"
          @click="detailsExpanded = !detailsExpanded"
        >
          {{ detailsExpanded ? t('repairAnalytics.collapse') : t('repairAnalytics.expandDetails') }}
          <el-icon class="el-icon--right"><ArrowUp v-if="detailsExpanded" /><ArrowDown v-else /></el-icon>
        </el-button>
      </div>

      <div v-if="detailsExpanded && hasDetails" class="repair-summary-details">
        <div v-if="summary.top_models.length" class="repair-summary-details__col">
          <div class="repair-summary-details__heading">
            <strong>{{ t('repairAnalytics.topModelsTitle') }}</strong>
            <span>{{ t('repairAnalytics.topModelsHint') }}</span>
          </div>
          <div class="repair-model-list">
            <button
              v-for="item in summary.top_models"
              :key="item.label"
              type="button"
              class="repair-model-row"
              :disabled="!item.search_term"
              @click="item.search_term && emit('filter-model', item.search_term)"
            >
              <div class="repair-model-row__meta">
                <span class="repair-model-row__name">{{ item.label }}</span>
                <span class="repair-model-row__stats">
                  <strong>{{ t('repairAnalytics.faultCountShort', { count: item.fault_count }) }}</strong>
                  <template v-if="Number(item.total_cost) > 0"> · {{ formatMoney(item.total_cost) }}</template>
                </span>
              </div>
              <el-progress
                :percentage="Math.round((item.fault_count / maxModelFaults) * 100)"
                :stroke-width="5"
                :show-text="false"
              />
            </button>
          </div>
        </div>

        <div v-if="summary.monthly_trend.length" class="repair-summary-details__col">
          <div class="repair-summary-details__heading">
            <strong>{{ t('repairAnalytics.monthlyTrendTitle') }}</strong>
            <span>{{ t('repairAnalytics.monthlyTrendHint') }}</span>
          </div>
          <div class="repair-trend-bars">
            <div v-for="item in summary.monthly_trend" :key="item.month" class="repair-trend-col">
              <span class="repair-trend-col__count">{{ item.fault_count }}</span>
              <div class="repair-trend-col__track">
                <div
                  class="repair-trend-col__fill"
                  :style="{ height: `${Math.max(12, Math.round((item.fault_count / maxMonthFaults) * 100))}%` }"
                  :title="`${item.month}: ${item.fault_count} (${formatMoney(item.total_cost)})`"
                />
              </div>
              <span class="repair-trend-col__month">{{ item.month.slice(2) }}</span>
              <span class="repair-trend-col__cost">{{ Number(item.total_cost) > 0 ? formatMoney(item.total_cost) : '—' }}</span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.repair-summary-strip {
  margin-bottom: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

.repair-summary-strip__alert {
  margin-bottom: 4px;
}

.repair-summary-strip__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
}

.repair-summary-strip__metrics {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 12px;
  font-size: var(--font-size-xs);
}

.repair-summary-metric {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  color: var(--el-text-color-secondary);
}

.repair-summary-metric strong {
  font-size: var(--font-size-base);
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.repair-summary-metric__label--tip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}

.repair-summary-metric__tip-icon {
  cursor: help;
  color: var(--el-text-color-placeholder);
}

.repair-summary-metric__meta {
  color: var(--el-text-color-secondary);
}

.repair-summary-divider {
  width: 1px;
  height: 12px;
  background: var(--el-border-color-light);
}

.repair-summary-details {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
  gap: 20px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--el-border-color-lighter);
}

.repair-summary-details__col {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.repair-summary-details__heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.repair-summary-details__heading strong {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.repair-summary-details__heading span {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.repair-model-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.repair-model-row {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 4px 6px;
  margin: -4px -6px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.15s ease;
}

.repair-model-row:hover:not(:disabled) {
  background: var(--el-fill-color-light);
}

.repair-model-row:disabled {
  cursor: default;
}

.repair-model-row__meta {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  font-size: var(--font-size-xs);
}

.repair-model-row__name {
  color: var(--el-text-color-primary);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.repair-model-row__stats {
  flex-shrink: 0;
  color: var(--el-text-color-secondary);
}

.repair-model-row__stats strong {
  color: var(--el-text-color-primary);
}

.repair-trend-bars {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(48px, 1fr));
  gap: 8px;
  align-items: end;
  min-height: 96px;
}

.repair-trend-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
}

.repair-trend-col__count {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.repair-trend-col__track {
  width: 22px;
  height: 54px;
  display: flex;
  align-items: flex-end;
  justify-content: center;
  background: var(--el-fill-color-light);
  border-radius: var(--radius-sm);
  overflow: hidden;
}

.repair-trend-col__fill {
  width: 100%;
  background: var(--el-color-primary);
  border-radius: var(--radius-sm) var(--radius-sm) 0 0;
  transition: height 0.2s ease;
}

.repair-trend-col__month {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.repair-trend-col__cost {
  font-size: 11px;
  color: var(--el-text-color-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 100%;
}

@media (max-width: 900px) {
  .repair-summary-details {
    grid-template-columns: 1fr;
  }

  .repair-summary-divider {
    display: none;
  }
}
</style>
