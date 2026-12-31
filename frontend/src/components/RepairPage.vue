<script setup lang="ts">
import { computed, ref, useId, watch } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import { Download, Tools, View } from "@element-plus/icons-vue";
import PagedTable from "./PagedTable.vue";
import SearchField from "./SearchField.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageTabs, { pageTabPanelAttrs, type PageTabItem } from "./page/PageTabs.vue";
import PageToolbar from "./page/PageToolbar.vue";
import ActiveFilterBar, { type ActiveFilterChip } from "./ActiveFilterBar.vue";
import StatusTag from "./StatusTag.vue";
import ResourceState from "./ResourceState.vue";
import TableIconButton from "./TableIconButton.vue";
import RepairAnalyticsStrip from "./RepairAnalyticsStrip.vue";
import WarrantyManagementPanel from "./WarrantyManagementPanel.vue";
import ServiceContractPanel from "./ServiceContractPanel.vue";
import SupplierLedgerPanel from "./SupplierLedgerPanel.vue";
import { statusTone } from "../status";
import type { FaultEvent } from "../types";
import type { RepairContext } from "../page-context";
import { currencySymbol, formatSystemDateTime, systemDatePickerFormat } from "../system-settings";

type RepairTab = "faults" | "warranty" | "contracts" | "suppliers";

const props = defineProps<{ context: RepairContext }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const panelId = useId();
const context = props.context;
const {
  repairListLoading,
  repairListError,
  repairKeyword,
  searchRepairs,
  repairStatus,
  repairStart,
  repairEnd,
  onRepairStatusChange,
  onRepairDateChange,
  resetRepairFilters,
  retryRepairList,
  exportRepairs,
  exportingRepairs,
  can,
  openFaultModal,
  openAssetDetail,
  repairRows,
  openRepairModal,
  repairPage,
  repairPageSize,
  repairCount,
  changeRepairPage,
  changeRepairPageSize,
} = context;

const canViewFaults = computed(() => can("faults.view"));
const canViewWarranty = computed(() => can("assets.view"));

const activeTab = computed<RepairTab>(() => {
  if (route.query.tab === "warranty" && canViewWarranty.value) return "warranty";
  if (route.query.tab === "contracts" && canViewWarranty.value) return "contracts";
  if (route.query.tab === "suppliers" && canViewWarranty.value) return "suppliers";
  if (route.query.tab === "faults" && canViewFaults.value) return "faults";
  if (canViewFaults.value) return "faults";
  return "warranty";
});

const repairTabs = computed<PageTabItem[]>(() => {
  const items: PageTabItem[] = [];
  if (canViewFaults.value) items.push({ value: "faults", label: t("repair.tabFaults") });
  if (canViewWarranty.value) items.push({ value: "warranty", label: t("repair.tabWarranty") });
  if (canViewWarranty.value) items.push({ value: "contracts", label: t("repair.tabContracts") });
  if (canViewWarranty.value) items.push({ value: "suppliers", label: t("repair.tabSuppliers") });
  return items;
});

function selectTab(value: string) {
  if (value !== "faults" && value !== "warranty" && value !== "contracts" && value !== "suppliers") return;
  if (value === activeTab.value) return;
  const nextQuery: Record<string, string> = { tab: value };
  void router.push({ name: "repairs", query: nextQuery });
}

const hasRepairFilters = computed(() => Boolean(
  repairKeyword.value.trim() || repairStatus.value || repairStart.value || repairEnd.value,
));

const activeRepairFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (repairKeyword.value.trim()) {
    chips.push({ key: "keyword", label: `${t("common.search")}: ${repairKeyword.value.trim()}` });
  }
  if (repairStatus.value) {
    chips.push({
      key: "status",
      label: `${t("common.status")}: ${repairStatus.value === "true" ? t("status.closed") : t("status.open")}`,
    });
  }
  if (repairStart.value || repairEnd.value) {
    chips.push({
      key: "date",
      label: `${t("common.time")}: ${repairStart.value || "..."} ~ ${repairEnd.value || "..."}`,
    });
  }
  return chips;
});

function removeRepairFilterChip(key: string) {
  if (key === "keyword") {
    repairKeyword.value = "";
    void searchRepairs();
  } else if (key === "status") {
    repairStatus.value = "";
    void onRepairStatusChange();
  } else if (key === "date") {
    repairStart.value = "";
    repairEnd.value = "";
    void onRepairDateChange();
  }
}

const dateDisplayFormat = computed(() => systemDatePickerFormat());
const repairDateRange = computed<[string, string] | null>({
  get() {
    if (!repairStart.value && !repairEnd.value) return null;
    return [repairStart.value, repairEnd.value];
  },
  set(value) {
    repairStart.value = value?.[0] || "";
    repairEnd.value = value?.[1] || "";
    void onRepairDateChange();
  },
});

