import type {
  AssetStatus,
  InventoryResolutionAction,
  InventoryResolutionStatus,
  InventoryStatus,
  InventoryTaskStatus,
  LicenseStatus,
  RackStatus,
  RepairPartUsageSource,
  SpareUnit,
  StockOperationType,
} from "./business-enums";

export type {
  AssetStatus,
  InventoryResolutionAction,
  InventoryResolutionStatus,
  InventoryStatus,
  InventoryTaskStatus,
  LicenseStatus,
  RackStatus,
  RepairPartUsageSource,
  SpareUnit,
  StockOperationType,
} from "./business-enums";

export type Page =
  | "dashboard"
  | "ledger"
  | "asset-config"
  | "racks"
  | "repairs"
  | "licenses"
  | "spares"
  | "inventory"
  | "settings"
  | "mobile-asset-scan"
  | "placeholder";

export type SystemLocale = "zh-CN" | "en-US";
export type CurrencyCode = "CNY" | "USD" | "EUR" | "GBP" | "JPY" | "HKD";
export type DateFormat = "YYYY-MM-DD" | "DD/MM/YYYY" | "MM/DD/YYYY";
export type SmtpSecurityMode = "none" | "starttls" | "ssl";
export type WebhookProvider = "wecom" | "dingtalk" | "feishu" | "generic";
export type AssetNoResetPolicy = "never" | "yearly" | "monthly";
export type TwoFactorPolicy = "optional" | "admins" | "all_local";
export type WebhookAlertKind = "maintenance" | "license" | "fault" | "inventory" | "spare";
export type SystemSettingKey =
  | "email_digest_enabled"
  | "email_digest_people"
  | "email_digest_recipients"
  | "application_url"
  | "default_page_size"
  | "default_asset_status"
  | "default_locale"
  | "date_format"
  | "currency"
  | "asset_no_auto_enabled"
  | "asset_no_prefix"
  | "asset_no_pattern"
  | "asset_no_seq_digits"
  | "asset_no_next_seq"
  | "asset_no_reset_policy"
  | "default_depreciation_years"
  | "default_residual_rate"
  | "default_rack_total_u"
  | "password_min_length"
  | "password_expiry_days"
  | "login_max_attempts"
  | "login_window_seconds"
  | "login_lock_seconds"
  | "password_require_complexity"
  | "two_factor_policy"
  | "session_idle_timeout_minutes"
  | "smtp_enabled"
  | "smtp_host"
  | "smtp_port"
  | "smtp_security_mode"
  | "smtp_username"
  | "smtp_from_email"
  | "smtp_from_name"
  | "smtp_timeout"
  | "smtp_allow_insecure_tls"
  | "notify_maintenance"
  | "maintenance_expiry_days"
  | "notify_license_expiry"
  | "license_expiry_days"
  | "notify_open_faults"
  | "notify_overdue_inventory"
  | "notify_low_spare_stock"
  | "webhook_enabled"
  | "webhook_provider"
  | "webhook_timeout"
  | "webhook_realtime_fault"
  | "webhook_alert_kinds";
export type SystemSettingOption = { value: string | number | boolean; label: string };
export type SystemSettingDefinition = {
  key: SystemSettingKey;
  label: string;
  type: "integer" | "enum" | "boolean" | "string" | "email" | "emails" | "people";
  section: "general" | "security" | "smtp" | "notifications";
  default: string | number | boolean | Array<string | number>;
  options: SystemSettingOption[];
  help_text: string;
};
export type SystemSettingsForm = {
  email_digest_enabled: boolean;
  email_digest_people: number[];
  email_digest_recipients: string[];
  application_url: string;
  default_page_size: number;
  default_asset_status: AssetStatus;
  default_locale: SystemLocale;
  date_format: DateFormat;
  currency: CurrencyCode;
  asset_no_auto_enabled: boolean;
  asset_no_prefix: string;
  asset_no_pattern: string;
  asset_no_seq_digits: number;
  asset_no_next_seq: number;
  asset_no_reset_policy: AssetNoResetPolicy;
  default_depreciation_years: number;
  default_residual_rate: number;
  default_rack_total_u: number;
  password_min_length: number;
  password_expiry_days: number;
  login_max_attempts: number;
  login_window_seconds: number;
  login_lock_seconds: number;
  password_require_complexity: boolean;
  two_factor_policy: TwoFactorPolicy;
  session_idle_timeout_minutes: number;
  smtp_enabled: boolean;
  smtp_host: string;
  smtp_port: number;
  smtp_security_mode: SmtpSecurityMode;
  smtp_username: string;
  smtp_password: string;
  smtp_from_email: string;
  smtp_from_name: string;
  smtp_timeout: number;
  smtp_allow_insecure_tls: boolean;
  notify_maintenance: boolean;
  maintenance_expiry_days: number;
  notify_license_expiry: boolean;
  license_expiry_days: number;
  notify_open_faults: boolean;
  notify_overdue_inventory: boolean;
  notify_low_spare_stock: boolean;
  webhook_enabled: boolean;
  webhook_provider: WebhookProvider;
  webhook_timeout: number;
  webhook_realtime_fault: boolean;
  webhook_alert_kinds: WebhookAlertKind[];
  webhook_url: string;
  webhook_secret: string;
  webhook_clear_url: boolean;
  webhook_clear_secret: boolean;
};
export type SystemSettings = Omit<
  SystemSettingsForm,
  "smtp_password" | "webhook_url" | "webhook_secret" | "webhook_clear_url" | "webhook_clear_secret"
> & {
  /** Runtime timezone inherited from the operating system; not editable. */
  timezone: string;
  smtp_password_configured: boolean;
  webhook_url_configured: boolean;
  webhook_secret_configured: boolean;
};

export type GeneralSettings = {
  default_page_size: number;
  default_asset_status: AssetStatus;
  default_locale: SystemLocale;
  date_format: DateFormat;
  currency: CurrencyCode;
  asset_no_auto_enabled: boolean;
  asset_no_prefix: string;
  asset_no_pattern: string;
  asset_no_seq_digits: number;
  asset_no_next_seq: number;
  asset_no_reset_policy: AssetNoResetPolicy;
  default_depreciation_years: number;
  default_residual_rate: number;
  default_rack_total_u: number;
};

