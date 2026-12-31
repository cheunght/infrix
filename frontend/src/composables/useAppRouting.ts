import { computed, nextTick, type Ref } from "vue";
import type { LocationQuery, RouteLocationNormalizedLoaded, RouteLocationRaw, Router } from "vue-router";
import {
  routeForPage,
  type AssetConfigSection,
  type LocationStatusFilter,
  type LocationTypeFilter,
  type OrganizationTab,
  type RackSection,
  type SettingsSection,
  type SystemSettingsTab,
} from "../router";
import type { OperationalAlert, Page } from "../types";

export const APP_NAV_ITEMS = [
  { labelKey: "nav.dashboard", icon: "⌂", iconIndex: 0, page: "dashboard" as Page },
  { labelKey: "nav.assets", icon: "▤", iconIndex: 1, page: "ledger" as Page },
  { labelKey: "nav.racks", icon: "▦", iconIndex: 2, page: "racks" as Page },
  { labelKey: "nav.licenses", icon: "▣", iconIndex: 6, page: "licenses" as Page },
  { labelKey: "nav.inventory", icon: "✓", iconIndex: 5, page: "inventory" as Page },
  { labelKey: "nav.repairs", icon: "⚒", iconIndex: 4, page: "repairs" as Page },
  {
    labelKey: "nav.settings",
    icon: "⚙",
    iconIndex: 9,
    page: "settings" as Page,
    children: [
      { labelKey: "nav.system", section: "system" as const },
      { labelKey: "nav.organization", section: "organization" as const },
      { labelKey: "nav.dictionaries", section: "dictionaries" as const },
      { labelKey: "nav.audit", section: "audit" as const },
      { labelKey: "nav.maintenance", section: "maintenance" as const },
    ],
  },
  { labelKey: "nav.spareParts", icon: "", iconIndex: 0, page: "spares" as Page },
];

export type AppNavItem = (typeof APP_NAV_ITEMS)[number];

export interface UseAppRoutingOptions {
  route: RouteLocationNormalizedLoaded;
  router: Router;
  t: (key: string) => string;
  authenticated: Ref<boolean>;
  accessDenied: Ref<boolean>;
  pageError: Ref<string>;
  page: Ref<Page>;
  placeholderTitle: Ref<string>;
  settingsSection: Ref<SettingsSection>;
  organizationTab: Ref<OrganizationTab>;
  systemSettingsTab: Ref<SystemSettingsTab>;
  inventoryTaskId: Ref<number | null>;
  assetConfigSection: Ref<AssetConfigSection>;
  rackSection: Ref<RackSection>;
  assetPage: Ref<number>;
  repairPage: Ref<number>;
  licensePage: Ref<number>;
  sparePage: Ref<number>;
  spareSearch: Ref<string>;
  rackPage: Ref<number>;
  selectedDataCenter: Ref<number | null>;
  selectedRoom: Ref<number | null>;
  selectedRack: Ref<string>;
  selectedRackDeviceTypeId: Ref<string>;
  focusedRackId: Ref<number | null>;
  locationDataCenter: Ref<string>;
  locationSearch: Ref<string>;
  locationType: Ref<LocationTypeFilter>;
  locationStatus: Ref<LocationStatusFilter>;
  can: (capability: string) => boolean;
  canUseSystemSettings: (capability: string) => boolean;
  syncAssetFiltersFromQuery: (query: LocationQuery) => void;
  syncRepairFiltersFromQuery: (query: LocationQuery) => void;
  syncLicenseFiltersFromQuery: (query: LocationQuery) => void;
  closeTransientUi: () => void;
  openAssetDetail: (assetId: number) => Promise<void> | void;
  openSidebarSubmenu: (index: string) => void;
  reloadCurrentPage: () => Promise<void> | void;
}

const RACK_VIEW_FILTER_QUERY_KEYS = ["data_center", "room", "rack", "rack_code", "device_type"] as const;

