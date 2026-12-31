from .serializers import AssetPlacementSerializer, RackPlacementOptionsSerializer, RackCapacityPlanQuerySerializer, RackUnitReservationSerializer, RackUnitReservationInputSerializer
from .asset_writes import change_asset_placement
from .physical_location import rack_position_ranges, active_rack_reservations, active_reservations_prefetch
from .inventory import InventoryLocationQuerySerializer, InventoryIdentityQuerySerializer, filter_inventory_locations, inventory_location_summary
from .identity_writes import update_own_profile, change_own_password
from .reference_writes import SharedReferenceWriteMixin, edit_fieldset_items
from .identity_writes import (_user_audit_snapshot, _security_profile, _locked_security_profile, edit_account, reset_account_password, delete_account, batch_account_status, account_scope_snapshot, replace_account_scope)
from .asset_writes import archive_asset, restore_asset
from .asset_batches import batch_archive_assets, batch_assign_assets, batch_create_assets, batch_renew_maintenance, bulk_edit_assets, handoff_person_assets
from .contracts import bind_contract_assets, renew_service_contract, unbind_contract_asset
from .attachment_security import validate_attachment_file
from .runtime_clock import system_localdate
import hashlib
from .repair_writes import create_fault, update_fault, delete_fault, create_repair, update_repair, delete_repair, reopen_repair
from .data_scope import require_queryset, ScopedModelViewSet, ScopedReadOnlyModelViewSet, scoped, require_object, global_endpoint, scope_endpoint, admit, scope_for, lock_creation_locations
import csv
import io
import json
import logging

from django.conf import settings
from django.db.models import BooleanField, Count, Exists, F, FilteredRelation, OuterRef, Q, Prefetch, Subquery, Sum
from django.db.models.functions import Coalesce
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.db.models.expressions import RawSQL
from django.db.models.deletion import ProtectedError
from uuid import uuid4
import re
from decimal import Decimal, InvalidOperation
from types import SimpleNamespace
from django.contrib.auth import HASH_SESSION_KEY, authenticate, login, logout, update_session_auth_hash
from django.utils.crypto import constant_time_compare
from django.core.exceptions import ObjectDoesNotExist, ValidationError as DjangoValidationError
from django.middleware.csrf import get_token
from django.contrib.auth.models import User
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.decorators import action, api_view, permission_classes, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.exceptions import APIException, MethodNotAllowed, NotFound, PermissionDenied, ValidationError as DRFValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from django.http import FileResponse, HttpResponse, QueryDict
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_protect
from datetime import date, datetime, timedelta
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from urllib.parse import quote
from .asset_retention import active_asset_for_update, visible_assets
from .resource_revision import ResourceRevisionViewSetMixin, ResourceRevisionConflict, ResourceRevisionRequired, check_resource_revision
from .models import AuthThrottleState, AuditLog, Asset, AssetAssignmentEvent, AssetCustomValue, AssetModel, AssetNetworkAddress, AssetTag, Attachment, CustomField, CustomFieldOption, CustomFieldSet, CustomFieldSetItem, DataCenter, Department, DeviceType, DirectoryIdentity, FaultEvent, InventoryItem, InventoryTask, MaintenanceContract, NotificationDelivery, Person, PersonalAccessToken, ProcurementRecord, Rack, RackUnitAllocation, RepairPartUsage, RepairRecord, ServerRoom, ServiceContract, ServiceContractAsset, ServiceContractAttachment, SoftwareLicense, SparePart, SpareStock, SpareStockTransaction, Supplier, Tag, UserSecurityProfile
from .enum_contracts import (
    ASSET_STATUS_LABELS,
    ASSET_STATUS_VALUES,
    INVENTORY_ITEM_STATUS_LABELS,
    INVENTORY_ITEM_STATUS_VALUES,
    INVENTORY_RESOLUTION_ACTION_LABELS,
    INVENTORY_RESOLUTION_STATUS_LABELS,
    INVENTORY_RESOLUTION_STATUS_VALUES,
    RACK_STATUS_VALUES,
    SPARE_UNIT_LABELS,
    STOCK_OPERATION_TYPE_LABELS,
    STOCK_OPERATION_TYPE_VALUES,
)
from .serializers import AdminPasswordResetSerializer, ApiTokenCreateSerializer, ApiTokenSerializer, AssetAssignmentEventSerializer, AssetAssignmentReturnSerializer, AssetAssignmentTargetSerializer, AssetBatchAssignmentResponseSerializer, AssetBatchAssignmentSerializer, AssetBatchCreateSerializer, AssetBatchDeleteResponseSerializer, AssetBatchDeleteSerializer, AssetBatchMaintenanceRenewResponseSerializer, AssetBatchMaintenanceRenewSerializer, AssetBulkEditResponseSerializer, AssetBulkEditSerializer, AssetDetailSerializer, AssetDisposalRequestSerializer, AssetListSerializer, AssetModelOptionSerializer, AssetModelSerializer, AssetSerializer, AssetTimelineSerializer, AssetWriteSerializer, AttachmentSerializer, AuditLogSerializer, BackupConfirmationSerializer, CurrentUserProfileSerializer, CustomFieldOptionSerializer, CustomFieldRuntimeSchemaSerializer, CustomFieldSerializer, CustomFieldSetItemsWriteSerializer, CustomFieldSetOptionSerializer, CustomFieldSetSerializer, DataCenterOptionSerializer, DataCenterSerializer, DepartmentOptionSerializer, DepartmentSerializer, DeviceTypeOptionSerializer, DeviceTypeSerializer, DictionaryOptionSerializer, FaultEventSerializer, InventoryBulkNormalResponseSerializer, InventoryBulkNormalSerializer, InventoryBulkResolutionResponseSerializer, InventoryBulkResolutionSerializer, InventoryInspectorSerializer, InventoryItemPageSerializer, InventoryItemSerializer, InventoryResolutionSerializer, InventoryScopePreviewQuerySerializer, InventoryScopePreviewSerializer, InventoryTaskSerializer, LdapConfigurationUpdateSerializer, NotificationDeliverySerializer, PersonOptionSerializer, PersonSerializer, RackOptionSerializer, RackSerializer, RepairPartUsageCreateSerializer, RepairPartUsageSerializer, RepairRecordSerializer, RoleListResponseSerializer, ServerRoomOptionSerializer, ServerRoomSerializer, ServiceContractAttachmentSerializer, ServiceContractBindAssetsSerializer, ServiceContractDetailSerializer, ServiceContractRenewSerializer, ServiceContractSerializer, SoftwareLicenseSerializer, SparePartDetailSerializer, SparePartOptionSerializer, SparePartSerializer, SpareStockOptionSerializer, SpareStockSerializer, SpareStockTransactionSerializer, SmtpTestEmailSerializer, SupplierSerializer, SystemResetSerializer, SystemSettingsPatchSerializer, SystemSettingsSnapshotSerializer, TagOptionSerializer, TagSerializer, TwoFactorCodeSerializer, TwoFactorDisableSerializer, UserBatchStatusResponseSerializer, UserBatchStatusSerializer, UserSerializer, _default_references_option
from .stock import create_spare_part_with_stock, record_stock_transaction, record_repair_part_usage
from .inventory_writes import resolve_inventory_item, record_inventory_observation, update_inventory_task, delete_inventory_task, change_inventory_task_status, submit_inventory_batch
from .fieldsets import (
    EffectiveFieldItem,
    fieldset_items_queryset,
    global_fields_queryset,
    replace_fieldset_items,
    resolve_effective_field_items,
    resolve_fieldset,
)
from .services import (
    assign_asset,
    dispose_asset,
    return_asset,
    transfer_asset,
)
from .physical_location import (
    clear_asset_placement,
    lock_asset_location,
    lock_rack_location,
    lock_server_room_location,
    place_asset,
)
from .inventory import get_inventory_scope_assets
from .depreciation import calculate_asset_depreciation
from .license_status import LICENSE_STATUS_KEYS, LICENSE_STATUS_LABELS, filter_licenses_by_status, license_status_counts, license_status_value
from .audit import asset_audit_snapshot, asset_custom_value_changes, json_value, model_snapshot, write_audit_log
from .timeline import asset_timeline_queryset, serialize_timeline
from .imports import AssetImportService, ImportFileError, ImportValidationError, build_import_template
from .asset_model_imports import build_asset_model_import_template, commit_asset_model_import, preview_asset_model_import
from .department_imports import build_department_import_template, commit_department_import, preview_department_import
from .people_imports import build_people_import_template, commit_people_import, preview_people_import
from .system_maintenance import (
    MaintenanceError,
    create_backup,
    delete_backup,
    list_backups,
    open_backup_download,
    read_status,
    reset_system,
    restore_backup,
)
from .web_maintenance import submit_operation
from .data_dictionary import (
    ManufacturerViewSet,
    SparePartCategoryViewSet,
)
from .ldap_auth import (
    AUTH_SOURCE_LDAP,
    AUTH_SOURCE_LOCAL,
    LDAP_DIAGNOSTIC_CHECKS,
    LDAP_MODEL_BACKEND,
    LDAP_DIAGNOSTIC_MESSAGES,
    LDAPDirectoryClient,
    AuthenticationFailure,
    authenticate_with_source_routing,
    is_directory_managed,
    ldap_status_snapshot,
    ldap_is_enabled,
    reauthenticate_account,
)
from .ldap_configuration import (
    ConfigurationIdentityError,
    ConfigurationSecretError,
    LdapPasswordReplacementRequired,
    configuration_errors,
    get_effective_ldap_configuration,
    merge_configuration,
    public_configuration,
    save_configuration,
)
from .configuration_secrets import ConfigurationSecretError, decrypt_secret, encrypt_secret
from .attachment_storage import cleanup_attachment_file
from .auth_security import default_api_token_expiry, generate_api_token, generate_totp_secret, provisioning_uri, totp_step_for_code, is_fresh_totp_step
from .auth_throttle import (
    clear_two_factor_throttle,
    register_two_factor_failure,
    trusted_client_ip,
    two_factor_lock_status,
)
from . import operation_limits
from .smtp import SmtpConfigurationError, send_smtp_test_email
from .webhook import WebhookConfigurationError, send_webhook_test_message
from .permissions import BusinessRolePermission, CanConfigureSystemSettings, CanExportAssets, CanExportFaults, CanExportInventory, CanExportLicenses, CanExportRacks, CanExportSpares, CanImportAssets, CanManageInventory, CanManageSystemSettings, CanResetSystem, CanViewAssetCustomFieldSchema, CanViewAssetTagsRuntime, CanViewAuditLog, CanViewDashboard, CanViewDepartmentRuntime, CanViewInventory, CanViewLicenses, CanViewManufacturerRuntime, CanViewPeopleRuntime, CanViewSparePartCategoryRuntime, IsSystemAdministrator
from .organization_access import (
    AccountActionDenied,
    can,
    list_role_definitions,
    role_definition,
    read_authorization_snapshot,
    validate_account_action,
)
from .reporting import (
    DashboardScopeError,
    build_dashboard_payload,
    build_alerts_payload,
    build_rack_capacity_rows,
    rack_effective_used_u,
    resolve_dashboard_scope,
)
from .reporting.constants import RACK_LAYOUT_EXPORT_MAX_RACKS, RACK_LAYOUT_EXPORT_MAX_U_POSITIONS
from .pagination import StandardPagination
from .system_settings import (
    SystemSettingsValidationError,
    apply_system_settings_patch,
    get_local_auth_policy,
    get_system_settings_snapshot,
    get_runtime_preferences,
    local_password_expired,
    validate_local_password,
)
from .runtime_clock import system_date_bounds, system_localdate, system_localtime


EXPORT_MAX_ROWS = 10_000
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
logger = logging.getLogger(__name__)

ASSET_EXPORT_COLUMN_SPECS = (
    ("asset_no", "basic"),
    ("name", "basic"),
    ("model_source", "basic"),
    ("model_name", "basic"),
    ("model_number", "basic"),
    ("model_text", "basic"),
    ("manufacturer", "basic"),
    ("device_type", "basic"),
    ("warranty_months", "basic"),
    ("expected_life_months", "basic"),
    ("serial_number", "basic"),
    ("purpose", "basic"),
    ("status", "basic"),
    ("assigned_person_name", "assignment"),
    ("assigned_person_employee_no", "assignment"),
    ("assigned_person_department", "assignment"),
    ("assigned_person_organization", "assignment"),
    ("assigned_person_contact", "assignment"),
    ("data_center", "location"),
    ("server_room", "location"),
    ("rack_code", "location"),
    ("start_u", "location"),
    ("end_u", "location"),
    ("business_ip", "network"),
    ("management_ip", "network"),
    ("oob_ip", "network"),
    ("purchase_date", "procurement"),
    ("supplier", "procurement"),
    ("purchase_order_no", "procurement"),
    ("purchase_amount", "procurement"),
    ("depreciation_method", "depreciation"),
    ("depreciation_start_date", "depreciation"),
    ("depreciation_years", "depreciation"),
    ("residual_rate", "depreciation"),
    ("original_value", "depreciation"),
    ("residual_value", "depreciation"),
    ("monthly_depreciation", "depreciation"),
    ("accumulated_depreciation", "depreciation"),
    ("net_book_value", "depreciation"),
    ("depreciation_status", "depreciation"),
    ("maintenance_provider", "maintenance"),
    ("maintenance_contract_no", "maintenance"),
    ("maintenance_start_date", "maintenance"),
    ("maintenance_expiry_date", "maintenance"),
    ("maintenance_notes", "maintenance"),
    ("notes", "basic"),
    ("owning_department", "assignment"),
    ("tags", "basic"),
)
ASSET_EXPORT_GROUP_LABELS = {
    "zh-CN": (
        ("basic", "基础属性"),
        ("assignment", "责任与归属"),
        ("location", "机房位置"),
        ("network", "网络 IP"),
        ("procurement", "采购信息"),
        ("depreciation", "财务折旧"),
        ("maintenance", "维保合同"),
        ("custom", "自定义字段"),
    ),
    "en-US": (
        ("basic", "Basic"),
        ("assignment", "Assignment & Ownership"),
        ("location", "Physical Location"),
        ("network", "Network IP"),
        ("procurement", "Procurement"),
        ("depreciation", "Depreciation"),
        ("maintenance", "Maintenance"),
        ("custom", "Custom Fields"),
    ),
}
ASSET_EXPORT_HEADERS = {
    "zh-CN": (
        "资产编号", "资产名称", "型号来源", "标准型号名称", "型号编号", "历史型号文本", "厂商", "设备类型", "实际保修月数", "预计使用寿命（月）", "序列号", "用途", "状态", "使用人", "使用人员工编号", "使用人部门", "使用人单位", "使用人联系方式",
        "数据中心", "机房", "机柜", "起始 U", "结束 U", "业务 IP", "管理 IP", "带外 IP", "采购日期", "供应商", "采购单号", "采购金额", "折旧方法", "折旧起算日", "折旧年限", "残值率", "资产原值", "预计残值", "月折旧额", "累计折旧", "当前净值", "折旧状态", "维保厂商", "维保合同号", "维保开始日", "维保到期日", "维保备注", "备注", "资产归属部门", "标签",
    ),
    "en-US": (
        "Asset code", "Asset name", "Model source", "Standard model name", "Model number", "Historical model text", "Manufacturer", "Device type", "Actual warranty (months)", "Expected service life (months)", "Serial number", "Purpose", "Status", "User", "Assigned person employee no.", "Assigned person department", "Assigned person organization", "Assigned person contact",
        "Data center", "Server room", "Rack", "Start U", "End U", "Business IP", "Management IP", "OOB IP", "Purchase date", "Supplier", "Purchase order no.", "Purchase amount", "Depreciation method", "Depreciation start date", "Depreciation years", "Residual rate", "Original asset value", "Estimated residual value", "Monthly depreciation", "Accumulated depreciation", "Current net book value", "Depreciation status", "Maintenance provider", "Maintenance contract no.", "Maintenance start date", "Maintenance expiry date", "Maintenance notes", "Notes", "Asset owning department", "Tags",
    ),
}
ASSET_EXPORT_SHEET_TITLES = {"zh-CN": "资产台账", "en-US": "Asset ledger"}
ASSET_EXPORT_FILENAMES = {"zh-CN": "资产台账", "en-US": "asset-ledger"}
ASSET_EXPORT_STATUS_LABELS = {
    "zh-CN": ASSET_STATUS_LABELS,
    "en-US": {
        "in_stock": "In stock",
        "in_use": "In use",
        "idle": "Idle",
        "repair": "Under maintenance",
        "retired": "Retired",
    },
}
ASSET_EXPORT_DEPRECIATION_METHOD_LABELS = {
    "zh-CN": {"straight_line": "直线法"},
    "en-US": {"straight_line": "Straight-line"},
}
ASSET_EXPORT_DEPRECIATION_STATUS_LABELS = {
    "zh-CN": {
        "unconfigured": "未配置",
        "not_started": "尚未开始",
        "depreciating": "折旧中",
        "fully_depreciated": "已折旧完",
    },
    "en-US": {
        "unconfigured": "Not configured",
        "not_started": "Not started",
        "depreciating": "Depreciating",
        "fully_depreciated": "Fully depreciated",
    },
}
ASSET_EXPORT_MODEL_SOURCE_LABELS = {
    "zh-CN": {"standard": "标准型号", "legacy": "历史录入"},
    "en-US": {"standard": "Standard model", "legacy": "Legacy entry"},
}
ASSET_EXPORT_BOOLEAN_LABELS = {
    "zh-CN": {True: "是", False: "否"},
    "en-US": {True: "Yes", False: "No"},
}
AUDIT_EXPORT_HEADERS = {
    "zh-CN": ("时间", "操作人", "资源类型", "动作", "资源 ID", "变更前", "变更后", "附加信息"),
    "en-US": ("Time", "Actor", "Resource type", "Action", "Resource ID", "Before", "After", "Additional information"),
}
AUDIT_EXPORT_SHEET_TITLES = {"zh-CN": "操作日志", "en-US": "Audit logs"}
AUDIT_EXPORT_FILENAMES = {"zh-CN": "操作日志", "en-US": "audit-logs"}
AUDIT_EXPORT_DELETED_ACTOR_LABELS = {"zh-CN": "已删除账号", "en-US": "Deleted account"}
AUDIT_EXPORT_LIMIT_LABELS = {"zh-CN": "操作日志导出结果", "en-US": "Audit log export result"}


def _compact_requested(request) -> bool:
    return request.query_params.get("compact", "").strip().lower() in {"1", "true", "yes"}


def _export_timestamp():
    return system_localtime().strftime("%Y%m%d_%H%M%S")


def _normalize_export_locale(value):
    normalized = str(value or "").strip().lower().replace("_", "-")
    return "en-US" if normalized in {"en", "en-us"} else "zh-CN"


def _export_locale(request):
    requested_locale = request.query_params.get("locale")
    if requested_locale:
        return _normalize_export_locale(requested_locale)
    profile = getattr(request.user, "security_profile", None)
    return _normalize_export_locale(
        getattr(profile, "locale", None) or get_runtime_preferences().default_locale
    )


def _asset_export_locale(request):
    return _export_locale(request)


def _excel_value(value):
    """Keep user text as text so editable exports cannot inject formulas."""
    if value is None:
        return ""
    if isinstance(value, str) and value.lstrip()[:1] in {"=", "+", "-", "@"}:
        return f"'{value}"
    return value


def _append_excel_row(sheet, values):
    sheet.append([_excel_value(value) for value in values])


def _style_export_sheet(sheet, max_width=40):
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2563EB")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, datetime):
                cell.number_format = "yyyy-mm-dd hh:mm:ss"
            elif isinstance(cell.value, date):
                cell.number_format = "yyyy-mm-dd"
    for column in sheet.columns:
        values = [len(str(cell.value or "")) for cell in column]
        sheet.column_dimensions[get_column_letter(column[0].column)].width = min(max(max(values) + 2, 12), max_width)
    sheet.freeze_panes = "A2"


def _xlsx_response(book, filename):
    response = HttpResponse(content_type=XLSX_CONTENT_TYPE)
    ascii_filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("_") or "export.xlsx"
    response["Content-Disposition"] = (
        f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{quote(filename, safe="")}'
    )
    book.save(response)
    return response


def _csv_response(headers, rows, filename):
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer)
    writer.writerow([_excel_value(value) for value in headers])
    for row in rows:
        formatted = []
        for value in row:
            if isinstance(value, datetime):
                formatted.append(value.strftime("%Y-%m-%d %H:%M:%S"))
            elif isinstance(value, date):
                formatted.append(value.strftime("%Y-%m-%d"))
            else:
                formatted.append(_excel_value(value))
        writer.writerow(formatted)
    response = HttpResponse(buffer.getvalue().encode("utf-8"), content_type="text/csv; charset=utf-8")
    ascii_filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("_") or "export.csv"
    response["Content-Disposition"] = (
        f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{quote(filename, safe="")}'
    )
    return response


def _sanitize_export_stem(raw_name, fallback):
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", (raw_name or "")).strip(" .")
    if len(cleaned) > 80:
        cleaned = cleaned[:80].strip(" .")
    return cleaned or fallback


def _server_room_location_snapshot(room_id):
    room = ServerRoom.objects.select_related("data_center").get(pk=room_id)
    return {
        "data_center_id": room.data_center_id,
        "data_center": room.data_center.name,
        "server_room_id": room.pk,
        "server_room": room.name,
    }


def _data_center_location_snapshot(data_center_id):
    data_center = DataCenter.objects.get(pk=data_center_id)
    return {
        "data_center_id": data_center.pk,
        "data_center": data_center.name,
    }


def _export_limit_response(queryset, label):
    count = queryset.count()
    if count > EXPORT_MAX_ROWS:
        return Response({"detail": f"{label}超过 {EXPORT_MAX_ROWS} 条，请缩小筛选范围后重试"}, status=400)
    return None


def _export_decimal(value):
    if value is None or value == "":
        return ""
    return Decimal(str(value))


def _export_residual_rate(value):
    if value is None or value == "":
        return ""
    rate = Decimal(str(value)) * Decimal("100")
    return f"{format(rate, 'f').rstrip('0').rstrip('.') or '0'}%"


def _filtered_view_queryset(view_class, request, *, action="export", filter_backends=None):
    """Run the same DRF queryset/filter contract without pagination."""
    view = view_class()
    view.request = request
    view.args = ()
    view.kwargs = {}
    view.action = action
    if filter_backends is not None:
        view.filter_backends = filter_backends
    return view.filter_queryset(view.get_queryset())


class AuditedModelViewSetMixin(ResourceRevisionViewSetMixin):
    audit_resource = None

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    def audit_snapshot(self, instance):
        return model_snapshot(instance)

    def audit_extra(self, before, after, *, action):
        return None

    @transaction.atomic
    def perform_create(self, serializer):
        lock_creation_locations(serializer)
        instance = serializer.save()
        after = self.audit_snapshot(instance)
        write_audit_log(
            self.request,
            action="create",
            resource_type=self.audit_resource,
            resource_id=instance.pk,
            after=after,
            extra=self.audit_extra(None, after, action="create"),
        )

    @transaction.atomic
    def perform_update(self, serializer):
        before = self.audit_snapshot(serializer.instance)
        instance = serializer.save()
        after = self.audit_snapshot(instance)
        write_audit_log(
            self.request,
            action="update",
            resource_type=self.audit_resource,
            resource_id=instance.pk,
            before=before,
            after=after,
            extra=self.audit_extra(before, after, action="update"),
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        before = self.audit_snapshot(instance)
        extra = self.audit_extra(before, None, action="delete")
        resource_id = instance.pk
        instance.delete()
        write_audit_log(
            self.request,
            action="delete",
            resource_type=self.audit_resource,
            resource_id=resource_id,
            before=before,
            extra=extra,
        )


def _date_filter_errors(request, fields):
    """Return a field error for malformed ISO dates before they reach SQL."""
    for field in fields:
        value = request.query_params.get(field, "").strip()
        if value:
            try:
                date.fromisoformat(value)
            except ValueError:
                return {field: "日期必须使用 YYYY-MM-DD 格式"}
    return None


def _filter_system_date_range(queryset, field_name, start_value, end_value):
    """Filter a timestamp field by dates in the deployment timezone."""

    try:
        start = date.fromisoformat(start_value) if start_value else None
        end = date.fromisoformat(end_value) if end_value else None
    except ValueError:
        return queryset.none()
    start_at, end_at = system_date_bounds(start, end)
    if start_at is not None:
        queryset = queryset.filter(**{f"{field_name}__gte": start_at})
    if end_at is not None:
        queryset = queryset.filter(**{f"{field_name}__lt": end_at})
    return queryset


CUSTOM_FILTER_MAX_CONDITIONS = 8
CUSTOM_FILTER_OPERATOR_SUFFIXES = ("contains", "gte", "lte", "eq")
CUSTOM_FILTER_OPERATORS_BY_TYPE = {
    "text": {"contains", "eq"},
    "textarea": {"contains", "eq"},
    "number": {"eq", "gte", "lte"},
    "date": {"eq", "gte", "lte"},
    "boolean": {"eq"},
    "select": {"eq"},
    "multiselect": {"contains"},
}


def _applicable_custom_values():
    return AssetCustomValue.objects.filter(field__is_active=True).filter(
        Q(field__is_global=True)
        | Q(asset__asset_model__fieldset__items__field_id=F("field_id"))
        | Q(asset__asset_model__isnull=False, asset__asset_model__fieldset__isnull=True,
            asset__asset_model__device_type__default_fieldset__items__field_id=F("field_id"))
        | Q(asset__asset_model__isnull=True,
            asset__standalone_device_type__default_fieldset__items__field_id=F("field_id"))
    )


def _custom_filter_key_and_operator(query_key):
    field_part = query_key[len("custom__"):]
    for operator in CUSTOM_FILTER_OPERATOR_SUFFIXES:
        suffix = f"__{operator}"
        if field_part.endswith(suffix):
            return field_part[:-len(suffix)], operator
    return field_part, None


def _custom_filter_boolean(value):
    normalized = value.lower()
    if normalized in {"true", "1", "yes", "是"}:
        return True
    if normalized in {"false", "0", "no", "否"}:
        return False
    raise ValueError("必须是是或否")


def _custom_filter_multiselect_membership(value):
    if connection.vendor == "sqlite":
        return RawSQL(
            "EXISTS (SELECT 1 FROM json_each(json_value) WHERE json_type(json_value) = 'array' AND json_each.value = %s)",
            [value],
            output_field=BooleanField(),
        )
    if connection.vendor == "mysql":
        return RawSQL(
            "JSON_TYPE(json_value) = 'ARRAY' AND JSON_CONTAINS(json_value, JSON_QUOTE(%s), '$')",
            [value],
            output_field=BooleanField(),
        )
    return Q(json_value__contains=[value])


def _batch_error_message(error, fallback):
    detail = getattr(error, "detail", error)

    def flatten(value):
        if isinstance(value, dict):
            return "；".join(flatten(child) for child in value.values())
        if isinstance(value, (list, tuple)):
            return "；".join(flatten(child) for child in value)
        return str(value or "")

    return flatten(detail) or fallback


def _batch_error_code(error, fallback):
    detail = getattr(error, "detail", error)
    if isinstance(detail, dict) and detail.get("code"):
        return str(detail["code"]).upper()
    return fallback


class PersonViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = Person.objects.select_related("department", "account").order_by("name", "employee_no", "id")
    serializer_class = PersonSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "settings"
    audit_resource = "person"
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["name", "employee_no", "email", "organization", "contact", "department__name", "account__username", "account__first_name", "account__last_name", "account__email"]
    ordering_fields = ["name", "employee_no", "organization", "created_at", "updated_at"]
    ordering = ["name", "employee_no", "id"]

    def get_permissions(self):
        if self.action == "assets":
            return [CanViewPeopleRuntime(), CanViewAssetCustomFieldSchema()]
        if self.action == "handoff":
            return [IsAuthenticated()]
        if self.request.method in {"GET", "HEAD", "OPTIONS"} or self.action in {"list", "retrieve"}:
            return [CanViewPeopleRuntime()]
        return super().get_permissions()

    def get_serializer_class(self):
        if (
            self.action == "list"
            and self.request.query_params.get("compact", "").strip().lower() in {"1", "true", "yes"}
        ):
            return PersonOptionSerializer
        return super().get_serializer_class()

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="compact",
                type=OpenApiTypes.BOOL,
                required=False,
                description="返回人员选择器所需的轻量字段；默认返回人员管理列表的完整字段。",
            ),
        ],
        description="人员列表；compact=true 时仅返回选择器所需的人员标识、员工编号、部门和状态字段。",
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = Person.objects.select_related("department", "account").only(
                "id",
                "name",
                "employee_no",
                "department_id",
                "department__id",
                "department__name",
                "email",
                "account_id",
                "account__id",
                "account__email",
                "is_active",
            )
        else:
            queryset = super().get_queryset()
            user = self.request.user
            if scope_for(user).global_read and (can(user, "assets.view") or can(user, "assets.manage")):
                queryset = queryset.annotate(asset_count=Count(
                    "assigned_assets", filter=Q(assigned_assets__archived_at__isnull=True),
                ))
        if self.action in {"retrieve", "update", "partial_update", "destroy", "assets", "handoff"}:
            return queryset
        active = self.request.query_params.get("is_active", "true").strip().lower()
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=active == "true")
        department = self.request.query_params.get("department", "").strip()
        if department:
            try:
                queryset = queryset.filter(department_id=int(department))
            except (TypeError, ValueError):
                queryset = queryset.none()
        account = self.request.query_params.get("account", "").strip().lower()
        if account == "unlinked":
            queryset = queryset.filter(account__isnull=True)
        elif account == "linked":
            queryset = queryset.filter(account__isnull=False)
        if self.request.query_params.get("email_configured", "").strip().lower() in {"true", "1", "yes"}:
            queryset = queryset.filter(Q(email__gt="") | Q(account__email__gt=""))
        if self.request.query_params.get("search", "").strip():
            queryset = queryset.distinct()
        return queryset

    @action(detail=True, methods=["get"], url_path="assets")
    def assets(self, request, pk=None):
        person = self.get_object()
        base_qs = Asset.objects.filter(assigned_person_id=person.pk)
        asset_scope = scope_for(request.user)
        can_handoff = asset_scope.global_write and can(request.user, "assets.manage")
        visible_qs = visible_assets(
            request,
            base_qs.select_related(
                "standalone_manufacturer",
                "standalone_device_type",
                "asset_model__manufacturer",
                "asset_model__device_type",
                "asset_data_center",
                "rack_allocation__rack__room__data_center",
            ).annotate(
                has_open_fault=Exists(
                    FaultEvent.objects.filter(asset_id=OuterRef("pk"), is_closed=False)
                ),
            ),
        ).order_by("asset_no", "id")
        visible_count = visible_qs.count()

        search = request.query_params.get("search", "").strip()
        if search:
            visible_qs = visible_qs.filter(
                Q(asset_no__icontains=search)
                | Q(name__icontains=search)
                | Q(serial_number__icontains=search)
                | Q(asset_model__name__icontains=search)
                | Q(model_text__icontains=search)
            )

        rows = []
        for asset in visible_qs[:200]:
            allocation = getattr(asset, "rack_allocation", None)
            if allocation is not None and allocation.rack_id:
                rack = allocation.rack
                room = rack.room
                dc = room.data_center
                location_label = f"{dc.name} / {room.name} / {rack.code} (U{allocation.start_u}-U{allocation.end_u})"
            elif asset.asset_data_center_id:
                location_label = asset.asset_data_center.name
            else:
                location_label = ""
            device_type_name = (
                asset.asset_model.device_type.name
                if asset.asset_model_id and asset.asset_model.device_type_id
                else (asset.standalone_device_type.name if asset.standalone_device_type_id else "")
            )
            manufacturer_name = (
                asset.asset_model.manufacturer.name
                if asset.asset_model_id and asset.asset_model.manufacturer_id
                else (asset.standalone_manufacturer.name if asset.standalone_manufacturer_id else "")
            )
            model_name = asset.asset_model.name if asset.asset_model_id else (asset.model_text or "")
            block_reason = ""
            if asset.status == "repair":
                block_reason = "维修中资产由故障维修流程维护"
            elif asset.has_open_fault:
                block_reason = "存在未关闭故障，由维修流程维护"
            rows.append({
                "id": asset.pk,
                "asset_no": asset.asset_no,
                "name": asset.name,
                "status": asset.status,
                "serial_number": asset.serial_number or "",
                "device_type_name": device_type_name,
                "manufacturer_name": manufacturer_name,
                "model_name": model_name,
                "location_label": location_label,
                "has_open_fault": bool(asset.has_open_fault),
                "can_handoff": can_handoff and not block_reason,
                "block_reason": block_reason,
            })

        return Response({
            "person": PersonSerializer(person, context=self.get_serializer_context()).data,
            "total_assigned_count": visible_count,
            "visible_count": visible_count,
            "restricted_count": 0,
            "scope_restricted": not asset_scope.global_read,
            "results": rows,
        })

    @action(detail=True, methods=["post"], url_path="handoff")
    def handoff(self, request, pk=None):
        from .serializers import PersonHandoffSerializer
        person = self.get_object()
        serializer = PersonHandoffSerializer(
            data=request.data,
            context={**self.get_serializer_context(), "source_person": person},
        )
        serializer.is_valid(raise_exception=True)
        result = handoff_person_assets(request, person, serializer.validated_data)
        return Response(result)