const analyticsKeyword = ref(repairKeyword.value.trim());
const analyticsStatus = ref(repairStatus.value);
const analyticsStart = ref(repairStart.value);
const analyticsEnd = ref(repairEnd.value);
const analyticsRefreshToken = ref(0);

watch(
  () => repairListLoading.value,
  (isLoading, wasLoading) => {
    if (wasLoading && !isLoading) {
      analyticsKeyword.value = repairKeyword.value.trim();
      analyticsStatus.value = repairStatus.value;
      analyticsStart.value = repairStart.value;
      analyticsEnd.value = repairEnd.value;
      analyticsRefreshToken.value += 1;
    }
  },
);

function handleModelFilter(term: string) {
  repairKeyword.value = term;
  void searchRepairs();
}

function faultSummary(fault: FaultEvent): string {
  return fault.reason?.trim() || fault.description?.trim() || t("repair.noDescription");
}

function formatRepairDateTime(value: string | null | undefined): string {
  if (!value) return t("common.notAvailable");
  return formatSystemDateTime(value) || t("common.notAvailable");
}

function formatRepairCost(fault: FaultEvent): string {
  const cost = fault.repair?.cost;
  return cost ? `${currencySymbol()}${cost}` : t("common.notAvailable");
}

function repairStage(fault: FaultEvent) {
  if (fault.repair?.finished_at) {
    return { label: t("status.completed"), tone: statusTone("completed") };
  }
  if (fault.repair) {
    return { label: t("status.repair"), tone: statusTone("repair") };
  }
  return { label: t("repair.start"), tone: statusTone("pending") };
}

function repairActionLabel(fault: FaultEvent): string {
  if (!can("faults.manage")) return t("common.details");
  if (fault.is_closed) return t("repair.viewResult");
  return fault.repair ? t("repair.process") : t("repair.start");
}

function repairActionIcon(fault: FaultEvent) {
  if (!can("faults.manage")) return View;
  return fault.is_closed ? View : Tools;
}
</script>

