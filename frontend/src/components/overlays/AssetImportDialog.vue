<script setup lang="ts">
import { useI18n } from "vue-i18n";
import ActionDialogShell from "../ActionDialogShell.vue";
import AssetImportReview from "../AssetImportReview.vue";
import type { useAssets } from "../../composables/useAssets";

type AssetsState = ReturnType<typeof useAssets>;

const props = defineProps<{
  assets: AssetsState;
}>();

const { t } = useI18n();

const {
  importFile,
  assetListError,
  showImportDialog,
  importStep,
  importPreviewError,
  importPreviewing,
  importing,
  importResult,
  importPreview,
  copyImportErrors,
  downloadImportErrors,
  downloadImportTemplate,
  onElementUploadChange,
  chooseAnotherImportFile,
  closeImportDialog,
  confirmImportPreview,
  importErrorText,
} = props.assets;
</script>

<template>
  <ActionDialogShell
    v-model="showImportDialog"
    :title="t('asset.importAssets')"
    size="large"
    class="asset-import-dialog"
    :close-on-click-modal="false"
    :close-on-press-escape="false"
    :show-close="!importPreviewing && !importing"
    :loading="importPreviewing"
    :pending="importPreviewing || importing"
    :close-disabled="importPreviewing || importing"
    @close="closeImportDialog"
  >
    <el-steps :active="importStep === 'upload' ? 0 : importStep === 'preview' ? 1 : 2" simple finish-status="success" class="asset-import-steps">
      <el-step :title="t('overlay.uploadFile')" />
      <el-step :title="t('overlay.previewConfirm')" />
      <el-step :title="t('overlay.importResult')" />
    </el-steps>
    <el-alert v-if="importPreviewError" :title="importPreviewError" type="error" :closable="false" show-icon class="asset-import-alert" />

    <template v-if="importStep === 'upload'">
      <el-upload
        class="asset-import-upload"
        drag
        accept=".xlsx,.csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,text/csv"
        :auto-upload="false"
        :show-file-list="false"
        :disabled="importPreviewing || importing"
        :on-change="onElementUploadChange"
      >
        <div class="asset-import-upload__icon">⇧</div>
        <div class="asset-import-upload__title">{{ t('overlay.dropImportFile') }}</div>
        <div class="asset-import-upload__hint">{{ t('overlay.selectImportFileHint') }}</div>
      </el-upload>
      <div v-if="importFile" class="asset-import-file-bar">
        <div>
          <strong>{{ importFile.name }}</strong>
          <span>{{ (importFile.size / 1024 / 1024).toFixed(2) }} MB</span>
        </div>
        <el-button link type="primary" :disabled="importPreviewing || importing" @click="chooseAnotherImportFile">{{ t('common.chooseAnother') }}</el-button>
      </div>
      <div class="asset-import-upload__actions">
        <el-button link type="primary" :disabled="importPreviewing || importing" @click="downloadImportTemplate">{{ t('common.downloadTemplate') }}</el-button>
        <span>{{ t('overlay.importTemplateHint') }}</span>
      </div>
    </template>

    <template v-else-if="importStep === 'preview' && importPreview">
      <div class="asset-import-file-bar">
        <div>
          <strong>{{ importFile?.name || importPreview.filename }}</strong>
          <span v-if="importFile">{{ (importFile.size / 1024 / 1024).toFixed(2) }} MB</span>
        </div>
        <el-button link type="primary" :disabled="importPreviewing || importing" @click="chooseAnotherImportFile">{{ t('common.chooseAnother') }}</el-button>
      </div>
      <el-alert :title="t('overlay.importValidationNotice')" type="info" :closable="false" show-icon />
      <AssetImportReview :preview="importPreview" :disabled="importing" @copy-errors="copyImportErrors" @download-errors="downloadImportErrors" />
    </template>
    <template v-else>
      <section class="action-dialog__result">
        <el-result
          :icon="importResult.errors.length ? 'warning' : 'success'"
          :title="importResult.errors.length ? t('overlay.importCompletedWithErrors') : t('overlay.importCompleted')"
          :sub-title="importResult.errors.length
            ? t('overlay.importCreatedWithErrors', { created: importResult.created, failed: importResult.errors.length })
            : t('overlay.importCreatedAtomic', { created: importResult.created })"
        />
        <el-alert
          v-if="assetListError"
          type="warning"
          :closable="false"
          show-icon
          :title="t('overlay.importRefreshFailed')"
          :description="assetListError"
        />
        <div v-if="importResult.errors.length" class="import-error-list">
          <p v-for="item in importResult.errors" :key="item.line"><strong>{{ t('overlay.importErrorLine', { line: item.line }) }}</strong>{{ importErrorText(item.detail) }}</p>
          <div class="import-error-actions">
            <el-button link type="primary" size="small" @click="copyImportErrors">{{ t('asset.copyImportErrors') }}</el-button>
            <el-button link type="primary" size="small" @click="downloadImportErrors">{{ t('asset.downloadImportErrors') }}</el-button>
          </div>
        </div>
      </section>
    </template>

    <template #footer>
      <el-button v-if="importStep !== 'result'" :disabled="importPreviewing || importing" @click="closeImportDialog">{{ t('common.cancel') }}</el-button>
      <el-button v-if="importStep === 'preview'" type="primary" :loading="importing" :disabled="!importPreview?.valid || !!importPreview?.invalid || importPreviewing" @click="confirmImportPreview">{{ t('overlay.confirmImport') }}</el-button>
      <el-button v-else-if="importStep === 'result'" type="primary" @click="closeImportDialog">{{ t('common.done') }}</el-button>
    </template>
  </ActionDialogShell>
</template>
