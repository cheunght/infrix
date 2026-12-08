<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Connection, Message, Promotion, User } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import type { SmtpSecurityMode } from "../types";
import {
  systemSettingHelp,
  systemSettingLabel,
} from "./system-settings-ui";

const props = defineProps<{
  context: SettingsContext;
  dirty?: boolean;
}>();
const context = props.context;
const { t } = useI18n();
const form = context.systemSettingsForm;
const errors = context.systemSettingsFormErrors;
const systemSettingsSaving = context.systemSettingsSaving;
const systemSettings = context.systemSettings;
const systemSmtpTesting = context.systemSmtpTesting;
const systemSmtpTestRecipient = context.systemSmtpTestRecipient;

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);

const securityModes: ReadonlyArray<{ value: SmtpSecurityMode; labelKey: string; portHint: string }> = [
  { value: "starttls", labelKey: "settings.smtpSecurityStarttls", portHint: "Port 587" },
  { value: "ssl", labelKey: "settings.smtpSecuritySsl", portHint: "Port 465" },
  { value: "none", labelKey: "settings.smtpSecurityNone", portHint: "Port 25" },
];

const showDetails = computed(() =>
  form.value.smtp_enabled ||
  Boolean(form.value.smtp_host.trim()) ||
  Boolean(form.value.smtp_from_email.trim()) ||
  Boolean(form.value.smtp_username.trim()) ||
  Boolean(form.value.smtp_password) ||
  Boolean(
    errors.value.smtp_host ||
    errors.value.smtp_port ||
    errors.value.smtp_security_mode ||
    errors.value.smtp_username ||
    errors.value.smtp_password ||
    errors.value.smtp_from_email ||
    errors.value.smtp_from_name ||
    errors.value.smtp_timeout,
  ),
);

const smtpTestRecipientError = computed(() => {
  const value = systemSmtpTestRecipient.value.trim();
  return value && !/^\S+@\S+\.\S+$/.test(value)
    ? t("validation.invalidEmail")
    : "";
});

const canRunSmtpTest = computed(() => Boolean(
  context.can("settings.manage") &&
  !props.dirty &&
  !systemSettingsSaving.value &&
  !systemSmtpTesting.value &&
  !smtpTestRecipientError.value &&
  systemSettings.value?.smtp_enabled &&
  systemSmtpTestRecipient.value.trim(),
));

function selectSecurityMode(mode: SmtpSecurityMode) {
  if (!canEdit.value) return;
  const previous = form.value.smtp_security_mode;
  form.value.smtp_security_mode = mode;
  // Offer smart default port updates only when the current port is still the previous mode's standard port.
  const defaultPortByMode: Record<SmtpSecurityMode, number> = {
    starttls: 587,
    ssl: 465,
    none: 25,
  };
  if (form.value.smtp_port === defaultPortByMode[previous]) {
    form.value.smtp_port = defaultPortByMode[mode];
  }
}
</script>

