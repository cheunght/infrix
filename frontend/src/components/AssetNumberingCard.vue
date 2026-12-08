<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Ticket } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import {
  systemSettingDefinition,
  systemSettingHelp,
  systemSettingLabel,
  systemSettingOptionLabel,
} from "./system-settings-ui";

const props = defineProps<{ context: SettingsContext }>();
const context = props.context;
const { t } = useI18n();
const form = context.systemSettingsForm;
const errors = context.systemSettingsFormErrors;
const systemSettingsSaving = context.systemSettingsSaving;

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);

const patternPlaceholders = [
  { token: "{PREFIX}", descKey: "settings.placeholderPrefix" },
  { token: "{TYPE}", descKey: "settings.placeholderType" },
  { token: "{DC}", descKey: "settings.placeholderDc" },
  { token: "{YYYY}", descKey: "settings.placeholderYyyy" },
  { token: "{YY}", descKey: "settings.placeholderYy" },
  { token: "{YYYYMM}", descKey: "settings.placeholderYyyymm" },
  { token: "{YYYYMMDD}", descKey: "settings.placeholderYyyymmdd" },
  { token: "{SEQ}", descKey: "settings.placeholderSeq" },
] as const;

const showDetails = computed(() =>
  form.value.asset_no_auto_enabled ||
  Boolean(errors.value.asset_no_prefix) ||
  Boolean(errors.value.asset_no_pattern) ||
  Boolean(errors.value.asset_no_seq_digits) ||
  Boolean(errors.value.asset_no_next_seq) ||
  Boolean(errors.value.asset_no_reset_policy),
);

function appendPlaceholder(token: string) {
  if (!canEdit.value) return;
  const current = String(form.value.asset_no_pattern || "").trim();
  if (!current) {
    form.value.asset_no_pattern = token;
    return;
  }
  const needsSeparator = !current.endsWith("-") && !current.endsWith("_") && !current.endsWith("/");
  form.value.asset_no_pattern = `${current}${needsSeparator ? "-" : ""}${token}`;
}

const numberingPreviews = computed(() => {
  const now = new Date();
  const yyyy = String(now.getFullYear());
  const yy = yyyy.slice(-2);
  const mm = String(now.getMonth() + 1).padStart(2, "0");
  const dd = String(now.getDate()).padStart(2, "0");
  const prefix = String(form.value.asset_no_prefix || "AST").trim().toUpperCase().replace(/[^A-Z0-9_-]+/g, "") || "AST";
  const pattern = String(form.value.asset_no_pattern || "{PREFIX}-{YYYY}-{SEQ}").trim() || "{PREFIX}-{YYYY}-{SEQ}";
  const digits = Math.max(2, Math.min(8, Number(form.value.asset_no_seq_digits) || 4));
  const startSeq = Math.max(1, Number(form.value.asset_no_next_seq) || 1);
  return [startSeq, startSeq + 1].map((seq) =>
    pattern
      .replace(/\{PREFIX\}/g, prefix)
      .replace(/\{TYPE\}/g, "SRV")
      .replace(/\{DC\}/g, "DC1")
      .replace(/\{YYYY\}/g, yyyy)
      .replace(/\{YY\}/g, yy)
      .replace(/\{YYYYMM\}/g, `${yyyy}${mm}`)
      .replace(/\{YYYYMMDD\}/g, `${yyyy}${mm}${dd}`)
      .replace(/\{SEQ\}/g, String(seq).padStart(digits, "0")),
  );
});
</script>

