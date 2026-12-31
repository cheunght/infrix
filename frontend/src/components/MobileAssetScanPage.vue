<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useI18n } from "vue-i18n";
import { ElMessage } from "element-plus";
import {
  ArrowLeft,
  Camera,
  Check,
  CopyDocument,
  Download,
  Grid,
  Link,
  Location,
  Paperclip,
  Warning,
} from "@element-plus/icons-vue";
import { isAbortError, pageItems, type PageResult } from "../api";
import { assetLocationLabel, parseAssetQrValue } from "../asset-qr";
import { normalizeApiError } from "../error-handling";
import type { PageContext } from "../page-context";
import { statusLabel, statusTone } from "../status";
import { formatSystemDate, formatSystemDateTime } from "../system-settings";
import type { Asset, AssetAttachment, AssetDetail, FaultEvent, InventoryItem, InventoryTask } from "../types";
import AssetQrScanner from "./AssetQrScanner.vue";
import StatusTag, { type StatusTagType } from "./StatusTag.vue";

const props = defineProps<{ context: PageContext }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const { request, can, downloadFile } = props.context;

const assetId = computed(() => {
  const raw = String(route.params.id ?? "").trim();
  if (!/^\d+$/.test(raw)) return null;
  const parsed = Number(raw);
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
});

const asset = ref<AssetDetail | null>(null);
const loading = ref(false);
const errorMessage = ref("");

const activeInventoryItems = ref<InventoryItem[]>([]);
const inProgressTaskIds = ref<Set<number>>(new Set());
const faults = ref<FaultEvent[]>([]);
const attachments = ref<AssetAttachment[]>([]);
const activeTab = ref<"repairs" | "attachments">("repairs");

// Quick fault modal
const faultDialogOpen = ref(false);
const faultSaving = ref(false);
const faultError = ref("");
const faultForm = reactive({
  reason: "",
  description: "",
});

// Inventory check-in modal
const inventoryDialogOpen = ref(false);
const inventorySaving = ref(false);
const inventoryError = ref("");
const selectedInventoryItemId = ref<number | null>(null);
const inventoryNote = ref("");
const inventoryCheckStatus = ref<"normal" | "info_mismatch" | "not_found" | "other">("normal");

// Camera photo upload
const photoInputRef = ref<HTMLInputElement | null>(null);
const photoUploading = ref(false);

// Scan next dialog
const scanDialogOpen = ref(false);
const scanLoading = ref(false);
const scanError = ref("");

let detailController: AbortController | null = null;
let loadSeq = 0;

const canReportFault = computed(() => can("faults.manage") && !asset.value?.archived_at);
const canUploadPhoto = computed(() => can("assets.manage") && !asset.value?.archived_at);
const canCheckInventory = computed(() => can("inventory.manage") && !asset.value?.archived_at);
const canViewInventory = computed(() => can("inventory.view"));
const canViewFaults = computed(() => can("faults.view"));

const inProgressInventoryItems = computed(() =>
  activeInventoryItems.value.filter((item) => inProgressTaskIds.value.has(item.task)),
);

const pendingInventoryItems = computed(() =>
  inProgressInventoryItems.value.filter((item) => item.status === "pending"),
);

type IpEntry = {
  key: string;
  role: string;
  label: string;
  address: string;
  isOob: boolean;
};

const ipEntries = computed<IpEntry[]>(() => {
  const current = asset.value;
  if (!current) return [];
  const entries: IpEntry[] = [];
  const seen = new Set<string>();
  const addEntry = (role: string, address: string | null | undefined) => {
    const clean = String(address ?? "").trim();
    if (!clean) return;
    const dedupeKey = `${role}:${clean}`;
    if (seen.has(dedupeKey)) return;
    seen.add(dedupeKey);
    const label =
      role === "management"
        ? t("asset.managementIp")
        : role === "oob"
          ? t("asset.oobIp")
          : role === "business"
            ? t("asset.businessIp")
            : role;
    entries.push({
      key: dedupeKey,
      role,
      label,
      address: clean,
      isOob: role === "oob",
    });
  };
  if (Array.isArray(current.network_addresses)) {
    for (const net of current.network_addresses) {
      addEntry(net.role, net.address);
    }
  }
  addEntry("management", current.management_ip);
  addEntry("oob", current.oob_ip);
  addEntry("business", current.business_ip);
  return entries;
});