export type SecuritySettings = {
  password_min_length: number;
  password_expiry_days: number;
  login_max_attempts: number;
  login_window_seconds: number;
  login_lock_seconds: number;
  password_require_complexity: boolean;
  two_factor_policy: TwoFactorPolicy;
  session_idle_timeout_minutes: number;
};

export type SmtpSettings = {
  enabled: boolean;
  host: string;
  port: number;
  security_mode: SmtpSecurityMode;
  username: string;
  from_email: string;
  from_name: string;
  timeout: number;
  allow_insecure_tls: boolean;
  password_configured: boolean;
};

export type InAppNotificationSettings = {
  notify_maintenance: boolean;
  maintenance_expiry_days: number;
  notify_license_expiry: boolean;
  license_expiry_days: number;
  notify_open_faults: boolean;
  notify_overdue_inventory: boolean;
  notify_low_spare_stock: boolean;
};

export type EmailDigestSettings = {
  email_digest_enabled: boolean;
  email_digest_people: number[];
  email_digest_recipients: string[];
  application_url: string;
};

export type WebhookSettings = {
  enabled: boolean;
  provider: WebhookProvider;
  timeout: number;
  realtime_fault: boolean;
  alert_kinds: WebhookAlertKind[];
  url_configured: boolean;
  secret_configured: boolean;
};

export type NotificationSettings = {
  in_app: InAppNotificationSettings;
  email_digest: EmailDigestSettings;
  webhook: WebhookSettings;
};

export type RuntimeSettings = {
  timezone: string;
};

export type SystemSettingsSnapshot = {
  revision?: number;
  schema_version: number;
  general: GeneralSettings;
  security: SecuritySettings;
  smtp: SmtpSettings;
  notifications: NotificationSettings;
  runtime: RuntimeSettings;
  /** Deprecated transition-only metadata; form code must not consume it. */
  definitions?: SystemSettingDefinition[];
};

export type SystemSettingsPatch = {
  general?: Partial<GeneralSettings>;
  security?: Partial<SecuritySettings>;
  smtp?: Partial<Omit<SmtpSettings, "password_configured">> & { password?: string };
  notifications?: {
    in_app?: Partial<InAppNotificationSettings>;
    email_digest?: Partial<EmailDigestSettings>;
    webhook?: Partial<Omit<WebhookSettings, "url_configured" | "secret_configured">> & {
      url?: string;
      secret?: string;
      clear_url?: boolean;
      clear_secret?: boolean;
    };
  };
};

export type AssetNextNoResponse = {
  enabled: boolean;
  prefix: string;
  pattern: string;
  seq_digits: number;
  next_seq: number;
  previews: string[];
};

export type AssetBatchCreateResultItem = {
  index: number;
  id: number | null;
  asset_no: string;
  name: string;
  serial_number: string;
  success: boolean;
  code: string;
  reason: string;
};

export type AssetBatchCreateResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: AssetBatchCreateResultItem[];
  created_assets: Asset[];
};

export type BackupEntry = {
  id: string;
  filename: string;
  backup_type: "manual" | "pre_restore" | string;
  created_at: string;
  size: number;
  database_engine: string;
  database_name: string;
  media_included: boolean;
  format_version: number;
  application_version: string;
  git_revision: string;
  migration_state: string[];
  database_storage_engines?: string[];
  transaction_consistency_warning?: string;
  checksum: string;
  valid: boolean;
  validation_error: string;
  media_reference_validation?: "verified" | "legacy_unverified" | "failed";
};

export type BackupListResponse = { results: BackupEntry[] };

export type BackupRestoreResult = {
  ok: boolean;
  filename: string;
  safety_backup: string;
  database_status: string;
  media_status: string;
  sessions_invalidated: number;
  audit_recorded: boolean;
  warnings: string[];
};

export type DictionaryItem = { revision?: number;
  id: number;
  name: string;
  code?: string | null;
  color?: string;
  is_active: boolean;
  assets_count?: number;
  custom_fields_count?: number;
  default_fieldset?: number | null;
  default_fieldset_name?: string | null;
  licenses_count?: number;
  spare_parts_count?: number;
  created_at?: string;
  updated_at?: string;
};
export type Department = { revision?: number;
  id: number;
  name: string;
  code: string;
  parent: number | null;
  parent_name?: string | null;
  people_count?: number;
  created_at?: string;
  updated_at?: string;
};
export type SparePartCategory = DictionaryItem & { code: string; spare_parts_count: number };
export type Manufacturer = { revision?: number; id: number; name: string; code: string | null; is_active: boolean };
export type AssetModel = { revision?: number;
  id: number;
  name: string;
  manufacturer: number;
  manufacturer_name: string | null;
  device_type: number;
  device_type_name: string | null;
  model_number: string;
  fieldset: number | null;
  fieldset_name: string | null;
  effective_fieldset: { id: number; name: string; inherited: boolean } | null;
  default_warranty_months: number | null;
  expected_life_months: number | null;
  notes: string;
  is_active: boolean;
  assets_count?: number;
  created_at?: string;
  updated_at?: string;
};
export type SparePartFormState = {
  code: string;
  name: string;
  category: string;
  manufacturer: string;
  model: string;
  specification: string;
  unit: SpareUnit;
  initial_quantity: number;
  initial_data_center: string;
  initial_server_room: string;
  current_quantity: number;
  safety_stock: number;
  storage_location: string;
  notes: string;
};
export type CustomFieldOption = { revision?: number; id: number; field?: number; value: string; label: string; sort_order: number; is_active: boolean };
export type CustomFieldFormat =
  | "any"
  | "alpha"
  | "alpha_dash"
  | "numeric"
  | "alpha_numeric"
  | "email"
  | "date"
  | "url"
  | "ip"
  | "ipv4"
  | "ipv6"
  | "mac"
  | "regex";
