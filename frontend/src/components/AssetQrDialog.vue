<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { Download, Grid, Printer } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import QRCode from "qrcode";
import type { Asset } from "../types";
import { assetLocationLabel, buildAssetQrValue } from "../asset-qr";
import { branding } from "../branding";
import { normalizeApiError } from "../error-handling";

type QrEntry = {
  asset: Asset;
  payload: string;
  image: string;
};

type PrintMode = "thermal" | "a4";
type LabelSizePreset = "40x30" | "50x30" | "60x40" | "70x40" | "70x50" | "80x50" | "custom";
type LabelTemplateKey = "server" | "standard" | "compact" | "location" | "custom";
type LabelFieldKey =
  | "assetNo"
  | "name"
  | "model"
  | "serial"
  | "location"
  | "managementIp"
  | "oobIp"
  | "businessIp"
  | "department"
  | "assignee"
  | "purpose";

type SizeSpec = { widthMm: number; heightMm: number };

const SIZE_PRESETS: Record<Exclude<LabelSizePreset, "custom">, SizeSpec> = {
  "40x30": { widthMm: 40, heightMm: 30 },
  "50x30": { widthMm: 50, heightMm: 30 },
  "60x40": { widthMm: 60, heightMm: 40 },
  "70x40": { widthMm: 70, heightMm: 40 },
  "70x50": { widthMm: 70, heightMm: 50 },
  "80x50": { widthMm: 80, heightMm: 50 },
};

const LABEL_TEMPLATE_FIELDS: Record<Exclude<LabelTemplateKey, "custom">, readonly LabelFieldKey[]> = {
  server: ["assetNo", "name", "location", "managementIp", "serial"],
  standard: ["assetNo", "name", "model", "serial"],
  compact: ["assetNo", "name", "model"],
  location: ["assetNo", "name", "location", "serial"],
};

const ALL_LABEL_FIELDS: readonly LabelFieldKey[] = [
  "assetNo",
  "name",
  "model",
  "serial",
  "location",
  "managementIp",
  "oobIp",
  "businessIp",
  "department",
  "assignee",
  "purpose",
];

const STORAGE_KEY = "infrix.asset-label-preferences.v2";

const props = defineProps<{
  modelValue: boolean;
  assets: Asset[];
}>();

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
}>();

const { t } = useI18n();
const entries = ref<QrEntry[]>([]);
const loading = ref(false);
const printing = ref(false);
const error = ref("");

function loadStoredPrefs(): Record<string, unknown> {
  if (typeof window === "undefined") return {};
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object") return parsed as Record<string, unknown>;
    }
    // Migrate legacy v1 keys gracefully.
    const legacySize = window.localStorage.getItem("infrix.asset-label-size");
    const legacyTemplate = window.localStorage.getItem("infrix.asset-label-template");
    return {
      sizePreset: legacySize === "small" ? "50x30" : legacySize === "medium" ? "70x40" : "60x40",
      template: legacyTemplate || "server",
    };
  } catch {
    return {};
  }
}

const initialPrefs = loadStoredPrefs();