class AssetViewSet(AuditedModelViewSetMixin, ScopedModelViewSet):
    max_custom_columns = 12
    queryset = Asset.all_objects.select_related(
        "assigned_person__department", "assigned_person__account", "standalone_manufacturer",
        "standalone_device_type__default_fieldset", "asset_model__manufacturer",
        "asset_model__device_type__default_fieldset", "asset_model__fieldset", "asset_data_center", "owning_department",
        "rack_allocation__rack__room__data_center",
    ).prefetch_related(
        "network_addresses", "procurement_records", "maintenance_contracts", "asset_tags__tag",
        "custom_values__field__options", "asset_model__fieldset__items__field__options",
        "asset_model__device_type__default_fieldset__items__field__options",
        "standalone_device_type__default_fieldset__items__field__options",
        "disposal",
    ).order_by("asset_no", "id")
    serializer_class = AssetSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "assets"
    audit_resource = "asset"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["status", "asset_model", "owning_department"]
    ordering_fields = ["asset_no", "name", "serial_number", "asset_model__name", "model_text"]
    ordering = ["asset_no", "id"]
    search_fields = [
        "asset_no", "name", "model_text", "serial_number", "purpose", "notes", "status",
        "standalone_manufacturer__name", "standalone_device_type__name", "asset_model__manufacturer__name",
        "asset_model__device_type__name", "asset_model__name", "asset_model__model_number",
        "assigned_person__name", "assigned_person__employee_no", "assigned_person__organization", "assigned_person__contact", "assigned_person__department__name",
        "assigned_person__account__username", "assigned_person__account__first_name", "assigned_person__account__last_name", "assigned_person__account__email",
        "network_addresses__address", "network_addresses__role", "network_addresses__status", "network_addresses__notes",
        "rack_allocation__rack__code", "rack_allocation__rack__room__name", "rack_allocation__rack__room__data_center__name",
        "rack_allocation__start_u", "rack_allocation__end_u",
        "procurement_records__purchase_date", "procurement_records__supplier", "procurement_records__order_no", "procurement_records__amount", "procurement_records__notes",
        "maintenance_contracts__provider", "maintenance_contracts__contract_no", "maintenance_contracts__notes",
        "maintenance_contracts__start_date", "maintenance_contracts__expiry_date",
        "asset_tags__tag__name", "searchable_custom_values__text_value", "searchable_custom_values__json_value",
    ]

    @extend_schema(
        parameters=[
            OpenApiParameter("rack_mounted", OpenApiTypes.BOOL, description="true 筛选已上架；false 筛选未上架资产。"),
            OpenApiParameter("archived", OpenApiTypes.BOOL, description="true 查看已归档资产；默认仅当前台账。"),
            OpenApiParameter(
                name="custom_columns",
                type=OpenApiTypes.STR,
                required=False,
                description="compact 台账列表需要返回的动态字段 key，支持逗号分隔或重复参数，最多 12 个。",
            ),
            OpenApiParameter(
                name="compact",
                type=OpenApiTypes.BOOL,
                required=False,
                description="使用资产台账的轻量列表响应。",
            ),
            OpenApiParameter(
                name="tags",
                type=OpenApiTypes.STR,
                required=False,
                description="按标签 ID 筛选资产，支持逗号分隔或重复参数；多个标签为 OR（命中任一标签）。",
            ),
            OpenApiParameter(
                name="data_center",
                type=OpenApiTypes.INT,
                required=False,
                description="按数据中心 ID 筛选资产；已上架资产按机柜所属数据中心，未上架资产按所属数据中心。",
            ),
            OpenApiParameter(
                name="warranty",
                type=OpenApiTypes.STR,
                required=False,
                enum=["within_30_days", "expired"],
                description="按维保到期状态筛选：within_30_days 表示今天至未来 30 天内到期，expired 表示已过期。",
            ),
            OpenApiParameter(
                name="custom__{field_key}__{operator}",
                type=OpenApiTypes.STR,
                required=False,
                description="动态字段筛选；operator 按字段类型使用 eq、contains、gte 或 lte。多个条件为 AND。",
            ),
            OpenApiParameter(
                name="ordering",
                type=OpenApiTypes.STR,
                required=False,
                enum=[
                    "asset_no", "-asset_no", "name", "-name",
                    "model_text", "-model_text", "asset_model__name", "-asset_model__name",
                    "serial_number", "-serial_number",
                ],
                description="资产列表排序字段；支持资产编号、名称、厂商/型号和序列号，前缀 - 表示降序。",
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True, description="资产详情返回的 revision，例如 \"12\"；缺失 428，过期 409。")])
    def update(self, request, *args, **kwargs):
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        # Keep newly written ownership and placement locked until the
        # authorized response has been materialized, just like update.
        return super().create(request, *args, **kwargs)

    @extend_schema(parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True, description="资产详情返回的 revision；缺失 428，过期 409。")])
    def partial_update(self, request, *args, **kwargs):
        return super().partial_update(request, *args, **kwargs)

    @extend_schema(request=AssetPlacementSerializer, responses=AssetDetailSerializer,
                   parameters=[OpenApiParameter("If-Match", str, location=OpenApiParameter.HEADER, required=True)])
    @action(detail=True, methods=["put"], url_path="placement")
    @transaction.atomic
    def placement(self, request, pk=None):
        self.get_object()
        serializer = AssetPlacementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        asset = change_asset_placement(asset_id=pk, request=request, **serializer.validated_data)
        return Response(AssetDetailSerializer(asset, context=self.get_serializer_context()).data)

    def get_queryset(self):
        queryset = super().get_queryset()
        queryset = visible_assets(self.request, queryset)
        if "rack_mounted" in self.request.query_params:
            mounted = self.request.query_params["rack_mounted"].lower()
            if mounted not in {"true", "false"}:
                raise DRFValidationError({"rack_mounted": "必须为 true 或 false"})
            queryset = queryset.filter(rack_allocation__isnull=mounted == "false")
        if not scope_for(self.request.user).full_directory_access():
            self.search_fields = [field for field in self.search_fields if not field.startswith("assigned_person__")]
        manufacturer = self.request.query_params.get("manufacturer", "").strip()
        if manufacturer.isdigit():
            queryset = queryset.filter(
                Q(asset_model__manufacturer_id=int(manufacturer))
                | Q(asset_model__isnull=True, standalone_manufacturer_id=int(manufacturer))
            )
        device_type = self.request.query_params.get("device_type", "").strip()
        if device_type.isdigit():
            queryset = queryset.filter(
                Q(asset_model__device_type_id=int(device_type))
                | Q(asset_model__isnull=True, standalone_device_type_id=int(device_type))
            )
        model = self.request.query_params.get("model", "").strip()
        if model:
            queryset = queryset.filter(
                Q(asset_model__name__icontains=model)
                | Q(asset_model__model_number__icontains=model)
                | Q(asset_model__isnull=True, model_text__icontains=model)
            )
        if self.request.query_params.get("search", "").strip():
            queryset = queryset.alias(searchable_custom_values=FilteredRelation(
                "custom_values", condition=Q(custom_values__pk__in=Subquery(_applicable_custom_values().values("pk"))),
            )).distinct()
        if self.action == "list" and self.request.query_params.get("compact", "").lower() in {"1", "true", "yes"}:
            requested_custom_columns = self._requested_custom_columns()
            queryset = queryset.select_related(
                "assigned_person__department", "assigned_person__account", "standalone_manufacturer",
                "standalone_device_type__default_fieldset", "asset_model__manufacturer", "asset_model__fieldset",
                "asset_model__device_type__default_fieldset", "asset_data_center", "rack_allocation__rack__room__data_center"
            ).prefetch_related(None).prefetch_related(
                Prefetch(
                    "network_addresses",
                    queryset=AssetNetworkAddress.objects.only("id", "asset_id", "role", "address"),
                ),
                Prefetch(
                    "procurement_records",
                    queryset=ProcurementRecord.objects.only("id", "asset_id", "purchase_date", "supplier", "order_no", "amount").order_by("-purchase_date", "-id"),
                ),
                Prefetch(
                    "maintenance_contracts",
                    queryset=MaintenanceContract.objects.only("id", "asset_id", "provider", "contract_no", "start_date", "expiry_date").order_by("-updated_at", "-id"),
                ),
                Prefetch("asset_tags", queryset=AssetTag.objects.select_related("tag")),
                "asset_model__fieldset__items", "asset_model__device_type__default_fieldset__items",
                "standalone_device_type__default_fieldset__items",
            )
            if requested_custom_columns:
                queryset = queryset.prefetch_related(
                    Prefetch(
                        "custom_values",
                        queryset=AssetCustomValue.objects.filter(
                            field__key__in=requested_custom_columns,
                            field__is_active=True,
                            field__list_visible=True,
                        ).select_related("field"),
                        to_attr="list_custom_values",
                    )
                )
        tag_ids = self._tag_filter_ids()
        if tag_ids:
            queryset = queryset.filter(asset_tags__tag_id__in=tag_ids)
        data_center = self.request.query_params.get("data_center", "").strip()
        try:
            data_center_id = int(data_center) if data_center else None
        except (TypeError, ValueError):
            data_center_id = None
        if data_center_id and data_center_id > 0:
            queryset = queryset.filter(
                Q(rack_allocation__rack__room__data_center_id=data_center_id)
                | Q(rack_allocation__isnull=True, asset_data_center_id=data_center_id)
            ).distinct()
        warranty = self.request.query_params.get("warranty", "").strip()
        if warranty == "within_30_days":
            today = system_localdate()
            queryset = queryset.filter(
                maintenance_contracts__expiry_date__gte=today,
                maintenance_contracts__expiry_date__lte=today + timedelta(days=30),
            ).distinct()
        elif warranty == "within_90_days":
            today = system_localdate()
            queryset = queryset.filter(
                maintenance_contracts__expiry_date__gte=today,
                maintenance_contracts__expiry_date__lte=today + timedelta(days=90),
            ).distinct()
        elif warranty == "active":
            today = system_localdate()
            queryset = queryset.filter(maintenance_contracts__expiry_date__gte=today).distinct()
        elif warranty == "expired":
            today = system_localdate()
            queryset = queryset.filter(maintenance_contracts__expiry_date__lt=today).distinct()
        elif warranty == "none":
            queryset = queryset.filter(
                ~Exists(MaintenanceContract.objects.filter(asset_id=OuterRef("pk"), expiry_date__isnull=False))
            )
        maintenance_provider = self.request.query_params.get("maintenance_provider", "").strip()
        if maintenance_provider:
            queryset = queryset.filter(maintenance_contracts__provider__icontains=maintenance_provider).distinct()
        for field, operator, value in self._validated_custom_filters():
            values = _applicable_custom_values().filter(
                asset_id=OuterRef("pk"),
                field_id=field.id,
            )
            if field.field_type in {"text", "textarea"}:
                lookup = "text_value__icontains" if operator == "contains" else "text_value"
                values = values.filter(**{lookup: value})
            elif field.field_type == "number":
                lookup = {"eq": "exact", "gte": "gte", "lte": "lte"}[operator]
                values = values.filter(**{f"number_value__{lookup}": value})
            elif field.field_type == "date":
                lookup = {"eq": "exact", "gte": "gte", "lte": "lte"}[operator]
                values = values.filter(**{f"date_value__{lookup}": value})
            elif field.field_type == "boolean":
                values = values.filter(boolean_value=value)
            elif field.field_type == "select":
                values = values.filter(text_value=value)
            else:
                values = values.filter(_custom_filter_multiselect_membership(value))
            queryset = queryset.filter(Exists(values))
        if tag_ids:
            queryset = queryset.distinct()
        return queryset

    def filter_queryset(self, queryset):
        """Keep list pagination deterministic after applying the ordering whitelist."""
        queryset = super().filter_queryset(queryset)
        raw_ordering = self.request.query_params.get("ordering", "").strip()
        if raw_ordering in {"maintenance_expiry", "-maintenance_expiry"}:
            queryset = queryset.annotate(
                maintenance_expiry_sort=Subquery(
                    MaintenanceContract.objects.filter(asset_id=OuterRef("pk"))
                    .order_by("-updated_at", "-id")
                    .values("expiry_date")[:1]
                )
            )
            expiry_order = (
                F("maintenance_expiry_sort").desc(nulls_last=True)
                if raw_ordering.startswith("-")
                else F("maintenance_expiry_sort").asc(nulls_last=True)
            )
            return queryset.order_by(expiry_order, "asset_no", "id")
        ordering = list(queryset.query.order_by or ())
        if not ordering:
            ordering = list(self.ordering)
        if not any(str(term).lstrip("-") == "id" for term in ordering):
            last_term = str(ordering[-1]) if ordering else "asset_no"
            ordering.append("-id" if last_term.startswith("-") else "id")
        return queryset.order_by(*ordering)

    def _tag_filter_ids(self):
        """Parse the multi-tag ID filter."""
        raw_values = self.request.query_params.getlist("tags")
        if not raw_values:
            return []
        values = []
        invalid = []
        for raw_value in raw_values:
            for part in str(raw_value).split(","):
                value = part.strip()
                if not value:
                    continue
                if not value.isdigit() or int(value) <= 0:
                    invalid.append(value)
                    continue
                values.append(int(value))
        if invalid:
            raise DRFValidationError({"tags": "标签筛选参数必须是正整数 ID"})
        return list(dict.fromkeys(values))

    def _validated_custom_filters(self):
        raw_conditions = [
            (query_key, value)
            for query_key, values in self.request.query_params.lists()
            if query_key.startswith("custom__")
            for value in values
        ]
        if not raw_conditions:
            return []
        if len(raw_conditions) > CUSTOM_FILTER_MAX_CONDITIONS:
            raise DRFValidationError({"custom_filters": f"动态筛选条件最多 {CUSTOM_FILTER_MAX_CONDITIONS} 条"})

        parsed = []
        field_keys = set()
        for query_key, raw_value in raw_conditions:
            field_key, explicit_operator = _custom_filter_key_and_operator(query_key)
            parsed.append((query_key, field_key, explicit_operator, raw_value))
            if field_key:
                field_keys.add(field_key)
        fields = {
            field.key: field
            for field in CustomField.objects.filter(key__in=field_keys).prefetch_related("options")
        }
        errors = []
        validated = []
        for query_key, field_key, explicit_operator, raw_value in parsed:
            if explicit_operator is None:
                errors.append(f"{query_key}：必须指定操作符")
                continue
            field = fields.get(field_key)
            if not field:
                errors.append(f"{query_key}：字段不存在")
                continue
            if not field.is_active:
                errors.append(f"{field.name}：字段已停用")
                continue
            if not field.filterable:
                errors.append(f"{field.name}：字段未开启筛选")
                continue
            operator = explicit_operator
            if operator not in CUSTOM_FILTER_OPERATORS_BY_TYPE.get(field.field_type, set()):
                errors.append(f"{field.name}：不支持“{operator}”操作")
                continue
            value = str(raw_value).strip()
            if not value:
                errors.append(f"{field.name}：筛选值不能为空")
                continue
            try:
                if field.field_type == "number":
                    value = Decimal(value)
                    if not value.is_finite():
                        raise ValueError("必须是有限数字")
                elif field.field_type == "date":
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                        raise ValueError("必须使用 YYYY-MM-DD 格式")
                    value = date.fromisoformat(value)
                elif field.field_type == "boolean":
                    value = _custom_filter_boolean(value)
                elif field.field_type in {"select", "multiselect"}:
                    active_options = {option.value for option in field.options.all() if option.is_active}
                    if value not in active_options:
                        raise ValueError("选项值不存在或已停用")
            except (InvalidOperation, ValueError) as exc:
                errors.append(f"{field.name}：{exc}")
                continue
            validated.append((field, operator, value))
        if errors:
            raise DRFValidationError({"custom_filters": errors})
        return validated

    def _requested_custom_columns(self) -> "list[str]":
        cached = getattr(self, "_requested_custom_columns_cache", None)
        if cached is not None:
            return cached

        raw_values = self.request.query_params.getlist("custom_columns")
        keys = []
        for raw_value in raw_values:
            keys.extend(part.strip() for part in raw_value.split(",") if part.strip())
        keys = list(dict.fromkeys(keys))
        if len(keys) > self.max_custom_columns:
            raise DRFValidationError({
                "custom_columns": f"动态列最多同时请求 {self.max_custom_columns} 个字段",
            })
        if not keys:
            self._requested_custom_columns_cache = []
            return []

        available = set(
            CustomField.objects.filter(
                key__in=keys,
                is_active=True,
                list_visible=True,
            ).values_list("key", flat=True)
        )
        missing = [key for key in keys if key not in available]
        if missing:
            raise DRFValidationError({
                "custom_columns": f"动态列不存在、已停用或未开启列表展示：{', '.join(missing)}",
            })
        self._requested_custom_columns_cache = keys
        return keys

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if self.action == "list" and self.request.query_params.get("compact", "").lower() in {"1", "true", "yes"}:
            context["requested_custom_columns"] = self._requested_custom_columns()
        else:
            context["requested_custom_columns"] = []
        return context

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return AssetWriteSerializer
        if self.action == "retrieve":
            return AssetDetailSerializer
        if self.request.query_params.get("compact", "").lower() in {"1", "true", "yes"}:
            return AssetListSerializer
        return AssetSerializer

    def perform_create(self, serializer):
        serializer.context["asset_write_audit"] = True
        serializer.save()

    def perform_update(self, serializer):
        serializer.context["asset_write_audit"] = True
        serializer.save()

    @extend_schema(
        responses=AssetAssignmentEventSerializer(many=True),
        description="按时间倒序分页返回资产使用人变化历史。历史记录只读。",
    )
    @action(detail=True, methods=["get"], url_path="assignment-history")
    def assignment_history(self, request, pk=None):
        asset = self.get_object()
        queryset = AssetAssignmentEvent.objects.filter(asset_id=asset.pk).select_related(
            "from_person__department", "to_person__department", "operator"
        ).order_by("-created_at", "-id")
        page = self.paginate_queryset(queryset)
        serializer = AssetAssignmentEventSerializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    @extend_schema(
        responses=AssetTimelineSerializer(many=True),
        description="按时间倒序分页返回单个资产的生命周期时间线。数据来自资产范围内的安全审计投影。",
    )
    @action(detail=True, methods=["get"], url_path="timeline")
    def timeline(self, request, pk=None):
        asset = self.get_object()
        queryset = asset_timeline_queryset(asset.pk)
        page = self.paginate_queryset(queryset)
        rows = page if page is not None else queryset
        serializer = AssetTimelineSerializer(serialize_timeline(rows, user=request.user), many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    @extend_schema(
        request=AssetAssignmentTargetSerializer,
        responses=AssetDetailSerializer,
        description="将当前未分配使用人的资产指定给一个启用人员。",
    )
    @action(detail=True, methods=["post"], url_path="assign")
    @transaction.atomic
    def assign(self, request, pk=None):
        self.get_object()
        serializer = AssetAssignmentTargetSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        asset, _event = assign_asset(
            asset_id=pk,
            target_person_id=serializer.validated_data["target_person"].pk,
            actor=request.user,
            request=request,
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(AssetDetailSerializer(asset, context=self.get_serializer_context()).data)

    @extend_schema(
        request=AssetAssignmentReturnSerializer,
        responses=AssetDetailSerializer,
        description="归还当前资产的使用人。",
    )
    @action(detail=True, methods=["post"], url_path="return")
    @transaction.atomic
    def return_asset(self, request, pk=None):
        self.get_object()
        serializer = AssetAssignmentReturnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        asset, _event = return_asset(
            asset_id=pk,
            actor=request.user,
            request=request,
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(AssetDetailSerializer(asset, context=self.get_serializer_context()).data)

    @extend_schema(
        request=AssetAssignmentTargetSerializer,
        responses=AssetDetailSerializer,
        description="将资产使用人转交给另一个启用人员。",
    )
    @action(detail=True, methods=["post"], url_path="transfer")
    @transaction.atomic
    def transfer(self, request, pk=None):
        self.get_object()
        serializer = AssetAssignmentTargetSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        asset, _event = transfer_asset(
            asset_id=pk,
            target_person_id=serializer.validated_data["target_person"].pk,
            actor=request.user,
            request=request,
            reason=serializer.validated_data.get("reason", ""),
        )
        return Response(AssetDetailSerializer(asset, context=self.get_serializer_context()).data)

    @extend_schema(
        request=AssetDisposalRequestSerializer,
        responses=AssetDetailSerializer,
        description="通过专用报废动作原子地记录处置事实并将资产置为已报废。",
    )
    @action(detail=True, methods=["post"], url_path="dispose")
    @transaction.atomic
    def dispose(self, request, pk=None):
        self.get_object()
        serializer = AssetDisposalRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dispose_asset(
            asset_id=pk,
            disposed_on=serializer.validated_data["disposed_on"],
            reason=serializer.validated_data["reason"],
            method=serializer.validated_data["method"],
            notes=serializer.validated_data.get("notes", ""),
            actor=request.user,
            request=request,
        )
        refreshed = self.get_queryset().get(pk=pk)
        return Response(AssetDetailSerializer(refreshed, context=self.get_serializer_context()).data)

    @extend_schema(request=None, responses=AssetDetailSerializer, description="恢复归档资产；原资产编号和业务状态保持不变。")
    @action(detail=True, methods=["post"], url_path="restore")
    @transaction.atomic
    def restore(self, request, pk=None):
        asset = restore_asset(asset_id=pk, request=request)
        return Response(AssetDetailSerializer(asset, context=self.get_serializer_context()).data)

    def perform_destroy(self, instance):
        try:
            archive_asset(asset_id=instance.pk, request=self.request)
        except IntegrityError as exc:
            raise DRFValidationError("资产存在关联数据，不能删除") from exc

    @extend_schema(
        request=AssetBatchDeleteSerializer,
        responses=AssetBatchDeleteResponseSerializer,
        description="批量归档资产；保留历史与附件，每条记录重新检查归档约束。",
    )
    @action(detail=False, methods=["post"], url_path="batch-delete")
    def batch_delete(self, request):
        serializer = AssetBatchDeleteSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        result = batch_archive_assets(request, serializer.validated_data["ids"])
        return Response(AssetBatchDeleteResponseSerializer(result).data)

    @extend_schema(
        request=AssetBatchAssignmentSerializer,
        responses=AssetBatchAssignmentResponseSerializer,
        description="批量指定或转交资产使用人；每条记录会重新执行单项使用人规则并返回逐条结果。",
    )
    @action(detail=False, methods=["post"], url_path="batch-assignment")
    def batch_assignment(self, request):
        serializer = AssetBatchAssignmentSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        result = batch_assign_assets(request, serializer.validated_data)
        return Response(AssetBatchAssignmentResponseSerializer(result).data)


    @extend_schema(
        request=AssetBulkEditSerializer,
        responses=AssetBulkEditResponseSerializer,
        description="批量编辑资产型号、位置、标签和用途；每条资产独立事务处理。",
    )
    @action(detail=False, methods=["post"], url_path="bulk-edit")
    def bulk_edit(self, request):
        serializer = AssetBulkEditSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        result = bulk_edit_assets(request, serializer.validated_data)
        return Response(AssetBulkEditResponseSerializer(result).data)

    @extend_schema(
        responses=OpenApiTypes.OBJECT,
        description="按当前自动编号规则只读预览接下来可用的资产编号，不消耗流水号。",
    )
    @action(detail=False, methods=["get"], url_path="next-asset-no")
    def next_asset_no(self, request):
        from .asset_numbering import preview_asset_numbers

        raw_count = request.query_params.get("count", "1")
        try:
            count = max(1, min(100, int(raw_count)))
        except (TypeError, ValueError):
            count = 1
        device_type = None
        asset_model_id = request.query_params.get("asset_model")
        if asset_model_id and str(asset_model_id).isdigit():
            model_obj = AssetModel.objects.select_related("device_type").filter(pk=int(asset_model_id)).first()
            if model_obj is not None:
                device_type = model_obj.device_type
        if device_type is None:
            device_type_id = request.query_params.get("device_type")
            if device_type_id and str(device_type_id).isdigit():
                device_type = DeviceType.objects.filter(pk=int(device_type_id)).first()
        data_center = None
        data_center_id = request.query_params.get("data_center")
        if data_center_id:
            if not re.fullmatch(r"[1-9][0-9]{0,18}", data_center_id) or int(data_center_id) > 9223372036854775807:
                return Response({"data_center": "数据中心编号无效"}, status=400)
            data_center = get_object_or_404(scoped(DataCenter.objects.all(), user=request.user), pk=int(data_center_id))
        try:
            data = preview_asset_numbers(
                count=count,
                device_type=device_type,
                data_center=data_center,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(data)

    @extend_schema(
        request=AssetBatchCreateSerializer,
        responses=OpenApiTypes.OBJECT,
        description="批量连号入库资产；公共属性共享，逐行独立事务创建并支持自动编号。",
    )
    @action(detail=False, methods=["post"], url_path="batch-create")
    def batch_create(self, request):
        serializer = AssetBatchCreateSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        result = batch_create_assets(request, serializer.validated_data)
        return Response(result, status=200)

    @extend_schema(
        responses=OpenApiTypes.OBJECT,
        description="按当前权限范围汇总资产维保到期分布及主要维保服务商。",
    )
    @action(detail=False, methods=["get"], url_path="maintenance-summary")
    def maintenance_summary(self, request):
        today = system_localdate()
        in_30 = today + timedelta(days=30)
        in_90 = today + timedelta(days=90)
        assets_qs = visible_assets(request, scoped(Asset.objects.all(), user=request.user))
        total_assets = assets_qs.count()
        contracts = MaintenanceContract.objects.filter(asset__in=assets_qs).values("provider", "expiry_date")

        expired = 0
        within_30_days = 0
        within_90_days = 0
        active = 0
        with_expiry = 0
        provider_stats = {}

        for row in contracts:
            expiry = row["expiry_date"]
            provider = (row["provider"] or "").strip()
            if expiry is not None:
                with_expiry += 1
                if expiry < today:
                    expired += 1
                else:
                    active += 1
                    if expiry <= in_30:
                        within_30_days += 1
                    if expiry <= in_90:
                        within_90_days += 1
            if provider:
                entry = provider_stats.setdefault(provider, {"name": provider, "count": 0, "expired": 0, "within_90_days": 0})
                entry["count"] += 1
                if expiry is not None:
                    if expiry < today:
                        entry["expired"] += 1
                    elif expiry <= in_90:
                        entry["within_90_days"] += 1

        providers = sorted(
            provider_stats.values(),
            key=lambda item: (-item["count"], item["name"]),
        )[:15]
        return Response({
            "total_assets": total_assets,
            "expired": expired,
            "within_30_days": within_30_days,
            "within_90_days": within_90_days,
            "active": active,
            "none": max(0, total_assets - with_expiry),
            "providers": providers,
        })

    @extend_schema(
        request=AssetBatchMaintenanceRenewSerializer,
        responses=AssetBatchMaintenanceRenewResponseSerializer,
        description="批量续保资产维保合同（支持按月顺延或统一指定到期日）；每条资产独立事务处理。",
    )
    @action(detail=False, methods=["post"], url_path="batch-maintenance-renew")
    def batch_maintenance_renew(self, request):
        serializer = AssetBatchMaintenanceRenewSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        result = batch_renew_maintenance(request, serializer.validated_data)
        return Response(AssetBatchMaintenanceRenewResponseSerializer(result).data)


class AttachmentViewSet(ResourceRevisionViewSetMixin, ScopedModelViewSet):
    queryset = Attachment.objects.select_related("asset", "repair__fault", "uploaded_by").order_by("-uploaded_at", "-id")
    serializer_class = AttachmentSerializer
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    @staticmethod
    def _parse_query_id(value, field):
        if value in (None, ""):
            return None
        try:
            parsed = int(value)
        except (TypeError, ValueError) as exc:
            raise DRFValidationError({field: "必须是正整数"}) from exc
        if parsed <= 0:
            raise DRFValidationError({field: "必须是正整数"})
        return parsed

    def _require(self, request, capability):
        if not can(request.user, capability):
            raise PermissionDenied("当前角色没有附件操作权限")

    def _scope_for_instance(self, instance):
        return "faults" if instance.repair_id else "assets"

    def get_object(self):
        instance = super().get_object()
        self._require(self.request, f"{self._scope_for_instance(instance)}.manage" if self.request.method not in {"GET", "HEAD", "OPTIONS"} else f"{self._scope_for_instance(instance)}.view")
        return instance

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method not in {"GET", "HEAD", "OPTIONS"}:
            queryset = queryset.filter(asset__archived_at__isnull=True)
        asset_id = self._parse_query_id(self.request.query_params.get("asset"), "asset")
        repair_id = self._parse_query_id(self.request.query_params.get("repair"), "repair")
        if self.action == "list" and asset_id is None and repair_id is None:
            raise DRFValidationError("请指定 asset 或 repair 查询附件")
        if self.action == "list" and asset_id is not None and repair_id is not None:
            raise DRFValidationError("请只指定 asset 或 repair 查询附件")
        if asset_id is not None:
            # Asset detail owns direct asset materials. Repair attachments are
            # exposed through the repair scope so a user with only
            # ``assets.view`` cannot enumerate maintenance documents.
            queryset = queryset.filter(asset_id=asset_id, repair_id__isnull=True)
            if self.action == "list":
                self._require(self.request, "assets.view")
        if repair_id is not None:
            queryset = queryset.filter(repair_id=repair_id)
            if self.action == "list":
                self._require(self.request, "faults.view")
        return queryset

    def create(self, request, *args, **kwargs):
        if request.data.get("repair") not in (None, ""):
            self._require(request, "faults.manage")
        else:
            self._require(request, "assets.manage")
        return super().create(request, *args, **kwargs)

    @action(detail=False, methods=["get"], url_path="categories")
    def categories(self, request):
        scope = request.query_params.get("scope", "asset").strip().lower()
        if scope not in {"asset", "repair"}:
            raise DRFValidationError({"scope": "scope 必须是 asset 或 repair"})
        self._require(request, "faults.view" if scope == "repair" else "assets.view")
        repair_categories = Attachment.REPAIR_CATEGORIES
        values = []
        for value, label in Attachment.CATEGORY_CHOICES:
            if scope == "repair" and value not in repair_categories:
                continue
            if scope == "asset" and value == Attachment.MAINTENANCE_REPORT:
                continue
            values.append({"value": value, "label": label, "scopes": [scope]})
        return Response(values)

    @action(detail=True, methods=["get"], url_path="download")
    def download(self, request, pk=None):
        instance = self.get_object()
        if not instance.file or not instance.file.storage.exists(instance.file.name):
            raise DRFValidationError("附件文件不存在")
        instance.file.open("rb")
        return FileResponse(
            instance.file,
            as_attachment=True,
            filename=instance.original_filename,
            content_type=instance.content_type or "application/octet-stream",
        )

    @transaction.atomic
    def perform_create(self, serializer):
        if serializer.validated_data.get("repair") is not None:
            from .repair_writes import admit_repair_attachment
            serializer.validated_data["repair"] = admit_repair_attachment(serializer.validated_data["repair"].pk, request=self.request)
        active_asset_for_update(serializer.validated_data["asset"].pk)
        instance = None
        try:
            instance = serializer.save(uploaded_by=self.request.user)
            write_audit_log(
                self.request,
                action="upload",
                resource_type="attachment",
                resource_id=instance.pk,
                after=AttachmentSerializer(instance).data,
                extra={"asset_id": instance.asset_id, "repair_id": instance.repair_id, "category": instance.category},
            )
        except Exception:
            if instance is not None and instance.file:
                cleanup_attachment_file(instance.file.storage, instance.file.name)
            raise

    @transaction.atomic
    def perform_update(self, serializer):
        if serializer.instance.repair_id is not None:
            from .repair_writes import admit_repair_attachment
            admit_repair_attachment(serializer.instance.repair_id, request=self.request)
        active_asset_for_update(serializer.instance.asset_id)
        # Validation can precede another file replacement. Refresh after
        # parent admission so a note edit preserves the current file reference.
        serializer.instance = get_object_or_404(
            Attachment.objects.select_for_update(), pk=serializer.instance.pk,
        )
        check_resource_revision(serializer.instance, self.request)
        before = AttachmentSerializer(serializer.instance).data
        old_name = serializer.instance.file.name
        instance = None
        try:
            instance = serializer.save()
            write_audit_log(
                self.request,
                action="update",
                resource_type="attachment",
                resource_id=instance.pk,
                before=before,
                after=AttachmentSerializer(instance).data,
                extra={"asset_id": instance.asset_id, "repair_id": instance.repair_id},
            )
        except Exception:
            if instance is not None and instance.file:
                cleanup_attachment_file(
                    instance.file.storage,
                    instance.file.name,
                    protected_name=old_name,
                )
            raise

    @transaction.atomic
    def perform_destroy(self, instance):
        if instance.repair_id is not None:
            from .repair_writes import admit_repair_attachment
            admit_repair_attachment(instance.repair_id, request=self.request)
        active_asset_for_update(instance.asset_id)
        instance = get_object_or_404(Attachment.objects.select_for_update(), pk=instance.pk)
        before = AttachmentSerializer(instance).data
        resource_id = instance.pk
        instance.delete()
        write_audit_log(
            self.request,
            action="delete",
            resource_type="attachment",
            resource_id=resource_id,
            before=before,
            extra={"asset_id": instance.asset_id, "repair_id": instance.repair_id},
        )


class RackViewSet(AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = Rack.objects.select_related("room", "room__data_center").prefetch_related(
        active_reservations_prefetch(),
        Prefetch(
            "allocations",
            queryset=RackUnitAllocation.objects.select_related(
                "asset",
                "asset__asset_model__manufacturer",
                "asset__asset_model__device_type",
                "asset__standalone_manufacturer",
                "asset__standalone_device_type",
                "rack__room__data_center",
            ),
        )
    )
    serializer_class = RackSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "racks"
    audit_resource = "rack"
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_fields = ["room", "room__data_center", "code", "status"]
    search_fields = ["code", "name", "rack_type", "owner_name", "room__name", "room__data_center__name"]

    def filter_queryset(self, queryset):
        # Nested resources have their own query contract (notably status).
        if self.action in {"reservations", "release_reservation", "placement_options"}:
            return queryset
        return super().filter_queryset(queryset)

    @extend_schema(parameters=[RackCapacityPlanQuerySerializer], responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["get"], url_path="capacity-plan")
    @transaction.atomic
    def capacity_plan(self, request):
        from .rack_planning import plan_rack_capacity
        query = RackCapacityPlanQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        inputs = query.validated_data
        racks = {rack.pk: rack for rack in scoped(
            Rack.objects.filter(pk__in=inputs["rack_ids"]).select_related("room__data_center").prefetch_related("allocations", active_reservations_prefetch()),
            user=request.user,
        )}
        if len(racks) != len(inputs["rack_ids"]):
            raise NotFound("机柜不存在或当前账号无权读取")
        scope = scope_for(request.user)
        remaining, sequence, excluded = inputs["quantity"], 0, 0
        plans = []
        for rack_id in inputs["rack_ids"]:
            rack = racks[rack_id]
            if not scope.full_department_access(center_id=rack.room.data_center_id):
                plans.append({"rack_id": rack_id, "status": "restricted"})
                excluded += 1
                continue
            if not (rack.is_active and rack.status == "in_use" and rack.room.is_active and rack.room.data_center.is_active):
                plans.append({"rack_id": rack_id, "status": "unavailable"})
                excluded += 1
                continue
            plan = plan_rack_capacity(rack.allocations.all(), rack.total_u, inputs["height_u"], remaining, reservations=active_rack_reservations(rack))
            for placement in plan["placements"]:
                sequence += 1
                placement["sequence"] = sequence
            remaining -= plan["planned_quantity"]
            plans.append({"rack_id": rack_id, "status": "ready", **plan})
        return Response({
            "height_u": inputs["height_u"], "quantity": inputs["quantity"],
            "allocated_quantity": inputs["quantity"] - remaining, "unallocated_quantity": remaining,
            "excluded_racks": excluded, "available_capacity": sum(plan.get("capacity", 0) for plan in plans),
            "generated_at": timezone.now().isoformat(), "plans": plans,
        }, headers={"Cache-Control": "no-store"})

    @extend_schema(parameters=[OpenApiParameter("asset_id", int), OpenApiParameter("reservation_id", int)], responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"], url_path="placement-options")
    def placement_options(self, request, pk=None):
        rack = self.get_object()
        query = RackPlacementOptionsSerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        asset_id = query.validated_data.get("asset_id")
        if asset_id is not None:
            if not can(request.user, "assets.view"):
                raise PermissionDenied("没有读取资产的权限")
            get_object_or_404(scoped(Asset.objects.all(), user=request.user), pk=asset_id)
        restricted = not scope_for(request.user).full_department_access(center_id=rack.room.data_center_id)
        accepts = rack.is_active and rack.status == "in_use" and rack.room.is_active and rack.room.data_center.is_active
        holds = active_rack_reservations(rack)
        reservation_id = query.validated_data.get("reservation_id")
        reservation = None
        if reservation_id is not None:
            from .rack_reservations import require_reservation_access
            require_reservation_access(rack, request, write=True)
            reservation = next((row for row in holds if row.pk == reservation_id), None)
            if reservation is None:
                raise NotFound("预留已结束或不属于目标机柜")
        ranges = rack_position_ranges(
            rack.allocations.all(), rack.total_u, exclude_asset_id=asset_id, reservations=holds,
            replace_reservation=reservation,
        )
        return Response({"total_u": rack.total_u, "data_center_id": rack.room.data_center_id, "server_room_id": rack.room_id, "occupancy_restricted": restricted, "accepts_assets": accepts,
                         "available_ranges": None if restricted else ranges["available_ranges"] if accepts else [],
                         "gap_ranges": None if restricted else ranges["gap_ranges"],
                         "reserved_ranges": None if restricted else ranges["reserved_ranges"]})

    @extend_schema(methods=["post"], request=RackUnitReservationInputSerializer, responses={201: RackUnitReservationSerializer},
                   parameters=[OpenApiParameter("If-Match", str, location=OpenApiParameter.HEADER, required=True)])
    @extend_schema(methods=["get"], responses=RackUnitReservationSerializer(many=True),
                   parameters=[OpenApiParameter("status", str, enum=["active", "released", "consumed", "all"])])
    @action(detail=True, methods=["get", "post"], url_path="reservations")
    @transaction.atomic
    def reservations(self, request, pk=None):
        from .models import RackUnitReservation
        from .rack_reservations import require_reservation_access, reserve_units
        rack = self.get_object()
        require_reservation_access(rack, request, write=request.method == "POST")
        if request.method == "POST":
            serializer = RackUnitReservationInputSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            row = reserve_units(rack_id=rack.pk, request=request, **serializer.validated_data)
            return Response(RackUnitReservationSerializer(row).data, status=201)
        state = request.query_params.get("status", "all")
        if state not in {"all", "active", "released", "consumed"}:
            raise DRFValidationError({"status": "预留状态无效"})
        rows = RackUnitReservation.objects.filter(rack=rack).select_related("created_by", "closed_by")
        if state != "all":
            rows = rows.filter(status=state)
        page = self.paginate_queryset(rows)
        serializer = RackUnitReservationSerializer(page if page is not None else rows, many=True)
        return self.get_paginated_response(serializer.data) if page is not None else Response(serializer.data)

    @extend_schema(request=None, responses=RackUnitReservationSerializer,
                   parameters=[OpenApiParameter("If-Match", str, location=OpenApiParameter.HEADER, required=True)])
    @action(detail=True, methods=["post"], url_path=r"reservations/(?P<reservation_id>[0-9]+)/release")
    def release_reservation(self, request, pk=None, reservation_id=None):
        from .rack_reservations import release_units
        self.get_object()
        row = release_units(rack_id=pk, reservation_id=reservation_id, request=request)
        return Response(RackUnitReservationSerializer(row).data)

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return RackOptionSerializer
        return super().get_serializer_class()

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="device_type",
                type=OpenApiTypes.INT,
                required=False,
                description="按已分配资产的设备类型 ID 筛选机柜。",
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = Rack.objects.select_related("room__data_center").only(
                "id",
                "room_id",
                "room__id",
                "room__name",
                "room__data_center_id",
                "room__data_center__id",
                "room__data_center__name",
                "code",
                "name",
                "total_u",
                "is_active",
                "status",
            )
        else:
            queryset = super().get_queryset()
        device_type = self.request.query_params.get("device_type", "").strip()
        if device_type:
            try:
                device_type_id = int(device_type)
            except ValueError:
                return queryset.none()
            if device_type_id <= 0:
                return queryset.none()
            readable_assets = scoped(Asset.all_objects.all(), user=self.request.user).values("pk")
            queryset = queryset.filter(
                Q(allocations__asset_id__in=readable_assets) & (
                    Q(allocations__asset__asset_model__device_type_id=device_type_id)
                    | Q(allocations__asset__asset_model__isnull=True,
                        allocations__asset__standalone_device_type_id=device_type_id)
                )
            ).distinct()
        active = self.request.query_params.get("is_active", "true").strip().lower()
        if self.action in {"retrieve", "update", "partial_update", "destroy", "reservations", "release_reservation", "placement_options"}:
            return queryset.order_by("room__data_center__name", "room__name", "code")
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=active == "true")
        status = self.request.query_params.get("status", "").strip()
        if status in RACK_STATUS_VALUES:
            queryset = queryset.filter(status=status)
        return queryset.order_by("room__data_center__name", "room__name", "code")

    def audit_extra(self, before, after, *, action):
        if action != "update" or before.get("room") == after.get("room"):
            return None
        return {
            "source": "rack_location_correction",
            "old_location": _server_room_location_snapshot(before["room"]),
            "new_location": _server_room_location_snapshot(after["room"]),
            "affected_assets": RackUnitAllocation.objects.filter(rack_id=after["id"]).count(),
        }

    @transaction.atomic
    def perform_update(self, serializer):
        # Lock the complete physical hierarchy in the same order as asset
        # placement: data centers -> rooms -> racks -> allocations -> assets.
        current_room_id = serializer.instance.room_id
        target_room = serializer.validated_data.get("room")
        target_room_id = target_room.pk if target_room is not None else current_room_id
        locked_rack = lock_rack_location(
            rack_id=serializer.instance.pk,
            target_room_id=target_room_id,
        )
        locked_serializer = self.get_serializer(
            locked_rack,
            data=self.request.data,
            partial=self.request.method == "PATCH",
        )
        locked_serializer.is_valid(raise_exception=True)
        super().perform_update(locked_serializer)
        serializer.instance = locked_serializer.instance

    @transaction.atomic
    def perform_destroy(self, instance):
        from django.db.models.deletion import ProtectedError

        instance = lock_rack_location(rack_id=instance.pk)
        if instance.unit_reservations.filter(status="active").exists():
            raise DRFValidationError("机柜仍有有效 U 位预留，请先释放预留")
        if instance.allocations.exists():
            raise DRFValidationError("机柜仍有资产占用，不能删除，请先迁移资产或停用机柜")
        try:
            super().perform_destroy(instance)
        except ProtectedError as exc:
            raise DRFValidationError("机柜仍有资产占用，不能删除，请先迁移资产或停用机柜") from exc


class ServerRoomViewSet(AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = ServerRoom.objects.select_related("data_center").annotate(
        racks_count=Count("racks", distinct=True),
        assets_count=Count("racks__allocations__asset", distinct=True),
    ).order_by("data_center__name", "name")
    serializer_class = ServerRoomSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "racks"
    audit_resource = "server_room"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["data_center", "is_active"]
    search_fields = ["name", "data_center__name"]
    ordering_fields = ["name", "created_at", "updated_at"]

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return ServerRoomOptionSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = ServerRoom.objects.select_related("data_center").only(
                "id",
                "data_center_id",
                "data_center__id",
                "data_center__name",
                "name",
                "is_active",
            )
        else:
            queryset = super().get_queryset()
        if self.action in {"retrieve", "update", "partial_update", "destroy"}:
            return queryset
        active = self.request.query_params.get("is_active", "true").strip().lower()
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=active == "true")
        return queryset

    def audit_extra(self, before, after, *, action):
        if action != "update" or before.get("data_center") == after.get("data_center"):
            return None
        room_id = after["id"]
        return {
            "source": "server_room_location_correction",
            "old_location": {
                **_data_center_location_snapshot(before["data_center"]),
                "server_room_id": room_id,
                "server_room": before.get("name", ""),
            },
            "new_location": {
                **_data_center_location_snapshot(after["data_center"]),
                "server_room_id": room_id,
                "server_room": after.get("name", ""),
            },
            "affected_racks": Rack.objects.filter(room_id=room_id).count(),
            "affected_assets": RackUnitAllocation.objects.filter(rack__room_id=room_id).count(),
        }

    @transaction.atomic
    def perform_update(self, serializer):
        needs_location_lock = "data_center" in self.request.data
        locked_room = None
        if needs_location_lock:
            # A room reparenting changes the effective data center of every
            # rack below it. Lock the complete hierarchy before validating
            # again against the locked rows.
            room_id = serializer.instance.pk
            target_data_center = serializer.validated_data.get("data_center")
            target_data_center_id = (
                target_data_center.pk
                if target_data_center is not None
                else serializer.instance.data_center_id
            )
            locked_room = lock_server_room_location(
                room_id=room_id,
                target_data_center_id=target_data_center_id,
            )
            locked_serializer = self.get_serializer(
                locked_room,
                data=self.request.data,
                partial=self.request.method == "PATCH",
            )
            locked_serializer.is_valid(raise_exception=True)
            if locked_serializer.validated_data.get("is_active") is False:
                if locked_room.is_active and locked_room.spare_stocks.filter(quantity__gt=0).exists():
                    from rest_framework.exceptions import ValidationError as DRFValidationError
                    raise DRFValidationError("机房仍有备件库存，无法停用，请先调出、出库或报废库存")
            super().perform_update(locked_serializer)
            serializer.instance = locked_serializer.instance
            return
        elif serializer.validated_data.get("is_active") is False:
            locked_room = ServerRoom.objects.select_for_update().get(pk=serializer.instance.pk)
        if serializer.validated_data.get("is_active") is False:
            if locked_room is None:
                locked_room = ServerRoom.objects.select_for_update().get(pk=serializer.instance.pk)
            if locked_room.is_active and locked_room.spare_stocks.filter(quantity__gt=0).exists():
                from rest_framework.exceptions import ValidationError as DRFValidationError
                raise DRFValidationError("机房仍有备件库存，无法停用，请先调出、出库或报废库存")
        super().perform_update(serializer)

    @transaction.atomic
    def perform_destroy(self, instance):
        # The initial object lookup is scoped, but a room can be reparented
        # between that lookup and the delete. Lock the complete location graph
        # and re-check the caller's write scope before evaluating constraints.
        instance = lock_server_room_location(room_id=instance.pk)
        if instance.racks.exists():
            racks = list(instance.racks.values_list("code", flat=True)[:5])
            raise DRFValidationError(
                f"机房仍包含机柜（{', '.join(racks)}），不能删除，请先迁移或删除机柜后再操作"
            )
        if instance.inventory_tasks.exists():
            raise DRFValidationError("机房存在盘点任务记录，不能删除")
        try:
            super().perform_destroy(instance)
        except ProtectedError as exc:
            if instance.inventory_tasks.exists():
                raise DRFValidationError("机房存在盘点任务记录，不能删除") from exc
            if instance.spare_stocks.exists():
                raise DRFValidationError("机房仍有备件库存，不能删除，请先调整库存地点") from exc
            if instance.spare_source_transactions.exists() or instance.spare_target_transactions.exists():
                raise DRFValidationError("机房存在备件库存流水，不能删除") from exc
            raise DRFValidationError("机房仍被其他业务数据引用，不能删除") from exc


class DataCenterViewSet(AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = DataCenter.objects.annotate(
        assets_count=(
            Count("rooms__racks__allocations__asset", filter=Q(rooms__racks__allocations__asset__archived_at__isnull=True), distinct=True)
            + Count(
                "unmounted_assets",
                filter=Q(unmounted_assets__rack_allocation__isnull=True, unmounted_assets__archived_at__isnull=True),
                distinct=True,
            )
        ),
        rooms_count=Count("rooms", distinct=True),
    ).order_by("name")
    serializer_class = DataCenterSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "racks"
    audit_resource = "data_center"

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return DataCenterOptionSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = DataCenter.objects.only("id", "name", "address", "is_active").order_by("name", "id")
        else:
            queryset = super().get_queryset()
        # Keep inactive data centers addressable for administrator actions.
        # The list defaults to active entries, but update/delete must still
        # resolve a previously disabled entry instead of returning 404.
        if self.action in {"retrieve", "update", "partial_update", "destroy"}:
            return queryset
        active = self.request.query_params.get("is_active", "true").strip().lower()
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=active == "true")
        search = self.request.query_params.get("search", "").strip()
        if search:
            queryset = queryset.filter(Q(name__icontains=search) | Q(address__icontains=search))
        return queryset

    @transaction.atomic
    def perform_update(self, serializer):
        if serializer.validated_data.get("is_active") is False:
            locked_data_center = DataCenter.objects.select_for_update().get(pk=serializer.instance.pk)
            if locked_data_center.is_active and locked_data_center.spare_stocks.filter(quantity__gt=0).exists():
                from rest_framework.exceptions import ValidationError as DRFValidationError
                raise DRFValidationError("数据中心仍有备件库存，无法停用，请先调出、出库或报废库存")
        super().perform_update(serializer)

    @transaction.atomic
    def perform_destroy(self, instance):
        # Keep inactive centers addressable while still rechecking scope under
        # the center lock. The inherited scoped lookup alone is not enough for
        # a concurrent reparent or delete.
        instance = DataCenter.objects.select_for_update().get(pk=instance.pk)
        require_object(instance)
        if instance.rooms.exists():
            from rest_framework.exceptions import ValidationError as DRFValidationError
            rooms = list(instance.rooms.values_list("name", flat=True)[:5])
            raise DRFValidationError(f"数据中心仍包含机房（{', '.join(rooms)}），不能删除，请先删除机房或停用")
        try:
            super().perform_destroy(instance)
        except Exception as exc:
            from django.db.models.deletion import ProtectedError
            from rest_framework.exceptions import ValidationError as DRFValidationError
            if isinstance(exc, ProtectedError):
                if Asset.all_objects.filter(asset_data_center=instance).exists():
                    raise DRFValidationError("数据中心仍被当前或归档资产引用，不能删除，请先停用") from exc
                if instance.inventory_tasks.exists():
                    raise DRFValidationError("数据中心仍有历史盘点任务，不能删除") from exc
                if instance.spare_stocks.exists():
                    raise DRFValidationError("数据中心仍有备件库存，不能删除，请先调整库存地点") from exc
                if instance.spare_source_transactions.exists() or instance.spare_target_transactions.exists():
                    raise DRFValidationError("数据中心存在备件库存流水，不能删除") from exc
            raise

class DictionaryViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    search_fields = ["name"]
    ordering_fields = ["name", "created_at", "updated_at"]
    ordering = ["name", "id"]

    permission_classes = [BusinessRolePermission]
    permission_resource = "settings"

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return DictionaryOptionSerializer
        return super().get_serializer_class()

    def can_view_inactive(self):
        return can(self.request.user, "settings.manage")

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = self.queryset.model._default_manager.all().only(
                "id", "name", "is_active"
            )
        else:
            queryset = self.queryset.annotate(assets_count=Count("assets", filter=Q(assets__archived_at__isnull=True)))
        if self.action in {"retrieve", "update", "partial_update", "destroy"}:
            return queryset
        active = self.request.query_params.get("is_active", "true").strip().lower()
        if not self.can_view_inactive():
            active = "true"
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=active == "true")
        return queryset

    def perform_create(self, serializer):
        super().perform_create(serializer)
        instance = serializer.instance
        instance.assets_count = 0

    def perform_update(self, serializer):
        SharedReferenceWriteMixin.perform_update(self, serializer)
        instance = serializer.instance
        instance.assets_count = instance.assets.count()


class DepartmentViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = Department.objects.select_related("parent").annotate(
        people_count=Count("people", distinct=True),
    ).order_by("name", "id")
    serializer_class = DepartmentSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "settings"
    audit_resource = "department"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["parent"]
    search_fields = ["name", "code", "parent__name"]
    ordering_fields = ["name", "code", "created_at", "updated_at"]
    ordering = ["name", "id"]

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return DepartmentOptionSerializer
        return super().get_serializer_class()

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [CanViewDepartmentRuntime()]
        return super().get_permissions()

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = Department.objects.select_related("parent").only(
                "id",
                "name",
                "code",
                "parent_id",
                "parent__id",
                "parent__name",
            )
        else:
            queryset = super().get_queryset()
        return queryset


class DeviceTypeViewSet(DictionaryViewSet):
    queryset = DeviceType.objects.select_related("default_fieldset").all()
    serializer_class = DeviceTypeSerializer
    audit_resource = "device_type"

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return DeviceTypeOptionSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = DeviceType.objects.select_related("default_fieldset").only(
                "id",
                "name",
                "color",
                "is_active",
                "default_fieldset_id",
                "default_fieldset__id",
                "default_fieldset__name",
            )
        else:
            queryset = self.queryset.annotate(
                assets_count=Count("standalone_assets", filter=Q(standalone_assets__archived_at__isnull=True), distinct=True) + Count("asset_models__assets", filter=Q(asset_models__assets__archived_at__isnull=True), distinct=True),
                custom_fields_count=Count("default_fieldset__items__field", distinct=True),
            )
        if self.action in {"retrieve", "update", "partial_update", "destroy"}:
            return queryset
        active = self.request.query_params.get("is_active", "true").strip().lower()
        if not self.can_view_inactive():
            active = "true"
        return queryset.filter(is_active=active == "true") if active in {"true", "false"} else queryset

    def perform_create(self, serializer):
        super().perform_create(serializer)
        serializer.instance.custom_fields_count = 0

    def perform_update(self, serializer):
        SharedReferenceWriteMixin.perform_update(self, serializer)
        serializer.instance.custom_fields_count = serializer.instance.default_fieldset.items.count() if serializer.instance.default_fieldset_id else 0


class AssetModelViewSet(DictionaryViewSet):
    queryset = AssetModel.objects.select_related("manufacturer", "device_type__default_fieldset", "fieldset").all()
    serializer_class = AssetModelSerializer
    audit_resource = "asset_model"
    filterset_fields = ["manufacturer", "device_type", "is_active"]
    search_fields = ["name", "model_number", "manufacturer__name", "device_type__name"]
    ordering_fields = ["name", "model_number", "created_at", "updated_at"]

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [CanViewManufacturerRuntime()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action == "list" and self.request.query_params.get("compact", "").lower() in {"1", "true", "yes"}:
            return AssetModelOptionSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        queryset = super().get_queryset().select_related("manufacturer", "device_type__default_fieldset", "fieldset")
        if self.action == "list" and _compact_requested(self.request):
            queryset = queryset.only(
                "id",
                "name",
                "manufacturer_id",
                "manufacturer__id",
                "manufacturer__name",
                "device_type_id",
                "device_type__id",
                "device_type__name",
                "device_type__default_fieldset_id",
                "device_type__default_fieldset__id",
                "device_type__default_fieldset__name",
                "fieldset_id",
                "fieldset__id",
                "fieldset__name",
                "model_number",
                "default_warranty_months",
                "expected_life_months",
                "notes",
                "is_active",
            )
        fieldset = self.request.query_params.get("fieldset", "").strip()
        if fieldset:
            if not fieldset.isdigit() or int(fieldset) <= 0:
                return queryset.none()
            fieldset_id = int(fieldset)
            queryset = queryset.filter(
                Q(fieldset_id=fieldset_id)
                | Q(fieldset__isnull=True, device_type__default_fieldset_id=fieldset_id)
            )
        return queryset


class CustomFieldSetViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = CustomFieldSet.objects.prefetch_related(
        Prefetch("items", queryset=fieldset_items_queryset(include_inactive_options=True))
    ).annotate(
        models_count=Count("asset_models", distinct=True),
        device_types_count=Count("default_for_device_types", distinct=True),
    ).order_by("name", "id")
    serializer_class = CustomFieldSetSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "custom_fields"
    audit_resource = "custom_fieldset"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["is_active"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at", "updated_at"]

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return CustomFieldSetOptionSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = CustomFieldSet.objects.only("id", "name", "description", "is_active")
        else:
            queryset = super().get_queryset()
        if self.action in {"retrieve", "update", "partial_update", "destroy", "replace_items"}:
            return queryset
        active = self.request.query_params.get("is_active", "true").strip().lower()
        if not can(self.request.user, "custom_fields.manage"):
            active = "true"
        if active in {"true", "false"}:
            queryset = queryset.filter(is_active=active == "true")
        return queryset


    @extend_schema(parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True)])
    @action(detail=True, methods=["put"], url_path="items")
    def replace_items(self, request, pk=None):
        fieldset = self.get_object()
        serializer = CustomFieldSetItemsWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fieldset = edit_fieldset_items(request, fieldset.pk, serializer.validated_data["items"])
        return Response(CustomFieldSetSerializer(fieldset).data)


class CustomFieldViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = CustomField.objects.prefetch_related("options").annotate(
        assets_count=Count("asset_values__asset", filter=Q(asset_values__asset__archived_at__isnull=True), distinct=True),
        fieldsets_count=Count("fieldset_items__fieldset", distinct=True),
    ).order_by("-is_global", "global_sort_order", "name", "id")
    serializer_class = CustomFieldSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "custom_fields"
    audit_resource = "custom_field"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["field_type", "is_active", "is_global"]
    search_fields = ["key", "name"]
    ordering_fields = ["name", "global_sort_order", "created_at", "updated_at"]

    def get_permissions(self):
        if self.action == "schema_fields":
            return [CanViewAssetCustomFieldSchema()]
        return super().get_permissions()

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action not in {"retrieve", "update", "partial_update", "destroy"}:
            active = self.request.query_params.get("is_active", "true").strip().lower()
            if not can(self.request.user, "custom_fields.manage"):
                active = "true"
            if active in {"true", "false"}:
                queryset = queryset.filter(is_active=active == "true")
        return queryset

    @extend_schema(
        parameters=[
            OpenApiParameter(name="asset", type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name="asset_model", type=OpenApiTypes.INT, required=False),
            OpenApiParameter(name="device_type", type=OpenApiTypes.INT, required=False),
            OpenApiParameter(
                name="list_visible",
                type=OpenApiTypes.BOOL,
                required=False,
                description="仅返回启用且允许台账列展示的字段。",
            ),
            OpenApiParameter(
                name="filterable",
                type=OpenApiTypes.BOOL,
                required=False,
                description="仅返回启用且允许台账筛选的字段；返回选项仅包含启用选项。",
            ),
        ],
        responses=CustomFieldRuntimeSchemaSerializer(many=True),
    )
    @action(detail=False, methods=["get"], url_path="schema", pagination_class=None, filter_backends=[])
    def schema_fields(self, request):
        list_visible = request.query_params.get("list_visible", "").strip().lower() in {"1", "true", "yes"}
        filterable = request.query_params.get("filterable", "").strip().lower() in {"1", "true", "yes"}
        scope_values = {
            key: request.query_params.get(key, "").strip()
            for key in ("asset", "asset_model", "device_type")
            if request.query_params.get(key, "").strip()
        }
        if len(scope_values) > 1:
            raise DRFValidationError("asset、asset_model 和 device_type 只能提交一个")
        if list_visible or filterable:
            global_qs = global_fields_queryset(include_inactive=False, include_inactive_options=False)
            filters = {"field__is_active": True}
            if list_visible:
                filters["field__list_visible"] = True
                global_qs = global_qs.filter(list_visible=True)
            if filterable:
                filters["field__filterable"] = True
                global_qs = global_qs.filter(filterable=True)
            seen = set()
            unique_items = []
            for field in global_qs:
                seen.add(field.pk)
                unique_items.append(
                    EffectiveFieldItem(
                        field=field,
                        required=field.global_required,
                        group=field.global_group,
                        sort_order=field.global_sort_order,
                        is_global_inherited=True,
                    )
                )
            items = fieldset_items_queryset().filter(**filters)
            for item in items:
                if item.field_id not in seen:
                    seen.add(item.field_id)
                    unique_items.append(item)
            return Response(CustomFieldRuntimeSchemaSerializer(unique_items, many=True).data)

        if not scope_values:
            items = resolve_effective_field_items(include_inactive=False, include_inactive_options=False)
            return Response(CustomFieldRuntimeSchemaSerializer(items, many=True).data)
        scope, raw_id = next(iter(scope_values.items()))
        if not raw_id.isdigit():
            raise DRFValidationError({scope: "必须是有效的正整数 ID"})
        if scope == "asset":
            query = Asset.objects.select_related(
                "asset_model__fieldset", "asset_model__device_type__default_fieldset",
                "standalone_device_type__default_fieldset",
            )
            asset = get_object_or_404(scoped(query, user=request.user), pk=int(raw_id))
            items = resolve_effective_field_items(
                asset=asset,
                include_inactive=True,
                include_inactive_options=True,
            )
        elif scope == "asset_model":
            asset_model = get_object_or_404(AssetModel.objects.select_related("fieldset", "device_type__default_fieldset"), pk=int(raw_id))
            items = resolve_effective_field_items(
                asset_model=asset_model,
                include_inactive=False,
                include_inactive_options=False,
            )
        else:
            device_type = get_object_or_404(DeviceType.objects.select_related("default_fieldset"), pk=int(raw_id))
            items = resolve_effective_field_items(
                device_type=device_type,
                include_inactive=False,
                include_inactive_options=False,
            )
        return Response(CustomFieldRuntimeSchemaSerializer(items, many=True).data)


class CustomFieldOptionViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = CustomFieldOption.objects.select_related("field").order_by("field_id", "sort_order", "id")
    serializer_class = CustomFieldOptionSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "custom_fields"
    audit_resource = "custom_field_option"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["field", "is_active"]
    search_fields = ["value", "label", "field__name"]
    ordering_fields = ["sort_order", "created_at", "updated_at"]


class TagViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = Tag.objects.annotate(assets_count=Count("asset_tags__asset", filter=Q(asset_tags__asset__archived_at__isnull=True), distinct=True)).order_by("name", "id")
    serializer_class = TagSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "tags"
    audit_resource = "tag"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["is_active"]
    search_fields = ["name"]
    ordering_fields = ["name", "created_at", "updated_at"]

    def get_serializer_class(self):
        if self.action == "list" and _compact_requested(self.request):
            return TagOptionSerializer
        return super().get_serializer_class()

    def get_permissions(self):
        if self.action in {"list", "retrieve"} or self.request.method in {"GET", "HEAD", "OPTIONS"}:
            return [CanViewAssetTagsRuntime()]
        return super().get_permissions()

    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = Tag.objects.only("id", "name", "is_active")
        else:
            queryset = super().get_queryset()
        if self.action not in {"retrieve", "update", "partial_update", "destroy"}:
            active = self.request.query_params.get("is_active", "true").strip().lower()
            if not can(self.request.user, "tags.manage"):
                active = "true"
            if active in {"true", "false"}:
                queryset = queryset.filter(is_active=active == "true")
        return queryset


class SparePartViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = SparePart.objects.select_related("manufacturer", "category").annotate(
        total_quantity=Coalesce(Sum("stocks__quantity"), 0),
        location_count=Count("stocks", distinct=True),
        stock_movement_exists=Exists(SpareStockTransaction.objects.filter(part=OuterRef("pk"))),
    ).order_by("name", "category__name", "id")
    serializer_class = SparePartSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "spares"
    audit_resource = "spare_part"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["category", "manufacturer"]
    search_fields = [
        "code", "name", "category__name", "category__code", "manufacturer__name", "model", "specification",
        "storage_location", "notes",
    ]
    ordering_fields = ["code", "name", "category", "category__name", "safety_stock", "created_at", "updated_at"]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return SparePartDetailSerializer
        if self.action == "list" and _compact_requested(self.request):
            return SparePartOptionSerializer
        return super().get_serializer_class()


    def get_queryset(self):
        if self.action == "list" and _compact_requested(self.request):
            queryset = SparePart.objects.select_related("manufacturer", "category").only(
                "id",
                "code",
                "name",
                "category_id",
                "category__id",
                "category__name",
                "manufacturer_id",
                "manufacturer__id",
                "manufacturer__name",
                "model",
                "storage_location",
                "unit",
            )
        else:
            queryset = super().get_queryset()
        # A part can be stored at more than one location. Filter through its
        # stock balances and de-duplicate the result when it matches several
        # locations.
        location = {}
        for field in ("data_center", "server_room"):
            value = self.request.query_params.get(field, "").strip()
            if not value:
                continue
            try:
                pk = int(value) if value.isascii() and value.isdecimal() else 0
            except ValueError:
                pk = 0
            if not 1 <= pk <= 2**63 - 1:
                raise DRFValidationError({field: "位置 ID 必须是正整数"})
            location[f"{field}_id"] = pk
        if location:
            matching_stock = SpareStock.objects.filter(part_id=OuterRef("pk"), **location)
            queryset = queryset.filter(Exists(scoped(matching_stock, user=self.request.user)))
        return queryset

    def perform_create(self, serializer):
        serializer.instance = create_spare_part_with_stock(
            validated_data=serializer.validated_data, operator=self.request.user, request=self.request,
        )


class SpareStockViewSet(ScopedReadOnlyModelViewSet):
    queryset = SpareStock.objects.select_related("part", "part__category", "part__manufacturer", "data_center", "server_room").order_by(
        "part__name", "data_center__name", "server_room__name", "id"
    )
    serializer_class = SpareStockSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "spares"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["part", "data_center", "server_room"]
    search_fields = [
        "part__code", "part__name", "part__model", "part__manufacturer__name",
        "data_center__name", "server_room__name",
    ]
    ordering_fields = ["quantity", "updated_at"]

    def get_serializer_class(self):
        if _compact_requested(self.request):
            return SpareStockOptionSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        queryset = super().get_queryset()
        if _compact_requested(self.request):
            queryset = queryset.select_related(None).select_related(
                "part", "data_center", "server_room"
            ).only(
                "id",
                "part_id",
                "part__id",
                "part__code",
                "part__name",
                "part__model",
                "data_center_id",
                "data_center__id",
                "data_center__name",
                "server_room_id",
                "server_room__id",
                "server_room__name",
                "quantity",
            )
        return queryset


class SpareStockTransactionViewSet(ScopedModelViewSet):
    @extend_schema(parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True, description="每次逻辑操作的唯一键；重试必须复用。")])
    def create(self, request, *args, **kwargs):
        # Field parsing belongs here; the inventory module owns submission.
        admission = self.get_serializer(data=request.data)
        admission.is_valid(raise_exception=True)
        return record_stock_transaction(request, admission.validated_data)

    queryset = SpareStockTransaction.objects.select_related(
        "part", "part__category", "part__manufacturer", "operator", "source_data_center", "source_server_room",
        "target_data_center", "target_server_room",
    ).order_by("-created_at", "-id")
    serializer_class = SpareStockTransactionSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "spares"
    http_method_names = ["get", "post", "head", "options"]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["part", "operation_type", "source_data_center", "target_data_center", "operator"]
    search_fields = ["part__name", "part__model", "reference", "notes", "operator__username"]
    ordering_fields = ["created_at", "quantity_delta", "before_quantity", "after_quantity", "operation_type"]

    def get_queryset(self):
        queryset = super().get_queryset()
        start = self.request.query_params.get("start", "").strip()
        end = self.request.query_params.get("end", "").strip()
        return _filter_system_date_range(queryset, "created_at", start, end)

    def list(self, request, *args, **kwargs):
        errors = _date_filter_errors(request, ("start", "end"))
        if errors:
            return Response(errors, status=400)
        return super().list(request, *args, **kwargs)


class SoftwareLicenseViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = SoftwareLicense.objects.select_related("manufacturer")
    serializer_class = SoftwareLicenseSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["manufacturer"]
    search_fields = ["name", "manufacturer__name", "license_type", "notes"]
    ordering_fields = ["name", "manufacturer__name", "expiry_date", "authorized_count", "used_count", "created_at"]
    ordering = ["expiry_date", "name", "id"]
    permission_classes = [BusinessRolePermission]
    permission_resource = "licenses"
    audit_resource = "software_license"


    def get_queryset(self):
        queryset = super().get_queryset()
        status = self.request.query_params.get("status", "").strip()
        return filter_licenses_by_status(queryset, status)


class SupplierViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = Supplier.objects.annotate(
        contracts_count=Count("service_contracts", distinct=True),
    )
    serializer_class = SupplierSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["supplier_type", "is_active"]
    search_fields = ["name", "code", "contact_name", "contact_phone", "contact_email", "notes"]
    ordering_fields = ["name", "code", "supplier_type", "is_active", "contracts_count", "created_at", "updated_at"]
    ordering = ["name", "id"]
    permission_classes = [BusinessRolePermission]
    permission_resource = "assets"
    audit_resource = "supplier"


class ServiceContractViewSet(SharedReferenceWriteMixin, AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = ServiceContract.objects.select_related("supplier").annotate(
        assets_count=Count("contract_assets", distinct=True),
        attachments_count=Count("attachments", distinct=True),
    )
    serializer_class = ServiceContractSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["status", "supplier"]
    search_fields = ["contract_no", "name", "provider_name", "supplier__name", "sla_level", "notes"]
    ordering_fields = [
        "contract_no",
        "name",
        "start_date",
        "expiry_date",
        "amount",
        "status",
        "assets_count",
        "created_at",
        "updated_at",
    ]
    ordering = ["expiry_date", "contract_no", "id"]
    permission_classes = [BusinessRolePermission]
    permission_resource = "assets"
    audit_resource = "service_contract"

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ServiceContractDetailSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        queryset = super().get_queryset()
        if not scope_for(self.request.user).global_read:
            visible_assets = scoped(Asset.objects.all(), user=self.request.user)
            queryset = queryset.filter(contract_assets__asset__in=visible_assets).distinct()
        warranty = self.request.query_params.get("warranty", "").strip().lower()
        today = system_localdate()
        if warranty == "expired":
            return queryset.exclude(status="terminated").filter(expiry_date__lt=today)
        if warranty == "within_30_days":
            return queryset.exclude(status="terminated").filter(
                expiry_date__gte=today,
                expiry_date__lte=today + timedelta(days=30),
            )
        if warranty == "within_90_days":
            return queryset.exclude(status="terminated").filter(
                expiry_date__gte=today,
                expiry_date__lte=today + timedelta(days=90),
            )
        if warranty == "active":
            return queryset.filter(status="active").filter(
                Q(expiry_date__isnull=True) | Q(expiry_date__gte=today)
            )
        return queryset

    def _require_contract_write(self, request):
        if not can(request.user, "assets.manage"):
            raise PermissionDenied("管理维保合同需要 assets.manage 权限")
        if not scope_for(request.user).global_write:
            raise PermissionDenied({"code": "data_scope_global_required", "detail": "维保合同修改需要全局写入授权"})

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        today = system_localdate()
        user_scope = scope_for(request.user)
        qs = ServiceContract.objects.all()
        visible_assets = None
        if not user_scope.global_read:
            visible_assets = scoped(Asset.objects.all(), user=request.user)
            qs = qs.filter(contract_assets__asset__in=visible_assets).distinct()
        non_terminated = qs.exclude(status="terminated")
        total = qs.count()
        active = qs.filter(status="active").filter(
            Q(expiry_date__isnull=True) | Q(expiry_date__gte=today)
        ).count()
        expired = non_terminated.filter(expiry_date__lt=today).count()
        within_30 = non_terminated.filter(
            expiry_date__gte=today,
            expiry_date__lte=today + timedelta(days=30),
        ).count()
        within_90 = non_terminated.filter(
            expiry_date__gte=today,
            expiry_date__lte=today + timedelta(days=90),
        ).count()
        total_amount = non_terminated.aggregate(total=Sum("amount"))["total"] or Decimal("0")
        covered_qs = ServiceContractAsset.objects.filter(
            contract__status="active",
            asset__archived_at__isnull=True,
        ).filter(
            Q(contract__expiry_date__isnull=True) | Q(contract__expiry_date__gte=today)
        )
        if visible_assets is not None:
            covered_qs = covered_qs.filter(asset__in=visible_assets)
        covered_assets = covered_qs.values("asset_id").distinct().count()
        return Response(
            {
                "total": total,
                "active": active,
                "expired": expired,
                "within_30_days": within_30,
                "within_90_days": within_90,
                "total_amount": str(total_amount),
                "covered_assets": covered_assets,
            }
        )

    @action(detail=True, methods=["post"], url_path="bind-assets")
    def bind_assets(self, request, pk=None):
        self._require_contract_write(request)
        contract = self.get_object()
        serializer = ServiceContractBindAssetsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = bind_contract_assets(
            request,
            contract,
            serializer.validated_data["asset_ids"],
            sync_maintenance=serializer.validated_data.get("sync_maintenance", True),
        )
        return Response(result)

    @action(detail=True, methods=["delete"], url_path=r"assets/(?P<asset_id>[0-9]+)")
    def unbind_asset(self, request, pk=None, asset_id=None):
        self._require_contract_write(request)
        contract = self.get_object()
        unbind_contract_asset(request, contract, int(asset_id))
        return Response(status=204)

    @action(detail=True, methods=["post"], url_path="renew")
    def renew(self, request, pk=None):
        self._require_contract_write(request)
        contract = self.get_object()
        if request.headers.get("If-Match"):
            check_resource_revision(contract, request)
        serializer = ServiceContractRenewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = renew_service_contract(request, contract, serializer.validated_data)
        return Response(result)

    @action(
        detail=True,
        methods=["get", "post"],
        url_path="attachments",
        parser_classes=[MultiPartParser, FormParser],
    )
    def attachments(self, request, pk=None):
        contract = self.get_object()
        if request.method == "GET":
            return Response(ServiceContractAttachmentSerializer(contract.attachments.all(), many=True).data)
        self._require_contract_write(request)
        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            raise DRFValidationError({"file": "请选择要上传的合同文件"})
        metadata = validate_attachment_file(uploaded_file)
        note = str(request.data.get("note", "") or "").strip()[:255]
        digest = hashlib.sha256()
        for chunk in uploaded_file.chunks():
            digest.update(chunk)
        uploaded_file.seek(0)
        uploader_name = request.user.get_full_name().strip() or request.user.username
        instance = ServiceContractAttachment(
            contract=contract,
            original_filename=metadata["original_filename"],
            content_type=metadata["content_type"],
            size_bytes=metadata["size"],
            sha256=digest.hexdigest(),
            note=note,
            uploaded_by=request.user,
            uploaded_by_name=uploader_name,
        )
        storage = None
        stored_name = ""
        try:
            with transaction.atomic():
                instance.file.save(uploaded_file.name, uploaded_file, save=False)
                storage = instance.file.storage
                stored_name = instance.file.name
                instance.save(force_insert=True)
                write_audit_log(
                    request,
                    action="upload",
                    resource_type="service_contract_attachment",
                    resource_id=instance.pk,
                    after=ServiceContractAttachmentSerializer(instance).data,
                    extra={"service_contract_id": contract.pk, "contract_no": contract.contract_no},
                )
        except Exception:
            cleanup_attachment_file(storage, stored_name)
            raise
        return Response(ServiceContractAttachmentSerializer(instance).data, status=201)

    @action(detail=True, methods=["get"], url_path=r"attachments/(?P<attachment_id>[0-9]+)/download")
    def download_attachment(self, request, pk=None, attachment_id=None):
        contract = self.get_object()
        attachment = get_object_or_404(ServiceContractAttachment, pk=attachment_id, contract=contract)
        if not attachment.file or not attachment.file.storage.exists(attachment.file.name):
            raise DRFValidationError("合同附件文件不存在")
        attachment.file.open("rb")
        return FileResponse(
            attachment.file,
            as_attachment=True,
            filename=attachment.original_filename,
            content_type=attachment.content_type or "application/octet-stream",
        )

    @action(detail=True, methods=["delete"], url_path=r"attachments/(?P<attachment_id>[0-9]+)")
    def delete_attachment(self, request, pk=None, attachment_id=None):
        self._require_contract_write(request)
        contract = self.get_object()
        attachment = get_object_or_404(ServiceContractAttachment, pk=attachment_id, contract=contract)
        before = ServiceContractAttachmentSerializer(attachment).data
        with transaction.atomic():
            attachment.delete()
            write_audit_log(
                request,
                action="delete",
                resource_type="service_contract_attachment",
                resource_id=attachment_id,
                before=before,
                extra={"service_contract_id": contract.pk, "contract_no": contract.contract_no},
            )
        return Response(status=204)


class GroupViewSet(viewsets.ViewSet):
    permission_classes = [IsSystemAdministrator]

    @extend_schema(responses=RoleListResponseSerializer, operation_id="roles_list")
    def list(self, request):
        return Response({"results": list_role_definitions(request.user)})


class UserViewSet(ScopedModelViewSet):
    queryset = User.objects.select_related("directory_identity", "security_profile").order_by("username")
    serializer_class = UserSerializer
    permission_classes = [IsSystemAdministrator]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["username", "first_name", "last_name", "email"]
    ordering_fields = ["username", "date_joined", "last_login"]

    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @extend_schema(parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER,
        required=True, description="账号返回的 revision；缺少 428，过期 409。")])
    def update(self, request, *args, **kwargs):
        target = self.get_object()
        return Response(edit_account(request, target.pk, partial=kwargs.pop("partial", False)))

    @extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get", "put"], url_path="data-scope")
    def data_scope(self, request, pk=None):
        target = self.get_object()
        if request.method == "GET":
            from .models import UserDataScope
            return Response(account_scope_snapshot(target, UserDataScope.objects.filter(user=target).first()))
        from .serializers import DataScopeSerializer
        serializer = DataScopeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(replace_account_scope(request, target.pk, serializer.validated_data))

    def perform_create(self, serializer):
        serializer.context["identity_write_audit"] = True
        serializer.save()


    def perform_update(self, serializer):
        serializer.context["identity_write_audit"] = True
        serializer.save()

    @extend_schema(request=UserBatchStatusSerializer, responses=UserBatchStatusResponseSerializer)
    @action(detail=False, methods=["post"], url_path="batch-status")
    def batch_status(self, request):
        serializer = UserBatchStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(UserBatchStatusResponseSerializer(batch_account_status(request, serializer.validated_data)).data)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        _security_change_requires_session(request)
        reset_account_password(request, self.get_object().pk)
        return Response({"ok": True})

    def perform_destroy(self, instance):
        delete_account(self.request, instance.pk)


class FaultEventViewSet(AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = FaultEvent.objects.select_related("asset").prefetch_related("repairs")
    serializer_class = FaultEventSerializer
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["asset", "is_closed"]
    search_fields = [
        "asset__asset_no",
        "asset__name",
        "asset__asset_model__name",
        "asset__asset_model__model_number",
        "asset__model_text",
        "reason",
        "description",
    ]
    ordering_fields = ["occurred_at", "created_at"]
    ordering = ["-occurred_at"]
    permission_classes = [BusinessRolePermission]
    permission_resource = "faults"
    audit_resource = "fault_event"

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method not in {"GET", "HEAD", "OPTIONS"}:
            queryset = queryset.filter(asset__archived_at__isnull=True)
        start = self.request.query_params.get("start")
        end = self.request.query_params.get("end")
        return _filter_system_date_range(queryset, "occurred_at", start, end)

    def list(self, request, *args, **kwargs):
        errors = _date_filter_errors(request, ("start", "end"))
        if errors:
            return Response(errors, status=400)
        return super().list(request, *args, **kwargs)

    @extend_schema(
        responses=OpenApiTypes.OBJECT,
        description="按当前筛选范围汇总故障维修统计、累计费用、平均修复时长与高频故障型号。",
    )
    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        errors = _date_filter_errors(request, ("start", "end"))
        if errors:
            return Response(errors, status=400)
        queryset = self.filter_queryset(self.get_queryset())
        total_faults = queryset.count()
        if total_faults == 0:
            return Response({
                "total_faults": 0,
                "open_faults": 0,
                "closed_faults": 0,
                "total_rounds": 0,
                "priced_rounds": 0,
                "total_cost": "0.00",
                "avg_cost": None,
                "avg_mttr_hours": None,
                "total_part_usages": 0,
                "top_models": [],
                "monthly_trend": [],
            })

        open_faults = queryset.filter(is_closed=False).count()
        closed_faults = total_faults - open_faults
        repairs_qs = RepairRecord.objects.filter(fault__in=queryset)
        total_rounds = repairs_qs.count()
        cost_agg = repairs_qs.filter(cost__isnull=False).aggregate(total=Sum("cost"), count=Count("id"))
        total_cost = cost_agg["total"] or Decimal("0.00")
        priced_rounds = cost_agg["count"] or 0
        avg_cost = f"{(total_cost / priced_rounds):.2f}" if priced_rounds else None

        mttr_hours_sum = 0.0
        mttr_count = 0
        for started_at, finished_at in repairs_qs.filter(
            started_at__isnull=False,
            finished_at__isnull=False,
        ).values_list("started_at", "finished_at"):
            delta = (finished_at - started_at).total_seconds()
            if delta >= 0:
                mttr_hours_sum += delta / 3600.0
                mttr_count += 1
        avg_mttr_hours = round(mttr_hours_sum / mttr_count, 1) if mttr_count else None

        total_part_usages = RepairPartUsage.objects.filter(fault__in=queryset).aggregate(
            total=Coalesce(Sum("quantity"), 0),
        )["total"]

        model_stats = {}
        monthly_stats = {}
        fault_rows = queryset.annotate(
            fault_cost=Coalesce(Sum("repairs__cost"), Decimal("0.00")),
        ).values(
            "is_closed",
            "occurred_at",
            "fault_cost",
            "asset__asset_model__name",
            "asset__asset_model__model_number",
            "asset__model_text",
            "asset__asset_model__device_type__name",
            "asset__standalone_device_type__name",
        )
        for row in fault_rows:
            model_name = (row["asset__asset_model__name"] or "").strip()
            model_number = (row["asset__asset_model__model_number"] or "").strip()
            model_text = (row["asset__model_text"] or "").strip()
            device_type_name = (
                row["asset__asset_model__device_type__name"]
                or row["asset__standalone_device_type__name"]
                or ""
            ).strip()
            label = model_name or model_text or device_type_name or "—"
            search_term = model_name or model_number or model_text
            cost_val = row["fault_cost"] or Decimal("0.00")

            m_entry = model_stats.setdefault(label, {
                "label": label,
                "search_term": search_term,
                "fault_count": 0,
                "open_count": 0,
                "total_cost": Decimal("0.00"),
            })
            m_entry["fault_count"] += 1
            if not row["is_closed"]:
                m_entry["open_count"] += 1
            m_entry["total_cost"] += cost_val

            occurred_at = row["occurred_at"]
            if occurred_at is not None:
                local_dt = timezone.localtime(occurred_at) if timezone.is_aware(occurred_at) else occurred_at
                month_key = local_dt.strftime("%Y-%m")
                mo_entry = monthly_stats.setdefault(month_key, {
                    "month": month_key,
                    "fault_count": 0,
                    "total_cost": Decimal("0.00"),
                })
                mo_entry["fault_count"] += 1
                mo_entry["total_cost"] += cost_val

        top_models = [
            {
                "label": item["label"],
                "search_term": item["search_term"],
                "fault_count": item["fault_count"],
                "open_count": item["open_count"],
                "total_cost": f"{item['total_cost']:.2f}",
            }
            for item in sorted(
                model_stats.values(),
                key=lambda item: (-item["fault_count"], -item["total_cost"], item["label"]),
            )[:6]
        ]
        monthly_trend = [
            {
                "month": item["month"],
                "fault_count": item["fault_count"],
                "total_cost": f"{item['total_cost']:.2f}",
            }
            for item in sorted(monthly_stats.values(), key=lambda item: item["month"])[-6:]
        ]

        return Response({
            "total_faults": total_faults,
            "open_faults": open_faults,
            "closed_faults": closed_faults,
            "total_rounds": total_rounds,
            "priced_rounds": priced_rounds,
            "total_cost": f"{total_cost:.2f}",
            "avg_cost": avg_cost,
            "avg_mttr_hours": avg_mttr_hours,
            "total_part_usages": total_part_usages,
            "top_models": top_models,
            "monthly_trend": monthly_trend,
        })

    @extend_schema(
        request=RepairPartUsageCreateSerializer,
        parameters=[OpenApiParameter("Idempotency-Key", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=False, description="POST 必填，GET 不需要；重试复用同一键。")],
        responses=RepairPartUsageSerializer,
        description="读取或记录一条故障维修用件；用件记录只允许创建和读取。",
    )
    @action(detail=True, methods=["get", "post"], url_path="part-usages")
    def part_usages(self, request, pk=None):
        fault = self.get_object()
        if request.method == "GET":
            queryset = fault.part_usages.select_related(
                "spare_part",
                "spare_stock__data_center",
                "spare_stock__server_room",
                "operator",
            ).order_by("-created_at", "-id")
            repair_filter = request.query_params.get("repair", "")
            if repair_filter == "legacy":
                queryset = queryset.filter(repair__isnull=True)
            elif repair_filter:
                if not repair_filter.isascii() or not repair_filter.isdigit() or len(repair_filter) > 19 or not 0 < int(repair_filter) <= 9223372036854775807:
                    raise DRFValidationError({"repair": "轮次必须为正整数或 legacy"})
                queryset = queryset.filter(repair_id=int(repair_filter))
            queryset = scoped(queryset, user=request.user)
            page = self.paginate_queryset(queryset)
            if page is not None:
                return self.get_paginated_response(RepairPartUsageSerializer(page, many=True).data)
            return Response(RepairPartUsageSerializer(queryset, many=True).data)

        admission = RepairPartUsageCreateSerializer(data=request.data)
        admission.is_valid(raise_exception=True)
        return record_repair_part_usage(request, fault=fault, validated_data=admission.validated_data)

    def perform_create(self, serializer):
        serializer.instance = create_fault(request=self.request, asset_id=serializer.validated_data["asset"].pk)

    def perform_update(self, serializer):
        serializer.instance = update_fault(request=self.request, fault_id=serializer.instance.pk)

    def perform_destroy(self, instance):
        delete_fault(request=self.request, fault_id=instance.pk)


class RepairRecordViewSet(AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = RepairRecord.objects.select_related("fault", "fault__asset").prefetch_related("fault__repairs")
    serializer_class = RepairRecordSerializer
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["fault", "round_number"]
    ordering_fields = ["created_at", "started_at", "finished_at", "round_number"]
    ordering = ["-round_number", "-created_at"]
    permission_classes = [BusinessRolePermission]
    permission_resource = "faults"
    audit_resource = "repair_record"

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.method not in {"GET", "HEAD", "OPTIONS"}:
            queryset = queryset.filter(fault__asset__archived_at__isnull=True)
        return queryset

    def perform_create(self, serializer):
        serializer.instance = create_repair(request=self.request, fault_id=serializer.validated_data["fault"].pk)

    def perform_update(self, serializer):
        serializer.instance = update_repair(request=self.request, repair_id=serializer.instance.pk)

    def perform_destroy(self, instance):
        delete_repair(request=self.request, repair_id=instance.pk)

    @extend_schema(
        responses=RepairRecordSerializer,
        description="从最近已完成轮次新增空白下一轮，原轮次、费用、用件及附件保持不变；轮次变化返回 409。",
    )
    @action(detail=True, methods=["post"], url_path="reopen")
    @transaction.atomic
    def reopen(self, request, pk=None):
        repair = reopen_repair(repair_id=self.get_object().pk, request=request)
        return Response(RepairRecordSerializer(repair).data)


def _inventory_items_queryset(task, request, *, filtered=True):
    get_object_or_404(scoped(InventoryTask.objects.all(), user=request.user), pk=task.pk)
    queryset = InventoryItem.objects.filter(task=task).select_related(
        "task",
        "asset",
        "asset__asset_data_center",
        "asset__rack_allocation__rack__room__data_center",
        "asset__asset_model__device_type",
        "asset__standalone_device_type",
        "checked_by",
        "resolved_by",
        "actual_rack__room__data_center",
    ).order_by("asset__asset_no", "id")
    if not filtered:
        return queryset
    queryset = filter_inventory_locations(queryset, request.query_params)
    identity = InventoryIdentityQuerySerializer(data=request.query_params)
    identity.is_valid(raise_exception=True)
    if "asset_id" in identity.validated_data:
        queryset = queryset.filter(asset_id=identity.validated_data["asset_id"])
    if "asset_no" in identity.validated_data:
        number = identity.validated_data["asset_no"]
        queryset = queryset.filter(Q(system_snapshot__asset_no=number) | Q(asset__asset_no=number))
    search = request.query_params.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(system_snapshot__asset_no__icontains=search)
            | Q(system_snapshot__name__icontains=search)
            | Q(system_snapshot__serial_number__icontains=search)
            | Q(system_snapshot__business_ip__icontains=search)
            | Q(system_snapshot__management_ip__icontains=search)
            | Q(system_snapshot__oob_ip__icontains=search)
            | Q(asset__asset_no__icontains=search)
            | Q(asset__name__icontains=search)
            | Q(asset__serial_number__icontains=search)
            | Q(asset__network_addresses__address__icontains=search)
        ).distinct()
    status = request.query_params.get("status", "").strip()
    if status:
        queryset = queryset.filter(status=status)
    resolution_status = request.query_params.get("resolution_status", "").strip()
    if resolution_status:
        queryset = queryset.filter(resolution_status=resolution_status)
    return queryset


class InventoryTaskViewSet(AuditedModelViewSetMixin, ScopedModelViewSet):
    queryset = InventoryTask.objects.select_related(
        "data_center", "server_room", "inspector"
    )
    serializer_class = InventoryTaskSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "inventory"
    audit_resource = "inventory_task"
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["status", "data_center", "server_room", "inspector"]
    search_fields = ["name", "data_center__name", "server_room__name", "inspector__username"]
    ordering_fields = ["created_at", "start_at", "end_at", "name"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action in {"list", "retrieve"}:
            def item_count(**filters):
                return Count("items", filter=Q(**filters))

            exceptions = ~Q(items__status__in=("pending", "normal"))
            queryset = queryset.annotate(
                summary_total=Count("items"),
                summary_pending=item_count(items__status="pending"),
                summary_normal=item_count(items__status="normal"),
                summary_location_mismatch=item_count(items__status="location_mismatch"),
                summary_not_found=item_count(items__status="not_found"),
                summary_info_mismatch=item_count(items__status="info_mismatch"),
                summary_other=item_count(items__status="other"),
                summary_resolution_pending=Count("items", filter=exceptions & Q(items__resolution_status="pending")),
                summary_resolution_resolved=Count("items", filter=exceptions & Q(items__resolution_status="resolved")),
                has_inventory_resolution=Exists(InventoryItem.objects.filter(task_id=OuterRef("pk")).filter(
                    Q(resolution_status="resolved") | Q(resolved_by__isnull=False) | Q(resolved_at__isnull=False)
                    | (Q(resolution_action__isnull=False) & ~Q(resolution_action=""))
                    | ~Q(resolution_note__regex=r"^\s*$")
                )),
            )
        return queryset

    def get_permissions(self):
        if self.action == "scope_preview":
            return [CanManageInventory()]
        if self.action == "export":
            return [CanExportInventory()]
        if self.action in {"complete", "reopen"}:
            return [CanManageInventory()]
        return super().get_permissions()

    def perform_create(self, serializer):
        serializer.save()

    def perform_destroy(self, instance):
        delete_inventory_task(task_id=instance.pk, actor=self.request.user, request=self.request)

    def perform_update(self, serializer):
        serializer.instance = update_inventory_task(task_id=serializer.instance.pk, actor=self.request.user,
            request=self.request, partial=serializer.partial)

    @extend_schema(
        parameters=[InventoryScopePreviewQuerySerializer],
        responses=InventoryScopePreviewSerializer,
        description="预览创建盘点任务时将生成的资产范围，不创建任务或盘点明细。",
    )
    @action(detail=False, methods=["get"], url_path="scope-preview")
    def scope_preview(self, request):
        query_params = {
            "scope": request.query_params.get("scope"),
            "data_center": request.query_params.get("data_center"),
            "server_room": request.query_params.get("server_room") or None,
        }
        serializer = InventoryScopePreviewQuerySerializer(data=query_params)
        serializer.is_valid(raise_exception=True)
        scope = serializer.validated_data["scope"]
        data_center = serializer.validated_data.get("data_center")
        server_room = serializer.validated_data.get("server_room")
        from .data_scope import require_center
        if scope == "all_assets" and not scope_for(request.user).global_write:
            raise PermissionDenied({"code": "data_scope_global_required", "detail": "全部资产盘点需要全局写入授权"})
        if data_center is not None:
            require_center(data_center.pk, user=request.user)
        assets = get_inventory_scope_assets(data_center, server_room, scope=scope)
        require_queryset(assets, user=request.user)
        counts = assets.aggregate(
            total=Count("pk"),
            racked=Count("pk", filter=Q(rack_allocation__isnull=False)),
            retired=Count("pk", filter=Q(status="retired")),
            unassigned=Count("pk", filter=Q(rack_allocation__isnull=True, asset_data_center__isnull=True)),
            inactive_location=Count("pk", filter=(
                Q(rack_allocation__rack__is_active=False)
                | Q(rack_allocation__rack__room__is_active=False)
                | Q(rack_allocation__rack__room__data_center__is_active=False)
                | Q(rack_allocation__isnull=True, asset_data_center__is_active=False)
            )),
        )
        total, racked = counts["total"], counts["racked"]
        unracked = total - racked
        retired, unassigned, inactive_location = counts["retired"], counts["unassigned"], counts["inactive_location"]
        warnings = []
        if unracked:
            warnings.append(f"当前范围包含 {unracked} 台未上架资产")
        if unassigned:
            warnings.append(f"当前范围包含 {unassigned} 台未分配数据中心的资产")
        if inactive_location:
            warnings.append(f"当前范围包含 {inactive_location} 台位于停用位置的资产")
        if retired:
            warnings.append(f"当前范围包含 {retired} 台已报废资产")

        payload = {
            "scope": scope,
            "data_center": (
                {"id": data_center.id, "name": data_center.name}
                if data_center is not None
                else None
            ),
            "server_room": (
                {"id": server_room.id, "name": server_room.name}
                if server_room is not None
                else None
            ),
            "scope_label": (
                "全部资产"
                if scope == "all_assets"
                else f"{data_center.name} / {server_room.name}"
                if server_room is not None
                else f"{data_center.name} / 整个数据中心"
            ),
            "total": total,
            "max_assets": operation_limits.MAX_INVENTORY_TASK_ASSETS,
            "racked": racked,
            "unracked": unracked,
            "retired": retired,
            "unassigned": unassigned,
            "inactive_location": inactive_location,
            "includes_unracked": scope != "server_room",
            "warnings": warnings,
        }
        return Response(InventoryScopePreviewSerializer(payload).data)

    @extend_schema(parameters=[InventoryLocationQuerySerializer, InventoryIdentityQuerySerializer], responses=InventoryItemPageSerializer)
    @action(detail=True, methods=["get"], url_path="items")
    def items(self, request, pk=None):
        # ``get_object`` applies the list search backends to query parameters.
        # The item search belongs to the nested item queryset, so resolving the
        # task from the base queryset prevents ``?search=SN...`` from filtering
        # the task itself to a false 404.
        from rest_framework.generics import get_object_or_404 as drf_get_object_or_404
        task = drf_get_object_or_404(InventoryTask, pk=pk)
        queryset = _inventory_items_queryset(task, request)
        page = self.paginate_queryset(queryset)
        serializer = InventoryItemSerializer(page or queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    @extend_schema(responses=OpenApiTypes.OBJECT, description="按任务创建时的位置快照汇总全部盘点项，不受明细筛选影响。")
    @action(detail=True, methods=["get"], url_path="location-summary")
    def location_summary(self, request, pk=None):
        from rest_framework.generics import get_object_or_404 as drf_get_object_or_404
        task = drf_get_object_or_404(InventoryTask, pk=pk)
        return Response(inventory_location_summary(_inventory_items_queryset(task, request, filtered=False)))

    @action(detail=True, methods=["post"], url_path="complete")
    @transaction.atomic
    def complete(self, request, pk=None):
        task = change_inventory_task_status(task_id=self.get_object().pk, action="complete", actor=request.user, request=request)
        return Response(InventoryTaskSerializer(task).data)

    @action(detail=True, methods=["post"], url_path="reopen")
    @transaction.atomic
    def reopen(self, request, pk=None):
        task = change_inventory_task_status(task_id=self.get_object().pk, action="reopen", actor=request.user, request=request)
        return Response(InventoryTaskSerializer(task).data)

    @extend_schema(
        parameters=[
            InventoryLocationQuerySerializer,
            InventoryIdentityQuerySerializer,
            OpenApiParameter(name="search", type=OpenApiTypes.STR, required=False),
            OpenApiParameter(name="status", type=OpenApiTypes.STR, required=False, enum=INVENTORY_ITEM_STATUS_VALUES),
            OpenApiParameter(name="resolution_status", type=OpenApiTypes.STR, required=False, enum=INVENTORY_RESOLUTION_STATUS_VALUES),
        ],
        responses=OpenApiTypes.BINARY,
        description="导出当前盘点任务在当前明细筛选条件下的完整结果集，不受分页参数影响。",
    )
    @action(detail=True, methods=["get"], url_path="export")
    def export(self, request, pk=None):
        from rest_framework.generics import get_object_or_404 as drf_get_object_or_404
        task = drf_get_object_or_404(
            InventoryTask.objects.select_related("data_center", "server_room", "inspector"),
            pk=pk,
        )
        items = _inventory_items_queryset(task, request)
        limit_response = _export_limit_response(items, "盘点结果导出")
        if limit_response:
            return limit_response
        book = Workbook()
        sheet = book.active
        sheet.title = "盘点结果"
        headers = [
            "盘点名称", "数据中心", "机房", "任务盘点人", "资产编号", "资产名称", "序列号", "设备类型", "业务 IP", "管理 IP", "带外 IP",
            "系统机柜", "系统 U 位", "盘点结果", "实际数据中心", "实际机房", "实际机柜", "实际 U 位",
            "盘点时间", "实际盘点人", "备注", "处理状态", "处理方式", "处理人", "处理时间", "处理备注", "实际位置类型",
        ]
        _append_excel_row(sheet, headers)
        for item in items:
            snapshot = item.system_snapshot or {}
            actual = item.actual_location_snapshot or {}
            system_u = ""
            if snapshot.get("start_u") is not None:
                system_u = f"U{snapshot.get('start_u')}–U{snapshot.get('end_u')}"
            actual_u = ""
            if item.actual_start_u is not None:
                actual_u = f"U{item.actual_start_u}–U{item.actual_end_u}"
            task_data_center = snapshot.get("data_center", "") if task.scope == "all_assets" else (task.data_center.name if task.data_center_id else "")
            task_server_room = snapshot.get("server_room", "") if task.scope == "all_assets" else (task.server_room.name if task.server_room_id else "整个数据中心")
            _append_excel_row(sheet, [
                task.name, task_data_center, task_server_room,
                task.inspector.get_full_name() or task.inspector.username, snapshot.get("asset_no", item.asset.asset_no), snapshot.get("name", item.asset.name),
                snapshot.get("serial_number", item.asset.serial_number) or "", snapshot.get("device_type_name", ""),
                snapshot.get("business_ip", ""), snapshot.get("management_ip", ""), snapshot.get("oob_ip", ""),
                snapshot.get("rack_code", ""), system_u,
                INVENTORY_ITEM_STATUS_LABELS.get(item.status, item.status),
                actual.get("data_center") or "",
                actual.get("server_room") or "",
                actual.get("rack_code") or "", actual_u,
                system_localtime(item.checked_at).replace(tzinfo=None) if item.checked_at else "",
                item.checked_by.get_full_name() or item.checked_by.username if item.checked_by_id else "",
                item.notes,
                INVENTORY_RESOLUTION_STATUS_LABELS.get(item.resolution_status, item.resolution_status),
                INVENTORY_RESOLUTION_ACTION_LABELS.get(item.resolution_action, "") if item.resolution_action else "",
                item.resolved_by.get_full_name() or item.resolved_by.username if item.resolved_by_id else "",
                system_localtime(item.resolved_at).replace(tzinfo=None) if item.resolved_at else "",
                item.resolution_note,
                dict(InventoryItem._meta.get_field("actual_placement").choices).get(item.actual_placement, "未明确位置"),
            ])
        _style_export_sheet(sheet, max_width=32)
        return _xlsx_response(book, f"盘点结果_{_export_timestamp()}.xlsx")


class InventoryItemViewSet(ResourceRevisionViewSetMixin, ScopedModelViewSet):
    queryset = InventoryItem.objects.select_related(
        "task",
        "asset",
        "asset__asset_data_center",
        "asset__rack_allocation__rack__room__data_center",
        "asset__asset_model__device_type",
        "asset__standalone_device_type",
        "checked_by",
        "resolved_by",
        "actual_rack__room__data_center",
    )
    serializer_class = InventoryItemSerializer
    permission_classes = [BusinessRolePermission]
    permission_resource = "inventory"
    http_method_names = ["get", "post", "patch", "head", "options"]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ["task", "status", "resolution_status"]

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed("POST")

    def perform_update(self, serializer):
        serializer.instance = record_inventory_observation(item_id=serializer.instance.pk,
            validated_data=serializer.validated_data, actor=self.request.user, request=self.request)

    @extend_schema(
        request=InventoryResolutionSerializer,
        responses=InventoryItemSerializer,
        parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER, required=True,
            description="本次核对读取的盘点项 revision；更新资产台账还须提交 asset_revision。缺少 428，过期 409。")],
        description="处理盘点异常；盘点结果本身在任务完成后仍保持锁定。",
    )
    @action(detail=True, methods=["post"], url_path="resolve")
    def resolve(self, request, pk=None):
        request_serializer = InventoryResolutionSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        action_name = request_serializer.validated_data["action"]
        note = request_serializer.validated_data.get("note", "")
        if action_name == "update_asset" and not can(request.user, "assets.manage"):
            raise PermissionDenied("更新资产台账需要 assets.manage 权限")
        item = self.get_object()
        resolved_item = resolve_inventory_item(
            item_id=item.pk,
            action=action_name,
            note=note,
            actor=request.user,
            request=request,
            asset_revision=request_serializer.validated_data.get("asset_revision"),
        )
        return Response(InventoryItemSerializer(resolved_item).data)

    @extend_schema(
        request=InventoryBulkResolutionSerializer,
        responses=InventoryBulkResolutionResponseSerializer,
        description="批量处理当前盘点任务中的盘点异常；不支持批量更新资产台账。",
    )
    @action(detail=False, methods=["post"], url_path="bulk-resolve")
    def bulk_resolve(self, request):
        request_serializer = InventoryBulkResolutionSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        result = submit_inventory_batch(item_ids=data["item_ids"], action=data["action"], note=data.get("note", ""), revisions=data["revisions"], actor=request.user, request=request)
        return Response(InventoryBulkResolutionResponseSerializer(result).data)

    @extend_schema(
        request=InventoryBulkNormalSerializer,
        responses=InventoryBulkNormalResponseSerializer,
        description="批量确认当前进行中盘点任务中的未盘点项为正常；位置由任务创建时的系统快照确定。",
    )
    @action(detail=False, methods=["post"], url_path="bulk-confirm-normal")
    def bulk_confirm_normal(self, request):
        request_serializer = InventoryBulkNormalSerializer(data=request.data)
        request_serializer.is_valid(raise_exception=True)
        data = request_serializer.validated_data
        result = submit_inventory_batch(item_ids=data["item_ids"], action="normal", note=data.get("note", ""), actor=request.user, request=request)
        return Response(InventoryBulkNormalResponseSerializer(result).data)


@extend_schema(
    parameters=[
        OpenApiParameter(name="archived", type=OpenApiTypes.BOOL, required=False, description="查询归档资产的盘点历史，默认 false。"),
        OpenApiParameter(name="page", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="page_size", type=OpenApiTypes.INT, required=False, description="每页数量，最大 100。"),
    ],
    responses=InventoryItemPageSerializer,
)
@api_view(["GET"])
@permission_classes([CanViewInventory])
def asset_inventory_records(request, pk):
    admit(request)
    if not visible_assets(request, Asset.all_objects.all()).filter(pk=pk).exists():
        from rest_framework.exceptions import NotFound
        raise NotFound("资产不存在")
    records = InventoryItem.objects.filter(asset_id=pk).select_related(
        "asset",
        "asset__asset_model__device_type",
        "asset__standalone_device_type",
        "task",
        "task__data_center",
        "task__server_room",
        "checked_by",
        "resolved_by",
        "actual_rack__room__data_center",
    ).order_by("asset__asset_no", "id")
    paginator = StandardPagination()
    records = scoped(records, user=request.user)
    page = paginator.paginate_queryset(records, request)
    return paginator.get_paginated_response(InventoryItemSerializer(page, many=True).data)


@extend_schema(responses=InventoryInspectorSerializer(many=True))
@api_view(["GET"])
@permission_classes([CanManageInventory])
@scope_endpoint
def inventory_inspectors(request):
    users = User.objects.filter(is_active=True).only(
        "id", "username", "first_name", "last_name"
    ).order_by("username")
    search = request.query_params.get("search", "").strip()
    if search:
        users = users.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
        )
    if _compact_requested(request):
        paginator = StandardPagination()
        page = paginator.paginate_queryset(users, request)
        rows = [
            {"id": user.id, "username": user.username, "display_name": user.get_full_name() or user.username}
            for user in page
        ]
        return paginator.get_paginated_response(InventoryInspectorSerializer(rows, many=True).data)
    rows = [
        {"id": user.id, "username": user.username, "display_name": user.get_full_name() or user.username}
        for user in users
    ]
    return Response(InventoryInspectorSerializer(rows, many=True).data)


class AuditLogViewSet(ScopedReadOnlyModelViewSet):
    queryset = AuditLog.objects.select_related("actor").order_by("-created_at", "-id")
    serializer_class = AuditLogSerializer
    permission_classes = [CanViewAuditLog]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ["actor", "resource_type", "action", "resource_id"]
    search_fields = ["actor__username", "actor__first_name", "actor__last_name", "resource_type", "resource_id"]
    ordering_fields = ["created_at"]

    def get_queryset(self):
        queryset = super().get_queryset()
        start = self.request.query_params.get("start")
        end = self.request.query_params.get("end")
        return _filter_system_date_range(queryset, "created_at", start, end)

    def list(self, request, *args, **kwargs):
        errors = _date_filter_errors(request, ("start", "end"))
        if errors:
            return Response(errors, status=400)
        return super().list(request, *args, **kwargs)

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        """Export the current audit query without exposing sensitive payload keys."""
        errors = _date_filter_errors(request, ("start", "end"))
        if errors:
            return Response(errors, status=400)

        export_locale = _export_locale(request)
        queryset = self.filter_queryset(self.get_queryset()).order_by("-created_at", "-id")
        limit_response = _export_limit_response(queryset, AUDIT_EXPORT_LIMIT_LABELS[export_locale])
        if limit_response:
            return limit_response

        book = Workbook()
        sheet = book.active
        sheet.title = AUDIT_EXPORT_SHEET_TITLES[export_locale]
        _append_excel_row(sheet, AUDIT_EXPORT_HEADERS[export_locale])
        for log in queryset:
            payload = json_value(log.payload or {})
            if not isinstance(payload, dict):
                payload = {}

            def payload_text(key):
                value = payload.get(key)
                if value in (None, "", {}, []):
                    return ""
                if isinstance(value, (dict, list)):
                    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
                return str(value)

            actor = AUDIT_EXPORT_DELETED_ACTOR_LABELS[export_locale]
            if log.actor_id:
                actor = log.actor.get_full_name() or log.actor.username
            _append_excel_row(sheet, [
                system_localtime(log.created_at).replace(tzinfo=None),
                actor,
                log.resource_type,
                log.action,
                log.resource_id,
                payload_text("before"),
                payload_text("after"),
                payload_text("extra"),
            ])
        _style_export_sheet(sheet, max_width=48)
        return _xlsx_response(book, f"{AUDIT_EXPORT_FILENAMES[export_locale]}_{_export_timestamp()}.xlsx")


class NotificationDeliveryViewSet(ScopedReadOnlyModelViewSet):
    queryset = NotificationDelivery.objects.order_by("-attempted_at", "-id")
    serializer_class = NotificationDeliverySerializer
    permission_classes = [CanViewAuditLog]
    filter_backends = [DjangoFilterBackend, OrderingFilter]
    filterset_fields = ["status", "window_date"]
    ordering_fields = ["attempted_at", "sent_at", "created_at"]


LOGIN_USERNAME_MAX_LENGTH = User._meta.get_field(User.USERNAME_FIELD).max_length or 150
TWO_FACTOR_PENDING_USER_KEY = "infrix.pending_2fa_user_id"
TWO_FACTOR_PENDING_SOURCE_KEY = "infrix.pending_2fa_auth_source"
TWO_FACTOR_PENDING_FAILURES_KEY = "infrix.pending_2fa_failures"
TWO_FACTOR_PENDING_STAMP_KEY = "infrix.pending_2fa_stamp"


def _clear_pending_two_factor(request):
    for key in (
        TWO_FACTOR_PENDING_USER_KEY,
        TWO_FACTOR_PENDING_SOURCE_KEY,
        TWO_FACTOR_PENDING_FAILURES_KEY,
        TWO_FACTOR_PENDING_STAMP_KEY,
    ):
        request.session.pop(key, None)


def _login_ip(request):
    return trusted_client_ip(request)


def _login_account_key(username):
    return (username or "").strip().casefold()


def _auth_audit_extra(request, username, **extra):
    payload = {
        "username": username,
        "ip": _login_ip(request),
        "user_agent": (request.META.get("HTTP_USER_AGENT") or "")[:500],
    }
    payload.update(extra)
    return payload


def _throttle_state(scope, key, now):
    state, _ = AuthThrottleState.objects.select_for_update().get_or_create(
        scope=scope,
        key=key,
    )
    if state.locked_until and state.locked_until <= now:
        state.failure_count = 0
        state.first_failed_at = None
        state.locked_until = None
        state.save(update_fields=["failure_count", "first_failed_at", "locked_until", "updated_at"])
    return state


LDAP_DIAGNOSTIC_MAX_ATTEMPTS = 3
LDAP_DIAGNOSTIC_WINDOW_SECONDS = 60
LDAP_DIAGNOSTIC_LOCK_SECONDS = 60


def _ldap_diagnostic_throttle_key(request) -> str:
    return f"ldap-diagnostic:{request.user.pk}:{_login_ip(request)}"[:255]


def _consume_ldap_diagnostic_slot(request) -> tuple[bool, int]:
    now = timezone.now()
    window = timedelta(seconds=LDAP_DIAGNOSTIC_WINDOW_SECONDS)
    lock_duration = timedelta(seconds=LDAP_DIAGNOSTIC_LOCK_SECONDS)
    with transaction.atomic():
        state = _throttle_state("ip", _ldap_diagnostic_throttle_key(request), now)
        if state.first_failed_at and now - state.first_failed_at > window:
            state.failure_count = 0
            state.first_failed_at = None
            state.locked_until = None
        if state.locked_until and state.locked_until > now:
            return False, max(1, int((state.locked_until - now).total_seconds()))
        if state.failure_count >= LDAP_DIAGNOSTIC_MAX_ATTEMPTS:
            state.locked_until = now + lock_duration
            state.save(update_fields=["locked_until", "updated_at"])
            return False, LDAP_DIAGNOSTIC_LOCK_SECONDS
        if state.first_failed_at is None:
            state.first_failed_at = now
        state.failure_count += 1
        state.save(update_fields=["failure_count", "first_failed_at", "locked_until", "updated_at"])
    return True, 0


def _login_lock_status(username, ip):
    now = timezone.now()
    with transaction.atomic():
        states = [_throttle_state("account", _login_account_key(username), now), _throttle_state("ip", ip, now)]
        locked_until = max(
            (state.locked_until for state in states if state.locked_until and state.locked_until > now),
            default=None,
        )
    if locked_until:
        return True, max(1, int((locked_until - now).total_seconds()))
    return False, 0


def _register_login_failure(
    request,
    username,
    actor=None,
    *,
    reason="invalid_credentials",
    auth_source=None,
):
    now = timezone.now()
    ip = _login_ip(request)
    policy = get_local_auth_policy()
    window = timedelta(seconds=max(1, policy.login_window_seconds))
    lock_duration = timedelta(seconds=max(1, policy.login_lock_seconds))
    max_attempts = max(1, policy.login_max_attempts)
    with transaction.atomic():
        states = [_throttle_state("account", _login_account_key(username), now), _throttle_state("ip", ip, now)]
        locked_until = None
        for state in states:
            if not state.first_failed_at or now - state.first_failed_at > window:
                state.failure_count = 0
                state.first_failed_at = now
            state.failure_count += 1
            if state.failure_count >= max_attempts:
                state.locked_until = now + lock_duration
                locked_until = max(locked_until or now, state.locked_until)
            state.save(update_fields=["failure_count", "first_failed_at", "locked_until", "updated_at"])
        is_locked = bool(locked_until)
        retry_after = max(1, int((locked_until - now).total_seconds())) if locked_until else 0
        write_audit_log(
            request,
            action="login_locked" if is_locked else "login_failure",
            resource_type="auth_login",
            resource_id=username,
            actor=actor,
            extra=_auth_audit_extra(
                request,
                username,
                reason=reason,
                retry_after=retry_after,
                **({"auth_source": auth_source} if auth_source else {}),
            ),
        )
    return is_locked, retry_after


def _clear_login_throttle(username):
    AuthThrottleState.objects.filter(
        scope="account", key=_login_account_key(username),
    ).update(failure_count=0, first_failed_at=None, locked_until=None)

def _auth_response(user):
    # Authentication may have loaded the user before another editor saved it.
    # Join profile and editable fields in one read so a fresh version is never
    # paired with the stale authentication object's name/email.
    user = User.objects.select_related("security_profile").get(pk=user.pk)
    authorization = read_authorization_snapshot(user)
    try:
        security_profile = user.security_profile
    except UserSecurityProfile.DoesNotExist:
        security_profile = _security_profile(user)
    directory_identity = DirectoryIdentity.objects.filter(user_id=user.pk).first()
    from .account_policy import requires_two_factor_setup
    auth_policy = get_local_auth_policy()
    return {
        "id": user.pk,
        "revision": security_profile.administration_revision,
        "username": user.username,
        "display_name": user.get_full_name() or user.username,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "is_active": user.is_active,
        "is_staff": user.is_staff,
        "is_superuser": user.is_superuser,
        "authorization": {**authorization.as_dict(), "data_scope": scope_for(user).as_dict()},
        "auth_source": AUTH_SOURCE_LDAP if directory_identity is not None else AUTH_SOURCE_LOCAL,
        "directory_provider": directory_identity.provider if directory_identity is not None else None,
        "directory_login_identifier": (
            directory_identity.current_login_identifier if directory_identity is not None else None
        ),
        "directory_last_seen_at": (
            directory_identity.last_seen_at if directory_identity is not None else None
        ),
        "password_change_required": security_profile.must_change_password,
        "two_factor_enabled": security_profile.two_factor_enabled,
        "two_factor_policy": auth_policy.two_factor_policy,
        "two_factor_setup_required": requires_two_factor_setup(
            user, profile=security_profile, policy=auth_policy.two_factor_policy,
        ),
        "locale": security_profile.locale,
        "last_login": user.last_login,
    }


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
def auth_login(request):
    from .account_policy import two_factor_challenge_stamp

    _clear_pending_two_factor(request)
    username = str(request.data.get("username", "")).strip()
    password = request.data.get("password", "")
    if not isinstance(password, str):
        password = ""
    if len(username) > LOGIN_USERNAME_MAX_LENGTH:
        return Response(
            {
                "detail": f"用户名不能超过 {LOGIN_USERNAME_MAX_LENGTH} 个字符",
                "code": "invalid_username",
            },
            status=400,
        )
    ip = _login_ip(request)
    locked, retry_after = _login_lock_status(username, ip)
    matched_user = User.objects.filter(username__iexact=username).first() if username else None
    if locked:
        with transaction.atomic():
            write_audit_log(
                request,
                action="login_locked",
                resource_type="auth_login",
                resource_id=username or "unknown",
                actor=matched_user,
                extra=_auth_audit_extra(request, username, reason="throttle_locked", retry_after=retry_after),
            )
        return Response(
            {"detail": "登录失败次数过多，请稍后再试", "code": "login_locked", "retry_after": retry_after},
            status=429,
            headers={"Retry-After": str(retry_after)},
        )
    auth_source = (
        AUTH_SOURCE_LDAP
        if matched_user and DirectoryIdentity.objects.filter(user_id=matched_user.pk).exists()
        else AUTH_SOURCE_LOCAL
        if matched_user
        else AUTH_SOURCE_LDAP
        if ldap_is_enabled()
        else None
    )
    try:
        authentication = authenticate_with_source_routing(request, username, password)
    except AuthenticationFailure as exc:
        actor = exc.actor or matched_user
        source = exc.auth_source or auth_source
        if exc.infrastructure:
            write_audit_log(
                request,
                action="login_failure",
                resource_type="auth_login",
                resource_id=username or "unknown",
                actor=actor,
                extra=_auth_audit_extra(
                    request,
                    username,
                    reason=exc.reason,
                    **({"auth_source": source} if source else {}),
                ),
            )
            return Response(
                {
                    "detail": "认证服务暂时不可用",
                    "code": "authentication_service_unavailable",
                },
                status=503,
            )
        if not exc.throttle:
            write_audit_log(
                request,
                action="login_failure",
                resource_type="auth_login",
                resource_id=username or "unknown",
                actor=actor,
                extra=_auth_audit_extra(
                    request,
                    username,
                    reason=exc.reason,
                    **({"auth_source": source} if source else {}),
                ),
            )
            return Response({"detail": "用户名或密码错误"}, status=400)
        is_locked, retry_after = _register_login_failure(
            request,
            username,
            actor,
            reason=exc.reason,
            auth_source=source,
        )
        if is_locked:
            return Response(
                {"detail": "登录失败次数过多，请稍后再试", "code": "login_locked", "retry_after": retry_after},
                status=429,
                headers={"Retry-After": str(retry_after)},
            )
        return Response({"detail": "用户名或密码错误"}, status=400)
    user = authentication.user
    _clear_login_throttle(username)
    profile = _security_profile(user)
    if authentication.auth_source == AUTH_SOURCE_LOCAL:
        if not profile.must_change_password and local_password_expired(user, profile=profile):
            profile.must_change_password = True
            profile.save(update_fields=["must_change_password", "updated_at"])
    if profile.two_factor_enabled:
        request.session[TWO_FACTOR_PENDING_USER_KEY] = user.pk
        request.session[TWO_FACTOR_PENDING_SOURCE_KEY] = authentication.auth_source
        request.session[TWO_FACTOR_PENDING_FAILURES_KEY] = 0
        request.session[TWO_FACTOR_PENDING_STAMP_KEY] = two_factor_challenge_stamp(user, profile)
        request.session.set_expiry(300)
        write_audit_log(
            request,
            action="login_2fa_required",
            resource_type="auth_login",
            resource_id=user.username,
            actor=user,
            extra=_auth_audit_extra(
                request,
                user.username,
                auth_source=authentication.auth_source,
            ),
        )
        return Response({
            "two_factor_required": True,
            "username": user.username,
            "auth_source": authentication.auth_source,
        })
    if authentication.auth_source == AUTH_SOURCE_LDAP:
        login(request, user, backend=LDAP_MODEL_BACKEND)
    else:
        login(request, user)
    from .middleware import touch_session_activity
    touch_session_activity(request)
    request.session.set_expiry(None)
    write_audit_log(
        request,
        action="login_success",
        resource_type="auth_login",
        resource_id=user.username,
        actor=user,
        extra=_auth_audit_extra(
            request,
            user.username,
            auth_source=authentication.auth_source,
        ),
    )
    return Response(_auth_response(user))


def _security_change_requires_session(request, message="请使用浏览器登录会话管理账号安全设置"):
    """Do not let a bearer token change the account security boundary."""

    if request.auth is not None:
        raise PermissionDenied(message)


def _locked_security_account(request):
    # Password reset, enrollment and token issuance all lock the account before its profile.
    user = get_object_or_404(User.objects.select_for_update(), pk=request.user.pk, is_active=True)
    if not constant_time_compare(request.session.get(HASH_SESSION_KEY, ""), user.get_session_auth_hash()):
        raise PermissionDenied({"detail": "登录会话已失效，请重新登录", "code": "two_factor_reauthentication_required"})
    return user


def _two_factor_status_payload(profile):
    return {
        "enabled": bool(profile.two_factor_enabled),
        "configured": bool(profile.two_factor_secret_encrypted),
    }


def _register_two_factor_management_failure(request, operation, client_ip):
    """Apply the login 2FA throttle to account-security code entry."""
    is_locked, retry_after = register_two_factor_failure(request.user.pk, client_ip)
    try:
        write_audit_log(
            request,
            action="two_factor_management_failure",
            resource_type="user_security",
            resource_id=request.user.pk,
            actor=request.user,
            extra=_auth_audit_extra(
                request,
                request.user.username,
                operation=operation,
                retry_after=retry_after,
            ),
        )
    except Exception:
        logger.exception("Unable to record 2FA management failure audit")
    return is_locked, retry_after


def _two_factor_secret(profile):
    try:
        return decrypt_secret(profile.two_factor_secret_encrypted)
    except ConfigurationSecretError:
        raise


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def auth_2fa_status(request):
    from .account_policy import two_factor_policy_applies

    return Response({
        **_two_factor_status_payload(_security_profile(request.user)),
        "enforced": two_factor_policy_applies(request.user),
    })


@extend_schema(request=OpenApiTypes.NONE, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_2fa_setup(request):
    _security_change_requires_session(request)
    with transaction.atomic():
        profile = _locked_security_profile(_locked_security_account(request))
        if profile.two_factor_enabled:
            return Response(
                {"detail": "双重验证已经启用", "code": "two_factor_already_enabled"},
                status=400,
            )
        secret = generate_totp_secret()
        try:
            encrypted_secret = encrypt_secret(secret, field_name="two-factor secret")
        except ConfigurationSecretError:
            return Response(
                {"detail": "系统尚未配置安全加密密钥", "code": "two_factor_unavailable"},
                status=503,
            )
        profile.two_factor_secret_encrypted = encrypted_secret
        profile.two_factor_confirmed_at = None
        profile.two_factor_last_used_step = None
        profile.save(update_fields=[
            "two_factor_secret_encrypted",
            "two_factor_confirmed_at",
            "two_factor_last_used_step",
            "updated_at",
        ])
        write_audit_log(
            request,
            action="two_factor_setup_started",
            resource_type="user_security",
            resource_id=request.user.pk,
            actor=request.user,
        )
    return Response({
        **_two_factor_status_payload(profile),
        "secret": secret,
        "provisioning_uri": provisioning_uri(username=request.user.username, secret=secret),
    })


@extend_schema(request=TwoFactorCodeSerializer, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_2fa_confirm(request):
    from .account_policy import mark_two_factor_verified

    _security_change_requires_session(request)
    code = str(request.data.get("code", "")).strip()
    client_ip = _login_ip(request)
    locked, retry_after = two_factor_lock_status(request.user.pk, client_ip)
    if locked:
        return Response(
            {"detail": "双重验证失败次数过多，请稍后再试", "code": "two_factor_locked", "retry_after": retry_after},
            status=429,
            headers={"Retry-After": str(retry_after)},
        )
    with transaction.atomic():
        profile = _locked_security_profile(_locked_security_account(request))
        if profile.two_factor_enabled:
            return Response(_two_factor_status_payload(profile))
        if not profile.two_factor_secret_encrypted:
            return Response(
                {"detail": "请先开始双重验证设置", "code": "two_factor_not_configured"},
                status=400,
            )
        try:
            secret = _two_factor_secret(profile)
        except ConfigurationSecretError:
            return Response(
                {"detail": "双重验证配置不可用", "code": "two_factor_unavailable"},
                status=503,
            )
        step = totp_step_for_code(secret, code)
        if step is None:
            is_locked, retry_after = _register_two_factor_management_failure(
                request,
                "confirm",
                client_ip,
            )
            if is_locked:
                return Response(
                    {"detail": "双重验证失败次数过多，请稍后再试", "code": "two_factor_locked", "retry_after": retry_after},
                    status=429,
                    headers={"Retry-After": str(retry_after)},
                )
            return Response(
                {"detail": "验证码不正确或已过期", "code": "invalid_two_factor_code"},
                status=400,
            )
        profile.two_factor_enabled = True
        profile.two_factor_confirmed_at = timezone.now()
        profile.two_factor_last_used_step = step
        profile.save(update_fields=[
            "two_factor_enabled",
            "two_factor_confirmed_at",
            "two_factor_last_used_step",
            "updated_at",
        ])
        clear_two_factor_throttle(request.user.pk)
        write_audit_log(
            request,
            action="two_factor_enabled",
            resource_type="user_security",
            resource_id=request.user.pk,
            actor=request.user,
        )
    request.session.cycle_key()
    mark_two_factor_verified(request, profile)
    return Response(_two_factor_status_payload(profile))


@extend_schema(request=TwoFactorDisableSerializer, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_2fa_disable(request):
    from .account_policy import two_factor_policy_applies

    _security_change_requires_session(request)
    if two_factor_policy_applies(request.user):
        raise PermissionDenied({"detail": "当前安全策略要求启用双重验证", "code": "two_factor_enforced"})
    serializer = TwoFactorDisableSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    code = serializer.validated_data["code"]
    client_ip = _login_ip(request)
    locked, retry_after = two_factor_lock_status(request.user.pk, client_ip)
    if locked:
        return Response(
            {"detail": "双重验证失败次数过多，请稍后再试", "code": "two_factor_locked", "retry_after": retry_after},
            status=429,
            headers={"Retry-After": str(retry_after)},
        )
    try:
        authentication = reauthenticate_account(request, request.user, serializer.validated_data["password"])
        password_verified = authentication.user.pk == request.user.pk
    except AuthenticationFailure as exc:
        if exc.infrastructure:
            return Response({"detail": "认证服务暂时不可用", "code": "authentication_service_unavailable"}, status=503)
        password_verified = False
    with transaction.atomic():
        account = _locked_security_account(request)
        if two_factor_policy_applies(account):
            raise PermissionDenied({"detail": "当前安全策略要求启用双重验证", "code": "two_factor_enforced"})
        profile = _locked_security_profile(account)
        if not profile.two_factor_enabled:
            return Response(_two_factor_status_payload(profile))
        if not profile.two_factor_secret_encrypted:
            return Response(
                {"detail": "双重验证配置不可用", "code": "two_factor_not_configured"},
                status=400,
            )
        try:
            secret = _two_factor_secret(profile)
        except ConfigurationSecretError:
            return Response(
                {"detail": "双重验证配置不可用", "code": "two_factor_unavailable"},
                status=503,
            )
        step = totp_step_for_code(secret, code)
        if not password_verified or not is_fresh_totp_step(step, profile.two_factor_last_used_step):
            is_locked, retry_after = _register_two_factor_management_failure(
                request,
                "disable",
                client_ip,
            )
            if is_locked:
                return Response(
                    {"detail": "双重验证失败次数过多，请稍后再试", "code": "two_factor_locked", "retry_after": retry_after},
                    status=429,
                    headers={"Retry-After": str(retry_after)},
                )
            if not password_verified:
                return Response({"detail": "当前密码不正确", "code": "invalid_current_password"}, status=400)
            return Response(
                {"detail": "验证码不正确或已过期", "code": "invalid_two_factor_code"},
                status=400,
            )
        profile.two_factor_enabled = False
        profile.two_factor_secret_encrypted = ""
        profile.two_factor_confirmed_at = None
        profile.two_factor_last_used_step = None
        profile.save(update_fields=[
            "two_factor_enabled",
            "two_factor_secret_encrypted",
            "two_factor_confirmed_at",
            "two_factor_last_used_step",
            "updated_at",
        ])
        clear_two_factor_throttle(request.user.pk)
        write_audit_log(
            request,
            action="two_factor_disabled",
            resource_type="user_security",
            resource_id=request.user.pk,
            actor=request.user,
        )
    return Response(_two_factor_status_payload(profile))


@extend_schema(request=TwoFactorCodeSerializer, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
def auth_2fa_verify(request):
    from .account_policy import mark_two_factor_verified, two_factor_challenge_stamp

    pending_user_id = request.session.get(TWO_FACTOR_PENDING_USER_KEY)
    if not pending_user_id:
        return Response(
            {"detail": "双重验证会话已过期，请重新登录", "code": "two_factor_session_expired"},
            status=400,
        )
    try:
        user = User.objects.get(pk=pending_user_id, is_active=True)
    except User.DoesNotExist:
        _clear_pending_two_factor(request)
        return Response(
            {"detail": "双重验证会话已过期，请重新登录", "code": "two_factor_session_expired"},
            status=400,
        )
    code = str(request.data.get("code", "")).strip()
    client_ip = _login_ip(request)
    locked, retry_after = two_factor_lock_status(user.pk, client_ip)
    if locked:
        return Response(
            {"detail": "双重验证失败次数过多，请稍后再试", "code": "two_factor_locked", "retry_after": retry_after},
            status=429,
            headers={"Retry-After": str(retry_after)},
        )
    with transaction.atomic():
        user = User.objects.select_for_update().filter(pk=user.pk, is_active=True).first()
        profile = _locked_security_profile(user) if user else None
        if profile is None or request.session.get(TWO_FACTOR_PENDING_STAMP_KEY) != two_factor_challenge_stamp(user, profile):
            _clear_pending_two_factor(request)
            return Response(
                {"detail": "双重验证会话已过期，请重新登录", "code": "two_factor_session_expired"},
                status=400,
            )
        if not profile.two_factor_enabled or not profile.two_factor_secret_encrypted:
            _clear_pending_two_factor(request)
            return Response(
                {"detail": "双重验证未配置", "code": "two_factor_not_configured"},
                status=400,
            )
        try:
            secret = _two_factor_secret(profile)
        except ConfigurationSecretError:
            return Response(
                {"detail": "双重验证配置不可用", "code": "two_factor_unavailable"},
                status=503,
            )
        step = totp_step_for_code(secret, code)
        if not is_fresh_totp_step(step, profile.two_factor_last_used_step):
            failures = int(request.session.get(TWO_FACTOR_PENDING_FAILURES_KEY, 0) or 0) + 1
            request.session[TWO_FACTOR_PENDING_FAILURES_KEY] = failures
            is_locked, retry_after = register_two_factor_failure(user.pk, client_ip)
            write_audit_log(
                request,
                action="login_2fa_failure",
                resource_type="auth_login",
                resource_id=user.username,
                actor=user,
                extra=_auth_audit_extra(request, user.username, retry_after=retry_after),
            )
            if is_locked:
                _clear_pending_two_factor(request)
                return Response(
                    {"detail": "双重验证失败次数过多，请稍后再试", "code": "two_factor_locked", "retry_after": retry_after},
                    status=429,
                    headers={"Retry-After": str(retry_after)},
                )
            return Response(
                {"detail": "验证码不正确或已过期", "code": "invalid_two_factor_code"},
                status=400,
            )
        profile.two_factor_last_used_step = step
        profile.save(update_fields=["two_factor_last_used_step", "updated_at"])
        clear_two_factor_throttle(user.pk)
        source = request.session.get(TWO_FACTOR_PENDING_SOURCE_KEY)
        if source == AUTH_SOURCE_LDAP:
            login(request, user, backend=LDAP_MODEL_BACKEND)
        else:
            login(request, user)
        mark_two_factor_verified(request, profile)
        _clear_pending_two_factor(request)
        from .middleware import touch_session_activity
        touch_session_activity(request)
        request.session.set_expiry(None)
        write_audit_log(
            request,
            action="login_success",
            resource_type="auth_login",
            resource_id=user.username,
            actor=user,
            extra=_auth_audit_extra(
                request,
                user.username,
                auth_source=source or AUTH_SOURCE_LOCAL,
                two_factor=True,
            ),
        )
    return Response(_auth_response(user))


@extend_schema(
    request=ApiTokenCreateSerializer,
    responses=OpenApiTypes.OBJECT,
    methods=["POST"],
)
@extend_schema(
    request=OpenApiTypes.NONE,
    responses=ApiTokenSerializer(many=True),
    methods=["GET"],
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def auth_api_tokens(request):
    from .account_policy import enforce_api_account_policy, has_verified_two_factor, two_factor_policy_applies

    if request.method == "GET":
        tokens = PersonalAccessToken.objects.filter(user=request.user)
        profile = _security_profile(request.user) if two_factor_policy_applies(request.user) else None
        return Response(ApiTokenSerializer(tokens, many=True, context={"required_two_factor_profile": profile}).data)
    _security_change_requires_session(request)
    serializer = ApiTokenCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    raw_token, token_hash, token_prefix = generate_api_token()
    with transaction.atomic():
        user = _locked_security_account(request)
        enforce_api_account_policy(request, user)
        profile = _locked_security_profile(user)
        if profile.two_factor_enabled and not has_verified_two_factor(request, profile):
            raise PermissionDenied({"detail": "请重新登录并完成双重验证", "code": "two_factor_reauthentication_required"})
        token = PersonalAccessToken.objects.create(
            user=user,
            name=serializer.validated_data["name"],
            token_prefix=token_prefix,
            token_hash=token_hash,
            two_factor_enrollment_at=profile.two_factor_confirmed_at if profile.two_factor_enabled else None,
            expires_at=(
                serializer.validated_data["expires_at"]
                if "expires_at" in serializer.validated_data
                else default_api_token_expiry()
            ),
        )
        write_audit_log(
            request,
            action="api_token_created",
            resource_type="api_token",
            resource_id=token.pk,
            actor=request.user,
            extra={
                "name": token.name,
                "token_prefix": token.token_prefix,
                "expires_at": token.expires_at.isoformat() if token.expires_at else None,
            },
        )
    return Response({**ApiTokenSerializer(token).data, "token": raw_token}, status=201)


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def auth_api_token_revoke(request, token_id):
    _security_change_requires_session(request)
    token = get_object_or_404(PersonalAccessToken, pk=token_id, user=request.user)
    if token.revoked_at is None:
        with transaction.atomic():
            token.revoked_at = timezone.now()
            token.save(update_fields=["revoked_at", "updated_at"])
            write_audit_log(
                request,
                action="api_token_revoked",
                resource_type="api_token",
                resource_id=token.pk,
                actor=request.user,
                extra={"name": token.name, "token_prefix": token.token_prefix},
            )
    return Response(status=204)


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([AllowAny])
def auth_csrf(request):
    return Response({"csrfToken": get_token(request)})


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([IsAuthenticated, IsSystemAdministrator])
def auth_ldap_status(request):
    return Response(_ldap_status_payload())


def _ldap_last_diagnostic_payload() -> dict[str, object | None]:
    audit = (
        AuditLog.objects.filter(resource_type="ldap", action="ldap_diagnostic")
        .order_by("-created_at", "-id")
        .first()
    )
    if audit is None:
        return {
            "last_diagnostic_at": None,
            "last_diagnostic_success": None,
            "last_diagnostic_code": None,
        }
    extra = (audit.payload or {}).get("extra")
    extra = extra if isinstance(extra, dict) else {}
    return {
        "last_diagnostic_at": audit.created_at,
        "last_diagnostic_success": bool(extra.get("success")),
        "last_diagnostic_code": extra.get("code") if isinstance(extra.get("code"), str) else None,
    }


def _ldap_status_payload() -> dict:
    return {**ldap_status_snapshot(), **_ldap_last_diagnostic_payload()}


@extend_schema(
    request=LdapConfigurationUpdateSerializer,
    responses=OpenApiTypes.OBJECT,
    methods=["PATCH"],
    parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER,
        required=True, description="LDAP 配置返回的 revision；首次数据库配置为 0，缺少 428，过期 409。")],
)
@extend_schema(
    request=OpenApiTypes.NONE,
    responses=OpenApiTypes.OBJECT,
    methods=["GET"],
)
@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated, IsSystemAdministrator])
def auth_ldap_config(request):
    if request.method == "GET":
        return Response({
            **public_configuration(get_effective_ldap_configuration()),
            **_ldap_last_diagnostic_payload(),
        })

    serializer = LdapConfigurationUpdateSerializer(data=request.data, partial=True)
    if not serializer.is_valid():
        return Response(serializer.errors, status=400)

    with transaction.atomic():
        from .models import SystemSetting, DirectoryServiceConfiguration
        from .system_settings import ensure_system_settings
        from .resource_revision import check_revision
        # The settings singleton serializes first-time directory row creation.
        ensure_system_settings()
        SystemSetting.objects.select_for_update().get(pk=SystemSetting.SINGLETON_ID)
        record = DirectoryServiceConfiguration.objects.select_for_update().filter(pk=1).first()
        check_revision(record.revision if record else 0, request.headers.get("If-Match"), allow_zero=True)
        current = get_effective_ldap_configuration()
        password_value = serializer.validated_data.get("bind_password", "")
        password_submitted = bool(password_value)
        try:
            candidate = merge_configuration(
                current,
                serializer.validated_data,
                password_submitted=password_submitted,
                password_value=password_value,
            )
        except LdapPasswordReplacementRequired as exc:
            return Response({"bind_password": str(exc)}, status=400)
        errors = configuration_errors(candidate, require_password=candidate.enabled)
        if candidate.enabled and errors:
            return Response(errors, status=400)
        if "ca_cert_file" in serializer.validated_data and "ca_cert_file" in errors:
            return Response({"ca_cert_file": errors["ca_cert_file"]}, status=400)

        try:
            save_configuration(
                candidate,
                password_submitted=password_submitted,
                password_value=password_value,
            )

            updated = get_effective_ldap_configuration()
            before_public = public_configuration(current)
            after_public = public_configuration(updated)
            changed_fields = [
                field
                for field in serializer.validated_data
                if field != "bind_password" and before_public.get(field) != after_public.get(field)
            ]
            if password_submitted:
                changed_fields.append("bind_password")
            write_audit_log(
                request,
                action="ldap_configuration_updated",
                resource_type="ldap",
                resource_id="configuration",
                extra={"changed_fields": sorted(set(changed_fields))},
            )
            if current.enabled != updated.enabled:
                write_audit_log(
                    request,
                    action="ldap_enabled" if updated.enabled else "ldap_disabled",
                    resource_type="ldap",
                    resource_id="configuration",
                    extra={"enabled": updated.enabled},
                )
            if password_submitted:
                write_audit_log(
                    request,
                    action="ldap_bind_password_updated",
                    resource_type="ldap",
                    resource_id="configuration",
                    extra={"configured": True},
                )
        except ConfigurationIdentityError as exc:
            return Response(exc.errors, status=400)
        except ConfigurationSecretError as exc:
            return Response({"bind_password": str(exc)}, status=400)
        return Response({
            **public_configuration(updated),
            **_ldap_last_diagnostic_payload(),
        })


def _safe_ldap_diagnostic_payload(result) -> dict:
    if hasattr(result, "as_dict"):
        candidate = result.as_dict()
    elif isinstance(result, dict):
        candidate = result
    else:
        candidate = {}

    allowed_stages = {"configuration", "connection", "tls", "service_bind", "search"}
    stage = candidate.get("stage") if candidate.get("stage") in allowed_stages else "configuration"
    success = bool(candidate.get("success"))
    checks = []
    for check in candidate.get("checks", []) if isinstance(candidate.get("checks"), list) else []:
        if not isinstance(check, dict):
            continue
        name = check.get("name")
        status = check.get("status")
        if name in LDAP_DIAGNOSTIC_CHECKS and status in {"success", "error", "disabled"}:
            checks.append({"name": name, "status": status})
    payload = {"success": success, "stage": stage, "checks": checks}
    if success:
        return payload
    code = candidate.get("code")
    if code not in LDAP_DIAGNOSTIC_MESSAGES:
        code = "unexpected_error"
    payload["code"] = code
    payload["message"] = LDAP_DIAGNOSTIC_MESSAGES[code]
    return payload


def _write_ldap_diagnostic_audit(request, payload: dict) -> None:
    write_audit_log(
        request,
        action="ldap_diagnostic",
        resource_type="ldap",
        resource_id="configuration",
        extra={
            "success": payload["success"],
            "stage": payload["stage"],
            **({"code": payload["code"]} if "code" in payload else {}),
        },
    )


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsAuthenticated, IsSystemAdministrator])
def auth_ldap_diagnostics(request):
    allowed, retry_after = _consume_ldap_diagnostic_slot(request)
    if not allowed:
        write_audit_log(
            request,
            action="ldap_diagnostic",
            resource_type="ldap",
            resource_id="configuration",
            extra={"success": False, "stage": "throttled", "code": "throttled"},
        )
        return Response(
            {
                "detail": "LDAP 诊断请求过于频繁，请稍后再试",
                "code": "diagnostic_throttled",
                "retry_after": retry_after,
            },
            status=429,
            headers={"Retry-After": str(retry_after)},
        )

    try:
        staged_configuration = None
        if request.data:
            serializer = LdapConfigurationUpdateSerializer(data=request.data, partial=True)
            if not serializer.is_valid():
                _write_ldap_diagnostic_audit(
                    request,
                    {"success": False, "stage": "configuration", "code": "configuration_error"},
                )
                return Response(serializer.errors, status=400)
            current = get_effective_ldap_configuration()
            password_value = serializer.validated_data.get("bind_password", "")
            try:
                staged_configuration = merge_configuration(
                    current,
                    serializer.validated_data,
                    password_submitted=bool(password_value),
                    password_value=password_value,
                )
            except LdapPasswordReplacementRequired as exc:
                staged_errors = {"bind_password": str(exc)}
            else:
                staged_errors = configuration_errors(staged_configuration, require_password=True)
            if staged_errors:
                _write_ldap_diagnostic_audit(
                    request,
                    {"success": False, "stage": "configuration", "code": "configuration_error"},
                )
                return Response(staged_errors, status=400)
        result = (
            LDAPDirectoryClient(configuration=staged_configuration).diagnose(
                staged_configuration,
                allow_disabled=staged_configuration is not None,
            )
            if staged_configuration is not None
            else LDAPDirectoryClient().diagnose()
        )
        payload = _safe_ldap_diagnostic_payload(result)
    except Exception as exc:
        logger.error("LDAP diagnostic endpoint failed (%s)", type(exc).__name__)
        payload = _safe_ldap_diagnostic_payload({
            "success": False,
            "stage": "configuration",
            "code": "unexpected_error",
        })

    _write_ldap_diagnostic_audit(request, payload)
    if payload["success"]:
        return Response(payload)
    status = 200 if payload.get("code") == "disabled" else 400 if payload.get("code") == "configuration_error" else 503
    return Response(payload, status=status)


