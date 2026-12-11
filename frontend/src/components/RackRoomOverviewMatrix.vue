<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { isAbortError } from "../api";
import { rackStatusLabel, rackStatusTone, rackStatusValue } from "../business-enums";
import { normalizeApiError } from "../error-handling";
import { rackContiguousFreeSpans, rackMaxContiguousFreeU } from "../rack-free-slots";
import type { RackSharedContext } from "../page-context";
import type { Rack } from "../types";
import StatusTag from "./StatusTag.vue";

const MAX_OVERVIEW_RACKS = 100;

const props = defineProps<{
  context: RackSharedContext;
  requiredFreeU?: number | null;
  placementRevision: number;
}>();

const emit = defineEmits<{
  "select-rack": [rack: Rack];
}>();

const { t } = useI18n();
const context = props.context;

const loading = ref(false);
const errorMessage = ref("");
const allRacks = ref<Rack[]>([]);
const totalCount = ref(0);
const sortBy = ref<"code" | "utilization" | "free_span">("code");

let loadSequence = 0;
let activeController: AbortController | null = null;
let searchDebounceTimer: ReturnType<typeof setTimeout> | null = null;

function clearSearchDebounce() {
  if (searchDebounceTimer !== null) {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = null;
  }
}

async function loadOverviewRacks() {
  if (!context.can("racks.view")) return;
  clearSearchDebounce();
  const seq = ++loadSequence;
  activeController?.abort();
  const controller = new AbortController();
  activeController = controller;
  loading.value = true;
  errorMessage.value = "";
  try {
    const collected: Rack[] = [];
    let page = 1;
    let total = 0;
    while (collected.length < MAX_OVERVIEW_RACKS) {
      const params = new URLSearchParams({
        page: String(page),
        page_size: "50",
      });
      if (context.selectedDataCenter.value !== null) {
        params.set("room__data_center", String(context.selectedDataCenter.value));
      }
      if (context.selectedRoom.value !== null) {
        params.set("room", String(context.selectedRoom.value));
      }
      if (context.selectedRack.value.trim()) {
        params.set("search", context.selectedRack.value.trim());
      }
      if (context.selectedRackDeviceTypeId.value) {
        params.set("device_type", context.selectedRackDeviceTypeId.value);
      }
      const payload = await context.request<{ results?: Rack[]; count?: number; next?: string | null } | Rack[]>(
        `/racks/?${params.toString()}`,
        { signal: controller.signal },
      );
      if (seq !== loadSequence || controller.signal.aborted) return;
      if (Array.isArray(payload)) {
        collected.push(...payload.slice(0, MAX_OVERVIEW_RACKS - collected.length));
        total = payload.length;
        break;
      }
      const rows = payload.results || [];
      total = typeof payload.count === "number" ? payload.count : collected.length + rows.length;
      collected.push(...rows.slice(0, MAX_OVERVIEW_RACKS - collected.length));
      if (!rows.length || !payload.next || collected.length >= total) break;
      page += 1;
    }
    if (seq !== loadSequence || controller.signal.aborted) return;
    allRacks.value = collected;
    totalCount.value = total;
  } catch (error) {
    if (seq !== loadSequence || controller.signal.aborted || isAbortError(error)) return;
    errorMessage.value = normalizeApiError(error).message || t("rackOverview.loadFailed");
  } finally {
    if (activeController === controller) activeController = null;
    if (seq === loadSequence) loading.value = false;
  }
}

watch(
  [
    () => context.selectedDataCenter.value,
    () => context.selectedRoom.value,
    () => context.selectedRackDeviceTypeId.value,
    () => props.placementRevision,
  ],
  () => {
    void loadOverviewRacks();
  },
  { immediate: true },
);

watch(
  () => context.selectedRack.value,
  (nextValue) => {
    clearSearchDebounce();
    if (!nextValue.trim()) {
      void loadOverviewRacks();
      return;
    }
    searchDebounceTimer = setTimeout(() => {
      searchDebounceTimer = null;
      void loadOverviewRacks();
    }, 250);
  },
);

