<script setup lang="ts">
import { useI18n } from "vue-i18n";
import StatusTag from "./StatusTag.vue";
import type { SystemMaintenanceDependencies } from "../page-context";
import type { SystemOperations } from "../composables/useSystemMaintenance";

const props = defineProps<{
  context: SystemMaintenanceDependencies;
  status: SystemOperations | null;
  loading: boolean;
  error: string;
}>();
const emit = defineEmits<{
  (event: "retry"): void;
}>();
const { t } = useI18n();
const context = props.context;

function state(value: string | undefined) {
  return t(`operations.${value || "unavailable"}`);
}

function statusTone(value: string | undefined): "success" | "info" | "warning" | "danger" {
  if (value === "healthy") return "success";
  if (value === "disabled" || value === "unconfigured") return "info";
  if (value === "attention" || value === "pending") return "warning";
  return "danger";
}
</script>

<template>
  <section v-loading="loading" class="settings-operations">
    <el-alert v-if="error" :title="t('common.dataLoadFailed')" type="error" show-icon :closable="false">
      <template #default>
        <span>{{ error }}</span>
        <el-button link type="danger" :loading="loading" @click="emit('retry')">{{ t("common.retry") }}</el-button>
      </template>
    </el-alert>
    <template v-if="status">
      <el-alert v-if="status.configuration_status" :title="state(status.configuration_status)" type="warning" show-icon :closable="false" />
      <el-descriptions :column="1" border>
        <el-descriptions-item :label="t('operations.application')">
          <span class="ops-meta">{{ status.application.product }} {{ status.application.version }} · {{ status.application.environment }} · {{ status.application.runtime }}</span>
        </el-descriptions-item>
        <el-descriptions-item :label="t('operations.time')">
          <span class="ops-meta ops-tabular">{{ context.formatDateTime(status.application.time || null) }} · {{ status.application.timezone || '—' }}</span>
        </el-descriptions-item>
        <el-descriptions-item :label="t('operations.database')">
          <div class="ops-status-row">
            <StatusTag :tone="statusTone(status.database.status)" :label="state(status.database.status)" size="small" />
            <span class="ops-meta">{{ status.database.engine }} {{ status.database.version || '' }}</span>
          </div>
        </el-descriptions-item>
        <el-descriptions-item :label="t('operations.migrations')">
          <div class="ops-status-row">
            <StatusTag :tone="statusTone(status.database.migrations)" :label="state(status.database.migrations)" size="small" />
            <span class="ops-meta ops-tabular">{{ status.database.pending ?? '—' }}</span>
          </div>
        </el-descriptions-item>
        <el-descriptions-item label="SMTP">
          <div class="ops-status-row">
            <StatusTag :tone="statusTone(status.smtp?.status)" :label="state(status.smtp?.status)" size="small" />
            <router-link class="ops-config-link" to="/settings/system?tab=smtp">{{ t('nav.system') }}</router-link>
          </div>
        </el-descriptions-item>
        <el-descriptions-item label="LDAP / AD">
          <div class="ops-status-row">
            <StatusTag :tone="statusTone(status.ldap?.status)" :label="state(status.ldap?.status)" size="small" />
            <router-link class="ops-config-link" to="/settings/organization?tab=ldap">{{ t('nav.organization') }}</router-link>
          </div>
        </el-descriptions-item>
      </el-descriptions>
      <p class="form-hint ops-help">{{ t('operations.readinessHelp') }}</p>
    </template>
  </section>
</template>

<style scoped>
.ops-status-row {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.ops-meta {
  color: var(--el-text-color-regular);
}

.ops-tabular {
  font-variant-numeric: tabular-nums;
}

.ops-config-link {
  font-size: 13px;
  color: var(--el-color-primary);
  text-decoration: none;
}

.ops-config-link:hover {
  text-decoration: underline;
}

.ops-help {
  margin-top: 12px;
}
</style>
