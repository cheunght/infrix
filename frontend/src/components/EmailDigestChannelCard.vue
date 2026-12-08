<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Message } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import type { PersonOption as PersonOptionType } from "../types";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";

const props = defineProps<{
  context: SettingsContext;
}>();

const context = props.context;
const { t } = useI18n();
const form = context.systemSettingsForm;
const errors = context.systemSettingsFormErrors;
const systemSettings = context.systemSettings;
const systemSettingsSaving = context.systemSettingsSaving;

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);

const showDetails = computed(() =>
  form.value.email_digest_enabled ||
  Boolean(errors.value.email_digest_people) ||
  Boolean(errors.value.email_digest_recipients),
);

const smtpUnavailable = computed(() => !systemSettings.value?.smtp_enabled);

function mapDigestPerson(item: Record<string, unknown>): SearchableSelectOption {
  const person = item as unknown as PersonOptionType;
  const email = person.notification_email || person.email || person.account_email || "";
  return {
    value: person.id,
    label: person.display_name || person.name,
    secondary: [person.employee_no, person.department_name, email].filter(Boolean).join(" · "),
    disabled: person.is_active === false || !email,
    data: person,
  };
}
</script>

<template>
  <section class="delivery-channel-card">
    <header class="delivery-channel-card__header">
      <div class="delivery-channel-card__title-group">
        <div class="delivery-channel-card__icon">
          <el-icon aria-hidden="true"><Message /></el-icon>
        </div>
        <div>
          <div class="delivery-channel-card__title-row">
            <h3>{{ t('settings.emailDigestSection') }}</h3>
            <el-tag
              v-if="smtpUnavailable && form.email_digest_enabled"
              size="small"
              type="warning"
              effect="plain"
            >{{ t('settings.smtpNotEnabledTag') }}</el-tag>
          </div>
          <p>{{ t('settings.emailDigestChannelHelp') }}</p>
        </div>
      </div>

      <div class="delivery-channel-card__switch">
        <el-form-item class="delivery-channel-card__switch-item" :error="errors.email_digest_enabled">
          <el-switch
            v-model="form.email_digest_enabled"
            :disabled="!canEdit"
            :aria-label="t('operations.emailEnabled')"
          />
        </el-form-item>
        <span>{{ form.email_digest_enabled ? t('status.enabled') : t('status.disabled') }}</span>
      </div>
    </header>

    <div v-if="showDetails" class="delivery-channel-card__body">
      <el-alert
        v-if="smtpUnavailable"
        type="warning"
        show-icon
        :closable="false"
        :title="t('settings.emailDigestNeedsSmtpTitle')"
      >
        <template #default>
          <div class="email-digest-smtp-notice">
            <span>{{ t('settings.emailDigestNeedsSmtpDesc') }}</span>
            <el-button link type="primary" size="small" @click="context.changeSystemSettingsTab('smtp')">
              {{ t('settings.goToSmtpSettings') }}
            </el-button>
          </div>
        </template>
      </el-alert>

      <div class="settings-system__digest-grid">
        <el-form-item :label="t('operations.recipients')" :error="errors.email_digest_people">
          <SearchableSelect
            v-model="form.email_digest_people"
            multiple
            collapse-tags
            :max-collapse-tags="3"
            :request="context.request"
            endpoint="/people/"
            :map-option="mapDigestPerson"
            :base-query="{ is_active: 'all', email_configured: true }"
            :disabled="!canEdit"
            :placeholder="t('operations.peoplePlaceholder')"
            :aria-label="t('operations.recipients')"
          />
          <div class="settings-system__help">{{ t('operations.emailHelp') }}</div>
        </el-form-item>

        <el-form-item :label="t('operations.additionalRecipients')" :error="errors.email_digest_recipients">
          <el-select
            v-model="form.email_digest_recipients"
            multiple
            filterable
            allow-create
            default-first-option
            :reserve-keyword="false"
            :disabled="!canEdit"
          />
          <div class="settings-system__help">{{ t('operations.additionalEmailHelp') }}</div>
        </el-form-item>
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
  gap: 14px;
  padding: 16px 20px 18px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.email-digest-smtp-notice {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
}
</style>