onBeforeUnmount(() => {
  clearSearchDebounce();
  activeController?.abort();
  activeController = null;
});

const scopeHeading = computed(() => {
  const dcName = context.dataCenters.value.find((d) => d.id === context.selectedDataCenter.value)?.name;
  const roomName = context.roomOptions.value.find((r) => r.id === context.selectedRoom.value)?.name;
  return [dcName, roomName].filter(Boolean).join(" / ") || t("rackOverview.allScope");
});

const summary = computed(() => {
  let totalU = 0;
  let usedU = 0;
  let unrestrictedCount = 0;
  let repairDevices = 0;
  let fitRacks = 0;
  for (const rack of allRacks.value) {
    if (!rack.occupancy_restricted) {
      unrestrictedCount += 1;
      totalU += rack.total_u || 0;
      usedU += context.rackUsedU(rack);
    }
    for (const allocation of rack.allocations || []) {
      if (allocation.status === "repair") repairDevices += 1;
    }
    if (props.requiredFreeU && rackMaxContiguousFreeU(rack) >= props.requiredFreeU) {
      fitRacks += 1;
    }
  }
  const freeU = Math.max(0, totalU - usedU);
  const rate = totalU > 0 ? Math.round((usedU / totalU) * 100) : 0;
  return { totalU, usedU, freeU, rate, unrestrictedCount, repairDevices, fitRacks };
});

function sortRacks(list: Rack[]): Rack[] {
  const copy = [...list];
  if (sortBy.value === "utilization") {
    return copy.sort((a, b) => {
      const rateDiff = context.rackUtilization(b) - context.rackUtilization(a);
      return rateDiff !== 0 ? rateDiff : a.code.localeCompare(b.code);
    });
  }
  if (sortBy.value === "free_span") {
    return copy.sort((a, b) => {
      const spanDiff = rackMaxContiguousFreeU(b) - rackMaxContiguousFreeU(a);
      return spanDiff !== 0 ? spanDiff : a.code.localeCompare(b.code);
    });
  }
  return copy.sort((a, b) => a.code.localeCompare(b.code));
}

const roomGroups = computed(() => {
  const map = new Map<string, { key: string; title: string; racks: Rack[] }>();
  for (const rack of allRacks.value) {
    const title = [rack.data_center_name, rack.server_room_name].filter(Boolean).join(" / ") || t("rack.unlinkedLocation");
    const key = `${rack.room || title}`;
    const existing = map.get(key);
    if (existing) {
      existing.racks.push(rack);
    } else {
      map.set(key, { key, title, racks: [rack] });
    }
  }
  return Array.from(map.values()).map((group) => ({
    ...group,
    racks: sortRacks(group.racks),
  }));
});

const showGroupHeadings = computed(() => roomGroups.value.length > 1);

function rackFitsTarget(rack: Rack): boolean {
  if (!props.requiredFreeU) return true;
  return rackMaxContiguousFreeU(rack) >= props.requiredFreeU;
}

function rackMatchingSpans(rack: Rack) {
  if (!props.requiredFreeU) return [];
  return rackContiguousFreeSpans(rack, props.requiredFreeU);
}

function rackRepairCount(rack: Rack) {
  return (rack.allocations || []).filter((item) => item.status === "repair").length;
}

function activeReservations(rack: Rack) {
  return (rack.reservations || []).filter((item) => !item.status || item.status === "active");
}

function gridRowStyle(rack: Rack, startU: number, endU: number, color?: string | null) {
  const totalU = Math.max(1, rack.total_u || 1);
  const clampedStart = Math.max(1, Math.min(totalU, startU));
  const clampedEnd = Math.max(clampedStart, Math.min(totalU, endU));
  const units = clampedEnd - clampedStart + 1;
  return {
    gridRow: `${totalU - clampedEnd + 1} / span ${units}`,
    ...(color ? { "--mini-device-color": color } : {}),
  };
}