@extend_schema(request=CurrentUserProfileSerializer, responses=OpenApiTypes.OBJECT, methods=["PATCH"],
    parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER,
        required=True, description="本人信息返回的 revision；与管理员账号编辑共享版本。")])
@extend_schema(responses=OpenApiTypes.OBJECT, methods=["GET"])
@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def auth_me(request):
    if request.method == "PATCH":
        serializer = CurrentUserProfileSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        update_own_profile(request, serializer.validated_data)
    return Response(_auth_response(request.user))


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_logout(request):
    logout(request)
    return Response({"ok": True})


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def auth_change_password(request):
    _security_change_requires_session(request, "请使用浏览器登录会话修改密码")
    change_own_password(request)
    return Response({"ok": True, "password_change_required": False})


def _backup_error_response(error):
    payload = {"detail": error.message, "code": error.code}
    payload.update(error.details)
    return Response(payload, status=error.status_code)


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([CanManageSystemSettings])
def operational_status(request):
    del request
    return Response(read_status())


@extend_schema(request=OpenApiTypes.OBJECT, responses={202: OpenApiTypes.OBJECT}, methods=["POST"], description="提交独立维护进程创建备份，返回操作状态凭据。")
@extend_schema(request=OpenApiTypes.NONE, responses=OpenApiTypes.OBJECT, methods=["GET"])
@api_view(["GET", "POST"])
@permission_classes([CanResetSystem])
@global_endpoint
def system_backups(request):
    if request.method == "GET":
        try:
            return Response({"results": list_backups()})
        except MaintenanceError as exc:
            return _backup_error_response(exc)
    return _submit_web_maintenance(request, "backup")


