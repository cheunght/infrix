<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Key, Lock, Timer, Warning } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import type { TwoFactorPolicy } from "../types";
import { systemSettingHelp, systemSettingLabel } from "./system-settings-ui";

const props = defineProps<{ context: SettingsContext }>();
const context = props.context;
const { t } = useI18n();
const form = context.systemSettingsForm;
const errors = context.systemSettingsFormErrors;
const systemSettingsSaving = context.systemSettingsSaving;

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);

function humanDuration(seconds: number | null | undefined): string {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  if (!total) return t("settings.durationSeconds", { count: 0 });
  if (total % 3600 === 0) return t("settings.durationHours", { count: total / 3600 });
  if (total % 60 === 0) return t("settings.durationMinutes", { count: total / 60 });
  if (total > 60) {
    const mins = Math.floor(total / 60);
    const secs = total % 60;
    return t("settings.durationMinutesSeconds", { minutes: mins, seconds: secs });
  }
  return t("settings.durationSeconds", { count: total });
}

const passwordPolicyTag = computed(() =>
  form.value.password_expiry_days > 0
    ? t("settings.securitySummaryPasswordExpiry", {
        min: form.value.password_min_length,
        days: form.value.password_expiry_days,
      })
    : t("settings.securitySummaryPasswordNoExpiry", {
        min: form.value.password_min_length,
      }),
);

const lockoutPolicyTag = computed(() =>
  t("settings.securitySummaryLockout", {
    window: humanDuration(form.value.login_window_seconds),
    attempts: form.value.login_max_attempts,
    lock: humanDuration(form.value.login_lock_seconds),
  }),
);
const twoFactorOptions: ReadonlyArray<{ value: TwoFactorPolicy; labelKey: string; descKey: string }> = [
  { value: "optional", labelKey: "settings.twoFactorPolicyOptional", descKey: "settings.twoFactorPolicyOptionalDesc" },
  { value: "admins", labelKey: "settings.twoFactorPolicyAdmins", descKey: "settings.twoFactorPolicyAdminsDesc" },
  { value: "all_local", labelKey: "settings.twoFactorPolicyAllLocal", descKey: "settings.twoFactorPolicyAllLocalDesc" },
];

const twoFactorSummaryTag = computed(() => {
  const matched = twoFactorOptions.find((item) => item.value === form.value.two_factor_policy);
  return `${t("settings.twoFactorSummaryPrefix")}${matched ? t(matched.labelKey) : form.value.two_factor_policy}`;
});

const sessionIdleSummaryTag = computed(() =>
  form.value.session_idle_timeout_minutes > 0
    ? t("settings.securitySummarySessionIdle", {
        duration: humanDuration(form.value.session_idle_timeout_minutes * 60),
      })
    : t("settings.securitySummarySessionNoIdle"),
);

function selectTwoFactorPolicy(policy: TwoFactorPolicy) {
  if (!canEdit.value) return;
  form.value.two_factor_policy = policy;
}
</script>

