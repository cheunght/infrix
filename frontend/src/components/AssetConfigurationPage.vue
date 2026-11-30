<script setup lang="ts">
import { computed, useId } from "vue";
import { useI18n } from "vue-i18n";
import { useRoute, useRouter } from "vue-router";
import CustomFieldSettingsPage from "./CustomFieldSettingsPage.vue";
import TagSettingsPage from "./TagSettingsPage.vue";
import AssetModelSettingsPage from "./AssetModelSettingsPage.vue";
import DeviceTypeSettingsPage from "./DeviceTypeSettingsPage.vue";
import CustomFieldSetSettingsPage from "./CustomFieldSetSettingsPage.vue";
import PageContainer from "./page/PageContainer.vue";
import PageTabs, { pageTabPanelAttrs, type PageTabItem } from "./page/PageTabs.vue";
import type { AssetConfigSection } from "../router";
import type { PageContext } from "../page-context";

const props = defineProps<{ context: PageContext }>();
const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const panelId = useId();

const activeSection = computed<AssetConfigSection>(() => {
  if (route.query.tab === "models" && props.context.can("settings.view")) return "models";
  if (route.query.tab === "device-types" && props.context.can("settings.view")) return "device-types";
  if (route.query.tab === "fieldsets" && props.context.can("custom_fields.view")) return "fieldsets";
  if (route.query.tab === "tags" && props.context.can("tags.view")) return "tags";
  if (route.query.tab === "custom-fields" && props.context.can("custom_fields.view")) return "custom-fields";
  if (props.context.can("settings.view")) return "models";
  if (props.context.can("custom_fields.view")) return "fieldsets";
  if (props.context.can("tags.view")) return "tags";
  return "models";
});

function canView(section: AssetConfigSection): boolean {
  return props.context.can(
    section === "tags" || section === "device-types" ? (section === "tags" ? "tags.view" : "settings.view") : section === "models" ? "settings.view" : "custom_fields.view",
  );
}

const configTabs = computed<PageTabItem[]>(() => {
  const items: PageTabItem[] = [];
  if (canView("models")) items.push({ value: "models", label: t("nav.assetModels") });
  if (canView("device-types")) items.push({ value: "device-types", label: t("nav.deviceTypes") });
  if (canView("fieldsets")) items.push({ value: "fieldsets", label: t("nav.customFieldSets") });
  if (canView("custom-fields")) items.push({ value: "custom-fields", label: t("nav.customFields") });
  if (canView("tags")) items.push({ value: "tags", label: t("nav.tags") });
  return items;
});

function selectSection(value: string) {
  if (value === activeSection.value) return;
  if (
    value !== "models" &&
    value !== "device-types" &&
    value !== "fieldsets" &&
    value !== "custom-fields" &&
    value !== "tags"
  ) {
    return;
  }
  if (!canView(value)) return;
  void router.push({
    name: "asset-configuration",
    query: { tab: value },
  });
}
</script>

<template>
  <PageContainer :tab-panel="pageTabPanelAttrs(panelId, activeSection)">
    <template v-if="configTabs.length > 1" #subnav>
      <PageTabs
        :model-value="activeSection"
        :items="configTabs"
        :panel-id="panelId"
        @update:model-value="selectSection"
      />
    </template>
    <CustomFieldSettingsPage
      v-if="activeSection === 'custom-fields' && canView('custom-fields')"
      :context="props.context"
    />
    <CustomFieldSetSettingsPage
      v-else-if="activeSection === 'fieldsets' && canView('fieldsets')"
      :context="props.context"
    />
    <TagSettingsPage
      v-else-if="activeSection === 'tags' && canView('tags')"
      :context="props.context"
    />
    <AssetModelSettingsPage
      v-else-if="activeSection === 'models' && canView('models')"
      :context="props.context"
    />
    <DeviceTypeSettingsPage
      v-else-if="activeSection === 'device-types' && canView('device-types')"
      :context="props.context"
    />
  </PageContainer>
</template>