export type CustomFieldValidationConfig = {
  format?: CustomFieldFormat;
  pattern?: string;
  min_length?: number;
  max_length?: number;
  min_items?: number;
  max_items?: number;
};
export type CustomFieldInitialOption = {
  value: string;
  label: string;
  sort_order: number;
  is_active: boolean;
};
export type CustomField = { revision?: number;
  id: number;
  key: string;
  name: string;
  field_type: "text" | "textarea" | "number" | "date" | "select" | "multiselect" | "boolean";
  field_type_label?: string;
  default_value: string;
  is_active: boolean;
  help_text: string;
  placeholder: string;
  form_visible: boolean;
  detail_visible: boolean;
  list_visible: boolean;
  filterable: boolean;
  is_global?: boolean;
  global_required?: boolean;
  global_group?: string;
  global_sort_order?: number;
  validation_config: CustomFieldValidationConfig;
  fieldsets_count?: number;
  assets_count?: number;
  options?: CustomFieldOption[];
};
export type CustomFieldSchema = CustomField & { required: boolean; sort_order: number; group: string };
export type CustomFieldSetItem = {
  id?: number;
  field: number;
  field_key?: string;
  field_name?: string;
  field_type?: CustomField["field_type"];
  field_is_active?: boolean;
  field_form_visible?: boolean;
  field_is_global?: boolean;
  required: boolean;
  group: string;
  sort_order: number;
};
export type CustomFieldSet = { revision?: number;
  id: number;
  name: string;
  description: string;
  is_active: boolean;
  items: CustomFieldSetItem[];
  models_count: number;
  device_types_count: number;
  assets_count: number;
  created_at?: string;
  updated_at?: string;
};
export type CustomFieldFilterOperator = "contains" | "eq" | "gte" | "lte";
export type AssetCustomFilter = {
  fieldKey: string;
  operator: CustomFieldFilterOperator;
  value: string;
};
export type AssetSortField = "asset_no" | "name" | "serial_number";
export type AssetSortOrder = "ascending" | "descending" | null;
export type CustomFieldForm = {
  key: string;
  name: string;
  field_type: CustomField["field_type"];
  default_value: string;
  is_active: boolean;
  help_text: string;
  placeholder: string;
  form_visible: boolean;
  detail_visible: boolean;
  list_visible: boolean;
  filterable: boolean;
  is_global: boolean;
  global_required: boolean;
  global_group: string;
  global_sort_order: number;
  validation_config: CustomFieldValidationConfig;
  initial_options: CustomFieldInitialOption[];
};
export type Tag = { revision?: number; id: number; name: string; is_active: boolean; assets_count?: number; created_at?: string; updated_at?: string };
export type AssetCustomFieldValue = CustomFieldSchema & { value: string | number | boolean | string[] | null };
export type AssetDisposal = {
  disposed_on: string;
  reason: string;
  method: string;
  operator_name: string;
  notes: string;
  created_at: string;
};
export type AssetDisposalInput = {
  disposed_on: string;
  reason: string;
  method: string;
  notes?: string;
};
export type DataCenter = { revision?: number;
  id: number;
  name: string;
  address?: string;
  is_active: boolean;
  assets_count?: number | null;
  rooms_count?: number;
  created_at?: string;
  updated_at?: string;
};
export type DashboardStatus = { status: AssetStatus; label: string; count: number; color: string };
export type DashboardDataCenterCapacity = {
  data_center_id: number;
  data_center: string;
  used_u: number | null;
  total_u: number;
  utilization: number | null;
};
export type DashboardRoomCapacity = {
  room_id: number;
  data_center: string;
  room: string;
  used_u: number | null;
  total_u: number;
  utilization: number | null;
};
export type DashboardAlert = {
  id: number;
  asset_id: number;
  asset_no: string;
  asset_name: string;
  title: string;
  occurred_at: string;
  level: string;
};
export type DashboardExpiration = {
  asset_id: number;
  asset_no: string;
  asset_name: string;
  expiry_date: string;
  days_remaining: number;
  label: string;
};
export type DashboardTypeDistribution = {
  device_type_id?: number | null;
  type: string;
  label: string;
  count: number;
  color: string;
};
export type DashboardDataCenterOverview = {
  data_center_id: number;
  data_center: string;
  room_count: number;
  asset_count: number;
  rack_count: number;
  total_u: number;
  used_u: number | null;
  free_u: number | null;
  utilization: number | null;
};
export type DashboardRackCapacity = {
  id: number;
  code: string;
  data_center: string;
  data_center_id: number;
  server_room: string;
  server_room_id: number;
  total_u: number;
  used_u: number | null;
  free_u: number | null;
  utilization: number | null;
  device_count: number | null;
};
export type DashboardInventorySummary = {
  task_id: number;
  task_name: string;
  status: InventoryTaskStatus;
  total: number;
  checked: number;
  pending: number;
  normal: number;
  abnormal: number;
  completion_rate: number;
  checked_racks?: number;
  total_racks?: number;
  latest_date: string | null;
};
export type DashboardRecentChange = {
  id: number;
  action: string;
  asset_id: number;
  asset_no: string;
  asset_name: string;
  location: string;
  actor_name: string;
  created_at: string;
};
export type DashboardLicenseSummary = {
  total: number;
  normal: number;
  expiring: number;
  expired: number;
};
export type OperationalAlertLevel = "critical" | "warning" | "notice";
export type OperationalAlert = {
  id: string;
  kind: "maintenance" | "license" | "fault" | "inventory" | "spare" | string;
  state: string;
  level: OperationalAlertLevel;
  entity_id: number;
  asset_id?: number;
  asset_no?: string;
  asset_name?: string;
  name?: string;
  code?: string;
  reference?: string;
  due_date?: string;
  due_at?: string;
  occurred_at?: string;
  days_remaining?: number;
  days_overdue?: number;
  pending_count?: number;
  quantity?: number;
  safety_stock?: number;
  used_count?: number;
  authorized_count?: number;
};
export type OperationalAlertSummary = {
  total: number;
  critical: number;
  warning: number;
  notice: number;
};
export type OperationalAlertsResponse = {
  generated_at: string;
  summary: OperationalAlertSummary;
  alerts: OperationalAlert[];
};
export type DepreciationStatus = "unconfigured" | "not_started" | "depreciating" | "fully_depreciated";
export type DepreciationInfo = {
  method: string | null;
  start_date: string | null;
  years: number | null;
  residual_rate: string | null;
  original_value: string | null;
  residual_value: string | null;
  monthly_depreciation: string | null;
  accumulated_depreciation: string | null;
  net_book_value: string | null;
  elapsed_months: number | null;
  total_months: number | null;
  progress: string | null;
  status: DepreciationStatus;
};
export type AssetDepreciationSummary = Pick<DepreciationInfo, "status" | "net_book_value" | "accumulated_depreciation">;
export type DashboardOnboarding = {
  has_locations: boolean;
  has_organization: boolean;
  has_device_types: boolean;
  has_assets: boolean;
};

