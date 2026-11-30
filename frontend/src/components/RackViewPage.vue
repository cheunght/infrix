<script setup lang="ts">
import { computed, provide, ref, watch } from "vue";
import { provideRackHints } from "../composables/useRackHints";
import { useRoute, useRouter } from "vue-router";
import { useRackOperations, RackOperationsKey } from "../composables/useRackOperations";
import { useRackReservations, RackReservationsKey } from "../composables/useRackReservations";
import RackReservationDialog from "./RackReservationDialog.vue";
import RackOperationDialogs from "./RackOperationDialogs.vue";
import RackComparisonPanel from "./RackComparisonPanel.vue";
import RackCapacityPlanner from "./RackCapacityPlanner.vue";
import { useRackCapacityPlanning } from "../composables/useRackCapacityPlanning";
import { useRackComparison, RACK_COMPARE_LIMIT } from "../composables/useRackComparison";
import { useI18n } from "vue-i18n";
import { ArrowDown } from "@element-plus/icons-vue";
import StatusTag from "./StatusTag.vue";
import RackAssetInspector from "./RackAssetInspector.vue";
import RackDetailPanel from "./RackDetailPanel.vue";
import RackFormDialog from "./RackFormDialog.vue";
import RackLayoutCanvas from "./RackLayoutCanvas.vue";
import RackListPanel from "./RackListPanel.vue";
import LocationManagementPage from "./LocationManagementPage.vue";
import SearchField from "./SearchField.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import SearchableSelect, { type SearchableSelectOption, type SearchableSelectValue } from "./SearchableSelect.vue";
import type { DataCenter, Rack, RackStatus, ServerRoom } from "../types";
import type { RackSharedContext } from "../page-context";
import { rackStatusLabel, rackStatusTone, rackStatusValue } from "../business-enums";
import { rackContiguousFreeSpans } from "../rack-free-slots";

const props = defineProps<{ context: RackSharedContext }>();
const { t } = useI18n();
const context = props.context;
const rackHints = provideRackHints();
const route = useRoute();
watch(() => route.fullPath, () => rackHints.hide());
const operations = useRackOperations(context, useRoute(), useRouter());
const reservations = useRackReservations(context, operations.placementRevision);
provide(RackReservationsKey, reservations);
const comparison = useRackComparison(context, useRoute(), useRouter(), operations.placementRevision);
const planningRackIds = computed(() => comparison.invalid.value ? [] : comparison.ids.value.length ? comparison.ids.value : context.focusedRack.value ? [context.focusedRack.value.id] : []);
const planning = useRackCapacityPlanning(context, planningRackIds, operations.placementRevision);
function planningRackLabel(id: number) {
  return comparison.entries.value.find(entry => entry.id === id)?.rack?.code
    || context.visibleRacks.value.find(rack => rack.id === id)?.code || `#${id}`;
}
provide(RackOperationsKey, operations);
const rackSection = context.rackSection;
const serverRooms = context.serverRooms;
const can = context.can;
const dataCenters = context.dataCenters;
const locationSearch = context.locationSearch;
const locationType = context.locationType;
const locationStatus = context.locationStatus;
const locationDataCenter = context.locationDataCenter;
const locationManagementLoading = context.locationManagementLoading;
const selectedDataCenter = context.selectedDataCenter;
const selectedRoom = context.selectedRoom;
const selectedRack = context.selectedRack;
const roomOptions = context.roomOptions;
const rackListLoading = context.rackListLoading;
const rackListError = context.rackListError;
const rackDetailOpen = context.rackDetailOpen;
const deletingRackId = context.deletingRackId;
const updatingRackId = context.updatingRackId;
const exportingRackLayout = context.exportingRackLayout;
const rackUsedU = context.rackUsedU;
const rackUtilization = context.rackUtilization;
const rackUtilizationColor = context.rackUtilizationColor;

function mapDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const center = item as unknown as DataCenter;
  return { value: center.id, label: center.name, secondary: center.address || "", data: center };
}

function mapLocationDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const center = item as unknown as DataCenter;
  return { value: String(center.id), label: center.name, secondary: center.address || "", data: center };
}

function mapRoom(item: Record<string, unknown>): SearchableSelectOption {
  const room = item as unknown as ServerRoom;
  return { value: room.id, label: room.name, secondary: room.data_center_name || "", data: room };
}