<template>
  <PageContainer class="infrix-page repair-page" :tab-panel="pageTabPanelAttrs(panelId, activeTab)">
    <template v-if="repairTabs.length > 1" #subnav>
      <PageTabs
        :model-value="activeTab"
        :items="repairTabs"
        :panel-id="panelId"
        @update:model-value="selectTab"
      />
    </template>

    <PageContainer v-if="activeTab === 'faults' && canViewFaults">
      <template #toolbar>
        <PageToolbar>
          <template #search>
            <SearchField
              v-model="repairKeyword"
              :placeholder="t('repair.listSearchPlaceholder')"
              :aria-label="t('repair.listSearchPlaceholder')"
              @search="searchRepairs"
            />
          </template>
          <template #filters>
            <div class="page-toolbar__filter-group">
              <el-select
                v-model="repairStatus"
                class="toolbar-filter--sm"
                :placeholder="t('common.all') + t('common.status')"
                clearable
                @change="onRepairStatusChange"
              >
                <el-option :label="t('status.open')" value="false" />
                <el-option :label="t('status.closed')" value="true" />
              </el-select>
              <el-date-picker
                v-model="repairDateRange"
                type="daterange"
                value-format="YYYY-MM-DD"
                :format="dateDisplayFormat"
                :start-placeholder="t('repair.dateRangeStart')"
                :end-placeholder="t('repair.dateRangeEnd')"
                class="toolbar-filter--lg repair-date-range"
                clearable
              />
            </div>
          </template>
          <template v-if="can('faults.export')" #actions>
            <el-button
              v-if="can('faults.export')"
              :icon="Download"
              :aria-label="t('asset.exportData')"
              :loading="exportingRepairs"
              :disabled="exportingRepairs"
              @click="exportRepairs"
            >{{ t('asset.exportData') }}</el-button>
          </template>
          <template v-if="can('faults.manage')" #primary>
            <el-button v-if="can('faults.manage')" class="page-primary-action" type="primary" @click="openFaultModal()">
              {{ t('repair.addFault') }}
            </el-button>
          </template>
        </PageToolbar>
      </template>

      <PageContent surface>
        <RepairAnalyticsStrip
          :request="context.request"
          :keyword="analyticsKeyword"
          :status="analyticsStatus"
          :start="analyticsStart"
          :end="analyticsEnd"
          :refresh-token="analyticsRefreshToken"
          @filter-model="handleModelFilter"
        />

        <ActiveFilterBar
          :chips="activeRepairFilterChips"
          @remove="removeRepairFilterChip"
          @clear="resetRepairFilters"
        />

        <ResourceState :error="repairListError && !repairRows.length ? repairListError : ''" @retry="retryRepairList">
          <template #error="{ error }">
            <el-alert :title="t('repair.faultLoadFailed')" :description="error" type="error" show-icon :closable="false" />
            <el-button link type="primary" @click="retryRepairList">{{ t('common.retry') }}</el-button>
          </template>
          <PagedTable
            v-model:current-page="repairPage"
            v-model:page-size="repairPageSize"
            :total="repairCount"
            @update:current-page="changeRepairPage"
            @update:page-size="changeRepairPageSize"
          >
            <el-alert
              v-if="repairListError && repairRows.length"
              class="repair-list-alert"
              type="error"
              show-icon
              :closable="false"
              :title="t('repair.faultLoadFailed')"
            >
              <template #default>
                <span>{{ repairListError }}</span>
                <el-button link type="danger" @click="retryRepairList">{{ t('common.retry') }}</el-button>
              </template>
            </el-alert>
            <el-table class="repair-table" v-loading="repairListLoading" :data="repairRows" table-layout="fixed">
              <template #empty>
                <span v-if="repairListLoading">{{ t('common.loadingData') }}</span>
                <el-empty v-else :image-size="56" :description="hasRepairFilters ? t('repair.noMatching') : t('repair.noFaults')">
                  <el-button v-if="hasRepairFilters" link type="primary" @click="resetRepairFilters">{{ t('common.clearFilters') }}</el-button>
                  <el-button v-else-if="can('faults.manage')" type="primary" size="small" @click="openFaultModal()">{{ t('repair.addFault') }}</el-button>
                </el-empty>
              </template>
              <el-table-column :label="t('repair.fault')" min-width="165" show-overflow-tooltip>
                <template #default="{ row }">
                  <el-button link type="primary" class="repair-fault-link" :aria-label="t('repair.viewFaultAria', { summary: faultSummary(row) })" @click="openRepairModal(row)">
                    <span>{{ faultSummary(row) }}</span>
                  </el-button>
                </template>
              </el-table-column>
              <el-table-column :label="t('repair.asset')" min-width="140" show-overflow-tooltip>
                <template #default="{ row }">
                  <el-button link class="repair-asset-link" @click="openAssetDetail(row.asset)">
                    <span>{{ row.asset_no }} · {{ row.asset_name }}</span>
                  </el-button>
                </template>
              </el-table-column>
              <el-table-column :label="t('common.status')" width="92">
                <template #default="{ row }">
                  <StatusTag :tone="statusTone(row.is_closed ? 'completed' : 'repair')" :label="row.is_closed ? t('status.closed') : t('status.open')" />
                </template>
              </el-table-column>
              <el-table-column :label="t('repair.occurredAt')" width="156">
                <template #default="{ row }"><span class="repair-tabular">{{ formatRepairDateTime(row.occurred_at) }}</span></template>
              </el-table-column>
              <el-table-column :label="t('repair.repairStatus')" width="156">
                <template #default="{ row }">
                  <StatusTag :tone="repairStage(row).tone" :label="repairStage(row).label" />
                </template>
              </el-table-column>
              <el-table-column :label="t('repair.cost')" width="104" align="right">
                <template #default="{ row }"><span class="repair-tabular">{{ formatRepairCost(row) }}</span></template>
              </el-table-column>
              <el-table-column v-if="can('faults.view')" :label="t('common.operation')" fixed="right" width="72">
                <template #default="{ row }">
                  <div class="ep-table-actions">
                    <el-button-group>
                      <TableIconButton
                        :icon="repairActionIcon(row)"
                        :label="repairActionLabel(row)"
                        type="primary"
                        @click="openRepairModal(row)"
                      />
                    </el-button-group>
                  </div>
                </template>
              </el-table-column>
            </el-table>
          </PagedTable>
        </ResourceState>
      </PageContent>
    </PageContainer>

    <WarrantyManagementPanel
      v-else-if="activeTab === 'warranty' && canViewWarranty"
      :can="can"
      :request="context.request"
      :open-asset-detail="openAssetDetail"
    />

    <ServiceContractPanel
      v-else-if="activeTab === 'contracts' && canViewWarranty"
      :can="can"
      :request="context.request"
      :download-file="context.downloadFile"
      :open-asset-detail="openAssetDetail"
    />

    <SupplierLedgerPanel
      v-else-if="activeTab === 'suppliers' && canViewWarranty"
      :can="can"
      :request="context.request"
    />
  </PageContainer>
</template>

<style scoped>
.repair-tabular {
  font-variant-numeric: tabular-nums;
}
</style>

<style scoped>
.repair-date-range {
  width: 240px;
}
</style>