function isNonActiveRack(rack: Rack) {
  return rackStatusValue(rack.status, rack.is_active) !== "in_use";
}
</script>

<template>
  <el-card class="rack-overview-matrix-card" shadow="never">
    <template #header>
      <div class="rack-matrix-header">
        <div class="rack-matrix-header__summary">
          <strong>{{ scopeHeading }}</strong>
          <span class="rack-matrix-metric">{{ t('rackOverview.rackCount', { count: allRacks.length }) }}</span>
          <template v-if="summary.unrestrictedCount > 0">
            <span class="rack-matrix-metric">{{ t('rackOverview.capacitySummary', { used: summary.usedU, total: summary.totalU, rate: summary.rate }) }}</span>
            <span class="rack-matrix-metric">{{ t('rackOverview.freeTotal', { free: summary.freeU }) }}</span>
          </template>
          <span
            v-if="requiredFreeU"
            class="rack-free-status"
            :class="summary.fitRacks > 0 ? 'rack-free-status--ok' : 'rack-free-status--empty'"
          >
            {{ t('rackOverview.fitRacksCount', { count: summary.fitRacks, u: requiredFreeU }) }}
          </span>
          <span v-if="summary.repairDevices > 0" class="rack-matrix-repair-pill">
            <span class="rack-matrix-repair-dot" aria-hidden="true" />
            {{ t('rackOverview.repairDevicesCount', { count: summary.repairDevices }) }}
          </span>
        </div>
        <div class="rack-matrix-header__controls">
          <el-select
            v-model="sortBy"
            size="small"
            class="rack-matrix-sort"
            :aria-label="t('rackOverview.sortLabel')"
          >
            <el-option value="code" :label="t('rackOverview.sortCode')" />
            <el-option value="utilization" :label="t('rackOverview.sortUtilization')" />
            <el-option value="free_span" :label="t('rackOverview.sortFreeSpan')" />
          </el-select>
        </div>
      </div>
    </template>

    <div class="rack-matrix-body">
      <el-alert
        v-if="totalCount > allRacks.length && allRacks.length > 0"
        type="info"
        show-icon
        :closable="false"
        :title="t('rackOverview.moreRacksTruncated', { shown: allRacks.length, total: totalCount })"
      />

      <el-alert
        v-if="errorMessage"
        type="error"
        show-icon
        :closable="false"
        :title="t('rackOverview.loadFailed')"
      >
        <template #default>
          <span>{{ errorMessage }}</span>
          <el-button link type="danger" :loading="loading" @click="loadOverviewRacks">{{ t('common.retry') }}</el-button>
        </template>
      </el-alert>

      <el-skeleton v-else-if="loading && !allRacks.length" :rows="6" animated />

      <div v-else-if="!allRacks.length" class="rack-matrix-empty">
        <el-empty :image-size="56" :description="t('rackOverview.emptyTitle')">
          <el-button v-if="context.hasRackFilters.value" link type="primary" @click="context.resetRackFilters">
            {{ t('common.clearFilters') }}
          </el-button>
        </el-empty>
      </div>

      <div v-else class="rack-matrix-scroll" v-loading="loading">
        <section
          v-for="group in roomGroups"
          :key="group.key"
          class="rack-matrix-group"
        >
          <header v-if="showGroupHeadings" class="rack-matrix-group__header">
            <strong>{{ group.title }}</strong>
            <span>{{ t('rackOverview.rackCount', { count: group.racks.length }) }}</span>
          </header>

          <div class="rack-matrix-grid">
            <button
              v-for="rack in group.racks"
              :key="rack.id"
              type="button"
              class="rack-mini-card"
              :class="{
                'is-focused': context.focusedRack.value?.id === rack.id,
                'is-dimmed': Boolean(requiredFreeU) && !rackFitsTarget(rack),
                'is-fit': Boolean(requiredFreeU) && rackFitsTarget(rack),
              }"
              :aria-label="t('rackOverview.clickToInspect', { code: rack.code })"
              @click="emit('select-rack', rack)"
            >
              <div class="rack-mini-card__head">
                <strong class="rack-mini-card__code" :title="rack.code">{{ rack.code }}</strong>
                <div class="rack-mini-card__badges">
                  <span
                    v-if="rackRepairCount(rack) > 0"
                    class="rack-matrix-repair-dot"
                    :title="t('rackOverview.repairDevicesCount', { count: rackRepairCount(rack) })"
                  />
                  <span v-if="requiredFreeU && rackFitsTarget(rack)" class="rack-list-row__fit-badge">
                    {{ t('rack.freeSpaceFitBadge', { u: requiredFreeU }) }}
                  </span>
                  <StatusTag
                    v-else-if="isNonActiveRack(rack)"
                    size="small"
                    :tone="rackStatusTone(rack.status, rack.is_active)"
                    :label="rackStatusLabel(rack.status, rack.is_active)"
                  />
                </div>
              </div>

              <div class="rack-mini-cabinet" :aria-hidden="true">
                <div v-if="rack.occupancy_restricted" class="rack-mini-cabinet__restricted">
                  <span>{{ t('rackOverview.restrictedOccupancy') }}</span>
                </div>
                <div
                  v-else
                  class="rack-mini-cabinet__slots"
                  :style="{ gridTemplateRows: `repeat(${Math.max(1, rack.total_u || 1)}, minmax(0, 1fr))` }"
                >
                  <div
                    v-for="span in rackMatchingSpans(rack)"
                    :key="`free-${span.start_u}-${span.end_u}`"
                    class="rack-mini-cabinet__free-span"
                    :style="gridRowStyle(rack, span.start_u, span.end_u)"
                    :title="`U${span.start_u}–U${span.end_u} (${span.units}U)`"
                  />
                  <div
                    v-for="res in activeReservations(rack)"
                    :key="`res-${res.id}`"
                    class="rack-mini-cabinet__reservation"
                    :style="gridRowStyle(rack, res.start_u, res.end_u)"
                    :title="`${t('rackReserve.active')} U${res.start_u}–U${res.end_u}`"
                  />
                  <div
                    v-for="alloc in rack.allocations || []"
                    :key="`alloc-${alloc.asset}`"
                    class="rack-mini-cabinet__device"
                    :class="{
                      'is-repair': alloc.status === 'repair',
                      'is-retired': alloc.status === 'retired',
                    }"
                    :style="gridRowStyle(rack, alloc.start_u, alloc.end_u, alloc.device_type_color || '#64748b')"
                    :title="`U${alloc.start_u}–U${alloc.end_u} · ${alloc.asset_name || alloc.asset_no}`"
                  />
                </div>
              </div>

              <div class="rack-mini-card__foot">
                <template v-if="rack.occupancy_restricted">
                  <span class="rack-mini-card__usage">{{ rack.total_u }} U</span>
                </template>
                <template v-else>
                  <div class="rack-mini-card__bar">
                    <span
                      :style="{
                        width: `${Math.min(100, context.rackUtilization(rack))}%`,
                        backgroundColor: context.rackUtilizationColor(rack),
                      }"
                    />
                  </div>
                  <div class="rack-mini-card__stats">
                    <span>{{ context.rackUsedU(rack) }}/{{ rack.total_u }}U · {{ context.rackUtilization(rack) }}%</span>
                    <span>{{ t('rackOverview.maxContiguous', { u: rackMaxContiguousFreeU(rack) }) }}</span>
                  </div>
                </template>
              </div>
            </button>
          </div>
        </section>
      </div>
    </div>
  </el-card>
</template>