const warrantyInfo = computed<{ label: string; tone: StatusTagType; dateText: string } | null>(() => {
  const current = asset.value;
  if (!current) return null;
  const expiry = current.maintenance_expiry_date || current.maintenance_contracts?.[0]?.expiry_date || null;
  if (!expiry) return null;
  const parsed = Date.parse(`${expiry}T00:00:00`);
  if (Number.isNaN(parsed)) return null;
  const diffDays = Math.ceil((parsed - Date.now()) / (24 * 3600 * 1000));
  const dateText = formatSystemDate(expiry) || expiry;
  if (diffDays < 0) {
    return { label: t("mobileScan.warrantyExpired"), tone: "danger", dateText };
  }
  if (diffDays <= 30) {
    return { label: t("mobileScan.warrantyExpiring", { count: diffDays }), tone: "warning", dateText };
  }
  return { label: t("mobileScan.warrantyValid"), tone: "success", dateText };
});

const locationText = computed(() => (asset.value ? assetLocationLabel(asset.value) : "—"));

const modelSubtitle = computed(() => {
  const current = asset.value;
  if (!current) return "";
  return [current.manufacturer_name, current.model_name || current.model_text]
    .filter((v) => String(v ?? "").trim())
    .join(" · ");
});

function oobConsoleUrl(address: string): string {
  const clean = String(address ?? "").trim();
  if (!clean) return "";
  if (/^https?:\/\//i.test(clean)) return clean;
  const host = clean.includes(":") && !clean.startsWith("[") ? `[${clean}]` : clean;
  return `https://${host}`;
}

async function copyText(value: string | null | undefined) {
  const text = String(value ?? "").trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    ElMessage.success(t("common.copied"));
  } catch {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    try {
      document.execCommand("copy");
      ElMessage.success(t("common.copied"));
    } catch {
      ElMessage.error(t("common.copyFailed"));
    } finally {
      textarea.remove();
    }
  }
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

async function loadAssetData(id: number) {
  const seq = ++loadSeq;
  detailController?.abort();
  const controller = new AbortController();
  detailController = controller;
  loading.value = true;
  errorMessage.value = "";
  try {
    const detail = await request<AssetDetail>(`/assets/${id}/`, { signal: controller.signal });
    if (seq !== loadSeq) return;
    asset.value = detail;
    loading.value = false;

    const tasks: Array<Promise<void>> = [];
    if (canViewFaults.value) {
      tasks.push(
        request<PageResult<FaultEvent> | FaultEvent[]>(`/fault-events/?asset=${id}&page_size=10`, {
          signal: controller.signal,
        })
          .then((res) => {
            if (seq === loadSeq) faults.value = pageItems(res);
          })
          .catch(() => {
            if (seq === loadSeq) faults.value = [];
          }),
      );
    }
    tasks.push(
      request<PageResult<AssetAttachment> | AssetAttachment[]>(`/attachments/?asset=${id}&page_size=20`, {
        signal: controller.signal,
      })
        .then((res) => {
          if (seq === loadSeq) attachments.value = pageItems(res);
        })
        .catch(() => {
          if (seq === loadSeq) attachments.value = [];
        }),
    );
    if (canViewInventory.value) {
      tasks.push(
        Promise.all([
          request<PageResult<InventoryItem> | InventoryItem[]>(`/assets/${id}/inventory-records/?page_size=20`, {
            signal: controller.signal,
          }),
          request<PageResult<InventoryTask> | InventoryTask[]>("/inventory-tasks/?status=in_progress&page_size=50", {
            signal: controller.signal,
          }),
        ])
          .then(([recordsRes, tasksRes]) => {
            if (seq !== loadSeq) return;
            activeInventoryItems.value = pageItems(recordsRes);
            inProgressTaskIds.value = new Set(pageItems(tasksRes).map((row) => row.id));
          })
          .catch(() => {
            if (seq === loadSeq) {
              activeInventoryItems.value = [];
              inProgressTaskIds.value = new Set();
            }
          }),
      );
    }
    await Promise.all(tasks);
  } catch (error) {
    if (seq !== loadSeq || controller.signal.aborted || isAbortError(error)) return;
    errorMessage.value = normalizeApiError(error).message || t("mobileScan.loadFailed");
    asset.value = null;
    loading.value = false;
  }
}

function goDesktop() {
  if (asset.value) {
    void router.push({
      name: "assets",
      query: { asset_id: String(asset.value.id), desktop: "1" },
    });
  } else {
    void router.push({ name: "assets" });
  }
}

function openRackView() {
  const rack = asset.value?.rack_allocation;
  if (!rack?.rack) return;
  void router.push({
    name: "racks-view",
    query: { rack: String(rack.rack) },
  });
}

function openFaultDialog() {
  faultError.value = "";
  faultForm.reason = "";
  faultForm.description = "";
  faultDialogOpen.value = true;
}

async function submitFault() {
  if (!asset.value) return;
  const reason = String(faultForm.reason ?? "").trim();
  if (!reason) {
    faultError.value = t("mobileScan.faultReasonRequired");
    return;
  }
  faultSaving.value = true;
  faultError.value = "";
  try {
    await request("/fault-events/", {
      method: "POST",
      body: JSON.stringify({
        asset: asset.value.id,
        occurred_at: new Date().toISOString(),
        reason,
        description: String(faultForm.description ?? "").trim(),
      }),
    });
    ElMessage.success(t("mobileScan.faultSubmitted"));
    faultDialogOpen.value = false;
    await loadAssetData(asset.value.id);
  } catch (error) {
    faultError.value = normalizeApiError(error).message || t("repair.faultSaveFailed");
  } finally {
    faultSaving.value = false;
  }
}

function openInventoryDialog() {
  inventoryError.value = "";
  inventoryNote.value = "";
  inventoryCheckStatus.value = "normal";
  const target = pendingInventoryItems.value[0] || inProgressInventoryItems.value[0] || null;
  selectedInventoryItemId.value = target ? target.id : null;
  inventoryDialogOpen.value = true;
}

async function submitInventoryCheckIn() {
  const item = inProgressInventoryItems.value.find((row) => row.id === selectedInventoryItemId.value);
  if (!item || !asset.value) return;
  inventorySaving.value = true;
  inventoryError.value = "";
  try {
    const payload: Record<string, unknown> = { status: inventoryCheckStatus.value };
    const note = String(inventoryNote.value ?? "").trim();
    if (note) payload.notes = note;
    await request<InventoryItem>(`/inventory-items/${item.id}/`, {
      method: "PATCH",
      headers: item.revision ? { "If-Match": String(item.revision) } : undefined,
      body: JSON.stringify(payload),
    });
    ElMessage.success(t("mobileScan.inventoryCheckedIn"));
    inventoryDialogOpen.value = false;
    await loadAssetData(asset.value.id);
  } catch (error) {
    inventoryError.value = normalizeApiError(error).message || t("common.saveFailed");
  } finally {
    inventorySaving.value = false;
  }
}

function triggerCameraPhoto() {
  photoInputRef.value?.click();
}

async function handlePhotoSelected(event: Event) {
  const input = event.target as HTMLInputElement | null;
  const file = input?.files?.[0];
  if (!file || !asset.value) return;
  photoUploading.value = true;
  try {
    const formData = new FormData();
    formData.append("asset", String(asset.value.id));
    formData.append("category", "photo");
    formData.append("file", file);
    formData.append("note", t("mobileScan.fieldPhotoDefaultNote"));
    await request<AssetAttachment>("/attachments/", {
      method: "POST",
      body: formData,
    });
    ElMessage.success(t("mobileScan.photoUploaded"));
    activeTab.value = "attachments";
    await loadAssetData(asset.value.id);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("mobileScan.photoUploadFailed"));
  } finally {
    photoUploading.value = false;
    if (input) input.value = "";
  }
}