const printMode = ref<PrintMode>(initialPrefs.printMode === "a4" ? "a4" : "thermal");
const sizePreset = ref<LabelSizePreset>(
  typeof initialPrefs.sizePreset === "string" &&
    (initialPrefs.sizePreset === "custom" || initialPrefs.sizePreset in SIZE_PRESETS)
    ? (initialPrefs.sizePreset as LabelSizePreset)
    : "60x40",
);
const customWidthMm = ref<number>(
  Number.isFinite(Number(initialPrefs.customWidthMm))
    ? Math.max(30, Math.min(120, Number(initialPrefs.customWidthMm)))
    : 60,
);
const customHeightMm = ref<number>(
  Number.isFinite(Number(initialPrefs.customHeightMm))
    ? Math.max(20, Math.min(100, Number(initialPrefs.customHeightMm)))
    : 40,
);
const a4Columns = ref<number>(
  initialPrefs.a4Columns === 3 || initialPrefs.a4Columns === 2 ? Number(initialPrefs.a4Columns) : 2,
);
const labelTemplate = ref<LabelTemplateKey>(
  typeof initialPrefs.template === "string" &&
    (initialPrefs.template === "custom" || initialPrefs.template in LABEL_TEMPLATE_FIELDS)
    ? (initialPrefs.template as LabelTemplateKey)
    : "server",
);
const customFields = ref<LabelFieldKey[]>(
  Array.isArray(initialPrefs.customFields)
    ? initialPrefs.customFields.filter((f): f is LabelFieldKey => ALL_LABEL_FIELDS.includes(f as LabelFieldKey))
    : ["assetNo", "name", "location", "managementIp", "serial"],
);
const showHeader = ref<boolean>(initialPrefs.showHeader !== false);
const headerText = ref<string>(typeof initialPrefs.headerText === "string" ? initialPrefs.headerText : "");
const showFieldPrefixes = ref<boolean>(initialPrefs.showFieldPrefixes !== false);
const showBorder = ref<boolean>(
  typeof initialPrefs.showBorder === "boolean" ? initialPrefs.showBorder : printMode.value === "a4",
);

let generation = 0;

const activeSize = computed<SizeSpec>(() => {
  if (sizePreset.value === "custom") {
    return {
      widthMm: Math.max(30, Math.min(120, Number(customWidthMm.value) || 60)),
      heightMm: Math.max(20, Math.min(100, Number(customHeightMm.value) || 40)),
    };
  }
  return SIZE_PRESETS[sizePreset.value];
});

const labelTemplateFields = computed<readonly LabelFieldKey[]>(() => {
  if (labelTemplate.value === "custom") {
    return customFields.value.length ? customFields.value : ["assetNo"];
  }
  return LABEL_TEMPLATE_FIELDS[labelTemplate.value];
});

const effectiveHeaderText = computed(() =>
  headerText.value.trim() || branding.value.display_name || "Infrix",
);

watch(
  [
    printMode,
    sizePreset,
    customWidthMm,
    customHeightMm,
    a4Columns,
    labelTemplate,
    customFields,
    showHeader,
    headerText,
    showFieldPrefixes,
    showBorder,
  ],
  () => {
    if (typeof window === "undefined") return;
    try {
      window.localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({
          printMode: printMode.value,
          sizePreset: sizePreset.value,
          customWidthMm: customWidthMm.value,
          customHeightMm: customHeightMm.value,
          a4Columns: a4Columns.value,
          template: labelTemplate.value,
          customFields: customFields.value,
          showHeader: showHeader.value,
          headerText: headerText.value,
          showFieldPrefixes: showFieldPrefixes.value,
          showBorder: showBorder.value,
        }),
      );
    } catch {
      // Optional local preference persistence.
    }
  },
  { deep: true },
);

watch(printMode, (mode) => {
  showBorder.value = mode === "a4";
});

function selectTemplate(next: LabelTemplateKey) {
  labelTemplate.value = next;
  if (next !== "custom") {
    customFields.value = [...LABEL_TEMPLATE_FIELDS[next]];
  }
}

function toggleCustomField(field: LabelFieldKey, checked: boolean) {
  labelTemplate.value = "custom";
  if (checked) {
    if (!customFields.value.includes(field)) {
      customFields.value = ALL_LABEL_FIELDS.filter(
        (item) => item === field || customFields.value.includes(item),
      );
    }
  } else if (customFields.value.length > 1) {
    customFields.value = customFields.value.filter((item) => item !== field);
  }
}

function resolveNetworkIp(asset: Asset, role: "management" | "oob" | "business"): string {
  const direct =
    role === "management"
      ? asset.management_ip
      : role === "oob"
        ? asset.oob_ip
        : asset.business_ip;
  if (direct && String(direct).trim()) return String(direct).trim();
  const matched = (asset.network_addresses || []).find((item) => item.role === role);
  return matched?.address || "";
}

