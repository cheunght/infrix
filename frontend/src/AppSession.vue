<script setup lang="ts">
import {
  computed,
  provide,
  defineAsyncComponent,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";
import { ElMessage } from "element-plus/es/components/message/index.mjs";
import { ElMessageBox } from "element-plus/es/components/message-box/index.mjs";
import { useApiClient } from "./composables/useApiClient";
import { useDashboard } from "./composables/useDashboard";
import { useAssets } from "./composables/useAssets";
import { useAuth } from "./composables/useAuth";
import { useAuthorization } from "./composables/useAuthorization";
import { useFacilities } from "./composables/useFacilities";
import { useLicenses } from "./composables/useLicenses";
import { useRepairs } from "./composables/useRepairs";
import { useSpareParts } from "./composables/useSpareParts";
import { useSettings } from "./composables/useSettings";
import { useOrganizationSettings } from "./composables/useOrganizationSettings";
import { useSystemSettings } from "./composables/useSystemSettings";
import {
  positiveRouteQueryId,
  rackViewQueryKey,
  useAppRouting,
} from "./composables/useAppRouting";
import { useSessionBootstrap } from "./composables/useSessionBootstrap";
import { normalizeApiError, type ActionMessageType } from "./error-handling";
import { useRoute, useRouter } from "vue-router";
import ApiErrorAlert from "./components/ApiErrorAlert.vue";
import BackupMaintenanceScreen from "./components/BackupMaintenanceScreen.vue";
import AppHeader from "./components/shell/AppHeader.vue";
import AppSidebar from "./components/shell/AppSidebar.vue";
import LoginScreen from "./components/shell/LoginScreen.vue";
import { useBackupOperations } from "./composables/useBackupOperations";
import { branding, brandingLogo, hasCustomBrandingLogo, brandingImageFailed, loadBranding } from "./branding";
import { statusLabel } from "./status";
import { currentLocale, elementPlusLocale, setLocale, type Locale } from "./i18n";
import { useI18n } from "vue-i18n";
import {
  routeForPage,
  type AssetConfigSection,
  type OrganizationTab,
  type RackSection,
  type SettingsSection,
  type SystemSettingsTab,
} from "./router";
import {
  ensureElementPlusComponents,
  type ElementPlusComponentName,
} from "./element-plus-components";
import type {
  Page,
  AssetDetail,
  AuthorizationSnapshot,
} from "./types";
import type { PageContext } from "./page-context";

const globalOverlayElementComponents: readonly ElementPlusComponentName[] = [
  "ElAlert",
  "ElCheckbox",
  "ElSwitch",
  "ElCollapse",
  "ElCollapseItem",
  "ElDescriptions",
  "ElDescriptionsItem",
  "ElColorPicker",
  "ElDatePicker",
  "ElDialog",
  "ElDrawer",
  "ElEmpty",
  "ElInputNumber",
  "ElOption",
  "ElPagination",
  "ElRadioButton",
  "ElRadioGroup",
  "ElSelect",
  "ElSkeleton",
  "ElStep",
  "ElSteps",
  "ElTabPane",
  "ElTable",
  "ElTableColumn",
  "ElTabs",
  "ElTag",
  "ElTimeline",
  "ElTimelineItem",
  "ElUpload",
];
const GlobalOverlayHost = defineAsyncComponent(async () => {
  await ensureElementPlusComponents(globalOverlayElementComponents);
  return import("./components/overlays/GlobalOverlayHost.vue");
});
const AccountSecurityPanel = defineAsyncComponent(async () => {
  await ensureElementPlusComponents(["ElAlert", "ElSkeleton", "ElTag"]);
  return import("./components/AccountSecurityPanel.vue");
});

const props = defineProps<{ startSignedOut?: boolean }>();
const emit = defineEmits<{ "session-ended": [] }>();
const route = useRoute();
const router = useRouter();
const { t } = useI18n();
const page = ref<Page>(route.meta.page || "dashboard");
const customFieldSchemaVersion = ref(0);
const pageParentTitle = computed(() => {
  const currentPage = route.meta.page;
  if (currentPage === "ledger" || currentPage === "spares" || currentPage === "asset-config") {
    return t("nav.assets");
  }
  if (currentPage === "racks") {
    return t("nav.racks");
  }
  if (currentPage === "settings") {
    return t("nav.settings");
  }
  if (currentPage === "repairs" && route.query.tab === "warranty") {
    return t("nav.repairs");
  }
  return "";
});
const pageTitle = computed(() => {
  if (route.meta.page === "asset-config") {
    return t("nav.assetConfiguration");
  }
  if (route.meta.page === "repairs" && route.query.tab === "warranty") {
    return t("repair.tabWarranty");
  }
  const titleKey = route.meta.titleKey;
  if (titleKey) return t(titleKey);
  return route.meta.title || t("nav.dashboard");
});
const loading = ref(false);
const authChecked = ref(props.startSignedOut);
const authenticated = ref(false);
watch(authenticated, (current, previous) => {
  if (previous && !current) emit("session-ended");
}, { flush: "sync" });
const backupOperations = useBackupOperations();
function finishBackupOperation() {
  backupOperations.clear();
  window.location.reload();
}
const bootstrapError = ref(false);
const passwordChangeRequired = ref(false);
const twoFactorSetupRequired = ref(false);
const accountSetupRequired = computed(() => passwordChangeRequired.value || twoFactorSetupRequired.value);
const authSource = ref<"local" | "ldap">("local");
const authorization = ref<AuthorizationSnapshot>({
  primary_role_code: null,
  roles: [],
  capabilities: [],
  is_system_admin: false,
});
const {
  can,
  roleCode,
  roleName,
  hasBusinessCapability,
} = useAuthorization(authorization);
function canUseSystemSettings(capability: string) {
  if (capability === "settings.manage") return can("organization.manage");
  if (!can(capability)) return false;
  const scope = authorization.value.data_scope;
  if (!scope || authorization.value.is_system_admin) return true;
  if (capability === "settings.view") return scope.global_read;
  return true;
}
function hasGlobalWrite() {
  const { data_scope: scope, is_system_admin: isSystemAdmin } = authorization.value;
  return !scope || isSystemAdmin || scope.global_write;
}
function canManageReferences() {
  return can("settings.manage") && hasGlobalWrite();
}
const sidebarPreferenceKey = "infrix.sidebar.collapsed";
function readSidebarPreference() {
  try {
    return localStorage.getItem(sidebarPreferenceKey);
  } catch {
    return null;
  }
}
const savedSidebarPreference = readSidebarPreference();
const sidebarCollapsed = ref(
  savedSidebarPreference === "1" ||
    (savedSidebarPreference === null && Boolean(window.matchMedia?.("(max-width: 900px)").matches)),
);
const sidebarRef = ref<{ openSubmenu: (index: string) => void } | null>(null);
const headerRef = ref<{ focusGlobalSearch: () => void } | null>(null);
const userName = ref("");
const username = ref("");
const userInitials = computed(() => {
  const label = String(userName.value || username.value || "").trim();
  if (!label) return "?";
  const parts = label.split(/\s+/).filter(Boolean);
  if (parts.length > 1) {
    const first = Array.from(parts[0] || "")[0] || "";
    const last = Array.from(parts[parts.length - 1] || "")[0] || "";
    return `${first}${last}`.toUpperCase();
  }
  return Array.from(parts[0] || "?")[0]?.toUpperCase() || "?";
});
const password = ref("");
const loginError = ref("");
const twoFactorRequired = ref(false);
const twoFactorCode = ref("");
const twoFactorVerifying = ref(false);
const twoFactorError = ref("");
const placeholderTitle = ref("");
const csrfToken = ref("");
// Shared API plumbing is kept outside the page shell so every composable
// uses the same CSRF retry, cancellation and download behaviour.
const apiClient = useApiClient({ csrfToken, authenticated, passwordChangeRequired, twoFactorSetupRequired });
const {
  beginLoad,
  isCurrentLoad,
  loadCsrf,
  request,
  download,
} = apiClient;

const {
  dashboard,
  dashboardLoading,
  dashboardError,
  dashboardUpdatedAt,
  loadDashboardData,
  refreshDashboard,
  maxDashboardStatusCount,
  dashboardBarPercent,
  dashboardDate,
  dashboardDateTime,
  dashboardAlertLevel,
} = useDashboard({ request, beginLoad, isCurrentLoad, can });
const showPasswordModal = ref(false);
const showProfileModal = ref(false);
const showAssetDetail = ref(false);
const detailAsset = ref<AssetDetail | null>(null);
const detailLoading = ref(false);
const detailError = ref("");
let openAssetDetail: (assetId: number) => Promise<void> = async () => {};
let invalidateAssetDetail: () => void = () => {};
const actionMessage = ref("");
const actionMessageType = ref<ActionMessageType | null>(null);
const pageError = ref("");
const accessDenied = ref(false);
const passwordForm = ref({ old_password: "", new_password: "", confirm_password: "" });
const passwordSaving = ref(false);
const passwordError = ref("");
const passwordFormErrors = ref<Record<string, string>>({});
const profileForm = ref<{ first_name: string; last_name: string; email: string; locale: Locale }>({
  first_name: "",
  last_name: "",
  email: "",
  locale: currentLocale.value,
});
const profileLoading = ref(false);
const profileSaving = ref(false);
const localeSaving = ref(false);
const profileError = ref("");
const profileFormErrors = ref<Record<string, string>>({});
const userIsActive = ref(false);
const lastLogin = ref<string | null>(null);
const viewportHeight = ref(window.innerHeight);
const settingsSection = ref<SettingsSection>("system");
const organizationTab = ref<OrganizationTab>("users");
const systemSettingsTab = ref<SystemSettingsTab>("general");
const inventoryTaskId = ref<number | null>(null);
const assetConfigSection = ref<AssetConfigSection>("custom-fields");
const rackSection = ref<RackSection>("locations");
const facilities = useFacilities({
  request,
  can,
  beginLoad,
  isCurrentLoad,
  download,
  page,
  rackSection,
  showAssetDetail,
  detailAsset,
  viewportHeight,
  actionMessage,
  actionMessageType,
  closeAssetDetail,
  openRackAssetDetail,
  clearRouteQuery: (keys) => routing.clearRouteQuery(keys),
  updateRouteQuery: (updates) => routing.updateRouteQuery(updates),
  reload: () => load(),
  confirmAction,
});
const {
  request: _facilityRequest,
  ...facilityPageContext
} = facilities;
const {
  dataCenters,
  serverRooms,
  racks,
  focusedRackId,
  loadLocationManagement,
  loadRackManagement,
  loadRackView,
} = facilities;
const settings = useSettings({
  request,
  beginLoad,
  isCurrentLoad,
  confirmAction,
  can,
  hasGlobalWrite,
  actionMessage,
  actionMessageType,
  customFieldSchemaVersion,
});
const organizationSettings = useOrganizationSettings({
  request,
  beginLoad,
  isCurrentLoad,
  confirmAction,
  can,
  canManageReferences,
  currentUsername: username,
  downloadFile: download,
  actionMessage,
  actionMessageType,
});
const systemSettingsController = useSystemSettings({
  request,
  beginLoad,
  isCurrentLoad,
  can: canUseSystemSettings,
  actionMessage,
  actionMessageType,
});
const {
  systemSettings,
  systemSettingsForm,
  systemSettingsLoading,
  systemSettingsSaving,
  systemSettingsError,
  systemSettingsFormErrors,
  systemSettingsDirty,
  systemSmtpTesting,
  systemSmtpTestRecipient,
  systemWebhookTesting,
  loadSystemSettings,
  retrySystemSettings,
  resetSystemSettingsForm,
  saveSystemSettings,
  testSystemSmtp,
  testSystemWebhook,
} = systemSettingsController;
const {
  manufacturers,
  deviceTypes,
  spareCategories,
  customFields,
  customFieldTableItems,
  customFieldCount,
  customFieldPage,
  customFieldPageSize,
  customFieldActive,
  customFieldSearch,
  customFieldType,
  customFieldGlobal,
  customFieldListLoading,
  customFieldListError,
  customFieldOptionLoading,
  customFieldOptionError,
  customFieldOptionPage,
  customFieldOptionPageSize,
  customFieldOptionTotal,
  customFieldSaving,
  customFieldOptionSaving,
  customFieldActionId,
  customFieldOptionActionId,
  customFieldForm,
  customFieldOptionForm,
  customFieldFormErrors,
  customFieldOptionFormErrors,
  editingCustomField,
  editingCustomFieldOption,
  showCustomFieldModal,
  showCustomFieldOptionModal,
  tags,
  tagTableItems,
  tagCount,
  tagPage,
  tagPageSize,
  tagListLoading,
  tagListError,
  tagSaving,
  tagActionId,
  tagSearch,
  tagActive,
  tagForm,
  tagFormErrors,
  editingTag,
  showTagModal,
  auditLogs,
  auditCount,
  auditPage,
  auditPageSize,
  auditFilters,
  auditListLoading,
  auditListError,
  loadCustomFields,
  retryCustomFieldList,
  refreshCustomFieldList,
  changeCustomFieldPage,
  changeCustomFieldPageSize,
  changeCustomFieldOptionPage,
  changeCustomFieldOptionPageSize,
  loadCustomFieldOptions,
  retryCustomFieldOptions,
  loadTags,
  retryTagList,
  refreshTagList,
  changeTagPage,
  changeTagPageSize,
  loadAuditLogs,
  retryAuditLogs,
  openCustomFieldModal,
  saveCustomField,
  toggleCustomField,
  deleteCustomField,
  openCustomFieldOptionModal,
  saveCustomFieldOption,
  deleteCustomFieldOption,
  openTagModal,
  saveTag,
  toggleTag,
  deleteTag,
  formatDateTime,
  changeAuditPage,
  changeAuditPageSize,
  searchAuditLogs,
} = settings;
const {
  loadLdapStatus,
  loadLdapConfiguration,
  departments,
  departmentOptions,
  departmentLoading,
  departmentError,
  loadDepartments,
  retryDepartments,
  loadResponsibilityDirectory,
  loadOrganization,
} = organizationSettings;
const auth = useAuth({
  request,
  loadCsrf,
  routerReplace: (location) => router.replace(location),
  bootstrapApplication: () => sessionBootstrap.bootstrapAuthenticatedSession(),
  bootstrapError,
  resetBootstrap: () => sessionBootstrap.resetBootstrapState(),
  authenticated,
  passwordChangeRequired,
  twoFactorSetupRequired,
  authSource,
  authorization,
  hasBusinessCapability,
  userName,
  username,
  password,
  loginError,
  twoFactorRequired,
  twoFactorCode,
  twoFactorVerifying,
  twoFactorError,
  showPasswordModal,
  passwordForm,
  passwordSaving,
  passwordError,
  passwordFormErrors,
  showProfileModal,
  profileForm,
  profileLoading,
  profileSaving,
  profileError,
  profileFormErrors,
  userIsActive,
  lastLogin,
  actionMessage,
  actionMessageType,
  locale: currentLocale,
  setLocale,
});
const { checkAuth, login, loggingIn, verifyTwoFactor, cancelTwoFactor, logout, loadProfile, saveProfile, changePassword, openPasswordModal } = auth;
const overlayAuth = {
  username,
  userName,
  userInitials,
  authSource,
  loadProfile,
  openPasswordModal,
  showPasswordModal,
  passwordChangeRequired,
  passwordForm,
  passwordSaving,
  passwordError,
  passwordFormErrors,
  showProfileModal,
  profileForm,
  profileLoading,
  profileSaving,
  profileError,
  profileFormErrors,
  roleCode,
  roleName,
  userIsActive,
  lastLogin,
  saveProfile,
  changePassword,
};
const assetsApi = useAssets({
  can,
  request,
  download,
  beginLoad,
  isCurrentLoad,
  confirmAction,
  authenticated,
  page,
  actionMessage,
  actionMessageType,
  customFieldSchemaVersion,
  dataCenters,
  departmentOptions,
  departmentLoading,
  departmentError,
  serverRooms,
  racks,
  manufacturers,
  deviceTypes,
  tags,
  loadRackManagement: async () => { await loadRackManagement(); },
  goToLedger: (query: Record<string, string> = {}) => routing.navigateToRoute(
    Object.keys(query).length ? { name: "assets", query } : routeForPage("ledger"),
    true,
  ),
  clearRouteQuery: (keys) => routing.clearRouteQuery(keys),
  updateRouteQuery: (updates) => routing.updateRouteQuery(updates),
  showAssetDetail,
  detailAsset,
  detailLoading,
  detailError,
  closeAssetDetail,
  statusLabel,
});
const {
  assets,
  selectedAssetIds,
  assetBatchDeleteSaving,
  assetBatchDeleteResult,
  showAssetBatchDeleteResult,
  assetBatchAssignmentSaving,
  assetBatchAssignmentError,
  assetBatchAssignmentResult,
  showAssetBatchAssignmentResult,
  assetLabelPrintLoading,
  loadAllAssetsForLabels,
  batchAssignAssets,
  closeAssetBatchAssignmentResult,
  assetCount,
  assetPage,
  assetPageSize,
  assetSortField,
  assetSortOrder,
  applySystemSettingsDefaults,
  assetSearch,
  assetLookup,
  assetFilters,
  assetListLoading,
  assetListError,
  refreshAssetList,
  setActionMessage,
  exportingAssets,
  assetTagFilter,
  draftCustomFilters,
  appliedCustomFilters,
  applyAssetCustomFilters,
  assetFilterCustomFieldSchema,
  assetFilterCustomSchemaLoading,
  assetFilterCustomSchemaError,
  retryAssetFilterCustomSchema,
  assetColumnOptions,
  assetDynamicColumnOptions,
  visibleAssetColumns,
  visibleAssetColumnOptions,
  toggleAssetColumn,
  resetAssetColumns,
  assetListCustomSchemaLoading,
  assetListCustomSchemaError,
  retryAssetListCustomSchema,
  showAssetModal,
  editingAsset,
  assetModalMode,
  assetForm,
  assetStatusOptions,
  assetFormLoading,
  assetFormLoadError,
  assetFormSaving,
  assetFormFieldErrors,
  assetCloneCustomValueWarning,
  retryAssetFormLoad,
  clearAssetFormErrors,
  assetCustomFieldSchema,
  assetCustomSchemaLoading,
  assetCustomSchemaError,
  retryAssetCustomSchema,
  depreciationStartTouched,
  enableDepreciation,
  markDepreciationStartTouched,
  syncDepreciationStartFromPurchase,
  updateAssetCustomFieldValue,
  manufacturerOptions,
  activeDeviceTypes,
  assetModels,
  assetModelsLoading,
  assetModelsError,
  retryAssetModels,
  activeDataCenters,
  people,
  peopleLoading,
  peopleError,
  retryPeople,
  assetRoomOptions,
  assetRackOptions,
  loadAssets,
  openAssetEditor,
  retryAssetDetail,
  assetAuditItems,
  assetAuditLoading,
  assetAuditError,
  assetAuditCanView,
  assetAuditPage,
  assetAuditPageSize,
  assetAuditTotal,
  retryAssetAudit,
  changeAssetAuditPage,
  changeAssetAuditPageSize,
  inventoryHistoryItems,
  inventoryHistoryLatest,
  inventoryHistoryPage,
  inventoryHistoryPageSize,
  inventoryHistoryTotal,
  inventoryHistoryLoading,
  inventoryHistoryError,
  inventoryHistoryCanView,
  retryInventoryHistory,
  changeInventoryHistoryPage,
  changeInventoryHistoryPageSize,
  responsibilityHistoryItems,
  responsibilityHistoryPage,
  responsibilityHistoryPageSize,
  responsibilityHistoryTotal,
  responsibilityHistoryLoading,
  responsibilityHistoryError,
  responsibilityHistoryCanView,
  retryResponsibilityHistory,
  changeResponsibilityHistoryPage,
  changeResponsibilityHistoryPageSize,
  responsibilitySubjects,
  responsibilitySubjectsLoading,
  responsibilitySubjectsError,
  loadResponsibilitySubjects,
  responsibilityActionSaving,
  responsibilityActionError,
  responsibilityActionFieldErrors,
  clearResponsibilityActionErrors,
  clearResponsibilityActionFieldError,
  assignAsset,
  returnAsset,
  transferAsset,
  refreshOpenAssetDetail,
  openAssetClone,
  openNewAssetModal,
  saveAsset,
  deleteAsset,
  restoreAsset,
  deleteSelectedAssets,
  closeAssetBatchDeleteResult,
  handleElementAssetSelection,
  clearAssetSelection,
  exportAssets,
  assetValue,
  downloadImportTemplate,
  showImportDialog,
  openImportDialog,
  searchLedger,
  changeAssetSort,
  syncFiltersFromQuery: syncAssetFiltersFromQuery,
  resetAssetFilters,
  changeAssetPage,
  changeAssetPageSize,
  lookupAsset,
  syncAssetDeviceType,
  changeAssetDataCenter,
  changeAssetRoom,
  changeAssetRack,
  setAssetRackMounted,
} = assetsApi;
openAssetDetail = assetsApi.openAssetDetail;
invalidateAssetDetail = assetsApi.invalidateDetail;
const licensesApi = useLicenses({
  can,
  hasGlobalWrite,
  request,
  download,
  beginLoad,
  isCurrentLoad,
  confirmAction,
  actionMessage,
  actionMessageType,
  manufacturers,
  clearRouteQuery: (keys) => routing.clearRouteQuery(keys),
});
const {
  licenses,
  licenseCount,
  licensePage,
  licensePageSize,
  licenseKeyword,
  licenseStatus,
  licenseManufacturer,
  licenseManufacturerOptions,
  licenseManufacturerFilterOptions,
  licenseListLoading,
  licenseListError,
  licenseFormError,
  licenseFormErrors,
  clearLicenseFormErrors,
  exportingLicenses,
  resetLicenseFilters,
  retryLicenseList,
  exportLicenses,
  deletingLicenseId,
  showLicenseModal,
  editingLicense,
  licenseForm,
  loadLicenses,
  searchLicenses,
  syncFiltersFromQuery: syncLicenseFiltersFromQuery,
  changeLicensePage,
  changeLicensePageSize,
  openLicenseModal,
  saveLicense,
  deleteLicense,
} = licensesApi;
const repairs = useRepairs({
  can,
  request,
  download,
  beginLoad,
  isCurrentLoad,
  confirmAction,
  assets,
  selectedAssetIds,
  actionMessage,
  actionMessageType,
  refreshOpenAssetDetail: assetsApi.refreshOpenAssetDetail,
  clearRouteQuery: (keys) => routing.clearRouteQuery(keys),
});
const {
  repairListLoading,
  repairListError,
  exportingRepairs,
  repairRows,
  repairCount,
  repairPage,
  repairPageSize,
  repairKeyword,
  repairStatus,
  repairStart,
  repairEnd,
  showFaultModal,
  showRepairModal,
  selectedFault,
  faultForm,
  repairForm,
  openFaultModal,
  registerFaultFromSelection,
  openRepairModal,
  loadRepairs,
  searchRepairs,
  onRepairStatusChange,
  onRepairDateChange,
  syncFiltersFromQuery: syncRepairFiltersFromQuery,
  resetRepairFilters,
  retryRepairList,
  createFault,
  saveRepair,
  reopenRepair,
  exportRepairs,
  changeRepairPage,
  changeRepairPageSize,
  showRepairPartUsageModal,
  repairPartUsageForm,
  repairPartUsageItems,
  repairPartUsagePage,
  repairPartUsagePageSize,
  repairPartUsageTotal,
  repairPartUsageLoading,
  repairPartUsageError,
  repairPartUsageSaving,
  repairPartUsageOptions,
  repairPartUsageOptionsLoading,
  repairPartUsageOptionsError,
  repairPartUsageStocks,
  repairPartUsageStocksLoading,
  repairPartUsageStocksError,
  repairPartUsageSourceOptions,
  openRepairPartUsageModal,
  loadRepairPartUsageHistory,
  loadRepairPartUsageOptions,
  scheduleRepairPartUsagePartSearch,
  loadRepairPartUsageStocks,
  changeRepairPartUsageSource,
  changeRepairPartUsagePart,
  saveRepairPartUsage,
  retryRepairPartUsageHistory,
  changeRepairPartUsagePage,
} = repairs;
const spares = useSpareParts({
  request,
  download,
  beginLoad,
  isCurrentLoad,
  confirmAction,
  dataCenters,
  spareCategories,
  actionMessage,
  actionMessageType,
  can,
  hasGlobalWrite,
});
const {
  spareParts,
  sparePartCount,
  sparePage,
  sparePageSize,
  spareRooms,
  spareSearch,
  spareCategory,
  spareManufacturer,
  spareListDataCenter,
  spareListRoom,
  sparePartForm,
  sparePartFormError,
  sparePartFormErrors,
  showSparePartModal,
  spareSaving,
  deletingSparePartId,
  spareListLoading,
  spareListError,
  exportingSpares,
  editingSparePart,
  spareOperationType,
  spareOperationForm,
  showSpareOperationModal,
  spareOperationSaving,
  spareOperationError,
  spareOperationFormErrors,
  spareOperationCurrentQuantity,
  spareOperationLocationLabel,
  spareOperationLocationLocked,
  spareTransactionFilters,
  loadSpareData,
  refreshSparePart,
  searchSpareParts,
  resetSpareFilters,
  retrySpareList,
  changeSparePage,
  changeSparePageSize,
  exportSpareParts,
  exportSpareTransactions,
  openSparePartModal,
  saveSparePart,
  deleteSparePart,
  openSpareOperation,
  saveSpareOperation,
  spareOperationLabel,
  stockLocations,
  stockLocationLoadingByPart,
  stockLocationErrorByPart,
  stockLocationTotalsByPart,
  stockLocationLoadedByPart,
  loadStockLocations,
  transactionRows,
  transactionCount,
  transactionPage,
  transactionPageSize,
  transactionLoading,
  transactionError,
  loadTransactions,
  changeTransactionPage,
  changeTransactionPageSize,
} = spares;
function closeTransientUi() {
  closeAssetDetail();
  showAssetModal.value = false;
  showFaultModal.value = false;
  showRepairModal.value = false;
  showImportDialog.value = false;
  facilities.closeModals();
  showLicenseModal.value = false;
  showSparePartModal.value = false;
  showSpareOperationModal.value = false;
}

const routing = useAppRouting({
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
  rackPage: facilities.rackPage,
  selectedDataCenter: facilities.selectedDataCenter,
  selectedRoom: facilities.selectedRoom,
  selectedRack: facilities.selectedRack,
  selectedRackDeviceTypeId: facilities.selectedRackDeviceTypeId,
  focusedRackId: facilities.focusedRackId,
  locationDataCenter: facilities.locationDataCenter,
  locationSearch: facilities.locationSearch,
  locationType: facilities.locationType,
  locationStatus: facilities.locationStatus,
  can,
  canUseSystemSettings,
  syncAssetFiltersFromQuery,
  syncRepairFiltersFromQuery,
  syncLicenseFiltersFromQuery,
  closeTransientUi,
  openAssetDetail: (assetId) => openAssetDetail(assetId),
  openSidebarSubmenu: (index) => sidebarRef.value?.openSubmenu(index),
  reloadCurrentPage: () => load(),
});

const {
  routeQueryValue,
  syncRouteState,
  routeIsAllowed,
  firstAllowedRoute,
  ensureRouteAccess,
  clearRouteQuery,
  updateRouteQuery,
  goToAssets,
  goToRepairs,
  goToLicenses,
  handleNotificationSelect,
  openActiveSidebarSubmenu,
  openRackSection,
  changeOrganizationTab,
  changeSystemSettingsTab,
  openAssetConfiguration,
  openDictionarySection,
  activeMenu,
  handleMenuSelect,
} = routing;

function resetMainScroll() {
  nextTick(() => {
    window.requestAnimationFrame(() => {
      document.querySelector<HTMLElement>(".ep-main")?.scrollTo({
        top: 0,
        left: 0,
      });
    });
  });
}

function toggleSidebar() {
  sidebarCollapsed.value = !sidebarCollapsed.value;
  try {
    localStorage.setItem(sidebarPreferenceKey, sidebarCollapsed.value ? "1" : "0");
  } catch {
    // The current session can still change the sidebar.
  }
  if (!sidebarCollapsed.value) openActiveSidebarSubmenu();
}

async function confirmAction(
  message: string,
  options?: { dangerous?: boolean; title?: string; confirmText?: string },
) {
  const normalizedMessage = message.trim();
  const inferredDelete = /^(确定删除|Delete)\b/.test(normalizedMessage);
  const isDangerous = options?.dangerous ?? inferredDelete;
  const dialogMessage =
    options?.dangerous === undefined && inferredDelete
      ? `${normalizedMessage.replace(/^(确定删除|Delete)\s*/, "").replace(/(?:吗？|\?)\s*$/, "")}\n${t("common.deleteWarning")}`
      : message;
  const dialogTitle = options?.title || (isDangerous ? t("common.deleteConfirmTitle") : t("common.confirmAction"));
  const confirmButtonText = options?.confirmText || (isDangerous ? t("common.delete") : t("common.confirm"));
  try {
    await ElMessageBox.confirm(dialogMessage, dialogTitle, {
      type: isDangerous ? "error" : "warning",
      confirmButtonText,
      cancelButtonText: t("common.cancel"),
      confirmButtonClass: isDangerous ? "el-button--danger" : undefined,
    });
    return true;
  } catch {
    return false;
  }
}

async function persistLocalePreference(locale: Locale) {
  if (!authenticated.value || localeSaving.value) return;
  localeSaving.value = true;
  try {
    await auth.saveLocalePreference(locale);
  } finally {
    localeSaving.value = false;
  }
}

const sessionBootstrap = useSessionBootstrap({
  route,
  router,
  authChecked,
  authenticated,
  bootstrapError,
  passwordChangeRequired: accountSetupRequired,
  hasBusinessCapability,
  accessDenied,
  sidebarCollapsed,
  canUseSystemSettings,
  loadCsrf,
  checkAuth,
  loadSystemSettings,
  applySystemSettingsDefaults,
  routeIsAllowed,
  firstAllowedRoute,
  syncRouteState,
  loadPage: (systemSettingsAlreadyLoaded) => load(systemSettingsAlreadyLoaded),
  openActiveSidebarSubmenu,
  resetMainScroll,
});

const {
  sessionRouteReady,
  bootstrapLoading,
  runInitialBootstrap,
  retryBootstrap,
  resetBootstrapState,
} = sessionBootstrap;
function locateAssetInRack(asset: AssetDetail) {
  const allocation = asset.rack_allocation;
  if (!allocation?.rack || !can("racks.view")) return;
  facilities.schedulePendingRackLocate(asset.id, allocation.rack);
  const query: Record<string, string> = {
    rack: String(allocation.rack),
    ...(allocation.data_center_id ? { data_center: String(allocation.data_center_id) } : {}),
    ...(allocation.server_room_id ? { room: String(allocation.server_room_id) } : {}),
  };
  openRackSection("view", query);
}
function openRackAssetDetail(assetId: number, rackId: number) {
  if (!can("assets.view")) return;
  focusedRackId.value = rackId;
  return openAssetDetail(assetId);
}
function closeAssetDetail() {
  invalidateAssetDetail();
  showAssetDetail.value = false;
  detailAsset.value = null;
}
async function load(systemSettingsAlreadyLoaded = false) {
  if (!authenticated.value || accountSetupRequired.value || !routeIsAllowed()) return;
  const version = beginLoad();
  // These pages own their loading, error and empty states. Avoid stacking the
  // route-level mask on top of their table/card mask during navigation.
  const usesLocalPageLoading =
    page.value === "dashboard" ||
    page.value === "ledger" ||
    page.value === "inventory" ||
    page.value === "settings" ||
    page.value === "asset-config" ||
    page.value === "spares" ||
    page.value === "racks" ||
    page.value === "repairs" ||
    page.value === "licenses" ||
    page.value === "mobile-asset-scan";
  loading.value = !usesLocalPageLoading;
  pageError.value = "";
  try {
    if (page.value === "ledger") await loadAssets(version);
    if (page.value === "dashboard") {
      await loadDashboardData(version);
    }
    if (page.value === "racks" && rackSection.value === "locations") {
      await loadLocationManagement(version);
    } else if (page.value === "racks") {
      await loadRackView(version);
    }
    if (page.value === "repairs") await loadRepairs(version);
    if (page.value === "licenses") await loadLicenses(version);
    if (page.value === "spares") await loadSpareData(version);
    if (page.value === "asset-config") {
      await Promise.all([loadCustomFields(version), loadTags(version)]);
    }
    if (page.value === "settings") {
      if (settingsSection.value === "system") {
        if (!systemSettingsAlreadyLoaded) await loadSystemSettings(version);
      }
      else if (settingsSection.value === "organization" && (can("organization.manage") || can("settings.manage") || can("settings.view"))) {
        if (organizationTab.value === "ldap") {
          await Promise.all([loadLdapConfiguration(version), loadLdapStatus(version)]);
        } else if (organizationTab.value === "departments") {
          await loadDepartments(version);
        } else if (organizationTab.value === "people") {
          await Promise.all([
            loadResponsibilityDirectory(version),
            loadDepartments(version),
          ]);
        } else {
          await loadOrganization(version);
        }
      }
      else if (settingsSection.value === "audit" && can("audit.view"))
        await loadAuditLogs(version);
      else if (settingsSection.value === "dictionaries") {
        // DataDictionaryPage owns its local list loading and cancellation.
      }
      else if (settingsSection.value === "custom-fields")
        await loadCustomFields(version);
      else if (settingsSection.value === "tags")
        await loadTags(version);
      else if (settingsSection.value === "maintenance") {
        // System maintenance has no list data to load.
      }
    }
  } catch (error) {
    console.error(error);
    if (isCurrentLoad(version)) {
      const normalized = normalizeApiError(error);
      pageError.value = normalized.kind === "unknown"
        ? t("common.dataLoadFailed")
        : normalized.message;
      actionMessageType.value = "error";
      actionMessage.value = pageError.value;
    }
  } finally {
    if (isCurrentLoad(version) && !usesLocalPageLoading) loading.value = false;
  }
}
function openProfileSettings() {
  showProfileModal.value = true;
  void loadProfile();
}
function updateViewportHeight() {
  viewportHeight.value = window.innerHeight;
}
function handleGlobalShortcut(event: KeyboardEvent) {
  if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey) return;
  if (event.key.toLowerCase() !== "k") return;
  if (!authenticated.value || accountSetupRequired.value || !can("assets.view")) return;
  const hasBlockingOverlay = Array.from(document.querySelectorAll<HTMLElement>(".el-overlay")).some(
    (el) => el.style.display !== "none" && getComputedStyle(el).display !== "none",
  );
  if (hasBlockingOverlay) return;
  event.preventDefault();
  headerRef.value?.focusGlobalSearch();
}
watch(actionMessage, (message) => {
  if (!message) return;
  const isError = actionMessageType.value === "error";
  ElMessage({
    message,
    type: isError ? "error" : "success",
    duration: 3200,
    showClose: true,
  });
  actionMessage.value = "";
  actionMessageType.value = null;
});
let assetQrRouteRequest = 0;
watch(
  () => ({
    authChecked: authChecked.value,
    authenticated: authenticated.value,
    accountSetupRequired: accountSetupRequired.value,
    routeName: String(route.name || ""),
    assetId: routeQueryValue("asset_id"),
  }),
  async (state) => {
    const assetId = positiveRouteQueryId(state.assetId);
    if (
      !state.authChecked ||
      !state.authenticated ||
      state.accountSetupRequired ||
      state.routeName !== "assets" ||
      !assetId
    ) return;
    const requestId = ++assetQrRouteRequest;
    const forceDesktop = routeQueryValue("desktop") === "1";
    const isMobileViewport = typeof window !== "undefined" && window.innerWidth <= 768;
    if (isMobileViewport && !forceDesktop) {
      await router.replace({ name: "mobile-asset-scan", params: { id: String(assetId) } });
      return;
    }
    const nextQuery = { ...route.query };
    delete nextQuery.asset_id;
    delete nextQuery.asset_no;
    delete nextQuery.desktop;
    await router.replace({ name: "assets", query: nextQuery });
    await nextTick();
    if (requestId !== assetQrRouteRequest || route.name !== "assets") return;
    await openAssetDetail(assetId);
  },
  { immediate: true },
);
watch(
  () => route.fullPath,
  (_fullPath, previousPath) => {
    if (!authenticated.value || !sessionRouteReady.value || accountSetupRequired.value) return;
    const previousRoute = previousPath ? router.resolve(previousPath) : null;
    // Rack/device selection changes the URL without invalidating the rack list.
    const rackSelectionOnly = route.name === "racks-view"
      && previousRoute?.name === "racks-view"
      && rackViewQueryKey({ ...route.query, rack: undefined })
        === rackViewQueryKey({ ...previousRoute.query, rack: undefined });
    const inventoryPositionOnly = route.name === "inventory" && previousRoute?.name === "inventory";
    const warrantyFilterOnly = route.name === "repairs"
      && previousRoute?.name === "repairs"
      && route.query.tab === "warranty"
      && previousRoute.query.tab === "warranty";
    if (route.name !== "racks-view") facilities.clearPendingRackLocate();
    if (!rackSelectionOnly && !inventoryPositionOnly && !warrantyFilterOnly) closeTransientUi();
    if (!ensureRouteAccess()) return;
    const queryNormalized = syncRouteState();
    if (!sidebarCollapsed.value) openActiveSidebarSubmenu();
    if (queryNormalized || rackSelectionOnly || inventoryPositionOnly || warrantyFilterOnly) return;
    void load();
    resetMainScroll();
  },
  { immediate: true },
);
onMounted(async () => {
  backupOperations.start();
  void loadBranding();
  window.addEventListener("resize", updateViewportHeight);
  window.addEventListener("keydown", handleGlobalShortcut);
  if (!props.startSignedOut) await runInitialBootstrap();
});
onBeforeUnmount(() => {
  ElMessage.closeAll();
  ElMessageBox.close();
  backupOperations.stop();
  window.removeEventListener("resize", updateViewportHeight);
  window.removeEventListener("keydown", handleGlobalShortcut);
  apiClient.dispose();
  resetBootstrapState();
});