const selectedLocationDataCenterOption = computed<SearchableSelectOption | null>(() => {
  const center = dataCenters.value.find((item) => String(item.id) === String(locationDataCenter.value));
  return center ? mapLocationDataCenter(center as unknown as Record<string, unknown>) : null;
});
const selectedViewDataCenterOption = computed<SearchableSelectOption | null>(() => {
  const center = dataCenters.value.find((item) => item.id === selectedDataCenter.value);
  return center ? mapDataCenter(center as unknown as Record<string, unknown>) : null;
});
const selectedViewRoomOption = computed<SearchableSelectOption | null>(() => {
  const room = roomOptions.value.find((item) => item.id === selectedRoom.value);
  return room ? mapRoom(room as unknown as Record<string, unknown>) : null;
});

const rooms = computed<ServerRoom[]>(() => serverRooms.value || []);

const viewRoom = computed(() =>
  rooms.value.find((room) => room.id === context.selectedRoom.value)
    || (context.focusedRack.value
      ? rooms.value.find((room) => room.id === context.focusedRack.value?.room)
      : null)
    || null,
);
const currentRack = context.focusedRack;
const canvasScaleKey = "infrix.rack.canvasScale";
function readCanvasScale(): "fit" | "comfort" {
  try {
    return localStorage.getItem(canvasScaleKey) === "comfort" ? "comfort" : "fit";
  } catch {
    return "fit";
  }
}
const canvasScale = ref<"fit" | "comfort">(readCanvasScale());
function setCanvasScale(mode: "fit" | "comfort") {
  canvasScale.value = mode;
  try {
    localStorage.setItem(canvasScaleKey, mode);
  } catch {
    // Keep session preference even if storage is unavailable.
  }
}

const canvasHighlightFilter = ref("");
const freeSlotTargetU = ref<number | null>(null);
const freeSlotOptions = [1, 2, 4, 6, 8];
watch(() => currentRack.value?.id, () => {
  canvasHighlightFilter.value = "";
});

const currentRackFreeSpanCount = computed(() =>
  currentRack.value && freeSlotTargetU.value
    ? rackContiguousFreeSpans(currentRack.value, freeSlotTargetU.value).length
    : 0,
);

const canvasLegendItems = computed(() => {
  const allocations = currentRack.value?.allocations || [];
  const counts = new Map<string, { key: string; label: string; color: string; count: number }>();
  for (const allocation of allocations) {
    const label = allocation.device_type_name || t("rack.unclassified");
    const key = `type:${label}`;
    const existing = counts.get(key);
    if (existing) {
      existing.count += 1;
    } else {
      counts.set(key, {
        key,
        label,
        color: allocation.device_type_color || "#64748b",
        count: 1,
      });
    }
  }
  return Array.from(counts.values());
});

const canvasRepairCount = computed(() =>
  (currentRack.value?.allocations || []).filter((item) => item.status === "repair").length,
);

function toggleCanvasHighlight(key: string) {
  canvasHighlightFilter.value = canvasHighlightFilter.value === key ? "" : key;
}

const canMountCurrentRack = computed(() => Boolean(
  can("assets.view") &&
  can("assets.manage") &&
  currentRack.value &&
  rackStatusCode(currentRack.value) === "in_use",
));
const currentRackHasAssets = computed(() => Boolean(
  currentRack.value?.assets_count || currentRack.value?.allocations?.length || currentRack.value?.reservations?.length,
));

const rackDeleteHint = computed(() => t(currentRack.value?.reservations?.length ? "rackReserve.deleteHint" : "rack.rackOccupiedDeleteHint"));

function rackStatusCode(rack: Rack): RackStatus {
  return rackStatusValue(rack.status, rack.is_active);
}

function rackStatusActionLabel(rack: Rack) {
  return rackStatusCode(rack) === "disabled" ? t("status.active") : t("status.inactive");
}

function rackStatusAction(rack: Rack): RackStatus {
  return rackStatusCode(rack) === "disabled" ? "in_use" : "disabled";
}

function rackReservationAction(rack: Rack): RackStatus {
  return rackStatusCode(rack) === "reserved" ? "in_use" : "reserved";
}

function rackReservationActionLabel(rack: Rack) {
  return rackStatusCode(rack) === "reserved" ? t("rack.setInUse") : t("rack.setReserved");
}

