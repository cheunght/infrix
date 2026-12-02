<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import { useI18n } from "vue-i18n";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import type { UploadFile } from "element-plus";
import type { SettingsContext } from "../page-context";
import { applyBranding, type Branding } from "../branding";
import { normalizeApiError } from "../error-handling";
import { isAbortError } from "../api";
import { revisionHeaders } from "../revision";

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
    // Tab query navigation can restart page loads after this component mounts.
    // Keep this read scoped to the component instead of the page load signal.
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
    const value = await props.context.request<Branding>("/system/settings/branding/", { method: "PATCH", headers: {"If-Match": revisionHeaders(saved.value)["If-Match"]}, body });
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
  <div v-loading="busy" class="settings-branding">
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false">
      <template v-if="!saved && !busy" #default>
        <el-button link type="danger" @click="load">{{ t('common.retry') }}</el-button>
      </template>
    </el-alert>
    <template v-if="saved">
      <section class="settings-system__section settings-branding__section">
        <div class="settings-system__form settings-branding__form">
          <el-form-item :label="t('branding.displayName')" :error="fields.display_name?.join('；')">
            <el-input v-model="name" class="settings-system__control" :maxlength="80" :disabled="busy || !context.can('settings.manage')" />
          </el-form-item>
          <el-form-item v-for="kind in kinds" :key="kind" :label="t(`branding.${kind}`)" :error="fields[kind]?.join('；')">
            <div class="settings-branding__upload">
              <img v-if="previewSource(kind)" class="settings-branding__preview" :src="previewSource(kind)!" :alt="t(`branding.${kind}`)" @error="clearPreview(kind)" />
              <el-upload :key="`${kind}-${uploadKey}`" :auto-upload="false" :limit="1" :accept="kind === 'favicon' ? '.png' : '.png,.jpg,.jpeg,.webp'" :disabled="busy || !context.can('settings.manage')" :on-change="(file: UploadFile) => select(kind, file)" :on-remove="() => removeFile(kind)">
                <el-button :disabled="busy || !context.can('settings.manage')">{{ t('common.upload') }}</el-button>
              </el-upload>
            </div>
          </el-form-item>
        </div>
        <p class="el-upload__tip">{{ t('branding.uploadHelp') }}</p>
      </section>
    </template>
  </div>
</template>
