<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Delete, Download, Edit, View } from "@element-plus/icons-vue";
import PagedTable from "./PagedTable.vue";
import SearchField from "./SearchField.vue";
import type { LicenseContext } from "../page-context";
import type { SoftwareLicense } from "../types";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import StatusTag from "./StatusTag.vue";
import ActiveFilterBar, { type ActiveFilterChip } from "./ActiveFilterBar.vue";
import { statusTone } from "../status";
import { businessOptionLabel, LICENSE_STATUS_OPTIONS } from "../business-enums";
import ResourceState from "./ResourceState.vue";
import TableIconButton from "./TableIconButton.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";
import { formatSystemDate } from "../system-settings";

const props = defineProps<{ context: LicenseContext }>();
const { t } = useI18n();
const context = props.context;
const {
  licenseListLoading,
  licenseListError,
  exportingLicenses,
  licenseKeyword,
  searchLicenses,
  licenseStatus,
  licenseManufacturer,
  resetLicenseFilters,
  retryLicenseList,
  exportLicenses,
  can,
  openLicenseModal,
  deleteLicense,
  deletingLicenseId,
  licenses,
  licensePage,
  licensePageSize,
  licenseCount,
  changeLicensePage,
  changeLicensePageSize,
} = context;

const canManageLicenses = computed(
  () => can("licenses.manage") && (context.hasGlobalWrite ? context.hasGlobalWrite() : true),
);
const manufacturerLabel = ref("");
const detailDrawerOpen = ref(false);
const viewingLicense = ref<SoftwareLicense | null>(null);

const licenseHasFilters = computed(
  () => Boolean(licenseKeyword.value.trim() || licenseStatus.value || licenseManufacturer.value),
);

const activeLicenseFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (licenseStatus.value) {
    chips.push({
      key: "status",
      label: `${t("common.status")}: ${businessOptionLabel(LICENSE_STATUS_OPTIONS, licenseStatus.value)}`,
    });
  }
  if (licenseManufacturer.value) {
    const vendor = context.licenseManufacturerFilterOptions.value.find(
      (item) => String(item.id) === licenseManufacturer.value,
    );
    chips.push({
      key: "manufacturer",
      label: `${t("license.vendor")}: ${manufacturerLabel.value || vendor?.name || licenseManufacturer.value}`,
    });
  }
  return chips;
});

function mapManufacturer(item: Record<string, unknown>): SearchableSelectOption {
  return {
    value: String(item.id ?? ""),
    label: String(item.name ?? ""),
    secondary: item.is_active === false ? t("status.inactive") : String(item.code ?? ""),
    disabled: item.is_active === false,
    data: item,
  };
}

const selectedManufacturerOption = computed<SearchableSelectOption | null>(() => {
  const manufacturer = context.licenseManufacturerFilterOptions.value.find(
    (item) => String(item.id) === licenseManufacturer.value,
  );
  return manufacturer ? mapManufacturer(manufacturer as unknown as Record<string, unknown>) : null;
});

function handleManufacturerChange(option: SearchableSelectOption | SearchableSelectOption[] | null) {
  const selected = Array.isArray(option) ? option[0] : option;
  manufacturerLabel.value = selected?.label || "";
  searchLicenses();
}

function removeLicenseFilterChip(key: string) {
  if (key === "status") licenseStatus.value = "";
  else if (key === "manufacturer") {
    licenseManufacturer.value = "";
    manufacturerLabel.value = "";
  }
  searchLicenses();
}

function handleResetLicenseFilters() {
  manufacturerLabel.value = "";
  resetLicenseFilters();
}

function formatLicenseExpiry(value: string | null | undefined): string {
  if (!value) return t("license.longTermValid");
  return formatSystemDate(value) || t("common.notAvailable");
}

function expiryCountdownText(row: SoftwareLicense): string {
  if (!row.expiry_date || row.days_remaining == null) return "";
  if (row.days_remaining < 0) return t("license.expiredDaysAgo", { count: Math.abs(row.days_remaining) });
  if (row.days_remaining === 0) return t("license.expiresToday");
  return t("license.expiresInDays", { count: row.days_remaining });
}

function expiryCountdownTone(row: SoftwareLicense): "danger" | "warning" | "muted" {
  if (row.days_remaining == null) return "muted";
  if (row.days_remaining <= 0) return "danger";
  if (row.days_remaining <= 30) return "warning";
  return "muted";
}

function usageBarTone(row: SoftwareLicense): "danger" | "warning" | "primary" {
  if (row.remaining_count < 0 || (row.utilization != null && row.utilization >= 100)) return "danger";
  if (row.utilization != null && row.utilization >= 85) return "warning";
  return "primary";
}

function openLicenseDetail(row: SoftwareLicense) {
  viewingLicense.value = row;
  detailDrawerOpen.value = true;
}

