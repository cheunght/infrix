<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import {
  ArrowRight,
  CircleCheckFilled,
  Clock,
  DataAnalysis,
  DocumentChecked,
  Guide,
  Key,
  Monitor,
  OfficeBuilding,
  Plus,
  Refresh,
  Timer,
  Upload,
  Warning,
} from "@element-plus/icons-vue";
import DashboardDonut from "./DashboardDonut.vue";
import "../dashboard.css";
import type {
  DashboardAlert,
  DashboardExpiration,
  DashboardInventorySummary,
  DashboardLicenseSummary,
  DashboardRecentChange,
  DashboardStatus,
  DashboardTypeDistribution,
} from "../types";
import type { DashboardContext } from "../page-context";
import StatusTag, { type StatusTagType } from "./StatusTag.vue";
import PageContainer from "./page/PageContainer.vue";
import PageHeader from "./page/PageHeader.vue";
import ResourceState from "./ResourceState.vue";
import { isAssetStatus } from "../business-enums";

const props = defineProps<{ context: DashboardContext }>();
const { t } = useI18n();
const {
  currentUsername,
  dashboard,
  dashboardLoading,
  dashboardError,
  dashboardUpdatedAt,
  refreshDashboard,
  handleMenuSelect,
  openAssetConfiguration,
  openDictionarySection,
  goToAssets,
  goToRepairs,
  goToLicenses,
  openAssetDetail,
  openNewAssetModal,
  openImportDialog,
  openRackSection,
  can,
  dashboardDate,
  dashboardDateTime,
} = props.context;

const dashboardData = computed(() => dashboard.value);

const onboardingStorageKey = computed(() => `infrix.onboarding.dismissed.v1.${currentUsername.value || "default"}`);
const onboardingDismissed = ref(false);

function loadOnboardingDismissed() {
  if (typeof window === "undefined") return;
  try {
    onboardingDismissed.value = window.localStorage.getItem(onboardingStorageKey.value) === "1";
  } catch {
    onboardingDismissed.value = false;
  }
}

function setOnboardingDismissed(value: boolean) {
  onboardingDismissed.value = value;
  if (typeof window === "undefined") return;
  try {
    if (value) window.localStorage.setItem(onboardingStorageKey.value, "1");
    else window.localStorage.removeItem(onboardingStorageKey.value);
  } catch {
    // Ignore storage write errors.
  }
}

watch(onboardingStorageKey, () => loadOnboardingDismissed(), { immediate: true });

const canManageOnboarding = computed(() => (
  can("assets.manage") || can("racks.manage") || can("organization.manage") || can("settings.manage")
));

const isEmptySystem = computed(() => Boolean(
  dashboardData.value &&
  dashboardData.value.assets.total === 0 &&
  canManageOnboarding.value,
));

const showOnboardingChecklist = computed(() => isEmptySystem.value && !onboardingDismissed.value);

type OnboardingStep = {
  key: string;
  done: boolean;
  title: string;
  description: string;
  primaryLabel: string;
  primaryAction: () => void;
  primaryVisible: boolean;
  secondaryLabel?: string;
  secondaryAction?: () => void;
  secondaryVisible?: boolean;
};

const onboardingSteps = computed<OnboardingStep[]>(() => {
  const summary = dashboardData.value?.onboarding;
  const hasLocations = summary ? summary.has_locations : ((dashboardData.value?.data_centers?.total ?? 0) > 0 || (dashboardData.value?.racks.total ?? 0) > 0);
  const hasOrganization = summary ? summary.has_organization : false;
  const hasDeviceTypes = summary ? summary.has_device_types : false;
  const hasAssets = (dashboardData.value?.assets.total ?? 0) > 0;
  return [
    {
      key: "locations",
      done: hasLocations,
      title: t("dashboard.onboardingStepLocationsTitle"),
      description: t("dashboard.onboardingStepLocationsDesc"),
      primaryLabel: t("dashboard.onboardingStepLocationsAction"),
      primaryAction: () => openRackSection("locations"),
      primaryVisible: can("racks.view"),
    },
    {
      key: "organization",
      done: hasOrganization,
      title: t("dashboard.onboardingStepOrgTitle"),
      description: t("dashboard.onboardingStepOrgDesc"),
      primaryLabel: t("dashboard.onboardingStepOrgAction"),
      primaryAction: () => handleMenuSelect("settings-organization"),
      primaryVisible: can("organization.manage") || can("settings.manage") || can("settings.view"),
    },
    {
      key: "catalog",
      done: hasDeviceTypes,
      title: t("dashboard.onboardingStepCatalogTitle"),
      description: t("dashboard.onboardingStepCatalogDesc"),
      primaryLabel: t("dashboard.onboardingStepCatalogAction"),
      primaryAction: () => openDictionarySection("device-types"),
      primaryVisible: can("settings.view"),
      secondaryLabel: t("dashboard.onboardingStepCustomFieldsAction"),
      secondaryAction: () => openAssetConfiguration("custom-fields"),
      secondaryVisible: can("custom_fields.view"),
    },
    {
      key: "assets",
      done: hasAssets,
      title: t("dashboard.onboardingStepAssetsTitle"),
      description: t("dashboard.onboardingStepAssetsDesc"),
      primaryLabel: t("dashboard.newAsset"),
      primaryAction: () => { void openNewAssetModal(); },
      primaryVisible: can("assets.manage"),
      secondaryLabel: t("common.import"),
      secondaryAction: () => openImportDialog(),
      secondaryVisible: can("assets.manage"),
    },
  ];
});

