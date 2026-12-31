<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ElMessage, ElMessageBox } from "element-plus";
import { Delete, Edit, Plus } from "@element-plus/icons-vue";
import { isAbortError, pageItems, pageTotal, type PageResult } from "../api";
import { normalizeApiError } from "../error-handling";
import type { CapabilityFn, RequestFn } from "../page-context";
import type { Supplier, SupplierType } from "../types";
import PagedTable from "./PagedTable.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import ResourceState from "./ResourceState.vue";
import SearchField from "./SearchField.vue";
import StatusTag, { type StatusTagType } from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";

const props = defineProps<{
  can: CapabilityFn;
  request: RequestFn;
}>();

const { t } = useI18n();

const rows = ref<Supplier[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const loading = ref(false);
const errorMessage = ref("");

const search = ref("");
const typeFilter = ref<"" | SupplierType>("");
const activeFilter = ref<"" | "true" | "false">("");

const dialogOpen = ref(false);
const saving = ref(false);
const editing = ref<Supplier | null>(null);
const formError = ref("");

const form = reactive<{
  name: string;
  code: string;
  supplier_type: SupplierType;
  contact_name: string;
  contact_phone: string;
  contact_email: string;
  address: string;
  website: string;
  is_active: boolean;
  notes: string;
}>({
  name: "",
  code: "",
  supplier_type: "both",
  contact_name: "",
  contact_phone: "",
  contact_email: "",
  address: "",
  website: "",
  is_active: true,
  notes: "",
});

let listController: AbortController | null = null;
let listRequestId = 0;

const canManage = computed(() => props.can("assets.manage"));

const hasFilters = computed(() =>
  Boolean(String(search.value ?? "").trim() || typeFilter.value || activeFilter.value),
);

function supplierTypeLabel(value: SupplierType): string {
  if (value === "vendor") return t("supplier.typeVendor");
  if (value === "maintainer") return t("supplier.typeMaintainer");
  return t("supplier.typeBoth");
}

function supplierTypeTone(value: SupplierType): StatusTagType {
  if (value === "vendor") return "info";
  if (value === "maintainer") return "warning";
  return "success";
}

async function loadSuppliers(targetPage = page.value) {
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
    if (typeFilter.value) params.set("supplier_type", typeFilter.value);
    if (activeFilter.value) params.set("is_active", activeFilter.value);
    const payload = await props.request<PageResult<Supplier> | Supplier[]>(
      `/suppliers/?${params.toString()}`,
      { signal: controller.signal },
    );
    if (reqId !== listRequestId) return;
    rows.value = pageItems(payload);
    total.value = pageTotal(payload);
    page.value = targetPage;
  } catch (error) {
    if (reqId !== listRequestId || controller.signal.aborted || isAbortError(error)) return;
    errorMessage.value = normalizeApiError(error).message || t("supplier.loadFailed");
  } finally {
    if (reqId === listRequestId) {
      loading.value = false;
      if (listController === controller) listController = null;
    }
  }
}

function handleSearch() {
  void loadSuppliers(1);
}

function resetFilters() {
  search.value = "";
  typeFilter.value = "";
  activeFilter.value = "";
  void loadSuppliers(1);
}

function openCreate() {
  editing.value = null;
  formError.value = "";
  Object.assign(form, {
    name: "",
    code: "",
    supplier_type: "both" as SupplierType,
    contact_name: "",
    contact_phone: "",
    contact_email: "",
    address: "",
    website: "",
    is_active: true,
    notes: "",
  });
  dialogOpen.value = true;
}

function openEdit(item: Supplier) {
  editing.value = item;
  formError.value = "";
  Object.assign(form, {
    name: item.name,
    code: item.code || "",
    supplier_type: item.supplier_type,
    contact_name: item.contact_name || "",
    contact_phone: item.contact_phone || "",
    contact_email: item.contact_email || "",
    address: item.address || "",
    website: item.website || "",
    is_active: item.is_active,
    notes: item.notes || "",
  });
  dialogOpen.value = true;
}

