<script setup lang="ts">
import { toRefs } from "vue";
import { Delete, Download, RefreshLeft } from "@element-plus/icons-vue";
import { useI18n } from "vue-i18n";
import type { SystemMaintenanceDependencies } from "../page-context";
import type { BackupEntry } from "../types";
import TableIconButton from "./TableIconButton.vue";

const props = defineProps<{
  context: SystemMaintenanceDependencies;
  backups: BackupEntry[];
  loading: boolean;
  deleting: boolean;
  busy?: boolean;
  pendingFilename: string;
  error: string;
  notice: string;
  hasNonTransactionalTables: boolean;
}>();
const emit = defineEmits<{
  (event: "load"): void;
  (event: "download", value: BackupEntry): void;
  (event: "delete", value: BackupEntry): void;
  (event: "restore", value: BackupEntry): void;
}>();
const { t } = useI18n();
const context = props.context;
const {
  backups,
  loading,
  deleting,
  busy,
  pendingFilename,
  error,
  notice,
  hasNonTransactionalTables,
} = toRefs(props);

function formatSize(value: number): string {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / 1024 / 1024).toFixed(1)} MB`;
  return `${(value / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

function formatCreatedAt(value: string): string {
  return context.formatDateTime(value || null);
}

</script>

<template>
  <section class="backup-restore-page">
    <el-alert v-if="error" class="backup-restore-page__notice" :title="t('common.dataLoadFailed')" type="error" show-icon :closable="false">
      <template #default>
        <span>{{ error }}</span>
        <el-button link type="danger" :loading="loading" @click="emit('load')">{{ t("common.retry") }}</el-button>
      </template>
    </el-alert>
    <el-alert v-if="notice" class="backup-restore-page__notice" :title="notice" type="success" show-icon :closable="false" />
    <el-alert
      v-if="hasNonTransactionalTables"
      class="backup-restore-page__notice"
      :title="t('settings.backupNonTransactionalWarning')"
      type="warning"
      show-icon
      :closable="false"
    />

    <div class="backup-restore-results">
      <el-table class="backup-restore-table" v-loading="loading" :aria-busy="loading" :data="backups" row-key="id" table-layout="fixed">
        <template #empty>
          <span v-if="loading">{{ t('common.loadingData') }}</span>
          <el-empty v-else-if="!error" :image-size="56" :description="t('settings.noBackups')" />
          <span v-else />
        </template>
        <el-table-column :label="t('settings.backupType')" width="96">
          <template #default="{ row }">
            <el-tag size="small" effect="plain" :type="row.backup_type === 'pre_restore' ? 'warning' : 'info'">
              {{ row.backup_type === "pre_restore" ? t("settings.backupPreRestore") : t("settings.backupManual") }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="filename" :label="t('settings.backupFile')" min-width="200" show-overflow-tooltip class-name="backup-restore-table__filename">
          <template #default="{ row }"><span class="backup-filename-mono">{{ row.filename }}</span></template>
        </el-table-column>
        <el-table-column :label="t('settings.backupCreatedAt')" width="176">
          <template #default="{ row }"><span class="backup-tabular">{{ formatCreatedAt(row.created_at) }}</span></template>
        </el-table-column>
        <el-table-column :label="t('settings.backupSize')" width="92" align="right">
          <template #default="{ row }"><span class="backup-tabular">{{ formatSize(row.size) }}</span></template>
        </el-table-column>
        <el-table-column :label="t('settings.backupDatabase')" width="96" show-overflow-tooltip>
          <template #default="{ row }">{{ row.database_engine }}</template>
        </el-table-column>
        <el-table-column :label="t('settings.backupMedia')" width="104">
          <template #default="{ row }">
            <el-tag size="small" :type="row.media_included ? 'success' : 'info'" effect="plain">
              {{ row.media_included ? t("settings.backupIncluded") : t("settings.backupNotIncluded") }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="t('settings.backupIntegrity')" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.valid ? 'success' : 'danger'" effect="plain">
              {{ row.valid ? (row.media_reference_validation === "legacy_unverified" ? t("settings.backupLegacyUnverified") : t("settings.backupValid")) : t("settings.backupInvalid") }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="t('common.operation')" width="148" fixed="right">
          <template #default="{ row }">
            <div class="backup-restore-table__actions">
              <el-button-group>
                <TableIconButton :icon="Download" :label="row.valid ? t('settings.downloadBackup') : (row.validation_error || t('settings.backupInvalid'))" type="primary" :disabled="pendingFilename !== '' || busy || !row.valid" @click="emit('download', row)" />
                <TableIconButton :icon="RefreshLeft" :label="row.valid ? t('settings.restoreBackup') : (row.validation_error || t('settings.backupInvalid'))" type="warning" :disabled="pendingFilename !== '' || busy || !row.valid" @click="emit('restore', row)" />
                <TableIconButton :icon="Delete" :label="t('settings.deleteBackup')" type="danger" :loading="pendingFilename === row.filename" :disabled="pendingFilename !== '' || busy" @click="emit('delete', row)" />
              </el-button-group>
            </div>
            <small v-if="!row.valid" class="backup-restore-table__error">{{ row.validation_error || t("settings.backupInvalid") }}</small>
          </template>
        </el-table-column>
      </el-table>

      <div class="backup-restore-list" role="list">
        <span v-if="loading && !backups.length" role="status">{{ t('common.loadingData') }}</span>
        <el-empty v-else-if="!backups.length && !error" :description="t('settings.noBackups')" />
        <article v-for="row in backups" :key="row.id" class="backup-restore-list__item" role="listitem">
          <div class="backup-restore-list__heading">
            <strong class="backup-restore-list__filename">{{ row.filename }}</strong>
            <el-tag size="small" effect="plain">{{ row.backup_type === "pre_restore" ? t("settings.backupPreRestore") : t("settings.backupManual") }}</el-tag>
          </div>
          <dl class="backup-restore-list__details">
            <div><dt>{{ t("settings.backupCreatedAt") }}</dt><dd>{{ formatCreatedAt(row.created_at) }}</dd></div>
            <div><dt>{{ t("settings.backupSize") }}</dt><dd>{{ formatSize(row.size) }}</dd></div>
            <div><dt>{{ t("settings.backupDatabase") }}</dt><dd>{{ row.database_engine }}</dd></div>
            <div><dt>{{ t("settings.backupMedia") }}</dt><dd>{{ row.media_included ? t("settings.backupIncluded") : t("settings.backupNotIncluded") }}</dd></div>
            <div><dt>{{ t("settings.backupIntegrity") }}</dt><dd :class="{ 'is-invalid': !row.valid }">{{ row.valid ? (row.media_reference_validation === "legacy_unverified" ? t("settings.backupLegacyUnverified") : t("settings.backupValid")) : t("settings.backupInvalid") }}</dd></div>
          </dl>
          <div class="backup-restore-list__footer">
            <small v-if="!row.valid" class="backup-restore-list__error">{{ row.validation_error || t("settings.backupInvalid") }}</small>
            <div class="backup-restore-table__actions">
              <el-button-group>
                <TableIconButton :icon="Download" :label="t('settings.downloadBackup')" type="primary" :disabled="pendingFilename !== '' || busy || !row.valid" @click="emit('download', row)" />
                <TableIconButton :icon="RefreshLeft" :label="t('settings.restoreBackup')" type="warning" :disabled="pendingFilename !== '' || busy || !row.valid" @click="emit('restore', row)" />
                <TableIconButton :icon="Delete" :label="t('settings.deleteBackup')" type="danger" :loading="pendingFilename === row.filename" :disabled="pendingFilename !== '' || busy" @click="emit('delete', row)" />
              </el-button-group>
            </div>
          </div>
        </article>
      </div>
    </div>

  </section>
</template>

<style scoped>
.backup-filename-mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12.5px;
}

.backup-tabular {
  font-variant-numeric: tabular-nums;
}
</style>