export type DashboardOverview = {
  capacity_restricted?: boolean;
  onboarding?: DashboardOnboarding;
  assets: {
    total: number;
    in_use: number;
    in_stock: number;
    repair: number;
    idle: number;
    retired: number;
  };
  racks: {
    total: number;
    used_u: number | null;
    free_u: number | null;
    device_count: number | null;
    empty_count?: number;
  };
  data_centers?: { total: number };
  expiring: {
    expired?: number;
    within_30_days: number;
    within_60_days?: number;
    within_90_days?: number;
  };
  alerts?: { open_faults: number };
  type_distribution?: DashboardTypeDistribution[];
  status_distribution: DashboardStatus[];
  data_center_capacity?: DashboardDataCenterCapacity[];
  room_capacity?: DashboardRoomCapacity[];
  recent_alerts?: DashboardAlert[];
  upcoming_expirations: DashboardExpiration[];
  data_center_overview?: DashboardDataCenterOverview[];
  rack_capacity?: DashboardRackCapacity[];
  inventory_summary?: DashboardInventorySummary | null;
  recent_changes?: DashboardRecentChange[];
  licenses?: DashboardLicenseSummary;
};

export type AssetNetwork = { id: number; address: string; role: string; is_primary: boolean; status?: string; notes?: string };
export type AssetProcurement = { id: number; purchase_date: string; supplier: string; order_no: string; amount: string | null; notes: string };
export type AssetMaintenance = { id: number; provider: string; contract_no: string; start_date: string | null; expiry_date: string | null; notes: string };
export type Person = { revision?: number;
  id: number;
  account: number | null;
  display_name: string;
  name: string;
  employee_no: string | null;
  department: number | null;
  department_name: string | null;
  email: string;
  organization: string;
  contact: string;
  account_username?: string | null;
  account_email?: string | null;
  notification_email?: string | null;
  is_active: boolean;
  asset_count?: number;
  created_at?: string;
  updated_at?: string;
};
export type PersonOption = Pick<
  Person,
  "id" | "name" | "display_name" | "employee_no" | "department" | "department_name" | "email" | "account_email" | "notification_email" | "is_active"
>;
export type PersonAssetItem = {
  id: number;
  asset_no: string;
  name: string;
  status: AssetStatus;
  serial_number: string;
  device_type_name: string;
  manufacturer_name: string;
  model_name: string;
  location_label: string;
  has_open_fault: boolean;
  can_handoff: boolean;
  block_reason: string;
};
export type PersonAssetsResponse = {
  person: Person;
  total_assigned_count: number;
  visible_count: number;
  restricted_count: number;
  scope_restricted?: boolean;
  results: PersonAssetItem[];
};
export type PersonHandoffResultItem = {
  id: number;
  asset_no: string;
  success: boolean;
  code: string;
  reason: string;
};
export type PersonHandoffResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: PersonHandoffResultItem[];
  remaining_asset_count: number;
  person_disabled: boolean;
  disable_blocked_reason: string;
};
export type PeopleImportRowError = {
  field: string;
  label: string;
  code?: string;
  message: string;
};
export type ImportChangeDetail = {
  field: string;
  label: string;
  old_value: string | boolean | number | null;
  new_value: string | boolean | number | null;
};
export type AssetModelImportRow = {
  line: number;
  name: string;
  valid: boolean;
  errors: unknown;
  values?: Record<string, string | boolean | number | null>;
};
export type AssetModelImportPreview = { total: number; valid: number; invalid: number; rows: AssetModelImportRow[] };
export type PeopleImportRow = {
  line: number;
  employee_no: string;
  name: string;
  department: string;
  operation: "create" | "update" | "unchanged" | "error" | string;
  valid: boolean;
  changes: string[];
  change_details?: ImportChangeDetail[];
  values?: Record<string, string | boolean | number | null>;
  errors: PeopleImportRowError[];
};
export type PeopleImportPreview = {
  filename: string;
  total: number;
  create: number;
  update: number;
  unchanged: number;
  error: number;
  valid: number;
  invalid: number;
  ignored_columns: string[];
  rows: PeopleImportRow[];
};
export type PeopleImportResult = {
  created: number;
  updated: number;
  unchanged: number;
  total: number;
  errors: unknown[];
};
export type DepartmentImportRow = {
  line: number;
  code: string;
  name: string;
  parent_code: string;
  parent: string;
  operation: "create" | "update" | "unchanged" | "error" | string;
  valid: boolean;
  changes: string[];
  change_details?: ImportChangeDetail[];
  errors: PeopleImportRowError[];
};
export type DepartmentImportPreview = {
  filename: string;
  total: number;
  create: number;
  update: number;
  unchanged: number;
  error: number;
  valid: number;
  invalid: number;
  ignored_columns: string[];
  rows: DepartmentImportRow[];
};
export type DepartmentImportResult = {
  created: number;
  updated: number;
  unchanged: number;
  total: number;
  errors: unknown[];
};
export type PersonFormState = {
  name: string;
  employee_no: string;
  department: string;
  email: string;
  organization: string;
  contact: string;
  is_active: boolean;
};
export type AssetAssignmentEvent = {
  id: number;
  asset: number;
  action: "assign" | "return" | "transfer" | string;
  from_person: number | null;
  from_person_employee_no: string;
  from_person_name: string;
  from_person_department: string;
  from_person_organization: string;
  from_person_contact: string;
  to_person: number | null;
  to_person_employee_no: string;
  to_person_name: string;
  to_person_department: string;
  to_person_organization: string;
  to_person_contact: string;
  operator: number | null;
  operator_name: string;
  reason: string;
  created_at: string;
};
export type Asset = {
  revision?: number;
  archived_at?: string | null;
  archive_snapshot?: Record<string, unknown>;
  id: number;
  created_at?: string;
  updated_at?: string;
  asset_no: string;
  name: string;
  manufacturer?: number | null;
  manufacturer_name?: string;
  device_type?: number | null;
  device_type_name?: string;
  model_name?: string;
  model_number?: string;
  model_text?: string;
  asset_model?: AssetModel | null;
  warranty_months?: number | null;
  status: AssetStatus;
  allowed_statuses?: AssetStatus[];
  purpose: string;
  serial_number: string | null;
  assigned_person?: Person | null;
  notes?: string;
  asset_data_center?: number | null;
  owning_department?: number | null;
  owning_department_name?: string | null;
  asset_data_center_name?: string;
  network_addresses?: AssetNetwork[];
  rack_allocation?: { rack?: number; rack_code: string; data_center: string; data_center_id?: number; server_room: string; server_room_id?: number; start_u: number; end_u: number; units: number } | null;
  procurement_records?: AssetProcurement[];
  maintenance_contracts?: AssetMaintenance[];
  business_ip?: string;
  management_ip?: string;
  oob_ip?: string;
  data_center?: string;
  server_room?: string;
  rack_code?: string;
  u_range?: string;
  purchase_date?: string | null;
  supplier?: string;
  purchase_order_no?: string;
  maintenance_provider?: string;
  maintenance_contract_no?: string;
  maintenance_start_date?: string | null;
  maintenance_expiry_date?: string | null;
  depreciation_start_date?: string | null;
  depreciation_years?: number | null;
  residual_rate?: string | null;
  depreciation_method?: string | null;
  depreciation?: DepreciationInfo | AssetDepreciationSummary | null;
  tag_names?: string[];
  tags?: Array<{ id: number; name: string; is_active: boolean }>;
  custom_values?: Record<string, unknown>;
  custom_fields?: AssetCustomFieldValue[];
  disposal?: AssetDisposal | null;
  disposal_status?: "not_applicable" | "recorded" | "legacy";
};

