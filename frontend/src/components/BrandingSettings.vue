<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { Brush, Picture, Upload } from "@element-plus/icons-vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import type { UploadFile } from "element-plus";
import type { SettingsContext } from "../page-context";
import { applyBranding, type Branding } from "../branding";
import { normalizeApiError } from "../error-handling";
import { isAbortError } from "../api";
import { revisionHeaders } from "../revision";
import defaultWordmarkLight from "../assets/infrix-wordmark.png";
import defaultWordmarkDark from "../assets/infrix-wordmark-dark.png";
import defaultMarkLight from "../assets/infrix-mark.png";

const props = defineProps<{ context: SettingsContext }>();
const { t } = useI18n();
const name = ref("");
const saved = ref<Branding | null>(null);
const busy = ref(false);
const ready = computed(() => Boolean(saved.value));
const error = ref("");
const fields = ref<Record<string, string[]>>({});
const files = ref<Partial<Record<string, File>>>({});
const previewUrls = ref<Partial<Record<string, string>>>({});
const kinds = ["logo", "compact_logo", "favicon"] as const;
const uploadKey = ref(0);
let generation = 0;
let loadController: AbortController | null = null;

const canEdit = computed(() => !busy.value && props.context.can("settings.manage"));

const effectiveDisplayName = computed(() => name.value.trim() || "infrix");
const hasCustomLogo = computed(() => Boolean(previewSource("logo")));
const liveWordmarkLight = computed(() => previewSource("logo") || defaultWordmarkLight);
const liveWordmarkDark = computed(() => previewSource("logo") || defaultWordmarkDark);
const liveFavicon = computed(() => previewSource("favicon") || defaultMarkLight);

function revokePreview(kind: string) {
  const existing = previewUrls.value[kind];
  if (existing) {
    URL.revokeObjectURL(existing);
    delete previewUrls.value[kind];
  }
}

function revokeAllPreviews() {
  for (const kind of Object.keys(previewUrls.value)) {
    revokePreview(kind);
  }
}

onBeforeUnmount(() => {
  generation += 1;
  loadController?.abort();
  revokeAllPreviews();
});

function accept(value: Branding) {
  saved.value = value;
  name.value = value.display_name;
  files.value = {};
  revokeAllPreviews();
  uploadKey.value += 1;
}

const dirty = computed(() =>
  Boolean(saved.value && (name.value !== saved.value.display_name || Object.keys(files.value).length > 0)),
);

async function load() {
  const current = ++generation;
  loadController?.abort();
  const controller = new AbortController();
  loadController = controller;
  error.value = "";
  busy.value = true;
  try {
    const value = await props.context.request<Branding>("/system/settings/branding/", { signal: controller.signal });
    if (current === generation) accept(value);
  } catch (cause) {
    if (current === generation && !isAbortError(cause)) error.value = normalizeApiError(cause).message;
  } finally {
    if (current === generation) {
      busy.value = false;
      loadController = null;
    }
  }
}

function select(kind: string, file: UploadFile) {
  if (file.raw) {
    files.value = { ...files.value, [kind]: file.raw };
    revokePreview(kind);
    previewUrls.value = { ...previewUrls.value, [kind]: URL.createObjectURL(file.raw) };
  }
}

function removeFile(kind: string) {
  const next = { ...files.value };
  delete next[kind];
  files.value = next;
  revokePreview(kind);
}

function previewSource(kind: typeof kinds[number]): string | null {
  return previewUrls.value[kind] || saved.value?.[kind] || null;
}

function clearPreview(kind: typeof kinds[number]) {
  if (previewUrls.value[kind]) {
    revokePreview(kind);
    return;
  }
  if (saved.value) saved.value = { ...saved.value, [kind]: null };
}

function assetHintKey(kind: typeof kinds[number]): string {
  if (kind === "logo") return "branding.logoHint";
  if (kind === "compact_logo") return "branding.compactLogoHint";
  return "branding.faviconHint";
}

