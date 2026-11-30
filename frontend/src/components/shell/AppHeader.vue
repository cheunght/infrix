<script setup lang="ts">
import { ref } from "vue";
import { ArrowDown } from "@element-plus/icons-vue";
import { useI18n } from "vue-i18n";
import LanguageSwitcher from "../LanguageSwitcher.vue";
import NotificationCenter from "../NotificationCenter.vue";
import SearchField from "../SearchField.vue";
import type { Locale } from "../../i18n";
import type { RequestFn } from "../../page-context";
import type { OperationalAlert } from "../../types";

defineProps<{
  pageTitle: string;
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
const globalSearchRef = ref<{ focus: () => void; blur: () => void } | null>(null);
const globalSearchShortcut =
  typeof navigator !== "undefined" && /Mac|iPhone|iPad|iPod/i.test(navigator.platform || navigator.userAgent)
    ? "⌘K"
    : "Ctrl K";

function focusGlobalSearch() {
  globalSearchRef.value?.focus();
}

defineExpose({ focusGlobalSearch });
</script>

<template>
  <el-header class="app-header">
    <div class="page-heading"><h1>{{ pageTitle }}</h1></div>
    <div class="header-tools">
      <SearchField
        v-if="can('assets.view')"
        ref="globalSearchRef"
        class="ep-global-search"
        :model-value="assetLookup"
        :placeholder="t('asset.searchPlaceholder')"
        :aria-label="t('asset.globalSearchLabel')"
        :shortcut="globalSearchShortcut"
        @update:model-value="emit('update:assetLookup', $event)"
        @search="emit('search')"
        @keydown.esc="globalSearchRef?.blur()"
      />
      <NotificationCenter
        v-if="can('dashboard.view')"
        :request="request"
        :can="can"
        :username="username"
        @select="emit('select-notification', $event)"
      />
      <LanguageSwitcher :disabled="localeSaving" @change="emit('change-locale', $event)" />
      <el-dropdown class="user-menu" trigger="click">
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
          <el-dropdown-menu>
            <el-dropdown-item @click="emit('open-profile')">{{ t('auth.profile') }}</el-dropdown-item>
            <el-dropdown-item v-if="authSource !== 'ldap'" @click="emit('open-password')">{{ t('auth.changePassword') }}</el-dropdown-item>
            <el-dropdown-item divided @click="emit('logout')">{{ t('auth.logout') }}</el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </div>
  </el-header>
</template>