function editFromDetail() {
  if (!viewingLicense.value) return;
  const target = viewingLicense.value;
  detailDrawerOpen.value = false;
  openLicenseModal(target);
}
</script>

<template>
  <PageContainer class="infrix-page">
    <template #toolbar>
      <PageToolbar>
        <template #search>
          <SearchField
            v-model="licenseKeyword"
            :placeholder="t('license.listSearchPlaceholder')"
            :aria-label="t('license.listSearchPlaceholder')"
            :loading="licenseListLoading"
            @search="searchLicenses"
          />
        </template>
        <template #filters>
          <div class="page-toolbar__filter-group">
            <el-select
              v-model="licenseStatus"
              clearable
              class="toolbar-filter--sm"
              :placeholder="t('license.allStatuses')"
              :aria-label="t('common.status')"
              @change="searchLicenses()"
            >
              <el-option
                v-for="option in LICENSE_STATUS_OPTIONS"
                :key="option.value"
                :label="businessOptionLabel(LICENSE_STATUS_OPTIONS, option.value)"
                :value="option.value"
              />
            </el-select>
            <SearchableSelect
              v-model="licenseManufacturer"
              class="toolbar-filter--lg"
              :request="context.request"
              endpoint="/manufacturers/"
              :map-option="mapManufacturer"
              :selected-option="selectedManufacturerOption"
              :base-query="{ is_active: 'all' }"
              :placeholder="t('license.vendor')"
              :aria-label="t('license.vendor')"
              clearable
              @select="handleManufacturerChange"
            />
          </div>
        </template>
        <template v-if="can('licenses.export')" #actions>
          <el-button
            :icon="Download"
            :aria-label="t('asset.exportData')"
            :loading="exportingLicenses"
            :disabled="exportingLicenses"
            @click="exportLicenses"
          >{{ t('asset.exportData') }}</el-button>
        </template>
        <template v-if="canManageLicenses" #primary>
          <el-button class="page-primary-action" type="primary" @click="openLicenseModal()">
            {{ t('license.addLicense') }}
          </el-button>
        </template>
      </PageToolbar>
    </template>

    <PageContent surface class="license-list-card">
      <ActiveFilterBar
        :chips="activeLicenseFilterChips"
        @remove="removeLicenseFilterChip"
        @clear="handleResetLicenseFilters"
      />
      <ResourceState :error="licenseListError" @retry="retryLicenseList">
        <template #error="{ error }">
          <el-alert :title="t('license.licenseLoadFailed')" :description="error" type="error" show-icon :closable="false" />
          <el-button link type="primary" @click="retryLicenseList">{{ t('common.retry') }}</el-button>
        </template>
        <PagedTable
          v-model:current-page="licensePage"
          v-model:page-size="licensePageSize"
          :total="licenseCount"
          @update:current-page="changeLicensePage"
          @update:page-size="changeLicensePageSize"
        >
          <el-table
            class="license-table"
            :data="licenses"
            v-loading="licenseListLoading"
            table-layout="fixed"
            :empty-text="t('license.noLicenses')"
          >
            <el-table-column :label="t('license.softwareName')" min-width="160">
              <template #default="{ row }">
                <div class="license-name-cell">
                  <el-button link type="primary" class="license-name-cell__link" @click="openLicenseDetail(row)">
                    {{ row.name }}
                  </el-button>
                  <span v-if="row.notes" class="license-name-cell__note" :title="row.notes">{{ row.notes }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('license.vendor')" min-width="100" show-overflow-tooltip>
              <template #default="{ row }">{{ row.manufacturer?.name || "—" }}</template>
            </el-table-column>
            <el-table-column prop="license_type" :label="t('license.licenseType')" width="108" show-overflow-tooltip>
              <template #default="{ row }">
                <el-tag v-if="row.license_type" size="small" effect="plain" type="info">{{ row.license_type }}</el-tag>
                <span v-else class="license-muted-text">—</span>
              </template>
            </el-table-column>
            <el-table-column :label="t('license.authorizedUse')" min-width="165">
              <template #default="{ row }">
                <div class="license-usage-cell">
                  <div class="license-usage-cell__top">
                    <strong>{{ row.used_count }} / {{ row.authorized_count }}</strong>
                    <span :class="{ 'is-over-limit': row.remaining_count < 0 }">
                      {{ row.remaining_count < 0 ? t('license.overLimit', { count: -row.remaining_count }) : t('license.remaining', { count: row.remaining_count }) }}
                    </span>
                  </div>
                  <div v-if="row.utilization != null" class="license-usage-cell__bar-row">
                    <div class="license-usage-bar" aria-hidden="true">
                      <span
                        class="license-usage-bar__fill"
                        :class="`is-${usageBarTone(row)}`"
                        :style="{ width: `${Math.min(Math.max(row.utilization, 0), 100)}%` }"
                      />
                    </div>
                    <span class="license-usage-cell__pct" :class="{ 'is-over-limit': row.remaining_count < 0 }">
                      {{ Number(row.utilization || 0).toFixed(0) }}%
                    </span>
                  </div>
                  <span v-else class="license-usage-cell__fallback is-over-limit">{{ t('license.noLicensedCapacity') }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('license.expiryDate')" width="128">
              <template #default="{ row }">
                <div class="license-expiry-cell">
                  <span>{{ formatLicenseExpiry(row.expiry_date) }}</span>
                  <small
                    v-if="expiryCountdownText(row)"
                    :class="`is-${expiryCountdownTone(row)}`"
                  >{{ expiryCountdownText(row) }}</small>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('common.status')" width="124" align="center">
              <template #default="{ row }">
                <StatusTag
                  :tone="statusTone(row.status)"
                  :label="businessOptionLabel(LICENSE_STATUS_OPTIONS, row.status)"
                />
              </template>
            </el-table-column>
            <el-table-column :label="t('common.operation')" fixed="right" :width="canManageLicenses ? 120 : 68">
              <template #default="{ row }">
                <div class="ep-table-actions">
                  <el-button-group>
                    <TableIconButton :icon="View" :label="t('common.details')" @click="openLicenseDetail(row)" />
                    <template v-if="canManageLicenses">
                      <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" @click="openLicenseModal(row)" />
                      <TableIconButton
                        :icon="Delete"
                        :label="t('common.delete')"
                        type="danger"
                        :loading="deletingLicenseId === row.id"
                        :disabled="deletingLicenseId !== null && deletingLicenseId !== row.id"
                        @click="deleteLicense(row)"
                      />
                    </template>
                  </el-button-group>
                </div>
              </template>
            </el-table-column>
            <template #empty>
              <span v-if="licenseListLoading">{{ t('common.loadingData') }}</span>
              <el-empty v-else :image-size="56" :description="licenseHasFilters ? t('license.noMatchingLicenses') : t('license.noLicenses')">
                <el-button v-if="licenseHasFilters" link type="primary" @click="handleResetLicenseFilters">{{ t('common.clearFilters') }}</el-button>
                <el-button v-else-if="canManageLicenses" type="primary" size="small" @click="openLicenseModal()">{{ t('license.addLicense') }}</el-button>
              </el-empty>
            </template>
          </el-table>
        </PagedTable>
      </ResourceState>
    </PageContent>
  </PageContainer>

  <el-drawer
    v-model="detailDrawerOpen"
    :title="t('license.detailTitle')"
    size="min(520px, 94vw)"
    append-to-body
    destroy-on-close
  >
    <div v-if="viewingLicense" class="license-detail-drawer">
      <div class="license-detail-header">
        <div class="license-detail-header__identity">
          <strong>{{ viewingLicense.name }}</strong>
          <div class="license-detail-header__tags">
            <StatusTag
              :tone="statusTone(viewingLicense.status)"
              :label="businessOptionLabel(LICENSE_STATUS_OPTIONS, viewingLicense.status)"
            />
            <el-tag v-if="viewingLicense.license_type" size="small" effect="plain" type="info">
              {{ viewingLicense.license_type }}
            </el-tag>
          </div>
        </div>
        <el-button v-if="canManageLicenses" text type="primary" :icon="Edit" @click="editFromDetail">
          {{ t('common.edit') }}
        </el-button>
      </div>

      <div class="license-detail-usage-card">
        <div class="license-usage-cell__top">
          <span>{{ t('license.authorizedUse') }}</span>
          <span :class="{ 'is-over-limit': viewingLicense.remaining_count < 0 }">
            {{ viewingLicense.remaining_count < 0 ? t('license.overLimit', { count: -viewingLicense.remaining_count }) : t('license.remaining', { count: viewingLicense.remaining_count }) }}
          </span>
        </div>
        <div class="license-detail-usage-card__numbers">
          <strong>{{ viewingLicense.used_count }}</strong>
          <span>/ {{ viewingLicense.authorized_count }} {{ t('common.units') }}</span>
          <em v-if="viewingLicense.utilization != null" :class="{ 'is-over-limit': viewingLicense.remaining_count < 0 }">
            {{ Number(viewingLicense.utilization || 0).toFixed(1) }}%
          </em>
        </div>
        <div v-if="viewingLicense.utilization != null" class="license-usage-bar license-usage-bar--lg" aria-hidden="true">
          <span
            class="license-usage-bar__fill"
            :class="`is-${usageBarTone(viewingLicense)}`"
            :style="{ width: `${Math.min(Math.max(viewingLicense.utilization, 0), 100)}%` }"
          />
        </div>
      </div>

      <div class="license-detail-grid">
        <div>
          <span>{{ t('license.vendor') }}</span>
          <strong>{{ viewingLicense.manufacturer?.name || '—' }}</strong>
        </div>
        <div>
          <span>{{ t('license.licenseType') }}</span>
          <strong>{{ viewingLicense.license_type || '—' }}</strong>
        </div>
        <div>
          <span>{{ t('license.expiryDate') }}</span>
          <strong>{{ formatLicenseExpiry(viewingLicense.expiry_date) }}</strong>
          <small v-if="expiryCountdownText(viewingLicense)" :class="`is-${expiryCountdownTone(viewingLicense)}`">
            {{ expiryCountdownText(viewingLicense) }}
          </small>
        </div>
        <div>
          <span>{{ t('common.status') }}</span>
          <strong>{{ businessOptionLabel(LICENSE_STATUS_OPTIONS, viewingLicense.status) }}</strong>
        </div>
        <div class="license-detail-grid__full">
          <span>{{ t('common.notes') }}</span>
          <p class="license-detail-notes">{{ viewingLicense.notes || '—' }}</p>
        </div>
      </div>
    </div>
  </el-drawer>
</template>

<style scoped>
.license-name-cell {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.license-name-cell__link {
  justify-content: flex-start;
  height: auto;
  padding: 0;
  font-weight: 600;
  text-align: left;
}

.license-name-cell__link :deep(span) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.license-name-cell__note {
  overflow: hidden;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 17px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.license-muted-text {
  color: var(--el-text-color-placeholder);
}

.license-usage-cell {
  display: grid;
  gap: 5px;
  min-width: 0;
}

.license-usage-cell__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
  line-height: 18px;
}

.license-usage-cell__top strong {
  color: var(--el-text-color-primary);
  font-size: var(--font-size-base);
  font-weight: 600;
}

.license-usage-cell__top span {
  color: var(--el-text-color-secondary);
}

.license-usage-cell__bar-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.license-usage-bar {
  flex: 1 1 auto;
  height: 5px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--el-border-color-lighter);
}

.license-usage-bar--lg {
  height: 7px;
}

.license-usage-bar__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--el-color-primary);
  transition: width 0.2s ease;
}

