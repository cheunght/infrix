<script setup lang="ts">
import { computed, ref } from "vue";
import type { TableInstance, TableColumnCtx } from "element-plus";
import { useI18n } from "vue-i18n";
import {
  CircleCheck,
  CircleClose,
  Delete,
  Edit,
  FolderAdd,
  Grid,
  OfficeBuilding,
} from "@element-plus/icons-vue";
import ActiveFilterBar, { type ActiveFilterChip } from "./ActiveFilterBar.vue";
import ResourceState from "./ResourceState.vue";
import SearchField from "./SearchField.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";
import StatusTag from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import type { DataCenter, ServerRoom } from "../types";
import type { LocationManagementContext } from "../page-context";

const props = defineProps<{ context: LocationManagementContext }>();
const { t } = useI18n();
const context = props.context;
const dataCenters = context.dataCenters;
const serverRooms = context.serverRooms;
const facilitySummary = context.facilitySummary;
const can = context.can;
const locationSearch = context.locationSearch;
const locationType = context.locationType;
const locationStatus = context.locationStatus;
const locationDataCenter = context.locationDataCenter;
const locationManagementLoading = context.locationManagementLoading;
const locationManagementError = context.locationManagementError;
const dataCenterActionId = context.dataCenterActionId;
const updatingRoomId = context.updatingRoomId;

function mapLocationDataCenter(item: Record<string, unknown>): SearchableSelectOption {
  const center = item as unknown as DataCenter;
  return { value: String(center.id), label: center.name, secondary: center.address || "", data: center };
}

const selectedLocationDataCenterOption = computed<SearchableSelectOption | null>(() => {
  const center = dataCenters.value.find((item) => String(item.id) === String(locationDataCenter.value));
  return center ? mapLocationDataCenter(center as unknown as Record<string, unknown>) : null;
});

type LocationNodeType = "data-center" | "room";
type LocationTreeRow = {
  key: string;
  id: number;
  nodeType: LocationNodeType;
  name: string;
  address?: string;
  data_center?: number;
  data_center_name?: string;
  is_active: boolean;
  rooms_count?: number;
  racks_count?: number;
  assets_count?: number | null;
  total_u?: number;
  used_u?: number;
  children?: LocationTreeRow[];
};

const treeProps = { children: "children" };
const locationTable = ref<TableInstance>();
const allExpanded = ref(true);

function toggleLocationRow(row: LocationTreeRow, column: TableColumnCtx<LocationTreeRow>, event: MouseEvent) {
  if (!row.children?.length || column?.columnKey === "actions") return;
  if (event.target instanceof Element && event.target.closest(".el-table__expand-icon, button, a, input")) return;
  locationTable.value?.toggleRowExpansion(row);
}

function locationRowClass({ row }: { row: LocationTreeRow }) {
  const classes = [row.nodeType === "data-center" ? "location-row--center" : "location-row--room"];
  if (row.children?.length) classes.push("location-row--expandable");
  return classes.join(" ");
}

const roomCapacityById = computed(() => new Map(
  (facilitySummary.value?.rooms || []).map((room) => [
    room.id,
    {
      total: room.total_u == null ? undefined : Number(room.total_u),
      used: room.used_u == null ? undefined : Number(room.used_u),
    },
  ]),
));

const locationRows = computed<LocationTreeRow[]>(() => {
  const search = locationSearch.value.trim().toLocaleLowerCase();
  const roomsByDataCenter = new Map<number, ServerRoom[]>();
  for (const room of serverRooms.value) {
    const rows = roomsByDataCenter.get(room.data_center) || [];
    rows.push(room);
    roomsByDataCenter.set(room.data_center, rows);
  }

  const matchesText = (values: Array<string | undefined>) =>
    !search || values.some((value) => String(value || "").toLocaleLowerCase().includes(search));
  const matchesStatus = (isActive: boolean) =>
    !locationStatus.value || (locationStatus.value === "active" ? isActive : !isActive);

  return dataCenters.value.flatMap((center) => {
    if (locationDataCenter.value && String(center.id) !== locationDataCenter.value) return [];
    const centerMatchesText = matchesText([center.name, center.address]);
    const centerMatchesStatus = matchesStatus(center.is_active);
    const availableRooms = (roomsByDataCenter.get(center.id) || []).filter((room) => matchesStatus(room.is_active));
    const matchingRooms = availableRooms.filter((room) => matchesText([room.name, room.data_center_name]));
    const visibleRooms = centerMatchesText ? availableRooms : matchingRooms;

    if (locationType.value === "data-center" && (!centerMatchesText || !centerMatchesStatus)) return [];
    if (locationType.value === "room" && !visibleRooms.length) return [];
    if (!locationType.value && !((centerMatchesText && centerMatchesStatus) || matchingRooms.length)) return [];

    const children = locationType.value === "data-center"
      ? undefined
      : visibleRooms.map((room): LocationTreeRow => {
          const capacity = roomCapacityById.value.get(room.id);
          return {
            key: `room:${room.id}`,
            id: room.id,
            nodeType: "room",
            name: room.name,
            data_center: room.data_center,
            data_center_name: room.data_center_name,
            is_active: room.is_active,
            racks_count: room.racks_count,
            assets_count: room.assets_count,
            ...(capacity?.total == null ? {} : { total_u: capacity.total }),
            ...(capacity?.used == null ? {} : { used_u: capacity.used }),
          };
        });

    return [{
      key: `data-center:${center.id}`,
      id: center.id,
      nodeType: "data-center",
      name: center.name,
      address: center.address,
      is_active: center.is_active,
      rooms_count: center.rooms_count,
      assets_count: center.assets_count,
      ...(children?.length ? { children } : {}),
    }];
  });
});

