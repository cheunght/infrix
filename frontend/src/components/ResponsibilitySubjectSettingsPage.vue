<script setup lang="ts">
import { computed, ref } from "vue";
import { useI18n } from "vue-i18n";
import { CircleCheck, CircleClose, Delete, Edit } from "@element-plus/icons-vue";
import type { FormInstance, FormRules } from "element-plus";
import FormDialogShell from "./FormDialogShell.vue";
import PagedTable from "./PagedTable.vue";
import PeopleImportDialog from "./PeopleImportDialog.vue";
import PersonAssetsDrawer from "./PersonAssetsDrawer.vue";
import StatusTag from "./StatusTag.vue";
import TableIconButton from "./TableIconButton.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";
import type { SettingsContext } from "../page-context";
import type { OrganizationSettingsState } from "../composables/useOrganizationSettings";
import { useUnsavedDialogGuard } from "../composables/useUnsavedDialogGuard";
import { validateFormAndScroll } from "../form-validation";
import type { Department, Person } from "../types";

const props = defineProps<{ context: SettingsContext; organization: OrganizationSettingsState }>();
const { t } = useI18n();
const {
  responsibilityDirectorySubjects: subjects,
  responsibilityDirectoryTotal: total,
  responsibilityDirectoryPage: page,
  responsibilityDirectoryPageSize: pageSize,
  responsibilityDirectorySearch: search,
  responsibilityDirectoryType: departmentFilter,
  responsibilityDirectoryActive: activeFilter,
  responsibilityDirectoryLoading: loading,
  responsibilityDirectoryError: error,
  responsibilityDirectorySaving: saving,
  responsibilityDirectoryActionId: actionId,
  responsibilityDirectoryFormErrors: formErrors,
  responsibilityDirectoryForm: form,
  editingResponsibilitySubject: editingSubject,
  showResponsibilitySubjectModal: showModal,
  showPeopleImportModal: showPeopleImport,
  peopleImportFile: importFile,
  peopleImportPreview: importPreview,
  peopleImportPreviewing: importPreviewing,
  peopleImporting: importing,
  peopleImportError: importError,
  searchResponsibilityDirectory: searchDirectory,
  retryResponsibilityDirectory: retryDirectory,
  changeResponsibilityDirectoryPage: changePage,
  changeResponsibilityDirectoryPageSize: changePageSize,
  openResponsibilitySubjectModal: openModal,
  saveResponsibilitySubject: saveSubject,
  toggleResponsibilitySubject: toggleSubject,
  deleteResponsibilitySubject: deleteSubject,
  openPeopleImport,
  closePeopleImport,
  previewPeopleImport,
  commitPeopleImport,
  downloadPeopleImportTemplate,
  departmentOptions,
} = props.organization;

const canManage = computed(() => props.context.canManageReferences());
const canViewAssets = computed(() => props.context.can("assets.view"));
const hasFilters = computed(() => Boolean(search.value.trim() || departmentFilter.value || activeFilter.value !== "true"));
const modalTitle = computed(() =>
  editingSubject.value ? t("settings.editPerson") : t("settings.addPerson"),
);

const assetsDrawerOpen = ref(false);
const assetsDrawerPerson = ref<Person | null>(null);
const assetsDrawerOffboarding = ref(false);
const personFormRef = ref<FormInstance>();

const personFormRules = computed<FormRules>(() => ({
  name: [
    { required: true, whitespace: true, message: t("overlay.enterName"), trigger: "blur" },
    { max: 160, message: t("overlay.nameMax"), trigger: "blur" },
  ],
}));

const personDialogGuard = useUnsavedDialogGuard({
  visible: showModal,
  saving,
  snapshot: () => JSON.stringify(form.value),
  resetOn: [() => editingSubject.value?.id],
});

async function submitPerson() {
  if (!(await validateFormAndScroll(personFormRef.value))) return;
  await saveSubject();
}

function openPersonAssets(person: Person, offboarding = false) {
  if (!canViewAssets.value) return;
  assetsDrawerPerson.value = person;
  assetsDrawerOffboarding.value = offboarding;
  assetsDrawerOpen.value = true;
}

function handleTogglePerson(person: Person) {
  if (person.is_active && (person.asset_count || 0) > 0 && canViewAssets.value) {
    openPersonAssets(person, true);
    return;
  }
  void toggleSubject(person);
}

