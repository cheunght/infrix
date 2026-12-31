import { defineComponent, h, type Component } from "vue";
import { createWebHistory, createRouter, type RouteLocationRaw, type RouteRecordRaw } from "vue-router";
import type { Page } from "./types";
import {
  ensureElementPlusComponents,
  type ElementPlusComponentName,
} from "./element-plus-components";

export type SettingsSection =
  | "system"
  | "dictionaries"
  | "organization"
  | "audit"
  | "custom-fields"
  | "tags"
  | "maintenance";
export type AssetConfigSection = "models" | "device-types" | "fieldsets" | "custom-fields" | "tags";
export type OrganizationTab = "users" | "roles" | "ldap" | "departments" | "people";
export type SystemSettingsTab = "general" | "security" | "smtp" | "notifications" | "delivery" | "branding";
export type MaintenanceTab = "operations" | "backup" | "reset";

export type RackSection = "locations" | "view";
export type LocationTypeFilter = "" | "data-center" | "room";
export type LocationStatusFilter = "" | "active" | "inactive";

// AppSession.vue owns the shell and page data context; routed records select the page
// component while their meta remains the source of truth for navigation state.
const RoutePlaceholder = defineComponent({
  name: "RoutePlaceholder",
  setup() {
    return () => h("span");
  },
});

const lazyPage = (
  loader: () => Promise<Component>,
  elementComponents: readonly ElementPlusComponentName[],
) => async () => {
  await ensureElementPlusComponents(elementComponents);
  return loader();
};

