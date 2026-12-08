<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { OfficeBuilding, Operation, Setting } from "@element-plus/icons-vue";
import type { SettingsContext } from "../page-context";
import {
  systemSettingDefinition,
  systemSettingHelp,
  systemSettingLabel,
  systemSettingOptionLabel,
} from "./system-settings-ui";
import AssetNumberingCard from "./AssetNumberingCard.vue";

const props = defineProps<{ context: SettingsContext }>();
const context = props.context;
const { t } = useI18n();
const form = context.systemSettingsForm;
const errors = context.systemSettingsFormErrors;
const systemSettings = context.systemSettings;
const systemSettingsSaving = context.systemSettingsSaving;

const canEdit = computed(() => context.can("settings.manage") && !systemSettingsSaving.value);
const runtimeTimezone = computed(() => systemSettings.value?.timezone || "UTC");
const commonRackUPresets = [42, 45, 47] as const;

function applyRackUPreset(value: number) {
  if (!canEdit.value) return;
  form.value.default_rack_total_u = value;
}
</script>

<template>
  <section class="settings-system__section general-settings-page">
    <div class="general-overview-banner">
      <div class="general-overview-banner__copy">
        <div class="general-overview-banner__title-row">
          <el-icon class="general-overview-banner__icon" aria-hidden="true"><Setting /></el-icon>
          <h2>{{ t('settings.generalOverviewTitle') }}</h2>
          <el-tag size="small" type="info" effect="plain">
            {{ t('settings.runtimeTimezoneTag', { timezone: runtimeTimezone }) }}
          </el-tag>
        </div>
        <p>{{ t('settings.generalOverviewDesc') }}</p>
      </div>
    </div>

    <section class="general-card">
      <header class="general-card__header">
        <div class="general-card__title-group">
          <div class="general-card__icon">
            <el-icon aria-hidden="true"><Operation /></el-icon>
          </div>
          <div>
            <h3>{{ t('settings.generalPreferencesTitle') }}</h3>
            <p>{{ t('settings.generalPreferencesDesc') }}</p>
          </div>
        </div>
      </header>

      <div class="general-card__body">
        <div class="general-card__grid">
          <el-form-item :label="systemSettingLabel('default_locale', t)" :error="errors.default_locale">
            <el-select v-model="form.default_locale" :disabled="!canEdit" style="width: 100%">
              <el-option
                v-for="option in (systemSettingDefinition('default_locale')?.options || [])"
                :key="String(option.value)"
                :label="systemSettingOptionLabel('default_locale', option, t)"
                :value="option.value"
              />
            </el-select>
            <div class="settings-system__help">{{ systemSettingHelp('default_locale', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('date_format', t)" :error="errors.date_format">
            <el-select v-model="form.date_format" :disabled="!canEdit" style="width: 100%">
              <el-option
                v-for="option in (systemSettingDefinition('date_format')?.options || [])"
                :key="String(option.value)"
                :label="systemSettingOptionLabel('date_format', option, t)"
                :value="option.value"
              />
            </el-select>
            <div class="settings-system__help">{{ systemSettingHelp('date_format', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('currency', t)" :error="errors.currency">
            <el-select v-model="form.currency" :disabled="!canEdit" style="width: 100%">
              <el-option
                v-for="option in (systemSettingDefinition('currency')?.options || [])"
                :key="String(option.value)"
                :label="systemSettingOptionLabel('currency', option, t)"
                :value="option.value"
              />
            </el-select>
            <div class="settings-system__help">{{ systemSettingHelp('currency', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('default_page_size', t)" :error="errors.default_page_size">
            <el-select v-model="form.default_page_size" :disabled="!canEdit" style="width: 100%">
              <el-option
                v-for="option in (systemSettingDefinition('default_page_size')?.options || [])"
                :key="String(option.value)"
                :label="systemSettingOptionLabel('default_page_size', option, t)"
                :value="option.value"
              />
            </el-select>
            <div class="settings-system__help">{{ systemSettingHelp('default_page_size', t) }}</div>
          </el-form-item>

          <el-form-item class="general-card__full" :label="systemSettingLabel('default_asset_status', t)" :error="errors.default_asset_status">
            <el-select v-model="form.default_asset_status" :disabled="!canEdit" style="width: min(100%, 360px)">
              <el-option
                v-for="option in (systemSettingDefinition('default_asset_status')?.options || [])"
                :key="String(option.value)"
                :label="systemSettingOptionLabel('default_asset_status', option, t)"
                :value="option.value"
              />
            </el-select>
            <div class="settings-system__help">{{ systemSettingHelp('default_asset_status', t) }}</div>
            <el-alert
              v-if="form.default_asset_status === 'retired'"
              class="settings-system__legacy-warning"
              :title="t('settings.legacyRetiredDefaultWarning')"
              type="warning"
              :closable="false"
              show-icon
            />
          </el-form-item>
        </div>
      </div>
    </section>

    <section class="general-card">
      <header class="general-card__header">
        <div class="general-card__title-group">
          <div class="general-card__icon">
            <el-icon aria-hidden="true"><OfficeBuilding /></el-icon>
          </div>
          <div>
            <h3>{{ t('settings.generalBusinessDefaultsTitle') }}</h3>
            <p>{{ t('settings.generalBusinessDefaultsDesc') }}</p>
          </div>
        </div>
      </header>

      <div class="general-card__body">
        <div class="general-card__grid general-card__grid--three">
          <el-form-item :label="systemSettingLabel('default_rack_total_u', t)" :error="errors.default_rack_total_u">
            <div class="general-unit-row">
              <el-input-number
                v-model="form.default_rack_total_u"
                :min="1"
                :max="60"
                :step="1"
                :disabled="!canEdit"
              />
              <span class="general-unit-label">U</span>
            </div>
            <div class="general-preset-chips">
              <button
                v-for="preset in commonRackUPresets"
                :key="preset"
                type="button"
                class="general-preset-chip"
                :class="{ 'is-active': form.default_rack_total_u === preset }"
                :disabled="!canEdit"
                @click="applyRackUPreset(preset)"
              >{{ preset }}U</button>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('default_rack_total_u', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('default_depreciation_years', t)" :error="errors.default_depreciation_years">
            <div class="general-unit-row">
              <el-input-number
                v-model="form.default_depreciation_years"
                :min="1"
                :max="50"
                :step="1"
                :disabled="!canEdit"
              />
              <span class="general-unit-label">{{ t('settings.yearsUnit') }}</span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('default_depreciation_years', t) }}</div>
          </el-form-item>

          <el-form-item :label="systemSettingLabel('default_residual_rate', t)" :error="errors.default_residual_rate">
            <div class="general-unit-row">
              <el-input-number
                v-model="form.default_residual_rate"
                :min="0"
                :max="50"
                :step="1"
                :disabled="!canEdit"
              />
              <span class="general-unit-label">%</span>
            </div>
            <div class="settings-system__help">{{ systemSettingHelp('default_residual_rate', t) }}</div>
          </el-form-item>
        </div>
      </div>
    </section>

    <AssetNumberingCard :context="context" />
  </section>
</template>

<style scoped>
.general-settings-page {
  display: grid;
  gap: 18px;
  max-width: 960px;
}

.general-overview-banner {
  padding: 14px 18px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--el-border-radius-base);
  background: var(--el-fill-color-lighter);
}

.general-overview-banner__title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.general-overview-banner__icon {
  color: var(--el-color-primary);
  font-size: 16px;
}

.general-overview-banner__title-row h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.general-overview-banner__copy p {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.general-card {
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  background: var(--el-bg-color);
  overflow: hidden;
}

.general-card__header {
  padding: 16px 20px;
}

.general-card__title-group {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.general-card__icon {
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

.general-card__title-group h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.general-card__title-group p {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.5;
  color: var(--el-text-color-secondary);
}

.general-card__body {
  padding: 16px 20px 18px;
  border-top: 1px solid var(--el-border-color-lighter);
}

.general-card__body :deep(.el-form-item) {
  margin-bottom: 0;
}

.general-card__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 20px;
}

.general-card__grid--three {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.general-unit-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.general-unit-row :deep(.el-input-number) {
  width: 124px;
}

.general-unit-label {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}

.general-preset-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}

.general-preset-chip {
  padding: 2px 8px;
  border: 1px solid var(--el-border-color);
  border-radius: 4px;
  background: var(--el-fill-color-light);
  color: var(--el-text-color-regular);
  font-size: 12px;
  line-height: 1.4;
  cursor: pointer;
}

.general-preset-chip.is-active,
.general-preset-chip:hover:not(:disabled) {
  border-color: var(--el-color-primary);
  color: var(--el-color-primary);
}

.general-preset-chip:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.general-card__full {
  grid-column: 1 / -1;
}

@media (max-width: 760px) {
  .general-card__grid,
  .general-card__grid--three {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
