<script setup lang="ts">
import { computed } from "vue";
import { useI18n } from "vue-i18n";
import { Delete, Download, VideoPlay, View } from "@element-plus/icons-vue";
import ActiveFilterBar, { type ActiveFilterChip } from "../ActiveFilterBar.vue";
import PagedTable from "../PagedTable.vue";
import SearchField from "../SearchField.vue";
import StatusTag from "../StatusTag.vue";
import TableIconButton from "../TableIconButton.vue";
import PageContainer from "../page/PageContainer.vue";
import PageContent from "../page/PageContent.vue";
import PageToolbar from "../page/PageToolbar.vue";
import type { useInventory } from "../../composables/useInventory";
import type { InventoryContext } from "../../page-context";
import type { InventoryTask } from "../../types";
import { statusTone } from "../../status";

type InventoryState = ReturnType<typeof useInventory>;

const props = defineProps<{
  context: InventoryContext;
  inventory: InventoryState;
}>();

const { t } = useI18n();
const can = props.context.can;

const {
  taskListLoading,
  taskListError,
  taskCreating,
  taskDeletingId,
  tasks,
  taskCount,
  taskPage,
  taskPageSize,
  taskSearch,
  taskStatus,
  taskHasFilters,
  taskStatusOptions,
  taskStatusLabel,
  formatDateTime,
  taskScope,
  loadTasks,
  openTask,
  openNewTask,
  deleteTask,
  exportTask,
  exportingTaskId,
  changeTaskPage,
  changeTaskPageSize,
  resetTaskFilters,
} = props.inventory;

const activeTaskFilterChips = computed<ActiveFilterChip[]>(() => {
  const chips: ActiveFilterChip[] = [];
  if (taskStatus.value) {
    chips.push({
      key: "status",
      label: `${t("common.status")}: ${taskStatusLabel(taskStatus.value)}`,
    });
  }
  return chips;
});

function removeTaskFilterChip(key: string) {
  if (key === "status") {
    taskStatus.value = "";
    taskPage.value = 1;
    void loadTasks();
  }
}

function isTaskOverdue(row: InventoryTask): boolean {
  if (row.status !== "in_progress" || !row.end_at) return false;
  const endMs = Date.parse(row.end_at);
  return Number.isFinite(endMs) && endMs < Date.now();
}

function completionPercent(row: InventoryTask): number {
  return Math.min(100, Math.max(0, Math.round(Number(row.summary.completion_rate || 0))));
}
</script>

