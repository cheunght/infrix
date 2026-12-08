<script setup lang="ts">
import { computed, ref, useId } from "vue";
import { useI18n } from "vue-i18n";
import { InfoFilled } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import type { SystemSettingsForm } from "../types";
import type { SystemSettingsTab } from "../router";
import { SYSTEM_SETTING_DEFINITIONS } from "../system-settings-config";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageTabs, { pageTabPanelAttrs, type PageTabItem } from "./page/PageTabs.vue";
import PageToolbar from "./page/PageToolbar.vue";
import BrandingSettings from "./BrandingSettings.vue";
import GeneralSettingsSection from "./GeneralSettingsSection.vue";
import SecuritySettingsSection from "./SecuritySettingsSection.vue";
import SmtpSettingsSection from "./SmtpSettingsSection.vue";
import NotificationsSettingsSection from "./NotificationsSettingsSection.vue";
import MessageDeliverySettingsSection from "./MessageDeliverySettingsSection.vue";

const props = defineProps<{ context: SettingsContext }>();
const context = props.context;
const { t } = useI18n();

type BrandingSettingsHandle = {
  busy: boolean;
  ready: boolean;
  dirty: boolean;
  save: (reset?: boolean) => Promise<void>;
};

const brandingSettingsRef = ref<BrandingSettingsHandle | null>(null);
const brandingBusy = computed(() => brandingSettingsRef.value?.busy ?? true);
const brandingReady = computed(() => brandingSettingsRef.value?.ready ?? false);
const brandingDirty = computed(() => brandingSettingsRef.value?.dirty ?? false);
const systemSettings = context.systemSettings;
const systemSettingsForm = context.systemSettingsForm;
const systemSettingsErrors = context.systemSettingsFormErrors;
const systemSettingsTab = context.systemSettingsTab;
// Context is a plain object of refs; template expressions only unwrap top-level refs.
const systemSettingsLoading = context.systemSettingsLoading;
const systemSettingsSaving = context.systemSettingsSaving;
const systemSettingsError = context.systemSettingsError;
const smtpTestRecipientError = computed(() => {
  const value = context.systemSmtpTestRecipient.value.trim();
  return value && !/^\S+@\S+\.\S+$/.test(value);
});
const systemSettingsCategories = computed<Array<{ value: SystemSettingsTab; label: string }>>(() => [
  { value: "general", label: t("settings.generalSection") },
  { value: "security", label: t("settings.securitySection") },
  { value: "smtp", label: t("settings.smtpSection") },
  { value: "notifications", label: t("settings.notificationsSection") },
  { value: "delivery", label: t("settings.deliverySection") },
  { value: "branding", label: t("branding.title") },
]);

const IN_APP_ALERT_KEYS: readonly (keyof SystemSettingsForm)[] = [
  "notify_maintenance",
  "maintenance_expiry_days",
  "notify_license_expiry",
  "license_expiry_days",
  "notify_open_faults",
  "notify_overdue_inventory",
  "notify_low_spare_stock",
];

const DELIVERY_KEYS: readonly (keyof SystemSettingsForm)[] = [
  "email_digest_enabled",
  "email_digest_people",
  "email_digest_recipients",
  "application_url",
  "webhook_enabled",
  "webhook_provider",
  "webhook_timeout",
  "webhook_realtime_fault",
  "webhook_alert_kinds",
  "webhook_url",
  "webhook_secret",
  "webhook_clear_url",
  "webhook_clear_secret",
];

const fieldsByCategory: Record<Exclude<SystemSettingsTab, "branding">, readonly (keyof SystemSettingsForm)[]> = {
  general: SYSTEM_SETTING_DEFINITIONS.filter((item) => item.section === "general").map((item) => item.key as keyof SystemSettingsForm),
  security: SYSTEM_SETTING_DEFINITIONS.filter((item) => item.section === "security").map((item) => item.key as keyof SystemSettingsForm),
  smtp: [
    ...SYSTEM_SETTING_DEFINITIONS.filter((item) => item.section === "smtp").map((item) => item.key as keyof SystemSettingsForm),
    "smtp_password",
  ],
  notifications: IN_APP_ALERT_KEYS,
  delivery: DELIVERY_KEYS,
};

const systemSettingsCategoryDirty = computed<Record<SystemSettingsTab, boolean>>(() => {
  const result: Record<SystemSettingsTab, boolean> = {
    general: false,
    security: false,
    smtp: false,
    notifications: false,
    delivery: false,
    branding: brandingDirty.value,
  };
  if (!systemSettings.value) return result;
  const baseline = systemSettings.value as unknown as Record<string, unknown>;
  for (const category of ["general", "security", "smtp", "notifications", "delivery"] as const) {
    result[category] = fieldsByCategory[category].some((key) => {
      if (key === "smtp_password") return Boolean(systemSettingsForm.value.smtp_password);
      if (key === "webhook_url") return Boolean(systemSettingsForm.value.webhook_url.trim());
      if (key === "webhook_secret") return Boolean(systemSettingsForm.value.webhook_secret);
      if (key === "webhook_clear_url") return Boolean(systemSettingsForm.value.webhook_clear_url);
      if (key === "webhook_clear_secret") return Boolean(systemSettingsForm.value.webhook_clear_secret);
      return JSON.stringify(systemSettingsForm.value[key]) !== JSON.stringify(baseline[key]);
    });
  }
  return result;
});

