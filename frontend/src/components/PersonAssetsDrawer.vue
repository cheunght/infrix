<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useI18n } from "vue-i18n";
import { normalizeApiError } from "../error-handling";
import { statusLabel, statusTone } from "../status";
import type { SettingsContext } from "../page-context";
import type {
  Person,
  PersonAssetItem,
  PersonAssetsResponse,
  PersonHandoffResponse,
  PersonOption,
} from "../types";
import FormDialogShell from "./FormDialogShell.vue";
import StatusTag from "./StatusTag.vue";
import SearchableSelect, { type SearchableSelectOption } from "./SearchableSelect.vue";

const props = defineProps<{
  modelValue: boolean;
  person: Person | null;
  context: SettingsContext;
  offboardingMode?: boolean;
}>();

const emit = defineEmits<{
  "update:modelValue": [value: boolean];
  updated: [];
  "request-disable": [person: Person];
}>();

const { t } = useI18n();
const loading = ref(false);
const loadError = ref("");
const loadedPerson = ref<Person | null>(null);
const assets = ref<PersonAssetItem[]>([]);
const totalAssignedCount = ref(0);
const scopeRestricted = ref(false);
const searchKeyword = ref("");
const selectedIds = ref<number[]>([]);

const showHandoffDialog = ref(false);
const handoffAction = ref<"transfer" | "return">("transfer");
const targetPersonId = ref("");
const handoffReason = ref("");
const disablePersonAfter = ref(false);
const handoffSaving = ref(false);
const handoffError = ref("");
const handoffResult = ref<PersonHandoffResponse | null>(null);

const activePerson = computed(() => loadedPerson.value || props.person);
const canManageAssets = computed(() => props.context.can("assets.manage"));
const canManagePeople = computed(() => props.context.canManageReferences());

const personMeta = computed(() => {
  const p = activePerson.value;
  if (!p) return "";
  return [
    p.employee_no,
    p.department_name,
    p.email || p.account_email,
  ]
    .filter((value) => Boolean(value && String(value).trim()))
    .join(" · ");
});

const filteredAssets = computed(() => {
  const keyword = searchKeyword.value.trim().toLowerCase();
  if (!keyword) return assets.value;
  return assets.value.filter((item) =>
    [
      item.asset_no,
      item.name,
      item.model_name,
      item.manufacturer_name,
      item.device_type_name,
      item.serial_number,
      item.location_label,
    ]
      .filter(Boolean)
      .some((value) => value.toLowerCase().includes(keyword)),
  );
});

const handoffableAssets = computed(() => assets.value.filter((item) => item.can_handoff));
const blockedAssetsCount = computed(() => assets.value.filter((item) => !item.can_handoff).length);
const maxHandoffAssets = 100;

const handoffTargetIds = computed(() => {
  if (selectedIds.value.length) return selectedIds.value;
  return handoffableAssets.value.slice(0, maxHandoffAssets).map((item) => item.id);
});

const handoffButtonLabel = computed(() =>
  selectedIds.value.length
    ? t("personHandoff.handoffSelected", { count: selectedIds.value.length })
    : t(handoffableAssets.value.length > maxHandoffAssets ? "personHandoff.handoffBatch" : "personHandoff.handoffAll", { count: handoffTargetIds.value.length }),
);

const failedResults = computed(() =>
  (handoffResult.value?.results || []).filter((item) => !item.success),
);

const canSubmitHandoff = computed(() => {
  if (handoffSaving.value || !handoffTargetIds.value.length || handoffTargetIds.value.length > maxHandoffAssets) return false;
  if (handoffAction.value === "transfer") {
    const parsed = Number(targetPersonId.value);
    return Number.isSafeInteger(parsed) && parsed > 0 && parsed !== activePerson.value?.id;
  }
  return true;
});

let requestSequence = 0;

async function loadPersonAssets() {
  const target = props.person;
  if (!target) return;
  const seq = ++requestSequence;
  loading.value = true;
  loadError.value = "";
  selectedIds.value = [];
  try {
    const response = await props.context.request<PersonAssetsResponse>(
      `/people/${target.id}/assets/`,
    );
    if (seq !== requestSequence) return;
    loadedPerson.value = response.person;
    assets.value = response.results || [];
    totalAssignedCount.value = response.total_assigned_count ?? assets.value.length;
    scopeRestricted.value = Boolean(response.scope_restricted || response.restricted_count);
  } catch (error) {
    if (seq !== requestSequence) return;
    loadError.value = normalizeApiError(error).message || t("personHandoff.loadFailed");
  } finally {
    if (seq === requestSequence) loading.value = false;
  }
}

