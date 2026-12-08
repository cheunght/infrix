<script setup lang="ts">
import { computed, type Component } from "vue";
import { useI18n } from "vue-i18n";
import {
  ArrowRight,
  Bell,
  Box,
  DocumentChecked,
  Key,
  Timer,
  Warning,
} from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import { systemSettingHelp, systemSettingLabel } from "./system-settings-ui";

const props = defineProps<{ context: SettingsContext }>();
const context = props.context;
const { t } = useI18n();
const form = context.systemSettingsForm;
const errors = context.systemSettingsFormErrors;
const systemSettings = context.systemSettings;
const systemSettingsSaving = context.systemSettingsSaving;

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);

type ExpiryRuleItem = {
  toggleKey: "notify_maintenance" | "notify_license_expiry";
  daysKey: "maintenance_expiry_days" | "license_expiry_days";
  icon: Component;
};

type StatusRuleItem = {
  toggleKey: "notify_open_faults" | "notify_overdue_inventory" | "notify_low_spare_stock";
  icon: Component;
};

const expiryRules: readonly ExpiryRuleItem[] = [
  { toggleKey: "notify_maintenance", daysKey: "maintenance_expiry_days", icon: Timer },
  { toggleKey: "notify_license_expiry", daysKey: "license_expiry_days", icon: Key },
];

const statusRules: readonly StatusRuleItem[] = [
  { toggleKey: "notify_open_faults", icon: Warning },
  { toggleKey: "notify_overdue_inventory", icon: DocumentChecked },
  { toggleKey: "notify_low_spare_stock", icon: Box },
];

const enabledRuleCount = computed(() =>
  Number(form.value.notify_maintenance) +
  Number(form.value.notify_license_expiry) +
  Number(form.value.notify_open_faults) +
  Number(form.value.notify_overdue_inventory) +
  Number(form.value.notify_low_spare_stock),
);

const activeExternalChannels = computed(() => {
  const list: string[] = [];
  if (systemSettings.value?.webhook_enabled) list.push(t("settings.deliveryChannelWebhook"));
  if (systemSettings.value?.email_digest_enabled) list.push(t("settings.deliveryChannelEmail"));
  return list;
});
</script>

<template>
  <section class="settings-system__section alert-rules-page">
    <div class="alert-rules-banner">
      <div class="alert-rules-banner__copy">
        <div class="alert-rules-banner__title-row">
          <el-icon class="alert-rules-banner__icon" aria-hidden="true"><Bell /></el-icon>
          <h2>{{ t('settings.inAppNotificationsSection') }}</h2>
          <el-tag size="small" :type="enabledRuleCount > 0 ? 'primary' : 'info'" effect="plain">
            {{ t('settings.alertRulesEnabledCount', { enabled: enabledRuleCount, total: 5 }) }}
          </el-tag>
        </div>
        <p>{{ t('settings.alertRulesOverviewHelp') }}</p>
      </div>
      <div class="alert-rules-banner__action">
        <span class="alert-rules-banner__channels">
          {{
            activeExternalChannels.length
              ? t('settings.alertRulesActiveChannels', { channels: activeExternalChannels.join(' · ') })
              : t('settings.alertRulesNoExternalChannels')
          }}
        </span>
        <el-button link type="primary" @click="context.changeSystemSettingsTab('delivery')">
          <span>{{ t('settings.goToMessageDelivery') }}</span>
          <el-icon class="el-icon--right" aria-hidden="true"><ArrowRight /></el-icon>
        </el-button>
      </div>
    </div>

    <div class="alert-rules-group">
      <header class="alert-rules-group__header">
        <h3>{{ t('settings.alertGroupExpiryTitle') }}</h3>
        <span>{{ t('settings.alertGroupExpiryDesc') }}</span>
      </header>
      <div class="alert-rules-card">
        <div
          v-for="item in expiryRules"
          :key="item.toggleKey"
          class="alert-rule-row alert-rule-row--with-threshold"
          :class="{ 'is-disabled': !form[item.toggleKey] }"
        >
          <div class="alert-rule-row__main">
            <div class="alert-rule-row__icon">
              <el-icon aria-hidden="true"><component :is="item.icon" /></el-icon>
            </div>
            <div class="alert-rule-row__copy">
              <div class="alert-rule-row__title">{{ systemSettingLabel(item.toggleKey, t) }}</div>
              <div class="alert-rule-row__desc">{{ systemSettingHelp(item.toggleKey, t) }}</div>
            </div>
          </div>

          <div class="alert-rule-row__threshold">
            <span class="alert-rule-row__threshold-label">{{ systemSettingLabel(item.daysKey, t) }}</span>
            <div class="alert-rule-row__threshold-control">
              <el-form-item class="alert-rule-row__form-item" :error="errors[item.daysKey]">
                <el-input-number
                  v-model="form[item.daysKey]"
                  size="small"
                  :min="0"
                  :max="3650"
                  :step="1"
                  controls-position="right"
                  :disabled="!canEdit || !form[item.toggleKey]"
                />
              </el-form-item>
              <span class="alert-rule-row__unit">{{ t('settings.daysUnit') }}</span>
            </div>
          </div>

          <div class="alert-rule-row__switch">
            <el-form-item class="alert-rule-row__form-item" :error="errors[item.toggleKey]">
              <el-switch
                v-model="form[item.toggleKey]"
                :disabled="!canEdit"
                :aria-label="systemSettingLabel(item.toggleKey, t)"
              />
            </el-form-item>
            <span class="alert-rule-row__status">{{ form[item.toggleKey] ? t('status.enabled') : t('status.disabled') }}</span>
          </div>
        </div>
      </div>
    </div>

    <div class="alert-rules-group">
      <header class="alert-rules-group__header">
        <h3>{{ t('settings.alertGroupAnomalyTitle') }}</h3>
        <span>{{ t('settings.alertGroupAnomalyDesc') }}</span>
      </header>
      <div class="alert-rules-card">
        <div
          v-for="item in statusRules"
          :key="item.toggleKey"
          class="alert-rule-row"
          :class="{ 'is-disabled': !form[item.toggleKey] }"
        >
          <div class="alert-rule-row__main">
            <div class="alert-rule-row__icon">
              <el-icon aria-hidden="true"><component :is="item.icon" /></el-icon>
            </div>
            <div class="alert-rule-row__copy">
              <div class="alert-rule-row__title">{{ systemSettingLabel(item.toggleKey, t) }}</div>
              <div class="alert-rule-row__desc">{{ systemSettingHelp(item.toggleKey, t) }}</div>
            </div>
          </div>

          <div class="alert-rule-row__switch">
            <el-form-item class="alert-rule-row__form-item" :error="errors[item.toggleKey]">
              <el-switch
                v-model="form[item.toggleKey]"
                :disabled="!canEdit"
                :aria-label="systemSettingLabel(item.toggleKey, t)"
              />
            </el-form-item>
            <span class="alert-rule-row__status">{{ form[item.toggleKey] ? t('status.enabled') : t('status.disabled') }}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.alert-rules-page {
  display: grid;
  gap: 22px;
  max-width: 960px;
}