function handlePersonAssetsUpdated() {
  void retryDirectory();
}

function mapDepartment(item: Record<string, unknown>): SearchableSelectOption {
  const department = item as unknown as Department;
  return {
    value: String(department.id),
    label: department.name,
    secondary: department.code || department.parent_name || "",
    data: department,
  };
}

const selectedDepartmentOption = computed<SearchableSelectOption | null>(() => {
  const department = departmentOptions.value.find((item) => String(item.id) === form.value.department);
  return department ? mapDepartment(department as unknown as Record<string, unknown>) : null;
});

function displayName(person: Person): string {
  return person.display_name || person.name || "—";
}

function accountLabel(person: Person): string {
  return person.account_username || person.account_email || t("settings.noLinkedAccount");
}

function emailLabel(person: Person): string {
  return person.email || person.account_email || "—";
}

function deleteLabel(person: Person): string {
  return person.asset_count
    ? t("settings.personInUse")
    : t("common.delete");
}

function clearFilters() {
  search.value = "";
  departmentFilter.value = "";
  activeFilter.value = "true";
  void searchDirectory();
}
</script>

<template>
  <div class="people-settings">
    <el-alert v-if="error" :title="t('settings.peopleDataLoadFailed')" type="error" show-icon :closable="false">
      <template #default>
        <span>{{ error }}</span>
        <el-button link type="danger" :loading="loading" @click="retryDirectory">{{ t("common.retry") }}</el-button>
      </template>
    </el-alert>

    <PagedTable
      v-else
      v-model:current-page="page"
      v-model:page-size="pageSize"
      :total="total"
      :page-sizes="[20, 50, 100]"
      @update:current-page="changePage"
      @update:page-size="changePageSize"
    >
      <el-table v-loading="loading" :data="subjects" table-layout="fixed">
        <template #empty>
          <span v-if="loading">{{ t('common.loadingData') }}</span>
          <el-empty v-else :image-size="56" :description="hasFilters ? t('settings.noMatchingPeople') : t('settings.noPeople')">
            <el-button v-if="hasFilters" link type="primary" @click="clearFilters">{{ t("common.clearFilters") }}</el-button>
          </el-empty>
        </template>
        <el-table-column :label="t('settings.personName')" min-width="180" show-overflow-tooltip>
          <template #default="{ row }">
            <div class="person-name-cell">
              <el-button
                v-if="canViewAssets"
                link
                type="primary"
                class="person-name-cell__link"
                @click="openPersonAssets(row, false)"
              >
                {{ displayName(row) }}
              </el-button>
              <strong v-else>{{ displayName(row) }}</strong>
              <span v-if="row.employee_no" class="form-hint">{{ row.employee_no }}</span>
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('settings.personDepartment')" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.department_name || "—" }}</template>
        </el-table-column>
        <el-table-column prop="organization" :label="t('settings.personOrganization')" min-width="160" show-overflow-tooltip>
          <template #default="{ row }">{{ row.organization || "—" }}</template>
        </el-table-column>
        <el-table-column prop="contact" :label="t('settings.personContact')" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ row.contact || "—" }}</template>
        </el-table-column>
        <el-table-column :label="t('settings.personEmail')" min-width="210" show-overflow-tooltip>
          <template #default="{ row }">{{ emailLabel(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('settings.personAccount')" min-width="150" show-overflow-tooltip>
          <template #default="{ row }">{{ accountLabel(row) }}</template>
        </el-table-column>
        <el-table-column prop="asset_count" :label="t('settings.personAssets')" width="96" align="center">
          <template #default="{ row }">
            <el-button
              v-if="canViewAssets"
              link
              :type="(row.asset_count || 0) > 0 ? 'primary' : 'info'"
              :aria-label="t('personHandoff.viewAssets')"
              @click="openPersonAssets(row, false)"
            >
              {{ row.asset_count || 0 }}
            </el-button>
            <span v-else>{{ row.asset_count || 0 }}</span>
          </template>
        </el-table-column>
        <el-table-column :label="t('common.status')" width="112">
          <template #default="{ row }">
            <StatusTag :tone="row.is_active ? 'success' : 'info'" :label="row.is_active ? t('status.active') : t('status.inactive')" />
          </template>
        </el-table-column>
        <el-table-column v-if="canManage" :label="t('common.operation')" width="116" fixed="right">
          <template #default="{ row }">
            <div class="ep-table-actions">
              <el-button-group>
                <TableIconButton :icon="Edit" :label="t('common.edit')" type="primary" :disabled="actionId === row.id || saving" @click="openModal(row)" />
                <TableIconButton :icon="row.is_active ? CircleClose : CircleCheck" :label="row.is_active ? t('settings.personDisable') : t('settings.personEnable')" :disabled="actionId === row.id || saving" @click="handleTogglePerson(row)" />
                <TableIconButton :icon="Delete" :label="deleteLabel(row)" type="danger" :disabled="actionId === row.id || saving || Boolean(row.asset_count)" @click="deleteSubject(row)" />
              </el-button-group>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </PagedTable>

    <FormDialogShell
      v-model="showModal"
      :title="modalTitle"
      :description="t('settings.personFormHint')"
      size="medium"
      :saving="saving"
      :show-close="!saving"
      :close-on-click-modal="false"
      :close-on-press-escape="!saving"
      :close-disabled="saving"
      :confirm-close="personDialogGuard.confirmClose"
    >
      <el-form
        ref="personFormRef"
        :model="form"
        :rules="personFormRules"
        :validate-on-rule-change="false"
        label-position="top"
        class="dialog-grid-form"
        @submit.prevent="submitPerson"
      >
        <div class="dialog-grid-form__grid">
          <el-form-item :label="t('settings.personName')" prop="name" required :error="formErrors.name">
            <el-input v-model="form.name" maxlength="160" show-word-limit :disabled="saving" autocomplete="off" />
          </el-form-item>
          <el-form-item :label="t('settings.personEmployeeNo')" :error="formErrors.employee_no">
            <el-input v-model="form.employee_no" maxlength="80" :disabled="saving" autocomplete="off" />
          </el-form-item>
          <el-form-item :label="t('settings.personDepartment')" :error="formErrors.department">
            <SearchableSelect
              v-model="form.department"
              :request="props.context.request"
              endpoint="/departments/"
              :map-option="mapDepartment"
              :selected-option="selectedDepartmentOption"
              :disabled="saving"
              :placeholder="t('settings.personDepartment')"
            />
          </el-form-item>
          <el-form-item :label="t('settings.personEmail')" :error="formErrors.email">
            <el-input v-model="form.email" type="email" maxlength="254" :disabled="saving" autocomplete="email" :placeholder="t('settings.personEmailPlaceholder')" />
          </el-form-item>
          <el-form-item :label="t('settings.personOrganization')" :error="formErrors.organization">
            <el-input v-model="form.organization" maxlength="160" :disabled="saving" autocomplete="organization" />
          </el-form-item>
          <el-form-item :label="t('settings.personContact')" :error="formErrors.contact">
            <el-input v-model="form.contact" maxlength="160" :disabled="saving" autocomplete="tel" />
          </el-form-item>
          <el-form-item :label="t('common.status')" :error="formErrors.is_active" class="dialog-grid-form__full">
            <el-switch v-model="form.is_active" :active-text="t('status.active')" :inactive-text="t('status.inactive')" :disabled="saving" />
          </el-form-item>
        </div>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="personDialogGuard.requestClose()">{{ t("common.cancel") }}</el-button>
        <el-button type="primary" :loading="saving" :disabled="saving" @click="submitPerson">{{ editingSubject ? t("common.save") : t("common.create") }}</el-button>
      </template>
    </FormDialogShell>

    <PersonAssetsDrawer
      v-model="assetsDrawerOpen"
      :person="assetsDrawerPerson"
      :context="props.context"
      :offboarding-mode="assetsDrawerOffboarding"
      @updated="handlePersonAssetsUpdated"
      @request-disable="toggleSubject"
    />

    <PeopleImportDialog
      v-model="showPeopleImport"
      :file="importFile"
      :preview="importPreview"
      :previewing="importPreviewing"
      :importing="importing"
      :error="importError"
      @close="closePeopleImport"
      @select="previewPeopleImport"
      @commit="commitPeopleImport"
      @download-template="downloadPeopleImportTemplate"
    />
  </div>
</template>

<style scoped>
.person-name-cell {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
}

.person-name-cell strong,
.person-name-cell .form-hint {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.person-name-cell__link {
  justify-content: flex-start;
  height: auto;
  padding: 0;
  font-weight: 600;
}
</style>