watch(
  [() => props.modelValue, () => props.person?.id],
  ([open, personId]) => {
    loadedPerson.value = null;
    assets.value = [];
    totalAssignedCount.value = 0;
    scopeRestricted.value = false;
    loading.value = false;
    loadError.value = "";
    selectedIds.value = [];
    handoffResult.value = null;
    showHandoffDialog.value = false;
    requestSequence++;
    if (open && personId) {
      searchKeyword.value = "";
      void loadPersonAssets();
    }
  },
  { immediate: true },
);

function handleSelectionChange(rows: PersonAssetItem[]) {
  selectedIds.value = rows.filter((row) => row.can_handoff).map((row) => row.id);
}

function rowSelectable(row: PersonAssetItem) {
  return row.can_handoff;
}

function mapPersonOption(item: Record<string, unknown>): SearchableSelectOption {
  const candidate = item as unknown as PersonOption;
  const secondary = [candidate.employee_no, candidate.department_name]
    .filter((value) => Boolean(value && value.trim()))
    .join(" · ");
  return {
    value: String(candidate.id),
    label: candidate.display_name || candidate.name,
    secondary,
    disabled: candidate.id === activePerson.value?.id,
    data: candidate,
  };
}

function openHandoffDialog() {
  if (!canManageAssets.value || !handoffTargetIds.value.length || handoffTargetIds.value.length > maxHandoffAssets) return;
  handoffAction.value = "transfer";
  targetPersonId.value = "";
  handoffReason.value = "";
  handoffError.value = "";
  disablePersonAfter.value = Boolean(
    props.offboardingMode && activePerson.value?.is_active && canManagePeople.value,
  );
  showHandoffDialog.value = true;
}

function handleTargetPersonUpdate(value: string | number | Array<string | number> | null | undefined) {
  targetPersonId.value = Array.isArray(value) ? String(value[0] || "") : String(value || "");
  handoffError.value = "";
}

async function submitHandoff() {
  const person = activePerson.value;
  if (!person || !canSubmitHandoff.value) {
    if (handoffAction.value === "transfer") {
      handoffError.value = t("personHandoff.selectValidTarget");
    }
    return;
  }
  handoffSaving.value = true;
  handoffError.value = "";
  try {
    const payload: Record<string, unknown> = {
      action: handoffAction.value,
      asset_ids: handoffTargetIds.value,
      reason: handoffReason.value.trim(),
      disable_person: Boolean(disablePersonAfter.value && person.is_active && canManagePeople.value),
    };
    if (handoffAction.value === "transfer") {
      payload.target_person = Number(targetPersonId.value);
    }
    const result = await props.context.request<PersonHandoffResponse>(
      `/people/${person.id}/handoff/`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      },
    );
    if (props.modelValue && props.person?.id === person.id) {
      showHandoffDialog.value = false;
      handoffResult.value = result;
    }

    if (result.failed === 0 && !result.disable_blocked_reason) {
      props.context.actionMessageType.value = "success";
      props.context.actionMessage.value = result.person_disabled
        ? t("personHandoff.successAndDisabled", { succeeded: result.succeeded })
        : t("personHandoff.successMessage", { succeeded: result.succeeded });
    } else if (result.succeeded > 0) {
      props.context.actionMessageType.value = "error";
      props.context.actionMessage.value = result.disable_blocked_reason
        || t("personHandoff.partialSummary", { succeeded: result.succeeded, failed: result.failed });
    } else {
      props.context.actionMessageType.value = "error";
      props.context.actionMessage.value = result.disable_blocked_reason
        || t("personHandoff.submitFailed");
    }

    emit("updated");
    if (props.modelValue && props.person?.id === person.id) await loadPersonAssets();
  } catch (error) {
    if (props.modelValue && props.person?.id === person.id) {
      handoffError.value = normalizeApiError(error).message || t("personHandoff.submitFailed");
    }
  } finally {
    handoffSaving.value = false;
  }
}

function modelSummary(item: PersonAssetItem) {
  return [item.device_type_name, item.manufacturer_name, item.model_name]
    .filter((value) => Boolean(value && value.trim()))
    .join(" · ") || "—";
}

function openAsset(assetId: number) {
  props.context.openAssetDetail?.(assetId);
}

function triggerDisableNow() {
  if (!activePerson.value) return;
  emit("request-disable", activePerson.value);
  emit("update:modelValue", false);
}
</script>