const hasExpandableCenters = computed(() =>
  locationRows.value.some((row) => Boolean(row.children?.length)),
);

function toggleAllExpansion() {
  const next = !allExpanded.value;
  allExpanded.value = next;
  for (const row of locationRows.value) {
    if (row.children?.length) {
      locationTable.value?.toggleRowExpansion(row, next);
    }
  }
}

const hasLocationFilters = computed(() => Boolean(
  locationSearch.value.trim() ||
  locationType.value ||
  locationStatus.value ||
  locationDataCenter.value,
));

const activeLocationFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (locationType.value) {
    chips.push({
      key: "type",
      label: `${t("common.type")}: ${locationType.value === "data-center" ? t("location.dataCenter") : t("location.room")}`,
    });
  }
  if (locationDataCenter.value) {
    chips.push({
      key: "dataCenter",
      label: `${t("location.dataCenter")}: ${selectedLocationDataCenterOption.value?.label || locationDataCenter.value}`,
    });
  }
  if (locationStatus.value) {
    chips.push({
      key: "status",
      label: `${t("common.status")}: ${locationStatus.value === "active" ? t("status.active") : t("status.inactive")}`,
    });
  }
  return chips;
});

function removeLocationFilterChip(key: string) {
  if (key === "type") void context.changeLocationType("");
  else if (key === "dataCenter") {
    locationDataCenter.value = "";
    void context.changeLocationDataCenter();
  } else if (key === "status") void context.changeLocationStatus("");
}

const emptyDescription = computed(() =>
  hasLocationFilters.value ? t("location.noMatchingLocations") : t("location.noLocations"),
);

function locationAssetCount(row: LocationTreeRow) {
  return row.assets_count == null ? t("dataScope.notAuthorized") : row.assets_count;
}

function roomUtilizationPercent(row: LocationTreeRow): number | null {
  if (row.nodeType !== "room" || facilitySummary.value?.capacity_restricted) return null;
  if (!row.is_active || !row.total_u || row.used_u == null) return null;
  return Math.min(100, Math.max(0, Math.round((row.used_u / row.total_u) * 1000) / 10));
}

function roomUtilizationTone(pct: number): "danger" | "warning" | "primary" {
  if (pct >= 85) return "danger";
  if (pct >= 70) return "warning";
  return "primary";
}

function locationCapacity(row: LocationTreeRow) {
  if (row.nodeType === "data-center") return t("location.roomsCount", { count: row.rooms_count ?? 0 });
  if (facilitySummary.value?.capacity_restricted) return t("dataScope.notAuthorized");
  if (!row.is_active || row.total_u == null || row.used_u == null) {
    return row.racks_count != null ? t("location.racksCount", { count: row.racks_count }) : "—";
  }
  return `${row.used_u}/${row.total_u} U`;
}

function roomHasAssociations(row: LocationTreeRow) {
  return Boolean(row.racks_count || row.assets_count);
}

function dataCenterHasAssociations(row: LocationTreeRow) {
  return Boolean(row.rooms_count || row.assets_count);
}

function findDataCenter(row: LocationTreeRow) {
  return dataCenters.value.find((center) => center.id === row.id) || null;
}

function findRoom(row: LocationTreeRow) {
  return serverRooms.value.find((room) => room.id === row.id) || null;
}

function handleDataCenterCommand(row: LocationTreeRow, command: string) {
  const center = findDataCenter(row);
  if (!center) return;
  if (command === "new-room") {
    context.openRoomModal(undefined, center.id);
  } else if (command === "enable" || command === "disable") {
    void context.updateDataCenterStatus(center, command === "enable");
  } else if (command === "delete" && !dataCenterHasAssociations(row)) {
    void context.deleteDataCenter(center);
  }
}