<template>
  <PageContainer>
    <template #toolbar>
      <PageToolbar>
        <template #search>
          <SearchField
            v-model="taskSearch"
            :placeholder="t('inventory.taskListSearchPlaceholder')"
            :aria-label="t('inventory.taskListSearchPlaceholder')"
            :loading="taskListLoading"
            @search="() => { taskPage = 1; loadTasks(); }"
          />
        </template>
        <template #filters>
          <div class="page-toolbar__filter-group">
            <el-select
              v-model="taskStatus"
              class="toolbar-filter--sm"
              :placeholder="t('inventory.allTaskStatuses')"
              :aria-label="t('common.status')"
              clearable
              @change="() => { taskPage = 1; loadTasks(); }"
            >
              <el-option v-for="item in taskStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </div>
        </template>
        <template v-if="can('inventory.manage')" #primary>
          <el-button
            class="page-primary-action"
            type="primary"
            :loading="taskCreating"
            :disabled="taskCreating"
            @click="openNewTask"
          >
            {{ t('inventory.addTask') }}
          </el-button>
        </template>
      </PageToolbar>
    </template>
    <PageContent surface>
      <ActiveFilterBar
        :chips="activeTaskFilterChips"
        @remove="removeTaskFilterChip"
        @clear="resetTaskFilters"
      />
      <el-alert v-if="taskListError" :title="taskListError" type="error" show-icon :closable="false" class="inventory-alert" />
      <div v-if="taskListError" class="inventory-retry-row">
        <el-button link type="primary" @click="() => loadTasks()">{{ t('inventory.retryTasks') }}</el-button>
      </div>
      <el-table v-loading="taskListLoading" :aria-busy="taskListLoading" :data="tasks" table-layout="fixed">
        <template #empty>
          <span v-if="taskListLoading">{{ t('common.loadingData') }}</span>
          <el-empty v-else-if="!taskListError" :image-size="56" :description="taskHasFilters ? t('inventory.noMatchingTasks') : t('inventory.noTasks')">
            <el-button v-if="taskHasFilters" link type="primary" @click="resetTaskFilters">{{ t('common.clearFilters') }}</el-button>
            <el-button v-else-if="can('inventory.manage')" type="primary" size="small" :loading="taskCreating" @click="openNewTask">{{ t('inventory.addTask') }}</el-button>
          </el-empty>
          <span v-else />
        </template>
        <el-table-column prop="name" :label="t('inventory.taskName')" min-width="250">
          <template #default="{ row }">
            <div class="inventory-task-identity">
              <div class="inventory-task-identity__top">
                <el-button link type="primary" class="inventory-task-name" @click.stop="openTask(row)">
                  {{ row.name }}
                </el-button>
                <StatusTag v-if="isTaskOverdue(row)" size="small" tone="danger" :label="t('inventory.taskOverdue')" />
              </div>
              <div class="inventory-task-identity__meta">
                <span>{{ t('inventory.inspector') }}: {{ row.inspector_name || t('common.notAvailable') }}</span>
                <template v-if="row.end_at">
                  <span aria-hidden="true">·</span>
                  <span :class="{ 'is-overdue': isTaskOverdue(row) }">{{ t('inventory.endTime') }} {{ formatDateTime(row.end_at) }}</span>
                </template>
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.scope')" min-width="190" show-overflow-tooltip>
          <template #default="{ row }">{{ taskScope(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('common.status')" width="100" align="center">
          <template #default="{ row }">
            <StatusTag :tone="statusTone(row.status)" :label="taskStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.progress')" width="168">
          <template #default="{ row }">
            <div class="inventory-progress-cell" :aria-label="`${t('inventory.checked')} ${row.summary.checked} / ${row.summary.total}`">
              <div class="inventory-progress-cell__top">
                <span>{{ row.summary.checked }} / {{ row.summary.total }}</span>
                <strong>{{ completionPercent(row) }}%</strong>
              </div>
              <div class="inventory-progress-bar" aria-hidden="true">
                <span
                  class="inventory-progress-bar__fill"
                  :class="{ 'is-complete': completionPercent(row) >= 100 }"
                  :style="{ width: `${completionPercent(row)}%` }"
                />
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.exception')" width="104" align="center">
          <template #default="{ row }">
            <div class="inventory-exception-cell">
              <StatusTag
                v-if="row.summary.exceptions > 0"
                size="small"
                :tone="row.summary.resolution_pending > 0 ? 'warning' : 'info'"
                :label="String(row.summary.exceptions)"
              />
              <span v-else class="inventory-exception-zero">0</span>
              <small v-if="row.summary.resolution_pending > 0" class="inventory-exception-pending">
                {{ t('inventory.unresolvedExceptions', { count: row.summary.resolution_pending }) }}
              </small>
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.createdAt')" width="156">
          <template #default="{ row }">{{ formatDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column :label="t('common.operation')" fixed="right" width="116">
          <template #default="{ row }">
            <div class="ep-table-actions">
              <el-button-group>
                <TableIconButton
                  v-if="row.status === 'in_progress' && can('inventory.manage')"
                  :icon="VideoPlay"
                  :label="t('inventory.continue')"
                  type="primary"
                  @click="openTask(row)"
                />
                <TableIconButton
                  v-else-if="row.status === 'completed' && can('inventory.view')"
                  :icon="View"
                  :label="t('inventory.resultView')"
                  type="primary"
                  @click="openTask(row)"
                />
                <TableIconButton
                  v-if="can('inventory.export')"
                  :icon="Download"
                  :label="t('common.export')"
                  :loading="exportingTaskId === row.id"
                  :disabled="exportingTaskId !== null || taskDeletingId !== null"
                  @click="exportTask(row)"
                />
                <TableIconButton
                  v-if="can('inventory.manage') && row.can_delete"
                  :icon="Delete"
                  :label="t('common.delete')"
                  type="danger"
                  :loading="taskDeletingId === row.id"
                  :disabled="exportingTaskId !== null || taskDeletingId !== null"
                  @click="deleteTask(row)"
                />
              </el-button-group>
            </div>
          </template>
        </el-table-column>
      </el-table>
      <PagedTable
        v-model:current-page="taskPage"
        v-model:page-size="taskPageSize"
        :total="taskCount"
        :page-sizes="[20, 50, 100]"
        @update:current-page="changeTaskPage"
        @update:page-size="changeTaskPageSize"
      />
    </PageContent>
  </PageContainer>
</template>

<style scoped>
.inventory-task-identity {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.inventory-task-identity__top {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.inventory-task-name {
  justify-content: flex-start;
  height: auto;
  padding: 0;
  font-weight: 600;
  text-align: left;
}

.inventory-task-name :deep(span) {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.inventory-task-identity__meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
  line-height: 17px;
}

.inventory-task-identity__meta .is-overdue {
  color: var(--el-color-danger);
  font-weight: 500;
}

.inventory-progress-cell {
  display: grid;
  gap: 5px;
  min-width: 0;
}

.inventory-progress-cell__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--font-size-xs);
  font-variant-numeric: tabular-nums;
  line-height: 18px;
}

.inventory-progress-cell__top span {
  color: var(--el-text-color-secondary);
}

.inventory-progress-cell__top strong {
  color: var(--el-text-color-primary);
  font-weight: 600;
}

.inventory-progress-bar {
  height: 5px;
  overflow: hidden;
  border-radius: 999px;
  background: var(--el-border-color-lighter);
}

.inventory-progress-bar__fill {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--el-color-primary);
  transition: width 0.2s ease;
}

.inventory-progress-bar__fill.is-complete {
  background: var(--el-color-success);
}

.inventory-exception-cell {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
}

.inventory-exception-zero {
  color: var(--el-text-color-placeholder);
  font-variant-numeric: tabular-nums;
}

.inventory-exception-pending {
  color: var(--el-color-warning);
  font-size: 11px;
  line-height: 15px;
  white-space: nowrap;
}
</style>