def _submit_web_maintenance(request, kind, filename=""):
    if not isinstance(request.data, dict):
        raise DRFValidationError({"detail": "请求必须是 JSON 对象。"})
    try:
        result = submit_operation(
            user=request.user, kind=kind, filename=filename,
            operation_id=request.data.get("operation_id"),
            status_token=request.headers.get("X-Maintenance-Token"),
            confirmation=request.data.get("confirmation", ""),
        )
        return Response(result, status=202, headers={"Cache-Control": "no-store"})
    except MaintenanceError as exc:
        return _backup_error_response(exc)


@extend_schema(request=OpenApiTypes.NONE, responses=OpenApiTypes.BINARY)
@api_view(["GET"])
@permission_classes([CanResetSystem])
@global_endpoint
def system_backup_download(request, backup_id):
    _security_change_requires_session(request, "请使用浏览器登录会话下载备份")
    try:
        download = open_backup_download(backup_id)
    except MaintenanceError as exc:
        return _backup_error_response(exc)
    return FileResponse(
        download.stream,
        as_attachment=True,
        filename=download.filename,
        content_type="application/gzip",
        headers={"Cache-Control": "no-store"},
    )


@extend_schema(request=BackupConfirmationSerializer, responses=OpenApiTypes.OBJECT)
@api_view(["DELETE"])
@permission_classes([CanResetSystem])
def system_backup_delete(request, backup_id):
    try:
        return Response(
            delete_backup(
                backup_id,
                request.data.get("confirmation", ""),
                request=request,
                actor=request.user,
            )
        )
    except MaintenanceError as exc:
        return _backup_error_response(exc)