.alert-rules-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 20px;
  padding: 14px 18px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
}

.alert-rules-banner__copy {
  min-width: 0;
  flex: 1 1 360px;
}

.alert-rules-banner__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.alert-rules-banner__icon {
  color: var(--el-color-primary);
  font-size: 16px;
}

.alert-rules-banner__title-row h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.alert-rules-banner__copy p {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.alert-rules-banner__action {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  flex-shrink: 0;
}

.alert-rules-banner__channels {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.alert-rules-group {
  display: grid;
  gap: 10px;
}

.alert-rules-group__header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
}

.alert-rules-group__header h3 {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.alert-rules-group__header span {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.alert-rules-card {
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  overflow: hidden;
}

.alert-rule-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 16px 20px;
  padding: 15px 18px;
  transition: background-color 0.15s ease;
}

.alert-rule-row--with-threshold {
  grid-template-columns: minmax(0, 1fr) auto auto;
}

.alert-rule-row + .alert-rule-row {
  border-top: 1px solid var(--el-border-color-lighter);
}

.alert-rule-row.is-disabled .alert-rule-row__main {
  opacity: 0.72;
}

.alert-rule-row__main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.alert-rule-row__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 32px;
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: var(--el-fill-color-light);
  color: var(--el-color-primary);
  font-size: 16px;
}

.alert-rule-row__copy {
  min-width: 0;
}

.alert-rule-row__title {
  font-size: 14px;
  font-weight: 600;
  line-height: 20px;
  color: var(--el-text-color-primary);
}

.alert-rule-row__desc {
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.alert-rule-row__threshold {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.alert-rule-row__threshold-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  white-space: nowrap;
}

.alert-rule-row__threshold-control {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.alert-rule-row__threshold-control :deep(.el-input-number) {
  width: 96px;
}

.alert-rule-row__unit {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.alert-rule-row__switch {
  display: inline-flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  min-width: 88px;
  white-space: nowrap;
}

.alert-rule-row__form-item {
  margin-bottom: 0;
}

.alert-rule-row__status {
  font-size: 12px;
  color: var(--el-text-color-regular);
}

@media (max-width: 780px) {
  .alert-rules-banner__action {
    align-items: flex-start;
  }

  .alert-rule-row,
  .alert-rule-row--with-threshold {
    grid-template-columns: minmax(0, 1fr);
    gap: 10px;
  }

  .alert-rule-row__switch {
    justify-content: flex-start;
  }
}
</style>
