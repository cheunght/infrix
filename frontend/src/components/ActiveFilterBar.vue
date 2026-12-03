<script setup lang="ts">
import { useI18n } from "vue-i18n";

export interface ActiveFilterChip {
  key: string;
  label: string;
}

defineProps<{
  chips: ActiveFilterChip[];
}>();

const emit = defineEmits<{
  remove: [key: string];
  clear: [];
}>();

const { t } = useI18n();
</script>

<template>
  <div v-if="chips.length" class="active-filter-bar" aria-live="polite">
    <span class="active-filter-bar__label">{{ t('asset.activeFilters') }}</span>
    <el-tag
      v-for="chip in chips"
      :key="chip.key"
      closable
      size="small"
      @close="emit('remove', chip.key)"
    >
      {{ chip.label }}
    </el-tag>
    <el-button link type="primary" size="small" @click="emit('clear')">
      {{ t('common.clearFilters') }}
    </el-button>
    <div v-if="$slots.actions" class="active-filter-bar__actions">
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped>
.active-filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  padding: 8px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: var(--radius-md);
  background: var(--el-fill-color-light);
}

.active-filter-bar__label {
  font-size: var(--font-size-xs);
  font-weight: 600;
  color: var(--el-text-color-secondary);
}

.active-filter-bar__actions {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}
</style>
