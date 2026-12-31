<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ElMessage, ElMessageBox } from "element-plus";
import { Delete, Download, Edit, Paperclip, Plus, RefreshRight, Upload, View } from "@element-plus/icons-vue";
import { isAbortError, pageItems, pageTotal, type PageResult } from "../api";
import { normalizeApiError } from "../error-handling";
import type { CapabilityFn, RequestFn } from "../page-context";
import { currencySymbol, formatSystemDate, formatSystemDateTime, systemDatePickerFormat } from "../system-settings";
import type {
  ServiceContract,
  ServiceContractAttachment,
  ServiceContractBindResult,
  ServiceContractDetail,
  ServiceContractRenewResult,
  ServiceContractStatus,
  ServiceContractSummary,
} from "../types";
import MoneyInput from "./MoneyInput.vue";
import PagedTable from "./PagedTable.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import ResourceState from "./ResourceState.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";
import SearchField from "./SearchField.vue";
import StatusTag, { type StatusTagType } from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";

type ContractWarrantyFilter = "" | "expired" | "within_30_days" | "within_90_days" | "active";

const props = defineProps<{
  can: CapabilityFn;
  request: RequestFn;
  downloadFile: (path: string, filename?: string) => Promise<void>;
  openAssetDetail: (assetId: number) => void | Promise<void>;
}>();

const { t } = useI18n();