async function handleDownloadAttachment(item: AssetAttachment) {
  try {
    await downloadFile(item.download_url, item.file_name);
  } catch (error) {
    ElMessage.error(normalizeApiError(error).message || t("common.downloadFailed"));
  }
}

function openScanNext() {
  scanError.value = "";
  scanDialogOpen.value = true;
}

async function handleScanNext(rawValue: string) {
  const parsed = parseAssetQrValue(rawValue);
  if (!parsed) {
    scanError.value = t("mobileScan.scanInvalid");
    return;
  }
  scanLoading.value = true;
  scanError.value = "";
  try {
    if (parsed.assetId) {
      scanDialogOpen.value = false;
      await router.push({ name: "mobile-asset-scan", params: { id: String(parsed.assetId) } });
      return;
    }
    const params = new URLSearchParams({
      search: parsed.assetNo,
      page_size: "5",
      compact: "1",
    });
    const res = await request<PageResult<Asset> | Asset[]>(`/assets/?${params.toString()}`);
    const list = pageItems(res);
    const exact =
      list.find(
        (item) =>
          item.asset_no.toLowerCase() === parsed.assetNo.toLowerCase() ||
          String(item.serial_number ?? "").toLowerCase() === parsed.assetNo.toLowerCase(),
      ) || list[0];
    if (!exact) {
      scanError.value = t("mobileScan.scanNotFound", { code: parsed.assetNo });
      return;
    }
    scanDialogOpen.value = false;
    await router.push({ name: "mobile-asset-scan", params: { id: String(exact.id) } });
  } catch (error) {
    scanError.value = normalizeApiError(error).message || t("mobileScan.loadFailed");
  } finally {
    scanLoading.value = false;
  }
}