export type MaintenanceSummaryProvider = {
  name: string;
  count: number;
  expired: number;
  within_90_days: number;
};

export type MaintenanceSummary = {
  total_assets: number;
  expired: number;
  within_30_days: number;
  within_90_days: number;
  active: number;
  none: number;
  providers: MaintenanceSummaryProvider[];
};

export type BatchMaintenanceRenewResult = {
  id: number;
  asset_no: string;
  success: boolean;
  expiry_date: string | null;
  code: string;
  reason: string;
};

export type BatchMaintenanceRenewResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: BatchMaintenanceRenewResult[];
};

export type RepairAnalyticsModelItem = {
  label: string;
  search_term: string;
  fault_count: number;
  open_count: number;
  total_cost: string;
};

export type RepairAnalyticsMonthItem = {
  month: string;
  fault_count: number;
  total_cost: string;
};

export type RepairAnalyticsSummary = {
  total_faults: number;
  open_faults: number;
  closed_faults: number;
  total_rounds: number;
  priced_rounds: number;
  total_cost: string;
  avg_cost: string | null;
  avg_mttr_hours: number | null;
  total_part_usages: number;
  top_models: RepairAnalyticsModelItem[];
  monthly_trend: RepairAnalyticsMonthItem[];
};

export type AssetExportFormat = "xlsx" | "csv";

export type AssetExportColumn = {
  key: string;
  label: string;
  group: string;
  is_custom: boolean;
};

export type AssetExportColumnGroup = {
  key: string;
  label: string;
};

export type AssetExportColumnsResponse = {
  groups: AssetExportColumnGroup[];
  columns: AssetExportColumn[];
};

export type AssetExportOptions = {
  columns?: string[];
  format?: AssetExportFormat;
  ids?: number[];
  filename?: string;
};