async function save(reset = false) {
  if (busy.value) return;
  const current = ++generation;
  busy.value = true;
  error.value = "";
  fields.value = {};
  const body = new FormData();
  if (reset) body.append("reset", "true");
  else {
    body.append("display_name", name.value);
    for (const kind of kinds) if (files.value[kind]) body.append(kind, files.value[kind]!);
  }
  try {
    const value = await props.context.request<Branding>("/system/settings/branding/", {
      method: "PATCH",
      headers: { "If-Match": revisionHeaders(saved.value)["If-Match"] },
      body,
    });
    applyBranding(value);
    if (current === generation) {
      accept(value);
      ElMessage.success(t("common.saveSuccess"));
    }
  } catch (cause) {
    if (current === generation) {
      const normalized = normalizeApiError(cause);
      fields.value = normalized.fieldErrors;
      error.value = normalized.message;
    }
  } finally {
    if (current === generation) busy.value = false;
  }
}

onMounted(load);

defineExpose({ busy, ready, dirty, save });
</script>

<template>
  <div v-loading="busy" class="branding-settings-page">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false">
      <template v-if="!saved && !busy" #default>
        <el-button link type="danger" @click="load">{{ t('common.retry') }}</el-button>
      </template>
    </el-alert>

    <template v-if="saved">
      <section class="branding-preview-banner">
        <div class="branding-preview-banner__header">
          <div class="branding-preview-banner__title-row">
            <el-icon class="branding-preview-banner__icon" aria-hidden="true"><Brush /></el-icon>
            <h2>{{ t('branding.previewTitle') }}</h2>
          </div>
          <p>{{ t('branding.previewDesc') }}</p>
        </div>
        <div class="branding-preview-grid">
          <div class="branding-preview-tile branding-preview-tile--light">
            <span class="branding-preview-tile__label">{{ t('branding.previewLight') }}</span>
            <div class="branding-preview-tile__bar">
              <img :src="liveWordmarkLight" :alt="effectiveDisplayName" class="branding-preview-tile__logo" />
            </div>
          </div>
          <div class="branding-preview-tile branding-preview-tile--dark">
            <span class="branding-preview-tile__label">{{ t('branding.previewDark') }}</span>
            <div class="branding-preview-tile__bar">
              <img
                :src="liveWordmarkDark"
                :alt="effectiveDisplayName"
                class="branding-preview-tile__logo"
                :class="{ 'is-custom-logo': hasCustomLogo }"
              />
            </div>
          </div>
          <div class="branding-preview-tile branding-preview-tile--tab">
            <span class="branding-preview-tile__label">{{ t('branding.previewBrowserTab') }}</span>
            <div class="branding-preview-browser-tab">
              <img :src="liveFavicon" :alt="effectiveDisplayName" class="branding-preview-browser-tab__icon" />
              <span>{{ effectiveDisplayName }}</span>
            </div>
          </div>
        </div>
      </section>

      <section class="branding-card">
        <header class="branding-card__header">
          <div class="branding-card__icon">
            <el-icon aria-hidden="true"><Brush /></el-icon>
          </div>
          <div>
            <h3>{{ t('branding.identityGroupTitle') }}</h3>
            <p>{{ t('branding.identityGroupDesc') }}</p>
          </div>
        </header>
        <div class="branding-card__body">
          <el-form-item :label="t('branding.displayName')" :error="fields.display_name?.join('；')">
            <el-input
              v-model="name"
              :maxlength="80"
              show-word-limit
              style="width: min(100%, 420px)"
              :disabled="!canEdit"
            />
            <div class="settings-system__help">{{ t('branding.displayNameHelp') }}</div>
          </el-form-item>
        </div>
      </section>

      <section class="branding-card">
        <header class="branding-card__header">
          <div class="branding-card__icon">
            <el-icon aria-hidden="true"><Picture /></el-icon>
          </div>
          <div>
            <h3>{{ t('branding.assetsGroupTitle') }}</h3>
            <p>{{ t('branding.uploadHelp') }}</p>
          </div>
        </header>
        <div class="branding-card__body">
          <div class="branding-assets-grid">
            <el-form-item
              v-for="kind in kinds"
              :key="kind"
              class="branding-asset-item"
              :label="t(`branding.${kind}`)"
              :error="fields[kind]?.join('；')"
            >
              <div class="branding-asset-box">
                <div class="branding-asset-box__stage" :class="{ 'is-favicon': kind === 'favicon' }">
                  <img
                    v-if="previewSource(kind)"
                    class="branding-asset-box__img"
                    :src="previewSource(kind)!"
                    :alt="t(`branding.${kind}`)"
                    @error="clearPreview(kind)"
                  />
                  <span v-else class="branding-asset-box__empty">{{ t('branding.usingDefaultAsset') }}</span>
                </div>
                <p class="branding-asset-box__hint">{{ t(assetHintKey(kind)) }}</p>
                <el-upload
                  :key="`${kind}-${uploadKey}`"
                  class="branding-asset-box__upload"
                  :auto-upload="false"
                  :limit="1"
                  :accept="kind === 'favicon' ? '.png' : '.png,.jpg,.jpeg,.webp'"
                  :disabled="!canEdit"
                  :on-change="(file: UploadFile) => select(kind, file)"
                  :on-remove="() => removeFile(kind)"
                >
                  <el-button size="small" :icon="Upload" :disabled="!canEdit">
                    {{ previewSource(kind) ? t('branding.replaceImage') : t('common.upload') }}
                  </el-button>
                </el-upload>
              </div>
            </el-form-item>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.branding-settings-page {
  display: grid;
  gap: 18px;
  max-width: 960px;
}