<template>
  <section class="settings-system__section security-settings-page">
    <div class="security-overview-banner">
      <div class="security-overview-banner__title-row">
        <el-icon class="security-overview-banner__icon" aria-hidden="true"><Lock /></el-icon>
        <h2>{{ t('settings.securityOverviewTitle') }}</h2>
      </div>
      <div class="security-overview-banner__tags">
        <el-tag size="small" type="primary" effect="plain">{{ passwordPolicyTag }}</el-tag>
        <el-tag v-if="form.password_require_complexity" size="small" type="success" effect="plain">{{ t('settings.passwordComplexityTag') }}</el-tag>
        <el-tag size="small" type="warning" effect="plain">{{ lockoutPolicyTag }}</el-tag>
        <el-tag size="small" :type="form.two_factor_policy === 'optional' ? 'info' : 'success'" effect="plain">{{ twoFactorSummaryTag }}</el-tag>
        <el-tag size="small" type="info" effect="plain">{{ sessionIdleSummaryTag }}</el-tag>
      </div>
      <p>{{ t('settings.securityOverviewDesc') }}</p>
    </div>

    <section class="security-card">
      <header class="security-card__header">
        <div class="security-card__icon">
          <el-icon aria-hidden="true"><Key /></el-icon>
        </div>
        <div>
          <h3>{{ t('settings.securityPasswordGroupTitle') }}</h3>
          <p>{{ t('settings.securityPasswordGroupDesc') }}</p>
        </div>
      </header>
      <div class="security-card__body">
        <div class="security-card__grid">
          <el-form-item :label="systemSettingLabel('password_min_length', t)" :error="errors.password_min_length">
            <div class="security-input-with-unit">
              <el-input-number
                v-model="form.password_min_length"
                :min="8"
                :max="128"
                :step="1"
                :disabled="!canEdit"
              />
              <span class="security-input-unit">{{ t('settings.charactersUnit') }}</span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('password_min_length', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('password_expiry_days', t)" :error="errors.password_expiry_days">
            <div class="security-input-with-unit">
              <el-input-number
                v-model="form.password_expiry_days"
                :min="0"
                :max="3650"
                :step="1"
                :disabled="!canEdit"
              />
              <span class="security-input-unit">
                {{ form.password_expiry_days > 0 ? t('settings.daysUnit') : t('settings.neverExpiresTag') }}
              </span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('password_expiry_days', t) }}</div>
          </el-form-item>

          <el-form-item class="security-card__full" :error="errors.password_require_complexity">
            <div class="security-inline-toggle">
              <div>
                <div class="security-inline-toggle__title">{{ systemSettingLabel('password_require_complexity', t) }}</div>
                <div class="settings-system__help">{{ systemSettingHelp('password_require_complexity', t) }}</div>
              </div>
              <div class="security-inline-toggle__switch">
                <el-switch
                  v-model="form.password_require_complexity"
                  :disabled="!canEdit"
                  :aria-label="systemSettingLabel('password_require_complexity', t)"
                />
                <span>{{ form.password_require_complexity ? t('status.enabled') : t('status.disabled') }}</span>
              </div>
            </div>
          </el-form-item>
        </div>
      </div>
    </section>

    <section class="security-card">
      <header class="security-card__header">
        <div class="security-card__icon">
          <el-icon aria-hidden="true"><Timer /></el-icon>
        </div>
        <div>
          <h3>{{ t('settings.securityTwoFactorSessionTitle') }}</h3>
          <p>{{ t('settings.securityTwoFactorSessionDesc') }}</p>
        </div>
      </header>
      <div class="security-card__body">
        <div class="security-stack">
          <el-form-item :label="systemSettingLabel('two_factor_policy', t)" :error="errors.two_factor_policy">
            <div class="security-policy-grid" role="radiogroup" :aria-label="systemSettingLabel('two_factor_policy', t)">
              <button
                v-for="item in twoFactorOptions"
                :key="item.value"
                type="button"
                class="security-policy-option"
                :class="{ 'is-active': form.two_factor_policy === item.value }"
                :aria-pressed="form.two_factor_policy === item.value"
                :disabled="!canEdit"
                @click="selectTwoFactorPolicy(item.value)"
              >
                <span class="security-policy-option__name">{{ t(item.labelKey) }}</span>
                <span class="security-policy-option__desc">{{ t(item.descKey) }}</span>
              </button>
            </div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('session_idle_timeout_minutes', t)" :error="errors.session_idle_timeout_minutes">
            <div class="security-input-with-unit">
              <el-input-number
                v-model="form.session_idle_timeout_minutes"
                :min="0"
                :max="1440"
                :step="5"
                :disabled="!canEdit"
              />
              <span class="security-input-unit">
                {{
                  form.session_idle_timeout_minutes > 0
                    ? `≈ ${humanDuration(form.session_idle_timeout_minutes * 60)}`
                    : t('settings.sessionIdleDisabledTag')
                }}
              </span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('session_idle_timeout_minutes', t) }}</div>
          </el-form-item>
        </div>
      </div>
    </section>

    <section class="security-card">
      <header class="security-card__header">
        <div class="security-card__icon">
          <el-icon aria-hidden="true"><Warning /></el-icon>
        </div>
        <div>
          <h3>{{ t('settings.securityLockoutGroupTitle') }}</h3>
          <p>{{ t('settings.securityLockoutGroupDesc') }}</p>
        </div>
      </header>
      <div class="security-card__body">
        <div class="security-card__grid security-card__grid--three">
          <el-form-item :label="systemSettingLabel('login_max_attempts', t)" :error="errors.login_max_attempts">
            <div class="security-input-with-unit">
              <el-input-number
                v-model="form.login_max_attempts"
                :min="1"
                :max="100"
                :step="1"
                :disabled="!canEdit"
              />
              <span class="security-input-unit">{{ t('settings.attemptsUnit') }}</span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('login_max_attempts', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('login_window_seconds', t)" :error="errors.login_window_seconds">
            <div class="security-input-with-unit">
              <el-input-number
                v-model="form.login_window_seconds"
                :min="1"
                :max="86400"
                :step="60"
                :disabled="!canEdit"
              />
              <span class="security-input-unit">≈ {{ humanDuration(form.login_window_seconds) }}</span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('login_window_seconds', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('login_lock_seconds', t)" :error="errors.login_lock_seconds">
            <div class="security-input-with-unit">
              <el-input-number
                v-model="form.login_lock_seconds"
                :min="1"
                :max="86400"
                :step="60"
                :disabled="!canEdit"
              />
              <span class="security-input-unit">≈ {{ humanDuration(form.login_lock_seconds) }}</span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('login_lock_seconds', t) }}</div>
          </el-form-item>
        </div>
      </div>
    </section>
  </section>
