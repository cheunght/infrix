<script setup lang="ts">
import { Loading, Search } from "@element-plus/icons-vue";
import type { InputInstance } from "element-plus";
import { ref, watch } from "vue";
import { useI18n } from "vue-i18n";

const props = withDefaults(
  defineProps<{
    modelValue: string;
    placeholder?: string;
    disabled?: boolean;
    loading?: boolean;
    ariaLabel?: string;
    shortcut?: string;
  }>(),
  {
    placeholder: "",
    disabled: false,
    loading: false,
    ariaLabel: "",
    shortcut: "",
  },
);
const { t } = useI18n();
const inputRef = ref<InputInstance>();
const showLoading = ref(false);
watch(
  () => props.loading,
  (loading, _previous, onCleanup) => {
    showLoading.value = false;
    if (!loading) return;
    const timer = setTimeout(() => {
      showLoading.value = true;
    }, 150);
    onCleanup(() => clearTimeout(timer));
  },
  { immediate: true },
);

const emit = defineEmits<{
  "update:modelValue": [value: string];
  search: [];
  clear: [];
}>();

function focus() {
  inputRef.value?.focus();
  inputRef.value?.select();
}

function blur() {
  inputRef.value?.blur();
}

defineExpose({ focus, blur });
</script>

<template>
  <el-input
    ref="inputRef"
    class="infrix-search-field"
    :model-value="modelValue"
    :placeholder="props.placeholder || t('common.search')"
    :disabled="disabled"
    :aria-label="props.ariaLabel || t('common.search')"
    :aria-busy="loading"
    clearable
    @update:model-value="emit('update:modelValue', $event)"
    @keyup.enter="emit('search')"
    @clear="() => { emit('clear'); emit('search'); }"
  >
    <template #prefix>
      <button
        type="button"
        class="infrix-search-field__trigger"
        :title="t('common.search')"
        :aria-label="t('common.search')"
        :disabled="disabled || loading"
        tabindex="-1"
        @click="emit('search')"
      >
        <el-icon class="el-input__icon" :class="{ 'is-loading': showLoading }">
          <Loading v-if="showLoading" /><Search v-else />
        </el-icon>
      </button>
    </template>
    <template v-if="props.shortcut && !modelValue" #suffix>
      <kbd class="infrix-search-field__shortcut" aria-hidden="true">{{ props.shortcut }}</kbd>
    </template>
    <template v-else-if="modelValue && !loading" #suffix>
      <button
        type="button"
        class="infrix-search-field__submit"
        :title="t('common.searchEnterHint')"
        :aria-label="t('common.search')"
        :disabled="disabled"
        tabindex="-1"
        @click="emit('search')"
      >
        ↵
      </button>
    </template>
  </el-input>
</template>

<style scoped>
.infrix-search-field__trigger,
.infrix-search-field__submit {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: none;
  background: transparent;
  color: inherit;
  cursor: pointer;
  transition: color 0.15s ease, background-color 0.15s ease;
}

.infrix-search-field__trigger:hover:not(:disabled),
.infrix-search-field__submit:hover:not(:disabled) {
  color: var(--el-color-primary);
}

.infrix-search-field__trigger:disabled,
.infrix-search-field__submit:disabled {
  cursor: default;
}

.infrix-search-field__submit {
  height: 20px;
  min-width: 20px;
  padding: 0 4px;
  border-radius: var(--radius-sm);
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.infrix-search-field__submit:hover:not(:disabled) {
  background: var(--el-fill-color-light);
}
</style>