async function submitForm() {
  const name = String(form.name ?? "").trim();
  if (!name) {
    formError.value = t("supplier.nameRequired");
    return;
  }
  saving.value = true;
  formError.value = "";
  try {
    const payload = {
      name,
      code: String(form.code ?? "").trim(),
      supplier_type: form.supplier_type,
      contact_name: String(form.contact_name ?? "").trim(),
      contact_phone: String(form.contact_phone ?? "").trim(),
      contact_email: String(form.contact_email ?? "").trim(),
      address: String(form.address ?? "").trim(),
      website: String(form.website ?? "").trim(),
      is_active: form.is_active,
      notes: String(form.notes ?? "").trim(),
    };
    if (editing.value) {
      await props.request<Supplier>(`/suppliers/${editing.value.id}/`, {
        method: "PATCH",
        headers: editing.value.revision ? { "If-Match": String(editing.value.revision) } : undefined,
        body: JSON.stringify(payload),
      });
      ElMessage.success(t("supplier.updated"));
    } else {
      await props.request<Supplier>("/suppliers/", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      ElMessage.success(t("supplier.created"));
    }
    dialogOpen.value = false;
    await loadSuppliers(editing.value ? page.value : 1);
  } catch (error) {
    formError.value = normalizeApiError(error).message || t("common.saveFailed");
  } finally {
    saving.value = false;
  }
}

async function removeSupplier(item: Supplier) {
  try {
    await ElMessageBox.confirm(
      t("supplier.deleteConfirm", { name: item.name }),
      t("common.delete"),
      { type: "warning", confirmButtonText: t("common.delete"), cancelButtonText: t("common.cancel") },
    );
  } catch {
    return;
  }
  try {
    await props.request(`/suppliers/${item.id}/`, { method: "DELETE" });
    ElMessage.success(t("supplier.deleted"));
    await loadSuppliers(rows.value.length === 1 && page.value > 1 ? page.value - 1 : page.value);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("common.deleteFailed"));
  }
}