<template>
  <section class="settings-system__section smtp-settings-page">
    <section class="smtp-banner">
      <div class="smtp-banner__copy">
        <div class="smtp-banner__title-row">
          <el-icon class="smtp-banner__icon" aria-hidden="true"><Message /></el-icon>
          <h2>{{ t('settings.smtpOverviewTitle') }}</h2>
          <el-tag
            v-if="systemSettings?.smtp_enabled"
            size="small"
            type="success"
            effect="plain"
          >{{ t('status.enabled') }}</el-tag>
          <el-tag
            v-if="systemSettings?.smtp_password_configured"
            size="small"
            type="info"
            effect="plain"
          >{{ t('settings.smtpPasswordConfiguredTag') }}</el-tag>
        </div>
        <p>{{ t('settings.smtpOverviewDesc') }}</p>
      </div>
      <div class="smtp-banner__switch">
        <el-form-item class="smtp-banner__switch-item" :error="errors.smtp_enabled">
          <el-switch
            v-model="form.smtp_enabled"
            :disabled="!canEdit"
            :aria-label="systemSettingLabel('smtp_enabled', t)"
          />
        </el-form-item>
        <span>{{ form.smtp_enabled ? t("status.enabled") : t("status.disabled") }}</span>
      </div>
    </section>

    <template v-if="showDetails">
      <section class="smtp-card">
        <header class="smtp-card__header">
          <div class="smtp-card__icon">
            <el-icon aria-hidden="true"><Connection /></el-icon>
          </div>
          <div>
            <h3>{{ t('settings.smtpServerGroupTitle') }}</h3>
            <p>{{ t('settings.smtpServerGroupDesc') }}</p>
          </div>
        </header>
        <div class="smtp-card__body">
          <el-form-item :label="systemSettingLabel('smtp_security_mode', t)" :error="errors.smtp_security_mode">
            <div class="smtp-mode-grid" role="radiogroup" :aria-label="systemSettingLabel('smtp_security_mode', t)">
              <button
                v-for="item in securityModes"
                :key="item.value"
                type="button"
                class="smtp-mode-option"
                :class="{ 'is-active': form.smtp_security_mode === item.value }"
                :aria-pressed="form.smtp_security_mode === item.value"
                :disabled="!canEdit"
                @click="selectSecurityMode(item.value)"
              >
                <span class="smtp-mode-option__name">{{ t(item.labelKey) }}</span>
                <span class="smtp-mode-option__hint">{{ item.portHint }}</span>
              </button>
            </div>
          </el-form-item>

          <div class="smtp-card__grid smtp-card__grid--server">
            <el-form-item :label="systemSettingLabel('smtp_host', t)" :error="errors.smtp_host">
              <el-input
                v-model="form.smtp_host"
                placeholder="smtp.example.com"
                :disabled="!canEdit"
                autocomplete="off"
              />
              <div class="settings-system__help">{{ systemSettingHelp("smtp_host", t) }}</div>
            </el-form-item>

            <el-form-item :label="systemSettingLabel('smtp_port', t)" :error="errors.smtp_port">
              <el-input-number
                v-model="form.smtp_port"
                :min="1"
                :max="65535"
                :step="1"
                :disabled="!canEdit"
              />
              <div class="settings-system__help">{{ systemSettingHelp("smtp_port", t) }}</div>
            </el-form-item>

            <el-form-item :label="systemSettingLabel('smtp_timeout', t)" :error="errors.smtp_timeout">
              <el-input-number
                v-model="form.smtp_timeout"
                :min="1"
                :max="120"
                :step="1"
                :disabled="!canEdit"
              />
              <div class="settings-system__help">{{ systemSettingHelp("smtp_timeout", t) }}</div>
            </el-form-item>
          </div>

          <el-form-item v-if="form.smtp_security_mode !== 'none'" :error="errors.smtp_allow_insecure_tls">
            <div class="smtp-inline-toggle">
              <div>
                <div class="smtp-inline-toggle__title">{{ systemSettingLabel('smtp_allow_insecure_tls', t) }}</div>
                <div class="settings-system__help">{{ systemSettingHelp('smtp_allow_insecure_tls', t) }}</div>
              </div>
              <div class="smtp-inline-toggle__switch">
                <el-switch
                  v-model="form.smtp_allow_insecure_tls"
                  :disabled="!canEdit"
                  :aria-label="systemSettingLabel('smtp_allow_insecure_tls', t)"
                />
                <span>{{ form.smtp_allow_insecure_tls ? t('status.enabled') : t('status.disabled') }}</span>
              </div>
            </div>
          </el-form-item>
        </div>
      </section>

      <section class="smtp-card">
        <header class="smtp-card__header">
          <div class="smtp-card__icon">
            <el-icon aria-hidden="true"><User /></el-icon>
          </div>
          <div>
            <h3>{{ t('settings.smtpAuthSenderGroupTitle') }}</h3>
            <p>{{ t('settings.smtpAuthSenderGroupDesc') }}</p>
          </div>
        </header>
        <div class="smtp-card__body">
          <div class="smtp-card__grid">
            <el-form-item :label="systemSettingLabel('smtp_from_email', t)" :error="errors.smtp_from_email">
              <el-input
                v-model="form.smtp_from_email"
                placeholder="noreply@example.com"
                :disabled="!canEdit"
                autocomplete="email"
              />
              <div class="settings-system__help">{{ systemSettingHelp("smtp_from_email", t) }}</div>
            </el-form-item>

            <el-form-item :label="systemSettingLabel('smtp_from_name', t)" :error="errors.smtp_from_name">
              <el-input
                v-model="form.smtp_from_name"
                placeholder="Infrix ITAM"
                :disabled="!canEdit"
              />
              <div class="settings-system__help">{{ systemSettingHelp("smtp_from_name", t) }}</div>
            </el-form-item>

            <el-form-item :label="systemSettingLabel('smtp_username', t)" :error="errors.smtp_username">
              <el-input
                v-model="form.smtp_username"
                :disabled="!canEdit"
                autocomplete="username"
              />
              <div class="settings-system__help">{{ systemSettingHelp("smtp_username", t) }}</div>
            </el-form-item>

            <el-form-item :error="errors.smtp_password">
              <template #label>
                <span class="smtp-label-row">
                  <span>{{ t('settings.smtpPassword') }}</span>
                  <el-tag
                    v-if="systemSettings?.smtp_password_configured"
                    size="small"
                    type="success"
                    effect="plain"
                  >{{ t('settings.secretConfigured') }}</el-tag>
                </span>
              </template>
              <el-input
                v-model="form.smtp_password"
                type="password"
                show-password
                :disabled="!canEdit"
                autocomplete="new-password"
                :placeholder="
                  systemSettings?.smtp_password_configured
                    ? t('settings.smtpPasswordKeep')
                    : t('settings.smtpPasswordPlaceholder')
                "
              />
              <div class="settings-system__help">
                {{
                  systemSettings?.smtp_password_configured
                    ? t(form.smtp_username.trim() ? "settings.smtpPasswordConfigured" : "settings.smtpPasswordClearOnSave")
                    : t("settings.smtpPasswordNotConfigured")
                }}
              </div>
            </el-form-item>
          </div>
        </div>
      </section>

      <section class="smtp-card">
        <header class="smtp-card__header">
          <div class="smtp-card__icon">
            <el-icon aria-hidden="true"><Promotion /></el-icon>
          </div>
          <div>
            <h3>{{ t('settings.smtpTestGroupTitle') }}</h3>
            <p>{{ t('settings.smtpTestGroupDesc') }}</p>
          </div>
        </header>
        <div class="smtp-card__body">
          <el-form-item
            :label="t('settings.smtpTestRecipient')"
            :error="smtpTestRecipientError"
          >
            <div class="smtp-test-row">
              <el-input
                v-model="systemSmtpTestRecipient"
                type="email"
                :disabled="!context.can('settings.manage') || systemSmtpTesting"
                autocomplete="email"
                :placeholder="t('settings.smtpTestRecipientPlaceholder')"
              />
              <el-button
                v-if="context.can('settings.manage')"
                type="primary"
                plain
                :loading="systemSmtpTesting"
                :disabled="!canRunSmtpTest"
                @click="context.testSystemSmtp"
              >{{ t("settings.smtpTest") }}</el-button>
            </div>
            <div class="settings-system__help">
              {{
                dirty
                  ? t("settings.smtpTestSaveFirst")
                  : !systemSettings?.smtp_enabled
                    ? t("settings.smtpTestEnableFirst")
                    : t("settings.smtpTestRecipientHelp")
              }}
            </div>
          </el-form-item>
        </div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.smtp-settings-page {
  display: grid;
  gap: 18px;
  max-width: 960px;
}

