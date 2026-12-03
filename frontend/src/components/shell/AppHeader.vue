<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { ArrowDown, Clock, Close, Lock, Moon, Sunny, SwitchButton, User } from "@element-plus/icons-vue";
import { useI18n } from "vue-i18n";
import { useTheme } from "../../composables/useTheme";
import LanguageSwitcher from "../LanguageSwitcher.vue";
import NotificationCenter from "../NotificationCenter.vue";
import SearchField from "../SearchField.vue";
import type { Locale } from "../../i18n";
import type { RequestFn } from "../../page-context";
import type { OperationalAlert } from "../../types";

const HISTORY_STORAGE_KEY = "infrix.global-search-history.v1";
const MAX_HISTORY_ITEMS = 6;

const props = defineProps<{
  pageTitle: string;
  parentTitle?: string;
  assetLookup: string;
  request: RequestFn;
  can: (capability: string) => boolean;
  username: string;
  userName: string;
  userInitials: string;
  authSource: "local" | "ldap";
  localeSaving: boolean;
}>();

const emit = defineEmits<{
  "update:assetLookup": [value: string];
  search: [];
  "select-notification": [alert: OperationalAlert];
  "change-locale": [locale: Locale];
  "open-profile": [];
  "open-password": [];
  logout: [];
}>();

const { t } = useI18n();
const { isDark, toggleTheme } = useTheme();
const globalSearchRef = ref<{ focus: () => void; blur: () => void } | null>(null);
const searchDropdownOpen = ref(false);
const recentSearches = ref<string[]>([]);

const historyStorageKey = computed(() =>
  props.username ? `${HISTORY_STORAGE_KEY}:${props.username}` : HISTORY_STORAGE_KEY,
);

const globalSearchShortcut =
  typeof navigator !== "undefined" && /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent)
    ? "⌘K"
    : "Ctrl K";

function loadRecentSearches(storageKey: string): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(storageKey);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is string => typeof item === "string" && item.trim().length > 0).slice(0, MAX_HISTORY_ITEMS);
  } catch {
    return [];
  }
}

watch(
  historyStorageKey,
  (key) => {
    recentSearches.value = loadRecentSearches(key);
  },
  { immediate: true },
);

function persistRecentSearches(items: string[]) {
  recentSearches.value = items;
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(historyStorageKey.value, JSON.stringify(items));
  } catch {
    // Ignore storage errors.
  }
}

function recordSearch(term: string) {
  const cleaned = term.trim();
  if (!cleaned) return;
  const next = [cleaned, ...recentSearches.value.filter((item) => item !== cleaned)].slice(0, MAX_HISTORY_ITEMS);
  persistRecentSearches(next);
}

const filteredHistory = computed(() => {
  const kw = props.assetLookup.trim().toLowerCase();
  if (!kw) return recentSearches.value;
  return recentSearches.value.filter((item) => item.toLowerCase().includes(kw) && item.toLowerCase() !== kw);
});

const showHistoryDropdown = computed(() => searchDropdownOpen.value && filteredHistory.value.length > 0);

function handleSearchSubmit() {
  recordSearch(props.assetLookup);
  searchDropdownOpen.value = false;
  emit("search");
}

function selectHistoryItem(term: string) {
  emit("update:assetLookup", term);
  recordSearch(term);
  searchDropdownOpen.value = false;
  emit("search");
}

function removeHistoryItem(term: string) {
  persistRecentSearches(recentSearches.value.filter((item) => item !== term));
}

function clearHistory() {
  persistRecentSearches([]);
  searchDropdownOpen.value = false;
}

function handleSearchFocusOut(event: FocusEvent) {
  const nextTarget = event.relatedTarget as Node | null;
  const container = event.currentTarget as HTMLElement | null;
  if (container && nextTarget && container.contains(nextTarget)) return;
  searchDropdownOpen.value = false;
}

function handleEscape() {
  searchDropdownOpen.value = false;
  globalSearchRef.value?.blur();
}

function focusGlobalSearch() {
  globalSearchRef.value?.focus();
}

defineExpose({ focusGlobalSearch });
</script>