<template>
  <el-drawer
    :model-value="modelValue"
    size="min(720px, 94vw)"
    destroy-on-close
    append-to-body
    class="person-assets-drawer"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <template #header>
      <div class="person-assets-drawer__header">
        <div class="person-assets-drawer__title-row">
          <strong>{{ activePerson?.display_name || activePerson?.name || t('personHandoff.drawerTitle') }}</strong>
          <StatusTag
            v-if="activePerson"
            size="small"
            :tone="activePerson.is_active ? 'success' : 'info'"
            :label="activePerson.is_active ? t('status.active') : t('status.inactive')"
          />
        </div>
        <span v-if="personMeta" class="person-assets-drawer__meta">{{ personMeta }}</span>
      </div>
    </template>

    <div class="person-assets-drawer__body">
      <el-alert
        v-if="offboardingMode && !scopeRestricted && activePerson?.is_active && totalAssignedCount > 0"
        type="warning"
        show-icon
        :closable="false"
        :title="t('personHandoff.offboardingBanner', { count: totalAssignedCount })"
      />
      <el-alert
        v-if="scopeRestricted"
        type="info"
        show-icon
        :closable="false"
        :title="t('personHandoff.visibleScopeHint')"
      />
      <el-alert
        v-if="handoffResult && (failedResults.length > 0 || handoffResult.disable_blocked_reason)"
        type="warning"
        show-icon
        closable
        :title="t('personHandoff.partialSummary', { succeeded: handoffResult.succeeded, failed: handoffResult.failed })"
        :description="handoffResult.disable_blocked_reason || undefined"
        @close="handoffResult = null"
      />

      <div v-if="failedResults.length" class="person-assets-drawer__failures">
        <el-table :data="failedResults" size="small" table-layout="fixed">
          <el-table-column prop="asset_no" :label="t('asset.assetNo')" width="150" show-overflow-tooltip />
          <el-table-column prop="reason" :label="t('common.reason')" min-width="220" show-overflow-tooltip />
        </el-table>
      </div>

      <el-alert
        v-if="loadError"
        type="error"
        show-icon
        :closable="false"
        :title="t('personHandoff.loadFailed')"
        :description="loadError"
      >
        <template #default>
          <el-button link type="danger" :loading="loading" @click="loadPersonAssets">{{ t('common.retry') }}</el-button>
        </template>
      </el-alert>

      <el-skeleton v-else-if="loading && !assets.length" :rows="6" animated />

      <template v-else>
        <div class="person-assets-drawer__toolbar">
          <div class="person-assets-drawer__summary">
            <span>{{ t(scopeRestricted ? 'personHandoff.summaryVisible' : 'personHandoff.summaryTotal', { count: totalAssignedCount }) }}</span>
            <span v-if="selectedIds.length > maxHandoffAssets" class="person-assets-drawer__blocked-hint">
              {{ t('personHandoff.handoffLimit', { count: maxHandoffAssets }) }}
            </span>
            <span v-if="blockedAssetsCount > 0" class="person-assets-drawer__blocked-hint">
              {{ t('personHandoff.blockedCountHint', { count: blockedAssetsCount }) }}
            </span>
          </div>
          <div class="person-assets-drawer__actions">
            <el-input
              v-if="assets.length >= 5"
              v-model="searchKeyword"
              size="small"
              clearable
              class="person-assets-drawer__search"
              :placeholder="t('personHandoff.searchPlaceholder')"
              :aria-label="t('personHandoff.searchPlaceholder')"
            />
            <el-button
              v-if="canManageAssets && handoffableAssets.length > 0"
              type="primary"
              size="small"
              :disabled="selectedIds.length > maxHandoffAssets"
              @click="openHandoffDialog"
            >
              {{ handoffButtonLabel }}
            </el-button>
          </div>
        </div>

        <el-table
          v-if="filteredAssets.length"
          v-loading="loading"
          :data="filteredAssets"
          row-key="id"
          table-layout="fixed"
          class="person-assets-drawer__table"
          @selection-change="handleSelectionChange"
        >
          <el-table-column
            v-if="canManageAssets"
            type="selection"
            width="42"
            :selectable="rowSelectable"
          />
          <el-table-column :label="t('asset.assetNo')" min-width="170">
            <template #default="{ row }">
              <div class="person-assets-drawer__asset-cell">
                <el-button
                  v-if="context.openAssetDetail"
                  link
                  type="primary"
                  class="person-assets-drawer__asset-link"
                  @click="openAsset(row.id)"
                >
                  {{ row.asset_no }}
                </el-button>
                <strong v-else>{{ row.asset_no }}</strong>
                <span class="person-assets-drawer__asset-name" :title="row.name">{{ row.name }}</span>
              </div>
            </template>
          </el-table-column>
          <el-table-column :label="t('personHandoff.assetModel')" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ modelSummary(row) }}</template>
          </el-table-column>
          <el-table-column :label="t('personHandoff.assetLocation')" min-width="150" show-overflow-tooltip>
            <template #default="{ row }">{{ row.location_label || "—" }}</template>
          </el-table-column>
          <el-table-column :label="t('common.status')" width="110">
            <template #default="{ row }">
              <el-tooltip v-if="row.block_reason" :content="row.block_reason" placement="top">
                <StatusTag size="small" :tone="statusTone(row.status)" :label="statusLabel(row.status)" />
              </el-tooltip>
              <StatusTag v-else size="small" :tone="statusTone(row.status)" :label="statusLabel(row.status)" />
            </template>
          </el-table-column>
        </el-table>

        <el-empty
          v-else
          :image-size="56"
          :description="searchKeyword.trim() ? t('common.noMatching', { resource: t('asset.title') }) : t('personHandoff.noAssets')"
        >
          <el-button
            v-if="offboardingMode && !scopeRestricted && activePerson?.is_active && canManagePeople && totalAssignedCount === 0"
            type="warning"
            @click="triggerDisableNow"
          >
            {{ t('personHandoff.disableNow') }}
          </el-button>
        </el-empty>
      </template>
    </div>

    <FormDialogShell
      v-model="showHandoffDialog"
      :title="t('personHandoff.dialogTitle')"
      :description="t('personHandoff.dialogDescription')"
      :error="handoffError"
      size="small"
      :saving="handoffSaving"
      :show-close="!handoffSaving"
      :close-on-click-modal="false"
      :close-on-press-escape="!handoffSaving"
      :close-disabled="handoffSaving"
    >
      <el-form label-position="top" @submit.prevent="submitHandoff">
        <el-form-item :label="t('personHandoff.actionLabel')" required>
          <el-radio-group v-model="handoffAction" :disabled="handoffSaving">
            <el-radio-button value="transfer">{{ t('personHandoff.actionTransfer') }}</el-radio-button>
            <el-radio-button value="return">{{ t('personHandoff.actionReturn') }}</el-radio-button>
          </el-radio-group>
        </el-form-item>

        <el-form-item
          v-if="handoffAction === 'transfer'"
          :label="t('personHandoff.targetPerson')"
          required
        >
          <SearchableSelect
            :model-value="targetPersonId"
            :request="context.request"
            endpoint="/people/"
            :map-option="mapPersonOption"
            :base-query="{ is_active: true }"
            :disabled="handoffSaving"
            :placeholder="t('personHandoff.targetPersonPlaceholder')"
            :aria-label="t('personHandoff.targetPerson')"
            @update:model-value="handleTargetPersonUpdate"
          />
        </el-form-item>

        <el-form-item :label="t('personHandoff.reason')">
          <el-input
            v-model="handoffReason"
            type="textarea"
            :rows="3"
            maxlength="2000"
            show-word-limit
            :disabled="handoffSaving"
            :placeholder="t('personHandoff.reasonPlaceholder')"
          />
        </el-form-item>

        <el-form-item v-if="activePerson?.is_active && canManagePeople">
          <div class="person-assets-drawer__disable-option">
            <el-checkbox v-model="disablePersonAfter" :disabled="handoffSaving">
              {{ t('personHandoff.disableAfterHandoff') }}
            </el-checkbox>
            <p class="form-hint">{{ t('personHandoff.disableAfterHandoffHint') }}</p>
          </div>
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button :disabled="handoffSaving" @click="showHandoffDialog = false">{{ t('common.cancel') }}</el-button>
        <el-button
          type="primary"
          :loading="handoffSaving"
          :disabled="!canSubmitHandoff"
          @click="submitHandoff"
        >
          {{ t('personHandoff.confirmSubmit', { count: handoffTargetIds.length }) }}
        </el-button>
      </template>
    </FormDialogShell>
  </el-drawer>
</template>

<style scoped>
.person-assets-drawer__header {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.person-assets-drawer__title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.person-assets-drawer__title-row strong {
  font-size: var(--font-size-md);
  color: var(--el-text-color-primary);
}

.person-assets-drawer__meta {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.person-assets-drawer__body {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.person-assets-drawer__toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
}

.person-assets-drawer__summary {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--font-size-base);
  font-weight: 600;
  color: var(--el-text-color-primary);
}

.person-assets-drawer__blocked-hint {
  font-size: var(--font-size-xs);
  font-weight: 400;
  color: var(--color-warning, #d97706);
}

.person-assets-drawer__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.person-assets-drawer__search {
  width: 220px;
}

.person-assets-drawer__asset-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.person-assets-drawer__asset-link {
  justify-content: flex-start;
  height: auto;
  padding: 0;
  font-weight: 600;
}

.person-assets-drawer__asset-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.person-assets-drawer__failures {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-md);
  overflow: hidden;
}

.person-assets-drawer__disable-option {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.person-assets-drawer__disable-option .form-hint {
  margin: 0;
}
</style>
