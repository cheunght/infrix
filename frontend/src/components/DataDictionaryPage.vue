<script setup lang="ts">
import { computed, onMounted, ref, useId, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useI18n } from "vue-i18n";
import { CircleCheck, CircleClose, Delete, Edit } from "@element-plus/icons-vue";
import type { FormInstance, FormRules } from "element-plus";
import PagedTable from "./PagedTable.vue";
import SearchField from "./SearchField.vue";
import PageContainer from "./page/PageContainer.vue";
import PageContent from "./page/PageContent.vue";
import PageTabs, { pageTabPanelAttrs, type PageTabItem } from "./page/PageTabs.vue";
import PageToolbar from "./page/PageToolbar.vue";
import StatusTag from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";
import FormDialogShell from "./FormDialogShell.vue";
import FieldHelp from "./FieldHelp.vue";
import type { SettingsContext } from "../page-context";
import { useDataDictionary } from "../composables/useDataDictionary";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../form-validation";

const props = defineProps<{ context: SettingsContext }>();
const { t } = useI18n();
const route = useRoute();
const router = useRouter();
const context = props.context;
const dictionary = useDataDictionary({
  request: context.request,
  confirmAction: context.confirmAction,
  can: context.can,
  canManageReferences: context.canManageReferences,
  actionMessage: context.actionMessage,
  actionMessageType: context.actionMessageType,
});
const {
  dictionarySection,
  dictionaryPage,
  dictionaryPageSize,
  dictionarySearch,
  dictionaryCount,
  dictionaryLoading,
  dictionaryError,
  dictionarySaving,
  dictionaryActionId,
  dictionaryFormErrors,
  showDictionaryModal,
  editingDictionary,
  dictionaryForm,
  currentDictionaryItems,
  canView,
  canManage,
  loadDictionaries,
  retryDictionaries,
  changeDictionarySection,
  searchDictionaries,
  changeDictionaryPage,
  changeDictionaryPageSize,
  dictionaryItemUsed,
  openDictionaryModal,
  closeDictionaryModal,
  saveDictionary,
  toggleDictionary,
  deleteDictionary,
} = dictionary;

const dictionaryTabs = computed<PageTabItem[]>(() => [
  { label: t("settings.manufacturersTab"), value: "manufacturers" },
  { label: t("settings.spareCategoriesTab"), value: "spare-categories" },
]);
const dictionaryPrimaryLabel = computed(() =>
  dictionarySection.value === "manufacturers"
    ? t("settings.addManufacturer")
    : t("settings.addType"),
);
const localizedDictionaryLabel = computed(() =>
  dictionarySection.value === "manufacturers"
    ? t("settings.manufacturer")
    : t("settings.spareCategory"),
);
const dictionaryAttributeLabel = computed(() =>
  dictionarySection.value === "manufacturers"
    ? t("settings.manufacturerCode")
    : t("settings.typeCode"),
);
const dictionaryCountLabel = computed(() =>
  dictionarySection.value === "manufacturers"
    ? t("settings.assetCount")
    : t("settings.spareCount"),
);
const hasDictionaryFilters = computed(() => Boolean(dictionarySearch.value.trim()));
const formRef = ref<FormInstance>();
const dictionaryFormRules = computed<FormRules>(() => ({
  name: [
    { required: true, whitespace: true, message: t("overlay.enterName"), trigger: "blur" },
    { max: 120, message: t("overlay.nameMax"), trigger: "blur" },
  ],
  code: dictionarySection.value === "manufacturers"
    ? [{ max: 80, message: t("overlay.manufacturerCodeMax"), trigger: "blur" }]
    : [
        { required: true, whitespace: true, message: t("overlay.enterSpareCategoryCode"), trigger: "blur" },
        { max: 80, message: t("overlay.spareCategoryCodeMax"), trigger: "blur" },
      ],
}));

function normalizeRouteSection(value: unknown) {
  return value === "spare-categories" ? "spare-categories" : "manufacturers";
}