function rackLocationLabel(rack: Rack | null) {
  return [rack?.data_center_name, rack?.server_room_name].filter(Boolean).join(" / ") || t("rack.unlinkedLocation");
}

function optionId(value: SearchableSelectValue | SearchableSelectValue[] | null | undefined): number | null {
  const selected = Array.isArray(value) ? value[0] : value;
  if (selected === null || selected === undefined || selected === "") return null;
  const parsed = Number(selected);
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
}

function changeViewRoom(value: SearchableSelectValue | SearchableSelectValue[] | null | undefined) {
  const roomId = optionId(value);
  context.selectedRoom.value = roomId;
  context.selectedRack.value = "";
  context.selectedRackDeviceTypeId.value = "";
  context.focusedRackId.value = null;
  context.rackPage.value = 1;
  context.changeRoomFilter();
}

function changeViewDataCenter(value: SearchableSelectValue | SearchableSelectValue[] | null | undefined) {
  const dataCenterId = optionId(value);
  if (context.selectedDataCenter.value === dataCenterId) return;
  context.selectedDataCenter.value = dataCenterId;
  context.changeDataCenter();
}

function updateCurrentRackStatus() {
  const rack = currentRack.value;
  if (!rack || !can("racks.manage")) return;
  void context.updateRackStatus(rack, rackStatusAction(rack));
}

function updateCurrentRackReservation() {
  const rack = currentRack.value;
  if (!rack || !can("racks.manage")) return;
  void context.updateRackStatus(rack, rackReservationAction(rack));
}

function deleteCurrentRack() {
  const rack = currentRack.value;
  if (!rack || !can("racks.manage") || currentRackHasAssets.value) return;
  void context.deleteRack(rack);
}
</script>