.smtp-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px 20px;
  padding: 16px 20px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
}

.smtp-banner__copy {
  flex: 1 1 360px;
  min-width: 0;
}

.smtp-banner__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.smtp-banner__icon {
  color: var(--el-color-primary);
  font-size: 16px;
}

.smtp-banner__title-row h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.smtp-banner__copy p {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.smtp-banner__switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--el-text-color-regular);
  white-space: nowrap;
}

.smtp-banner__switch-item {
  margin-bottom: 0;
}

.smtp-card {
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  overflow: hidden;
}

.smtp-card__header {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px 20px;
}

.smtp-card__icon {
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

.smtp-card__header h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.smtp-card__header p {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.smtp-card__body {
  display: grid;
  gap: 16px;
  padding: 16px 20px 18px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.smtp-card__body :deep(.el-form-item) {
  margin-bottom: 0;
}

.smtp-mode-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
}

.smtp-mode-option {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  padding: 10px 12px;
  border: 1px solid var(--el-border-color);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.smtp-mode-option:hover:not(:disabled) {
  border-color: var(--el-color-primary);
}

.smtp-mode-option.is-active {
  border-color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
}

.smtp-mode-option:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.smtp-mode-option__name {
  font-size: 13px;
  font-weight: 600;
}

.smtp-mode-option__hint {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.smtp-card__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 20px;
}

.smtp-card__grid--server {
  grid-template-columns: minmax(0, 1fr) 160px 160px;
}

.smtp-label-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.smtp-test-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: min(100%, 520px);
}

.smtp-test-row :deep(.el-input) {
  flex: 1;
  min-width: 0;
}

.smtp-inline-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  width: 100%;
  padding: 12px 14px;
  border-radius: var(--el-border-radius-base);
  border: 1px solid var(--el-border-color-lighter);
  background: var(--el-fill-color-lighter);
}

.smtp-inline-toggle__title {
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.smtp-inline-toggle__switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--el-text-color-regular);
  white-space: nowrap;
}

@media (max-width: 780px) {
  .smtp-mode-grid,
  .smtp-card__grid,
  .smtp-card__grid--server {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
