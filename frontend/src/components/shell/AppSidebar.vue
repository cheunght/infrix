<script setup lang="ts">
import { computed, ref } from "vue";
import type { MenuInstance } from "element-plus";
import {
  Checked,
  Expand,
  Fold,
  House,
  Key,
  Monitor,
  OfficeBuilding,
  Setting,
  Warning,
} from "@element-plus/icons-vue";
import { useI18n } from "vue-i18n";
import { useSidebarKeyboard } from "../../composables/useSidebarKeyboard";
import { useTheme } from "../../composables/useTheme";

const props = defineProps<{
  collapsed: boolean;
  activeMenu: string;
  brandingLogo: string;
  isCustomLogo?: boolean;
  brandingDisplayName: string;
  can: (capability: string) => boolean;
  canUseSystemSettings: (capability: string) => boolean;
}>();

const emit = defineEmits<{
  toggle: [];
  select: [index: string];
  "logo-error": [];
}>();

const { t } = useI18n();
const { isDark } = useTheme();
const sidebarMenu = ref<MenuInstance>();
const collapsedRef = computed(() => props.collapsed);
const activeMenuRef = computed(() => props.activeMenu);

useSidebarKeyboard(sidebarMenu, collapsedRef, activeMenuRef);

function openSubmenu(index: string) {
  sidebarMenu.value?.open(index);
}

defineExpose({ openSubmenu });
</script>

<template>
  <el-aside class="sidebar ep-sidebar">
    <div class="sidebar-brand">
      <div class="sidebar-brand-logos">
        <img
          v-show="!collapsed"
          class="sidebar-wordmark"
          :class="{ 'is-custom-logo': isCustomLogo }"
          :src="brandingLogo"
          :alt="brandingDisplayName"
          @error="emit('logo-error')"
        />
      </div>
      <el-button
        class="ep-sidebar-collapse-button"
        text
        :title="collapsed ? t('common.expandNavigation') : t('common.collapseNavigation')"
        :aria-label="collapsed ? t('common.expandNavigation') : t('common.collapseNavigation')"
        @click="emit('toggle')"
      >
        <el-icon class="header-control-icon">
          <Expand v-if="collapsed" /><Fold v-else />
        </el-icon>
      </el-button>
    </div>
    <el-menu
      ref="sidebarMenu"
      class="ep-sidebar-menu"
      :default-active="activeMenu"
      :unique-opened="true"
      :collapse="collapsed"
      :collapse-transition="false"
      :popper-effect="isDark ? 'dark' : 'light'"
      popper-class="ep-sidebar-popup"
      :popper-offset="12"
      @select="emit('select', $event)"
    >
      <el-menu-item
        v-if="can('dashboard.view')"
        index="dashboard"
        data-sidebar-item="dashboard"
        :aria-label="t('nav.dashboard')"
      >
        <el-icon><House /></el-icon>
        <template #title><span class="sidebar-menu-label">{{ t('nav.dashboard') }}</span></template>
      </el-menu-item>
      <el-sub-menu
        v-if="can('assets.view') || can('custom_fields.view') || can('tags.view') || can('settings.view') || can('spares.view')"
        index="asset-menu"
        id="sidebar-group-asset-menu"
        tabindex="-1"
        popper-class="ep-sidebar-popup ep-sidebar-group-asset-menu"
        :aria-label="t('nav.assets')"
      >
        <template #title><el-icon><Monitor /></el-icon><span>{{ t('nav.assets') }}</span></template>
        <el-menu-item v-if="can('assets.view')" index="asset-list">{{ t('nav.assetList') }}</el-menu-item>
        <el-menu-item v-if="can('spares.view')" index="spares">{{ t('nav.spareParts') }}</el-menu-item>
        <el-menu-item
          v-if="can('custom_fields.view') || can('tags.view') || can('settings.view')"
          index="asset-config"
        >{{ t('nav.assetConfiguration') }}</el-menu-item>
      </el-sub-menu>
      <el-sub-menu
        v-if="can('racks.view')"
        index="racks-menu"
        id="sidebar-group-racks-menu"
        tabindex="-1"
        popper-class="ep-sidebar-popup ep-sidebar-group-racks-menu"
        :aria-label="t('nav.racks')"
      >
        <template #title>
          <el-icon><OfficeBuilding /></el-icon>
          <span>{{ t('nav.racks') }}</span>
        </template>
        <el-menu-item index="racks-locations">{{ t('nav.locations') }}</el-menu-item>
        <el-menu-item index="racks-view">{{ t('nav.rackView') }}</el-menu-item>
      </el-sub-menu>
      <el-menu-item
        v-if="can('licenses.view')"
        index="licenses"
        data-sidebar-item="licenses"
        :aria-label="t('nav.licenses')"
      >
        <el-icon><Key /></el-icon>
        <template #title><span class="sidebar-menu-label">{{ t('nav.licenses') }}</span></template>
      </el-menu-item>
      <el-menu-item
        v-if="can('inventory.view')"
        index="inventory"
        data-sidebar-item="inventory"
        :aria-label="t('nav.inventory')"
      >
        <el-icon><Checked /></el-icon>
        <template #title><span class="sidebar-menu-label">{{ t('nav.inventory') }}</span></template>
      </el-menu-item>
      <el-menu-item
        v-if="can('faults.view') || can('assets.view')"
        index="repairs"
        data-sidebar-item="repairs"
        :aria-label="t('nav.repairs')"
      >
        <el-icon><Warning /></el-icon>
        <template #title><span class="sidebar-menu-label">{{ t('nav.repairs') }}</span></template>
      </el-menu-item>
      <el-sub-menu
        v-if="can('settings.view') || can('organization.manage') || can('settings.manage') || can('audit.view') || can('system.reset')"
        index="settings"
        id="sidebar-group-settings"
        tabindex="-1"
        popper-class="ep-sidebar-popup ep-sidebar-group-settings"
        :aria-label="t('nav.settings')"
      >
        <template #title>
          <el-icon><Setting /></el-icon><span>{{ t('nav.settings') }}</span>
        </template>
        <el-menu-item v-if="canUseSystemSettings('settings.view')" index="settings-system">{{ t('nav.system') }}</el-menu-item>
        <el-menu-item v-if="can('organization.manage') || can('settings.manage') || can('settings.view')" index="settings-organization">{{ t('nav.organization') }}</el-menu-item>
        <el-menu-item v-if="can('settings.view')" index="settings-dictionaries">{{ t('nav.dictionaries') }}</el-menu-item>
        <el-menu-item v-if="can('audit.view')" index="settings-audit">{{ t('nav.audit') }}</el-menu-item>
        <el-menu-item v-if="can('settings.view') || can('system.reset')" index="settings-maintenance">{{ t('nav.maintenance') }}</el-menu-item>
      </el-sub-menu>
    </el-menu>
  </el-aside>
</template>
