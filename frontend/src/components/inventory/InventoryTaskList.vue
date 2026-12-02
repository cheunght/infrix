<script setup lang="ts">
import { useI18n } from "vue-i18n";
import { Delete, Download, VideoPlay, View } from "@element-plus/icons-vue";
import PagedTable from "../PagedTable.vue";
import SearchField from "../SearchField.vue";
import StatusTag from "../StatusTag.vue";
import TableIconButton from "../TableIconButton.vue";
import PageContainer from "../page/PageContainer.vue";
import PageContent from "../page/PageContent.vue";
import PageToolbar from "../page/PageToolbar.vue";
import type { useInventory } from "../../composables/useInventory";
import type { InventoryContext } from "../../page-context";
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
            @search="() => { taskPage = 1; loadTasks(); }"
          />
        </template>
        <template #filters>
          <div class="page-toolbar__filter-group">
            <el-select
              v-model="taskStatus"
              class="toolbar-filter--sm"
              :placeholder="t('inventory.allTaskStatuses')"
              clearable
              @change="() => { taskPage = 1; loadTasks(); }"
            >
              <el-option v-for="item in taskStatusOptions" :key="item.value" :label="item.label" :value="item.value" />
            </el-select>
          </div>
        </template>
        <template v-if="can('inventory.manage')" #primary>
          <el-button
            v-if="can('inventory.manage')"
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
        <el-table-column prop="name" :label="t('inventory.taskName')" min-width="240">
          <template #default="{ row }">
            <el-button link type="primary" class="inventory-task-name" @click.stop="openTask(row)">
              {{ row.name }}
            </el-button>
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.scope')" min-width="220">
          <template #default="{ row }">{{ taskScope(row) }}</template>
        </el-table-column>
        <el-table-column :label="t('common.status')" width="100">
          <template #default="{ row }">
            <StatusTag :tone="statusTone(row.status)" :label="taskStatusLabel(row.status)" />
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.progress')" width="150">
          <template #default="{ row }">
            <div class="inventory-progress-cell" :aria-label="`${t('inventory.checked')} ${row.summary.checked} / ${row.summary.total}`">
              <span>{{ row.summary.checked }} / {{ row.summary.total }}</span>
              <el-progress :percentage="row.summary.completion_rate" :stroke-width="6" :show-text="false" />
            </div>
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.exception')" width="80">
          <template #default="{ row }">
            <StatusTag :tone="row.summary.exceptions > 0 ? 'warning' : 'info'" :label="String(row.summary.exceptions)" />
          </template>
        </el-table-column>
        <el-table-column :label="t('inventory.createdAt')" width="170">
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