function modelLabel(asset: Asset): string {
  const parts = [asset.manufacturer_name, asset.model_name || asset.model_text].filter(Boolean);
  return parts.join(" ") || t("asset.noModel");
}

function fieldOptionLabel(field: LabelFieldKey): string {
  const map: Record<LabelFieldKey, string> = {
    assetNo: t("asset.code"),
    name: t("asset.name"),
    model: t("asset.model"),
    serial: t("asset.serialNumber"),
    location: t("asset.location"),
    managementIp: t("asset.managementIp"),
    oobIp: t("asset.oobIp"),
    businessIp: t("asset.businessIp"),
    department: t("asset.owningDepartment"),
    assignee: t("asset.assignedPerson"),
    purpose: t("asset.purpose"),
  };
  return map[field];
}

function fieldShortPrefix(field: LabelFieldKey): string {
  const map: Record<LabelFieldKey, string> = {
    assetNo: "",
    name: "",
    model: t("asset.labelPrefixModel"),
    serial: t("asset.labelPrefixSerial"),
    location: t("asset.labelPrefixLocation"),
    managementIp: t("asset.labelPrefixMgmtIp"),
    oobIp: t("asset.labelPrefixOobIp"),
    businessIp: t("asset.labelPrefixBizIp"),
    department: t("asset.labelPrefixDept"),
    assignee: t("asset.labelPrefixAssignee"),
    purpose: t("asset.labelPrefixPurpose"),
  };
  return map[field];
}

function labelFieldRawValue(asset: Asset, field: LabelFieldKey): string {
  if (field === "assetNo") return asset.asset_no || `#${asset.id}`;
  if (field === "name") return asset.name || t("asset.unlisted");
  if (field === "model") return modelLabel(asset);
  if (field === "serial") return asset.serial_number || t("asset.noSerial");
  if (field === "location") return assetLocationLabel(asset);
  if (field === "managementIp") return resolveNetworkIp(asset, "management") || "—";
  if (field === "oobIp") return resolveNetworkIp(asset, "oob") || "—";
  if (field === "businessIp") return resolveNetworkIp(asset, "business") || "—";
  if (field === "department") return asset.owning_department_name || "—";
  if (field === "assignee") return asset.assigned_person?.display_name || asset.assigned_person?.name || "—";
  return asset.purpose || "—";
}

function labelFieldDisplay(asset: Asset, field: LabelFieldKey): string {
  const value = labelFieldRawValue(asset, field);
  if (!showFieldPrefixes.value) return value;
  const prefix = fieldShortPrefix(field);
  return prefix ? `${prefix}${value}` : value;
}

function labelFieldClass(field: LabelFieldKey): string {
  return `asset-qr-label__field--${field}`;
}

async function generateCodes() {
  const currentGeneration = ++generation;
  if (!props.modelValue || !props.assets.length) {
    entries.value = [];
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    const nextEntries = await Promise.all(
      props.assets.map(async (asset) => ({
        asset,
        payload: buildAssetQrValue(asset),
        image: await QRCode.toDataURL(buildAssetQrValue(asset), {
          errorCorrectionLevel: "M",
          margin: 1,
          width: 300,
        }),
      })),
    );
    if (currentGeneration === generation) entries.value = nextEntries;
  } catch (generationError) {
    if (currentGeneration === generation) {
      const normalized = normalizeApiError(generationError);
      error.value =
        normalized.kind === "unknown"
          ? t("asset.qrCodeGenerateFailed")
          : normalized.message;
      entries.value = [];
    }
  } finally {
    if (currentGeneration === generation) loading.value = false;
  }
}

watch(
  () => [props.modelValue, props.assets],
  () => void generateCodes(),
  { deep: true, immediate: true },
);

function close() {
  emit("update:modelValue", false);
}

function downloadEntry(entry: QrEntry) {
  const anchor = document.createElement("a");
  anchor.href = entry.image;
  anchor.download = `${entry.asset.asset_no || `asset-${entry.asset.id}`}-qr.png`;
  anchor.click();
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>'"]/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "'": "&#39;",
    '"': "&quot;",
  })[character] || character);
}