@extend_schema(request=OpenApiTypes.OBJECT, responses={202: OpenApiTypes.OBJECT}, description="确认后提交独立维护进程恢复备份，包含安全备份和验收。")
@api_view(["POST"])
@permission_classes([CanResetSystem])
@global_endpoint
def system_backup_restore(request, backup_id):
    return _submit_web_maintenance(request, "restore", backup_id)


@extend_schema(request=SystemResetSerializer, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([CanResetSystem])
def system_reset(request):
    serializer = SystemResetSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        return Response(
            reset_system(
                confirmation=serializer.validated_data["confirmation"],
                actor=request.user,
                request=request,
            )
        )
    except MaintenanceError as exc:
        return _backup_error_response(exc)


@extend_schema(request=SystemSettingsPatchSerializer, responses=SystemSettingsSnapshotSerializer, methods=["PATCH"],
    parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER,
        required=True, description="系统设置快照的 revision；与品牌设置共享版本，缺少 428，过期 409。")])
@extend_schema(responses=SystemSettingsSnapshotSerializer, methods=["GET"])
@api_view(["GET", "PATCH"])
@permission_classes([CanConfigureSystemSettings])
@global_endpoint
def system_settings(request):
    if request.method == "GET":
        snapshot = get_system_settings_snapshot()
        return Response(SystemSettingsSnapshotSerializer(snapshot).data)

    serializer = SystemSettingsPatchSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        snapshot = apply_system_settings_patch(
            serializer.validated_data,
            actor=request.user,
            request=request,
        )
    except SystemSettingsValidationError as exc:
        return Response(exc.detail, status=400)
    except ConfigurationSecretError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response(SystemSettingsSnapshotSerializer(snapshot).data)