export type AssetReportTemplate = {
  id: string;
  name: string;
  columns: string[];
  format: AssetExportFormat;
  filename: string;
};
export type AssetDetail = Asset & {
  revision: number;
  allowed_statuses: AssetStatus[];
  created_at: string;
  updated_at: string;
  assigned_person: Person | null;
  network_addresses: AssetNetwork[];
  rack_allocation: { rack: number; rack_code: string; data_center: string; data_center_id?: number; server_room: string; server_room_id: number; rack_total_u: number; start_u: number; end_u: number; units: number } | null;
  procurement_records: Array<{ id: number; purchase_date: string; supplier: string; order_no: string; amount: string | null; notes: string }>;
  maintenance_contracts: Array<{ id: number; provider: string; contract_no: string; start_date: string | null; expiry_date: string | null; notes: string }>;
  service_contracts?: AssetServiceContractSummary[];
  inventory_records_count: number;
  latest_inventory_record: InventoryItem | null;
  tags: Array<{ id: number; name: string; is_active: boolean }>;
  custom_fields: AssetCustomFieldValue[];
  custom_values: Record<string, unknown>;
  depreciation: DepreciationInfo;
  disposal: AssetDisposal | null;
  disposal_status: "not_applicable" | "recorded" | "legacy";
};
export type AssetBatchDeleteResult = {
  id: number;
  asset_no: string;
  success: boolean;
  code: "" | "NOT_FOUND" | "PROTECTED" | "CONFLICT" | string;
  reason: string;
};
export type AssetBatchDeleteResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: AssetBatchDeleteResult[];
};
export type AssetBatchAssignmentAction = "assign" | "transfer" | "return";
export type AssetBatchAssignmentResult = {
  id: number;
  asset_no: string;
  success: boolean;
  code: string;
  reason: string;
};
export type AssetBatchAssignmentResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: AssetBatchAssignmentResult[];
};
export type AssetBulkEditChange = {
  enabled: boolean;
  mode?: "set" | "clear" | "add" | "remove" | "replace";
  action?: "set" | "clear";
  asset_model?: number;
  device_type?: number;
  manufacturer?: number | null;
  model_text?: string;
  data_center?: number;
  server_room?: number;
  rack?: number;
  start_u?: number;
  end_u?: number;
  values?: number[];
  value?: string;
};
export type AssetBulkEditResult = {
  id: number;
  asset_no: string;
  success: boolean;
  code: string;
  reason: string;
};
export type AssetBulkEditResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: AssetBulkEditResult[];
};
export type AttachmentCategoryOption = {
  value: string;
  label: string;
  scopes: Array<"asset" | "repair">;
};
export type AssetAttachment = {
  revision?: number;
  id: number;
  asset: number;
  repair: number | null;
  category: string;
  category_label: string;
  file_name: string;
  content_type: string;
  size: number;
  note: string;
  uploaded_by: number | null;
  uploaded_by_name: string;
  uploaded_at: string;
  download_url: string;
};
export type UserBatchStatusResult = {
  id: number;
  username: string;
  success: boolean;
  code: "" | "NOT_FOUND" | "PROTECTED" | "INVALID_STATE" | "CONFLICT" | string;
  reason: string;
};
export type UserBatchStatusResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: UserBatchStatusResult[];
};
export type InventoryBulkResolutionResult = {
  item_id: number;
  asset_no: string;
  success: boolean;
  reason: string;
};
export type InventoryBulkResolutionResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: InventoryBulkResolutionResult[];
};
export type InventoryBulkNormalResult = {
  item_id: number;
  asset_no: string;
  success: boolean;
  reason: string;
};
export type InventoryBulkNormalResponse = {
  requested: number;
  succeeded: number;
  failed: number;
  results: InventoryBulkNormalResult[];
};
export type InventoryItem = {
  asset_revision?: number;
  current_asset?: { asset_no: string; name: string; serial_number: string | null };
  current_location?: {
    data_center: string;
    server_room: string;
    rack_code: string;
    start_u: number | null;
    end_u: number | null;
    changed: boolean;
  };
  revision?: number;
  id: number;
  task: number;
  task_name: string;
  asset: number;
  asset_no: string;
  asset_name: string;
  device_type_name: string | null;
  serial_number: string | null;
  system_data_center: string;
  system_data_center_id?: number | null;
  system_server_room: string;
  system_rack_code: string;
  system_start_u: number | null;
  system_end_u: number | null;
  status: InventoryStatus;
  status_label: string;
  checked_at: string | null;
  checked_by: number | null;
  checked_by_name: string;
  actual_rack: number | null;
  actual_placement?: "" | "mounted" | "data_center" | "unlocated";
  actual_data_center_id?: number | null;
  actual_data_center: string | null;
  actual_server_room: string | null;
  actual_rack_code: string | null;
  actual_location_snapshot?: Record<string, unknown> & { source?: string };
  actual_start_u: number | null;
  actual_end_u: number | null;
  notes: string;
  resolution_status: InventoryResolutionStatus;
  resolution_status_label: string;
  resolution_action: InventoryResolutionAction | null;
  resolution_action_label: string;
  resolution_note: string;
  resolved_by: number | null;
  resolved_by_name: string;
  resolved_at: string | null;
};
export type InventorySummary = {
  total: number;
  checked: number;
  pending: number;
  normal: number;
  location_mismatch: number;
  not_found: number;
  info_mismatch: number;
  other: number;
  exceptions: number;
  resolution_pending: number;
  resolution_resolved: number;
  completion_rate: number;
};
export type InventoryLocationSummary = {
  total: number;
  locations: {
    data_center_id: number | null;
    data_center: string | null;
    server_room_id: number | null;
    server_room: string | null;
    rack_id: number | null;
    rack_code: string | null;
    total: number;
    checked: number;
    pending: number;
    resolution_pending: number;
  }[];
};
export type InventoryTaskScope = "all_assets" | "data_center" | "server_room";
export type InventoryTask = {
  revision?: number;
  id: number;
  name: string;
  scope: InventoryTaskScope;
  data_center: number | null;
  data_center_name: string | null;
  server_room: number | null;
  server_room_name: string | null;
  inspector: number;
  inspector_name: string;
  start_at: string;
  end_at: string;
  status: InventoryTaskStatus;
  completed_at: string | null;
  notes: string;
  can_delete: boolean;
  created_at?: string;
  updated_at?: string;
  summary: InventorySummary;
};
export type InventoryInspector = { id: number; username: string; display_name: string };
export type InventoryScopeLocation = { id: number; name: string };
export type InventoryScopePreview = {
  scope: InventoryTaskScope;
  data_center: InventoryScopeLocation | null;
  server_room: InventoryScopeLocation | null;
  scope_label: string;
  total: number;
  max_assets: number;
  racked: number;
  unracked: number;
  retired: number;
  unassigned: number;
  inactive_location: number;
  includes_unracked: boolean;
  warnings: string[];
};
export type RackFormState = {
  room: string;
  code: string;
  name: string;
  rack_type: string;
  owner_name: string;
  notes: string;
  total_u: number;
  status: RackStatus;
};
export type RackUnitReservation = {
  id: number; revision: number; rack: number; start_u: number; end_u: number; units: number;
  purpose: string; status: "active" | "released" | "consumed";
  created_by_name: string | null; closed_by_name: string | null; created_at: string; closed_at: string | null;
};
export type Rack = { revision?: number;
  id: number;
  code: string;
  room: number;
  created_at?: string;
  updated_at?: string;
  total_u: number;
  name?: string;
  rack_type?: string;
  owner_name?: string;
  notes?: string;
  data_center_name?: string;
  server_room_name?: string;
  is_active?: boolean;
  status?: RackStatus;
  status_label?: string;
  occupancy_restricted?: boolean;
  assets_count?: number | null;
  used_u?: number | null;
  free_u?: number | null;
  reserved_u?: number | null;
  reservations?: RackUnitReservation[];
  allocations: Array<{ asset: number; asset_revision: number; start_u: number; end_u: number; units: number; asset_no: string; asset_name: string; device_type_name?: string | null; device_type_color?: string | null; manufacturer_name?: string | null; model_name?: string | null; serial_number?: string | null; status: string }>;
};
export type ServerRoom = { revision?: number; id: number; data_center: number; data_center_name: string; name: string; is_active: boolean; owner_name?: string; contact_phone?: string; notes?: string; racks_count: number; assets_count: number | null; created_at?: string; updated_at?: string };
export type FacilitySummary = {
  capacity_restricted?: boolean;
  rooms_total: number;
  rooms_in_use: number;
  rooms_disabled: number;
  racks_total: number;
  racks_in_use: number;
  total_u: number;
  used_u: number | null;
  free_u: number | null;
  data_centers?: Array<{
    id: number;
    name: string;
    rooms_count: number;
    racks_count: number;
    assets_count: number | null;
    total_u: number;
    used_u: number | null;
    free_u: number | null;
    utilization: number | null;
    is_active: boolean;
  }>;
  rooms: Array<ServerRoom & { total_u?: number; used_u?: number | null }>;
  racks: Array<Rack & { room_id: number; device_count?: number | null }>;
};
export type RepairRound = { revision?: number; id: number; fault: number; provider: string; started_at: string | null; finished_at: string | null; cost: string | null; notes: string; round_number?: number; previous_round?: number | null; origin?: string; is_current?: boolean; opened_by_name?: string; completed_by_name?: string };
export type FaultEvent = { revision?: number; id: number; asset: number; asset_no: string; asset_name: string; occurred_at: string; reported_at: string | null; resolved_at: string | null; reason: string; description: string; is_closed: boolean; repair: RepairRound | null; repair_round_count?: number };
export type RepairPartUsage = {
  repair?: number | null;
  round_link?: string;
  id: number;
  fault: number;
  source: RepairPartUsageSource | string;
  source_label: string;
  spare_part: number | null;
  part_code: string;
  part_name: string;
  part_model: string;
  unit: string;
  unit_label: string;
  spare_stock: number | null;
  stock_location: string;
  stock_data_center_name: string;
  stock_server_room_name: string;
  vendor_name: string;
  quantity: number;
  notes: string;
  operator: number | null;
  operator_name: string;
  created_at: string;
};
export type RepairPartUsageFormState = {
  source: RepairPartUsageSource;
  spare_part_id: string;
  spare_stock_id: string;
  part_code: string;
  part_name: string;
  part_model: string;
  vendor_name: string;
  quantity: number | null;
  notes: string;
};
export interface DataScopeBoundary {
  read_data_centers: number[];
  write_data_centers: number[];
  read_departments: number[];
  write_departments: number[];
  unlocated_read: boolean;
  unlocated_write: boolean;
  all_departments_read: boolean;
  all_departments_write: boolean;
  unowned_read: boolean;
  unowned_write: boolean;
}
export interface DataScopeRule extends DataScopeBoundary {
  id?: number;
  name: string;
}
export type AuthorizationRole = { code: string; name: string };
export type AuthorizationSnapshot = {
  primary_role_code: string | null;
  roles: AuthorizationRole[];
  capabilities: string[];
  is_system_admin: boolean;
  data_scope?: { global_read: boolean; global_write: boolean };
};
export type Role = { code: string; name: string; description: string; capabilities: string[]; user_count?: number };
export type AuthSource = "local" | "ldap";
export type ManagedUser = {
  revision?: number;
  id: number;
  username: string;
  display_name: string;
  first_name: string;
  last_name: string;
  email: string;
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  roles: AuthorizationRole[];
  primary_role_code: string | null;
  role_anomaly: "multiple" | null;
  auth_source: AuthSource;
  directory_provider: string | null;
  directory_login_identifier: string | null;
  directory_last_seen_at: string | null;
  person?: Pick<Person, "id" | "name" | "employee_no" | "department" | "department_name"> | null;
  last_login: string | null;
  date_joined: string;
};
export type LdapStatus = {
  enabled: boolean;
  configured: boolean;
  provider: string;
  directory_type: LdapDirectoryType;
  protocol: "ldap" | "ldaps" | null;
  tls_mode: LdapSecurityMode | null;
  server: string | null;
  secondary_server: string | null;
  base_dn: string | null;
  search_configured: boolean;
  connect_timeout: number;
  operation_timeout: number;
  ad_specific_mode: boolean | null;
  password_configured: boolean;
  secret_available: boolean;
  source: "database" | "default";
  configuration_error: boolean;
  last_diagnostic_at?: string | null;
  last_diagnostic_success?: boolean | null;
  last_diagnostic_code?: string | null;
};
export type LdapDirectoryType = "active_directory" | "generic_ldap";
export type LdapSecurityMode = "ldaps" | "starttls" | "none";
export type LdapConfiguration = {
  revision?: number;
  enabled: boolean;
  directory_type: LdapDirectoryType;
  primary_host: string;
  primary_port: number | null;
  secondary_host: string;
  secondary_port: number | null;
  base_dn: string;
  bind_dn: string;
  bind_password_configured: boolean;
  secret_available: boolean;
  secret_error: boolean;
  security_mode: LdapSecurityMode;
  tls_server_name: string;
  ca_cert_file: string;
  user_search_base: string;
  user_login_attribute: string;
  user_filter: string;
  external_id_attribute: string;
  email_attribute: string;
  first_name_attribute: string;
  last_name_attribute: string;
  account_control_attribute: string;
  connect_timeout: number;
  operation_timeout: number;
  directory_identity_count: number;
  identity_anchor_locked: boolean;
  identity_anchor_attribute: string;
  source: "database" | "default";
  configured: boolean;
  configuration_errors: Record<string, string>;
  last_diagnostic_at?: string | null;
  last_diagnostic_success?: boolean | null;
  last_diagnostic_code?: string | null;
};
export type LdapConfigurationForm = {
  enabled: boolean;
  directory_type: LdapDirectoryType;
  primary_host: string;
  primary_port: number | null;
  secondary_host: string;
  secondary_port: number | null;
  base_dn: string;
  bind_dn: string;
  bind_password: string;
  security_mode: LdapSecurityMode;
  tls_server_name: string;
  ca_cert_file: string;
  user_search_base: string;
  user_login_attribute: string;
  user_filter: string;
  external_id_attribute: string;
  email_attribute: string;
  first_name_attribute: string;
  last_name_attribute: string;
  account_control_attribute: string;
  connect_timeout: number;
  operation_timeout: number;
};
export type LdapDiagnosticCheck = {
  name: "configuration" | "connection" | "tls" | "service_bind" | "search";
  status: "success" | "error" | "disabled";
};
export type LdapDiagnosticResult = {
  success: boolean;
  stage: "configuration" | "connection" | "tls" | "service_bind" | "search";
  checks: LdapDiagnosticCheck[];
  code?: string;
  message?: string;
};
export type AuditLog = { id: number; actor_username: string | null; actor_display_name: string; action: string; resource_type: string; resource_id: string; payload: Record<string, unknown>; created_at: string };
export type AssetTimelineEventType = "created" | "updated" | "lifecycle" | "placement" | "assignment" | "maintenance" | "inventory" | "attachment" | "other";
export type AssetTimelineActor = {
  id: number;
  username: string | null;
  display_name: string | null;
} | null;
export type AssetTimelineChange = {
  field: string;
  label: string | null;
  before: unknown;
  after: unknown;
};
export type AssetTimelineEvent = {
  id: number;
  timestamp: string;
  event_type: AssetTimelineEventType;
  action: string;
  title: string;
  summary: string;
  actor: AssetTimelineActor;
  changes: AssetTimelineChange[];
  metadata: Record<string, unknown>;
};
export type SoftwareLicense = { revision?: number; id: number; name: string; manufacturer: Manufacturer | null; license_type: string; authorized_count: number; used_count: number; utilization: number | null; remaining_count: number; expiry_date: string | null; status: LicenseStatus; status_label: string; days_remaining: number | null; notes: string };
export type SparePart = { revision?: number;
  id: number;
  code: string;
  name: string;
  category: number;
  category_name: string;
  category_code: string;
  manufacturer: number | null;
  manufacturer_name: string | null;
  model: string;
  specification: string;
  unit: SpareUnit;
  safety_stock: number;
  storage_location: string;
  notes: string;
  total_quantity: number | null;
  location_count: number | null;
  has_stock_movements: boolean | null;
  is_low_stock: boolean | null;
  created_at?: string;
  updated_at?: string;
};
export type SparePartDetail = SparePart & {
  stock_locations: SpareStock[];
  recent_transactions: SpareTransaction[];
};
export type SpareStock = {
  id: number;
  part: number;
  part_code: string;
  part_name: string;
  category_name: string;
  data_center: number;
  data_center_name: string;
  server_room: number | null;
  server_room_name: string | null;
  quantity: number;
  updated_at?: string;
};
export type SpareTransaction = {
  id: number;
  part: number;
  part_code: string;
  part_name: string;
  category_name: string;
  unit: SpareUnit;
  operation_type: StockOperationType;
  operation_type_label: string;
  quantity: number;
  quantity_delta: number;
  adjustment_quantity: number | null;
  source_data_center: number | null;
  source_data_center_name: string | null;
  source_server_room: number | null;
  source_server_room_name: string | null;
  target_data_center: number | null;
  target_data_center_name: string | null;
  target_server_room: number | null;
  target_server_room_name: string | null;
  before_quantity: number;
  after_quantity: number;
  operator: number | null;
  operator_name: string;
  reference: string;
  notes: string;
  created_at: string;
};