const pageComponents: Partial<Record<Page, () => Promise<Component>>> = {
  dashboard: lazyPage(() => import("./components/DashboardPage.vue"), [
    "ElCard",
    "ElEmpty",
    "ElSkeleton",
    "ElTag",
  ]),
  ledger: lazyPage(() => import("./components/AssetLedgerPage.vue"), [
    "ElButtonGroup",
    "ElRadioGroup",
    "ElRadioButton",
    "ElCard",
    "ElCheckbox",
    "ElDatePicker",
    "ElDialog",
    "ElDrawer",
    "ElEmpty",
    "ElForm",
    "ElFormItem",
    "ElAlert",
    "ElOption",
    "ElPagination",
    "ElPopover",
    "ElRadio",
    "ElRadioButton",
    "ElRadioGroup",
    "ElSelect",
    "ElSkeleton",
    "ElSwitch",
    "ElTable",
    "ElTableColumn",
    "ElTag",
    "ElTooltip",
  ]),
  "asset-config": lazyPage(() => import("./components/AssetConfigurationPage.vue"), [
    "ElRadioGroup",
    "ElRadioButton",
    "ElAlert",
    "ElCard",
    "ElCheckbox",
    "ElColorPicker",
    "ElDatePicker",
    "ElDialog",
    "ElDrawer",
    "ElForm",
    "ElFormItem",
    "ElEmpty",
    "ElInputNumber",
    "ElOption",
    "ElPagination",
    "ElSelect",
    "ElSkeleton",
    "ElSwitch",
    "ElTable",
    "ElTableColumn",
    "ElTag",
    "ElTooltip",
  ]),
  racks: lazyPage(() => import("./components/RackViewPage.vue"), [
    "ElCard",
    "ElCheckbox",
    "ElCollapse",
    "ElCollapseItem",
    "ElTimeline",
    "ElTimelineItem",
    "ElUpload",
    "ElDescriptions",
    "ElDescriptionsItem",
    "ElDialog",
    "ElDrawer",
    "ElEmpty",
    "ElInputNumber",
    "ElOption",
    "ElPagination",
    "ElProgress",
    "ElRadio",
    "ElRadioButton",
    "ElRadioGroup",
    "ElSelect",
    "ElSkeleton",
    "ElTable",
    "ElTableColumn",
    "ElTag",
    "ElTooltip",
  ]),
  repairs: lazyPage(() => import("./components/RepairPage.vue"), [
    "ElAlert",
    "ElButtonGroup",
    "ElCard",
    "ElCheckbox",
    "ElColorPicker",
    "ElDatePicker",
    "ElDescriptions",
    "ElDescriptionsItem",
    "ElDialog",
    "ElDrawer",
    "ElEmpty",
    "ElForm",
    "ElFormItem",
    "ElInputNumber",
    "ElOption",
    "ElPagination",
    "ElProgress",
    "ElRadio",
    "ElRadioButton",
    "ElRadioGroup",
    "ElSelect",
    "ElSkeleton",
    "ElSwitch",
    "ElTabPane",
    "ElTable",
    "ElTableColumn",
    "ElTabs",
    "ElTag",
    "ElTooltip",
  ]),
  licenses: lazyPage(() => import("./components/LicensePage.vue"), [
    "ElCard",
    "ElEmpty",
    "ElDrawer",
    "ElOption",
    "ElPagination",
    "ElProgress",
    "ElSelect",
    "ElSkeleton",
    "ElTable",
    "ElTableColumn",
    "ElTag",
    "ElTooltip",
  ]),
  spares: lazyPage(() => import("./components/SparePartPage.vue"), [
    "ElCard",
    "ElDatePicker",
    "ElDialog",
    "ElDrawer",
    "ElEmpty",
    "ElInputNumber",
    "ElOption",
    "ElPagination",
    "ElSelect",
    "ElSkeleton",
    "ElTable",
    "ElTableColumn",
    "ElTag",
    "ElTooltip",
  ]),
  inventory: lazyPage(() => import("./components/InventoryPage.vue"), [
    "ElCheckbox",
    "ElCard",
    "ElDatePicker",
    "ElDialog",
    "ElDrawer",
    "ElEmpty",
    "ElInputNumber",
    "ElPagination",
    "ElPopover",
    "ElProgress",
    "ElSelect",
    "ElOption",
    "ElSkeleton",
    "ElTable",
    "ElTableColumn",
    "ElTag",
    "ElTooltip",
  ]),
  settings: lazyPage(() => import("./components/SettingsPage.vue"), [
    "ElRadioGroup",
    "ElRadioButton",
    "ElCard",
    "ElCheckbox",
    "ElCollapse",
    "ElCollapseItem",
    "ElDatePicker",
    "ElDescriptions",
    "ElDescriptionsItem",
    "ElDialog",
    "ElDivider",
    "ElDrawer",
    "ElEmpty",
    "ElForm",
    "ElFormItem",
    "ElInput",
    "ElInputNumber",
    "ElOption",
    "ElPagination",
    "ElSelect",
    "ElSkeleton",
    "ElSwitch",
    "ElTabPane",
    "ElTable",
    "ElTableColumn",
    "ElTabs",
    "ElUpload",
    "ElTag",
    "ElText",
    "ElTooltip",
  ]),
  "mobile-asset-scan": lazyPage(() => import("./components/MobileAssetScanPage.vue"), [
    "ElAlert",
    "ElDialog",
    "ElEmpty",
    "ElForm",
    "ElFormItem",
    "ElRadio",
    "ElRadioGroup",
    "ElSkeleton",
    "ElTabPane",
    "ElTabs",
    "ElTag",
  ]),
};

declare module "vue-router" {
  interface RouteMeta {
    page?: Page;
    title?: string;
    titleKey?: string;
    settingsSection?: SettingsSection;
    assetConfigSection?: AssetConfigSection;
    rackSection?: RackSection;
    standaloneMobile?: boolean;
  }
}

const locationManagementComponent = lazyPage(
  () => import("./components/LocationManagementPage.vue"),
  [
    "ElButtonGroup",
    "ElEmpty",
    "ElOption",
    "ElSelect",
    "ElSkeleton",
    "ElTable",
    "ElTableColumn",
    "ElTag",
    "ElTooltip",
  ],
);

const pageRoute = (
  path: string,
  name: string,
  page: Page,
  titleKey: string,
  extraMeta: Record<string, unknown> = {},
  componentOverride?: RouteRecordRaw["component"],
): RouteRecordRaw => ({
  path,
  name,
  component: componentOverride || pageComponents[page] || RoutePlaceholder,
  meta: { page, titleKey, ...extraMeta },
});