onMounted(() => {
  void loadSuppliers(1);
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
            :placeholder="t('supplier.searchPlaceholder')"
            :aria-label="t('supplier.searchPlaceholder')"
            @search="handleSearch"
          />
        </template>
        <template #filters>
          <div class="page-toolbar__filter-group">
            <el-select
              v-model="typeFilter"
              class="toolbar-filter--sm"
              :placeholder="t('supplier.type')"
              clearable
              @change="handleSearch"
            >
              <el-option :label="t('supplier.typeBoth')" value="both" />
              <el-option :label="t('supplier.typeVendor')" value="vendor" />
              <el-option :label="t('supplier.typeMaintainer')" value="maintainer" />
            </el-select>
            <el-select
              v-model="activeFilter"
              class="toolbar-filter--sm"
              :placeholder="t('common.status')"
              clearable
              @change="handleSearch"
            >
              <el-option :label="t('common.enabled')" value="true" />
              <el-option :label="t('common.disabled')" value="false" />
            </el-select>
          </div>
        </template>
        <template v-if="canManage" #primary>
          <el-button class="page-primary-action" type="primary" :icon="Plus" @click="openCreate">
            {{ t("supplier.add") }}
          </el-button>
        </template>
      </PageToolbar>
    </template>

    <PageContent surface>
      <ResourceState :error="errorMessage && !rows.length ? errorMessage : ''" @retry="loadSuppliers(page)">
        <PagedTable
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          @update:current-page="(p: number) => loadSuppliers(p)"
          @update:page-size="() => loadSuppliers(1)"
        >
          <el-table v-loading="loading" :data="rows" table-layout="fixed">
            <template #empty>
              <span v-if="loading">{{ t("common.loadingData") }}</span>
              <el-empty v-else :image-size="56" :description="hasFilters ? t('supplier.noMatching') : t('supplier.empty')">
                <el-button v-if="hasFilters" link type="primary" @click="resetFilters">{{ t("common.clearFilters") }}</el-button>
                <el-button v-else-if="canManage" type="primary" size="small" @click="openCreate">{{ t("supplier.add") }}</el-button>
              </el-empty>
            </template>
            <el-table-column :label="t('supplier.name')" min-width="180" show-overflow-tooltip>
              <template #default="{ row }">
                <div class="supplier-name-cell">
                  <span class="supplier-name-cell__primary">{{ row.name }}</span>
                  <span v-if="row.code" class="supplier-name-cell__code">{{ row.code }}</span>
                </div>
              </template>
            </el-table-column>
            <el-table-column :label="t('supplier.type')" width="118">
              <template #default="{ row }">
                <StatusTag :type="supplierTypeTone(row.supplier_type)" :label="supplierTypeLabel(row.supplier_type)" />
              </template>
            </el-table-column>
            <el-table-column :label="t('supplier.contactName')" width="120" show-overflow-tooltip>
              <template #default="{ row }">{{ row.contact_name || t("common.notAvailable") }}</template>
            </el-table-column>
            <el-table-column :label="t('supplier.contactPhone')" width="145" show-overflow-tooltip>
              <template #default="{ row }"><span class="supplier-tabular">{{ row.contact_phone || t("common.notAvailable") }}</span></template>
            </el-table-column>
            <el-table-column :label="t('supplier.contactEmail')" min-width="160" show-overflow-tooltip>
              <template #default="{ row }">{{ row.contact_email || t("common.notAvailable") }}</template>
            </el-table-column>
            <el-table-column :label="t('supplier.contractsCount')" width="96" align="right">
              <template #default="{ row }"><span class="supplier-tabular">{{ row.contracts_count }}</span></template>
            </el-table-column>
            <el-table-column :label="t('common.status')" width="88">
              <template #default="{ row }">
                <StatusTag :type="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('common.enabled') : t('common.disabled')" />
              </template>
            </el-table-column>
            <el-table-column v-if="canManage" :label="t('common.operation')" fixed="right" width="96">
              <template #default="{ row }">
                <div class="ep-table-actions">
                  <el-button-group>
                    <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" @click="openEdit(row)" />
                    <TableIconButton :icon="Delete" :label="t('common.delete')" type="danger" @click="removeSupplier(row)" />
                  </el-button-group>
                </div>
              </template>
            </el-table-column>
          </el-table>
        </PagedTable>
      </ResourceState>
    </PageContent>

    <el-dialog
      v-model="dialogOpen"
      :title="editing ? t('supplier.edit') : t('supplier.add')"
      width="560px"
      destroy-on-close
    >
      <el-alert v-if="formError" :title="formError" type="error" show-icon :closable="false" style="margin-bottom: 14px" />
      <el-form label-position="top" @submit.prevent="submitForm">
        <div class="supplier-form-grid">
          <el-form-item :label="t('supplier.name')" required>
            <el-input v-model="form.name" maxlength="160" :placeholder="t('supplier.namePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('supplier.code')">
            <el-input v-model="form.code" maxlength="40" :placeholder="t('supplier.codePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('supplier.type')">
            <el-select v-model="form.supplier_type" style="width: 100%">
              <el-option :label="t('supplier.typeBoth')" value="both" />
              <el-option :label="t('supplier.typeVendor')" value="vendor" />
              <el-option :label="t('supplier.typeMaintainer')" value="maintainer" />
            </el-select>
          </el-form-item>
          <el-form-item :label="t('common.status')">
            <el-switch
              v-model="form.is_active"
              :active-text="t('common.enabled')"
              :inactive-text="t('common.disabled')"
            />
          </el-form-item>
          <el-form-item :label="t('supplier.contactName')">
            <el-input v-model="form.contact_name" maxlength="80" />
          </el-form-item>
          <el-form-item :label="t('supplier.contactPhone')">
            <el-input v-model="form.contact_phone" maxlength="60" :placeholder="t('supplier.phonePlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('supplier.contactEmail')">
            <el-input v-model="form.contact_email" maxlength="254" />
          </el-form-item>
          <el-form-item :label="t('supplier.website')">
            <el-input v-model="form.website" maxlength="255" placeholder="https://" />
          </el-form-item>
        </div>
        <el-form-item :label="t('supplier.address')">
          <el-input v-model="form.address" maxlength="255" />
        </el-form-item>
        <el-form-item :label="t('common.notes')">
          <el-input v-model="form.notes" type="textarea" :rows="3" maxlength="2000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen = false">{{ t("common.cancel") }}</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">{{ t("common.save") }}</el-button>
      </template>
    </el-dialog>
  </PageContainer>
</template>

<style scoped>
.supplier-name-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.supplier-name-cell__primary {
  font-weight: 500;
  color: var(--el-text-color-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.supplier-name-cell__code {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
}
.supplier-tabular {
  font-variant-numeric: tabular-nums;
}
.supplier-form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 14px;
}
@media (max-width: 640px) {
  .supplier-form-grid {
    grid-template-columns: 1fr;
  }
}
</style>