const summary = ref<ServiceContractSummary | null>(null);
const rows = ref<ServiceContract[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const loading = ref(false);
const errorMessage = ref("");

const search = ref("");
const warrantyFilter = ref<ContractWarrantyFilter>("");
const statusFilter = ref<"" | ServiceContractStatus>("");

// Form dialog state
const formDialogOpen = ref(false);
const savingForm = ref(false);
const editingContract = ref<ServiceContract | null>(null);
const formError = ref("");
const selectedSupplierOption = ref<SearchableSelectOption | null>(null);
const form = reactive<{
  contract_no: string;
  name: string;
  supplier: number | null;
  provider_name: string;
  start_date: string;
  expiry_date: string;
  amount: string;
  sla_level: string;
  status: ServiceContractStatus;
  notes: string;
}>({
  contract_no: "",
  name: "",
  supplier: null,
  provider_name: "",
  start_date: "",
  expiry_date: "",
  amount: "",
  sla_level: "",
  status: "active",
  notes: "",
});

// Detail drawer state
const detailDrawerOpen = ref(false);
const detailLoading = ref(false);
const detailContract = ref<ServiceContractDetail | null>(null);
const detailTab = ref<"assets" | "attachments">("assets");
const bindAssetIds = ref<number[]>([]);
const bindSyncMaintenance = ref(true);
const bindingAssets = ref(false);
const uploadingAttachment = ref(false);
const attachmentNote = ref("");
const fileInputRef = ref<HTMLInputElement | null>(null);

// Renew dialog state
const renewDialogOpen = ref(false);
const renewingContract = ref<ServiceContract | null>(null);
const renewing = ref(false);
const renewError = ref("");
const renewForm = reactive<{
  mode: "extend_months" | "set_expiry_date";
  extend_months: number;
  new_expiry_date: string;
  contract_no: string;
  amount: string;
  notes: string;
  sync_assets: boolean;
}>({
  mode: "extend_months",
  extend_months: 12,
  new_expiry_date: "",
  contract_no: "",
  amount: "",
  notes: "",
  sync_assets: true,
});

let listController: AbortController | null = null;
let listRequestId = 0;

const canManage = computed(() => props.can("assets.manage"));
const dateDisplayFormat = computed(() => systemDatePickerFormat());
const hasFilters = computed(() =>
  Boolean(String(search.value ?? "").trim() || warrantyFilter.value || statusFilter.value),
);

function mapSupplierOption(item: Record<string, unknown>): SearchableSelectOption {
  const code = String(item.code ?? "").trim();
  const phone = String(item.contact_phone ?? "").trim();
  const secondary = [code, phone].filter(Boolean).join(" · ");
  return {
    value: Number(item.id),
    label: String(item.name ?? ""),
    secondary: secondary || undefined,
    data: item,
  };
}

function mapAssetOption(item: Record<string, unknown>): SearchableSelectOption {
  const assetNo = String(item.asset_no ?? "").trim();
  const name = String(item.name ?? "").trim();
  const serial = String(item.serial_number ?? "").trim();
  return {
    value: Number(item.id),
    label: assetNo && name ? `${assetNo} · ${name}` : assetNo || name,
    secondary: serial || undefined,
    data: item,
  };
}

function contractStatusTone(row: ServiceContract): StatusTagType {
  if (row.status === "terminated") return "info";
  if (row.status === "expired" || (row.days_remaining !== null && row.days_remaining < 0)) return "danger";
  if (row.days_remaining !== null && row.days_remaining <= 30) return "warning";
  return "success";
}

function contractStatusLabel(row: ServiceContract): string {
  if (row.status === "terminated") return t("contract.statusTerminated");
  if (row.status === "expired" || (row.days_remaining !== null && row.days_remaining < 0)) return t("contract.statusExpired");
  if (row.days_remaining !== null && row.days_remaining <= 30) return t("contract.expiringSoon");
  return t("contract.statusActive");
}

function daysBadgeText(days: number | null): string {
  if (days === null || days === undefined) return "";
  if (days < 0) return t("contract.overdueDays", { count: Math.abs(days) });
  if (days === 0) return t("contract.dueToday");
  return t("contract.remainingDays", { count: days });
}

function formatAmount(value: string | null | undefined): string {
  if (!value) return t("common.notAvailable");
  const num = Number(value);
  if (!Number.isFinite(num)) return `${currencySymbol()}${value}`;
  return `${currencySymbol()}${num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

async function loadSummary() {
  try {
    summary.value = await props.request<ServiceContractSummary>("/service-contracts/summary/");
  } catch {
    // Summary strip is non-blocking.
  }
}

async function loadContracts(targetPage = page.value) {
  const reqId = ++listRequestId;
  listController?.abort();
  const controller = new AbortController();
  listController = controller;
  loading.value = true;
  errorMessage.value = "";
  try {
    const params = new URLSearchParams({
      page: String(targetPage),
      page_size: String(pageSize.value),
    });
    const kw = String(search.value ?? "").trim();
    if (kw) params.set("search", kw);
    if (warrantyFilter.value) params.set("warranty", warrantyFilter.value);
    if (statusFilter.value) params.set("status", statusFilter.value);
    const payload = await props.request<PageResult<ServiceContract> | ServiceContract[]>(
      `/service-contracts/?${params.toString()}`,
      { signal: controller.signal },
    );
    if (reqId !== listRequestId) return;
    rows.value = pageItems(payload);
    total.value = pageTotal(payload);
    page.value = targetPage;
  } catch (error) {
    if (reqId !== listRequestId || controller.signal.aborted || isAbortError(error)) return;
    errorMessage.value = normalizeApiError(error).message || t("contract.loadFailed");
  } finally {
    if (reqId === listRequestId) {
      loading.value = false;
      if (listController === controller) listController = null;
    }
  }
}

function toggleKpiBucket(next: ContractWarrantyFilter) {
  warrantyFilter.value = warrantyFilter.value === next ? "" : next;
  void loadContracts(1);
}

function handleSearch() {
  void loadContracts(1);
}

function resetFilters() {
  search.value = "";
  warrantyFilter.value = "";
  statusFilter.value = "";
  void loadContracts(1);
}

function openCreate() {
  editingContract.value = null;
  formError.value = "";
  selectedSupplierOption.value = null;
  Object.assign(form, {
    contract_no: "",
    name: "",
    supplier: null,
    provider_name: "",
    start_date: "",
    expiry_date: "",
    amount: "",
    sla_level: "",
    status: "active" as ServiceContractStatus,
    notes: "",
  });
  formDialogOpen.value = true;
}

function openEdit(item: ServiceContract) {
  editingContract.value = item;
  formError.value = "";
  selectedSupplierOption.value = item.supplier
    ? { value: item.supplier, label: item.supplier_name || item.resolved_provider_name }
    : null;
  Object.assign(form, {
    contract_no: item.contract_no,
    name: item.name,
    supplier: item.supplier,
    provider_name: item.provider_name || "",
    start_date: item.start_date || "",
    expiry_date: item.expiry_date || "",
    amount: item.amount ?? "",
    sla_level: item.sla_level || "",
    status: item.status,
    notes: item.notes || "",
  });
  formDialogOpen.value = true;
}

async function submitForm() {
  const contractNo = String(form.contract_no ?? "").trim();
  const name = String(form.name ?? "").trim();
  if (!contractNo) {
    formError.value = t("contract.contractNoRequired");
    return;
  }
  if (!name) {
    formError.value = t("contract.nameRequired");
    return;
  }
  savingForm.value = true;
  formError.value = "";
  try {
    const payload = {
      contract_no: contractNo,
      name,
      supplier: form.supplier || null,
      provider_name: String(form.provider_name ?? "").trim(),
      start_date: form.start_date || null,
      expiry_date: form.expiry_date || null,
      amount: String(form.amount ?? "").trim() ? String(form.amount).trim() : null,
      sla_level: String(form.sla_level ?? "").trim(),
      status: form.status,
      notes: String(form.notes ?? "").trim(),
    };
    if (editingContract.value) {
      await props.request<ServiceContract>(`/service-contracts/${editingContract.value.id}/`, {
        method: "PATCH",
        headers: editingContract.value.revision
          ? { "If-Match": String(editingContract.value.revision) }
          : undefined,
        body: JSON.stringify(payload),
      });
      ElMessage.success(t("contract.updated"));
    } else {
      await props.request<ServiceContract>("/service-contracts/", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      ElMessage.success(t("contract.created"));
    }
    formDialogOpen.value = false;
    await Promise.all([loadContracts(editingContract.value ? page.value : 1), loadSummary()]);
    if (detailDrawerOpen.value && detailContract.value && editingContract.value?.id === detailContract.value.id) {
      await loadDetail(detailContract.value.id);
    }
  } catch (error) {
    formError.value = normalizeApiError(error).message || t("common.saveFailed");
  } finally {
    savingForm.value = false;
  }
}

async function deleteContract(item: ServiceContract) {
  try {
    await ElMessageBox.confirm(
      t("contract.deleteConfirm", { name: item.name }),
      t("common.delete"),
      { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") },
    );
  } catch {
    return;
  }
  try {
    await props.request(`/service-contracts/${item.id}/`, { method: "DELETE" });
    ElMessage.success(t("contract.deleted"));
    if (detailContract.value?.id === item.id) detailDrawerOpen.value = false;
    await Promise.all([
      loadContracts(rows.value.length === 1 && page.value > 1 ? page.value - 1 : page.value),
      loadSummary(),
    ]);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("common.deleteFailed"));
  }
}

async function loadDetail(contractId: number) {
  detailLoading.value = true;
  try {
    detailContract.value = await props.request<ServiceContractDetail>(`/service-contracts/${contractId}/`);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("contract.loadFailed"));
  } finally {
    detailLoading.value = false;
  }
}

async function openDetail(item: ServiceContract, tab: "assets" | "attachments" = "assets") {
  detailTab.value = tab;
  bindAssetIds.value = [];
  attachmentNote.value = "";
  detailDrawerOpen.value = true;
  await loadDetail(item.id);
}

async function handleBindAssets() {
  if (!detailContract.value || !bindAssetIds.value.length) return;
  bindingAssets.value = true;
  try {
    const result = await props.request<ServiceContractBindResult>(
      `/service-contracts/${detailContract.value.id}/bind-assets/`,
      {
        method: "POST",
        body: JSON.stringify({
          asset_ids: bindAssetIds.value.map((id) => Number(id)),
          sync_maintenance: bindSyncMaintenance.value,
        }),
      },
    );
    ElMessage.success(
      t("contract.bindSuccess", { bound: result.bound, synced: result.synced }),
    );
    bindAssetIds.value = [];
    await Promise.all([loadDetail(detailContract.value.id), loadContracts(page.value), loadSummary()]);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("common.saveFailed"));
  } finally {
    bindingAssets.value = false;
  }
}

async function handleUnbindAsset(assetId: number, assetNo: string) {
  if (!detailContract.value) return;
  try {
    await ElMessageBox.confirm(
      t("contract.unbindConfirm", { assetNo }),
      t("contract.unbind"),
      { type: "warning", confirmButtonText: t("contract.unbind"), cancelButtonText: t("common.cancel") },
    );
  } catch {
    return;
  }
  try {
    await props.request(`/service-contracts/${detailContract.value.id}/assets/${assetId}/`, {
      method: "DELETE",
    });
    ElMessage.success(t("contract.unbound"));
    await Promise.all([loadDetail(detailContract.value.id), loadContracts(page.value), loadSummary()]);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("common.deleteFailed"));
  }
}

function triggerFileUpload() {
  fileInputRef.value?.click();
}

async function handleFileSelected(event: Event) {
  const input = event.target as HTMLInputElement | null;
  const file = input?.files?.[0];
  if (!file || !detailContract.value) return;
  uploadingAttachment.value = true;
  try {
    const formData = new FormData();
    formData.append("file", file);
    if (String(attachmentNote.value ?? "").trim()) {
      formData.append("note", String(attachmentNote.value).trim());
    }
    await props.request<ServiceContractAttachment>(
      `/service-contracts/${detailContract.value.id}/attachments/`,
      {
        method: "POST",
        body: formData,
      },
    );
    attachmentNote.value = "";
    ElMessage.success(t("contract.attachmentUploaded"));
    await Promise.all([loadDetail(detailContract.value.id), loadContracts(page.value)]);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("contract.attachmentUploadFailed"));
  } finally {
    uploadingAttachment.value = false;
    if (input) input.value = "";
  }
}

async function handleDownloadAttachment(item: ServiceContractAttachment) {
  try {
    await props.downloadFile(item.download_url, item.original_filename);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("common.downloadFailed"));
  }
}

async function handleDeleteAttachment(item: ServiceContractAttachment) {
  if (!detailContract.value) return;
  try {
    await ElMessageBox.confirm(
      t("contract.deleteAttachmentConfirm", { name: item.original_filename }),
      t("common.delete"),
      { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") },
    );
  } catch {
    return;
  }
  try {
    await props.request(`/service-contracts/${detailContract.value.id}/attachments/${item.id}/`, {
      method: "DELETE",
    });
    ElMessage.success(t("contract.attachmentDeleted"));
    await Promise.all([loadDetail(detailContract.value.id), loadContracts(page.value)]);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("common.deleteFailed"));
  }
}

function openRenew(item: ServiceContract) {
  renewingContract.value = item;
  renewError.value = "";
  Object.assign(renewForm, {
    mode: "extend_months" as const,
    extend_months: 12,
    new_expiry_date: "",
    contract_no: "",
    amount: item.amount ?? "",
    notes: "",
    sync_assets: true,
  });
  renewDialogOpen.value = true;
}

async function submitRenew() {
  if (!renewingContract.value) return;
  if (renewForm.mode === "set_expiry_date" && !renewForm.new_expiry_date) {
    renewError.value = t("contract.newExpiryRequired");
    return;
  }
  renewing.value = true;
  renewError.value = "";
  try {
    const payload = {
      mode: renewForm.mode,
      extend_months: renewForm.mode === "extend_months" ? Number(renewForm.extend_months) : null,
      new_expiry_date: renewForm.mode === "set_expiry_date" ? renewForm.new_expiry_date : null,
      contract_no: String(renewForm.contract_no ?? "").trim(),
      amount: String(renewForm.amount ?? "").trim() ? String(renewForm.amount).trim() : null,
      notes: String(renewForm.notes ?? "").trim(),
      sync_assets: renewForm.sync_assets,
    };
    const res = await props.request<ServiceContractRenewResult>(
      `/service-contracts/${renewingContract.value.id}/renew/`,
      {
        method: "POST",
        headers: renewingContract.value.revision
          ? { "If-Match": String(renewingContract.value.revision) }
          : undefined,
        body: JSON.stringify(payload),
      },
    );
    ElMessage.success(t("contract.renewSuccess", { count: res.synced_assets }));
    renewDialogOpen.value = false;
    await Promise.all([loadContracts(page.value), loadSummary()]);
    if (detailDrawerOpen.value && detailContract.value?.id === renewingContract.value.id) {
      await loadDetail(detailContract.value.id);
    }
  } catch (error) {
    renewError.value = normalizeApiError(error).message || t("common.saveFailed");
  } finally {
    renewing.value = false;
  }
}

onMounted(() => {
  void Promise.all([loadSummary(), loadContracts(1)]);
});

onBeforeUnmount(() => {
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
            :placeholder="t('contract.searchPlaceholder')"
            :aria-label="t('contract.searchPlaceholder')"
            @search="handleSearch"
          />
        </template>
        <template #filters>
          <div class="page-toolbar__filter-group">
            <el-select
              v-model="warrantyFilter"
              class="toolbar-filter--sm"
              :placeholder="t('contract.expiryFilter')"
              clearable
              @change="handleSearch"
            >
              <el-option :label="t('contract.bucketExpired')" value="expired" />
              <el-option :label="t('contract.bucketWithin30')" value="within_30_days" />
              <el-option :label="t('contract.bucketWithin90')" value="within_90_days" />
              <el-option :label="t('contract.statusActive')" value="active" />
            </el-select>
            <el-select
              v-model="statusFilter"
              class="toolbar-filter--sm"
              :placeholder="t('common.status')"
              clearable
              @change="handleSearch"
            >
              <el-option :label="t('contract.statusActive')" value="active" />
              <el-option :label="t('contract.statusExpired')" value="expired" />
              <el-option :label="t('contract.statusTerminated')" value="terminated" />
            </el-select>
          </div>
        </template>
        <template v-if="canManage" #primary>
          <el-button class="page-primary-action" type="primary" :icon="Plus" @click="openCreate">
            {{ t("contract.add") }}
          </el-button>
        </template>
      </PageToolbar>
    </template>

    <PageContent surface>
      <div v-if="summary" class="contract-kpi-strip">
        <button
          type="button"
          class="contract-kpi-card"
          :class="{ 'is-active': warrantyFilter === '' }"
          @click="toggleKpiBucket('')"
        >
          <span class="contract-kpi-card__label">{{ t("contract.kpiTotal") }}</span>
          <strong class="contract-kpi-card__value">{{ summary.total }}</strong>
        </button>
        <button
          type="button"
          class="contract-kpi-card is-danger"
          :class="{ 'is-active': warrantyFilter === 'expired' }"
          @click="toggleKpiBucket('expired')"
        >
          <span class="contract-kpi-card__label">{{ t("contract.bucketExpired") }}</span>
          <strong class="contract-kpi-card__value">{{ summary.expired }}</strong>
        </button>
        <button
          type="button"
          class="contract-kpi-card is-warning"
          :class="{ 'is-active': warrantyFilter === 'within_30_days' }"
          @click="toggleKpiBucket('within_30_days')"
        >
          <span class="contract-kpi-card__label">{{ t("contract.bucketWithin30") }}</span>
          <strong class="contract-kpi-card__value">{{ summary.within_30_days }}</strong>
        </button>
        <button
          type="button"
          class="contract-kpi-card"
          :class="{ 'is-active': warrantyFilter === 'within_90_days' }"
          @click="toggleKpiBucket('within_90_days')"
        >
          <span class="contract-kpi-card__label">{{ t("contract.bucketWithin90") }}</span>
          <strong class="contract-kpi-card__value">{{ summary.within_90_days }}</strong>
        </button>
        <div class="contract-kpi-card is-static">
          <span class="contract-kpi-card__label">{{ t("contract.kpiCoveredAssets") }}</span>
          <strong class="contract-kpi-card__value">{{ summary.covered_assets }}</strong>
        </div>
      </div>

      <ResourceState :error="errorMessage && !rows.length ? errorMessage : ''" @retry="loadContracts(page)">
        <PagedTable
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          @update:current-page="(p: number) => loadContracts(p)"
          @update:page-size="() => loadContracts(1)"
        >
          <el-table v-loading="loading" :data="rows" table-layout="fixed">
            <template #empty>
              <span v-if="loading">{{ t("common.loadingData") }}</span>
              <el-empty v-else :image-size="56" :description="hasFilters ? t('contract.noMatching') : t('contract.empty')">
                <el-button v-if="hasFilters" link type="primary" @click="resetFilters">{{ t("common.clearFilters") }}</el-button>
                <el-button v-else-if="canManage" type="primary" size="small" @click="openCreate">{{ t("contract.add") }}</el-button>
              </el-empty>
            </template>
            <el-table-column :label="t('contract.contractTitle')" min-width="200" show-overflow-tooltip>
              <template #default="{ row }">
                <div class="contract-title-cell">
                  <el-button link type="primary" class="contract-title-cell__link" @click="openDetail(row)">
                    {{ row.name }}
                  </el-button>
                  <span class="contract-title-cell__no">{{ row.contract_no }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('contract.provider')" min-width="140" show-overflow-tooltip>
              <template #default="{ row }">{{ row.resolved_provider_name || t("common.notAvailable") }}</template>
            </el-table-column>
            <el-table-column :label="t('contract.slaLevel')" width="110" show-overflow-tooltip>
              <template #default="{ row }">{{ row.sla_level || t("common.notAvailable") }}</template>
            </el-table-column>
            <el-table-column :label="t('contract.expiryDate')" width="150">
              <template #default="{ row }">
                <div class="contract-date-cell">
                  <span class="contract-tabular">{{ row.expiry_date ? formatSystemDate(row.expiry_date) : t("common.notAvailable") }}</span>
                  <span v-if="row.days_remaining !== null && row.status !== 'terminated'" class="contract-date-cell__sub">
                    {{ daysBadgeText(row.days_remaining) }}
                  </span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('common.status')" width="96">
              <template #default="{ row }">
                <StatusTag :type="contractStatusTone(row)" :label="contractStatusLabel(row)" />
              </template>
            </el-table-column>
            <el-table-column :label="t('contract.amount')" width="118" align="right">
              <template #default="{ row }">
                <span class="contract-tabular">{{ formatAmount(row.amount) }}</span>
              </template>
            </el-table-column>
            <el-table-column :label="t('contract.assetsCount')" width="84" align="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openDetail(row, 'assets')">
                  <span class="contract-tabular">{{ row.assets_count }}</span>
                </el-button>
              </template>
            </el-table-column>
            <el-table-column :label="t('contract.attachments')" width="78" align="right">
              <template #default="{ row }">
                <el-button link @click="openDetail(row, 'attachments')">
                  <el-icon style="margin-right: 2px"><Paperclip /></el-icon>
                  <span class="contract-tabular">{{ row.attachments_count }}</span>
                </el-button>
              </template>
            </el-table-column>
            <el-table-column :label="t('common.operation')" fixed="right" :width="canManage ? 148 : 68">
              <template #default="{ row }">
                <div class="ep-table-actions">
                  <el-button-group>
                    <TableIconButton :icon="View" :label="t('common.details')" @click="openDetail(row)" />
                    <TableIconButton v-if="canManage" :icon="RefreshRight" :label="t('contract.renew')" type="success" @click="openRenew(row)" />
                    <TableIconButton v-if="canManage" :icon="Edit" :label="t('common.edit')" type="primary" @click="openEdit(row)" />
                    <TableIconButton v-if="canManage" :icon="Delete" :label="t('common.delete')" type="danger" @click="deleteContract(row)" />
                  </el-button-group>
                </div>
              </template>
            </el-table-column>
          </el-table>
        </PagedTable>
      </ResourceState>
    </PageContent>

    <!-- Create / Edit Contract Dialog -->
    <el-dialog
      v-model="formDialogOpen"
      :title="editingContract ? t('contract.edit') : t('contract.add')"
      width="600px"
      destroy-on-close
    >
      <el-alert v-if="formError" :title="formError" type="error" show-icon :closable="false" style="margin-bottom: 14px" />
      <el-form label-position="top" @submit.prevent="submitForm">
        <div class="contract-form-grid">
          <el-form-item :label="t('contract.contractNo')" required>
            <el-input v-model="form.contract_no" maxlength="100" :placeholder="t('contract.contractNoPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('contract.name')" required>
            <el-input v-model="form.name" maxlength="180" :placeholder="t('contract.namePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('contract.supplier')">
            <SearchableSelect
              v-model="form.supplier"
              :request="request"
              endpoint="/suppliers/"
              :map-option="mapSupplierOption"
              :selected-option="selectedSupplierOption"
              :min-search-length="1"
              :placeholder="t('contract.supplierPlaceholder')"
            />
          </el-form-item>
          <el-form-item :label="t('contract.providerFallback')">
            <el-input v-model="form.provider_name" maxlength="160" :placeholder="t('contract.providerFallbackPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('contract.startDate')">
            <el-date-picker
              v-model="form.start_date"
              type="date"
              value-format="YYYY-MM-DD"
              :format="dateDisplayFormat"
              style="width: 100%"
              clearable
            />
          </el-form-item>
          <el-form-item :label="t('contract.expiryDate')">
            <el-date-picker
              v-model="form.expiry_date"
              type="date"
              value-format="YYYY-MM-DD"
              :format="dateDisplayFormat"
              style="width: 100%"
              clearable
            />
          </el-form-item>
          <el-form-item :label="t('contract.amount')">
            <MoneyInput v-model="form.amount" :placeholder="t('contract.amountPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('contract.slaLevel')">
            <el-input v-model="form.sla_level" maxlength="80" :placeholder="t('contract.slaPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('common.status')">
            <el-select v-model="form.status" style="width: 100%">
              <el-option :label="t('contract.statusActive')" value="active" />
              <el-option :label="t('contract.statusExpired')" value="expired" />
              <el-option :label="t('contract.statusTerminated')" value="terminated" />
            </el-select>
          </el-form-item>
        </div>
        <el-form-item :label="t('common.notes')">
          <el-input v-model="form.notes" type="textarea" :rows="3" maxlength="2000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formDialogOpen = false">{{ t("common.cancel") }}</el-button>
        <el-button type="primary" :loading="savingForm" @click="submitForm">{{ t("common.save") }}</el-button>
      </template>
    </el-dialog>

    <!-- Contract Detail Drawer (Bound Assets + Attachments) -->
    <el-drawer
      v-model="detailDrawerOpen"
      :title="detailContract ? `${detailContract.name} (${detailContract.contract_no})` : t('contract.detailTitle')"
      size="680px"
      destroy-on-close
    >
      <div v-loading="detailLoading" class="contract-drawer-body">
        <template v-if="detailContract">
          <div class="contract-drawer-header">
            <div class="contract-drawer-meta">
              <StatusTag :type="contractStatusTone(detailContract)" :label="contractStatusLabel(detailContract)" />
              <span v-if="detailContract.sla_level" class="contract-meta-chip">SLA: {{ detailContract.sla_level }}</span>
              <span class="contract-meta-chip">{{ detailContract.resolved_provider_name || t("common.notAvailable") }}</span>
            </div>
            <div v-if="canManage" class="contract-drawer-actions">
              <el-button size="small" type="success" plain :icon="RefreshRight" @click="openRenew(detailContract)">
                {{ t("contract.renew") }}
              </el-button>
              <el-button size="small" :icon="Edit" @click="openEdit(detailContract)">
                {{ t("common.edit") }}
              </el-button>
            </div>
          </div>

          <el-descriptions :column="2" border size="small" style="margin-bottom: 16px">
            <el-descriptions-item :label="t('contract.startDate')">
              {{ detailContract.start_date ? formatSystemDate(detailContract.start_date) : t("common.notAvailable") }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('contract.expiryDate')">
              {{ detailContract.expiry_date ? formatSystemDate(detailContract.expiry_date) : t("common.notAvailable") }}
              <span v-if="detailContract.days_remaining !== null" class="contract-date-inline">
                ({{ daysBadgeText(detailContract.days_remaining) }})
              </span>
            </el-descriptions-item>
            <el-descriptions-item :label="t('contract.amount')">
              {{ formatAmount(detailContract.amount) }}
            </el-descriptions-item>
            <el-descriptions-item :label="t('contract.assetsCount')">
              {{ detailContract.bound_assets.length }}
            </el-descriptions-item>
            <el-descriptions-item v-if="detailContract.notes" :label="t('common.notes')" :span="2">
              <span style="white-space: pre-wrap">{{ detailContract.notes }}</span>
            </el-descriptions-item>
          </el-descriptions>

          <el-tabs v-model="detailTab">
            <el-tab-pane :label="`${t('contract.tabAssets')} (${detailContract.bound_assets.length})`" name="assets">
              <div v-if="canManage" class="contract-bind-box">
                <SearchableSelect
                  v-model="bindAssetIds"
                  :request="request"
                  endpoint="/assets/"
                  :base-query="{ compact: 1 }"
                  :map-option="mapAssetOption"
                  :min-search-length="1"
                  multiple
                  :placeholder="t('contract.selectAssetsPlaceholder')"
                />
                <div class="contract-bind-box__footer">
                  <el-checkbox v-model="bindSyncMaintenance">
                    {{ t("contract.syncMaintenanceOnBind") }}
                  </el-checkbox>
                  <el-button
                    type="primary"
                    size="small"
                    :disabled="!bindAssetIds.length"
                    :loading="bindingAssets"
                    @click="handleBindAssets"
                  >
                    {{ t("contract.bindAssets") }}
                  </el-button>
                </div>
              </div>

              <el-table :data="detailContract.bound_assets" size="small" table-layout="fixed">
                <template #empty>
                  <el-empty :image-size="48" :description="t('contract.noBoundAssets')" />
                </template>
                <el-table-column :label="t('asset.code')" width="130" show-overflow-tooltip>
                  <template #default="{ row }">
                    <el-button link type="primary" @click="openAssetDetail(row.asset_id)">
                      {{ row.asset_no }}
                    </el-button>
                  </template>
                </el-table-column>
                <el-table-column :label="t('common.name')" min-width="140" show-overflow-tooltip>
                  <template #default="{ row }">{{ row.asset_name }}</template>
                </el-table-column>
                <el-table-column :label="t('asset.location')" min-width="140" show-overflow-tooltip>
                  <template #default="{ row }">{{ row.location || t("common.notAvailable") }}</template>
                </el-table-column>
                <el-table-column :label="t('contract.assetWarranty')" width="106">
                  <template #default="{ row }">
                    <span class="contract-tabular">{{ row.warranty_expiry ? formatSystemDate(row.warranty_expiry) : t("common.notAvailable") }}</span>
                  </template>
                </el-table-column>
                <el-table-column v-if="canManage" :label="t('common.operation')" width="68" align="right">
                  <template #default="{ row }">
                    <el-button link type="danger" size="small" @click="handleUnbindAsset(row.asset_id, row.asset_no)">
                      {{ t("contract.unbind") }}
                    </el-button>
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>

            <el-tab-pane :label="`${t('contract.tabAttachments')} (${detailContract.attachments.length})`" name="attachments">
              <div v-if="canManage" class="contract-upload-box">
                <input
                  ref="fileInputRef"
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,.webp,.heic,.heif,.doc,.docx,.xls,.xlsx"
                  style="display: none"
                  @change="handleFileSelected"
                />
                <el-input
                  v-model="attachmentNote"
                  size="small"
                  maxlength="255"
                  :placeholder="t('contract.attachmentNotePlaceholder')"
                />
                <el-button
                  type="primary"
                  size="small"
                  :icon="Upload"
                  :loading="uploadingAttachment"
                  @click="triggerFileUpload"
                >
                  {{ t("contract.uploadAttachment") }}
                </el-button>
              </div>

              <el-table :data="detailContract.attachments" size="small" table-layout="fixed">
                <template #empty>
                  <el-empty :image-size="48" :description="t('contract.noAttachments')" />
                </template>
                <el-table-column :label="t('contract.fileName')" min-width="190" show-overflow-tooltip>
                  <template #default="{ row }">
                    <div class="contract-file-cell">
                      <span>{{ row.original_filename }}</span>
                      <span v-if="row.note" class="contract-file-cell__note">{{ row.note }}</span>
                    </div>
                  </template>
                </el-table-column>
                <el-table-column :label="t('contract.fileSize')" width="84" align="right">
                  <template #default="{ row }"><span class="contract-tabular">{{ formatFileSize(row.size_bytes) }}</span></template>
                </el-table-column>
                <el-table-column :label="t('contract.uploadedAt')" width="145">
                  <template #default="{ row }"><span class="contract-tabular">{{ formatSystemDateTime(row.uploaded_at) }}</span></template>
                </el-table-column>
                <el-table-column :label="t('common.operation')" width="92" align="right">
                  <template #default="{ row }">
                    <el-button-group>
                      <TableIconButton :icon="Download" :label="t('common.download')" type="primary" @click="handleDownloadAttachment(row)" />
                      <TableIconButton v-if="canManage" :icon="Delete" :label="t('common.delete')" type="danger" @click="handleDeleteAttachment(row)" />
                    </el-button-group>
                  </template>
                </el-table-column>
              </el-table>
            </el-tab-pane>
          </el-tabs>
        </template>
      </div>
    </el-drawer>

    <!-- Renew Contract Dialog -->
    <el-dialog
      v-model="renewDialogOpen"
      :title="t('contract.renewTitle')"
      width="480px"
      destroy-on-close
    >
      <el-alert v-if="renewError" :title="renewError" type="error" show-icon :closable="false" style="margin-bottom: 14px" />
      <p v-if="renewingContract" class="contract-renew-summary">
        {{ renewingContract.name }} · {{ renewingContract.contract_no }}
        <span v-if="renewingContract.expiry_date">
          ({{ t("contract.currentExpiry") }}: {{ formatSystemDate(renewingContract.expiry_date) }})
        </span>
      </p>
      <el-form label-position="top">
        <el-form-item :label="t('contract.renewMode')">
          <el-radio-group v-model="renewForm.mode">
            <el-radio value="extend_months">{{ t("contract.renewExtendMonths") }}</el-radio>
            <el-radio value="set_expiry_date">{{ t("contract.renewSetDate") }}</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="renewForm.mode === 'extend_months'" :label="t('contract.extendMonths')">
          <el-input-number v-model="renewForm.extend_months" :min="1" :max="120" style="width: 100%" />
        </el-form-item>
        <el-form-item v-else :label="t('contract.newExpiryDate')">
          <el-date-picker
            v-model="renewForm.new_expiry_date"
            type="date"
            value-format="YYYY-MM-DD"
            :format="dateDisplayFormat"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item :label="t('contract.newContractNoOptional')">
          <el-input v-model="renewForm.contract_no" maxlength="100" :placeholder="t('contract.keepCurrentHint')" />
        </el-form-item>
        <el-form-item :label="t('contract.amount')">
          <MoneyInput v-model="renewForm.amount" />
        </el-form-item>
        <el-form-item :label="t('contract.renewNotes')">
          <el-input v-model="renewForm.notes" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
        <el-checkbox v-model="renewForm.sync_assets">
          {{ t("contract.syncAssetsOnRenew") }}
        </el-checkbox>
      </el-form>
      <template #footer>
        <el-button @click="renewDialogOpen = false">{{ t("common.cancel") }}</el-button>
        <el-button type="primary" :loading="renewing" @click="submitRenew">{{ t("contract.confirmRenew") }}</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<style scoped>
.contract-kpi-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 14px;
}
.contract-kpi-card {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding: 12px 14px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-blank);
  cursor: pointer;
  text-align: left;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}
.contract-kpi-card:hover:not(.is-static) {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-fill-color-light);
}
.contract-kpi-card.is-active {
  border-color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
}
.contract-kpi-card.is-static {
  cursor: default;
}
.contract-kpi-card__label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.contract-kpi-card__value {
  font-size: 20px;
  font-weight: 600;
  color: var(--el-text-color-primary);
  font-variant-numeric: tabular-nums;
}
.contract-kpi-card.is-danger .contract-kpi-card__value {
  color: var(--el-color-danger);
}
.contract-kpi-card.is-warning .contract-kpi-card__value {
  color: var(--el-color-warning);
}
.contract-title-cell,
.contract-date-cell,
.contract-file-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.contract-title-cell__link {
  justify-content: flex-start;
  padding: 0;
  height: auto;
  font-weight: 500;
}
.contract-title-cell__no,
.contract-date-cell__sub,
.contract-file-cell__note {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.contract-tabular {
  font-variant-numeric: tabular-nums;
}
.contract-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 14px;
}
.contract-drawer-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}
.contract-drawer-meta {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.contract-meta-chip {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  background: var(--el-fill-color-light);
  padding: 2px 8px;
  border-radius: 4px;
}
.contract-drawer-actions {
  display: flex;
  gap: 8px;
}
.contract-date-inline {
  margin-left: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.contract-bind-box {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 12px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
  margin-bottom: 12px;
}
.contract-bind-box__footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.contract-upload-box {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.contract-renew-summary {
  margin: 0 0 14px;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
@media (max-width: 900px) {
  .contract-kpi-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 640px) {
  .contract-form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