export type SupplierType = "vendor" | "maintainer" | "both";
export type Supplier = {
  id: number;
  name: string;
  code: string;
  supplier_type: SupplierType;
  supplier_type_label: string;
  contact_name: string;
  contact_phone: string;
  contact_email: string;
  address: string;
  website: string;
  is_active: boolean;
  notes: string;
  contracts_count: number;
  revision?: number;
  created_at?: string;
  updated_at?: string;
};

export type ServiceContractStatus = "active" | "expired" | "terminated";
export type ServiceContract = {
  id: number;
  contract_no: string;
  name: string;
  supplier: number | null;
  supplier_name: string;
  provider_name: string;
  resolved_provider_name: string;
  start_date: string | null;
  expiry_date: string | null;
  amount: string | null;
  sla_level: string;
  status: ServiceContractStatus;
  status_label: string;
  notes: string;
  assets_count: number;
  attachments_count: number;
  days_remaining: number | null;
  revision?: number;
  created_at?: string;
  updated_at?: string;
};

export type ServiceContractAssetItem = {
  id: number;
  asset_id: number;
  asset_no: string;
  asset_name: string;
  status: string;
  serial_number: string;
  model_name: string;
  location: string;
  warranty_expiry: string | null;
  created_at: string;
};

export type ServiceContractAttachment = {
  id: number;
  contract: number;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  note: string;
  uploaded_by_name: string;
  uploaded_at: string;
  download_url: string;
};

export type AssetServiceContractSummary = {
  id: number;
  contract_no: string;
  name: string;
  resolved_provider_name: string;
  sla_level: string;
  status: ServiceContractStatus;
  status_label: string;
  start_date: string | null;
  expiry_date: string | null;
  days_remaining: number | null;
  attachments: ServiceContractAttachment[];
};

export type ServiceContractDetail = ServiceContract & {
  bound_assets: ServiceContractAssetItem[];
  attachments: ServiceContractAttachment[];
};

export type ServiceContractSummary = {
  total: number;
  active: number;
  expired: number;
  within_30_days: number;
  within_90_days: number;
  total_amount: string;
  covered_assets: number;
};

export type ServiceContractBindResult = {
  requested: number;
  bound: number;
  already_bound: number;
  synced: number;
  skipped: Array<{ id: number; reason: string }>;
};

export type ServiceContractRenewResult = {
  contract_id: number;
  contract_no: string;
  expiry_date: string | null;
  status: ServiceContractStatus;
  synced_assets: number;
};
