<script setup lang="ts">
import { computed, proxyRefs, ref } from "vue";
import { useI18n } from "vue-i18n";
import { CircleCheck, CircleClose, Delete, Edit } from "@element-plus/icons-vue";
import type { FormInstance, FormRules } from "element-plus";
import SearchField from "./SearchField.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageToolbar from "./page/PageToolbar.vue";
import StatusTag from "./StatusTag.vue";
import PagedTable from "./PagedTable.vue";
import FormDialogShell from "./FormDialogShell.vue";
import TableIconButton from "./TableIconButton.vue";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../form-validation";
import type { TagContext } from "../page-context";
import type { Tag } from "../types";

const props = defineProps<{ context: TagContext }>();
const { t } = useI18n();
const c = proxyRefs(props.context);
const canManageTags = computed(
  () => c.can("tags.manage") && (c.hasGlobalWrite ? c.hasGlobalWrite() : true),
);
const tagFormRef = ref<FormInstance>();
const tagFormRules = computed<FormRules>(() => ({
  name: [
    { required: true, whitespace: true, message: t("tag.nameRequired"), trigger: "blur" },
    { max: 80, message: t("tag.nameMax"), trigger: "blur" },
  ],
}));

const tagDialogGuard = useUnsavedDialogGuard({
  visible: computed({
    get: () => c.showTagModal,
    set: (val) => {
      c.showTagModal = val;
    },
  }),
  saving: computed(() => c.tagSaving),
  snapshot: () => JSON.stringify(c.tagForm),
  resetOn: [() => c.editingTag?.id],
});

function openTagAssets(row: Tag) {
  if (!c.can("assets.view") || !c.goToAssets) return;
  c.goToAssets({ tags: String(row.id) });
}

async function submitTag() {
  if (!(await validateFormAndScroll(tagFormRef.value))) return;
  await c.saveTag();
}
</script>

<template>
  <PageContainer>
    <template #toolbar>
      <PageToolbar class="settings-content-toolbar">
        <template #search>
          <SearchField
            v-model="c.tagSearch"
            :loading="c.tagListLoading"
            :placeholder="t('tag.listSearchPlaceholder')"
            :aria-label="t('tag.listSearchPlaceholder')"
            @search="c.refreshTagList()"
          />
        </template>
        <template #filters>
          <el-select
            v-model="c.tagActive"
            clearable
            class="toolbar-filter--sm config-inline-select"
            :placeholder="t('common.status')"
            :aria-label="t('common.status')"
            @change="c.refreshTagList()"
          >
            <el-option :label="t('status.active')" value="true" />
            <el-option :label="t('status.inactive')" value="false" />
          </el-select>
        </template>
        <template v-if="canManageTags" #primary>
          <el-button class="page-primary-action" type="primary" :disabled="c.tagSaving" @click="c.openTagModal()">{{ t('tag.add') }}</el-button>
        </template>
      </PageToolbar>
    </template>
    <PageContent surface>
      <el-alert v-if="c.tagListError" :title="t('tag.loadFailed')" type="error" show-icon :closable="false">
        <template #default>
          <span>{{ c.tagListError }}</span>
          <el-button link type="danger" :loading="c.tagListLoading" @click="c.retryTagList">{{ t('common.retry') }}</el-button>
        </template>
      </el-alert>
      <PagedTable
        v-else
        v-model:current-page="c.tagPage"
        v-model:page-size="c.tagPageSize"
        :total="c.tagCount"
        @update:current-page="c.changeTagPage"
        @update:page-size="c.changeTagPageSize"
      >
        <el-table class="settings-tag-table" v-loading="c.tagListLoading" :data="c.tagTableItems" table-layout="fixed">
          <template #empty>
            <span v-if="c.tagListLoading">{{ t('common.loadingData') }}</span>
            <el-empty v-else :image-size="56" :description="c.tagSearch.trim() || c.tagActive ? t('tag.noMatching') : t('tag.noTags')">
              <el-button v-if="c.tagSearch.trim() || c.tagActive" link type="primary" @click="c.tagSearch = ''; c.tagActive = ''; c.refreshTagList()">{{ t('common.clearFilters') }}</el-button>
            </el-empty>
          </template>
          <el-table-column prop="name" :label="t('tag.name')" min-width="260" show-overflow-tooltip>
            <template #default="{ row }">
              <el-tag :type="row.is_active ? undefined : 'info'" effect="plain">{{ row.name }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="assets_count" :label="t('tag.referencedAssets')" width="140" align="center">
            <template #default="{ row }">
              <el-button
                v-if="(row.assets_count || 0) > 0 && c.can('assets.view') && c.goToAssets"
                link
                type="primary"
                class="config-count-link"
                @click="openTagAssets(row)"
              >
                {{ row.assets_count }}
              </el-button>
              <span v-else class="config-count-muted">{{ row.assets_count || 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('common.status')" width="96">
            <template #default="{ row }"><StatusTag :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" /></template>
          </el-table-column>
          <el-table-column v-if="canManageTags" :label="t('common.operation')" width="116" fixed="right">
            <template #default="{ row }">
              <div class="ep-table-actions">
                <el-button-group>
                  <TableIconButton
                    :icon="Edit"
                    :label="t('common.edit')"
                    type="primary"
                    :disabled="c.tagActionId === row.id || c.tagSaving"
                    @click="c.openTagModal(row)"
                  />
                  <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" :disabled="c.tagActionId === row.id" @click="c.toggleTag(row)" />
                  <TableIconButton
                    :icon="Delete"
                    :label="(row.assets_count || 0) > 0 ? t('customFieldSet.deleteBlocked') : t('common.delete')"
                    type="danger"
                    :disabled="c.tagActionId === row.id || (row.assets_count || 0) > 0"
                    @click="c.deleteTag(row)"
                  />
                </el-button-group>
              </div>
            </template>
          </el-table-column>
        </el-table>
      </PagedTable>
    </PageContent>
  </PageContainer>

  <FormDialogShell
    v-model="c.showTagModal"
    :title="c.editingTag ? t('tag.editTitle') : t('tag.createTitle')"
    size="small"
    :saving="c.tagSaving"
    :show-close="!c.tagSaving"
    :close-disabled="c.tagSaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!c.tagSaving"
    :confirm-close="tagDialogGuard.confirmClose"
  >
    <el-form ref="tagFormRef" class="horizontal-form" :model="c.tagForm" :rules="tagFormRules" label-position="right" :validate-on-rule-change="false" @submit.prevent="submitTag">
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t('tag.basicInfo') }}</h3>
        <div class="horizontal-form__rows">
          <el-form-item :label="t('tag.name')" prop="name" required :error="c.tagFormErrors.name"><el-input v-model="c.tagForm.name" maxlength="80" /></el-form-item>
          <el-form-item :label="t('common.status')">
            <el-switch v-model="c.tagForm.is_active" :active-text="t('status.active')" :inactive-text="t('status.inactive')" :aria-label="t('common.status')" />
          </el-form-item>
        </div>
      </section>
    </el-form>
    <template #footer><el-button :disabled="c.tagSaving" @click="tagDialogGuard.requestClose()">{{ t('common.cancel') }}</el-button><el-button type="primary" :loading="c.tagSaving" :disabled="c.tagSaving" @click="submitTag">{{ c.editingTag ? t('common.save') : t('common.create') }}</el-button></template>
  </FormDialogShell>
</template>

<style scoped>
.config-inline-select {
  width: 132px;
}

.config-count-link {
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

.config-count-muted {
  font-variant-numeric: tabular-nums;
  color: var(--el-text-color-secondary);
}
</style>