const systemSettingsCategoryErrors = computed<Record<SystemSettingsTab, boolean>>(() => {
  const result: Record<SystemSettingsTab, boolean> = {
    general: false,
    security: false,
    smtp: false,
    notifications: false,
    delivery: false,
    branding: false,
  };
  for (const category of ["general", "security", "smtp", "notifications", "delivery"] as const) {
    result[category] = fieldsByCategory[category].some((key) => Boolean(systemSettingsErrors.value[key]));
  }
  result.smtp = result.smtp || Boolean(smtpTestRecipientError.value);
  return result;
});

const currentSystemSettingsKeys = computed<readonly (keyof SystemSettingsForm)[]>(() =>
  systemSettingsTab.value === "branding" ? [] : fieldsByCategory[systemSettingsTab.value],
);
const currentSystemSettingsDirty = computed(() => systemSettingsCategoryDirty.value[systemSettingsTab.value]);
const systemSettingsTabItems = computed<PageTabItem[]>(() => systemSettingsCategories.value.map((category) => ({
  ...category,
  status: systemSettingsCategoryErrors.value[category.value]
    ? "error"
    : systemSettingsCategoryDirty.value[category.value]
      ? "warning"
      : undefined,
  statusLabel: systemSettingsCategoryErrors.value[category.value]
    ? t("settings.categoryHasErrors")
    : systemSettingsCategoryDirty.value[category.value]
      ? t("settings.categoryHasUnsavedChanges")
      : undefined,
})));

function resetCurrentSystemSettingsForm() {
  context.resetSystemSettingsForm(currentSystemSettingsKeys.value);
}

function saveCurrentSystemSettings() {
  return context.saveSystemSettings(currentSystemSettingsKeys.value);
}

const panelId = useId();
function saveBranding(reset = false) {
  void brandingSettingsRef.value?.save(reset);
}
</script>

<template>
  <PageContainer :tab-panel="pageTabPanelAttrs(panelId, systemSettingsTab)">
    <template #subnav>
      <PageTabs v-model="systemSettingsTab" :items="systemSettingsTabItems" :panel-id="panelId" @update:model-value="context.changeSystemSettingsTab" />
    </template>
    <PageContent surface>
      <PageToolbar v-if="systemSettings" class="settings-form-toolbar">
        <template #primary>
          <div v-if="systemSettingsTab !== 'branding'" class="settings-system__actions">
            <el-button :disabled="!currentSystemSettingsDirty || systemSettingsSaving" @click="resetCurrentSystemSettingsForm">{{ t('settings.restoreUnsaved') }}</el-button>
            <el-button v-if="context.can('settings.manage')" type="primary" :loading="systemSettingsSaving" :disabled="!currentSystemSettingsDirty || systemSettingsSaving" @click="saveCurrentSystemSettings">{{ t('settings.saveSettings') }}</el-button>
          </div>
          <div v-else class="settings-system__actions">
            <el-button :disabled="brandingBusy || !brandingReady || !context.can('settings.manage')" @click="saveBranding(true)">{{ t('branding.restore') }}</el-button>
            <el-button type="primary" :loading="brandingBusy && brandingReady" :disabled="brandingBusy || !brandingReady || !brandingDirty || !context.can('settings.manage')" @click="saveBranding()">{{ t('branding.save') }}</el-button>
          </div>
        </template>
      </PageToolbar>
      <div
        v-if="systemSettings && currentSystemSettingsDirty && context.can('settings.manage')"
        class="settings-ldap-panel__action-notice settings-system__dirty-notice"
        role="status"
      >
        <el-icon aria-hidden="true"><InfoFilled /></el-icon>
        <span>{{ t('settings.unsavedChangesNotice') }}</span>
      </div>
      <div v-loading="systemSettingsLoading" class="settings-system">
        <el-alert v-if="systemSettingsError" :title="t('common.dataLoadFailed')" type="error" show-icon :closable="false">
          <template #default>
            <span>{{ systemSettingsError }}</span>
            <el-button link type="danger" :loading="systemSettingsLoading" @click="context.retrySystemSettings">{{ t('common.retry') }}</el-button>
          </template>
        </el-alert>
        <template v-else-if="systemSettings">
          <el-alert v-if="!context.can('settings.manage')" class="settings-system__readonly-alert" :title="t('settings.readOnlyAccount')" :description="t('settings.readOnlySettings')" type="info" show-icon :closable="false" />
          <el-form label-position="top" @submit.prevent="saveCurrentSystemSettings">
            <GeneralSettingsSection v-if="systemSettingsTab === 'general'" :context="context" />
            <SecuritySettingsSection v-else-if="systemSettingsTab === 'security'" :context="context" />
            <SmtpSettingsSection v-else-if="systemSettingsTab === 'smtp'" :context="context" :dirty="currentSystemSettingsDirty" />
            <NotificationsSettingsSection v-else-if="systemSettingsTab === 'notifications'" :context="context" />
            <MessageDeliverySettingsSection v-else-if="systemSettingsTab === 'delivery'" :context="context" :dirty="currentSystemSettingsDirty" />
            <BrandingSettings v-else ref="brandingSettingsRef" :context="context" />
          </el-form>
        </template>
      </div>
    </PageContent>
  </PageContainer>
</template>

<style scoped>
.settings-system__dirty-notice {
  margin-bottom: 16px;
}
</style>
