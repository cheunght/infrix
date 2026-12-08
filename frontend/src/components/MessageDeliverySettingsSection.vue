<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Link, Promotion } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import NotificationDigestStatus from "./NotificationDigestStatus.vue";
import WebhookChannelCard from "./WebhookChannelCard.vue";
import EmailDigestChannelCard from "./EmailDigestChannelCard.vue";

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

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);
const enabledChannelsCount = computed(() =>
  Number(Boolean(systemSettings.value?.webhook_enabled)) +
  Number(Boolean(systemSettings.value?.email_digest_enabled)),
);
</script>

<template>
  <section class="settings-system__section message-delivery-page">
    <div class="message-delivery-overview">
      <div class="message-delivery-overview__header">
        <div class="message-delivery-overview__title-row">
          <el-icon class="message-delivery-overview__icon" aria-hidden="true"><Promotion /></el-icon>
          <h2>{{ t('settings.deliveryOverviewTitle') }}</h2>
          <el-tag size="small" :type="enabledChannelsCount > 0 ? 'success' : 'info'" effect="plain">
            {{ t('settings.deliveryEnabledChannelsCount', { count: enabledChannelsCount }) }}
          </el-tag>
        </div>
        <p>{{ t('settings.deliveryOverviewDesc') }}</p>
      </div>

      <el-form-item
        class="message-delivery-overview__url"
        :error="errors.application_url"
      >
        <template #label>
          <span class="message-delivery-overview__url-label">
            <el-icon aria-hidden="true"><Link /></el-icon>
            <span>{{ t('operations.applicationUrl') }}</span>
          </span>
        </template>
        <el-input
          v-model="form.application_url"
          placeholder="https://itam.example.com"
          :disabled="!canEdit"
        />
        <div class="settings-system__help">{{ t('settings.deliveryApplicationUrlHelp') }}</div>
      </el-form-item>

      <NotificationDigestStatus :context="context" :dirty="dirty || systemSettingsSaving" />
    </div>

    <div class="message-delivery-channels">
      <WebhookChannelCard :context="context" :dirty="dirty" />
      <EmailDigestChannelCard :context="context" />
    </div>
  </section>
</template>

<style scoped>
.message-delivery-page {
  display: grid;
  gap: 20px;
  max-width: 960px;
}

.message-delivery-overview {
  display: grid;
  gap: 14px;
  padding: 16px 20px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
}

.message-delivery-overview__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.message-delivery-overview__icon {
  color: var(--el-color-primary);
  font-size: 16px;
}

.message-delivery-overview__title-row h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.message-delivery-overview__header p {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.message-delivery-overview__url {
  margin-bottom: 0;
}

.message-delivery-overview__url-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.message-delivery-channels {
  display: grid;
  gap: 16px;
}
</style>
