<script setup lang="ts">
import { computed, watch } from "vue";
import { useI18n } from "vue-i18n";
import { ChatDotRound } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import type { WebhookAlertKind, WebhookProvider } from "../types";
import { systemSettingHelp, systemSettingLabel } from "./system-settings-ui";

const props = defineProps<{
  context: SettingsContext;
  dirty: boolean;
}>();

const context = props.context;
const { t } = useI18n();
const form = context.systemSettingsForm;
const errors = context.systemSettingsFormErrors;
const systemSettings = context.systemSettings;
const systemSettingsSaving = context.systemSettingsSaving;
const systemWebhookTesting = context.systemWebhookTesting;

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);

const providerCards: ReadonlyArray<{ value: WebhookProvider; labelKey: string; badge: string }> = [
  { value: "wecom", labelKey: "settings.webhookProviderWecom", badge: "WeCom" },
  { value: "dingtalk", labelKey: "settings.webhookProviderDingtalk", badge: "DingTalk" },
  { value: "feishu", labelKey: "settings.webhookProviderFeishu", badge: "Feishu" },
  { value: "generic", labelKey: "settings.webhookProviderGeneric", badge: "JSON" },
];

const alertKindOptions: ReadonlyArray<{ value: WebhookAlertKind; labelKey: string }> = [
  { value: "fault", labelKey: "notifications.kindFault" },
  { value: "maintenance", labelKey: "notifications.kindMaintenance" },
  { value: "spare", labelKey: "notifications.kindSpare" },
  { value: "inventory", labelKey: "notifications.kindInventory" },
  { value: "license", labelKey: "notifications.kindLicense" },
];

function toggleAlertKind(kind: WebhookAlertKind, checked: boolean) {
  if (!canEdit.value) return;
  const current = new Set(form.value.webhook_alert_kinds || []);
  if (checked) current.add(kind);
  else current.delete(kind);
  form.value.webhook_alert_kinds = alertKindOptions
    .map((item) => item.value)
    .filter((value) => current.has(value));
}

const showDetails = computed(() =>
  form.value.webhook_enabled ||
  Boolean(form.value.webhook_url.trim()) ||
  Boolean(form.value.webhook_secret) ||
  Boolean(errors.value.webhook_url) ||
  Boolean(errors.value.webhook_secret) ||
  Boolean(errors.value.webhook_provider) ||
  Boolean(errors.value.webhook_timeout),
);

const webhookProviderGuide = computed(() => {
  if (form.value.webhook_provider === "wecom") return t("settings.webhookGuideWecom");
  if (form.value.webhook_provider === "dingtalk") return t("settings.webhookGuideDingtalk");
  if (form.value.webhook_provider === "feishu") return t("settings.webhookGuideFeishu");
  return t("settings.webhookGuideGeneric");
});

const webhookUrlPlaceholder = computed(() => {
  if (systemSettings.value?.webhook_url_configured && !form.value.webhook_clear_url) {
    return t("settings.webhookUrlConfiguredPlaceholder");
  }
  if (form.value.webhook_provider === "wecom") return "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...";
  if (form.value.webhook_provider === "dingtalk") return "https://oapi.dingtalk.com/robot/send?access_token=...";
  if (form.value.webhook_provider === "feishu") return "https://open.feishu.cn/open-apis/bot/v2/hook/...";
  return "https://example.com/webhooks/infrix";
});

const webhookSecretPlaceholder = computed(() => {
  if (systemSettings.value?.webhook_secret_configured && !form.value.webhook_clear_secret) {
    return t("settings.webhookSecretConfiguredPlaceholder");
  }
  return t("settings.webhookSecretPlaceholder");
});

const canTestWebhook = computed(() => Boolean(
  context.can("settings.manage") &&
  !props.dirty &&
  !systemSettingsSaving.value &&
  !systemWebhookTesting.value &&
  systemSettings.value?.webhook_enabled &&
  systemSettings.value?.webhook_url_configured,
));

watch(() => form.value.webhook_url, (val) => {
  if (val && form.value.webhook_clear_url) form.value.webhook_clear_url = false;
});

watch(() => form.value.webhook_secret, (val) => {
  if (val && form.value.webhook_clear_secret) form.value.webhook_clear_secret = false;
});