const onboardingDoneCount = computed(() => onboardingSteps.value.filter((step) => step.done).length);
const onboardingPercent = computed(() => Math.round((onboardingDoneCount.value / onboardingSteps.value.length) * 100));

const statusItems = computed<DashboardStatus[]>(
  () => dashboard.value?.status_distribution || [],
);
const statusTotal = computed(() => dashboard.value?.assets.total ?? 0);
const typeItems = computed<DashboardTypeDistribution[]>(
  () => (dashboard.value?.type_distribution || []).slice(0, 6),
);
const recentChangeItems = computed<DashboardRecentChange[]>(
  () => (dashboard.value?.recent_changes || []).slice(0, 6),
);
const recentFaultItems = computed<DashboardAlert[]>(
  () => (dashboard.value?.recent_alerts || []).slice(0, 5),
);
const upcomingExpirations = computed<DashboardExpiration[]>(
  () => (dashboard.value?.upcoming_expirations || []).slice(0, 5),
);
const licenseSummary = computed<DashboardLicenseSummary | null>(
  () => dashboard.value?.licenses || null,
);
const inventorySummary = computed<DashboardInventorySummary | null>(
  () => dashboard.value?.inventory_summary || null,
);
const openFaultCount = computed(() => dashboard.value?.alerts?.open_faults ?? 0);
const licenseRiskTotal = computed(() => {
  const summary = licenseSummary.value;
  return summary ? summary.expiring + summary.expired : 0;
});
const maintenanceRiskTotal = computed(() => {
  const expiring = dashboard.value?.expiring;
  return expiring ? (expiring.within_30_days || 0) + (expiring.expired || 0) : 0;
});
const inventoryAttentionTotal = computed(() => {
  const summary = inventorySummary.value;
  return summary ? summary.pending + summary.abnormal : 0;
});
const nonFaultRiskTotal = computed(() => (
  (can("assets.view") && dashboardData.value ? maintenanceRiskTotal.value : 0) +
  (can("licenses.view") && licenseSummary.value ? licenseRiskTotal.value : 0) +
  (inventorySummary.value ? inventoryAttentionTotal.value : 0)
));
const totalAttentionCount = computed(() => (
  (can("faults.view") && dashboardData.value?.alerts ? openFaultCount.value : 0) +
  nonFaultRiskTotal.value
));
const riskBreakdownParts = computed(() => {
  const parts: string[] = [];
  if (can("assets.view") && dashboardData.value && maintenanceRiskTotal.value > 0) {
    parts.push(t("dashboard.warrantySummaryShort", { count: maintenanceRiskTotal.value }));
  }
  if (can("licenses.view") && licenseSummary.value && licenseRiskTotal.value > 0) {
    parts.push(t("dashboard.licenseSummaryShort", { count: licenseRiskTotal.value }));
  }
  if (inventorySummary.value && inventoryAttentionTotal.value > 0) {
    parts.push(t("dashboard.inventorySummaryShort", { count: inventoryAttentionTotal.value }));
  }
  return parts;
});

const rackTotalU = computed(() => {
  const racks = dashboard.value?.racks;
  return racks ? (racks.used_u ?? 0) + (racks.free_u ?? 0) : 0;
});
const rackUtilization = computed(() => ratio(
  dashboard.value?.racks.used_u ?? 0,
  rackTotalU.value,
));
const rackUtilizationTone = computed(() => {
  if (rackUtilization.value >= 85) return "danger";
  if (rackUtilization.value >= 70) return "warning";
  return "primary";
});
const inUseRate = computed(() => ratio(
  dashboard.value?.assets.in_use ?? 0,
  dashboard.value?.assets.total ?? 0,
));
const dashboardLoadedAt = computed(() => dashboardUpdatedAt.value
  ? dashboardDateTime(dashboardUpdatedAt.value)
  : "");

const showFaultQueueTab = computed(() => can("faults.view"));
const showWarrantyQueueTab = computed(() => can("assets.view"));
const showQueuePanel = computed(() => showFaultQueueTab.value || showWarrantyQueueTab.value);
const showAttentionSection = computed(() => (
  Boolean(can("faults.view") && dashboardData.value?.alerts) ||
  Boolean(can("assets.view") && dashboardData.value) ||
  Boolean(can("licenses.view") && licenseSummary.value) ||
  Boolean(inventorySummary.value)
));
const hasAsideColumn = computed(() => showAttentionSection.value || showQueuePanel.value);

const activeQueueTab = ref<"faults" | "expirations">("faults");
const queueTabPinnedByUser = ref(false);