</template>

<style scoped>
.security-settings-page {
  display: grid;
  gap: 18px;
  max-width: 960px;
}

.security-overview-banner {
  display: grid;
  gap: 8px;
  padding: 14px 18px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
}

.security-overview-banner__title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.security-overview-banner__icon {
  color: var(--el-color-primary);
  font-size: 16px;
}

.security-overview-banner__title-row h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.security-overview-banner__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.security-overview-banner p {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.security-card {
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  overflow: hidden;
}

.security-card__header {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px 20px;
}

.security-card__icon {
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

.security-card__header h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.security-card__header p {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.security-card__body {
  padding: 16px 20px 18px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.security-card__body :deep(.el-form-item) {
  margin-bottom: 0;
}

.security-card__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 20px;
}

.security-card__grid--three {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.security-card__full {
  grid-column: 1 / -1;
}

.security-stack {
  display: grid;
  gap: 16px;
}

.security-inline-toggle {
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

.security-inline-toggle__title {
  font-size: 13px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.security-inline-toggle__switch {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 13px;
  color: var(--el-text-color-regular);
  white-space: nowrap;
}

.security-policy-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
}

.security-policy-option {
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

.security-policy-option:hover:not(:disabled) {
  border-color: var(--el-color-primary);
}

.security-policy-option.is-active {
  border-color: var(--el-color-primary);
  background: var(--el-color-primary-light-9);
}

.security-policy-option:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.security-policy-option__name {
  font-size: 13px;
  font-weight: 600;
}

.security-policy-option__desc {
  font-size: 11px;
  line-height: 1.4;
  color: var(--el-text-color-secondary);
}

.security-input-with-unit {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}

.security-input-with-unit :deep(.el-input-number) {
  width: 136px;
  flex-shrink: 0;
}

.security-input-unit {
  font-size: 12px;
  color: var(--el-text-color-secondary);
  white-space: nowrap;
}

@media (max-width: 820px) {
  .security-card__grid,
  .security-card__grid--three,
  .security-policy-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