function handleRoomCommand(row: LocationTreeRow, command: string) {
  const room = findRoom(row);
  if (!room) return;
  if (command === "view-racks") {
    context.openRackSection("view", {
      data_center: String(room.data_center),
      room: String(room.id),
    });
  } else if (command === "edit") {
    context.openRoomModal(room);
  } else if (command === "enable" || command === "disable") {
    void context.updateRoomStatus(room, command === "enable");
  } else if (command === "delete" && !roomHasAssociations(row)) {
    void context.deleteRoom(room);
  }
}
</script>

<template>
  <div class="infrix-page racks-page">
    <PageContainer class="racks-module-page">
      <template #toolbar>
        <PageToolbar>
          <template #search>
            <SearchField
              v-model="locationSearch"
              :loading="locationManagementLoading"
              :placeholder="t('location.listSearchPlaceholder')"
              :aria-label="t('location.listSearchPlaceholder')"
              @search="context.changeLocationSearch"
            />
          </template>
          <template #filters>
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
              <SearchableSelect
                v-model="locationDataCenter"
                class="toolbar-filter--md"
                :request="context.request"
                endpoint="/data-centers/"
                :map-option="mapLocationDataCenter"
                :selected-option="selectedLocationDataCenterOption"
                :base-query="{ is_active: 'all' }"
                :placeholder="t('location.dataCenter')"
                :aria-label="t('location.dataCenter')"
                clearable
                @select="context.changeLocationDataCenter"
              />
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
          <template #actions>
            <el-button v-if="hasExpandableCenters" text @click="toggleAllExpansion">
              {{ allExpanded ? t('location.collapseAll') : t('location.expandAll') }}
            </el-button>
            <el-button
              v-if="can('racks.manage') && dataCenters.length > 0"
              :icon="FolderAdd"
              @click="context.openRoomModal()"
            >
              {{ t('location.createRoom') }}
            </el-button>
          </template>
          <template v-if="can('racks.manage')" #primary>
            <el-button class="page-primary-action" type="primary" @click="context.openDataCenterModal()">
              {{ t('location.createDataCenter') }}
            </el-button>
          </template>
        </PageToolbar>
      </template>

      <PageContent surface>
        <section class="location-management-workspace" :aria-label="t('location.title')">
          <ActiveFilterBar
            :chips="activeLocationFilterChips"
            @remove="removeLocationFilterChip"
            @clear="context.resetLocationFilters()"
          />
          <ResourceState
            :error="locationManagementError"
            @retry="context.retryLocationManagement"
          >
            <el-table
              ref="locationTable"
              class="location-management-table"
              v-loading="locationManagementLoading"
              :data="locationRows"
              row-key="key"
              :tree-props="treeProps"
              default-expand-all
              :row-class-name="locationRowClass"
              @row-click="toggleLocationRow"
            >
              <template #empty>
                <span v-if="locationManagementLoading">{{ t('common.loadingData') }}</span>
                <el-empty v-else :image-size="56" :description="emptyDescription">
                  <el-button v-if="hasLocationFilters" link type="primary" @click="context.resetLocationFilters">{{ t('common.clearFilters') }}</el-button>
                  <el-button v-else-if="can('racks.manage')" type="primary" size="small" @click="context.openDataCenterModal()">{{ t('location.createDataCenter') }}</el-button>
                </el-empty>
              </template>
              <el-table-column :label="t('common.name')" min-width="165">
                <template #default="{ row }">
                  <span class="location-node-name" :class="{ 'is-center': row.nodeType === 'data-center' }">
                    <el-icon class="location-node-name__icon" aria-hidden="true">
                      <OfficeBuilding v-if="row.nodeType === 'data-center'" />
                      <Grid v-else />
                    </el-icon>
                    <span class="location-node-name__text">{{ row.name }}</span>
                  </span>
                </template>
              </el-table-column>
              <el-table-column :label="t('common.type')" width="106">
                <template #default="{ row }">
                  <el-tag
                    size="small"
                    :type="row.nodeType === 'data-center' ? undefined : 'info'"
                    :effect="row.nodeType === 'data-center' ? 'light' : 'plain'"
                  >
                    {{ row.nodeType === "data-center" ? t('location.dataCenter') : t('location.room') }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column :label="`${t('common.location')} / ${t('common.address')}`" min-width="130" show-overflow-tooltip>
                <template #default="{ row }">
                  <span class="location-management-location">
                    {{ row.nodeType === "data-center" ? (row.address || "—") : (row.data_center_name || "—") }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column :label="t('location.capacityOverview')" min-width="160">
                <template #default="{ row }">
                  <div v-if="row.nodeType === 'room'" class="location-capacity-cell">
                    <div class="location-capacity-cell__meta">
                      <span v-if="row.racks_count != null">{{ t('location.racksCount', { count: row.racks_count }) }}</span>
                      <span v-if="row.racks_count != null && row.total_u != null && !facilitySummary?.capacity_restricted" aria-hidden="true">·</span>
                      <strong v-if="row.total_u != null && row.used_u != null && !facilitySummary?.capacity_restricted">{{ locationCapacity(row) }}</strong>
                      <span v-else-if="facilitySummary?.capacity_restricted">{{ t('dataScope.notAuthorized') }}</span>
                      <span v-if="roomUtilizationPercent(row) !== null" class="location-capacity-cell__pct">
                        ({{ roomUtilizationPercent(row)!.toFixed(0) }}%)
                      </span>
                    </div>
                    <div v-if="roomUtilizationPercent(row) !== null" class="location-capacity-bar" aria-hidden="true">
                      <span
                        class="location-capacity-bar__fill"
                        :class="`is-${roomUtilizationTone(roomUtilizationPercent(row)!)}`"
                        :style="{ width: `${roomUtilizationPercent(row)}%` }"
                      />
                    </div>
                  </div>
                  <span v-else class="location-center-rooms">{{ locationCapacity(row) }}</span>
                </template>
              </el-table-column>
              <el-table-column :label="t('location.assetCount')" width="82" align="center">
                <template #default="{ row }">{{ locationAssetCount(row) }}</template>
              </el-table-column>
              <el-table-column :label="t('common.status')" width="92" align="center">
                <template #default="{ row }">
                  <StatusTag size="small" :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" />
                </template>
              </el-table-column>
              <el-table-column :label="t('common.operation')" column-key="actions" width="152" fixed="right">
                <template #default="{ row }">
                  <div class="ep-table-actions" @click.stop>
                    <template v-if="row.nodeType === 'data-center'">
                      <template v-if="can('racks.manage')">
                        <el-button-group>
                          <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" :disabled="dataCenterActionId === row.id" @click="context.openDataCenterModal(findDataCenter(row) || undefined)" />
                          <TableIconButton :icon="FolderAdd" :label="t('location.createRoom')" :disabled="dataCenterActionId === row.id" @click="handleDataCenterCommand(row, 'new-room')" />
                          <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" :disabled="dataCenterActionId === row.id" @click="handleDataCenterCommand(row, row.is_active ? 'disable' : 'enable')" />
                          <TableIconButton
                            :icon="Delete"
                            :label="dataCenterHasAssociations(row) ? t('facility.dataCenterHasAssociations') : t('common.delete')"
                            type="danger"
                            :disabled="dataCenterActionId === row.id || dataCenterHasAssociations(row)"
                            @click="handleDataCenterCommand(row, 'delete')"
                          />
                        </el-button-group>
                      </template>
                      <span v-else>—</span>
                    </template>
                    <template v-else>
                      <el-button-group>
                        <TableIconButton :icon="Grid" :label="t('location.viewRacks')" type="primary" :disabled="updatingRoomId === row.id" @click="handleRoomCommand(row, 'view-racks')" />
                        <template v-if="can('racks.manage')">
                          <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" :disabled="updatingRoomId === row.id" @click="handleRoomCommand(row, 'edit')" />
                          <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" :disabled="updatingRoomId === row.id" @click="handleRoomCommand(row, row.is_active ? 'disable' : 'enable')" />
                          <TableIconButton
                            :icon="Delete"
                            :label="roomHasAssociations(row) ? t('facility.roomHasAssociations') : t('common.delete')"
                            type="danger"
                            :disabled="updatingRoomId === row.id || roomHasAssociations(row)"
                            @click="handleRoomCommand(row, 'delete')"
                          />
                        </template>
                      </el-button-group>
                    </template>
                  </div>
                </template>
              </el-table-column>
            </el-table>
          </ResourceState>
        </section>
      </PageContent>
    </PageContainer>
  </div>
</template>

<style scoped>
.location-node-name {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  color: var(--el-text-color-regular);
}

.location-node-name.is-center {
  color: var(--el-text-color-primary);
  font-weight: 600;
}

.location-node-name__icon {
  flex: 0 0 auto;
  color: var(--el-text-color-secondary);
}

.location-node-name.is-center .location-node-name__icon {
  color: var(--el-color-primary);
}

.location-node-name__text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.location-center-rooms {
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
}

.location-capacity-cell {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.location-capacity-cell__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 5px;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
  line-height: 18px;
}

.location-capacity-cell__meta strong {
  color: var(--el-text-color-primary);
  font-weight: 500;
}

.location-capacity-cell__pct {
  color: var(--el-text-color-placeholder);
}

.location-capacity-bar {
  height: 4px;
  max-width: 150px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--el-border-color-lighter);
}

.location-capacity-bar__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--el-color-primary);
  transition: width 0.2s ease;
}

.location-capacity-bar__fill.is-warning {
  background: var(--el-color-warning);
}

.location-capacity-bar__fill.is-danger {
  background: var(--el-color-danger);
}

:deep(.location-row--center) {
  background: var(--el-fill-color-lighter);
}
</style>