<template>
  <div class="infrix-page racks-page">
    <PageContainer class="racks-module-page">
      <template #toolbar>
        <PageToolbar :class="{ 'rack-view-toolbar': rackSection === 'view' }">
          <template v-if="rackSection === 'locations'" #search>
            <SearchField
              v-model="locationSearch"
              :loading="locationManagementLoading"
              :placeholder="t('location.listSearchPlaceholder')"
              :aria-label="t('location.listSearchPlaceholder')"
              @search="context.changeLocationSearch"
            />
          </template>
          <template v-else #search>
            <SearchField
              v-model="selectedRack"
              :placeholder="t('rack.listSearchPlaceholder')"
              :aria-label="t('rack.listSearchPlaceholder')"
              @search="context.changeRackFilter"
            />
          </template>
          <template v-if="rackSection === 'locations'" #filters>
            <div class="page-toolbar__filter-group">
              <el-select
                v-model="locationType"
                class="toolbar-filter--sm"
                :placeholder="t('location.allTypes')"
                :aria-label="t('common.type')"
                clearable
                @change="context.changeLocationType"
              >
                <el-option :label="t('location.dataCenter')" value="data-center" />
                <el-option :label="t('location.room')" value="room" />
              </el-select>
              <SearchableSelect v-model="locationDataCenter" class="toolbar-filter--lg" :request="context.request" endpoint="/data-centers/" :map-option="mapLocationDataCenter" :selected-option="selectedLocationDataCenterOption" :base-query="{ is_active: 'all' }" :placeholder="t('location.dataCenter')" :aria-label="t('location.dataCenter')" clearable @select="context.changeLocationDataCenter" />
              <el-select
                v-model="locationStatus"
                class="toolbar-filter--sm"
                :placeholder="t('location.allStatuses')"
                :aria-label="t('common.status')"
                clearable
                @change="context.changeLocationStatus"
              >
                <el-option :label="t('status.active')" value="active" />
                <el-option :label="t('status.inactive')" value="inactive" />
              </el-select>
            </div>
          </template>
          <template v-else-if="rackSection === 'view'" #filters>
            <div class="page-toolbar__filter-group">
              <SearchableSelect :model-value="selectedDataCenter" class="toolbar-filter--lg" :request="context.request" endpoint="/data-centers/" :map-option="mapDataCenter" :selected-option="selectedViewDataCenterOption" :base-query="{ is_active: true }" :placeholder="t('location.dataCenter')" :aria-label="t('location.dataCenter')" clearable @update:model-value="changeViewDataCenter" />
              <SearchableSelect :model-value="selectedRoom" class="toolbar-filter--md" :request="context.request" endpoint="/server-rooms/" :map-option="mapRoom" :selected-option="selectedViewRoomOption" :base-query="{ data_center: selectedDataCenter, is_active: true }" :placeholder="t('location.room')" :aria-label="t('location.room')" clearable @update:model-value="changeViewRoom" />
              <el-select
                v-model="freeSlotTargetU"
                class="toolbar-filter--sm"
                clearable
                :placeholder="t('rack.findFreeSpace')"
                :aria-label="t('rack.findFreeSpace')"
              >
                <el-option
                  v-for="u in freeSlotOptions"
                  :key="u"
                  :label="t('rack.freeSpaceOption', { u })"
                  :value="u"
                />
              </el-select>
            </div>
          </template>
          <template v-if="rackSection === 'view' && (can('racks.view') || comparison.selecting.value || can('assets.view') || can('racks.export'))" #actions>
            <el-button v-if="comparison.selecting.value" :disabled="comparison.leaving.value || comparison.coolingDown.value" @click="comparison.exit">{{ t('rackCompare.exit') }}</el-button>
            <el-button v-else-if="can('racks.view')" @click="comparison.enter">{{ t('rackCompare.title') }}</el-button>
            <el-button v-if="can('assets.view')" @click="operations.openSearch">{{ t('rackOps.findAsset') }}</el-button>
            <el-dropdown trigger="click">
              <el-button :loading="exportingRackLayout">{{ t('rack.tools') }}<el-icon class="el-icon--right"><ArrowDown /></el-icon></el-button>
              <template #dropdown><el-dropdown-menu>
                <el-dropdown-item :disabled="!planningRackIds.length" @click="planning.open">{{ t('rackPlan.title') }}</el-dropdown-item>
                <el-dropdown-item v-if="can('racks.export')" :disabled="exportingRackLayout" @click="context.exportRackLayout">{{ t(exportingRackLayout ? 'rack.exportingLayout' : 'rack.exportLayout') }}</el-dropdown-item>
              </el-dropdown-menu></template>
            </el-dropdown>
          </template>
          <template v-if="rackSection === 'locations' && can('racks.manage')" #primary>
            <el-button v-if="can('racks.manage') && rackSection === 'locations'" class="page-primary-action" type="primary" @click="context.openDataCenterModal()">
              {{ t('location.createDataCenter') }}
            </el-button>
          </template>
        </PageToolbar>
      </template>

      <PageContent v-if="rackSection === 'locations'" surface>
        <LocationManagementPage :context="context" />
      </PageContent>

      <PageContent v-else min-height="0">
        <el-alert v-if="comparison.exitError.value" :title="comparison.exitError.value" type="warning" :closable="false" />
        <el-alert v-if="comparison.invalid.value" :title="t('rackCompare.invalid')" type="warning" :closable="false" />
        <el-alert v-if="operations.locateError.value" :title="operations.locateError.value" type="warning" :closable="false" />
        <el-alert v-if="operations.locatedAsset.value && !operations.locatedAsset.value.rack_allocation" :title="`${operations.locatedAsset.value.asset_no} · ${operations.mountedLocation(operations.locatedAsset.value)}`" type="info" :closable="false">
          <el-button v-if="can('assets.manage') && operations.locatedAsset.value.status !== 'retired'" link type="primary" @click="operations.open('mount', operations.locatedAsset.value)">{{ t('rackOps.mount') }}</el-button>
        </el-alert>
        <section
          class="resource-workspace resource-workspace--rack"
          :class="{ 'resource-workspace--compare': comparison.active.value }"
          :aria-label="t('rack.locationWorkspace')"
        >
          <RackListPanel :context="context" :required-free-u="freeSlotTargetU" :comparison-ids="comparison.selecting.value ? comparison.ids.value : undefined" :comparison-limit="RACK_COMPARE_LIMIT" @compare="comparison.toggle">
            <template v-if="can('racks.manage')" #actions>
              <el-button size="small" type="primary" @click="context.openRackModal()">{{ t('rack.addRack') }}</el-button>
            </template>
            <template v-if="comparison.selecting.value" #comparison>
              <div class="rack-comparison-selection">
                <span>{{ t('rackCompare.selectionHint', { count: comparison.ids.value.length, limit: RACK_COMPARE_LIMIT }) }}</span>
                <el-button v-for="entry in comparison.entries.value" :key="entry.id" size="small" :aria-label="t('rackCompare.remove', { rack: entry.rack?.code || `#${entry.id}` })" @click="comparison.toggle(entry.id)">{{ entry.rack?.code || `#${entry.id}` }} ×</el-button>
                <el-button v-if="comparison.ids.value.length || comparison.invalid.value" link @click="comparison.clear">{{ t('rackCompare.clear') }}</el-button>
              </div>
            </template>
          </RackListPanel>

          <RackComparisonPanel v-if="comparison.active.value" :context="context" :comparison="comparison" :operations="operations" />

          <el-card v-else class="resource-panel resource-detail-panel resource-rack-detail" shadow="never">
            <template #header>
              <div class="resource-detail-header">
                <div class="resource-detail-title">
                  <div class="rack-workspace-identity">
                    <div><strong :title="currentRack?.code">{{ currentRack?.code || t('rack.title') }}</strong><span v-if="currentRack?.name">{{ currentRack.name }}</span><StatusTag v-if="currentRack" size="small" :tone="rackStatusTone(currentRack.status, currentRack.is_active)" :label="rackStatusLabel(currentRack.status, currentRack.is_active)" /></div>
                    <span v-if="currentRack">{{ rackLocationLabel(currentRack) }}</span>
                  </div>
                  <span v-if="!currentRack">{{ t('rack.selectRackHint') }}</span>
                </div>
                <div v-if="currentRack && can('racks.view')" class="resource-detail-actions">
                  <el-button
                    v-if="canMountCurrentRack"
                    size="small"
                    type="primary"
                    :disabled="operations.busy.value"
                    @click="operations.open('mount', null, currentRack)"
                  >{{ t('rackOps.mount') }}</el-button>
                  <el-button size="small" :disabled="currentRack.occupancy_restricted || reservations.busy.value || operations.busy.value" @click="reservations.open(currentRack)">{{ t('rackReserve.title') }}</el-button>
                  <template v-if="can('racks.manage')">
                    <el-button
                      size="small"
                      type="primary"
                      plain
                      :disabled="deletingRackId === currentRack.id || updatingRackId === currentRack.id"
                      @click="context.openRackModal(currentRack, viewRoom || undefined)"
                    >{{ t('common.edit') }}</el-button>
                    <el-dropdown trigger="click">
                      <el-button size="small" :disabled="deletingRackId === currentRack.id || updatingRackId === currentRack.id">{{ t('common.more') }}<el-icon class="el-icon--right"><ArrowDown /></el-icon></el-button>
                      <template #dropdown><el-dropdown-menu>
                        <el-dropdown-item :disabled="deletingRackId === currentRack.id || updatingRackId === currentRack.id || exportingRackLayout" @click="updateCurrentRackStatus">{{ rackStatusActionLabel(currentRack) }}</el-dropdown-item>
                        <el-dropdown-item :disabled="deletingRackId === currentRack.id || updatingRackId === currentRack.id || exportingRackLayout" @click="updateCurrentRackReservation">{{ rackReservationActionLabel(currentRack) }}</el-dropdown-item>
                        <el-dropdown-item :disabled="currentRackHasAssets || deletingRackId === currentRack.id || updatingRackId === currentRack.id || exportingRackLayout" :title="currentRackHasAssets ? rackDeleteHint : undefined" divided @click="deleteCurrentRack">{{ t('common.delete') }}</el-dropdown-item>
                      </el-dropdown-menu></template>
                    </el-dropdown>
                  </template>
                </div>
              </div>
            </template>

            <div class="resource-detail-body">
              <template v-if="rackListLoading && !currentRack">
                <el-skeleton :rows="8" animated />
              </template>
              <div v-else-if="rackListError && !currentRack" class="resource-panel-state resource-panel-error" role="alert">
                <strong>{{ t('rack.rackLoadFailed') }}</strong>
                <span>{{ rackListError }}</span>
                <el-button type="primary" plain @click="context.retryRackView">{{ t('common.retry') }}</el-button>
              </div>
              <div v-else-if="!currentRack" class="resource-panel-empty">
                <el-empty :image-size="56" :description="selectedRoom ? t('rack.noRacksInRoom') : t('rack.selectRoomHint')" />
              </div>
              <template v-else>
                <div class="rack-detail-grid">
                  <div class="rack-detail-grid__canvas">
                    <div class="rack-canvas-shell">
                      <el-alert v-if="currentRack.occupancy_restricted" :title="t('dataScope.occupancyHint')" type="info" :closable="false" />
                      <template v-else>
                        <div class="rack-canvas-controls">
                          <div v-if="canvasLegendItems.length || canvasRepairCount" class="rack-legend" role="group" :aria-label="t('rack.filterByType')">
                            <button
                              v-for="item in canvasLegendItems"
                              :key="item.key"
                              type="button"
                              class="rack-legend__pill"
                              :class="{ 'is-active': canvasHighlightFilter === item.key }"
                              :aria-pressed="canvasHighlightFilter === item.key"
                              @click="toggleCanvasHighlight(item.key)"
                            >
                              <span class="rack-legend__dot" :style="{ backgroundColor: item.color }" aria-hidden="true" />
                              <span>{{ item.label }}</span>
                              <span class="rack-legend__count">{{ item.count }}</span>
                            </button>
                            <button
                              v-if="canvasRepairCount > 0"
                              type="button"
                              class="rack-legend__pill rack-legend__pill--repair"
                              :class="{ 'is-active': canvasHighlightFilter === 'repair' }"
                              :aria-pressed="canvasHighlightFilter === 'repair'"
                              @click="toggleCanvasHighlight('repair')"
                            >
                              <span class="rack-legend__dot rack-legend__dot--repair" aria-hidden="true" />
                              <span>{{ t('rack.repairingCount') }}</span>
                              <span class="rack-legend__count">{{ canvasRepairCount }}</span>
                            </button>
                          </div>
                          <div
                            v-if="freeSlotTargetU"
                            class="rack-free-status"
                            :class="currentRackFreeSpanCount > 0 ? 'rack-free-status--ok' : 'rack-free-status--empty'"
                            role="status"
                          >
                            <span>
                              {{
                                currentRackFreeSpanCount > 0
                                  ? t('rack.freeSpaceMatchedSpans', { count: currentRackFreeSpanCount, u: freeSlotTargetU })
                                  : t('rack.freeSpaceNoneInRack', { u: freeSlotTargetU })
                              }}
                            </span>
                            <button
                              type="button"
                              class="rack-free-status__clear"
                              :aria-label="t('common.clearFilters')"
                              @click="freeSlotTargetU = null"
                            >×</button>
                          </div>
                          <div class="rack-scale-toggle" role="group" :aria-label="t('rack.canvasScale')">
                            <button
                              type="button"
                              class="rack-scale-toggle__btn"
                              :class="{ 'is-active': canvasScale === 'fit' }"
                              :aria-pressed="canvasScale === 'fit'"
                              @click="setCanvasScale('fit')"
                            >{{ t('rack.scaleFit') }}</button>
                            <button
                              type="button"
                              class="rack-scale-toggle__btn"
                              :class="{ 'is-active': canvasScale === 'comfort' }"
                              :aria-pressed="canvasScale === 'comfort'"
                              @click="setCanvasScale('comfort')"
                            >{{ t('rack.scaleComfort') }}</button>
                          </div>
                        </div>
                        <RackLayoutCanvas
                          :context="context"
                          appearance="cabinet"
                          :fit-to-height="canvasScale === 'fit'"
                          :highlight-filter="canvasHighlightFilter"
                          :required-free-u="freeSlotTargetU"
                        />
                      </template>
                    </div>
                  </div>
                  <div class="rack-detail-grid__side">
                    <RackAssetInspector :context="context" back-to-overview />
                    <RackDetailPanel
                      v-show="!rackDetailOpen"
                      :rack="currentRack"
                      :can-view-assets="can('assets.view')"
                      :selected-asset-id="context.detailAsset.value?.id"
                      @select-asset="operations.locate"
                      :used-u="rackUsedU(currentRack)"
                      :utilization="rackUtilization(currentRack)"
                      :utilization-color="rackUtilizationColor(currentRack)"
                    />
                  </div>
                </div>
              </template>
            </div>
          </el-card>
        </section>
      </PageContent>
    </PageContainer>

    <RackReservationDialog :manager="reservations" :operations="operations" :context="context" />
    <RackFormDialog :context="context" />
    <RackOperationDialogs :context="context" :operations="operations" />
    <RackCapacityPlanner :planning="planning" :rack-ids="planningRackIds" :rack-label="planningRackLabel" />
  </div>
</template>