function selectProvider(provider: WebhookProvider) {
  if (!canEdit.value) return;
  form.value.webhook_provider = provider;
}
</script>

<template>
  <section class="delivery-channel-card">
    <header class="delivery-channel-card__header">
      <div class="delivery-channel-card__title-group">
        <div class="delivery-channel-card__icon">
          <el-icon aria-hidden="true"><ChatDotRound /></el-icon>
        </div>
        <div>
          <div class="delivery-channel-card__title-row">
            <h3>{{ t('settings.webhookSection') }}</h3>
            <el-tag
              v-if="systemSettings?.webhook_url_configured && !form.webhook_clear_url"
              size="small"
              type="success"
              effect="plain"
            >{{ t('settings.secretConfigured') }}</el-tag>
          </div>
          <p>{{ t('settings.webhookSectionHelp') }}</p>
        </div>
      </div>

      <div class="delivery-channel-card__switch">
        <el-form-item class="delivery-channel-card__switch-item" :error="errors.webhook_enabled">
          <el-switch
            v-model="form.webhook_enabled"
            :disabled="!canEdit"
            :aria-label="systemSettingLabel('webhook_enabled', t)"
          />
        </el-form-item>
        <span>{{ form.webhook_enabled ? t('status.enabled') : t('status.disabled') }}</span>
      </div>
    </header>

    <div v-if="showDetails" class="delivery-channel-card__body">
      <el-form-item :label="systemSettingLabel('webhook_provider', t)" :error="errors.webhook_provider">
        <div class="webhook-provider-grid" role="radiogroup" :aria-label="systemSettingLabel('webhook_provider', t)">
          <button
            v-for="item in providerCards"
            :key="item.value"
            type="button"
            class="webhook-provider-option"
            :class="{ 'is-active': form.webhook_provider === item.value }"
            :aria-pressed="form.webhook_provider === item.value"
            :disabled="!canEdit"
            @click="selectProvider(item.value)"
          >
            <span class="webhook-provider-option__name">{{ t(item.labelKey) }}</span>
            <span class="webhook-provider-option__badge">{{ item.badge }}</span>
          </button>
        </div>
        <div class="settings-system__help">{{ webhookProviderGuide }}</div>
      </el-form-item>

      <div class="delivery-channel-card__grid">
        <el-form-item class="delivery-channel-card__full" :error="errors.webhook_url">
          <template #label>
            <span class="delivery-channel-card__label-row">
              <span>{{ t('settings.webhookUrl') }}</span>
              <el-tag
                v-if="systemSettings?.webhook_url_configured && !form.webhook_clear_url"
                size="small"
                type="success"
                effect="plain"
              >{{ t('settings.secretConfigured') }}</el-tag>
            </span>
          </template>
          <el-input
            v-model="form.webhook_url"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="webhookUrlPlaceholder"
            :disabled="!canEdit"
          />
          <div class="delivery-channel-card__field-meta">
            <span class="settings-system__help">{{ t('settings.webhookUrlHelp') }}</span>
            <el-checkbox
              v-if="systemSettings?.webhook_url_configured"
              v-model="form.webhook_clear_url"
              size="small"
              :disabled="!canEdit || Boolean(form.webhook_url.trim())"
            >{{ t('settings.webhookClearUrl') }}</el-checkbox>
          </div>
        </el-form-item>

        <el-form-item :error="errors.webhook_secret">
          <template #label>
            <span class="delivery-channel-card__label-row">
              <span>{{ t('settings.webhookSecret') }}</span>
              <el-tag
                v-if="systemSettings?.webhook_secret_configured && !form.webhook_clear_secret"
                size="small"
                type="success"
                effect="plain"
              >{{ t('settings.secretConfigured') }}</el-tag>
            </span>
          </template>
          <el-input
            v-model="form.webhook_secret"
            type="password"
            show-password
            autocomplete="off"
            :placeholder="webhookSecretPlaceholder"
            :disabled="!canEdit"
          />
          <div class="delivery-channel-card__field-meta">
            <span class="settings-system__help">{{ t('settings.webhookSecretHelp') }}</span>
            <el-checkbox
              v-if="systemSettings?.webhook_secret_configured"
              v-model="form.webhook_clear_secret"
              size="small"
              :disabled="!canEdit || Boolean(form.webhook_secret)"
            >{{ t('settings.webhookClearSecret') }}</el-checkbox>
          </div>
        </el-form-item>

        <el-form-item :label="systemSettingLabel('webhook_timeout', t)" :error="errors.webhook_timeout">
          <el-input-number
            v-model="form.webhook_timeout"
            :min="3"
            :max="30"
            :step="1"
            :disabled="!canEdit"
          />
          <div class="settings-system__help">{{ systemSettingHelp('webhook_timeout', t) }}</div>
        </el-form-item>

        <el-form-item class="delivery-channel-card__full" :error="errors.webhook_realtime_fault">
          <div class="webhook-inline-toggle">
            <div>
              <div class="webhook-inline-toggle__title">{{ systemSettingLabel('webhook_realtime_fault', t) }}</div>
              <div class="settings-system__help">{{ systemSettingHelp('webhook_realtime_fault', t) }}</div>
            </div>
            <div class="webhook-inline-toggle__switch">
              <el-switch
                v-model="form.webhook_realtime_fault"
                :disabled="!canEdit"
                :aria-label="systemSettingLabel('webhook_realtime_fault', t)"
              />
              <span>{{ form.webhook_realtime_fault ? t('status.enabled') : t('status.disabled') }}</span>
            </div>
          </div>
        </el-form-item>

        <el-form-item class="delivery-channel-card__full" :label="systemSettingLabel('webhook_alert_kinds', t)" :error="errors.webhook_alert_kinds">
          <div class="webhook-kinds-group">
            <el-checkbox
              v-for="item in alertKindOptions"
              :key="item.value"
              :model-value="(form.webhook_alert_kinds || []).includes(item.value)"
              :disabled="!canEdit"
              @change="(val: unknown) => toggleAlertKind(item.value, Boolean(val))"
            >
              {{ t(item.labelKey) }}
            </el-checkbox>
          </div>
          <div class="settings-system__help">{{ systemSettingHelp('webhook_alert_kinds', t) }}</div>
        </el-form-item>
      </div>

      <div v-if="context.can('settings.manage')" class="delivery-channel-card__footer">
        <el-button
          type="primary"
          plain
          size="small"
          :loading="systemWebhookTesting"
          :disabled="!canTestWebhook"
          @click="context.testSystemWebhook()"
        >{{ t('settings.webhookTestSend') }}</el-button>
        <span class="delivery-channel-card__hint">
          {{ dirty ? t('settings.webhookTestSaveFirst') : t('settings.webhookTestHint') }}
        </span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.delivery-channel-card {
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  overflow: hidden;
}