.license-usage-bar__fill.is-warning {
  background: var(--el-color-warning);
}

.license-usage-bar__fill.is-danger {
  background: var(--el-color-danger);
}

.license-usage-cell__pct {
  flex: 0 0 38px;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.license-usage-cell__fallback {
  font-size: var(--font-size-xs);
}

.is-over-limit {
  color: var(--el-color-danger) !important;
  font-weight: 600;
}

.license-expiry-cell {
  display: grid;
  gap: 2px;
  font-variant-numeric: tabular-nums;
  line-height: 18px;
}

.license-expiry-cell small,
.license-detail-grid small {
  font-size: var(--font-size-xs);
  line-height: 16px;
}

.license-expiry-cell small.is-danger,
.license-detail-grid small.is-danger {
  color: var(--el-color-danger);
  font-weight: 500;
}

.license-expiry-cell small.is-warning,
.license-detail-grid small.is-warning {
  color: var(--el-color-warning);
  font-weight: 500;
}

.license-expiry-cell small.is-muted,
.license-detail-grid small.is-muted {
  color: var(--el-text-color-secondary);
}

.license-detail-drawer {
  display: grid;
  gap: 18px;
}

.license-detail-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.license-detail-header__identity {
  display: grid;
  gap: 8px;
  min-width: 0;
}

.license-detail-header__identity strong {
  color: var(--el-text-color-primary);
  font-size: 17px;
  line-height: 24px;
}

.license-detail-header__tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.license-detail-usage-card {
  display: grid;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-md);
  background: var(--el-fill-color-lighter);
}

.license-detail-usage-card__numbers {
  display: flex;
  align-items: baseline;
  gap: 6px;
  font-variant-numeric: tabular-nums;
}

.license-detail-usage-card__numbers strong {
  color: var(--el-text-color-primary);
  font-size: 24px;
  font-weight: 700;
  line-height: 28px;
}

.license-detail-usage-card__numbers span {
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
}

.license-detail-usage-card__numbers em {
  margin-left: auto;
  font-style: normal;
  font-size: var(--font-size-base);
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.license-detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 18px;
  padding-top: 14px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.license-detail-grid > div {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.license-detail-grid span {
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
}

.license-detail-grid strong {
  color: var(--el-text-color-primary);
  font-size: var(--font-size-base);
  font-weight: 500;
}

.license-detail-grid__full {
  grid-column: 1 / -1;
}

.license-detail-notes {
  margin: 0;
  color: var(--el-text-color-regular);
  font-size: var(--font-size-base);
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