watch(
  assetId,
  (id) => {
    if (id) {
      void loadAssetData(id);
    } else {
      asset.value = null;
      errorMessage.value = t("mobileScan.invalidAssetId");
    }
  },
  { immediate: true },
);

onBeforeUnmount(() => {
  detailController?.abort();
});
</script>

<template>
  <div class="m-scan-page">
    <header class="m-scan-topbar">
      <button type="button" class="m-scan-topbar__btn" @click="goDesktop">
        <el-icon><ArrowLeft /></el-icon>
        <span>{{ t("mobileScan.desktopView") }}</span>
      </button>
      <div class="m-scan-topbar__status">
        <StatusTag
          v-if="asset"
          :tone="statusTone(asset.status)"
          :label="statusLabel(asset.status)"
        />
      </div>
      <button type="button" class="m-scan-topbar__btn is-primary" @click="openScanNext">
        <el-icon><Grid /></el-icon>
        <span>{{ t("mobileScan.scanNext") }}</span>
      </button>
    </header>

    <main class="m-scan-body">
      <el-skeleton v-if="loading && !asset" :rows="6" animated class="m-scan-card" />

      <div v-else-if="errorMessage && !asset" class="m-scan-card">
        <el-alert :title="errorMessage" type="error" show-icon :closable="false" />
        <div class="m-scan-error-actions">
          <el-button v-if="assetId" type="primary" @click="loadAssetData(assetId)">{{ t("common.retry") }}</el-button>
          <el-button @click="goDesktop">{{ t("mobileScan.desktopView") }}</el-button>
        </div>
      </div>

      <template v-else-if="asset">
        <!-- Hero Identity Card -->
        <section class="m-scan-card m-scan-hero">
          <div class="m-scan-hero__head">
            <h1 class="m-scan-hero__title">{{ asset.name }}</h1>
            <p v-if="modelSubtitle" class="m-scan-hero__sub">{{ modelSubtitle }}</p>
          </div>

          <div class="m-scan-copy-grid">
            <button type="button" class="m-scan-copy-pill" @click="copyText(asset.asset_no)">
              <span class="m-scan-copy-pill__label">{{ t("asset.code") }}</span>
              <span class="m-scan-copy-pill__val">
                <code>{{ asset.asset_no }}</code>
                <el-icon><CopyDocument /></el-icon>
              </span>
            </button>
            <button
              v-if="asset.serial_number"
              type="button"
              class="m-scan-copy-pill"
              @click="copyText(asset.serial_number)"
            >
              <span class="m-scan-copy-pill__label">{{ t("asset.serialNumber") }}</span>
              <span class="m-scan-copy-pill__val">
                <code>{{ asset.serial_number }}</code>
                <el-icon><CopyDocument /></el-icon>
              </span>
            </button>
          </div>

          <div v-if="warrantyInfo" class="m-scan-warranty">
            <StatusTag :type="warrantyInfo.tone" :label="warrantyInfo.label" />
            <span class="m-scan-warranty__date">{{ t("mobileScan.warrantyUntil", { date: warrantyInfo.dateText }) }}</span>
          </div>
        </section>

        <!-- Field Quick Actions Grid -->
        <section class="m-scan-actions-grid">
          <button
            type="button"
            class="m-scan-action-tile is-danger"
            :disabled="!canReportFault"
            @click="openFaultDialog"
          >
            <el-icon class="m-scan-action-tile__icon"><Warning /></el-icon>
            <span class="m-scan-action-tile__label">{{ t("mobileScan.actionReportFault") }}</span>
          </button>

          <button
            type="button"
            class="m-scan-action-tile is-success"
            :disabled="!canCheckInventory || !inProgressInventoryItems.length"
            @click="openInventoryDialog"
          >
            <span v-if="pendingInventoryItems.length" class="m-scan-action-tile__badge">
              {{ pendingInventoryItems.length }}
            </span>
            <el-icon class="m-scan-action-tile__icon"><Check /></el-icon>
            <span class="m-scan-action-tile__label">
              {{ inProgressInventoryItems.length ? t("mobileScan.actionInventoryCheckIn") : t("mobileScan.noActiveInventory") }}
            </span>
          </button>

          <button
            type="button"
            class="m-scan-action-tile is-primary"
            :disabled="!canUploadPhoto || photoUploading"
            @click="triggerCameraPhoto"
          >
            <el-icon class="m-scan-action-tile__icon"><Camera /></el-icon>
            <span class="m-scan-action-tile__label">
              {{ photoUploading ? t("mobileScan.uploadingPhoto") : t("mobileScan.actionUploadPhoto") }}
            </span>
          </button>
          <input
            ref="photoInputRef"
            type="file"
            accept="image/*,.heic,.heif"
            capture="environment"
            style="display: none"
            @change="handlePhotoSelected"
          />

          <button type="button" class="m-scan-action-tile" @click="openScanNext">
            <el-icon class="m-scan-action-tile__icon"><Grid /></el-icon>
            <span class="m-scan-action-tile__label">{{ t("mobileScan.scanNext") }}</span>
          </button>
        </section>

        <!-- Location & Network Card -->
        <section class="m-scan-card">
          <h2 class="m-scan-section-title">{{ t("mobileScan.locationAndNetwork") }}</h2>

          <div class="m-scan-kv-row">
            <span class="m-scan-kv-row__label">{{ t("asset.location") }}</span>
            <span class="m-scan-kv-row__value">
              <button
                v-if="asset.rack_allocation?.rack"
                type="button"
                class="m-scan-link-btn"
                @click="openRackView"
              >
                <el-icon><Location /></el-icon>
                <span>{{ locationText }}</span>
              </button>
              <span v-else>{{ locationText }}</span>
            </span>
          </div>

          <div v-for="entry in ipEntries" :key="entry.key" class="m-scan-kv-row">
            <span class="m-scan-kv-row__label">{{ entry.label }}</span>
            <span class="m-scan-ip-actions">
              <button type="button" class="m-scan-ip-copy" @click="copyText(entry.address)">
                <code>{{ entry.address }}</code>
                <el-icon><CopyDocument /></el-icon>
              </button>
              <a
                v-if="entry.isOob"
                :href="oobConsoleUrl(entry.address)"
                target="_blank"
                rel="noopener noreferrer"
                class="m-scan-oob-btn"
              >
                <el-icon><Link /></el-icon>
                <span>{{ t("mobileScan.openBmc") }}</span>
              </a>
            </span>
          </div>

          <div class="m-scan-kv-row">
            <span class="m-scan-kv-row__label">{{ t("asset.department") }}</span>
            <span class="m-scan-kv-row__value">{{ asset.owning_department_name || t("common.notAvailable") }}</span>
          </div>
          <div class="m-scan-kv-row">
            <span class="m-scan-kv-row__label">{{ t("asset.assignee") }}</span>
            <span class="m-scan-kv-row__value">{{ asset.assigned_person?.name || t("common.notAvailable") }}</span>
          </div>
          <div v-if="asset.purpose" class="m-scan-kv-row">
            <span class="m-scan-kv-row__label">{{ t("asset.purpose") }}</span>
            <span class="m-scan-kv-row__value">{{ asset.purpose }}</span>
          </div>
        </section>

        <!-- Recent Repairs & Attachments -->
        <section class="m-scan-card">
          <el-tabs v-model="activeTab">
            <el-tab-pane :label="`${t('mobileScan.recentFaults')} (${faults.length})`" name="repairs">
              <el-empty v-if="!faults.length" :image-size="44" :description="t('mobileScan.noRecentFaults')" />
              <ul v-else class="m-scan-list">
                <li v-for="fault in faults" :key="fault.id" class="m-scan-list__item">
                  <div class="m-scan-list__top">
                    <strong class="m-scan-list__title">{{ fault.reason || fault.description || t("repair.noDescription") }}</strong>
                    <StatusTag
                      :tone="statusTone(fault.is_closed ? 'completed' : 'repair')"
                      :label="fault.is_closed ? t('status.closed') : t('status.open')"
                    />
                  </div>
                  <div class="m-scan-list__meta">
                    <span>{{ formatSystemDateTime(fault.occurred_at) }}</span>
                    <span v-if="fault.repair?.provider">{{ fault.repair.provider }}</span>
                  </div>
                </li>
              </ul>
            </el-tab-pane>

            <el-tab-pane :label="`${t('attachment.title')} (${attachments.length})`" name="attachments">
              <el-empty v-if="!attachments.length" :image-size="44" :description="t('mobileScan.noAttachments')" />
              <ul v-else class="m-scan-list">
                <li v-for="att in attachments" :key="att.id" class="m-scan-list__item m-scan-list__item--file">
                  <div class="m-scan-list__file-info">
                    <div class="m-scan-list__file-name">
                      <el-icon><Paperclip /></el-icon>
                      <span>{{ att.file_name }}</span>
                    </div>
                    <div class="m-scan-list__meta">
                      <span>{{ att.category_label || att.category }}</span>
                      <span>{{ formatFileSize(att.size) }}</span>
                      <span>{{ formatSystemDateTime(att.uploaded_at) }}</span>
                    </div>
                  </div>
                  <el-button size="small" :icon="Download" circle @click="handleDownloadAttachment(att)" />
                </li>
              </ul>
            </el-tab-pane>
          </el-tabs>
        </section>
      </template>
    </main>

    <!-- Quick Fault Dialog -->
    <el-dialog
      v-model="faultDialogOpen"
      :title="t('mobileScan.actionReportFault')"
      width="min(92vw, 440px)"
      destroy-on-close
    >
      <el-alert v-if="faultError" :title="faultError" type="error" show-icon :closable="false" style="margin-bottom: 12px" />
      <el-form label-position="top">
        <el-form-item :label="t('repair.reason')" required>
          <el-input v-model="faultForm.reason" maxlength="255" :placeholder="t('mobileScan.faultReasonPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('repair.description')">
          <el-input
            v-model="faultForm.description"
            type="textarea"
            :rows="3"
            maxlength="2000"
            :placeholder="t('mobileScan.faultDescPlaceholder')"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="faultDialogOpen = false">{{ t("common.cancel") }}</el-button>
        <el-button type="danger" :loading="faultSaving" @click="submitFault">{{ t("mobileScan.submitFault") }}</el-button>
      </template>
    </el-dialog>

    <!-- Inventory Check-In Dialog -->
    <el-dialog
      v-model="inventoryDialogOpen"
      :title="t('mobileScan.actionInventoryCheckIn')"
      width="min(92vw, 440px)"
      destroy-on-close
    >
      <el-alert v-if="inventoryError" :title="inventoryError" type="error" show-icon :closable="false" style="margin-bottom: 12px" />
      <el-form label-position="top">
        <el-form-item v-if="inProgressInventoryItems.length > 1" :label="t('inventory.taskName')">
          <el-radio-group v-model="selectedInventoryItemId" style="display: flex; flex-direction: column; gap: 8px; align-items: flex-start">
            <el-radio v-for="item in inProgressInventoryItems" :key="item.id" :value="item.id">
              {{ item.task_name }} ({{ item.status }})
            </el-radio>
          </el-radio-group>
        </el-form-item>
        <p v-else-if="inProgressInventoryItems[0]" class="m-scan-inv-task-name">
          {{ inProgressInventoryItems[0].task_name }}
        </p>
        <el-form-item :label="t('mobileScan.inventoryResult')">
          <el-radio-group v-model="inventoryCheckStatus">
            <el-radio value="normal">{{ t("mobileScan.inventoryNormal") }}</el-radio>
            <el-radio value="info_mismatch">{{ t("mobileScan.inventoryDamaged") }}</el-radio>
            <el-radio value="not_found">{{ t("mobileScan.inventoryMissing") }}</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="t('common.notes')">
          <el-input v-model="inventoryNote" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="inventoryDialogOpen = false">{{ t("common.cancel") }}</el-button>
        <el-button type="primary" :loading="inventorySaving" @click="submitInventoryCheckIn">
          {{ t("mobileScan.confirmCheckIn") }}
        </el-button>
      </template>
    </el-dialog>

    <!-- Scan Next Asset Dialog -->
    <el-dialog
      v-model="scanDialogOpen"
      :title="t('mobileScan.scanNext')"
      width="min(94vw, 480px)"
      destroy-on-close
    >
      <AssetQrScanner
        compact
        :loading="scanLoading"
        :error="scanError"
        @scan="handleScanNext"
        @clear="scanError = ''"
      />
    </el-dialog>
  </div>