export const routes: RouteRecordRaw[] = [
  pageRoute("/", "dashboard", "dashboard", "nav.dashboard"),
  pageRoute("/assets", "assets", "ledger", "asset.title"),
  pageRoute(
    "/m/assets/:id",
    "mobile-asset-scan",
    "mobile-asset-scan",
    "mobileScan.title",
    { standaloneMobile: true },
  ),
  {
    path: "/racks",
    name: "racks",
    redirect: { name: "racks-locations" },
  },
  pageRoute(
    "/racks/locations",
    "racks-locations",
    "racks",
    "nav.locations",
    { rackSection: "locations" },
    locationManagementComponent,
  ),
  pageRoute(
    "/racks/view",
    "racks-view",
    "racks",
    "nav.rackView",
    { rackSection: "view" },
  ),
  pageRoute("/licenses", "licenses", "licenses", "license.title"),
  pageRoute("/inventory", "inventory", "inventory", "inventory.title"),
  pageRoute("/repairs", "repairs", "repairs", "nav.repairs"),
  pageRoute("/spares", "spares", "spares", "spare.title"),
  pageRoute(
    "/assets/configuration",
    "asset-configuration",
    "asset-config",
    "nav.assetConfiguration",
    { assetConfigSection: "custom-fields" },
  ),
  {
    path: "/settings",
    name: "settings",
    redirect: { name: "settings-system" },
  },
  pageRoute(
    "/settings/system",
    "settings-system",
    "settings",
    "nav.system",
    { settingsSection: "system" },
  ),
  pageRoute(
    "/settings/dictionaries",
    "settings-dictionaries",
    "settings",
    "nav.dictionaries",
    { settingsSection: "dictionaries" },
  ),
  pageRoute(
    "/settings/organization",
    "settings-organization",
    "settings",
    "nav.organization",
    { settingsSection: "organization" },
  ),
  pageRoute(
    "/settings/audit",
    "settings-audit",
    "settings",
    "nav.audit",
    { settingsSection: "audit" },
  ),
  pageRoute(
    "/settings/maintenance",
    "settings-maintenance",
    "settings",
    "nav.maintenance",
    { settingsSection: "maintenance" },
  ),
  {
    path: "/:pathMatch(.*)*",
    redirect: { name: "dashboard" },
  },
];

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ left: 0, top: 0 }),
});

export function routeForPage(
  page: Page,
  options: {
    settingsSection?: SettingsSection;
    organizationTab?: OrganizationTab;
    systemSettingsTab?: SystemSettingsTab;
    maintenanceTab?: MaintenanceTab;
    assetConfigSection?: AssetConfigSection;
    rackSection?: RackSection;
    standaloneMobile?: boolean;
  } = {},
): RouteLocationRaw {
  if (page === "ledger") return { name: "assets" };
  if (page === "asset-config") {
    return {
      name: "asset-configuration",
      query: { tab: options.assetConfigSection || "custom-fields" },
    };
  }
  if (page === "racks") {
    return {
      name: options.rackSection === "view"
        ? "racks-view"
        : "racks-locations",
    };
  }
  if (page === "settings") {
    const section = options.settingsSection || "system";
    if (section === "custom-fields" || section === "tags") {
      return routeForPage("asset-config", { assetConfigSection: section });
    }
    if (section === "organization" && options.organizationTab && options.organizationTab !== "users") {
      return { name: `settings-${section}`, query: { tab: options.organizationTab } };
    }
    if (section === "maintenance" && options.maintenanceTab && options.maintenanceTab !== "operations") {
      return { name: `settings-${section}`, query: { tab: options.maintenanceTab } };
    }
    if (section === "system" && options.systemSettingsTab && options.systemSettingsTab !== "general") {
      return { name: `settings-${section}`, query: { tab: options.systemSettingsTab } };
    }
    return { name: `settings-${section}` };
  }
  if (page === "placeholder") return { name: "dashboard" };
  return { name: page };
}