// Page components receive refs and handlers through this stable context. The
// shell keeps ownership of authentication/navigation while page-specific
// markup can evolve independently without changing API contracts.
const pageContext = {
  request,
  confirmAction,
  downloadFile: download,
  systemMaintenance: {
    request,
    downloadFile: download,
    confirmAction,
    can,
    formatDateTime,
    reload: () => window.location.reload(),
  },
  currentUsername: username,
  currentAccountId: auth.accountId,
  actionMessage,
  actionMessageType,
  inventoryTaskId,
  clearRouteQuery,
  updateRouteQuery,
  loading, dashboard, assets,
  dashboardDate, dashboardDateTime, handleMenuSelect,
  goToAssets, goToRepairs, goToLicenses,
  dashboardLoading, dashboardError, dashboardUpdatedAt, refreshDashboard,
  openAssetConfiguration, openDictionarySection,
  openAssetDetail, refreshOpenAssetDetail, openRackSection,
  assetSearch, searchLedger, assetSortField, assetSortOrder, changeAssetSort, assetColumnOptions, assetDynamicColumnOptions, visibleAssetColumns,
  assetFilters, assetListLoading, assetListError, refreshAssetList, setActionMessage, exportingAssets, resetAssetFilters,
  draftCustomFilters, appliedCustomFilters, applyAssetCustomFilters,
  assetFilterCustomFieldSchema, assetFilterCustomSchemaLoading, assetFilterCustomSchemaError,
  retryAssetFilterCustomSchema,
  assetTagFilter, tags, assetListCustomSchemaLoading, assetListCustomSchemaError,
  retryAssetListCustomSchema,
  departments, departmentLoading, departmentError, retryDepartments,
  people, peopleLoading, peopleError, retryPeople,
  toggleAssetColumn, resetAssetColumns, visibleAssetColumnOptions, can,
  openNewAssetModal, selectedAssetIds, assetBatchDeleteSaving, assetBatchDeleteResult, showAssetBatchDeleteResult,
  assetBatchAssignmentSaving, assetBatchAssignmentError, assetBatchAssignmentResult, showAssetBatchAssignmentResult,
  assetLabelPrintLoading, loadAllAssetsForLabels,
  batchAssignAssets, closeAssetBatchAssignmentResult,
  deleteSelectedAssets, closeAssetBatchDeleteResult, exportAssets,
  registerFaultFromSelection, downloadImportTemplate, openImportDialog,
  handleElementAssetSelection, clearAssetSelection, assetValue, openAssetClone, openAssetEditor,
  deleteAsset, restoreAsset, assetPage, assetPageSize, assetCount, changeAssetPage,
  changeAssetPageSize,
  repairListLoading, repairListError,
  repairKeyword, searchRepairs, repairStatus, repairStart, repairEnd,
  onRepairStatusChange, onRepairDateChange, resetRepairFilters, retryRepairList,
  exportRepairs, exportingRepairs, openFaultModal, repairRows, openRepairModal, formatDateTime,
  repairPage, repairPageSize, repairCount, changeRepairPage,
  changeRepairPageSize,
  showRepairPartUsageModal, repairPartUsageForm, repairPartUsageItems, repairPartUsagePage,
  repairPartUsagePageSize, repairPartUsageTotal, repairPartUsageLoading, repairPartUsageError,
  repairPartUsageSaving, repairPartUsageOptions, repairPartUsageOptionsLoading, repairPartUsageOptionsError,
  repairPartUsageStocks, repairPartUsageStocksLoading, repairPartUsageStocksError,
  repairPartUsageSourceOptions, openRepairPartUsageModal, loadRepairPartUsageHistory,
  loadRepairPartUsageOptions, scheduleRepairPartUsagePartSearch, loadRepairPartUsageStocks,
  changeRepairPartUsageSource, changeRepairPartUsagePart, saveRepairPartUsage,
  retryRepairPartUsageHistory, changeRepairPartUsagePage,
  licenseKeyword, searchLicenses, licenseStatus, licenseManufacturer, licenseManufacturerOptions, licenseManufacturerFilterOptions, licenseListLoading, licenseListError,
  licenseFormError, licenseFormErrors, clearLicenseFormErrors, exportingLicenses,
  resetLicenseFilters, retryLicenseList, deletingLicenseId, exportLicenses,
  openLicenseModal, deleteLicense, licenses, licensePage,
  licensePageSize, licenseCount, changeLicensePage, changeLicensePageSize,
  spareParts, sparePartCount,
  sparePage, sparePageSize,
  spareSearch, spareCategory, spareManufacturer, spareListDataCenter, spareListRoom,
  spareRooms, spareCategories,
  sparePartForm, sparePartFormError, sparePartFormErrors, editingSparePart, showSparePartModal, spareSaving, deletingSparePartId,
  spareListLoading, spareListError, exportingSpares, openSparePartModal, saveSparePart,
  deleteSparePart, searchSpareParts, resetSpareFilters, retrySpareList, changeSparePage, changeSparePageSize, exportSpareParts, exportSpareTransactions,
  openSpareOperation, spareOperationType, spareOperationForm, showSpareOperationModal,
  spareOperationSaving, spareOperationError, spareOperationFormErrors, spareOperationCurrentQuantity, spareOperationLocationLabel,
  spareOperationLocationLocked, spareTransactionFilters, saveSpareOperation, spareOperationLabel,
  stockLocations, stockLocationLoadingByPart, stockLocationErrorByPart,
  stockLocationTotalsByPart, stockLocationLoadedByPart, loadStockLocations, transactionRows, transactionCount,
  transactionPage, transactionPageSize, transactionLoading, transactionError, loadTransactions,
  changeTransactionPage, changeTransactionPageSize,
  ...facilityPageContext,
  rackSection, deviceTypes, openRackAssetDetail,
  showAssetDetail, detailAsset, detailLoading, detailError, retryAssetDetail, invalidateAssetDetail, closeAssetDetail,
  assetAuditItems, assetAuditLoading, assetAuditError, assetAuditCanView,
  assetAuditPage, assetAuditPageSize, assetAuditTotal, retryAssetAudit,
  changeAssetAuditPage, changeAssetAuditPageSize,
  inventoryHistoryItems, inventoryHistoryLatest, inventoryHistoryPage, inventoryHistoryPageSize,
  inventoryHistoryTotal, inventoryHistoryLoading, inventoryHistoryError, inventoryHistoryCanView,
  retryInventoryHistory, changeInventoryHistoryPage, changeInventoryHistoryPageSize,
  responsibilityHistoryItems, responsibilityHistoryPage, responsibilityHistoryPageSize,
  responsibilityHistoryTotal, responsibilityHistoryLoading, responsibilityHistoryError, responsibilityHistoryCanView,
  retryResponsibilityHistory, changeResponsibilityHistoryPage, changeResponsibilityHistoryPageSize,
  responsibilitySubjects, responsibilitySubjectsLoading, responsibilitySubjectsError, loadResponsibilitySubjects,
  responsibilityActionSaving, responsibilityActionError, responsibilityActionFieldErrors,
  clearResponsibilityActionErrors, clearResponsibilityActionFieldError, assignAsset, returnAsset, transferAsset,
  settingsSection, organizationTab, changeOrganizationTab, systemSettingsTab, changeSystemSettingsTab,
  organizationSettings,
  systemSettings, systemSettingsForm, systemSettingsLoading,
  canUseSystemSettings,
  canManageReferences,
  hasGlobalWrite,
  systemSettingsSaving, systemSettingsError, systemSettingsFormErrors, systemSettingsDirty,
  systemSmtpTesting, systemSmtpTestRecipient, systemWebhookTesting,
  loadSystemSettings, retrySystemSettings, resetSystemSettingsForm, saveSystemSettings, testSystemSmtp, testSystemWebhook,
  auditFilters, auditListLoading, auditListError,
  loadAuditLogs, retryAuditLogs, searchAuditLogs, auditLogs, auditPage, auditPageSize, auditCount,
  changeAuditPage, changeAuditPageSize,
  customFieldActive, customFieldSearch, customFieldType, customFieldGlobal, customFieldTableItems, customFieldPage, customFieldPageSize, customFieldCount, customFieldListLoading, customFieldListError,
  customFieldOptionLoading, customFieldOptionError, customFieldOptionPage, customFieldOptionPageSize, customFieldOptionTotal,
  customFieldSaving, customFieldOptionSaving, changeCustomFieldOptionPage, changeCustomFieldOptionPageSize,
  customFieldActionId, customFieldOptionActionId, loadCustomFields, retryCustomFieldList, refreshCustomFieldList, changeCustomFieldPage, changeCustomFieldPageSize, loadCustomFieldOptions, retryCustomFieldOptions, customFields,
  openCustomFieldModal, saveCustomField, toggleCustomField, deleteCustomField,
  openCustomFieldOptionModal, saveCustomFieldOption, deleteCustomFieldOption,
  customFieldForm, customFieldFormErrors, showCustomFieldModal, editingCustomField, customFieldOptionForm,
  customFieldOptionFormErrors,
  showCustomFieldOptionModal, editingCustomFieldOption, tagSearch, tagActive, tagTableItems, tagPage, tagPageSize, tagCount, tagListLoading, tagListError, tagSaving, tagActionId,
  loadTags, retryTagList, refreshTagList, changeTagPage, changeTagPageSize, openTagModal, saveTag, toggleTag, deleteTag, tagForm, tagFormErrors, showTagModal, editingTag,
  manufacturers,
  assetModels, assetModelsLoading, assetModelsError, retryAssetModels,
  showAssetModal, assetModalMode, editingAsset, assetForm, assetStatusOptions, activeDeviceTypes,
  assetFormLoading, assetFormLoadError, assetFormSaving, assetFormFieldErrors,
  assetCloneCustomValueWarning,
  retryAssetFormLoad, clearAssetFormErrors,
  assetCustomFieldSchema,
  assetCustomSchemaLoading, assetCustomSchemaError, retryAssetCustomSchema, updateAssetCustomFieldValue,
  depreciationStartTouched, enableDepreciation, markDepreciationStartTouched, syncDepreciationStartFromPurchase,
  syncAssetDeviceType, manufacturerOptions, activeDataCenters, changeAssetDataCenter,
  assetRoomOptions, changeAssetRoom, assetRackOptions, changeAssetRack, setAssetRackMounted,
  saveAsset,
} satisfies PageContext;
const overlayAssetDetail = {
  page,
  showAssetDetail,
  detailAsset,
  detailLoading,
  detailError,
  inventoryHistory: {
    inventoryHistoryItems,
    inventoryHistoryLatest,
    inventoryHistoryPage,
    inventoryHistoryPageSize,
    inventoryHistoryTotal,
    inventoryHistoryLoading,
    inventoryHistoryError,
    inventoryHistoryCanView,
      retryInventoryHistory,
      changeInventoryHistoryPage,
      changeInventoryHistoryPageSize,
  },
  responsibilityHistory: {
    responsibilityHistoryItems,
    responsibilityHistoryPage,
    responsibilityHistoryPageSize,
    responsibilityHistoryTotal,
    responsibilityHistoryLoading,
    responsibilityHistoryError,
    responsibilityHistoryCanView,
    retryResponsibilityHistory,
    changeResponsibilityHistoryPage,
    changeResponsibilityHistoryPageSize,
  },
};
const isStandaloneMobile = computed(() => Boolean(route.meta.standaloneMobile));
const globalOverlayLoaded = ref(false);
const hasOpenGlobalOverlay = computed(() => Boolean(
  showAssetDetail.value ||
  showAssetModal.value ||
  showImportDialog.value ||
  facilities.hasOpenGlobalModal.value ||
  showLicenseModal.value ||
  showFaultModal.value ||
  showRepairModal.value ||
  showProfileModal.value ||
  showPasswordModal.value,
));
watch(hasOpenGlobalOverlay, (isOpen) => {
  if (isOpen) globalOverlayLoaded.value = true;
}, { immediate: true });
</script>