export function rackViewQueryKey(query: unknown): string {
  const source = query && typeof query === "object"
    ? query as Record<string, unknown>
    : {};
  return JSON.stringify(RACK_VIEW_FILTER_QUERY_KEYS.map((key) => {
    const value = source[key];
    return Array.isArray(value) ? String(value[0] ?? "") : String(value ?? "");
  }));
}

export function positiveRouteQueryId(value: string): number | null {
  if (!/^\d+$/.test(value)) return null;
  const parsed = Number(value);
  return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null;
}

export function useAppRouting(options: UseAppRoutingOptions) {
  const {
    route,
    router,
    t,
    authenticated,
    accessDenied,
    pageError,
    page,
    placeholderTitle,
    settingsSection,
    organizationTab,
    systemSettingsTab,
    inventoryTaskId,
    assetConfigSection,
    rackSection,
    assetPage,
    repairPage,
    licensePage,
    sparePage,
    spareSearch,
    rackPage,
    selectedDataCenter,
    selectedRoom,
    selectedRack,
    selectedRackDeviceTypeId,
    focusedRackId,
    locationDataCenter,
    locationSearch,
    locationType,
    locationStatus,
    can,
    canUseSystemSettings,
    syncAssetFiltersFromQuery,
    syncRepairFiltersFromQuery,
    syncLicenseFiltersFromQuery,
    closeTransientUi,
    openAssetDetail,
    openSidebarSubmenu,
    reloadCurrentPage,
  } = options;

  function routeQueryValue(key: string): string {
    const value = route.query[key];
    return (Array.isArray(value) ? String(value[0] ?? "") : String(value ?? "")).trim();
  }

  let rackViewFiltersInitialized = false;
  let rackViewAppliedQueryKey = "";
  let pendingRackViewQueryKey: string | null = null;

  function markRackViewQueryPending(query: unknown) {
    const key = rackViewQueryKey(query);
    rackViewFiltersInitialized = true;
    rackViewAppliedQueryKey = key;
    pendingRackViewQueryKey = key;
  }

  function settleRackViewQueryPending(targetKey: string) {
    if (pendingRackViewQueryKey !== targetKey) return;
    const currentKey = rackViewQueryKey(route.query);
    pendingRackViewQueryKey = null;
    if (route.name === "racks-view" && currentKey !== targetKey) {
      rackViewFiltersInitialized = false;
      rackViewAppliedQueryKey = "";
      syncRouteState();
    }
  }

  function resolveAssetConfigSection(requested: string): AssetConfigSection {
    if (requested === "custom-fields" && can("custom_fields.view")) return "custom-fields";
    if (requested === "fieldsets" && can("custom_fields.view")) return "fieldsets";
    if (requested === "device-types" && can("settings.view")) return "device-types";
    if (requested === "models" && can("settings.view")) return "models";
    if (requested === "tags" && can("tags.view")) return "tags";
    if (can("custom_fields.view")) return "custom-fields";
    if (can("settings.view")) return "device-types";
    return "tags";
  }

  function replaceRouteQueryWithout(keys: string[]): Promise<unknown> | undefined {
    const routeName = route.name;
    if (!routeName) return;
    const nextQuery = { ...route.query };
    let changed = false;
    for (const key of keys) {
      if (Object.prototype.hasOwnProperty.call(nextQuery, key)) {
        delete nextQuery[key];
        changed = true;
      }
    }
    if (changed) {
      const isRackView = routeName === "racks-view" && keys.some((key) => RACK_VIEW_FILTER_QUERY_KEYS.includes(key as typeof RACK_VIEW_FILTER_QUERY_KEYS[number]));
      if (isRackView) markRackViewQueryPending(nextQuery);
      const targetRackViewKey = isRackView ? rackViewQueryKey(nextQuery) : null;
      return router.replace({ name: routeName, query: nextQuery }).then(
        () => {
          if (targetRackViewKey) settleRackViewQueryPending(targetRackViewKey);
        },
        () => {
          if (targetRackViewKey) settleRackViewQueryPending(targetRackViewKey);
        },
      );
    }
  }

  function clearRouteQuery(keys: string[]): boolean {
    return Boolean(replaceRouteQueryWithout(keys));
  }

  function updateRouteQuery(updates: Record<string, string | undefined>): boolean {
    const routeName = route.name;
    if (!routeName) return false;
    const nextQuery = { ...route.query };
    let changed = false;
    for (const [key, value] of Object.entries(updates)) {
      if (value) {
        if (String(nextQuery[key] ?? "") !== value) {
          nextQuery[key] = value;
          changed = true;
        }
      } else if (Object.prototype.hasOwnProperty.call(nextQuery, key)) {
        delete nextQuery[key];
        changed = true;
      }
    }
    if (changed) {
      const isRackView = routeName === "racks-view" && Object.keys(updates).some((key) => RACK_VIEW_FILTER_QUERY_KEYS.includes(key as typeof RACK_VIEW_FILTER_QUERY_KEYS[number]));
      if (isRackView) markRackViewQueryPending(nextQuery);
      const targetRackViewKey = isRackView ? rackViewQueryKey(nextQuery) : null;
      void router.replace({ name: routeName, query: nextQuery }).then(
        () => {
          if (targetRackViewKey) settleRackViewQueryPending(targetRackViewKey);
        },
        () => {
          if (targetRackViewKey) settleRackViewQueryPending(targetRackViewKey);
        },
      );
    }
    return changed;
  }

  function syncRouteState(): boolean | Promise<unknown> {
    // Permission-dependent normalization must wait for the session probe or login.
    if (!authenticated.value) return false;
    const routePage = route.meta.page || "dashboard";
    if (routePage === "settings" && route.meta.settingsSection === "dictionaries" && routeQueryValue("tab") === "device-types") {
      return router.replace(routeForPage("asset-config", { assetConfigSection: "device-types" }));
    }
    const rackFilterQueryKeys = ["room", "rack", "rack_code", "device_type"];
    const locationQueryKeys = ["data_center", "search", "type", "status"];
    const rackSectionQueryKeys = [...locationQueryKeys, ...rackFilterQueryKeys];
    const queryKeysToClear: string[] = [];
    let rackViewRouteSyncDeferred = false;
    const hasQueryKey = (key: string) =>
      Object.prototype.hasOwnProperty.call(route.query, key);
    page.value = routePage;
    if (routePage === "settings") {
      settingsSection.value = route.meta.settingsSection || "system";
      if (settingsSection.value === "system") {
        const requestedTab = routeQueryValue("tab");
        systemSettingsTab.value = requestedTab === "security" || requestedTab === "smtp" || requestedTab === "notifications" || requestedTab === "delivery" || requestedTab === "branding"
          ? requestedTab
          : "general";
        if (hasQueryKey("tab") && requestedTab !== "general" && requestedTab !== "security" && requestedTab !== "smtp" && requestedTab !== "notifications" && requestedTab !== "delivery" && requestedTab !== "branding") {
          queryKeysToClear.push("tab");
        }
      } else if (settingsSection.value === "organization") {
        const requestedTab = routeQueryValue("tab");
        organizationTab.value = requestedTab === "roles" || requestedTab === "ldap" || requestedTab === "departments" || requestedTab === "people"
          ? requestedTab
          : "users";
        if (hasQueryKey("tab") && requestedTab !== "users" && requestedTab !== "roles" && requestedTab !== "ldap" && requestedTab !== "departments" && requestedTab !== "people") {
          queryKeysToClear.push("tab");
        }
        if (!can("organization.manage") && organizationTab.value !== "departments" && organizationTab.value !== "people") {
          organizationTab.value = can("settings.manage") ? "departments" : "people";
        }
        if (organizationTab.value === "departments" && !can("settings.manage")) organizationTab.value = "people";
        if (organizationTab.value === "people" && !can("settings.view") && !can("settings.manage")) organizationTab.value = can("organization.manage") ? "users" : "departments";
      }
    }
    if (routePage === "asset-config") {
      const assetConfigQuery = routeQueryValue("tab");
      assetConfigSection.value = resolveAssetConfigSection(assetConfigQuery);
      if (hasQueryKey("tab") && assetConfigSection.value !== assetConfigQuery) {
        queryKeysToClear.push("tab");
      }
    }
    if (routePage === "racks") {
      rackSection.value = route.meta.rackSection || "locations";
    }
    if (routePage === "inventory") {
      const taskQuery = routeQueryValue("task");
      const taskId = positiveRouteQueryId(taskQuery);
      inventoryTaskId.value = taskId;
      if (hasQueryKey("task") && taskId === null) queryKeysToClear.push("task");
    } else {
      inventoryTaskId.value = null;
      if (hasQueryKey("task")) queryKeysToClear.push("task");
    }
    if (routePage === "racks" && rackSection.value === "view") {
      const dataCenterQuery = positiveRouteQueryId(routeQueryValue("data_center"));
      const roomQuery = positiveRouteQueryId(routeQueryValue("room"));
      const rackQuery = positiveRouteQueryId(routeQueryValue("rack"));
      if (hasQueryKey("data_center") && dataCenterQuery === null) queryKeysToClear.push("data_center");
      if (hasQueryKey("room") && roomQuery === null) queryKeysToClear.push("room");
      if (hasQueryKey("rack") && rackQuery === null) queryKeysToClear.push("rack");
      if (hasQueryKey("rack_code") && !routeQueryValue("rack_code")) {
        queryKeysToClear.push("rack_code");
      }
      const deviceTypeQuery = positiveRouteQueryId(routeQueryValue("device_type"));
      if (hasQueryKey("device_type") && deviceTypeQuery === null) queryKeysToClear.push("device_type");
      const currentQueryKey = rackViewQueryKey(route.query);
      if (pendingRackViewQueryKey && pendingRackViewQueryKey !== currentQueryKey) {
        rackViewRouteSyncDeferred = true;
      } else {
        if (pendingRackViewQueryKey === currentQueryKey) pendingRackViewQueryKey = null;
        if (!rackViewFiltersInitialized || rackViewAppliedQueryKey !== currentQueryKey) {
          selectedDataCenter.value = dataCenterQuery;
          selectedRoom.value = roomQuery;
          selectedRack.value = routeQueryValue("rack_code");
          selectedRackDeviceTypeId.value = deviceTypeQuery ? String(deviceTypeQuery) : "";
          focusedRackId.value = rackQuery;
        }
        rackViewFiltersInitialized = true;
        rackViewAppliedQueryKey = currentQueryKey;
      }
      for (const key of ["search"]) {
        if (hasQueryKey(key)) queryKeysToClear.push(key);
      }
    } else if (routePage === "racks" && rackSection.value === "locations") {
      rackViewFiltersInitialized = false;
      rackViewAppliedQueryKey = "";
      pendingRackViewQueryKey = null;
      const dataCenterQuery = positiveRouteQueryId(routeQueryValue("data_center"));
      if (hasQueryKey("data_center") && dataCenterQuery === null) queryKeysToClear.push("data_center");
      locationDataCenter.value = dataCenterQuery ? String(dataCenterQuery) : "";
      locationSearch.value = routeQueryValue("search");
      const locationTypeQuery = routeQueryValue("type");
      locationType.value = locationTypeQuery === "data-center" || locationTypeQuery === "room"
        ? locationTypeQuery
        : "";
      if (hasQueryKey("type") && locationType.value === "" && locationTypeQuery !== "") {
        queryKeysToClear.push("type");
      }
      const locationStatusQuery = routeQueryValue("status");
      locationStatus.value = locationStatusQuery === "active" || locationStatusQuery === "inactive"
        ? locationStatusQuery
        : "";
      if (hasQueryKey("status") && locationStatus.value === "" && locationStatusQuery !== "") {
        queryKeysToClear.push("status");
      }
      for (const key of rackFilterQueryKeys) {
        if (hasQueryKey(key)) queryKeysToClear.push(key);
      }
      selectedDataCenter.value = null;
      selectedRoom.value = null;
      selectedRack.value = "";
      selectedRackDeviceTypeId.value = "";
      focusedRackId.value = null;
    } else {
      rackViewFiltersInitialized = false;
      rackViewAppliedQueryKey = "";
      pendingRackViewQueryKey = null;
      selectedDataCenter.value = null;
      selectedRoom.value = null;
      selectedRack.value = "";
      selectedRackDeviceTypeId.value = "";
      focusedRackId.value = null;
      if (routePage === "racks") {
        for (const key of rackSectionQueryKeys) {
          if (hasQueryKey(key)) queryKeysToClear.push(key);
        }
      }
    }
    if (routePage === "ledger") syncAssetFiltersFromQuery(route.query);
    if (routePage === "repairs") syncRepairFiltersFromQuery(route.query);
    if (routePage === "licenses") syncLicenseFiltersFromQuery(route.query);
    if (routePage === "spares") {
      spareSearch.value = routeQueryValue("search");
    }
    if (rackViewRouteSyncDeferred) return true;
    return replaceRouteQueryWithout(queryKeysToClear) ?? false;
  }

  function routeIsAllowed() {
    const routePage = route.meta.page || "dashboard";
    if (routePage === "dashboard") return can("dashboard.view");
    if (routePage === "ledger" || routePage === "mobile-asset-scan") return can("assets.view");
    if (routePage === "licenses") return can("licenses.view");
    if (routePage === "inventory") return can("inventory.view");
    if (routePage === "repairs") return can("faults.view") || can("assets.view");
    if (routePage === "spares" && !can("spares.view")) return false;
    if (routePage === "racks" && !can("racks.view")) return false;
    if (routePage === "asset-config") {
      const section = resolveAssetConfigSection(routeQueryValue("tab"));
      return can(section === "tags" || section === "models" || section === "device-types" ? (section === "tags" ? "tags.view" : "settings.view") : "custom_fields.view");
    }
    if (routePage !== "settings") return true;
    const section = route.meta.settingsSection || "system";
    if (section === "system" && !canUseSystemSettings("settings.view")) return false;
    if (section === "dictionaries" && !can("settings.view")) return false;
    if (section === "organization" && !can("organization.manage") && !can("settings.manage") && !can("settings.view")) return false;
    if (section === "audit" && !can("audit.view")) return false;
    if (section === "custom-fields" && !can("custom_fields.view")) return false;
    if (section === "tags" && !can("tags.view")) return false;
    if (section === "maintenance" && !can("settings.view") && !can("system.reset")) return false;
    return true;
  }

  function firstAllowedRoute(): RouteLocationRaw | null {
    if (can("dashboard.view")) return routeForPage("dashboard");
    if (can("assets.view")) return routeForPage("ledger");
    if (can("custom_fields.view")) return routeForPage("asset-config", { assetConfigSection: "custom-fields" });
    if (can("settings.view")) return routeForPage("asset-config", { assetConfigSection: "device-types" });
    if (can("tags.view")) return routeForPage("asset-config", { assetConfigSection: "tags" });
    if (can("spares.view")) return routeForPage("spares");
    if (can("racks.view")) return routeForPage("racks", { rackSection: "locations" });
    if (can("licenses.view")) return routeForPage("licenses");
    if (can("inventory.view")) return routeForPage("inventory");
    if (can("faults.view")) return routeForPage("repairs");
    if (can("organization.manage") || can("settings.manage") || can("settings.view")) {
      return routeForPage("settings", {
        settingsSection: "organization",
        organizationTab: can("organization.manage") ? organizationTab.value : can("settings.manage") ? "departments" : "people",
      });
    }
    if (can("audit.view")) return routeForPage("settings", { settingsSection: "audit" });
    return null;
  }

  function ensureRouteAccess() {
    if (routeIsAllowed()) {
      accessDenied.value = false;
      return true;
    }
    accessDenied.value = true;
    pageError.value = "";
    const fallback = firstAllowedRoute();
    if (fallback) {
      void router.replace(fallback);
      return false;
    }
    return false;
  }

  function navigateToRoute(location: RouteLocationRaw, reloadIfSame = false) {
    const target = router.resolve(location);
    if (target.fullPath === route.fullPath) {
      const queryNormalized = syncRouteState();
      if (reloadIfSame && authenticated.value && !queryNormalized) void reloadCurrentPage();
      return;
    }
    const targetRackViewKey = target.name === "racks-view" ? rackViewQueryKey(target.query) : null;
    void router.push(location).then(
      () => {
        if (targetRackViewKey) settleRackViewQueryPending(targetRackViewKey);
      },
      () => {
        if (targetRackViewKey) settleRackViewQueryPending(targetRackViewKey);
      },
    );
  }

  function goToAssets(query: Record<string, string> = {}) {
    if (!can("assets.view")) return;
    navigateToRoute({ name: "assets", query });
  }

  function goToRepairs(query: Record<string, string> = {}) {
    if (!can("faults.view") && !can("assets.view")) return;
    navigateToRoute({ name: "repairs", query });
  }

  function goToLicenses(query: Record<string, string> = {}) {
    if (!can("licenses.view")) return;
    navigateToRoute({ name: "licenses", query });
  }

  function goToSpares(query: Record<string, string> = {}) {
    if (!can("spares.view")) return;
    if (Object.prototype.hasOwnProperty.call(query, "search")) {
      spareSearch.value = query.search || "";
    }
    sparePage.value = 1;
    navigateToRoute({ name: "spares", query });
  }

  function handleNotificationSelect(alert: OperationalAlert) {
    if (alert.kind === "maintenance") {
      if (alert.asset_id) {
        if (can("assets.view")) void openAssetDetail(alert.asset_id);
      } else if (can("assets.view")) {
        navigateToRoute({ name: "repairs", query: { tab: "contracts" } }, true);
      }
      return;
    }
    if (alert.kind === "license") {
      if (can("licenses.view")) goToLicenses({ search: alert.name || alert.reference || "" });
      return;
    }
    if (alert.kind === "fault") {
      if (can("faults.view")) goToRepairs({ fault: String(alert.entity_id) });
      return;
    }
    if (alert.kind === "inventory") {
      if (can("inventory.view")) navigateToRoute({ name: "inventory", query: { task: String(alert.entity_id) } }, true);
      return;
    }
    if (alert.kind === "spare") {
      if (can("spares.view")) goToSpares({ search: alert.code || alert.name || "" });
    }
  }

  function openActiveSidebarSubmenu() {
    const submenuIndexes =
      page.value === "settings"
        ? ["settings"]
        : page.value === "asset-config" || page.value === "ledger" || page.value === "spares"
          ? ["asset-menu"]
          : page.value === "racks"
            ? ["racks-menu"]
            : [];
    if (submenuIndexes.length) {
      nextTick(() => submenuIndexes.forEach((index) => openSidebarSubmenu(index)));
    }
  }

  function facilitySectionQuery(section: RackSection): Record<string, string> {
    if (section !== "view") {
      return {
        ...(locationDataCenter.value ? { data_center: locationDataCenter.value } : {}),
        ...(locationSearch.value.trim() ? { search: locationSearch.value.trim() } : {}),
        ...(locationType.value ? { type: locationType.value } : {}),
        ...(locationStatus.value ? { status: locationStatus.value } : {}),
      };
    }
    return {
      ...(selectedDataCenter.value !== null ? { data_center: String(selectedDataCenter.value) } : {}),
      ...(selectedRoom.value !== null ? { room: String(selectedRoom.value) } : {}),
      ...(focusedRackId.value ? { rack: String(focusedRackId.value) } : {}),
      ...(selectedRack.value.trim() ? { rack_code: selectedRack.value.trim() } : {}),
      ...(selectedRackDeviceTypeId.value ? { device_type: selectedRackDeviceTypeId.value } : {}),
    };
  }

  function openRackSection(section: RackSection | string, query: Record<string, string> = {}) {
    if (!can("racks.view")) return;
    const normalized: RackSection = section === "view" ? "view" : "locations";
    rackSection.value = normalized;
    const hasExplicitQuery = Object.keys(query).length > 0;
    if (hasExplicitQuery && normalized === "locations") {
      if (!Object.prototype.hasOwnProperty.call(query, "search")) locationSearch.value = "";
      if (!Object.prototype.hasOwnProperty.call(query, "type")) locationType.value = "";
      if (!Object.prototype.hasOwnProperty.call(query, "status")) locationStatus.value = "";
      if (!Object.prototype.hasOwnProperty.call(query, "data_center")) locationDataCenter.value = "";
    }
    if (hasExplicitQuery && normalized === "view") rackPage.value = 1;
    const targetQuery = hasExplicitQuery ? query : facilitySectionQuery(normalized);
    navigateToRoute(
      {
        name: normalized === "view" ? "racks-view" : "racks-locations",
        query: targetQuery,
      },
      true,
    );
  }

  function navigate(item: AppNavItem) {
    closeTransientUi();
    if (item.page === "placeholder") placeholderTitle.value = t(item.labelKey);
    if (item.page === "ledger") assetPage.value = 1;
    if (item.page === "repairs") repairPage.value = 1;
    if (item.page === "licenses") licensePage.value = 1;
    if (item.page === "spares") sparePage.value = 1;
    if (item.page === "spares") nextTick(() => openSidebarSubmenu("asset-menu"));
    if (item.page === "racks") {
      rackPage.value = 1;
      openRackSection("locations");
      return;
    }
    if (item.page === "settings") {
      settingsSection.value = "system";
      nextTick(() => openSidebarSubmenu("settings"));
    }
    navigateToRoute(
      routeForPage(item.page, {
        rackSection: rackSection.value,
        settingsSection: settingsSection.value,
        systemSettingsTab: settingsSection.value === "system" ? systemSettingsTab.value : undefined,
      }),
      true,
    );
  }

  function openAssetConfiguration(section: AssetConfigSection) {
    if ((section === "custom-fields" || section === "fieldsets") && !can("custom_fields.view")) return;
    if (section === "tags" && !can("tags.view")) return;
    if ((section === "models" || section === "device-types") && !can("settings.view")) return;
    closeTransientUi();
    assetConfigSection.value = section;
    nextTick(() => openActiveSidebarSubmenu());
    navigateToRoute(routeForPage("asset-config", { assetConfigSection: section }), true);
  }

  function openSettingsSection(section: SettingsSection) {
    if (section === "custom-fields" || section === "tags") {
      openAssetConfiguration(section);
      return;
    }
    if (section === "organization" && !can("organization.manage") && !can("settings.manage") && !can("settings.view")) {
      settingsSection.value = "system";
      return;
    }
    if (section === "organization" && !can("organization.manage")) organizationTab.value = can("settings.manage") ? "departments" : "people";
    if (section === "system" && !canUseSystemSettings("settings.view")) return;
    if (section === "audit" && !can("audit.view")) return;
    if (section === "maintenance" && !can("settings.view") && !can("system.reset")) return;
    closeTransientUi();
    settingsSection.value = section;
    nextTick(() => openSidebarSubmenu("settings"));
    navigateToRoute(routeForPage("settings", {
      settingsSection: section,
      organizationTab: section === "organization" ? organizationTab.value : undefined,
      systemSettingsTab: section === "system" ? systemSettingsTab.value : undefined,
    }), true);
  }

  function changeOrganizationTab(value: string) {
    if (!can("organization.manage") && !can("settings.manage") && !can("settings.view")) return;
    if (value === "people" && (can("settings.view") || can("settings.manage"))) {
      organizationTab.value = "people";
    } else if (value === "departments" && can("settings.manage")) {
      organizationTab.value = "departments";
    } else if (can("organization.manage")) {
      organizationTab.value = value === "roles" || value === "ldap" ? value : "users";
    } else {
      return;
    }
    const nextTab = organizationTab.value;
    navigateToRoute(routeForPage("settings", {
      settingsSection: "organization",
      organizationTab: nextTab,
    }), true);
  }

  function changeSystemSettingsTab(value: string) {
    if (!canUseSystemSettings("settings.view")) return;
    if (value !== "general" && value !== "security" && value !== "smtp" && value !== "notifications" && value !== "delivery" && value !== "branding") return;
    systemSettingsTab.value = value;
    navigateToRoute(routeForPage("settings", {
      settingsSection: "system",
      systemSettingsTab: systemSettingsTab.value,
    }));
  }

  function openDictionarySection(section: "manufacturers" | "device-types" | "spare-categories") {
    if (section === "device-types") {
      openAssetConfiguration("device-types");
      return;
    }
    if (!can("settings.view")) return;
    openSettingsSection("dictionaries");
    void router.replace({
      name: "settings-dictionaries",
      query: { tab: section },
    });
  }

  const activeMenu = computed(() =>
    page.value === "settings"
      ? `settings-${settingsSection.value}`
      : page.value === "asset-config"
        ? "asset-config"
        : page.value === "racks"
          ? `racks-${rackSection.value === "view" ? "view" : "locations"}`
          : page.value === "ledger"
            ? "asset-list"
            : page.value,
  );

  function handleMenuSelect(index: string) {
    if (index === "asset-config" || index === "asset-config-menu") {
      openAssetConfiguration(resolveAssetConfigSection(assetConfigSection.value));
      return;
    }
    if (index.startsWith("asset-config-")) {
      openAssetConfiguration(index.endsWith("-tags") ? "tags" : index.endsWith("-models") ? "models" : index.endsWith("-device-types") ? "device-types" : index.endsWith("-fieldsets") ? "fieldsets" : "custom-fields");
      return;
    }
    if (index.startsWith("asset-")) {
      const ledgerItem = APP_NAV_ITEMS.find((entry) => entry.page === "ledger");
      if (ledgerItem) navigate(ledgerItem);
      nextTick(() => openSidebarSubmenu("asset-menu"));
      return;
    }
    if (index === "spares") {
      const spareItem = APP_NAV_ITEMS.find((entry) => entry.page === "spares");
      if (spareItem) navigate(spareItem);
      nextTick(() => openSidebarSubmenu("asset-menu"));
      return;
    }
    if (index === "racks-menu" || index === "racks") {
      const racksItem = APP_NAV_ITEMS.find((entry) => entry.page === "racks");
      if (racksItem) navigate(racksItem);
      nextTick(() => openSidebarSubmenu("racks-menu"));
      return;
    }
    if (index.startsWith("racks-")) {
      openRackSection(index === "racks-view" ? "view" : "locations");
      return;
    }
    if (index.startsWith("settings-")) {
      openSettingsSection(index.slice(9) as SettingsSection);
      return;
    }
    const item = APP_NAV_ITEMS.find((entry) => entry.page === index);
    if (item) navigate(item);
  }

  return {
    routeQueryValue,
    resolveAssetConfigSection,
    syncRouteState,
    routeIsAllowed,
    firstAllowedRoute,
    ensureRouteAccess,
    navigateToRoute,
    clearRouteQuery,
    replaceRouteQueryWithout,
    updateRouteQuery,
    goToAssets,
    goToRepairs,
    goToLicenses,
    goToSpares,
    handleNotificationSelect,
    openActiveSidebarSubmenu,
    facilitySectionQuery,
    openRackSection,
    navigate,
    openSettingsSection,
    changeOrganizationTab,
    changeSystemSettingsTab,
    openAssetConfiguration,
    openDictionarySection,
    activeMenu,
    handleMenuSelect,
  };
}