</template>

<style scoped>
.m-scan-page {
  min-height: 100dvh;
  background: var(--el-bg-color-page);
  color: var(--el-text-color-primary);
  display: flex;
  flex-direction: column;
}
.m-scan-topbar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  background: var(--el-bg-color);
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.m-scan-topbar__btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color);
  background: var(--el-fill-color-blank);
  color: var(--el-text-color-primary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
}
.m-scan-topbar__btn.is-primary {
  background: var(--el-color-primary);
  border-color: var(--el-color-primary);
  color: #fff;
}
.m-scan-topbar__status {
  display: flex;
  align-items: center;
}
.m-scan-body {
  width: 100%;
  max-width: 560px;
  margin: 0 auto;
  padding: 12px 12px 28px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  box-sizing: border-box;
}
.m-scan-card {
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 12px;
  padding: 14px;
}
.m-scan-error-actions {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}
.m-scan-hero__title {
  margin: 0;
  font-size: 19px;
  line-height: 1.3;
  font-weight: 600;
  word-break: break-word;
}
.m-scan-hero__sub {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}
.m-scan-copy-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 8px;
  margin-top: 12px;
}
.m-scan-copy-pill {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding: 9px 10px;
  border-radius: 8px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
  cursor: pointer;
  text-align: left;
  min-width: 0;
}
.m-scan-copy-pill:active {
  background: var(--el-fill-color);
}
.m-scan-copy-pill__label {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}
.m-scan-copy-pill__val {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: 100%;
  justify-content: space-between;
  color: var(--el-text-color-primary);
  font-size: 13px;
  font-weight: 600;
}
.m-scan-copy-pill__val code {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.m-scan-warranty {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--el-border-color-lighter);
  flex-wrap: wrap;
}
.m-scan-warranty__date {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
}
.m-scan-actions-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.m-scan-action-tile {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 76px;
  padding: 12px 10px;
  border-radius: 12px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  text-align: center;
}
.m-scan-action-tile:disabled {
  opacity: 0.48;
  cursor: not-allowed;
}
.m-scan-action-tile__icon {
  font-size: 22px;
}
.m-scan-action-tile.is-danger .m-scan-action-tile__icon {
  color: var(--el-color-danger);
}
.m-scan-action-tile.is-success .m-scan-action-tile__icon {
  color: var(--el-color-success);
}
.m-scan-action-tile.is-primary .m-scan-action-tile__icon {
  color: var(--el-color-primary);
}
.m-scan-action-tile__badge {
  position: absolute;
  top: 8px;
  right: 10px;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 999px;
  background: var(--el-color-danger);
  color: #fff;
  font-size: 11px;
  line-height: 18px;
  font-weight: 600;
}
.m-scan-section-title {
  margin: 0 0 10px;
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}
.m-scan-kv-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 0;
  border-top: 1px solid var(--el-border-color-extra-light);
  font-size: 13px;
}
.m-scan-kv-row:first-of-type {
  border-top: 0;
  padding-top: 2px;
}
.m-scan-kv-row__label {
  color: var(--el-text-color-secondary);
  flex: 0 0 auto;
}
.m-scan-kv-row__value {
  text-align: right;
  word-break: break-word;
}
.m-scan-link-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--el-color-primary);
  font-size: 13px;
  cursor: pointer;
  text-align: right;
}
.m-scan-ip-actions {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.m-scan-ip-copy {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border-radius: 6px;
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
  color: var(--el-text-color-primary);
  font-size: 12.5px;
  cursor: pointer;
}
.m-scan-ip-copy code {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.m-scan-oob-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 4px 8px;
  border-radius: 6px;
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
  border: 1px solid var(--el-color-primary-light-7);
  font-size: 12px;
  font-weight: 500;
  text-decoration: none;
}
.m-scan-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.m-scan-list__item {
  padding: 10px 0;
  border-top: 1px solid var(--el-border-color-extra-light);
}
.m-scan-list__item:first-child {
  border-top: 0;
  padding-top: 2px;
}
.m-scan-list__item--file {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.m-scan-list__top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}
.m-scan-list__title {
  font-size: 13.5px;
  font-weight: 500;
  word-break: break-word;
}
.m-scan-list__file-info {
  min-width: 0;
  flex: 1 1 auto;
}
.m-scan-list__file-name {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 13px;
  font-weight: 500;
  word-break: break-all;
}
.m-scan-list__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 4px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
}
.m-scan-inv-task-name {
  margin: 0 0 12px;
  font-weight: 500;
  color: var(--el-text-color-primary);
}
</style>