@extend_schema(request=SmtpTestEmailSerializer, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsSystemAdministrator])
@global_endpoint
def smtp_test_email(request):
    serializer = SmtpTestEmailSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        send_smtp_test_email(serializer.validated_data["recipient"])
    except SmtpConfigurationError as exc:
        write_audit_log(
            request,
            action="smtp_test",
            resource_type="system_settings",
            resource_id="smtp",
            extra={"success": False, "code": exc.code},
        )
        status = 400 if exc.code in {
            "smtp_disabled",
            "smtp_incomplete",
            "password_missing",
            "secret_unavailable",
        } else 502
        return Response({"detail": exc.detail, "code": exc.code}, status=status)
    except Exception:
        write_audit_log(
            request,
            action="smtp_test",
            resource_type="system_settings",
            resource_id="smtp",
            extra={"success": False, "code": "delivery_failed"},
        )
        return Response(
            {
                "detail": "无法发送测试邮件，请检查 SMTP 配置",
                "code": "delivery_failed",
            },
            status=502,
        )
    write_audit_log(
        request,
        action="smtp_test",
        resource_type="system_settings",
        resource_id="smtp",
        extra={"success": True},
    )
    return Response({"ok": True, "detail": "测试邮件已发送"})


@extend_schema(request=None, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([IsSystemAdministrator])
@global_endpoint
def webhook_test_message(request):
    try:
        send_webhook_test_message()
    except WebhookConfigurationError as exc:
        write_audit_log(
            request,
            action="webhook_test",
            resource_type="system_settings",
            resource_id="webhook",
            extra={"success": False, "code": exc.code},
        )
        status = 400 if exc.code in {
            "webhook_disabled",
            "webhook_unconfigured",
            "webhook_invalid_url",
            "secret_unavailable",
        } else 502
        return Response({"detail": exc.detail, "code": exc.code}, status=status)
    except Exception:
        write_audit_log(
            request,
            action="webhook_test",
            resource_type="system_settings",
            resource_id="webhook",
            extra={"success": False, "code": "delivery_failed"},
        )
        return Response(
            {"detail": "发送测试消息失败，请检查群机器人 Webhook 配置", "code": "delivery_failed"},
            status=502,
        )
    write_audit_log(
        request,
        action="webhook_test",
        resource_type="system_settings",
        resource_id="webhook",
        extra={"success": True},
    )
    return Response({"ok": True, "detail": "测试消息已发送至群机器人"})


@extend_schema(responses=OpenApiTypes.BINARY)
@api_view(["GET"])
@permission_classes([CanImportAssets])
@scope_endpoint
def asset_import_template(request):
    book = build_import_template()
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="asset-import-template.xlsx"'
    book.save(response)
    return response


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([CanImportAssets])
@parser_classes([MultiPartParser, FormParser])
@scope_endpoint
def asset_import_preview(request):
    try:
        return Response(AssetImportService.preview(request.FILES.get("file"), request))
    except ImportFileError as exc:
        return Response({"detail": str(exc)}, status=400)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
@api_view(["POST"])
@permission_classes([CanImportAssets])
@parser_classes([MultiPartParser, FormParser])
@scope_endpoint
def asset_import(request):
    try:
        return Response(AssetImportService.commit(request.FILES.get("file"), request))
    except ImportFileError as exc:
        return Response({"detail": str(exc)}, status=400)
    except ImportValidationError as exc:
        status = 409 if exc.concurrent else 400
        message = "确认导入前数据已发生变化，请查看最新校验结果" if exc.concurrent else "导入文件存在异常，请先修正后再确认"
        return Response({"detail": message, "preview": exc.preview}, status=status)


@extend_schema(responses=OpenApiTypes.BINARY, description="下载资产型号新增导入模板。")
@api_view(["GET"])
@permission_classes([CanManageSystemSettings])
@global_endpoint
def asset_model_import_template(request):
    return _xlsx_response(build_asset_model_import_template(), "infrix-asset-model-import.xlsx")


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, description="预览并校验资产型号导入文件。")
@api_view(["POST"])
@permission_classes([CanManageSystemSettings])
@parser_classes([MultiPartParser, FormParser])
@global_endpoint
def asset_model_import_preview(request):
    return Response(preview_asset_model_import(request.FILES.get("file")))


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, description="确认导入校验通过的资产型号文件。")
@api_view(["POST"])
@permission_classes([CanManageSystemSettings])
@parser_classes([MultiPartParser, FormParser])
@global_endpoint
def asset_model_import(request):
    try:
        with transaction.atomic():
            created = commit_asset_model_import(request.FILES.get("file"))
            for model in created:
                write_audit_log(
                    request,
                    action="create",
                    resource_type="asset_model",
                    resource_id=model.pk,
                    after=model_snapshot(model),
                    extra={"source": "asset_model_import"},
                )
    except ImportValidationError as exc:
        return Response({"detail": "导入文件存在异常，请先修正", "preview": exc.preview}, status=400)
    return Response({"created": len(created), "total": len(created), "errors": []})