function syncRouteSection() {
  if (route.query.tab === "device-types") {
    void router.replace({ name: "asset-configuration", query: { tab: "device-types" } });
    return;
  }
  const section = normalizeRouteSection(route.query.tab);
  if (section !== dictionarySection.value) {
    void changeDictionarySection(section);
  }
}

function updateRouteSection(value: string) {
  if (value !== "manufacturers" && value !== "spare-categories") return;
  void changeDictionarySection(value);
  void router.replace({
    query: { ...route.query, tab: value },
  });
}

function clearDictionarySearch() {
  dictionarySearch.value = "";
  return searchDictionaries();
}

async function submitDictionary() {
  if (!(await validateFormAndScroll(formRef.value))) return;
  await saveDictionary();
}

const dictionaryDialogGuard = useUnsavedDialogGuard({
  visible: showDictionaryModal,
  saving: dictionarySaving,
  snapshot: () => JSON.stringify(dictionaryForm.value),
  resetOn: [() => editingDictionary.value?.id, dictionarySection],
});

const panelId = useId();
watch(() => route.query.tab, syncRouteSection, { immediate: true });
onMounted(() => {
  if (!dictionaryLoading.value && canView()) void loadDictionaries();
});
</script>

<template>
  <PageContainer :tab-panel="pageTabPanelAttrs(panelId, dictionarySection)">
    <template #subnav>
      <PageTabs
        v-model="dictionarySection"
        :items="dictionaryTabs"
        :panel-id="panelId"
        @update:model-value="updateRouteSection"
      />
    </template>
    <template #toolbar>
      <PageToolbar class="settings-list-toolbar">
        <template #search>
          <SearchField
            v-model="dictionarySearch"
            :loading="dictionaryLoading"
            :placeholder="t('settings.dictionaryListSearchPlaceholder', { item: localizedDictionaryLabel })"
            :aria-label="t('settings.dictionaryListSearchPlaceholder', { item: localizedDictionaryLabel })"
            @search="searchDictionaries"
          />
        </template>
        <template v-if="canManage()" #primary>
          <el-button
            v-if="canManage()"
            class="page-primary-action"
            type="primary"
            :loading="dictionarySaving"
            :disabled="dictionarySaving"
            @click="openDictionaryModal()"
          >
            {{ dictionaryPrimaryLabel }}
          </el-button>
        </template>
      </PageToolbar>
    </template>
    <PageContent surface>

      <el-alert v-if="dictionaryError" :title="t('settings.dictionaryLoadFailed')" type="error" show-icon :closable="false">
        <template #default>
          <span>{{ dictionaryError }}</span>
          <el-button link type="danger" :loading="dictionaryLoading" @click="retryDictionaries">
            {{ t("common.retry") }}
          </el-button>
        </template>
      </el-alert>

      <PagedTable
        v-else
        v-model:current-page="dictionaryPage"
        v-model:page-size="dictionaryPageSize"
        :total="dictionaryCount"
        @update:current-page="changeDictionaryPage"
        @update:page-size="changeDictionaryPageSize"
      >
        <el-table
          :key="`dictionary-table-${dictionarySection}`"
          class="settings-dictionary-table"
          v-loading="dictionaryLoading"
          :data="currentDictionaryItems"
          table-layout="fixed"
        >
          <template #empty>
            <span v-if="dictionaryLoading">{{ t('common.loadingData') }}</span>
          <el-empty v-else
              :image-size="56"
              :description="hasDictionaryFilters ? t('settings.noMatchingDictionary', { item: localizedDictionaryLabel }) : t('settings.noDictionary', { item: localizedDictionaryLabel })"
            >
              <el-button v-if="hasDictionaryFilters" link type="primary" @click="clearDictionarySearch">
                {{ t("common.clearFilters") }}
              </el-button>
            </el-empty>
          </template>
          <el-table-column prop="name" :label="localizedDictionaryLabel" min-width="165" show-overflow-tooltip />
          <el-table-column :label="dictionaryAttributeLabel" width="140" show-overflow-tooltip>
            <template #default="{ row }">
              <code v-if="row.code" class="dict-code-pill">{{ row.code }}</code>
              <span v-else class="dict-empty-cell">—</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('common.status')" width="94">
            <template #default="{ row }">
              <StatusTag :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" />
            </template>
          </el-table-column>
          <el-table-column :label="dictionaryCountLabel" width="104" align="center">
            <template #default="{ row }">
              <span class="dict-count-cell">{{ dictionarySection === "manufacturers" ? (row.assets_count || 0) : (row.spare_parts_count || 0) }}</span>
            </template>
          </el-table-column>
          <el-table-column v-if="dictionarySection === 'manufacturers'" prop="licenses_count" :label="t('settings.licenseCount')" width="108" align="center">
            <template #default="{ row }">
              <span class="dict-count-cell">{{ row.licenses_count || 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column v-if="dictionarySection === 'manufacturers'" prop="spare_parts_count" :label="t('settings.spareCount')" width="118" align="center">
            <template #default="{ row }">
              <span class="dict-count-cell">{{ row.spare_parts_count || 0 }}</span>
            </template>
          </el-table-column>
          <el-table-column v-if="canManage()" :label="t('common.operation')" width="120" fixed="right">
            <template #default="{ row }">
              <div class="ep-table-actions">
                <el-button-group>
                  <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" :disabled="dictionaryActionId === row.id" @click="openDictionaryModal(row)" />
                  <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('status.inactive') : t('status.active')" :disabled="dictionaryActionId === row.id" @click="toggleDictionary(row)" />
                  <TableIconButton
                    :icon="Delete"
                    :label="dictionaryItemUsed(row) ? t('customFieldSet.deleteBlocked') : t('common.delete')"
                    type="danger"
                    :disabled="dictionaryActionId === row.id || dictionaryItemUsed(row)"
                    @click="deleteDictionary(row)"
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
    v-model="showDictionaryModal"
    :title="`${editingDictionary ? t('common.edit') : t('common.add')}${localizedDictionaryLabel}`"
    size="small"
    :saving="dictionarySaving"
    :show-close="!dictionarySaving"
    :close-on-click-modal="false"
    :close-on-press-escape="!dictionarySaving"
    :close-disabled="dictionarySaving"
    :confirm-close="dictionaryDialogGuard.confirmClose"
  >
    <el-form ref="formRef" class="horizontal-form" :model="dictionaryForm" :rules="dictionaryFormRules" label-position="right" :validate-on-rule-change="false" @submit.prevent="submitDictionary">
      <section class="form-dialog__section">
        <h3 class="form-dialog__section-title">{{ t("overlay.basicInformation") }}</h3>
        <div class="horizontal-form__rows">
          <el-form-item :label="`${localizedDictionaryLabel}${t('overlay.nameSuffix')}`" prop="name" required :error="dictionaryFormErrors.name">
            <el-input v-model="dictionaryForm.name" maxlength="120" />
          </el-form-item>
          <el-form-item :label="dictionaryAttributeLabel" prop="code" :error="dictionaryFormErrors.code">
            <el-input v-model="dictionaryForm.code" maxlength="80" />
          </el-form-item>
          <el-form-item :label="t('common.status')">
            <el-select v-model="dictionaryForm.is_active" :aria-label="t('common.status')">
              <el-option :label="t('status.active')" :value="true" />
              <el-option :label="t('status.inactive')" :value="false" />
            </el-select>
            <FieldHelp :text="t('overlay.dictionaryStatusHelp')" />
          </el-form-item>
        </div>
      </section>
    </el-form>
    <template #footer>
      <el-button :disabled="dictionarySaving" @click="dictionaryDialogGuard.requestClose()">{{ t("common.cancel") }}</el-button>
      <el-button type="primary" :loading="dictionarySaving" :disabled="dictionarySaving" @click="submitDictionary">
        {{ editingDictionary ? t("common.save") : t("common.create") }}
      </el-button>
    </template>
  </FormDialogShell>
</template>

<style scoped>
.dict-code-pill {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--el-fill-color-light);
  border: 1px solid var(--el-border-color-lighter);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  color: var(--el-text-color-regular);
  vertical-align: middle;
}

.dict-empty-cell {
  color: var(--el-text-color-placeholder);
}

.dict-count-cell {
  font-variant-numeric: tabular-nums;
}
</style>
