<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { isAbortError } from "../api";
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
let controller: AbortController | null = null;
let reqSeq = 0;

async function loadSummary() {
  const seq = ++reqSeq;
  controller?.abort();
  const nextController = new AbortController();
  controller = nextController;
  loading.value = true;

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
  <section class="repair-analytics" :aria-busy="loading">
    <div class="repair-analytics__kpis">
      <div class="repair-kpi">
        <span class="repair-kpi__label">{{ t('repairAnalytics.totalFaults') }}</span>
        <strong class="repair-kpi__value">{{ summary ? summary.total_faults : '—' }}</strong>
        <span class="repair-kpi__sub">
          {{
            summary
              ? t('repairAnalytics.faultBreakdown', { open: summary.open_faults, closed: summary.closed_faults })
              : '—'
          }}
        </span>
      </div>
      <div class="repair-kpi">
        <span class="repair-kpi__label">{{ t('repairAnalytics.totalCost') }}</span>
        <strong class="repair-kpi__value">{{ summary ? formatMoney(summary.total_cost) : '—' }}</strong>
        <span class="repair-kpi__sub">
          {{
            summary?.avg_cost
              ? t('repairAnalytics.avgCost', { value: formatMoney(summary.avg_cost) })
              : t('repairAnalytics.noCostRecorded')
          }}
        </span>
      </div>
      <div class="repair-kpi">
        <span class="repair-kpi__label">{{ t('repairAnalytics.avgMttr') }}</span>
        <strong class="repair-kpi__value">{{ mttrText }}</strong>
        <span class="repair-kpi__sub">
          {{ summary ? t('repairAnalytics.roundsSummary', { rounds: summary.total_rounds }) : '—' }}
        </span>
      </div>
      <div class="repair-kpi">
        <span class="repair-kpi__label">{{ t('repairAnalytics.partsConsumed') }}</span>
        <strong class="repair-kpi__value">{{ summary ? summary.total_part_usages : '—' }}</strong>
        <span class="repair-kpi__sub">
          {{ summary ? t('repairAnalytics.pricedRounds', { count: summary.priced_rounds }) : '—' }}
        </span>
      </div>
    </div>

    <div v-if="summary && (summary.top_models.length || summary.monthly_trend.length)" class="repair-analytics__panels">
      <div v-if="summary.top_models.length" class="repair-analytics__card">
        <div class="repair-analytics__heading">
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
              :stroke-width="6"
              :show-text="false"
            />
          </button>
        </div>
      </div>

      <div v-if="summary.monthly_trend.length" class="repair-analytics__card">
        <div class="repair-analytics__heading">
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
  </section>
</template>

<style scoped>
.repair-analytics {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-bottom: 14px;
}

.repair-analytics__kpis {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.repair-kpi {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--radius-md);
  background: var(--el-bg-color);
}

.repair-kpi__label {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.repair-kpi__value {
  font-size: var(--font-size-lg);
  font-weight: 700;
  color: var(--el-text-color-primary);
  line-height: 1.25;
}

.repair-kpi__sub {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.repair-analytics__panels {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  gap: 12px;
}

.repair-analytics__card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--radius-md);
  background: var(--el-bg-color);
}

.repair-analytics__heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.repair-analytics__heading strong {
  font-size: var(--font-size-base);
  color: var(--el-text-color-primary);
}

.repair-analytics__heading span {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.repair-model-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.repair-model-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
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
  grid-template-columns: repeat(auto-fit, minmax(52px, 1fr));
  gap: 8px;
  align-items: end;
  flex: 1;
  min-height: 112px;
}

.repair-trend-col {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.repair-trend-col__count {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.repair-trend-col__track {
  width: 24px;
  height: 64px;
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

@media (max-width: 960px) {
  .repair-analytics__kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .repair-analytics__panels {
    grid-template-columns: 1fr;
  }
}
</style>