<template>
  <el-header class="app-header">
    <nav class="page-heading" :aria-label="pageTitle">
      <template v-if="parentTitle && parentTitle !== pageTitle">
        <span class="page-heading__parent">{{ parentTitle }}</span>
        <span class="page-heading__sep" aria-hidden="true">/</span>
      </template>
      <h1>{{ pageTitle }}</h1>
    </nav>
    <div class="header-tools">
      <div
        v-if="can('assets.view')"
        class="header-search-wrap"
        @focusin="searchDropdownOpen = true"
        @focusout="handleSearchFocusOut"
      >
        <SearchField
          ref="globalSearchRef"
          class="ep-global-search"
          :model-value="assetLookup"
          :placeholder="t('asset.searchPlaceholder')"
          :aria-label="t('asset.globalSearchLabel')"
          :shortcut="globalSearchShortcut"
          @update:model-value="emit('update:assetLookup', $event)"
          @search="handleSearchSubmit"
          @keydown.esc="handleEscape"
        />
        <div v-if="showHistoryDropdown" class="header-search-history" role="listbox" :aria-label="t('common.recentSearches')">
          <div class="header-search-history__header">
            <span>{{ t('common.recentSearches') }}</span>
            <button type="button" class="header-search-history__clear" @mousedown.prevent="clearHistory">
              {{ t('common.clear') }}
            </button>
          </div>
          <div
            v-for="item in filteredHistory"
            :key="item"
            class="header-search-history__item"
            role="option"
            @mousedown.prevent="selectHistoryItem(item)"
          >
            <el-icon class="header-search-history__icon" aria-hidden="true"><Clock /></el-icon>
            <span class="header-search-history__text">{{ item }}</span>
            <button
              type="button"
              class="header-search-history__remove"
              :aria-label="t('common.delete')"
              @mousedown.prevent.stop="removeHistoryItem(item)"
            >
              <el-icon><Close /></el-icon>
            </button>
          </div>
        </div>
      </div>
      <div class="header-utility-group">
        <NotificationCenter
          v-if="can('dashboard.view')"
          :request="request"
          :can="can"
          :username="username"
          @select="emit('select-notification', $event)"
        />
        <el-tooltip :content="isDark ? t('common.switchToLight') : t('common.switchToDark')" placement="bottom">
          <el-button
            class="language-switcher__trigger"
            text
            :aria-label="isDark ? t('common.switchToLight') : t('common.switchToDark')"
            @click="toggleTheme"
          >
            <el-icon class="header-control-icon" aria-hidden="true">
              <Sunny v-if="isDark" />
              <Moon v-else />
            </el-icon>
          </el-button>
        </el-tooltip>
        <LanguageSwitcher :disabled="localeSaving" @change="emit('change-locale', $event)" />
      </div>
      <span class="header-divider" aria-hidden="true"></span>
      <el-dropdown class="user-menu" trigger="click" placement="bottom-end">
        <el-button
          class="user-menu__trigger"
          text
          :aria-label="userName || t('common.currentUser')"
          :title="userName || t('common.currentUser')"
        >
          <span class="user-menu__content">
            <span class="user-menu__avatar" aria-hidden="true">{{ userInitials }}</span>
            <span class="user-menu__identity">
              <span class="user-menu__name">{{ userName || t('common.currentUser') }}</span>
            </span>
            <el-icon class="user-menu__chevron" aria-hidden="true"><ArrowDown /></el-icon>
          </span>
        </el-button>
        <template #dropdown>
          <el-dropdown-menu class="user-menu__dropdown">
            <div class="user-menu__dropdown-header">
              <strong>{{ userName || t('common.currentUser') }}</strong>
              <span v-if="username">@{{ username }} · {{ authSource === 'ldap' ? 'LDAP' : t('auth.localAccount') }}</span>
            </div>
            <el-dropdown-item :icon="User" @click="emit('open-profile')">{{ t('auth.profile') }}</el-dropdown-item>
            <el-dropdown-item v-if="authSource !== 'ldap'" :icon="Lock" @click="emit('open-password')">{{ t('auth.changePassword') }}</el-dropdown-item>
            <el-dropdown-item divided :icon="SwitchButton" @click="emit('logout')">{{ t('auth.logout') }}</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </el-header>
</template>

<style scoped>
.page-heading {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.page-heading__parent {
  min-width: 0;
  max-width: 140px;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: var(--font-size-xs);
  font-weight: 500;
  color: var(--el-text-color-secondary);
  white-space: nowrap;
}

.page-heading__sep {
  font-size: var(--font-size-xs);
  color: var(--el-text-color-placeholder);
  user-select: none;
}

.header-utility-group {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.header-divider {
  width: 1px;
  height: 20px;
  flex: 0 0 1px;
  background: var(--el-border-color-lighter);
}

:global(.user-menu__dropdown-header) {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 180px;
  padding: 8px 14px 10px;
  margin-bottom: 4px;
  border-bottom: 1px solid var(--el-border-color-lighter);
}

:global(.user-menu__dropdown-header strong) {
  color: var(--el-text-color-primary);
  font-size: var(--font-size-base);
  font-weight: 600;
  line-height: 20px;
}

:global(.user-menu__dropdown-header span) {
  color: var(--el-text-color-secondary);
  font-size: var(--font-size-xs);
  line-height: 16px;
}

.header-search-wrap {
  position: relative;
}

.header-search-history {
  position: absolute;
  top: calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 2000;
  padding: 6px;
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--radius-md);
  background: var(--el-bg-color-overlay);
  box-shadow: var(--el-box-shadow-light);
}

.header-search-history__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 8px 6px;
  font-size: var(--font-size-xs);
  color: var(--el-text-color-secondary);
}

.header-search-history__clear {
  border: none;
  background: transparent;
  padding: 0;
  font-size: var(--font-size-xs);
  color: var(--el-color-primary);
  cursor: pointer;
}

.header-search-history__item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: var(--radius-sm);
  font-size: var(--font-size-xs);
  color: var(--el-text-color-primary);
  cursor: pointer;
  transition: background-color 0.12s ease;
}

.header-search-history__item:hover {
  background: var(--el-fill-color-light);
}

.header-search-history__icon {
  color: var(--el-text-color-placeholder);
  flex-shrink: 0;
}

.header-search-history__text {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.header-search-history__remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: transparent;
  padding: 2px;
  color: var(--el-text-color-placeholder);
  cursor: pointer;
  border-radius: var(--radius-sm);
}

.header-search-history__remove:hover {
  color: var(--el-text-color-primary);
  background: var(--el-fill-color);
}
</style>