.branding-preview-banner {
  display: grid;
  gap: 14px;
  padding: 16px 20px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
}

.branding-preview-banner__title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.branding-preview-banner__icon {
  color: var(--el-color-primary);
  font-size: 16px;
}

.branding-preview-banner__title-row h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.branding-preview-banner__header p {
  margin: 4px 0 0;
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.branding-preview-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.branding-preview-tile {
  display: grid;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--el-border-radius-base);
  border: 1px solid var(--el-border-color-light);
}

.branding-preview-tile--light {
  background: #ffffff;
  color: #475569;
}

.branding-preview-tile--dark {
  background: #0f172a;
  border-color: #1e293b;
  color: #94a3b8;
}

.branding-preview-tile--tab {
  background: var(--el-bg-color);
  color: var(--el-text-color-secondary);
}

.branding-preview-tile__label {
  font-size: 11px;
  line-height: 1.2;
}

.branding-preview-tile__bar {
  display: flex;
  align-items: center;
  min-height: 36px;
}

.branding-preview-tile__logo {
  max-height: 28px;
  max-width: 150px;
  object-fit: contain;
}

.branding-preview-tile--dark .branding-preview-tile__logo.is-custom-logo {
  padding: 4px 8px;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.94);
}

.branding-preview-browser-tab {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  max-width: 100%;
  padding: 6px 10px;
  border-radius: 6px;
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  color: var(--el-text-color-primary);
  font-size: 12px;
  font-weight: 500;
}

.branding-preview-browser-tab span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.branding-preview-browser-tab__icon {
  width: 16px;
  height: 16px;
  object-fit: contain;
  flex-shrink: 0;
}

.branding-card {
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  overflow: hidden;
}

.branding-card__header {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px 20px;
}

.branding-card__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 34px;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-color-primary);
  font-size: 17px;
}

.branding-card__header h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.branding-card__header p {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.branding-card__body {
  padding: 16px 20px 18px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.branding-card__body :deep(.el-form-item) {
  margin-bottom: 0;
}

.branding-assets-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
}

.branding-asset-item {
  min-width: 0;
}

.branding-asset-box {
  display: grid;
  gap: 10px;
  width: 100%;
  padding: 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
}

.branding-asset-box__stage {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 76px;
  padding: 8px;
  border-radius: 6px;
  border: 1px dashed var(--el-border-color);
  background: var(--el-bg-color);
}

.branding-asset-box__img {
  max-width: 100%;
  max-height: 56px;
  object-fit: contain;
}

.branding-asset-box__stage.is-favicon .branding-asset-box__img {
  width: 36px;
  height: 36px;
}

.branding-asset-box__empty {
  font-size: 12px;
  color: var(--el-text-color-placeholder);
}

.branding-asset-box__hint {
  margin: 0;
  font-size: 12px;
  line-height: 1.45;
  color: var(--el-text-color-secondary);
  min-height: 34px;
}

.branding-asset-box__upload {
  width: 100%;
}

@media (max-width: 820px) {
  .branding-preview-grid,
  .branding-assets-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