<template>
  <section class="settings-card">
    <header class="settings-card__header">
      <div class="settings-card__title-group">
        <div class="settings-card__icon">
          <el-icon aria-hidden="true"><Ticket /></el-icon>
        </div>
        <div>
          <div class="settings-card__title-row">
            <h3>{{ t('settings.assetNumberingSection') }}</h3>
            <el-tag
              v-if="form.asset_no_auto_enabled"
              size="small"
              type="primary"
              effect="plain"
            >{{ numberingPreviews[0] }}</el-tag>
          </div>
          <p>{{ t('settings.assetNumberingSectionHelp') }}</p>
        </div>
      </div>
      <div class="settings-card__switch">
        <el-form-item class="settings-card__switch-item" :error="errors.asset_no_auto_enabled">
          <el-switch
            v-model="form.asset_no_auto_enabled"
            :disabled="!canEdit"
            :aria-label="systemSettingLabel('asset_no_auto_enabled', t)"
          />
        </el-form-item>
        <span>{{ form.asset_no_auto_enabled ? t('status.enabled') : t('status.disabled') }}</span>
      </div>
    </header>

    <div v-if="showDetails" class="settings-card__body">
      <div class="settings-numbering-grid">
        <el-form-item :label="systemSettingLabel('asset_no_prefix', t)" :error="errors.asset_no_prefix">
          <el-input
            v-model="form.asset_no_prefix"
            maxlength="24"
            placeholder="AST"
            :disabled="!canEdit"
          />
          <div class="settings-system__help">{{ systemSettingHelp('asset_no_prefix', t) }}</div>
        </el-form-item>

        <el-form-item :label="systemSettingLabel('asset_no_pattern', t)" :error="errors.asset_no_pattern">
          <el-input
            v-model="form.asset_no_pattern"
            maxlength="80"
            placeholder="{PREFIX}-{YYYY}-{SEQ}"
            :disabled="!canEdit"
          />
          <div class="settings-numbering-placeholders">
            <button
              v-for="item in patternPlaceholders"
              :key="item.token"
              type="button"
              class="settings-numbering-chip"
              :disabled="!canEdit"
              :title="t(item.descKey)"
              @click="appendPlaceholder(item.token)"
            >
              <code>{{ item.token }}</code>
              <span>{{ t(item.descKey) }}</span>
            </button>
          </div>
          <div class="settings-system__help">{{ systemSettingHelp('asset_no_pattern', t) }}</div>
        </el-form-item>

        <el-form-item :label="systemSettingLabel('asset_no_seq_digits', t)" :error="errors.asset_no_seq_digits">
          <el-input-number
            v-model="form.asset_no_seq_digits"
            :min="2"
            :max="8"
            :step="1"
            :disabled="!canEdit"
          />
          <div class="settings-system__help">{{ systemSettingHelp('asset_no_seq_digits', t) }}</div>
        </el-form-item>

        <el-form-item :label="systemSettingLabel('asset_no_next_seq', t)" :error="errors.asset_no_next_seq">
          <el-input-number
            v-model="form.asset_no_next_seq"
            :min="1"
            :max="99999999"
            :step="1"
            :disabled="!canEdit"
          />
          <div class="settings-system__help">{{ systemSettingHelp('asset_no_next_seq', t) }}</div>
        </el-form-item>

        <el-form-item :label="systemSettingLabel('asset_no_reset_policy', t)" :error="errors.asset_no_reset_policy">
          <el-select v-model="form.asset_no_reset_policy" :disabled="!canEdit" style="width: 100%">
            <el-option
              v-for="option in (systemSettingDefinition('asset_no_reset_policy')?.options || [])"
              :key="String(option.value)"
              :label="systemSettingOptionLabel('asset_no_reset_policy', option, t)"
              :value="option.value"
            />
          </el-select>
          <div class="settings-system__help">{{ systemSettingHelp('asset_no_reset_policy', t) }}</div>
        </el-form-item>
      </div>

      <div class="settings-numbering-preview" role="status">
        <span class="settings-numbering-preview__label">{{ t('settings.assetNoPreviewLabel') }}</span>
        <div class="settings-numbering-preview__codes">
          <code v-for="code in numberingPreviews" :key="code">{{ code }}</code>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.settings-card {
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  overflow: hidden;
}

.settings-card__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 20px;
}

.settings-card__title-group {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.settings-card__icon {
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

.settings-card__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.settings-card__title-row h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.settings-card__title-group p {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.settings-card__switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--el-text-color-regular);
  white-space: nowrap;
}

.settings-card__switch-item {
  margin-bottom: 0;
}

.settings-card__body {
  display: grid;
  gap: 16px;
  padding: 16px 20px 18px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.settings-card__body :deep(.el-form-item) {
  margin-bottom: 0;
}

.settings-numbering-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 20px;
}

.settings-numbering-placeholders {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.settings-numbering-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 8px;
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.5;
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease;
}

.settings-numbering-chip:hover:not(:disabled) {
  border-color: var(--el-color-primary);
  color: var(--el-color-primary);
}

.settings-numbering-chip:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.settings-numbering-chip code {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 11px;
  color: var(--el-color-primary);
}

.settings-numbering-preview {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-lighter);
}

.settings-numbering-preview__label {
  font-size: 13px;
  color: var(--el-text-color-secondary);
}

.settings-numbering-preview__codes {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.settings-numbering-preview__codes code {
  padding: 2px 8px;
  border-radius: 4px;
  background: var(--el-bg-color);
  border: 1px solid var(--el-border-color-light);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

@media (max-width: 760px) {
  .settings-numbering-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