.delivery-channel-card__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 20px;
}

.delivery-channel-card__title-group {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.delivery-channel-card__icon {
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

.delivery-channel-card__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.delivery-channel-card__title-row h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.delivery-channel-card__title-group p {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.delivery-channel-card__switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--el-text-color-regular);
  white-space: nowrap;
}

.delivery-channel-card__switch-item {
  margin-bottom: 0;
}

.delivery-channel-card__body {
  display: grid;
  gap: 16px;
  padding: 16px 20px 18px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.delivery-channel-card__body :deep(.el-form-item) {
  margin-bottom: 0;
}

.webhook-provider-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
}

.webhook-provider-option {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--el-border-color);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}

.webhook-provider-option:hover:not(:disabled) {
  border-color: var(--el-color-primary);
}

.webhook-provider-option.is-active {
  border-color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
}

.webhook-provider-option:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.webhook-provider-option__name {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.3;
}

.webhook-provider-option__badge {
  font-size: 11px;
  color: var(--el-text-color-secondary);
}

.delivery-channel-card__grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 200px;
  gap: 14px 18px;
}

.delivery-channel-card__full {
  grid-column: 1 / -1;
}

.delivery-channel-card__label-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.delivery-channel-card__field-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  width: 100%;
}

.delivery-channel-card__footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 12px;
  padding-top: 12px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.delivery-channel-card__hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.webhook-inline-toggle {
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

.webhook-inline-toggle__title {
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.webhook-inline-toggle__switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--el-text-color-regular);
  white-space: nowrap;
}

.webhook-kinds-group {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 16px;
}

@media (max-width: 780px) {
  .webhook-provider-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .delivery-channel-card__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