<template>
  <el-config-provider :locale="elementPlusLocale">
  <BackupMaintenanceScreen v-if="backupOperations.receipt.value && !backupOperations.submitting.value && !authenticated" :monitor="backupOperations" inline @continue="finishBackupOperation" />
  <div v-else-if="bootstrapError" class="loading-screen bootstrap-error-screen" role="alert">
    <el-result icon="error" :title="t('auth.bootstrapFailed')" :sub-title="t('auth.bootstrapFailedDescription')">
      <template #extra>
        <el-button type="primary" :loading="bootstrapLoading" :disabled="bootstrapLoading" @click="retryBootstrap">
          {{ t('common.retry') }}
        </el-button>
      </template>
    </el-result>
  </div>
  <div v-else-if="!authChecked || (authenticated && hasBusinessCapability && !accountSetupRequired && !sessionRouteReady)" class="loading-screen" role="status">{{ t("common.checkingLogin") }}</div>
  <LoginScreen
    v-else-if="!authenticated"
    v-model:username="username"
    v-model:password="password"
    v-model:two-factor-code="twoFactorCode"
    :branding-logo="brandingLogo"
    :is-custom-logo="hasCustomBrandingLogo"
    :branding-display-name="branding.display_name"
    :logging-in="loggingIn"
    :login-error="loginError"
    :two-factor-required="twoFactorRequired"
    :two-factor-verifying="twoFactorVerifying"
    :two-factor-error="twoFactorError"
    @login="login"
    @verify-two-factor="verifyTwoFactor"
    @cancel-two-factor="cancelTwoFactor"
    @logo-error="brandingImageFailed('logo')"
  />
  <main v-else-if="twoFactorSetupRequired && !passwordChangeRequired" class="loading-screen">
    <section class="two-factor-enrollment">
      <h1>{{ t("security.twoFactorTitle") }}</h1>
      <p>{{ t("settings.twoFactorSetupRequiredBanner") }}</p>
      <AccountSecurityPanel :request="request" active enrollment-required @two-factor-enabled="retryBootstrap" />
      <el-button @click="logout">{{ t("auth.logout") }}</el-button>
    </section>
  </main>
  <div v-else-if="!passwordChangeRequired && !hasBusinessCapability" class="loading-screen" role="status">
    <el-result icon="warning" :title="t('auth.noPermissionsTitle')" :sub-title="t('auth.noPermissionsDescription')">
      <template #extra>
        <el-button type="primary" @click="logout">{{ t('auth.logout') }}</el-button>
      </template>
    </el-result>
  </div>
  <div v-else-if="isStandaloneMobile" class="mobile-scan-shell">
    <el-result v-if="accessDenied" icon="403" :title="t('api.forbidden')" />
    <router-view v-else v-slot="{ Component }">
      <component :is="Component" :context="pageContext" />
    </router-view>
  </div>
  <el-container
    v-else
    class="shell"
    :class="{ 'sidebar-collapsed': sidebarCollapsed }"
  >
    <AppSidebar
      ref="sidebarRef"
      :collapsed="sidebarCollapsed"
      :active-menu="activeMenu"
      :branding-logo="brandingLogo"
      :is-custom-logo="hasCustomBrandingLogo"
      :branding-display-name="branding.display_name"
      :can="can"
      :can-use-system-settings="canUseSystemSettings"
      @toggle="toggleSidebar"
      @select="handleMenuSelect"
      @logo-error="brandingImageFailed('logo')"
    />
    <el-container class="shell-main">
      <AppHeader
        ref="headerRef"
        v-model:asset-lookup="assetLookup"
        :page-title="pageTitle"
        :parent-title="pageParentTitle"
        :request="request"
        :can="can"
        :username="username"
        :user-name="userName"
        :user-initials="userInitials"
        :auth-source="authSource"
        :locale-saving="localeSaving"
        @search="lookupAsset"
        @select-notification="handleNotificationSelect"
        @change-locale="persistLocalePreference"
        @open-profile="openProfileSettings"
        @open-password="openPasswordModal"
        @logout="logout"
      />
      <el-main class="main ep-main" :class="{ 'dashboard-host': page === 'dashboard' }">
        <div class="app-route-shell" v-loading="loading" :aria-busy="loading ? 'true' : 'false'">
          <ApiErrorAlert :message="pageError" />
          <div class="app-route-view">
            <el-result v-if="accessDenied" icon="403" :title="t('api.forbidden')" />
            <router-view v-else v-slot="{ Component }">
              <component :is="Component" :context="pageContext" />
            </router-view>
          </div>
        </div>
        <GlobalOverlayHost
          v-if="globalOverlayLoaded"
          :request="request"
          :asset-context="pageContext"
          :asset-detail="overlayAssetDetail"
          :assets="assetsApi"
          :facilities="facilities"
          :licenses="licensesApi"
          :repairs="repairs"
          :auth="overlayAuth"
          :locate-asset-in-rack="locateAssetInRack"
        />
      </el-main>
    </el-container>
  </el-container>
  </el-config-provider>
</template>

<style scoped>
.two-factor-enrollment {
  width: min(100%, 36rem);
  text-align: start;
}
</style>