watch(
  [showFaultQueueTab, showWarrantyQueueTab, recentFaultItems, upcomingExpirations],
  ([canFaults, canWarranty, faults, expirations]) => {
    if (activeQueueTab.value === "faults" && !canFaults && canWarranty) {
      activeQueueTab.value = "expirations";
      return;
    }
    if (activeQueueTab.value === "expirations" && !canWarranty && canFaults) {
      activeQueueTab.value = "faults";
      return;
    }
    if (queueTabPinnedByUser.value) return;
    if (canFaults && faults.length > 0) {
      activeQueueTab.value = "faults";
    } else if (canWarranty && expirations.length > 0) {
      activeQueueTab.value = "expirations";
    } else if (canFaults) {
      activeQueueTab.value = "faults";
    } else if (canWarranty) {
      activeQueueTab.value = "expirations";
    }
  },
  { immediate: true },
);

function selectQueueTab(tab: "faults" | "expirations") {
  queueTabPinnedByUser.value = true;
  activeQueueTab.value = tab;
}

function ratio(value: number, total: number) {
  if (!total) return 0;
  return Math.round((value / total) * 1000) / 10;
}

function utilization(value: number) {
  return Math.min(100, Math.max(0, Number(value || 0)));
}

function typePercent(item: DashboardTypeDistribution) {
  return utilization(ratio(item.count, statusTotal.value));
}

function openChanges() {
  if (can("audit.view")) handleMenuSelect("settings-audit");
  else if (can("assets.view")) goToAssets();
}

function openStatusDrilldown(item: { status?: string }) {
  const status = item.status && isAssetStatus(item.status) ? item.status : "";
  goToAssets(status ? { status } : {});
}

function openTypeDrilldown(item: DashboardTypeDistribution) {
  if (!can("assets.view")) return;
  if (item.device_type_id && item.device_type_id > 0) {
    goToAssets({ device_type: String(item.device_type_id) });
  } else {
    goToAssets();
  }
}

function openTopRisk() {
  if (can("assets.view") && maintenanceRiskTotal.value > 0) {
    const warranty = (dashboardData.value?.expiring.expired || 0) > 0
      ? "expired"
      : "within_30_days";
    goToRepairs({ tab: "warranty", warranty });
    return;
  }
  if (can("licenses.view") && licenseRiskTotal.value > 0) {
    goToLicenses();
    return;
  }
  if (can("inventory.view") && inventoryAttentionTotal.value > 0) {
    openInventory();
    return;
  }
  if (can("assets.view")) {
    goToRepairs({ tab: "warranty" });
  } else if (can("licenses.view")) {
    goToLicenses();
  } else if (can("inventory.view")) {
    openInventory();
  }
}

function openRecentFault(row: DashboardAlert) {
  if (!can("faults.view")) return;
  const query: Record<string, string> = { is_closed: "false" };
  if (row.asset_no) query.search = row.asset_no;
  goToRepairs(query);
}

function openExpirationAsset(row: DashboardExpiration) {
  if (!can("assets.view")) return;
  void openAssetDetail(row.asset_id);
}

function openQueueViewAll() {
  if (activeQueueTab.value === "faults") {
    goToRepairs({ is_closed: "false" });
  } else {
    goToRepairs({ tab: "warranty", warranty: "within_90_days" });
  }
}

function openResourceLocations() {
  if (!can("racks.view")) return;
  openRackSection("locations");
}

function openInventory() {
  if (!can("inventory.view")) return;
  handleMenuSelect("inventory");
}

function expirationTone(daysRemaining: number): StatusTagType {
  if (daysRemaining <= 7) return "danger";
  if (daysRemaining <= 30) return "warning";
  return "info";
}

function expirationDaysLabel(daysRemaining: number): string {
  if (daysRemaining <= 0) return t("dashboard.warrantyDueToday");
  return t("dashboard.warrantyDaysLeft", { days: daysRemaining });
}

function recentChangeTagType(action: string): StatusTagType {
  if (["故障", "报废", "删除", "fault", "retired", "dispose", "delete", "deleted", "archive"].includes(action)) return "danger";
  if (["状态变化", "下架", "迁移", "status_change", "unmounted", "relocated", "transfer", "return"].includes(action)) return "warning";
  if (["新增", "上架", "批量导入", "create", "created", "mounted", "import", "imported", "assign", "restore"].includes(action)) return "success";
  return "info";
}

function recentChangeLabel(action: string): string {
  const labels: Record<string, string> = {
    "故障": "dashboard.actionFault",
    "报废": "dashboard.actionRetire",
    "状态变化": "dashboard.actionStatusChange",
    "下架": "dashboard.actionUnmount",
    "新增": "dashboard.actionCreate",
    "上架": "dashboard.actionMount",
    "迁移": "dashboard.actionRelocate",
    "更新": "dashboard.actionUpdate",
    "删除": "dashboard.actionDelete",
    "批量导入": "dashboard.actionImport",
    fault: "dashboard.actionFault",
    retired: "dashboard.actionRetire",
    dispose: "dashboard.actionRetire",
    status_change: "dashboard.actionStatusChange",
    unmounted: "dashboard.actionUnmount",
    create: "dashboard.actionCreate",
    created: "dashboard.actionCreate",
    mounted: "dashboard.actionMount",
    relocated: "dashboard.actionRelocate",
    update: "dashboard.actionUpdate",
    updated: "dashboard.actionUpdate",
    bulk_update: "dashboard.actionBulkUpdate",
    delete: "dashboard.actionDelete",
    deleted: "dashboard.actionDelete",
    import: "dashboard.actionImport",
    imported: "dashboard.actionImport",
    assign: "asset.assignPerson",
    transfer: "asset.transferPerson",
    return: "asset.returnAsset",
    archive: "dashboard.actionArchive",
    restore: "dashboard.actionRestore",
  };
  return labels[action] ? t(labels[action]) : action;
}