@extend_schema(responses=OpenApiTypes.BINARY, description="下载人员新增与更新导入模板。")
@api_view(["GET"])
@permission_classes([CanManageSystemSettings])
@global_endpoint
def people_import_template(request):
    return _xlsx_response(build_people_import_template(), "infrix-people-import.xlsx")


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, description="预览并校验人员导入文件。")
@api_view(["POST"])
@permission_classes([CanManageSystemSettings])
@parser_classes([MultiPartParser, FormParser])
@global_endpoint
def people_import_preview(request):
    try:
        return Response(preview_people_import(request.FILES.get("file")))
    except ImportFileError as exc:
        return Response({"detail": str(exc)}, status=400)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, description="确认导入校验通过的人员文件。")
@api_view(["POST"])
@permission_classes([CanManageSystemSettings])
@parser_classes([MultiPartParser, FormParser])
@global_endpoint
def people_import(request):
    try:
        return Response(commit_people_import(request.FILES.get("file"), request))
    except ImportFileError as exc:
        return Response({"detail": str(exc)}, status=400)
    except ImportValidationError as exc:
        status = 409 if exc.concurrent else 400
        message = "确认导入前人员或部门数据已发生变化，请查看最新校验结果" if exc.concurrent else "导入文件存在异常，请先修正后再确认"
        return Response({"detail": message, "preview": exc.preview}, status=status)


@extend_schema(responses=OpenApiTypes.BINARY, description="下载部门新增与更新导入模板。")
@api_view(["GET"])
@permission_classes([CanManageSystemSettings])
@global_endpoint
def department_import_template(request):
    return _xlsx_response(build_department_import_template(), "infrix-department-import.xlsx")


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, description="预览并校验部门导入文件。")
@api_view(["POST"])
@permission_classes([CanManageSystemSettings])
@parser_classes([MultiPartParser, FormParser])
@global_endpoint
def department_import_preview(request):
    try:
        return Response(preview_department_import(request.FILES.get("file")))
    except ImportFileError as exc:
        return Response({"detail": str(exc), "code": "file_error"}, status=400)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT, description="确认导入校验通过的部门文件。")
@api_view(["POST"])
@permission_classes([CanManageSystemSettings])
@parser_classes([MultiPartParser, FormParser])
@global_endpoint
def department_import(request):
    try:
        return Response(commit_department_import(request.FILES.get("file"), request))
    except ImportFileError as exc:
        return Response({"detail": str(exc), "code": "file_error"}, status=400)
    except ImportValidationError as exc:
        status = 409 if exc.concurrent else 400
        message = "确认导入前部门层级或数据已发生变化，请查看最新校验结果" if exc.concurrent else "导入文件存在异常，请先修正后再确认"
        return Response({
            "detail": message,
            "code": "concurrent" if exc.concurrent else "validation_error",
            "preview": exc.preview,
        }, status=status)


@extend_schema(
    parameters=[
        OpenApiParameter(name="search", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="manufacturer", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="device_type", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="fieldset", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="is_active", type=OpenApiTypes.BOOL, required=False),
    ],
    responses=OpenApiTypes.BINARY,
    description="导出当前筛选条件下的资产型号。",
)
@api_view(["GET"])
@permission_classes([CanManageSystemSettings])
@scope_endpoint
def asset_model_export(request):
    queryset = AssetModel.objects.select_related("manufacturer", "device_type", "fieldset").order_by("manufacturer__name", "name", "id")
    for field in ("manufacturer", "device_type"):
        value = request.query_params.get(field, "").strip()
        if value.isdigit():
            queryset = queryset.filter(**{f"{field}_id": int(value)})
    fieldset = request.query_params.get("fieldset", "").strip()
    if fieldset:
        if not fieldset.isdigit() or int(fieldset) <= 0:
            queryset = queryset.none()
        else:
            fieldset_id = int(fieldset)
            queryset = queryset.filter(
                Q(fieldset_id=fieldset_id)
                | Q(fieldset__isnull=True, device_type__default_fieldset_id=fieldset_id)
            )
    active = request.query_params.get("is_active", "").strip().lower()
    if active in {"true", "false"}:
        queryset = queryset.filter(is_active=active == "true")
    search = request.query_params.get("search", "").strip()
    if search:
        queryset = queryset.filter(
            Q(name__icontains=search) | Q(model_number__icontains=search)
            | Q(manufacturer__name__icontains=search) | Q(device_type__name__icontains=search)
        )
    limit_response = _export_limit_response(queryset, "资产型号导出结果")
    if limit_response:
        return limit_response
    book = Workbook()
    sheet = book.active
    sheet.title = "资产型号"
    _append_excel_row(sheet, ["型号名称", "型号编号", "厂商", "设备类型", "字段集", "默认保修月数", "预计寿命月数", "备注", "状态"])
    for model in queryset:
        _append_excel_row(sheet, [
            model.name, model.model_number, model.manufacturer.name, model.device_type.name,
            model.fieldset.name if model.fieldset_id else "", model.default_warranty_months,
            model.expected_life_months, model.notes, "启用" if model.is_active else "停用",
        ])
    _style_export_sheet(sheet)
    return _xlsx_response(book, f"资产型号_{_export_timestamp()}.xlsx")


@extend_schema(
    parameters=[
        OpenApiParameter(name="locale", type=OpenApiTypes.STR, required=False, enum=["zh-CN", "en-US"]),
    ],
    responses=OpenApiTypes.OBJECT,
    description="返回自定义资产报表支持的全部标准字段分组及启用的动态自定义字段。",
)
@api_view(["GET"])
@permission_classes([CanExportAssets])
@scope_endpoint
def asset_export_columns(request):
    export_locale = _asset_export_locale(request)
    headers = ASSET_EXPORT_HEADERS[export_locale]
    columns = [
        {
            "key": key,
            "label": headers[index],
            "group": group,
            "is_custom": False,
        }
        for index, (key, group) in enumerate(ASSET_EXPORT_COLUMN_SPECS)
    ]
    active_custom_fields = CustomField.objects.filter(is_active=True).order_by("-is_global", "global_sort_order", "name", "id")
    for field in active_custom_fields:
        columns.append({
            "key": f"custom:{field.key}",
            "label": field.name or field.key,
            "group": "custom",
            "is_custom": True,
        })
    groups = [
        {"key": key, "label": label}
        for key, label in ASSET_EXPORT_GROUP_LABELS[export_locale]
        if key != "custom" or active_custom_fields.exists()
    ]
    return Response({"groups": groups, "columns": columns})


@extend_schema(
    parameters=[
        OpenApiParameter(name="search", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="status", type=OpenApiTypes.STR, required=False, enum=ASSET_STATUS_VALUES),
        OpenApiParameter(name="device_type", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="manufacturer", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="model", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="data_center", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="tags", type=OpenApiTypes.STR, required=False, description="标签 ID，支持逗号分隔。"),
        OpenApiParameter(name="warranty", type=OpenApiTypes.STR, required=False, enum=["within_30_days", "within_90_days", "active", "expired", "none"]),
        OpenApiParameter(name="custom__{field_key}__{operator}", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="columns", type=OpenApiTypes.STR, required=False, description="逗号分隔的自定义导出列 key（支持标准列与 custom:<field_key>）；留空导出全部列。"),
        OpenApiParameter(name="export_format", type=OpenApiTypes.STR, required=False, enum=["xlsx", "csv"], description="导出文件格式，默认 xlsx。"),
        OpenApiParameter(name="ids", type=OpenApiTypes.STR, required=False, description="可选的逗号分隔资产 ID 列表，仅导出指定勾选资产。"),
        OpenApiParameter(name="filename", type=OpenApiTypes.STR, required=False, description="可选的自定义导出文件名称前缀。"),
        OpenApiParameter(name="locale", type=OpenApiTypes.STR, required=False, enum=["zh-CN", "en-US"], description="导出表头和系统标签使用的语言。"),
    ],
    responses=OpenApiTypes.BINARY,
    description="导出当前资产台账筛选结果，支持自定义列、排序、勾选子集及 Excel/CSV 格式。",
)
@api_view(["GET"])
@permission_classes([CanExportAssets])
@scope_endpoint
def asset_export(request):
    export_locale = _asset_export_locale(request)
    export_format = (request.query_params.get("export_format") or "xlsx").strip().lower()
    if export_format not in {"xlsx", "csv"}:
        return Response({"detail": "不支持的导出格式，仅支持 xlsx 或 csv"}, status=400)

    as_of_date = system_localdate()
    queryset = _filtered_view_queryset(
        AssetViewSet,
        request,
        filter_backends=[DjangoFilterBackend, SearchFilter, OrderingFilter],
    )
    if not request.query_params.get("ordering", "").strip():
        queryset = queryset.order_by("asset_no", "id")

    if "ids" in request.query_params:
        id_tokens = [token.strip() for token in request.query_params["ids"].split(",")]
        if len(id_tokens) > 500:
            return Response({"detail": "单次按勾选 ID 导出最多支持 500 项资产"}, status=400)
        if any(not re.fullmatch(r"[0-9]{1,19}", token) or not (1 <= int(token) <= 2**63 - 1) for token in id_tokens):
            return Response({"detail": "资产 ID 参数格式无效"}, status=400)
        queryset = queryset.filter(pk__in=[int(token) for token in id_tokens])

    limit_response = _export_limit_response(queryset, "资产导出结果")
    if limit_response:
        return limit_response

    standard_keys = [key for key, _group in ASSET_EXPORT_COLUMN_SPECS]
    standard_headers_by_key = {
        key: ASSET_EXPORT_HEADERS[export_locale][index]
        for index, key in enumerate(standard_keys)
    }

    raw_columns = request.query_params.get("columns", "").strip()
    requested_columns = None
    if raw_columns:
        requested_keys = []
        seen_keys = set()
        for token in raw_columns.split(","):
            key = token.strip()
            if key and key not in seen_keys:
                seen_keys.add(key)
                requested_keys.append(key)
        requested_custom_keys = [
            key[len("custom:"):]
            for key in requested_keys
            if key.startswith("custom:")
        ]
        active_custom_by_key = {
            field.key: field
            for field in CustomField.objects.filter(key__in=requested_custom_keys, is_active=True).prefetch_related("options")
        } if requested_custom_keys else {}
        resolved_columns = []
        for key in requested_keys:
            if key in standard_headers_by_key:
                resolved_columns.append((key, standard_headers_by_key[key]))
            elif key.startswith("custom:"):
                custom_key = key[len("custom:"):]
                field = active_custom_by_key.get(custom_key)
                if field is not None:
                    resolved_columns.append((key, field.name or field.key))
        if not resolved_columns:
            return Response({"detail": "请至少选择一个有效的导出列"}, status=400)
        requested_columns = resolved_columns

    assets = list(queryset)
    if requested_columns is None:
        custom_field_ids = list(
            CustomField.objects.filter(is_global=True, is_active=True)
            .order_by("global_sort_order", "name", "id")
            .values_list("id", flat=True)
        )
        seen_fieldset_ids = set()
        seen_field_ids = set(custom_field_ids)
        for asset in assets:
            fieldset = asset.resolved_fieldset
            if fieldset is None or fieldset.pk in seen_fieldset_ids:
                continue
            seen_fieldset_ids.add(fieldset.pk)
            # The queryset prefetches items in their model's sort_order/id order.
            # Chaining order_by/values_list would bypass that cache for each asset.
            for item in fieldset.items.all():
                if item.field_id not in seen_field_ids:
                    seen_field_ids.add(item.field_id)
                    custom_field_ids.append(item.field_id)
        fields_by_id = {
            field.pk: field
            for field in CustomField.objects.filter(pk__in=custom_field_ids, is_active=True).prefetch_related("options")
        }
        custom_fields = [fields_by_id[field_id] for field_id in custom_field_ids if field_id in fields_by_id]
        headers = list(ASSET_EXPORT_HEADERS[export_locale])
        headers.extend([field.name or field.key for field in custom_fields])
    else:
        custom_fields = []
        headers = [label for _key, label in requested_columns]

    status_labels = ASSET_EXPORT_STATUS_LABELS[export_locale]
    boolean_labels = ASSET_EXPORT_BOOLEAN_LABELS[export_locale]
    model_source_labels = ASSET_EXPORT_MODEL_SOURCE_LABELS[export_locale]
    depreciation_method_labels = ASSET_EXPORT_DEPRECIATION_METHOD_LABELS[export_locale]
    depreciation_status_labels = ASSET_EXPORT_DEPRECIATION_STATUS_LABELS[export_locale]
    export_rows = []
    for asset in assets:
        from .serializers import PersonSummarySerializer
        person = PersonSummarySerializer(asset.assigned_person, context={"request": request}).data if asset.assigned_person_id else {}
        networks = {item.role: item.address for item in asset.network_addresses.all()}
        rack = getattr(asset, "rack_allocation", None)
        procurement = next(iter(asset.procurement_records.all()), None)
        maintenance = next(iter(asset.maintenance_contracts.all()), None)
        depreciation = calculate_asset_depreciation(asset, as_of_date=as_of_date)
        custom_by_key = {}
        snapshot = asset.archive_snapshot if asset.archived_at else {}
        fieldset = asset.resolved_fieldset
        fieldset_field_ids = {item.field_id for item in fieldset.items.all()} if fieldset else set()
        for item in () if snapshot else asset.custom_values.all():
            field = item.field
            if not field.is_active or not (field.is_global or field.pk in fieldset_field_ids):
                continue
            option_labels = {option.value: option.label for option in field.options.all()}
            if field.field_type in {"text", "textarea"}:
                value = item.text_value
            elif field.field_type == "number":
                value = item.number_value
            elif field.field_type == "date":
                value = item.date_value
            elif field.field_type == "boolean":
                value = "" if item.boolean_value is None else boolean_labels[item.boolean_value]
            elif field.field_type == "select":
                value = option_labels.get(item.text_value, item.text_value)
            else:
                values = item.json_value if isinstance(item.json_value, list) else []
                value = "; ".join(option_labels.get(str(raw), str(raw)) for raw in values)
            custom_by_key[field.key] = value
        tag_text = ", ".join(item.tag.name for item in asset.asset_tags.all())
        row_values = [
            asset.asset_no, asset.name, model_source_labels["standard"] if asset.asset_model_id else model_source_labels["legacy"],
            asset.asset_model.name if asset.asset_model_id else "", asset.asset_model.model_number if asset.asset_model_id else "",
            asset.model_text, asset.manufacturer.name if asset.manufacturer_id else "",
            asset.device_type.name if asset.device_type_id else "", asset.warranty_months if asset.warranty_months is not None else "",
            asset.asset_model.expected_life_months if asset.asset_model_id and asset.asset_model.expected_life_months is not None else "",
            asset.serial_number or "", asset.purpose, status_labels.get(asset.status, asset.status),
            person.get("name", ""), person.get("employee_no", ""), person.get("department_name", ""),
            person.get("organization", ""), person.get("contact", ""),
            rack.rack.room.data_center.name if rack else (asset.asset_data_center.name if asset.asset_data_center_id else ""), rack.rack.room.name if rack else "", rack.rack.code if rack else "",
            rack.start_u if rack else "", rack.end_u if rack else "", networks.get("business", ""), networks.get("management", ""), networks.get("oob", ""),
            procurement.purchase_date if procurement else "", procurement.supplier if procurement else "", procurement.order_no if procurement else "", procurement.amount if procurement else "",
            depreciation_method_labels.get(depreciation["method"], depreciation["method"] or ""),
            asset.depreciation_start_date or "", asset.depreciation_years or "", _export_residual_rate(asset.residual_rate),
            _export_decimal(depreciation["original_value"]), _export_decimal(depreciation["residual_value"]),
            _export_decimal(depreciation["monthly_depreciation"]), _export_decimal(depreciation["accumulated_depreciation"]),
            _export_decimal(depreciation["net_book_value"]),
            depreciation_status_labels.get(depreciation["status"], depreciation["status"]),
            maintenance.provider if maintenance else "", maintenance.contract_no if maintenance else "", maintenance.start_date if maintenance else "", maintenance.expiry_date if maintenance else "", maintenance.notes if maintenance else "", asset.notes,
            tag_text,
        ]
        if snapshot:
            model = snapshot.get("asset_model") or {}
            for index, key in ((0, "asset_no"), (1, "name"), (3, "model_name"), (4, "model_number"),
                               (5, "model_text"), (6, "manufacturer_name"), (7, "device_type_name")):
                row_values[index] = snapshot.get(key) or ""
            row_values[9] = model.get("expected_life_months") or ""
            location = snapshot.get("rack_allocation") or {}
            row_values[18] = location.get("data_center") or snapshot.get("asset_data_center_name") or ""
            row_values[-1] = ", ".join(item.get("name", "") for item in snapshot.get("tags", []))
            fields = {item["key"]: item for item in snapshot.get("custom_fields", [])}
            for key, raw_value in snapshot.get("custom_values", {}).items():
                field = fields.get(key, {})
                labels = {option["value"]: option["label"] for option in field.get("options", [])}
                if field.get("field_type") == "boolean":
                    value = "" if raw_value is None else boolean_labels[raw_value]
                elif field.get("field_type") == "select":
                    value = labels.get(raw_value, raw_value)
                elif field.get("field_type") == "multiselect":
                    value = "; ".join(labels.get(str(raw), str(raw)) for raw in (raw_value or []))
                else:
                    value = raw_value
                custom_by_key[key] = value
        row_values.insert(len(row_values) - 1, (asset.archive_snapshot.get("owning_department_name") if asset.archived_at else asset.owning_department.name if asset.owning_department_id else "") or "")
        if requested_columns is None:
            row_values.extend(custom_by_key.get(field.key, "") for field in custom_fields)
            export_rows.append(row_values)
        else:
            row_map = dict(zip(standard_keys, row_values))
            export_rows.append([
                custom_by_key.get(key[len("custom:"):], "") if key.startswith("custom:") else row_map.get(key, "")
                for key, _label in requested_columns
            ])

    filename_stem = _sanitize_export_stem(
        request.query_params.get("filename"),
        ASSET_EXPORT_FILENAMES[export_locale],
    )
    if export_format == "csv":
        return _csv_response(headers, export_rows, f"{filename_stem}_{_export_timestamp()}.csv")

    book = Workbook()
    sheet = book.active
    sheet.title = ASSET_EXPORT_SHEET_TITLES[export_locale]
    _append_excel_row(sheet, headers)
    for row in export_rows:
        _append_excel_row(sheet, row)
    _style_export_sheet(sheet, max_width=36)
    return _xlsx_response(book, f"{filename_stem}_{_export_timestamp()}.xlsx")