const isCompactPhysical = computed(() => activeSize.value.widthMm <= 50 || activeSize.value.heightMm <= 32);

async function printEntries() {
  if (!entries.value.length || printing.value) return;
  const printWindow = window.open("", "_blank", "width=980,height=760");
  if (!printWindow) {
    ElMessage.warning(t("asset.qrCodePrintBlocked"));
    return;
  }
  printWindow.opener = null;
  printing.value = true;
  try {
    const { widthMm, heightMm } = activeSize.value;
    const compact = widthMm <= 50 || heightMm <= 32;
    const isThermal = printMode.value === "thermal";
    const headerHeightMm = showHeader.value ? (compact ? 4.2 : 5.2) : 0;
    const innerPaddingMm = compact ? 1.8 : 2.5;
    const qrSideMm = Math.max(
      12,
      Math.min(
        heightMm - headerHeightMm - innerPaddingMm * 2 - 1,
        Math.round(widthMm * 0.34),
      ),
    );
    const titleFontPt = compact ? 7.5 : 9.5;
    const subFontPt = compact ? 6.2 : 7.5;
    const metaFontPt = compact ? 5.6 : 6.6;
    const headerFontPt = compact ? 5.8 : 6.8;
    const borderCss = showBorder.value ? "0.25mm solid #94a3b8" : "none";

    const headerHtml = showHeader.value
      ? `<header class="label-header">${escapeHtml(effectiveHeaderText.value)}</header>`
      : "";

    const labels = entries.value
      .map(
        (entry) => `
      <article class="asset-label-card">
        ${headerHtml}
        <div class="label-main">
          <img class="label-qr" src="${entry.image}" alt="${escapeHtml(t("asset.qrCodeAlt", { asset: entry.asset.asset_no }))}">
          <div class="label-copy">
            ${labelTemplateFields.value
              .map(
                (field) =>
                  `<span class="label-field label-field--${field}">${escapeHtml(labelFieldDisplay(entry.asset, field))}</span>`,
              )
              .join("")}
          </div>
        </div>
      </article>`,
      )
      .join("");

    const pageCss = isThermal
      ? `
        @page { size: ${widthMm}mm ${heightMm}mm; margin: 0; }
        body { margin: 0; padding: 0; background: #fff; }
        .sheet { display: block; }
        .asset-label-card {
          page-break-after: always;
          break-after: page;
        }
        .asset-label-card:last-child {
          page-break-after: auto;
          break-after: auto;
        }
      `
      : `
        @page { size: A4; margin: 8mm; }
        body { margin: 0; padding: 8mm; background: #fff; }
        .sheet {
          display: grid;
          grid-template-columns: repeat(${a4Columns.value}, ${widthMm}mm);
          gap: 4mm;
          align-items: start;
          justify-content: start;
        }
        @media print { body { padding: 0; } }
      `;

    printWindow.document.write(`<!doctype html>
      <html lang="${escapeHtml(document.documentElement.lang || "zh-CN")}">
        <head>
          <meta charset="utf-8">
          <meta name="referrer" content="no-referrer">
          <title>${escapeHtml(t("asset.qrCodeTitle"))}</title>
          <style>
            * { box-sizing: border-box; }
            body { color: #0f172a; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
            ${pageCss}
            .asset-label-card {
              display: flex;
              flex-direction: column;
              width: ${widthMm}mm;
              height: ${heightMm}mm;
              padding: ${innerPaddingMm}mm;
              border: ${borderCss};
              border-radius: ${isThermal ? "0" : "1mm"};
              overflow: hidden;
              break-inside: avoid;
              page-break-inside: avoid;
              background: #fff;
            }
            .label-header {
              flex: 0 0 auto;
              font-size: ${headerFontPt}pt;
              font-weight: 700;
              line-height: 1.2;
              padding-bottom: 0.8mm;
              margin-bottom: 1mm;
              border-bottom: 0.2mm solid #cbd5e1;
              white-space: nowrap;
              overflow: hidden;
              text-overflow: ellipsis;
              color: #0f172a;
            }
            .label-main {
              flex: 1 1 auto;
              min-height: 0;
              display: flex;
              align-items: center;
              gap: ${compact ? "1.8mm" : "2.4mm"};
              overflow: hidden;
            }
            .label-qr {
              flex: 0 0 ${qrSideMm}mm;
              width: ${qrSideMm}mm;
              height: ${qrSideMm}mm;
              image-rendering: pixelated;
            }
            .label-copy {
              display: flex;
              flex-direction: column;
              justify-content: center;
              gap: ${compact ? "0.45mm" : "0.7mm"};
              flex: 1 1 auto;
              min-width: 0;
              overflow: hidden;
            }
            .label-field {
              overflow: hidden;
              text-overflow: ellipsis;
              white-space: nowrap;
              line-height: 1.18;
              font-size: ${metaFontPt}pt;
              color: #334155;
            }
            .label-field--assetNo {
              font-size: ${titleFontPt}pt;
              font-weight: 700;
              color: #0f172a;
              font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            }
            .label-field--name {
              font-size: ${subFontPt}pt;
              font-weight: 600;
              color: #1e293b;
            }
            .label-field--serial,
            .label-field--managementIp,
            .label-field--oobIp,
            .label-field--businessIp {
              font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            }
          </style>
        </head>
        <body><main class="sheet">${labels}</main></body>
      </html>`);
    printWindow.document.close();
    await Promise.all(Array.from(printWindow.document.images, (image) => image.decode()));
    if (printWindow.closed) return;
    printWindow.onafterprint = () => printWindow.close();
    printWindow.focus();
    printWindow.print();
  } catch {
    printWindow.close();
    ElMessage.error(t("asset.qrCodeGenerateFailed"));
  } finally {
    printing.value = false;
  }
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    class="asset-qr-dialog"
    width="min(880px, 95vw)"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
  >
    <template #header>
      <div class="asset-qr-dialog__heading">
        <el-icon aria-hidden="true"><Grid /></el-icon>
        <div>
          <strong>{{ t('asset.qrCodeTitle') }}</strong>
          <span v-if="entries.length">
            {{ t('asset.labelSummary', { count: entries.length, width: activeSize.widthMm, height: activeSize.heightMm, mode: printMode === 'thermal' ? t('asset.printModeThermal') : t('asset.printModeA4') }) }}
          </span>
        </div>
      </div>
    </template>

    <div v-loading="loading" class="asset-qr-dialog__body">
      <el-alert v-if="error" :title="t('asset.qrCodeGenerateFailed')" :description="error" type="error" show-icon :closable="false" />

      <div v-if="entries.length" class="asset-qr-config">
        <div class="asset-qr-config__row">
          <div class="asset-qr-config__item">
            <span class="asset-qr-config__label">{{ t('asset.printMode') }}</span>
            <el-radio-group v-model="printMode" size="small">
              <el-radio-button value="thermal">{{ t('asset.printModeThermal') }}</el-radio-button>
              <el-radio-button value="a4">{{ t('asset.printModeA4') }}</el-radio-button>
            </el-radio-group>
          </div>

          <div class="asset-qr-config__item">
            <span class="asset-qr-config__label">{{ t('asset.labelSize') }}</span>
            <el-select v-model="sizePreset" size="small" :aria-label="t('asset.labelSize')" style="width: 162px">
              <el-option :label="t('asset.labelSize40x30')" value="40x30" />
              <el-option :label="t('asset.labelSize50x30')" value="50x30" />
              <el-option :label="t('asset.labelSize60x40')" value="60x40" />
              <el-option :label="t('asset.labelSize70x40')" value="70x40" />
              <el-option :label="t('asset.labelSize70x50')" value="70x50" />
              <el-option :label="t('asset.labelSize80x50')" value="80x50" />
              <el-option :label="t('asset.labelSizeCustom')" value="custom" />
            </el-select>
          </div>

          <div v-if="sizePreset === 'custom'" class="asset-qr-config__item asset-qr-config__custom-mm">
            <el-input-number v-model="customWidthMm" size="small" :min="30" :max="120" controls-position="right" style="width: 78px" />
            <span>×</span>
            <el-input-number v-model="customHeightMm" size="small" :min="20" :max="100" controls-position="right" style="width: 78px" />
            <span>mm</span>
          </div>

          <div v-if="printMode === 'a4'" class="asset-qr-config__item">
            <span class="asset-qr-config__label">{{ t('asset.a4Columns') }}</span>
            <el-select v-model="a4Columns" size="small" style="width: 88px">
              <el-option :label="t('asset.a4Cols2')" :value="2" />
              <el-option :label="t('asset.a4Cols3')" :value="3" />
            </el-select>
          </div>

          <div class="asset-qr-config__item">
            <span class="asset-qr-config__label">{{ t('asset.labelTemplate') }}</span>
            <el-select :model-value="labelTemplate" size="small" :aria-label="t('asset.labelTemplate')" style="width: 152px" @update:model-value="selectTemplate">
              <el-option :label="t('asset.serverLabelTemplate')" value="server" />
              <el-option :label="t('asset.standardLabelTemplate')" value="standard" />
              <el-option :label="t('asset.compactLabelTemplate')" value="compact" />
              <el-option :label="t('asset.locationLabelTemplate')" value="location" />
              <el-option :label="t('asset.customLabelTemplate')" value="custom" />
            </el-select>
          </div>
        </div>

        <div class="asset-qr-config__row asset-qr-config__toggles">
          <el-checkbox v-model="showHeader" size="small">{{ t('asset.labelShowHeader') }}</el-checkbox>
          <el-input
            v-if="showHeader"
            v-model="headerText"
            size="small"
            maxlength="40"
            :placeholder="branding.display_name || 'Infrix'"
            style="width: 180px"
          />
          <el-checkbox v-model="showFieldPrefixes" size="small">{{ t('asset.labelShowPrefixes') }}</el-checkbox>
          <el-checkbox v-model="showBorder" size="small">{{ t('asset.labelShowBorder') }}</el-checkbox>
        </div>

        <div class="asset-qr-config__fields">
          <span class="asset-qr-config__label">{{ t('asset.labelFieldsCustomize') }}</span>
          <div class="asset-qr-config__field-checks">
            <el-checkbox
              v-for="field in ALL_LABEL_FIELDS"
              :key="field"
              size="small"
              :model-value="labelTemplateFields.includes(field)"
              :disabled="labelTemplateFields.length === 1 && labelTemplateFields.includes(field)"
              @change="(val: unknown) => toggleCustomField(field, Boolean(val))"
            >
              {{ fieldOptionLabel(field) }}
            </el-checkbox>
          </div>
        </div>
      </div>

      <div
        v-if="entries.length"
        class="asset-qr-sheet"
        :class="{ 'asset-qr-sheet--single': entries.length === 1, 'asset-qr-sheet--compact': isCompactPhysical }"
      >
        <article
          v-for="entry in entries"
          :key="entry.asset.id"
          class="asset-qr-label"
          :class="{ 'is-bordered': showBorder }"
        >
          <header v-if="showHeader" class="asset-qr-label__header">
            {{ effectiveHeaderText }}
          </header>
          <div class="asset-qr-label__main">
            <img class="asset-qr-label__image" :src="entry.image" :alt="t('asset.qrCodeAlt', { asset: entry.asset.asset_no })" />
            <div class="asset-qr-label__copy">
              <span
                v-for="field in labelTemplateFields"
                :key="field"
                class="asset-qr-label__field"
                :class="labelFieldClass(field)"
                :title="labelFieldDisplay(entry.asset, field)"
              >{{ labelFieldDisplay(entry.asset, field) }}</span>
            </div>
            <el-button
              v-if="entries.length === 1"
              class="asset-qr-label__download"
              text
              type="primary"
              :icon="Download"
              :aria-label="t('asset.downloadQr')"
              @click="downloadEntry(entry)"
            >
              {{ t('asset.downloadQr') }}
            </el-button>
          </div>
        </article>
      </div>
      <el-empty v-else-if="!error" :description="t('asset.noQrAssets')" :image-size="64" />
    </div>

    <template #footer>
      <el-button @click="close">{{ t('common.close') }}</el-button>
      <el-button type="primary" :icon="Printer" :disabled="!entries.length || loading || printing" @click="printEntries">
        {{ t('asset.printLabels') }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.asset-qr-dialog__heading {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.asset-qr-dialog__heading > .el-icon {
  color: var(--el-color-primary);
  font-size: 20px;
  margin-top: 2px;
}

.asset-qr-dialog__heading > div {
  display: grid;
  gap: 3px;
}

.asset-qr-dialog__heading strong {
  color: var(--el-text-color-primary);
  font-size: 16px;
  line-height: 1.4;
}

.asset-qr-dialog__heading span {
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 1.4;
}

.asset-qr-dialog__body {
  display: grid;
  gap: 14px;
  min-height: 220px;
}

.asset-qr-config {
  display: grid;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--el-border-radius-base);
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
}

.asset-qr-config__row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 14px;
}

.asset-qr-config__item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.asset-qr-config__custom-mm {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.asset-qr-config__label {
  color: var(--el-text-color-secondary);
  font-size: 12px;
  white-space: nowrap;
}

.asset-qr-config__fields {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.asset-qr-config__field-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
}

.asset-qr-sheet {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  max-height: 430px;
  overflow-y: auto;
  padding: 2px;
}

.asset-qr-sheet--single {
  grid-template-columns: minmax(0, 1fr);
}

.asset-qr-label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 12px;
  border: 1px dashed var(--el-border-color);
  border-radius: var(--el-border-radius-base);
  background: #ffffff;
  color: #0f172a;
}

.asset-qr-label.is-bordered {
  border-style: solid;
  border-color: #94a3b8;
}

.asset-qr-label__header {
  font-size: 12px;
  font-weight: 700;
  color: #0f172a;
  padding-bottom: 4px;
  border-bottom: 1px solid #cbd5e1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.asset-qr-label__main {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.asset-qr-sheet--single .asset-qr-label__main {
  grid-template-columns: 140px minmax(0, 1fr) auto;
}

.asset-qr-sheet--compact .asset-qr-label__main {
  grid-template-columns: 76px minmax(0, 1fr) auto;
  gap: 10px;
}

.asset-qr-label__image {
  display: block;
  width: 96px;
  height: 96px;
  image-rendering: pixelated;
}

.asset-qr-sheet--single .asset-qr-label__image {
  width: 140px;
  height: 140px;
}

.asset-qr-sheet--compact .asset-qr-label__image {
  width: 76px;
  height: 76px;
}

.asset-qr-label__copy {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.asset-qr-label__field {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  line-height: 1.25;
  font-size: 12px;
  color: #334155;
}

.asset-qr-label__field--assetNo {
  color: #0f172a;
  font-size: 15px;
  font-weight: 700;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

.asset-qr-label__field--name {
  color: #1e293b;
  font-size: 13px;
  font-weight: 600;
}

.asset-qr-label__field--serial,
.asset-qr-label__field--managementIp,
.asset-qr-label__field--oobIp,
.asset-qr-label__field--businessIp {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}

@media (max-width: 720px) {
  .asset-qr-sheet,
  .asset-qr-sheet--single {
    grid-template-columns: minmax(0, 1fr);
  }

  .asset-qr-label__main,
  .asset-qr-sheet--single .asset-qr-label__main {
    grid-template-columns: 84px minmax(0, 1fr);
  }

  .asset-qr-label__image,
  .asset-qr-sheet--single .asset-qr-label__image {
    width: 84px;
    height: 84px;
  }

  .asset-qr-label__download {
    grid-column: 2;
    justify-self: start;
  }
}
</style>