function recentChangeLocation(location: string | null | undefined): string {
  if (!location || location === "未上架") return t("dashboard.notMounted");
  return location;
}

function recentChangeActor(actorName: string | null | undefined): string {
  if (!actorName || actorName === "系统") return t("dashboard.systemActor");
  return actorName;
}
</script>

<template>
  <PageContainer class="infrix-page dashboard-shell">
    <template #header>
      <PageHeader :description="t('dataScope.reportHint')">
        <template #actions>
          <div class="dashboard-header-actions">
            <span v-if="dashboardLoadedAt" class="dashboard-loaded-at">
              <el-icon aria-hidden="true"><Clock /></el-icon>
              {{ t('dashboard.loadedAt', { time: dashboardLoadedAt }) }}
            </span>
            <el-button
              v-if="isEmptySystem && onboardingDismissed"
              text
              type="primary"
              @click="setOnboardingDismissed(false)"
            >
              <el-icon aria-hidden="true"><Guide /></el-icon>{{ t('dashboard.onboardingRestore') }}
            </el-button>
            <el-button
              text
              type="primary"
              :loading="dashboardLoading"
              :aria-label="t('dashboard.refresh')"
              @click="refreshDashboard"
            >
              <el-icon aria-hidden="true"><Refresh /></el-icon>{{ t('dashboard.refresh') }}
            </el-button>
            <el-button
              v-if="can('assets.manage')"
              type="primary"
              @click="openNewAssetModal"
            >
              <el-icon aria-hidden="true"><Plus /></el-icon>{{ t('dashboard.newAsset') }}
            </el-button>
          </div>
        </template>
      </PageHeader>
    </template>

    <div class="dashboard-body" :aria-busy="dashboardLoading">
      <el-alert
        v-if="dashboardError"
        class="dashboard-error-banner"
        :title="t('dashboard.dataLoadFailed')"
        type="error"
        show-icon
        :closable="false"
      >
        <template #default>
          <span>{{ dashboardError }}</span>
          <el-button link type="primary" :loading="dashboardLoading" @click="refreshDashboard">{{ t('common.retry') }}</el-button>
        </template>
      </el-alert>

      <section
        v-if="showOnboardingChecklist"
        class="dashboard-onboarding"
        :aria-label="t('dashboard.onboardingTitle')"
      >
        <div class="dashboard-onboarding__header">
          <div class="dashboard-onboarding__heading">
            <span class="dashboard-onboarding__icon" aria-hidden="true"><Guide /></span>
            <div class="dashboard-onboarding__copy">
              <div class="dashboard-onboarding__title-row">
                <h2 class="dashboard-onboarding__title">{{ t('dashboard.onboardingTitle') }}</h2>
                <el-tag size="small" type="primary" effect="plain">
                  {{ t('dashboard.onboardingProgress', { done: onboardingDoneCount, total: onboardingSteps.length }) }}
                </el-tag>
              </div>
              <p class="dashboard-onboarding__subtitle">{{ t('dashboard.onboardingSubtitle') }}</p>
            </div>
          </div>
          <div class="dashboard-onboarding__controls">
            <el-progress
              class="dashboard-onboarding__progress"
              :percentage="onboardingPercent"
              :stroke-width="6"
              :show-text="false"
            />
            <el-button link size="small" @click="setOnboardingDismissed(true)">
              {{ t('dashboard.onboardingDismiss') }}
            </el-button>
          </div>
        </div>
        <ol class="dashboard-onboarding__steps">
          <li
            v-for="(step, index) in onboardingSteps"
            :key="step.key"
            class="dashboard-onboarding-step"
            :class="{ 'is-done': step.done }"
          >
            <div class="dashboard-onboarding-step__head">
              <span class="dashboard-onboarding-step__badge" aria-hidden="true">
                <el-icon v-if="step.done"><CircleCheckFilled /></el-icon>
                <span v-else>{{ index + 1 }}</span>
              </span>
              <span class="dashboard-onboarding-step__title">{{ step.title }}</span>
            </div>
            <p class="dashboard-onboarding-step__desc">{{ step.description }}</p>
            <div class="dashboard-onboarding-step__actions">
              <el-button
                v-if="step.primaryVisible"
                size="small"
                :type="step.done ? 'default' : 'primary'"
                :plain="step.done"
                @click="step.primaryAction"
              >
                {{ step.primaryLabel }}
              </el-button>
              <el-button
                v-if="step.secondaryVisible && step.secondaryAction"
                size="small"
                text
                type="primary"
                @click="step.secondaryAction"
              >
                <el-icon v-if="step.key === 'assets'" aria-hidden="true"><Upload /></el-icon>
                {{ step.secondaryLabel }}
              </el-button>
            </div>
          </li>
        </ol>
      </section>

      <section class="dashboard-kpi-strip" :aria-label="t('dashboard.assetCoreMetrics')">
        <button
          type="button"
          class="dashboard-kpi-cell"
          :class="{ 'is-interactive': can('assets.view') }"
          :disabled="!can('assets.view')"
          @click="can('assets.view') && goToAssets()"
        >
          <span class="dashboard-kpi-cell__label">
            <span class="dashboard-kpi-cell__icon dashboard-kpi-cell__icon--assets" aria-hidden="true"><Monitor /></span>
            <span>{{ t('dashboard.totalAssets') }}</span>
          </span>
          <span class="dashboard-kpi-cell__value-row">
            <strong class="dashboard-kpi-cell__value">{{ dashboardData?.assets.total ?? '—' }}</strong>
            <span v-if="dashboardData" class="dashboard-kpi-cell__badge">
              {{ t('dashboard.assetsInUse') }} {{ inUseRate.toFixed(1) }}%
            </span>
          </span>
          <span class="dashboard-kpi-cell__support">
            {{ dashboardData?.assets.in_use ?? '—' }} {{ t('dashboard.assetsInUse') }}
            · {{ dashboardData?.assets.in_stock ?? '—' }} {{ t('dashboard.assetsInStock') }}
            · {{ dashboardData?.assets.repair ?? '—' }} {{ t('dashboard.assetsInRepair') }}
          </span>
        </button>

        <button
          type="button"
          class="dashboard-kpi-cell"
          :class="{ 'is-interactive': can('racks.view') }"
          :disabled="!can('racks.view')"
          @click="can('racks.view') && openResourceLocations()"
        >
          <span class="dashboard-kpi-cell__label">
            <span class="dashboard-kpi-cell__icon dashboard-kpi-cell__icon--capacity" aria-hidden="true"><DataAnalysis /></span>
            <span>{{ t('dashboard.rackCapacity') }}</span>
          </span>
          <span class="dashboard-kpi-cell__value-row">
            <strong class="dashboard-kpi-cell__value">
              {{ dashboardData?.capacity_restricted ? t('dataScope.notAuthorized') : dashboardData ? `${rackUtilization.toFixed(1)}%` : '—' }}
            </strong>
          </span>
          <span v-if="dashboardData && !dashboardData.capacity_restricted" class="dashboard-kpi-bar" aria-hidden="true">
            <span
              class="dashboard-kpi-bar__fill"
              :class="`is-${rackUtilizationTone}`"
              :style="{ width: `${utilization(rackUtilization)}%` }"
            />
          </span>
          <span v-if="!dashboardData?.capacity_restricted" class="dashboard-kpi-cell__support">
            {{ dashboardData?.racks.used_u ?? '—' }}/{{ dashboardData ? rackTotalU : '—' }} U
            · {{ dashboardData?.data_centers?.total ?? '—' }} {{ t('dashboard.dataCenter') }} / {{ dashboardData?.racks.total ?? '—' }} {{ t('dashboard.racks') }}
          </span>
        </button>

        <button
          v-if="can('faults.view')"
          type="button"
          class="dashboard-kpi-cell is-interactive"
          @click="goToRepairs({ is_closed: 'false' })"
        >
          <span class="dashboard-kpi-cell__label">
            <span
              class="dashboard-kpi-cell__icon"
              :class="openFaultCount > 0 ? 'dashboard-kpi-cell__icon--danger' : 'dashboard-kpi-cell__icon--muted'"
              aria-hidden="true"
            ><Warning /></span>
            <span>{{ t('dashboard.openFaults') }}</span>
          </span>
          <span class="dashboard-kpi-cell__value-row">
            <strong
              class="dashboard-kpi-cell__value"
              :class="{ 'is-danger': openFaultCount > 0, 'is-muted': dashboardData && openFaultCount === 0 }"
            >{{ dashboardData?.alerts?.open_faults ?? '—' }}</strong>
          </span>
          <span class="dashboard-kpi-cell__support">
            {{ !dashboardData ? (dashboardError ? t('dashboard.dataLoadFailed') : t('common.loadingData')) : (openFaultCount > 0 ? t('dashboard.needsFollowUp') : t('dashboard.noOpenFaults')) }}
          </span>
        </button>

        <button
          v-else
          type="button"
          class="dashboard-kpi-cell"
          :class="{ 'is-interactive': can('racks.view') }"
          :disabled="!can('racks.view')"
          @click="can('racks.view') && openResourceLocations()"
        >
          <span class="dashboard-kpi-cell__label">
            <span class="dashboard-kpi-cell__icon dashboard-kpi-cell__icon--locations" aria-hidden="true"><OfficeBuilding /></span>
            <span>{{ t('dashboard.locations') }}</span>
          </span>
          <span class="dashboard-kpi-cell__value-row">
            <strong class="dashboard-kpi-cell__value">{{ dashboardData?.data_centers?.total ?? (dashboardData ? 0 : '—') }}</strong>
          </span>
          <span class="dashboard-kpi-cell__support">
            {{ dashboardData?.racks.total ?? '—' }} {{ t('dashboard.racks') }} · {{ t('dashboard.activeInfrastructure') }}
          </span>
        </button>

        <button
          type="button"
          class="dashboard-kpi-cell"
          :class="{ 'is-interactive': can('assets.view') || can('licenses.view') || can('inventory.view') }"
          :disabled="!can('assets.view') && !can('licenses.view') && !can('inventory.view')"
          @click="openTopRisk"
        >
          <span class="dashboard-kpi-cell__label">
            <span
              class="dashboard-kpi-cell__icon"
              :class="nonFaultRiskTotal > 0 ? 'dashboard-kpi-cell__icon--warning' : 'dashboard-kpi-cell__icon--muted'"
              aria-hidden="true"
            ><Timer /></span>
            <span>{{ t('dashboard.riskAttentionTotal') }}</span>
          </span>
          <span class="dashboard-kpi-cell__value-row">
            <strong
              class="dashboard-kpi-cell__value"
              :class="{ 'is-warning': nonFaultRiskTotal > 0, 'is-muted': dashboardData && nonFaultRiskTotal === 0 }"
            >{{ dashboardData ? nonFaultRiskTotal : '—' }}</strong>
          </span>
          <span class="dashboard-kpi-cell__support">
            {{ !dashboardData ? (dashboardError ? t('dashboard.dataLoadFailed') : t('common.loadingData')) : (riskBreakdownParts.length ? riskBreakdownParts.join(' · ') : t('dashboard.noRiskItems')) }}
          </span>
        </button>
      </section>

      <div class="dashboard-workbench" :class="{ 'dashboard-workbench--single': !hasAsideColumn }">
        <div class="dashboard-workbench__main">
          <el-card shadow="never" class="dashboard-panel dashboard-panel--structure">
            <template #header>
              <div class="dashboard-card-heading">
                <strong>{{ t('dashboard.assetStructureTitle') }}</strong>
                <el-button v-if="can('assets.view')" text type="primary" @click="goToAssets()">
                  {{ t('dashboard.viewAssets') }} <el-icon><ArrowRight /></el-icon>
                </el-button>
              </div>
            </template>

            <div class="dashboard-structure-grid">
              <div class="dashboard-structure-col dashboard-structure-col--status">
                <div class="dashboard-subhead">{{ t('dashboard.statusDistribution') }}</div>
                <DashboardDonut
                  v-if="dashboard"
                  :items="statusItems"
                  :total="statusTotal"
                  :center-label="t('dashboard.totalAssets')"
                  :selectable="can('assets.view')"
                  @select="openStatusDrilldown"
                />
                <div v-else class="dashboard-state" role="status">
                  {{ dashboardError ? t('dashboard.dataLoadFailed') : t('common.loadingData') }}
                </div>
              </div>

              <div class="dashboard-structure-col dashboard-structure-col--types">
                <div class="dashboard-subhead">{{ t('dashboard.assetMixTitle') }}</div>
                <ResourceState
                  :loading="!dashboard && !dashboardError"
                  :error="!dashboard ? dashboardError : ''"
                  :empty="Boolean(dashboard) && !typeItems.length"
                  :empty-text="t('dashboard.noTypeData')"
                  @retry="refreshDashboard"
                >
                  <div class="dashboard-type-list">
                    <component
                      :is="can('assets.view') ? 'button' : 'div'"
                      v-for="item in typeItems"
                      :key="item.device_type_id ?? item.type ?? item.label"
                      :type="can('assets.view') ? 'button' : undefined"
                      class="dashboard-type-row"
                      :class="{ 'is-selectable': can('assets.view') }"
                      @click="can('assets.view') && openTypeDrilldown(item)"
                    >
                      <div class="dashboard-type-row__label">
                        <span>{{ item.label || item.type }}</span>
                        <strong>{{ item.count }}</strong>
                      </div>
                      <div
                        class="dashboard-type-row__track"
                        role="progressbar"
                        :aria-valuenow="item.count"
                        aria-valuemin="0"
                        :aria-valuemax="statusTotal"
                      >
                        <span :style="{ width: `${typePercent(item)}%`, backgroundColor: item.color }"></span>
                      </div>
                    </component>
                  </div>
                </ResourceState>
              </div>
            </div>
          </el-card>

          <el-card shadow="never" class="dashboard-panel dashboard-panel--activity" :class="{ 'is-empty': !recentChangeItems.length }">
            <template #header>
              <div class="dashboard-card-heading">
                <strong>{{ t('dashboard.activityTitle') }}</strong>
                <el-button v-if="can('audit.view') || can('assets.view')" text type="primary" @click="openChanges">
                  {{ t('dashboard.viewAll') }} <el-icon><ArrowRight /></el-icon>
                </el-button>
              </div>
            </template>
            <ResourceState
              :loading="!dashboard && !dashboardError"
              :error="!dashboard ? dashboardError : ''"
              :empty="Boolean(dashboard) && !recentChangeItems.length"
              :empty-text="t('dashboard.noAssetChanges')"
              @retry="refreshDashboard"
            >
              <div class="dashboard-activity-list">
                <el-button
                  v-for="row in recentChangeItems"
                  :key="row.id"
                  :tag="can('assets.view') ? 'button' : 'div'"
                  text
                  native-type="button"
                  class="dashboard-activity-item"
                  :class="{ 'is-static': !can('assets.view') }"
                  @click="can('assets.view') && openAssetDetail(row.asset_id)"
                >
                  <time class="dashboard-activity-time">{{ dashboardDateTime(row.created_at) }}</time>
                  <span class="dashboard-activity-main">
                    <strong>{{ row.asset_no }} / {{ row.asset_name }}</strong>
                    <small>{{ recentChangeLocation(row.location) }} · {{ recentChangeActor(row.actor_name) }}</small>
                  </span>
                  <span class="dashboard-activity-meta">
                    <StatusTag :tone="recentChangeTagType(row.action)" :label="recentChangeLabel(row.action)" />
                  </span>
                </el-button>
              </div>
            </ResourceState>
          </el-card>
        </div>

        <aside v-if="hasAsideColumn" class="dashboard-workbench__aside">
          <el-card v-if="showAttentionSection" shadow="never" class="dashboard-panel dashboard-panel--attention">
            <template #header>
              <div class="dashboard-card-heading">
                <strong>{{ t('dashboard.riskSummaryTitle') }}</strong>
                <StatusTag
                  v-if="dashboardData"
                  :tone="totalAttentionCount > 0 ? 'warning' : 'success'"
                  :label="totalAttentionCount > 0 ? t('dashboard.pendingItemsCount', { count: totalAttentionCount }) : t('dashboard.allClear')"
                />
              </div>
            </template>

            <div class="dashboard-attention-list">
              <button
                v-if="can('faults.view') && dashboardData?.alerts"
                type="button"
                class="dashboard-attention-row"
                :class="openFaultCount > 0 ? 'is-danger' : 'is-clear'"
                @click="goToRepairs({ is_closed: 'false' })"
              >
                <span class="dashboard-attention-row__icon" aria-hidden="true"><Warning /></span>
                <span class="dashboard-attention-row__copy">
                  <strong>{{ t('dashboard.openFaults') }}</strong>
                  <small>{{ openFaultCount > 0 ? t('dashboard.needsFollowUp') : t('dashboard.noOpenFaults') }}</small>
                </span>
                <span class="dashboard-attention-row__count">{{ openFaultCount }}</span>
                <el-icon class="dashboard-attention-row__arrow" aria-hidden="true"><ArrowRight /></el-icon>
              </button>

              <div
                v-if="can('assets.view') && dashboardData"
                class="dashboard-attention-row dashboard-attention-row--maintenance"
                :class="maintenanceRiskTotal > 0 ? 'is-warning' : 'is-clear'"
              >
                <span class="dashboard-attention-row__icon" aria-hidden="true"><Timer /></span>
                <div class="dashboard-attention-row__copy">
                  <strong>{{ t('dashboard.warrantyRisk') }}</strong>
                  <div class="dashboard-maintenance-links">
                    <button
                      type="button"
                      :title="t('dashboard.warrantyExpiredItems', { count: dashboardData.expiring.expired || 0 })"
                      @click="goToRepairs({ tab: 'warranty', warranty: 'expired' })"
                    >
                      {{ t('dashboard.expiredItems', { count: dashboardData.expiring.expired || 0 }) }}
                    </button>
                    <span class="dashboard-maintenance-links__sep" aria-hidden="true">·</span>
                    <button
                      type="button"
                      :title="t('dashboard.warrantyExpiring')"
                      @click="goToRepairs({ tab: 'warranty', warranty: 'within_30_days' })"
                    >
                      {{ t('dashboard.warrantyWithin30Days', { count: dashboardData.expiring.within_30_days || 0 }) }}
                    </button>
                  </div>
                </div>
                <span class="dashboard-attention-row__count">{{ maintenanceRiskTotal }}</span>
                <button
                  type="button"
                  class="dashboard-attention-row__jump"
                  :aria-label="t('dashboard.warrantyRisk')"
                  @click="goToRepairs({ tab: 'warranty' })"
                >
                  <el-icon aria-hidden="true"><ArrowRight /></el-icon>
                </button>
              </div>

              <button
                v-if="can('licenses.view') && licenseSummary"
                type="button"
                class="dashboard-attention-row"
                :class="licenseRiskTotal > 0 ? 'is-license' : 'is-clear'"
                @click="goToLicenses()"
              >
                <span class="dashboard-attention-row__icon" aria-hidden="true"><Key /></span>
                <span class="dashboard-attention-row__copy">
                  <strong>{{ t('dashboard.licenseRisk') }}</strong>
                  <small>{{ licenseRiskTotal > 0 ? `${t('dashboard.expiredItems', { count: licenseSummary.expired })} · ${t('dashboard.expiringItems', { count: licenseSummary.expiring })}` : t('dashboard.noLicenseRisk') }}</small>
                </span>
                <span class="dashboard-attention-row__count">{{ licenseRiskTotal }}</span>
                <el-icon class="dashboard-attention-row__arrow" aria-hidden="true"><ArrowRight /></el-icon>
              </button>

              <button
                v-if="inventorySummary"
                type="button"
                class="dashboard-attention-row"
                :class="[inventoryAttentionTotal > 0 ? 'is-info' : 'is-clear', { 'is-static': !can('inventory.view') }]"
                :disabled="!can('inventory.view')"
                @click="openInventory"
              >
                <span class="dashboard-attention-row__icon" aria-hidden="true"><DocumentChecked /></span>
                <span class="dashboard-attention-row__copy">
                  <strong>{{ t('dashboard.inventoryAttention') }}</strong>
                  <small>{{ t('dashboard.inventoryAttentionDetail', { pending: inventorySummary.pending, abnormal: inventorySummary.abnormal }) }}</small>
                </span>
                <span class="dashboard-attention-row__count">{{ inventoryAttentionTotal }}</span>
                <el-icon v-if="can('inventory.view')" class="dashboard-attention-row__arrow" aria-hidden="true"><ArrowRight /></el-icon>
              </button>
            </div>
          </el-card>

          <el-card v-if="showQueuePanel" shadow="never" class="dashboard-panel dashboard-panel--queue">
            <template #header>
              <div class="dashboard-card-heading dashboard-card-heading--queue">
                <div class="dashboard-queue-tabs" role="tablist">
                  <button
                    v-if="showFaultQueueTab"
                    type="button"
                    role="tab"
                    class="dashboard-queue-tab"
                    :class="{ 'is-active': activeQueueTab === 'faults' }"
                    :aria-selected="activeQueueTab === 'faults'"
                    @click="selectQueueTab('faults')"
                  >
                    <span>{{ t('dashboard.openFaults') }}</span>
                    <em v-if="dashboardData">{{ openFaultCount }}</em>
                  </button>
                  <button
                    v-if="showWarrantyQueueTab"
                    type="button"
                    role="tab"
                    class="dashboard-queue-tab"
                    :class="{ 'is-active': activeQueueTab === 'expirations' }"
                    :aria-selected="activeQueueTab === 'expirations'"
                    @click="selectQueueTab('expirations')"
                  >
                    <span>{{ t('dashboard.upcomingWarrantyTab') }}</span>
                    <em v-if="dashboardData">{{ dashboardData.expiring.within_90_days }}</em>
                  </button>
                </div>
                <el-button text type="primary" @click="openQueueViewAll">
                  {{ t('dashboard.viewAll') }} <el-icon><ArrowRight /></el-icon>
                </el-button>
              </div>
            </template>

            <ResourceState
              v-if="activeQueueTab === 'faults'"
              :loading="!dashboard && !dashboardError"
              :error="!dashboard ? dashboardError : ''"
              :empty="Boolean(dashboard) && !recentFaultItems.length"
              :empty-text="t('dashboard.noOpenFaultList')"
              @retry="refreshDashboard"
            >
              <div class="dashboard-fault-list">
                <el-button
                  v-for="row in recentFaultItems"
                  :key="row.id"
                  text
                  native-type="button"
                  class="dashboard-fault-item"
                  @click="openRecentFault(row)"
                >
                  <span class="dashboard-fault-main">
                    <strong>{{ row.asset_no }} / {{ row.asset_name }}</strong>
                    <small>{{ row.title }}</small>
                    <time class="dashboard-fault-time">{{ dashboardDateTime(row.occurred_at) }}</time>
                  </span>
                  <StatusTag tone="warning" :label="t('status.open')" />
                </el-button>
              </div>
            </ResourceState>

            <ResourceState
              v-else
              :loading="!dashboard && !dashboardError"
              :error="!dashboard ? dashboardError : ''"
              :empty="Boolean(dashboard) && !upcomingExpirations.length"
              :empty-text="t('dashboard.noUpcomingWarranty')"
              @retry="refreshDashboard"
            >
              <div class="dashboard-fault-list">
                <el-button
                  v-for="row in upcomingExpirations"
                  :key="`${row.asset_id}-${row.expiry_date}`"
                  text
                  native-type="button"
                  class="dashboard-fault-item"
                  @click="openExpirationAsset(row)"
                >
                  <span class="dashboard-fault-main">
                    <strong>{{ row.asset_no }} / {{ row.asset_name }}</strong>
                    <small>{{ dashboardDate(row.expiry_date) }}</small>
                  </span>
                  <StatusTag
                    :tone="expirationTone(row.days_remaining)"
                    :label="expirationDaysLabel(row.days_remaining)"
                  />
                </el-button>
              </div>
            </ResourceState>
          </el-card>
        </aside>
      </div>
    </div>
  </PageContainer>
</template>