def _repair_queryset(request):
    return _filtered_view_queryset(
        FaultEventViewSet,
        request,
        filter_backends=[DjangoFilterBackend, SearchFilter],
    ).order_by("-occurred_at")


@extend_schema(
    parameters=[
        OpenApiParameter(name="search", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="is_closed", type=OpenApiTypes.BOOL, required=False),
        OpenApiParameter(name="start", type=OpenApiTypes.DATE, required=False),
        OpenApiParameter(name="end", type=OpenApiTypes.DATE, required=False),
    ],
    responses=OpenApiTypes.BINARY,
)
@api_view(["GET"])
@permission_classes([CanExportFaults])
@scope_endpoint
def repair_record_export(request):
    errors = _date_filter_errors(request, ("start", "end"))
    if errors:
        return Response(errors, status=400)
    book = Workbook()
    sheet = book.active
    sheet.title = "维修记录"
    queryset = _repair_queryset(request)
    limit_response = _export_limit_response(queryset, "故障维修导出结果")
    if limit_response:
        return limit_response
    _append_excel_row(sheet, [
        "资产编号", "资产名称", "故障发生时间", "故障原因", "故障描述", "是否关闭",
        "维修厂商", "维修开始时间", "维修完成时间", "维修费用", "维修备注",
    ])
    for fault in queryset:
        repair = getattr(fault, "repair", None)
        _append_excel_row(sheet, [
            fault.asset.asset_no, fault.asset.name, system_localtime(fault.occurred_at).replace(tzinfo=None),
            fault.reason, fault.description, "是" if fault.is_closed else "否",
            repair.provider if repair else "",
            system_localtime(repair.started_at).replace(tzinfo=None) if repair and repair.started_at else "",
            system_localtime(repair.finished_at).replace(tzinfo=None) if repair and repair.finished_at else "",
            repair.cost if repair and repair.cost is not None else "",
            repair.notes if repair else "",
        ])
    rounds = RepairRecord.objects.filter(fault_id__in=queryset.values("pk")).select_related("fault__asset").order_by("fault_id", "round_number")
    limit_response = _export_limit_response(rounds, "维修轮次导出结果")
    if limit_response:
        return limit_response
    history = book.create_sheet("维修轮次")
    _append_excel_row(history, ["资产编号", "故障 ID", "维修 ID", "轮次", "前轮 ID", "来源", "维修厂商", "开始时间", "完成时间", "费用", "备注", "建轮人员", "完成人员"])
    for repair in rounds:
        _append_excel_row(history, [repair.fault.asset.asset_no, repair.fault_id, repair.pk, repair.round_number,
            repair.previous_round_id or "", repair.get_origin_display(),
            repair.provider, system_localtime(repair.started_at).replace(tzinfo=None) if repair.started_at else "",
            system_localtime(repair.finished_at).replace(tzinfo=None) if repair.finished_at else "",
            repair.cost if repair.cost is not None else "", repair.notes, repair.opened_by_name, repair.completed_by_name])
    _style_export_sheet(history, max_width=40)
    _style_export_sheet(sheet, max_width=40)
    return _xlsx_response(book, f"故障维修_{_export_timestamp()}.xlsx")


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([CanViewLicenses])
@scope_endpoint
def license_summary(request):
    counts = license_status_counts(today=system_localdate())
    return Response(counts)


@extend_schema(
    parameters=[
        OpenApiParameter(name="search", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="manufacturer", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(
            name="status",
            type=OpenApiTypes.STR,
            required=False,
            enum=LICENSE_STATUS_KEYS,
        ),
    ],
    responses=OpenApiTypes.BINARY,
    description="导出当前软件许可筛选结果，不受分页参数影响。",
)
@api_view(["GET"])
@permission_classes([CanExportLicenses])
@scope_endpoint
def license_export(request):
    queryset = _filtered_view_queryset(
        SoftwareLicenseViewSet,
        request,
        filter_backends=[DjangoFilterBackend, SearchFilter],
    ).order_by("expiry_date", "name", "id")
    limit_response = _export_limit_response(queryset, "软件许可导出结果")
    if limit_response:
        return limit_response

    status_labels = LICENSE_STATUS_LABELS
    book = Workbook()
    sheet = book.active
    sheet.title = "软件许可"
    _append_excel_row(sheet, [
        "软件名称", "厂商", "许可类型", "授权数量", "已用数量", "剩余数量", "状态", "到期日", "备注",
    ])
    today = system_localdate()
    for license_row in queryset:
        status = license_status_value(license_row, today=today)
        _append_excel_row(sheet, [
            license_row.name, license_row.manufacturer.name if license_row.manufacturer_id else "", license_row.license_type,
            license_row.authorized_count, license_row.used_count,
            license_row.authorized_count - license_row.used_count,
            status_labels[status], license_row.expiry_date, license_row.notes,
        ])
    _style_export_sheet(sheet, max_width=36)
    return _xlsx_response(book, f"软件许可_{_export_timestamp()}.xlsx")


def _spare_part_export_queryset(request):
    return _filtered_view_queryset(
        SparePartViewSet,
        request,
        filter_backends=[DjangoFilterBackend, SearchFilter],
    ).order_by("name", "category__name", "id")


@extend_schema(
    parameters=[
        OpenApiParameter(name="search", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="category", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="manufacturer", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="data_center", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="server_room", type=OpenApiTypes.INT, required=False),
    ],
    responses=OpenApiTypes.BINARY,
    description="导出当前备件主数据筛选结果及真实库存聚合，不受分页参数影响。",
)
@api_view(["GET"])
@permission_classes([CanExportSpares])
@scope_endpoint
def spare_part_export(request):
    queryset = _spare_part_export_queryset(request)
    limit_response = _export_limit_response(queryset, "备件导出结果")
    if limit_response:
        return limit_response

    book = Workbook()
    sheet = book.active
    sheet.title = "备件管理"
    _append_excel_row(sheet, [
        "备件编码", "备件名称", "备件类型", "厂商", "型号", "规格", "计量单位", "库存数量", "安全库存", "库存地点数", "存放位置", "备注",
    ])
    for part in queryset:
        _append_excel_row(sheet, [
            part.code, part.name, part.category.name, part.manufacturer.name if part.manufacturer_id else "", part.model,
            part.specification, SPARE_UNIT_LABELS.get(part.unit, part.unit),
            part.total_quantity if scope_for(request.user).global_stock_metrics else "无权限", part.safety_stock,
            part.location_count if scope_for(request.user).global_stock_metrics else "无权限",
            part.storage_location, part.notes,
        ])
    _style_export_sheet(sheet, max_width=36)
    return _xlsx_response(book, f"备件管理_{_export_timestamp()}.xlsx")


@extend_schema(
    parameters=[
        OpenApiParameter(name="part", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="operation_type", type=OpenApiTypes.STR, required=False, enum=STOCK_OPERATION_TYPE_VALUES),
        OpenApiParameter(name="source_data_center", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="target_data_center", type=OpenApiTypes.INT, required=False),
        OpenApiParameter(name="search", type=OpenApiTypes.STR, required=False),
        OpenApiParameter(name="start", type=OpenApiTypes.DATE, required=False),
        OpenApiParameter(name="end", type=OpenApiTypes.DATE, required=False),
    ],
    responses=OpenApiTypes.BINARY,
    description="导出当前备件库存流水筛选结果，不受分页参数影响。",
)
@api_view(["GET"])
@permission_classes([CanExportSpares])
@scope_endpoint
def spare_transaction_export(request):
    errors = _date_filter_errors(request, ("start", "end"))
    if errors:
        return Response(errors, status=400)
    queryset = _filtered_view_queryset(
        SpareStockTransactionViewSet,
        request,
        filter_backends=[DjangoFilterBackend, SearchFilter],
    ).order_by("-created_at", "-id")
    limit_response = _export_limit_response(queryset, "备件流水导出结果")
    if limit_response:
        return limit_response

    operation_labels = STOCK_OPERATION_TYPE_LABELS
    book = Workbook()
    sheet = book.active
    sheet.title = "库存流水"
    _append_excel_row(sheet, [
        "备件编码", "备件名称", "备件类型", "操作", "变化数量", "计量单位", "来源数据中心", "来源机房",
        "目标数据中心", "目标机房", "操作前库存", "操作后库存", "操作人", "参考单号/用途", "备注", "发生时间",
    ])
    for row in queryset:
        movement_quantity = row.quantity_delta
        _append_excel_row(sheet, [
            row.part.code, row.part.name, row.part.category.name, operation_labels.get(row.operation_type, row.operation_type),
            movement_quantity, SPARE_UNIT_LABELS.get(row.part.unit, row.part.unit),
            row.source_data_center.name if row.source_data_center_id else "",
            row.source_server_room.name if row.source_server_room_id else "",
            row.target_data_center.name if row.target_data_center_id else "",
            row.target_server_room.name if row.target_server_room_id else "",
            row.before_quantity, row.after_quantity,
            row.operator.get_full_name() or row.operator.username if row.operator_id else "已删除账号",
            row.reference, row.notes, system_localtime(row.created_at).replace(tzinfo=None),
        ])
    _style_export_sheet(sheet, max_width=40)
    return _xlsx_response(book, f"备件流水_{_export_timestamp()}.xlsx")


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([CanViewDashboard])
@scope_endpoint
def dashboard_overview(request):
    try:
        scope = resolve_dashboard_scope(request)
    except DashboardScopeError as exc:
        return Response({"detail": str(exc)}, status=400)
    return Response(build_dashboard_payload(
        scope,
        include_faults=can(request.user, "faults.view"),
        include_licenses=can(request.user, "licenses.view"),
    ))


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([CanViewDashboard])
@scope_endpoint
def alerts_overview(request):
    """Return actionable reminders assembled from existing business data."""
    return Response(build_alerts_payload(
        user=request.user,
        include_assets=can(request.user, "assets.view"),
        include_licenses=can(request.user, "licenses.view"),
        include_faults=can(request.user, "faults.view"),
        include_inventory=can(request.user, "inventory.view"),
        include_spares=can(request.user, "spares.view"),
    ))


@extend_schema(responses=OpenApiTypes.OBJECT)
@api_view(["GET"])
@permission_classes([CanViewDashboard])
@scope_endpoint
def facilities_summary(request):
    """Compact aggregates for the room/rack management tabs."""
    data_center_id = request.query_params.get("data_center", "").strip()
    room_id = request.query_params.get("server_room", "").strip()
    try:
        data_center_pk = int(data_center_id) if data_center_id else None
        room_pk = int(room_id) if room_id else None
    except (TypeError, ValueError):
        return Response({"detail": "数据中心或机房筛选无效"}, status=400)

    if data_center_pk is not None and not scoped(DataCenter.objects.all(), user=request.user).filter(
        pk=data_center_pk, is_active=True
    ).exists():
        return Response({"detail": "数据中心筛选无效"}, status=400)
    selected_room = None
    if room_pk is not None:
        selected_room = scoped(ServerRoom.objects.all(), user=request.user).select_related("data_center").filter(
            pk=room_pk, is_active=True, data_center__is_active=True
        ).first()
        if selected_room is None:
            return Response({"detail": "机房筛选无效"}, status=400)
        if data_center_pk is not None and selected_room.data_center_id != data_center_pk:
            return Response({"detail": "所选机房不属于当前数据中心"}, status=400)

    # Keep all rooms/racks for status totals, but use only active locations for
    # capacity and device aggregates. This prevents disabled infrastructure
    # from inflating U totals while preserving maintenance-page counts.
    rooms = scoped(ServerRoom.objects.all(), user=request.user).filter(data_center__is_active=True).select_related("data_center")
    if data_center_pk is not None:
        rooms = rooms.filter(data_center_id=data_center_pk)
    if room_pk is not None:
        rooms = rooms.filter(pk=room_pk)
    all_racks = Rack.objects.filter(room__in=rooms)
    racks = all_racks.filter(
        is_active=True,
        room__is_active=True,
        room__data_center__is_active=True,
    ).select_related("room__data_center").prefetch_related("allocations", active_reservations_prefetch())
    room_ids = list(rooms.values_list("id", flat=True))
    rack_rows, totals = build_rack_capacity_rows(
        list(racks.order_by("room__data_center__name", "room__name", "code")),
        include_status=True,
    )
    room_rows = []
    for room in rooms.order_by("data_center__name", "name"):
        room_racks = [
            row for row in rack_rows if row["server_room_id"] == room.id
        ]
        room_rows.append({
            "id": room.id,
            "name": room.name,
            "data_center": room.data_center.name,
            "data_center_id": room.data_center_id,
            "racks_count": len(room_racks),
            "assets_count": sum(row["device_count"] for row in room_racks),
            "total_u": sum(row["total_u"] for row in room_racks),
            "used_u": sum(row["used_u"] for row in room_racks),
            "is_active": room.is_active,
        })

    data_centers = scoped(DataCenter.objects.all(), user=request.user).filter(is_active=True).order_by("name")
    if data_center_pk is not None:
        data_centers = data_centers.filter(pk=data_center_pk)
    elif room_pk is not None:
        # A room filter implicitly narrows the data-center summary as well.
        data_centers = data_centers.filter(pk=selected_room.data_center_id)
    data_center_rows = []
    for data_center in data_centers:
        center_rooms = [row for row in room_rows if row["data_center_id"] == data_center.id]
        total_u = sum(row["total_u"] for row in center_rooms)
        used_u = sum(row["used_u"] for row in center_rooms)
        data_center_rows.append({
            "id": data_center.id,
            "name": data_center.name,
            "rooms_count": len(center_rooms),
            "assets_count": sum(row["assets_count"] for row in center_rooms),
            "racks_count": sum(row["racks_count"] for row in center_rooms),
            "total_u": total_u,
            "used_u": used_u,
            "free_u": max(total_u - used_u, 0),
            "utilization": round(used_u / total_u * 100, 1) if total_u else 0,
            "is_active": data_center.is_active,
        })
    payload = {
        "rooms_total": len(room_ids),
        "rooms_in_use": sum(1 for room in room_rows if room["is_active"]),
        "rooms_disabled": ServerRoom.objects.filter(pk__in=room_ids, is_active=False).count(),
        "racks_total": all_racks.count(),
        "racks_in_use": all_racks.filter(
            is_active=True,
            status="in_use",
            room__is_active=True,
            room__data_center__is_active=True,
        ).count(),
        "total_u": totals["total_u"],
        "used_u": totals["used_u"],
        "free_u": max(totals["total_u"] - totals["used_u"], 0),
        "data_centers": data_center_rows,
        "rooms": room_rows,
        "racks": rack_rows,
    }
    from .reporting.capacity import redact_capacity
    return Response(redact_capacity(payload, restricted=not scope_for(request.user).full_department_access()))


def _rack_sheet_name(name, used):
    cleaned = re.sub(r"[\\/*?:\[\]]", "_", name or "未命名数据中心")[:31] or "未命名数据中心"
    candidate, suffix = cleaned, 1
    while candidate in used:
        suffix_text = f"_{suffix}"
        candidate = f"{cleaned[:31 - len(suffix_text)]}{suffix_text}"
        suffix += 1
    used.add(candidate)
    return candidate


def _rack_prefix(code):
    match = re.search(r"\d", code or "")
    return (code[:match.start()] if match else code or "未分组").rstrip("-_ ") or "未分组"


def _rack_sort_key(rack):
    match = re.search(r"(\d+)(?!.*\d)", rack.code or "")
    return (int(match.group(1)) if match else 0, rack.code or "")


def _rack_layout_export_limit_response(rack_count, total_u):
    if rack_count <= RACK_LAYOUT_EXPORT_MAX_RACKS and total_u <= RACK_LAYOUT_EXPORT_MAX_U_POSITIONS:
        return None

    return Response(
        {
            "code": "rack_layout_export_too_large",
            "detail": (
                f"机柜布局导出范围过大：包含 {rack_count} 个机柜、{total_u} 个 U 位；"
                f"当前同步导出最多支持 {RACK_LAYOUT_EXPORT_MAX_RACKS} 个机柜、"
                f"{RACK_LAYOUT_EXPORT_MAX_U_POSITIONS} 个 U 位，请缩小范围后重试。"
            ),
            "requested": {"racks": rack_count, "u_positions": total_u},
            "limits": {
                "racks": RACK_LAYOUT_EXPORT_MAX_RACKS,
                "u_positions": RACK_LAYOUT_EXPORT_MAX_U_POSITIONS,
            },
        },
        status=400,
    )


RACK_LAYOUT_UNIT_ROW_HEIGHT = 20
RACK_LAYOUT_SIDE_COLUMN_WIDTH = 7
RACK_LAYOUT_INFO_COLUMN_WIDTH = 32
RACK_LAYOUT_DEFAULT_DEVICE_FILL = "D9EAF7"


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="room__data_center",
            type=OpenApiTypes.INT,
            required=False,
            description="按现有 Rack 列表 API 的数据中心 ID 筛选导出范围。",
        ),
        OpenApiParameter(
            name="room",
            type=OpenApiTypes.INT,
            required=False,
            description="按现有 Rack 列表 API 的机房 ID 筛选导出范围。",
        ),
    ],
    responses=OpenApiTypes.BINARY,
)
@api_view(["GET"])
@permission_classes([CanExportRacks])
@scope_endpoint
def rack_layout_export(request):
    rack_queryset = Rack.objects.select_related("room__data_center").prefetch_related(
        active_reservations_prefetch(),
        "allocations__asset__asset_model__device_type",
        "allocations__asset__standalone_device_type",
    ).order_by("room__data_center__name", "code")
    spatial_params = QueryDict("", mutable=True)
    for parameter_name in ("room__data_center", "room"):
        values = request.query_params.getlist(parameter_name)
        if values:
            spatial_params.setlist(parameter_name, values)
    rack_queryset = DjangoFilterBackend().filter_queryset(
        SimpleNamespace(query_params=spatial_params),
        rack_queryset,
        RackViewSet(),
    )
    rack_queryset = scoped(rack_queryset, user=request.user)
    rack_count = rack_queryset.count()
    total_u = rack_queryset.aggregate(total_u=Coalesce(Sum("total_u"), 0))["total_u"] or 0
    limit_response = _rack_layout_export_limit_response(rack_count, total_u)
    if limit_response:
        return limit_response

    racks = list(rack_queryset)
    book = Workbook()
    book.remove(book.active)
    used_sheet_names = set()
    thin = Side(style="thin", color="B8C5D6")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    device_type_fills = {}
    grouped = {}
    for rack in racks:
        grouped.setdefault(rack.room.data_center.name, []).append(rack)

    for data_center_name, data_center_racks in grouped.items():
        sheet = book.create_sheet(_rack_sheet_name(data_center_name, used_sheet_names))
        sheet.sheet_view.showGridLines = False
        sheet["A1"] = f"数据中心：{data_center_name}"
        sheet["A1"].font = Font(size=14, bold=True, color="17365D")
        sheet.freeze_panes = "A5"
        row_cursor = 3
        by_prefix = {}
        for rack in data_center_racks:
            by_prefix.setdefault(_rack_prefix(rack.code), []).append(rack)
        for prefix, prefix_racks in sorted(by_prefix.items(), key=lambda item: item[0]):
            prefix_racks.sort(key=_rack_sort_key)
            rack_width, gap = 3, 2
            group_start = 1
            group_end = group_start + len(prefix_racks) * (rack_width + gap) - gap - 1
            sheet.merge_cells(start_row=row_cursor, start_column=group_start, end_row=row_cursor, end_column=group_end)
            group_cell = sheet.cell(row_cursor, group_start, _excel_value(f"{prefix} 组"))
            group_cell.font = Font(bold=True, color="FFFFFF")
            group_cell.fill = PatternFill("solid", fgColor="1F4E78")
            group_cell.alignment = Alignment(horizontal="center")
            row_cursor += 1
            rack_top = row_cursor
            max_u = max((rack.total_u for rack in prefix_racks), default=45)
            for index, rack in enumerate(prefix_racks):
                start_col = group_start + index * (rack_width + gap)
                end_col = start_col + rack_width - 1
                sheet.merge_cells(start_row=rack_top, start_column=start_col, end_row=rack_top, end_column=end_col)
                header = sheet.cell(rack_top, start_col, f"机柜 {rack.code}")
                header.font = Font(bold=True, color="FFFFFF")
                header.fill = PatternFill("solid", fgColor="4472C4")
                header.alignment = Alignment(horizontal="center")
                sheet.merge_cells(start_row=rack_top + 1, start_column=start_col, end_row=rack_top + 1, end_column=end_col)
                occupancy_restricted = not scope_for(request.user).full_department_access(center_id=rack.room.data_center_id)
                holds = active_rack_reservations(rack)
                effective_used_u = rack_effective_used_u(list(rack.allocations.all()), rack.total_u, reservations=holds)
                meta_text = f"{rack.room.name} | {rack.total_u} U | 占用信息：无权限" if occupancy_restricted else f"{rack.room.name} | {rack.total_u} U | 已用 {effective_used_u} U（预留 {sum(row.units for row in holds)} U） | 可用 {rack.total_u - effective_used_u} U"
                meta = sheet.cell(rack_top + 1, start_col, _excel_value(meta_text))
                meta.font = Font(size=9, color="44546A")
                meta.alignment = Alignment(horizontal="center")
                sheet.column_dimensions[get_column_letter(start_col)].width = RACK_LAYOUT_SIDE_COLUMN_WIDTH
                sheet.column_dimensions[get_column_letter(start_col + 1)].width = RACK_LAYOUT_INFO_COLUMN_WIDTH
                sheet.column_dimensions[get_column_letter(end_col)].width = RACK_LAYOUT_SIDE_COLUMN_WIDTH
                for col in range(start_col, end_col + 1):
                    sheet.cell(rack_top + 2, col).border = border
                sheet.cell(rack_top + 2, start_col, "U").alignment = Alignment(horizontal="center")
                sheet.cell(rack_top + 2, start_col + 1, "设备信息").alignment = Alignment(horizontal="center")
                sheet.cell(rack_top + 2, end_col, "U").alignment = Alignment(horizontal="center")
                unit_start_row = rack_top + 3
                for row in range(unit_start_row, unit_start_row + max_u):
                    sheet.row_dimensions[row].height = RACK_LAYOUT_UNIT_ROW_HEIGHT
                for offset in range(rack.total_u):
                    row = unit_start_row + offset
                    u = rack.total_u - offset
                    sheet.cell(row, start_col, u)
                    sheet.cell(row, end_col, u)
                    for col in range(start_col, end_col + 1):
                        cell = sheet.cell(row, col)
                        cell.border = border
                        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                if occupancy_restricted:
                    for offset in range(rack.total_u):
                        sheet.cell(unit_start_row + offset, start_col + 1, "无权限")
                    continue
                ordered_allocations = sorted(rack.allocations.all(), key=lambda allocation: (allocation.start_u, allocation.end_u))
                for span in rack_position_ranges(ordered_allocations, rack.total_u, reservations=holds)["gap_ranges"]:
                    gap_row = rack_top + 3 + (rack.total_u - span["start_u"])
                    for col in range(start_col + 1, end_col):
                        gap_cell = sheet.cell(gap_row, col)
                        gap_cell.fill = PatternFill("solid", fgColor="AEB8C8")
                        gap_cell.font = Font(size=9, color="69778C", italic=True)
                for hold in holds:
                    top = unit_start_row + rack.total_u - hold.end_u
                    bottom = unit_start_row + rack.total_u - hold.start_u
                    for row in range(top, bottom + 1):
                        sheet.cell(row, start_col + 1).fill = PatternFill("solid", fgColor="FFF1CC")
                    if top != bottom:
                        sheet.merge_cells(start_row=top, start_column=start_col + 1, end_row=bottom, end_column=start_col + 1)
                    cell = sheet.cell(top, start_col + 1, _excel_value(f"预留：{hold.purpose}"))
                    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                for allocation in rack.allocations.all():
                    top_row = rack_top + 3 + (rack.total_u - allocation.end_u)
                    bottom_row = rack_top + 3 + (rack.total_u - allocation.start_u)
                    asset = allocation.asset
                    asset_name = (asset.name or "").strip()
                    asset_model = (asset.resolved_model_name or "").strip()
                    text = "\n".join(filter(None, [asset_name, asset_model]))
                    device_type_color = str(getattr(asset.device_type, "color", "") or "").strip().lstrip("#").upper()
                    if not re.fullmatch(r"[0-9A-F]{6}", device_type_color):
                        device_type_color = RACK_LAYOUT_DEFAULT_DEVICE_FILL
                    device_fill = device_type_fills.setdefault(
                        device_type_color,
                        PatternFill("solid", fgColor=device_type_color),
                    )
                    for row in range(top_row, bottom_row + 1):
                        for col in range(start_col + 1, end_col):
                            sheet.cell(row, col).fill = device_fill
                    if top_row != bottom_row:
                        sheet.merge_cells(start_row=top_row, start_column=start_col + 1, end_row=bottom_row, end_column=end_col - 1)
                    cell = sheet.cell(top_row, start_col + 1, _excel_value(text))
                    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                    cell.font = Font(size=9, bold=True)
            row_cursor = rack_top + 3 + max_u + 2
    if not racks:
        book.create_sheet("无机柜数据")["A1"] = "暂无机柜数据"
    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = f'attachment; filename="infrix-rack-layout-{system_localdate().isoformat()}.xlsx"'
    book.save(response)
    return response
