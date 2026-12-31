from .reference_rules import _default_references_option, _validate_default_value
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from collections import Counter
from collections.abc import Mapping
from django.db.models import Count, Q, Sum
from django.utils import timezone as django_timezone
from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from rest_framework.exceptions import APIException, ValidationError as DRFValidationError
from django.contrib.auth.models import User
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from datetime import date, datetime
from decimal import Decimal
from typing import Any
import json
import re
from .asset_retention import active_asset_for_update
from .models import AssetModel, AuditLog, Asset, AssetAssignmentEvent, AssetCustomValue, AssetDisposal, AssetNetworkAddress, AssetTag, Attachment, CustomField, CustomFieldOption, CustomFieldSet, CustomFieldSetItem, DataCenter, Department, DeviceType, DirectoryIdentity, FaultEvent, InventoryItem, InventoryTask, MaintenanceContract, Manufacturer, NotificationDelivery, Person, PersonalAccessToken, ProcurementRecord, Rack, RackUnitAllocation, RepairPartUsage, RepairRecord, ServerRoom, ServiceContract, ServiceContractAsset, ServiceContractAttachment, SoftwareLicense, SparePart, SparePartCategory, SpareStock, SpareStockTransaction, Supplier, SystemSetting, Tag, UserSecurityProfile, ASSET_NO_RESET_POLICY_CHOICES, DEFAULT_ASSET_STATUS_CHOICES, SERVICE_CONTRACT_STATUS_CHOICES, SUPPLIER_TYPE_CHOICES, SYSTEM_CURRENCY_CHOICES, SYSTEM_DATE_FORMAT_CHOICES, SYSTEM_LOCALE_CHOICES, SMTP_SECURITY_MODE_CHOICES, TWO_FACTOR_POLICY_CHOICES, WEBHOOK_ALERT_KIND_VALUES, WEBHOOK_PROVIDER_CHOICES
from .inventory_writes import inventory_task_can_delete, validate_inventory_resolution_request
from .fieldsets import (
    fieldset_items_queryset,
    raise_if_fieldset_conflicts,
    replace_fieldset_items,
    resolve_effective_field_items,
    resolve_fieldset,
    validate_fieldset_items,
)
from .depreciation import calculate_asset_depreciation
from .enum_contracts import (
    INVENTORY_ITEM_STATUS_LABELS,
    INVENTORY_RESOLUTION_ACTION_LABELS,
    INVENTORY_RESOLUTION_STATUS_LABELS,
    RACK_STATUS_LABELS,
    RACK_STATUS_VALUES,
    REPAIR_PART_USAGE_SOURCE_LABELS,
    REPAIR_PART_USAGE_SOURCE_VALUES,
    SPARE_UNIT_LABELS,
    STOCK_OPERATION_TYPE_LABELS,
)
from .license_status import LICENSE_STATUS_LABELS, license_status_value
from .models import RackUnitReservation
from .resource_revision import ResourceRevisionSerializerMixin
from .reporting.capacity import rack_effective_used_u
from .physical_location import RoomReparentBlocked, lock_inventory_scope, lock_asset_location, update_rack, update_server_room
from .custom_fields import validate_custom_field_value
from .custom_fields import normalize_validation_config as _normalize_validation_config
from .attachment_security import validate_attachment_file
from .attachment_storage import cleanup_attachment_file
from .lifecycle import allowed_asset_status_values
from .organization_access import (
    ROLE_AUDITOR,
    assign_role,
    read_authorization_snapshot,
    role_codes,
)
from .ldap_auth import AUTH_SOURCE_LDAP, AUTH_SOURCE_LOCAL, is_directory_managed
from .ldap_configuration import DIRECTORY_TYPE_CHOICES, SECURITY_MODE_CHOICES
from .system_settings import (
    get_local_auth_policy,
    system_setting_definitions,
    validate_local_password,
)
from .runtime_clock import system_localdate, system_timezone


class SystemDateTimeInputField(serializers.DateTimeField):
    """Interpret timezone-less client datetimes in the deployment timezone."""

    def to_internal_value(self, value):
        parsed = parse_datetime(value) if isinstance(value, str) else value
        if isinstance(value, str) and parsed is None:
            return super().to_internal_value(value)
        if isinstance(parsed, datetime) and django_timezone.is_naive(parsed):
            parsed = django_timezone.make_aware(parsed, system_timezone())
        return super().to_internal_value(parsed)


from .asset_configuration import CustomFieldConflictAPIException


class DataScopeBoundarySerializer(serializers.Serializer):
    read_data_centers = serializers.PrimaryKeyRelatedField(many=True, queryset=DataCenter.objects.all(), required=False, default=list)
    write_data_centers = serializers.PrimaryKeyRelatedField(many=True, queryset=DataCenter.objects.all(), required=False, default=list)
    unlocated_read = serializers.BooleanField(required=False, default=False)
    unlocated_write = serializers.BooleanField(required=False, default=False)
    read_departments = serializers.PrimaryKeyRelatedField(many=True, queryset=Department.objects.all(), required=False, default=list)
    write_departments = serializers.PrimaryKeyRelatedField(many=True, queryset=Department.objects.all(), required=False, default=list)
    all_departments_read = serializers.BooleanField(required=False, default=False)
    all_departments_write = serializers.BooleanField(required=False, default=False)
    unowned_read = serializers.BooleanField(required=False, default=False)
    unowned_write = serializers.BooleanField(required=False, default=False)


class DataScopeRuleSerializer(DataScopeBoundarySerializer):
    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(required=False, default="", allow_blank=True, max_length=80)

    def to_internal_value(self, data):
        if isinstance(data, dict) and {"global_read", "global_write", "global_stock_metrics"}.intersection(data):
            raise serializers.ValidationError("全局授权只能在账号级配置，不能放在局部规则中")
        return super().to_internal_value(data)


class DataScopeSerializer(DataScopeBoundarySerializer):
    global_read = serializers.BooleanField(required=False, default=False)
    global_write = serializers.BooleanField(required=False, default=False)
    global_stock_metrics = serializers.BooleanField(required=False, default=False)
    rules = DataScopeRuleSerializer(many=True, required=False, default=list, max_length=20)
    revision = serializers.IntegerField(read_only=True)


class RoleDefinitionSerializer(serializers.Serializer):
    code = serializers.CharField(read_only=True)
    name = serializers.CharField(read_only=True)
    description = serializers.CharField(read_only=True)
    capabilities = serializers.ListField(child=serializers.CharField(), read_only=True)
    user_count = serializers.IntegerField(read_only=True)


class RoleListResponseSerializer(serializers.Serializer):
    results = RoleDefinitionSerializer(many=True, read_only=True)


class UserSerializer(serializers.ModelSerializer):
    revision = serializers.SerializerMethodField()
    display_name = serializers.SerializerMethodField()
    password = serializers.CharField(
        write_only=True,
        required=False,
    )
    role_code = serializers.ChoiceField(
        choices=list(role_codes()), required=False, write_only=True
    )
    normalize_roles = serializers.BooleanField(required=False, write_only=True, default=False)
    roles = serializers.SerializerMethodField()
    primary_role_code = serializers.SerializerMethodField()
    role_anomaly = serializers.SerializerMethodField()
    auth_source = serializers.SerializerMethodField()
    directory_provider = serializers.SerializerMethodField()
    directory_login_identifier = serializers.SerializerMethodField()
    directory_last_seen_at = serializers.SerializerMethodField()
    person = serializers.SerializerMethodField()
    person_id = serializers.PrimaryKeyRelatedField(
        source="person",
        queryset=Person.objects.filter(account__isnull=True, is_active=True),
        required=False,
        allow_null=True,
        write_only=True,
    )

    def get_display_name(self, obj) -> str:
        return obj.get_full_name() or obj.username

    def get_revision(self, obj) -> int:
        try:
            return obj.security_profile.administration_revision
        except UserSecurityProfile.DoesNotExist:
            return 1

    def get_roles(self, obj) -> list[dict[str, str]]:
        return [role.as_dict() for role in read_authorization_snapshot(obj).roles]

    def get_primary_role_code(self, obj) -> str | None:
        return read_authorization_snapshot(obj).primary_role_code

    def get_role_anomaly(self, obj) -> str | None:
        return "multiple" if len(read_authorization_snapshot(obj).role_codes) > 1 else None

    def _actor(self):
        request = self.context.get("request")
        return getattr(request, "user", None)

    @staticmethod
    def _directory_identity(obj) -> DirectoryIdentity | None:
        try:
            return obj.directory_identity
        except DirectoryIdentity.DoesNotExist:
            return None

    def get_auth_source(self, obj) -> str:
        return AUTH_SOURCE_LDAP if self._directory_identity(obj) is not None else AUTH_SOURCE_LOCAL

    def get_directory_provider(self, obj) -> str | None:
        identity = self._directory_identity(obj)
        return identity.provider if identity is not None else None

    def get_directory_login_identifier(self, obj) -> str | None:
        identity = self._directory_identity(obj)
        return identity.current_login_identifier if identity is not None else None

    def get_directory_last_seen_at(self, obj) -> datetime | None:
        identity = self._directory_identity(obj)
        return identity.last_seen_at if identity is not None else None

    def get_person(self, obj) -> dict[str, Any] | None:
        person = getattr(obj, "person", None)
        if person is None:
            return None
        return {
            "id": person.pk,
            "name": person.name,
            "employee_no": person.employee_no,
            "department": person.department_id,
            "department_name": person.department.name if person.department_id and person.department else None,
        }

    def get_extra_kwargs(self):
        extra_kwargs = super().get_extra_kwargs()
        if self.instance is not None:
            extra_kwargs["username"] = {"read_only": True}
        return extra_kwargs

    def validate_first_name(self, value):
        return value.strip()

    def validate_last_name(self, value):
        return value.strip()

    def validate_email(self, value):
        return value.strip()

    def validate(self, attrs):
        from .identity_rules import validate_account_attributes
        return validate_account_attributes(attrs, instance=self.instance)

    def create(self, validated_data):
        from .identity_writes import create_account_fields
        return create_account_fields(validated_data, request=self.context.get("request"), record_audit=self.context.get("identity_write_audit", False))

    def update(self, instance, validated_data):
        from .identity_writes import update_account_fields
        return update_account_fields(instance, validated_data, request=self.context.get("request"), record_audit=self.context.get("identity_write_audit", False), batch_operation_id=self.context.get("batch_operation_id"))

    class Meta:
        model = User
        fields = ["id", "revision", "username", "display_name", "first_name", "last_name", "email", "is_active", "is_staff", "is_superuser", "role_code", "normalize_roles", "roles", "primary_role_code", "role_anomaly", "auth_source", "directory_provider", "directory_login_identifier", "directory_last_seen_at", "person", "person_id", "password", "last_login", "date_joined"]
        read_only_fields = ["id", "display_name", "is_staff", "is_superuser", "roles", "primary_role_code", "role_anomaly", "last_login", "date_joined"]


class CurrentUserProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150, trim_whitespace=True)
    last_name = serializers.CharField(required=False, allow_blank=True, max_length=150, trim_whitespace=True)
    email = serializers.EmailField(required=False, allow_blank=True, max_length=254, trim_whitespace=True)
    locale = serializers.ChoiceField(
        choices=UserSecurityProfile.LOCALE_CHOICES,
        required=False,
    )


class ApiTokenCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=80, trim_whitespace=True)
    expires_at = serializers.DateField(required=False, allow_null=True)

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("API Token 名称不能为空")
        return value

    def validate_expires_at(self, value):
        if value is not None and value <= system_localdate():
            raise serializers.ValidationError("API Token 到期日必须晚于今天")
        return value


class ApiTokenSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()

    def get_status(self, obj) -> str:
        from .auth_security import token_is_expired

        if obj.revoked_at is not None:
            return "revoked"
        if token_is_expired(obj):
            return "expired"
        profile = self.context.get("required_two_factor_profile")
        if profile is not None:
            from .account_policy import token_matches_two_factor_enrollment
            if not token_matches_two_factor_enrollment(obj, profile):
                return "renewal_required"
        return "active"

    class Meta:
        model = PersonalAccessToken
        fields = [
            "id", "name", "token_prefix", "expires_at", "last_used_at", "revoked_at",
            "status", "created_at",
        ]
        read_only_fields = fields


class TwoFactorCodeSerializer(serializers.Serializer):
    code = serializers.RegexField(regex=r"^\d{6}$", max_length=6, min_length=6)


class TwoFactorDisableSerializer(TwoFactorCodeSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class BackupConfirmationSerializer(serializers.Serializer):
    confirmation = serializers.CharField(required=True, trim_whitespace=False)


class AdminPasswordResetSerializer(serializers.Serializer):
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "两次输入的密码不一致"})
        try:
            validate_local_password(attrs["new_password"], user=self.context.get("user"))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"new_password": list(exc.messages)})
        return attrs


class SystemResetSerializer(serializers.Serializer):
    confirmation = serializers.CharField(
        required=True,
        allow_blank=False,
        trim_whitespace=False,
        write_only=True,
    )

class _StrictSettingsSerializer(serializers.Serializer):
    """Reject fields outside the explicit settings interface."""

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        unknown = sorted(set(data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({key: "该系统设置字段不受支持" for key in unknown})
        return super().to_internal_value(data)


class SystemSettingsGeneralSerializer(_StrictSettingsSerializer):
    default_page_size = serializers.IntegerField(read_only=True)
    default_asset_status = serializers.CharField(read_only=True)
    default_locale = serializers.CharField(read_only=True)
    date_format = serializers.CharField(read_only=True)
    currency = serializers.CharField(read_only=True)
    asset_no_auto_enabled = serializers.BooleanField(read_only=True)
    asset_no_prefix = serializers.CharField(read_only=True, allow_blank=True)
    asset_no_pattern = serializers.CharField(read_only=True, allow_blank=True)
    asset_no_seq_digits = serializers.IntegerField(read_only=True)
    asset_no_next_seq = serializers.IntegerField(read_only=True)
    asset_no_reset_policy = serializers.CharField(read_only=True)
    default_depreciation_years = serializers.IntegerField(read_only=True)
    default_residual_rate = serializers.IntegerField(read_only=True)
    default_rack_total_u = serializers.IntegerField(read_only=True)


class SystemSettingsSecuritySerializer(_StrictSettingsSerializer):
    password_min_length = serializers.IntegerField(read_only=True)
    password_expiry_days = serializers.IntegerField(read_only=True)
    login_max_attempts = serializers.IntegerField(read_only=True)
    login_window_seconds = serializers.IntegerField(read_only=True)
    login_lock_seconds = serializers.IntegerField(read_only=True)
    password_require_complexity = serializers.BooleanField(read_only=True)
    two_factor_policy = serializers.CharField(read_only=True)
    session_idle_timeout_minutes = serializers.IntegerField(read_only=True)


class SystemSettingsSmtpSerializer(_StrictSettingsSerializer):
    enabled = serializers.BooleanField(read_only=True)
    host = serializers.CharField(read_only=True, allow_blank=True)
    port = serializers.IntegerField(read_only=True)
    security_mode = serializers.CharField(read_only=True)
    username = serializers.CharField(read_only=True, allow_blank=True)
    from_email = serializers.CharField(read_only=True, allow_blank=True)
    from_name = serializers.CharField(read_only=True, allow_blank=True)
    timeout = serializers.IntegerField(read_only=True)
    allow_insecure_tls = serializers.BooleanField(read_only=True)
    password_configured = serializers.BooleanField(read_only=True)


class SystemSettingsInAppNotificationSerializer(_StrictSettingsSerializer):
    notify_maintenance = serializers.BooleanField(read_only=True)
    maintenance_expiry_days = serializers.IntegerField(read_only=True)
    notify_license_expiry = serializers.BooleanField(read_only=True)
    license_expiry_days = serializers.IntegerField(read_only=True)
    notify_open_faults = serializers.BooleanField(read_only=True)
    notify_overdue_inventory = serializers.BooleanField(read_only=True)
    notify_low_spare_stock = serializers.BooleanField(read_only=True)


class SystemSettingsEmailDigestSerializer(_StrictSettingsSerializer):
    email_digest_enabled = serializers.BooleanField(read_only=True)
    email_digest_people = serializers.ListField(child=serializers.IntegerField(), read_only=True)
    email_digest_recipients = serializers.ListField(child=serializers.EmailField(), read_only=True)
    application_url = serializers.CharField(read_only=True, allow_blank=True)


class SystemSettingsWebhookSerializer(_StrictSettingsSerializer):
    enabled = serializers.BooleanField(read_only=True)
    provider = serializers.CharField(read_only=True)
    timeout = serializers.IntegerField(read_only=True)
    realtime_fault = serializers.BooleanField(read_only=True)
    alert_kinds = serializers.ListField(child=serializers.CharField(), read_only=True)
    url_configured = serializers.BooleanField(read_only=True)
    secret_configured = serializers.BooleanField(read_only=True)


class SystemSettingsNotificationsSerializer(_StrictSettingsSerializer):
    in_app = SystemSettingsInAppNotificationSerializer(read_only=True)
    email_digest = SystemSettingsEmailDigestSerializer(read_only=True)
    webhook = SystemSettingsWebhookSerializer(read_only=True)


class SystemSettingsRuntimeSerializer(_StrictSettingsSerializer):
    timezone = serializers.CharField(read_only=True)


@extend_schema_serializer(deprecate_fields=["definitions"])
class SystemSettingsSnapshotSerializer(serializers.Serializer):
    """Serialize the grouped, secret-safe system-settings snapshot."""

    schema_version = serializers.IntegerField(read_only=True)
    revision = serializers.IntegerField(read_only=True)
    general = SystemSettingsGeneralSerializer(read_only=True)
    security = SystemSettingsSecuritySerializer(read_only=True)
    smtp = SystemSettingsSmtpSerializer(read_only=True)
    notifications = SystemSettingsNotificationsSerializer(read_only=True)
    runtime = SystemSettingsRuntimeSerializer(read_only=True)
    definitions = serializers.SerializerMethodField()

    @extend_schema_field(serializers.ListField(child=serializers.DictField()))
    def get_definitions(self, _obj):
        return system_setting_definitions()


class SystemSettingsGeneralPatchSerializer(_StrictSettingsSerializer):
    default_page_size = serializers.ChoiceField(choices=SystemSetting.PAGE_SIZE_CHOICES, required=False)
    default_asset_status = serializers.ChoiceField(choices=DEFAULT_ASSET_STATUS_CHOICES, required=False)
    default_locale = serializers.ChoiceField(choices=SYSTEM_LOCALE_CHOICES, required=False)
    date_format = serializers.ChoiceField(choices=SYSTEM_DATE_FORMAT_CHOICES, required=False)
    currency = serializers.ChoiceField(choices=SYSTEM_CURRENCY_CHOICES, required=False)
    asset_no_auto_enabled = serializers.BooleanField(required=False)
    asset_no_prefix = serializers.CharField(required=False, allow_blank=True, max_length=24)
    asset_no_pattern = serializers.CharField(required=False, allow_blank=True, max_length=80)
    asset_no_seq_digits = serializers.IntegerField(required=False, min_value=2, max_value=8)
    asset_no_next_seq = serializers.IntegerField(required=False, min_value=1, max_value=99999999)
    asset_no_reset_policy = serializers.ChoiceField(choices=ASSET_NO_RESET_POLICY_CHOICES, required=False)
    default_depreciation_years = serializers.IntegerField(required=False, min_value=1, max_value=50)
    default_residual_rate = serializers.IntegerField(required=False, min_value=0, max_value=50)
    default_rack_total_u = serializers.IntegerField(required=False, min_value=1, max_value=60)


class SystemSettingsSecurityPatchSerializer(_StrictSettingsSerializer):
    password_min_length = serializers.IntegerField(required=False, min_value=8, max_value=128)
    password_expiry_days = serializers.IntegerField(required=False, min_value=0, max_value=3650)
    login_max_attempts = serializers.IntegerField(required=False, min_value=1, max_value=100)
    login_window_seconds = serializers.IntegerField(required=False, min_value=1, max_value=86400)
    login_lock_seconds = serializers.IntegerField(required=False, min_value=1, max_value=86400)
    password_require_complexity = serializers.BooleanField(required=False)
    two_factor_policy = serializers.ChoiceField(choices=TWO_FACTOR_POLICY_CHOICES, required=False)
    session_idle_timeout_minutes = serializers.IntegerField(required=False, min_value=0, max_value=1440)


class SystemSettingsSmtpPatchSerializer(_StrictSettingsSerializer):
    enabled = serializers.BooleanField(required=False)
    host = serializers.CharField(required=False, allow_blank=True, max_length=255)
    port = serializers.IntegerField(required=False, min_value=1, max_value=65535)
    security_mode = serializers.ChoiceField(choices=SMTP_SECURITY_MODE_CHOICES, required=False)
    username = serializers.CharField(required=False, allow_blank=True, max_length=255)
    password = serializers.CharField(required=False, allow_blank=True, trim_whitespace=False, write_only=True)
    from_email = serializers.EmailField(required=False, allow_blank=True, max_length=254)
    from_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    timeout = serializers.IntegerField(required=False, min_value=1, max_value=120)
    allow_insecure_tls = serializers.BooleanField(required=False)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        header_errors = {
            key: "该字段不能包含换行符"
            for key in ("host", "username", "from_email", "from_name")
            if key in attrs and any(char in str(attrs[key]) for char in ("\r", "\n"))
        }
        if header_errors:
            raise serializers.ValidationError(header_errors)
        if "host" in attrs:
            host = str(attrs["host"] or "").strip()
            if host and ("://" in host or any(char.isspace() for char in host)):
                raise serializers.ValidationError({"host": "请输入主机名或 IP，不要包含协议前缀或空格"})
        return attrs


class SystemSettingsInAppNotificationPatchSerializer(_StrictSettingsSerializer):
    notify_maintenance = serializers.BooleanField(required=False)
    maintenance_expiry_days = serializers.IntegerField(required=False, min_value=0, max_value=3650)
    notify_license_expiry = serializers.BooleanField(required=False)
    license_expiry_days = serializers.IntegerField(required=False, min_value=0, max_value=3650)
    notify_open_faults = serializers.BooleanField(required=False)
    notify_overdue_inventory = serializers.BooleanField(required=False)
    notify_low_spare_stock = serializers.BooleanField(required=False)


class SystemSettingsEmailDigestPatchSerializer(_StrictSettingsSerializer):
    email_digest_enabled = serializers.BooleanField(required=False)
    email_digest_people = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        max_length=20,
        required=False,
        allow_empty=True,
    )
    email_digest_recipients = serializers.ListField(
        child=serializers.EmailField(max_length=254),
        max_length=20,
        required=False,
        allow_empty=True,
    )
    application_url = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def validate_email_digest_people(self, value):
        ids = list(dict.fromkeys(value))
        people = {
            person.pk: person
            for person in Person.objects.select_related("account").filter(pk__in=ids)
        }
        missing = [str(person_id) for person_id in ids if person_id not in people]
        if missing:
            raise serializers.ValidationError(f"选择的人员不存在：{', '.join(missing)}")
        unavailable = [
            people[person_id].name
            for person_id in ids
            if not people[person_id].is_active or not people[person_id].notification_email()
        ]
        if unavailable:
            raise serializers.ValidationError(f"以下人员未启用或未配置邮箱：{', '.join(unavailable)}")
        return ids

    def validate_email_digest_recipients(self, value):
        return list(dict.fromkeys(address.strip().lower() for address in value))

    def validate_application_url(self, value):
        from urllib.parse import urlsplit
        parsed = urlsplit(value)
        if value and (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
        ):
            raise serializers.ValidationError("请输入不含账号、查询参数或片段的 HTTPS 应用地址")
        return value.rstrip("/")


class SystemSettingsWebhookPatchSerializer(_StrictSettingsSerializer):
    enabled = serializers.BooleanField(required=False)
    provider = serializers.ChoiceField(choices=WEBHOOK_PROVIDER_CHOICES, required=False)
    timeout = serializers.IntegerField(required=False, min_value=3, max_value=30)
    realtime_fault = serializers.BooleanField(required=False)
    alert_kinds = serializers.ListField(
        child=serializers.ChoiceField(choices=[(item, item) for item in WEBHOOK_ALERT_KIND_VALUES]),
        required=False,
        allow_empty=True,
    )
    url = serializers.CharField(required=False, allow_blank=True, max_length=1000, trim_whitespace=False, write_only=True)
    secret = serializers.CharField(required=False, allow_blank=True, max_length=256, trim_whitespace=False, write_only=True)
    clear_url = serializers.BooleanField(required=False, default=False, write_only=True)
    clear_secret = serializers.BooleanField(required=False, default=False, write_only=True)

    def validate_alert_kinds(self, value):
        return list(dict.fromkeys(value))


class SystemSettingsNotificationsPatchSerializer(_StrictSettingsSerializer):
    in_app = SystemSettingsInAppNotificationPatchSerializer(required=False)
    email_digest = SystemSettingsEmailDigestPatchSerializer(required=False)
    webhook = SystemSettingsWebhookPatchSerializer(required=False)


class SystemSettingsPatchSerializer(_StrictSettingsSerializer):
    """Validate the grouped PATCH shape before the locked write interface."""

    general = SystemSettingsGeneralPatchSerializer(required=False)
    security = SystemSettingsSecurityPatchSerializer(required=False)
    smtp = SystemSettingsSmtpPatchSerializer(required=False)
    notifications = SystemSettingsNotificationsPatchSerializer(required=False)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if not attrs:
            raise serializers.ValidationError("至少提交一个系统设置分组")
        return attrs


class SmtpTestEmailSerializer(serializers.Serializer):
    recipient = serializers.EmailField(required=True, max_length=254)


class LdapConfigurationUpdateSerializer(serializers.Serializer):
    """Write-only update contract for the singleton directory configuration."""

    enabled = serializers.BooleanField(required=False)
    directory_type = serializers.ChoiceField(choices=DIRECTORY_TYPE_CHOICES, required=False)
    primary_host = serializers.CharField(required=False, allow_blank=True, max_length=255)
    primary_port = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=65535)
    secondary_host = serializers.CharField(required=False, allow_blank=True, max_length=255)
    secondary_port = serializers.IntegerField(required=False, allow_null=True, min_value=1, max_value=65535)
    base_dn = serializers.CharField(required=False, allow_blank=True, max_length=255)
    bind_dn = serializers.CharField(required=False, allow_blank=True, max_length=255)
    bind_password = serializers.CharField(
        required=False,
        allow_blank=True,
        trim_whitespace=False,
        write_only=True,
    )
    security_mode = serializers.ChoiceField(choices=SECURITY_MODE_CHOICES, required=False)
    tls_server_name = serializers.CharField(required=False, allow_blank=True, max_length=255)
    ca_cert_file = serializers.CharField(required=False, allow_blank=True, max_length=500)
    user_search_base = serializers.CharField(required=False, allow_blank=True, max_length=255)
    user_login_attribute = serializers.CharField(required=False, allow_blank=True, max_length=80)
    user_filter = serializers.CharField(required=False, allow_blank=True, max_length=500)
    external_id_attribute = serializers.CharField(required=False, allow_blank=True, max_length=80)
    email_attribute = serializers.CharField(required=False, allow_blank=True, max_length=80)
    first_name_attribute = serializers.CharField(required=False, allow_blank=True, max_length=80)
    last_name_attribute = serializers.CharField(required=False, allow_blank=True, max_length=80)
    account_control_attribute = serializers.CharField(required=False, allow_blank=True, max_length=80)
    connect_timeout = serializers.IntegerField(required=False, min_value=1)
    operation_timeout = serializers.IntegerField(required=False, min_value=1)

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data.keys()) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({key: "该 LDAP 配置字段不受支持" for key in unknown})
        return attrs


class AssetBatchDeleteSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )

    def validate_ids(self, value):
        unique_ids = list(dict.fromkeys(value))
        if len(unique_ids) > 100:
            raise serializers.ValidationError("一次最多删除 100 项资产")
        return unique_ids


class AssetBatchDeleteResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    asset_no = serializers.CharField(allow_blank=True)
    success = serializers.BooleanField()
    code = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)


class AssetBatchDeleteResponseSerializer(serializers.Serializer):
    requested = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    results = AssetBatchDeleteResultSerializer(many=True)


class PersonTargetScopeMixin:
    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        if request is not None and "target_person" in fields:
            from .data_scope import scoped
            fields["target_person"].queryset = scoped(Person.objects.all(), user=request.user)
        return fields


class AssetBatchAssignmentSerializer(PersonTargetScopeMixin, serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    action = serializers.ChoiceField(choices=("assign", "transfer", "return"), required=True)
    target_person = serializers.PrimaryKeyRelatedField(
        queryset=Person.objects.all(),
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data.keys()) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({key: "该批量操作字段不受支持" for key in unknown})
        action = attrs.get("action")
        target_person = attrs.get("target_person")
        if action in {"assign", "transfer"} and target_person is None:
            raise serializers.ValidationError({"target_person": "请选择目标使用人"})
        if action == "return" and target_person is not None:
            raise serializers.ValidationError({"target_person": "批量归还不能指定目标使用人"})
        return attrs

    def validate_ids(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("资产 ID 不能重复")
        if len(value) > 100:
            raise serializers.ValidationError("一次最多处理 100 项资产")
        return value

    def validate_target_person(self, value):
        if value is not None and not value.is_active:
            raise serializers.ValidationError("停用人员不能被指定为使用人")
        return value


class PersonHandoffSerializer(PersonTargetScopeMixin, serializers.Serializer):
    action = serializers.ChoiceField(choices=("return", "transfer"), required=True)
    asset_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=False,
    )
    target_person = serializers.PrimaryKeyRelatedField(
        queryset=Person.objects.all(),
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)
    disable_person = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data.keys()) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({key: "该交接字段不受支持" for key in unknown})
        action = attrs.get("action")
        target_person = attrs.get("target_person")
        source_person = self.context.get("source_person")
        if action == "transfer":
            if target_person is None:
                raise serializers.ValidationError({"target_person": "请选择接任使用人"})
            if source_person is not None and target_person.pk == source_person.pk:
                raise serializers.ValidationError({"target_person": "接任使用人不能与当前人员相同"})
        elif target_person is not None:
            raise serializers.ValidationError({"target_person": "批量退库不能指定接任使用人"})
        return attrs

    def validate_asset_ids(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("资产 ID 不能重复")
        if len(value) > 100:
            raise serializers.ValidationError("一次最多交接 100 项资产")
        return value

    def validate_target_person(self, value):
        if value is not None and not value.is_active:
            raise serializers.ValidationError("停用人员不能被指定为接任使用人")
        return value


class AssetBatchAssignmentResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    asset_no = serializers.CharField(allow_blank=True)
    success = serializers.BooleanField()
    code = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)


class AssetBatchAssignmentResponseSerializer(serializers.Serializer):
    requested = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    results = AssetBatchAssignmentResultSerializer(many=True)


class PersonHandoffResponseSerializer(AssetBatchAssignmentResponseSerializer):
    remaining_asset_count = serializers.IntegerField()
    person_disabled = serializers.BooleanField()
    disable_blocked_reason = serializers.CharField(allow_blank=True)


class AssetBulkEditSerializer(serializers.Serializer):
    """Validate the explicit, deliberately small asset bulk-edit contract."""

    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    changes = serializers.JSONField()
    CHANGE_KEYS = {
        "status": {"enabled", "value"},
        "model": {"enabled", "mode", "asset_model", "device_type", "manufacturer", "model_text"},
        "location": {"enabled", "action", "data_center", "server_room", "rack", "start_u", "end_u"},
        "tags": {"enabled", "mode", "values"},
        "purpose": {"enabled", "action", "value"},
    }

    def validate_ids(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("资产 ID 不能重复")
        if len(value) > 100:
            raise serializers.ValidationError("一次最多编辑 100 项资产")
        return value

    @staticmethod
    def _positive_int(value, field):
        if isinstance(value, bool):
            raise serializers.ValidationError({field: "必须是正整数"})
        if isinstance(value, int):
            number = value
        elif isinstance(value, str) and value.strip().isdigit():
            number = int(value.strip())
        else:
            raise serializers.ValidationError({field: "必须是正整数"})
        if number <= 0:
            raise serializers.ValidationError({field: "必须是正整数"})
        return number

    def validate_changes(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("changes 必须是对象")
        unknown_changes = sorted(set(value) - set(self.CHANGE_KEYS))
        if unknown_changes:
            raise serializers.ValidationError({key: "该批量编辑字段不受支持" for key in unknown_changes})

        normalized = {}
        enabled_count = 0
        for name, raw_change in value.items():
            if not isinstance(raw_change, dict):
                raise serializers.ValidationError({name: "字段配置必须是对象"})
            unsupported = sorted(set(raw_change) - self.CHANGE_KEYS[name])
            if unsupported:
                raise serializers.ValidationError({name: f"不支持字段：{', '.join(unsupported)}"})
            enabled = raw_change.get("enabled", False)
            if not isinstance(enabled, bool):
                raise serializers.ValidationError({f"{name}.enabled": "必须是布尔值"})
            change = {"enabled": enabled}
            if not enabled:
                normalized[name] = change
                continue
            enabled_count += 1

            if name == "status":
                status_value = raw_change.get("value")
                if status_value not in {"in_use", "in_stock", "idle"}:
                    raise serializers.ValidationError({"status.value": "批量修改状态仅支持使用中、库存或闲置"})
                change["value"] = status_value
            elif name == "model":
                mode = raw_change.get("mode")
                if mode not in {"set", "clear"}:
                    raise serializers.ValidationError({"model.mode": "必须选择设置或清除标准型号"})
                change["mode"] = mode
                if mode == "set":
                    change["asset_model"] = self._positive_int(raw_change.get("asset_model"), "model.asset_model")
                else:
                    change["device_type"] = self._positive_int(raw_change.get("device_type"), "model.device_type")
                    for field in ("manufacturer",):
                        if raw_change.get(field) not in (None, "", 0):
                            change[field] = self._positive_int(raw_change[field], f"model.{field}")
                    model_text = raw_change.get("model_text", "")
                    if not isinstance(model_text, str):
                        raise serializers.ValidationError({"model.model_text": "必须是文本"})
                    if len(model_text) > 160:
                        raise serializers.ValidationError({"model.model_text": "不能超过 160 个字符"})
                    change["model_text"] = model_text.strip()
            elif name == "location":
                action = raw_change.get("action")
                if action not in {"set", "clear"}:
                    raise serializers.ValidationError({"location.action": "必须选择设置或清除位置"})
                change["action"] = action
                if action == "set":
                    for field in ("data_center", "server_room", "rack", "start_u", "end_u"):
                        change[field] = self._positive_int(raw_change.get(field), f"location.{field}")
            elif name == "tags":
                mode = raw_change.get("mode")
                if mode not in {"add", "remove", "replace"}:
                    raise serializers.ValidationError({"tags.mode": "必须选择添加、移除或替换"})
                values = raw_change.get("values", [])
                if not isinstance(values, list):
                    raise serializers.ValidationError({"tags.values": "必须是数组"})
                change["mode"] = mode
                change["values"] = list(dict.fromkeys(
                    self._positive_int(item, "tags.values") for item in values
                ))
            else:
                action = raw_change.get("action")
                if action not in {"set", "clear"}:
                    raise serializers.ValidationError({"purpose.action": "必须选择设置或清除用途"})
                change["action"] = action
                if action == "set":
                    purpose = raw_change.get("value", "")
                    if not isinstance(purpose, str):
                        raise serializers.ValidationError({"purpose.value": "必须是文本"})
                    if len(purpose) > 255:
                        raise serializers.ValidationError({"purpose.value": "不能超过 255 个字符"})
                    change["value"] = purpose.strip()
            normalized[name] = change

        if not enabled_count:
            raise serializers.ValidationError("至少选择一个要编辑的字段")
        return normalized

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data.keys()) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({key: "该批量编辑字段不受支持" for key in unknown})
        return attrs


class AssetBulkEditResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    asset_no = serializers.CharField(allow_blank=True)
    success = serializers.BooleanField()
    code = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)


class AssetBulkEditResponseSerializer(serializers.Serializer):
    requested = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    results = AssetBulkEditResultSerializer(many=True)


class AssetBatchMaintenanceRenewSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    mode = serializers.ChoiceField(choices=("extend_months", "fixed_date"), default="extend_months")
    extend_months = serializers.IntegerField(min_value=1, max_value=120, required=False, allow_null=True)
    expiry_date = serializers.DateField(required=False, allow_null=True)
    start_date = serializers.DateField(required=False, allow_null=True)
    provider = serializers.CharField(required=False, allow_blank=True, max_length=160)
    contract_no = serializers.CharField(required=False, allow_blank=True, max_length=100)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate_ids(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("资产 ID 不能重复")
        if len(value) > 100:
            raise serializers.ValidationError("一次最多续保 100 项资产")
        return value

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data.keys()) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({key: "该续保字段不受支持" for key in unknown})
        mode = attrs.get("mode", "extend_months")
        if mode == "extend_months":
            if not attrs.get("extend_months"):
                raise serializers.ValidationError({"extend_months": "请填写续保月数（1-120）"})
        else:
            if not attrs.get("expiry_date"):
                raise serializers.ValidationError({"expiry_date": "请选择统一续保到期日"})
            if attrs.get("start_date") and attrs["expiry_date"] < attrs["start_date"]:
                raise serializers.ValidationError({"expiry_date": "维保到期日不能早于开始日"})
        return attrs


class AssetBatchMaintenanceRenewResultSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    asset_no = serializers.CharField(allow_blank=True)
    success = serializers.BooleanField()
    expiry_date = serializers.DateField(allow_null=True)
    code = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)


class AssetBatchMaintenanceRenewResponseSerializer(serializers.Serializer):
    requested = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    results = AssetBatchMaintenanceRenewResultSerializer(many=True)


class AttachmentSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    asset = serializers.PrimaryKeyRelatedField(queryset=Asset.objects.all(), required=False)
    repair = serializers.PrimaryKeyRelatedField(queryset=RepairRecord.objects.select_related("fault__asset"), required=False, allow_null=True)
    file = serializers.FileField(write_only=True, required=False)
    category_label = serializers.SerializerMethodField()
    file_name = serializers.CharField(source="original_filename", read_only=True)
    uploaded_by_name = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    def get_category_label(self, obj) -> str:
        return obj.get_category_display()

    def get_uploaded_by_name(self, obj) -> str:
        if not obj.uploaded_by:
            return ""
        return obj.uploaded_by.get_full_name().strip() or obj.uploaded_by.username

    def get_download_url(self, obj) -> str:
        return f"/attachments/{obj.pk}/download/"

    def validate_file(self, value):
        metadata = validate_attachment_file(value)
        self._upload_metadata = metadata
        return value

    def validate(self, attrs):
        if not self.instance and "file" not in attrs:
            raise serializers.ValidationError({"file": "请选择要上传的文件"})
        if self.instance:
            if "asset" in self.initial_data or "repair" in self.initial_data:
                raise serializers.ValidationError("附件归属不能修改")
        asset = attrs.get("asset", self.instance.asset if self.instance else None)
        repair = attrs.get("repair", self.instance.repair if self.instance else None)
        if repair is not None:
            repair_asset = repair.fault.asset
            if asset is not None and asset.pk != repair_asset.pk:
                raise serializers.ValidationError({"repair": "维修记录不属于所选资产"})
            attrs["asset"] = repair_asset
            if attrs.get("category", getattr(self.instance, "category", Attachment.OTHER)) not in Attachment.REPAIR_CATEGORIES:
                raise serializers.ValidationError({"category": "维修附件只能使用照片、维修报告或其他分类"})
        elif asset is None:
            raise serializers.ValidationError({"asset": "必须指定资产或维修记录"})
        elif attrs.get("category", getattr(self.instance, "category", Attachment.OTHER)) == Attachment.MAINTENANCE_REPORT:
            raise serializers.ValidationError({"repair": "维修报告必须关联维修记录"})
        parent_asset = repair.fault.asset if repair is not None else asset
        if parent_asset.archived_at is not None:
            raise serializers.ValidationError({"code": "asset_archived", "detail": "已归档资产的附件只允许查看和下载"})
        if self.instance and "file" not in attrs and "category" not in attrs and "note" not in attrs:
            raise serializers.ValidationError("至少修改一个附件字段")
        return attrs

    def create(self, validated_data):
        uploaded_file = validated_data.pop("file")
        metadata = getattr(self, "_upload_metadata", None) or validate_attachment_file(uploaded_file)
        validated_data.update(metadata)
        instance = Attachment(**validated_data)
        storage = None
        stored_name = ""
        try:
            instance.file.save(uploaded_file.name, uploaded_file, save=False)
            storage = instance.file.storage
            stored_name = instance.file.name
            instance.save(force_insert=True)
        except Exception:
            cleanup_attachment_file(storage, stored_name)
            raise
        return instance

    def update(self, instance, validated_data):
        uploaded_file = validated_data.pop("file", None)
        if uploaded_file is not None:
            old_storage = instance.file.storage
            old_name = instance.file.name
            metadata = getattr(self, "_upload_metadata", None) or validate_attachment_file(uploaded_file)
            validated_data.update(metadata)
            new_storage = None
            new_name = ""
            try:
                instance.file.save(uploaded_file.name, uploaded_file, save=False)
                new_storage = instance.file.storage
                new_name = instance.file.name
                for key, value in validated_data.items():
                    setattr(instance, key, value)
                instance.save()
            except Exception:
                cleanup_attachment_file(new_storage, new_name, protected_name=old_name)
                raise
            transaction.on_commit(
                lambda old_storage=old_storage, old_name=old_name: old_storage.delete(old_name)
            )
            return instance
        return super().update(instance, validated_data)

    class Meta:
        model = Attachment
        fields = [
            "id",
            "asset",
            "repair",
            "category",
            "category_label",
            "file",
            "file_name",
            "content_type",
            "size",
            "note",
            "uploaded_by",
            "uploaded_by_name",
            "uploaded_at",
            "download_url",
        ]
        read_only_fields = [
            "id",
            "category_label",
            "file_name",
            "content_type",
            "size",
            "uploaded_by",
            "uploaded_by_name",
            "uploaded_at",
            "download_url",
        ]


class UserBatchStatusSerializer(serializers.Serializer):
    revisions = serializers.DictField(child=serializers.IntegerField(min_value=1), required=False, default=dict)
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    is_active = serializers.BooleanField(required=True)

    def validate_ids(self, value):
        unique_ids = list(dict.fromkeys(value))
        if len(unique_ids) > 100:
            raise serializers.ValidationError("一次最多更新 100 个用户")
        return unique_ids


class UserBatchStatusResultSerializer(serializers.Serializer):
    current_revision = serializers.IntegerField(required=False, allow_null=True)
    id = serializers.IntegerField()
    username = serializers.CharField(allow_blank=True)
    success = serializers.BooleanField()
    code = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)


class UserBatchStatusResponseSerializer(serializers.Serializer):
    requested = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    results = UserBatchStatusResultSerializer(many=True)


class InventoryInspectorSerializer(serializers.Serializer):
    """Schema-only representation for users who can perform an inventory."""

    id = serializers.IntegerField()
    username = serializers.CharField()
    display_name = serializers.CharField()


class AssetNetworkAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssetNetworkAddress
        fields = "__all__"


class BaseDictionarySerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    assets_count = serializers.IntegerField(read_only=True)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("名称不能为空")
        queryset = self.Meta.model.objects.filter(name__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("名称已存在")
        return value

    class Meta:
        fields = ["id", "name", "is_active", "assets_count", "created_at", "updated_at"]
        read_only_fields = ["id", "assets_count", "created_at", "updated_at"]


class DepartmentSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    parent_name = serializers.CharField(source="parent.name", read_only=True, allow_null=True)
    people_count = serializers.IntegerField(read_only=True, default=0)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("部门名称不能为空")
        queryset = Department.objects.filter(name__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("部门名称已存在")
        return value

    def validate_code(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("部门编码不能为空")
        queryset = Department.objects.filter(code__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("部门编码已存在")
        return value

    def validate_parent(self, value):
        from .reference_rules import validate_department_parent
        return validate_department_parent(value, instance=self.instance)

    class Meta:
        model = Department
        fields = ["id", "name", "code", "parent", "parent_name", "people_count", "created_at", "updated_at"]
        read_only_fields = ["id", "parent_name", "people_count", "created_at", "updated_at"]


class ManufacturerSerializer(BaseDictionarySerializer):
    licenses_count = serializers.IntegerField(read_only=True, default=0)
    spare_parts_count = serializers.IntegerField(read_only=True, default=0)

    def validate_code(self, value):
        value = (value or "").strip()
        if not value:
            return None
        queryset = Manufacturer.objects.filter(code__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("编码已存在")
        return value

    class Meta(BaseDictionarySerializer.Meta):
        model = Manufacturer
        fields = [
            "id", "name", "code", "is_active", "assets_count", "licenses_count", "spare_parts_count",
            "created_at", "updated_at",
        ]


class ManufacturerReferenceSerializer(serializers.ModelSerializer):
    """Stable display contract for business records that reference a manufacturer."""

    class Meta:
        model = Manufacturer
        fields = ["id", "name", "code", "is_active"]
        read_only_fields = fields


class DeviceTypeSerializer(BaseDictionarySerializer):
    custom_fields_count = serializers.IntegerField(read_only=True, default=0)
    default_fieldset_name = serializers.CharField(source="default_fieldset.name", read_only=True, allow_null=True)

    def validate_color(self, value):
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value or ""):
            raise serializers.ValidationError("颜色必须是六位十六进制值，例如 #1677EF")
        return value.upper()

    def validate(self, attrs):
        from .reference_rules import validate_device_type
        return validate_device_type(attrs, instance=self.instance, initial_data=getattr(self, "initial_data", {}))

    class Meta(BaseDictionarySerializer.Meta):
        model = DeviceType
        fields = [
            "id", "name", "color", "is_active", "default_fieldset", "default_fieldset_name",
            "assets_count", "custom_fields_count",
            "created_at", "updated_at",
        ]


class EffectiveFieldSetSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    inherited = serializers.BooleanField()


class AssetModelReferenceSerializer(serializers.ModelSerializer):
    manufacturer_name = serializers.CharField(source="manufacturer.name", read_only=True, allow_null=True)
    device_type_name = serializers.CharField(source="device_type.name", read_only=True, allow_null=True)
    fieldset_name = serializers.CharField(source="fieldset.name", read_only=True, allow_null=True)
    effective_fieldset = serializers.SerializerMethodField()

    @extend_schema_field(EffectiveFieldSetSerializer(allow_null=True))
    def get_effective_fieldset(self, obj):
        fieldset = obj.fieldset or obj.device_type.default_fieldset
        if fieldset is None:
            return None
        return {"id": fieldset.pk, "name": fieldset.name, "inherited": obj.fieldset_id is None}

    class Meta:
        model = AssetModel
        fields = [
            "id", "name", "manufacturer", "manufacturer_name", "device_type", "device_type_name",
            "fieldset", "fieldset_name", "effective_fieldset", "model_number", "default_warranty_months",
            "expected_life_months", "notes", "is_active",
        ]
        read_only_fields = fields


class AssetModelOptionSerializer(AssetModelReferenceSerializer):
    class Meta(AssetModelReferenceSerializer.Meta):
        fields = [
            "id", "name", "manufacturer", "manufacturer_name", "device_type", "device_type_name",
            "fieldset", "fieldset_name", "effective_fieldset", "model_number", "default_warranty_months",
            "expected_life_months", "notes", "is_active",
        ]


class AssetModelSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    manufacturer_name = serializers.CharField(source="manufacturer.name", read_only=True, allow_null=True)
    device_type_name = serializers.CharField(source="device_type.name", read_only=True, allow_null=True)
    fieldset_name = serializers.CharField(source="fieldset.name", read_only=True, allow_null=True)
    effective_fieldset = serializers.SerializerMethodField()
    assets_count = serializers.IntegerField(read_only=True, default=0)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("型号名称不能为空")
        return value

    def validate_model_number(self, value):
        return (value or "").strip()

    def validate(self, attrs):
        from .reference_rules import validate_asset_model
        return validate_asset_model(attrs, instance=self.instance, initial_data=getattr(self, "initial_data", {}))

    @extend_schema_field(EffectiveFieldSetSerializer(allow_null=True))
    def get_effective_fieldset(self, obj):
        fieldset = obj.fieldset or obj.device_type.default_fieldset
        if fieldset is None:
            return None
        return {"id": fieldset.pk, "name": fieldset.name, "inherited": obj.fieldset_id is None}

    class Meta:
        model = AssetModel
        fields = [
            "id", "name", "manufacturer", "manufacturer_name", "device_type", "device_type_name",
            "fieldset", "fieldset_name", "effective_fieldset", "model_number", "default_warranty_months",
            "expected_life_months", "notes", "is_active",
            "assets_count", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "manufacturer_name", "device_type_name", "fieldset_name", "effective_fieldset", "assets_count", "created_at", "updated_at"]


class CustomFieldOptionSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    def validate_value(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("选项值不能为空")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        field = attrs.get("field") or getattr(self.instance, "field", None)
        value = attrs.get("value") if "value" in attrs else getattr(self.instance, "value", None)
        if field is not None and value:
            queryset = CustomFieldOption.objects.filter(field=field, value=value)
            if self.instance:
                queryset = queryset.exclude(pk=self.instance.pk)
            if queryset.exists():
                raise serializers.ValidationError({"value": "同一字段下选项值不能重复"})
        return attrs

    def validate_label(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("选项名称不能为空")
        return value

    def validate(self, attrs):
        from .reference_rules import validate_custom_field_option
        return validate_custom_field_option(attrs, instance=self.instance, initial_data=getattr(self, "initial_data", {}))

    class Meta:
        model = CustomFieldOption
        fields = ["id", "field", "value", "label", "sort_order", "is_active", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]


class CustomFieldSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    options = CustomFieldOptionSerializer(many=True, read_only=True)
    initial_options = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        write_only=True,
    )
    assets_count = serializers.IntegerField(read_only=True)
    fieldsets_count = serializers.IntegerField(read_only=True, default=0)
    field_type_label = serializers.SerializerMethodField()

    def get_field_type_label(self, obj) -> str:
        return dict(CustomField.FIELD_TYPES).get(obj.field_type, obj.field_type)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        try:
            data["validation_config"] = _normalize_validation_config(
                instance.field_type,
                instance.validation_config or {},
            )
        except ValueError:
            data["validation_config"] = {}
        return data

    def validate_key(self, value):
        value = (value or "").strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]*", value):
            raise serializers.ValidationError("字段编码只能包含小写字母、数字和下划线，且必须以字母开头")
        if self.instance and value != self.instance.key:
            raise serializers.ValidationError("字段编码创建后不能修改")
        queryset = CustomField.objects.filter(key=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("字段编码已存在")
        return value

    def validate(self, attrs):
        from .reference_rules import validate_custom_field
        return validate_custom_field(attrs, instance=self.instance, initial_data=getattr(self, "initial_data", {}))

    def create(self, validated_data):
        initial_options = validated_data.pop("initial_options", None)
        instance = super().create(validated_data)
        if initial_options:
            CustomFieldOption.objects.bulk_create([
                CustomFieldOption(field=instance, **option)
                for option in initial_options
            ])
        return instance

    class Meta:
        model = CustomField
        fields = [
            "id", "key", "name", "field_type", "field_type_label",
            "default_value", "is_active", "help_text", "placeholder",
            "form_visible", "detail_visible", "list_visible", "filterable",
            "is_global", "global_required", "global_group", "global_sort_order",
            "validation_config", "initial_options",
            "fieldsets_count", "assets_count", "options", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "field_type_label", "fieldsets_count", "assets_count", "options", "created_at", "updated_at"]


class CustomFieldSetItemSerializer(serializers.ModelSerializer):
    field_key = serializers.CharField(source="field.key", read_only=True)
    field_name = serializers.CharField(source="field.name", read_only=True)
    field_type = serializers.CharField(source="field.field_type", read_only=True)
    field_is_active = serializers.BooleanField(source="field.is_active", read_only=True)
    field_form_visible = serializers.BooleanField(source="field.form_visible", read_only=True)
    field_is_global = serializers.BooleanField(source="field.is_global", read_only=True)

    class Meta:
        model = CustomFieldSetItem
        fields = [
            "id", "field", "field_key", "field_name", "field_type", "field_is_active",
            "field_form_visible", "field_is_global",
            "required", "group", "sort_order",
        ]
        read_only_fields = [
            "id", "field_key", "field_name", "field_type", "field_is_active",
            "field_form_visible", "field_is_global",
        ]


class CustomFieldSetSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    items = CustomFieldSetItemSerializer(many=True, required=False)
    models_count = serializers.IntegerField(read_only=True, default=0)
    device_types_count = serializers.IntegerField(read_only=True, default=0)
    assets_count = serializers.SerializerMethodField()

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_assets_count(self, obj):
        return Asset.objects.filter(
            Q(asset_model__fieldset=obj)
            | Q(asset_model__fieldset__isnull=True, asset_model__device_type__default_fieldset=obj)
            | Q(asset_model__isnull=True, standalone_device_type__default_fieldset=obj)
        ).distinct().count()

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("字段集名称不能为空")
        queryset = CustomFieldSet.objects.filter(name__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("字段集名称已存在")
        return value

    def validate(self, attrs):
        from .reference_rules import validate_custom_field_set
        return validate_custom_field_set(attrs, instance=self.instance, initial_data=getattr(self, "initial_data", {}))

    def create(self, validated_data):
        from .reference_writes import persist_fieldset
        return persist_fieldset(validated_data, instance=None)

    def update(self, instance, validated_data):
        from .reference_writes import persist_fieldset
        return persist_fieldset(validated_data, instance=instance)

    class Meta:
        model = CustomFieldSet
        fields = [
            "id", "name", "description", "is_active", "items", "models_count",
            "device_types_count", "assets_count", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "models_count", "device_types_count", "assets_count",
            "created_at", "updated_at",
        ]


class CustomFieldSetOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomFieldSet
        fields = ["id", "name", "description", "is_active"]
        read_only_fields = fields


class DepartmentOptionSerializer(serializers.ModelSerializer):
    """Small department projection used by searchable selectors."""

    parent_name = serializers.CharField(source="parent.name", read_only=True, allow_null=True)

    class Meta:
        model = Department
        fields = ["id", "name", "code", "parent", "parent_name"]
        read_only_fields = fields


class DictionaryOptionSerializer(serializers.Serializer):
    """Common compact projection for manufacturers and device types."""

    id = serializers.IntegerField(read_only=True)
    name = serializers.CharField(read_only=True)
    is_active = serializers.BooleanField(read_only=True)


class DeviceTypeOptionSerializer(serializers.ModelSerializer):
    default_fieldset_name = serializers.CharField(source="default_fieldset.name", read_only=True, allow_null=True)

    class Meta:
        model = DeviceType
        fields = ["id", "name", "color", "is_active", "default_fieldset", "default_fieldset_name"]
        read_only_fields = fields


class CustomFieldSetItemsWriteSerializer(serializers.Serializer):
    items = CustomFieldSetItemSerializer(many=True)

    def validate_items(self, items):
        validate_fieldset_items(items)
        return items


class CustomFieldRuntimeOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomFieldOption
        fields = ["id", "value", "label", "sort_order", "is_active"]


class CustomFieldRuntimeSchemaSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(source="field.id", read_only=True)
    key = serializers.CharField(source="field.key", read_only=True)
    name = serializers.CharField(source="field.name", read_only=True)
    field_type = serializers.CharField(source="field.field_type", read_only=True)
    default_value = serializers.CharField(source="field.default_value", read_only=True)
    help_text = serializers.CharField(source="field.help_text", read_only=True)
    placeholder = serializers.CharField(source="field.placeholder", read_only=True)
    form_visible = serializers.BooleanField(source="field.form_visible", read_only=True)
    detail_visible = serializers.BooleanField(source="field.detail_visible", read_only=True)
    list_visible = serializers.BooleanField(source="field.list_visible", read_only=True)
    filterable = serializers.BooleanField(source="field.filterable", read_only=True)
    is_active = serializers.BooleanField(source="field.is_active", read_only=True)
    is_global = serializers.BooleanField(source="field.is_global", read_only=True)
    validation_config = serializers.JSONField(source="field.validation_config", read_only=True)
    options = CustomFieldRuntimeOptionSerializer(source="field.options", many=True, read_only=True)

    class Meta:
        model = CustomFieldSetItem
        fields = [
            "id", "key", "name", "field_type", "required", "sort_order",
            "group", "default_value", "help_text", "placeholder", "form_visible", "detail_visible",
            "list_visible", "filterable", "is_active", "is_global", "validation_config", "options",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        try:
            data["validation_config"] = _normalize_validation_config(
                instance.field.field_type,
                instance.field.validation_config or {},
            )
        except ValueError:
            data["validation_config"] = {}
        return data


class TagSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    assets_count = serializers.IntegerField(read_only=True)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("标签名称不能为空")
        queryset = Tag.objects.filter(name__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("标签名称已存在")
        return value

    class Meta:
        model = Tag
        fields = ["id", "name", "is_active", "assets_count", "created_at", "updated_at"]
        read_only_fields = ["id", "assets_count", "created_at", "updated_at"]


class TagOptionSerializer(serializers.ModelSerializer):
    """Small projection used by asset tag selectors."""

    class Meta:
        model = Tag
        fields = ["id", "name", "is_active"]
        read_only_fields = fields


class SparePartCategorySerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    spare_parts_count = serializers.IntegerField(read_only=True)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("备件类型名称不能为空")
        queryset = SparePartCategory.objects.filter(name__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("备件类型名称已存在")
        return value

    def validate_code(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("备件类型编码不能为空")
        queryset = SparePartCategory.objects.filter(code__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("备件类型编码已存在")
        return value

    class Meta:
        model = SparePartCategory
        fields = ["id", "name", "code", "is_active", "spare_parts_count", "created_at", "updated_at"]
        read_only_fields = ["id", "spare_parts_count", "created_at", "updated_at"]


SPARE_UNIT_CHANGE_ERROR = "该备件已有库存流水，无法修改计量单位。"


class SparePartSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_code = serializers.CharField(source="category.code", read_only=True)
    manufacturer_name = serializers.CharField(source="manufacturer.name", read_only=True, allow_null=True)
    total_quantity = serializers.IntegerField(read_only=True, allow_null=True)
    location_count = serializers.IntegerField(read_only=True, allow_null=True)
    has_stock_movements = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()
    safety_stock = serializers.IntegerField(required=False, min_value=0)
    initial_quantity = serializers.IntegerField(write_only=True, required=False, min_value=0, default=0)
    initial_data_center = serializers.PrimaryKeyRelatedField(
        queryset=DataCenter.objects.filter(is_active=True),
        write_only=True,
        required=False,
        allow_null=True,
    )
    initial_server_room = serializers.PrimaryKeyRelatedField(
        queryset=ServerRoom.objects.filter(is_active=True),
        write_only=True,
        required=False,
        allow_null=True,
    )

    INITIAL_STOCK_FIELDS = {"initial_quantity", "initial_data_center", "initial_server_room"}
    DIRECT_STOCK_FIELDS = {"quantity", "current_stock", "total_quantity"}

    def get_is_low_stock(self, obj) -> bool | None:
        from .data_scope import scope_for
        if self.context.get("request") and not scope_for(self.context["request"].user).global_stock_metrics:
            return None
        total_quantity = getattr(obj, "total_quantity", None)
        if total_quantity is None:
            total_quantity = obj.stocks.aggregate(total=Sum("quantity"))["total"] or 0
        return 0 < obj.safety_stock and total_quantity < obj.safety_stock

    def get_has_stock_movements(self, obj) -> bool | None:
        from .data_scope import scope_for
        if self.context.get("request") and not scope_for(self.context["request"].user).global_stock_metrics:
            return None
        annotated = getattr(obj, "stock_movement_exists", None)
        return bool(annotated) if annotated is not None else obj.transactions.exists()

    def validate_code(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("备件编码不能为空")
        queryset = SparePart.objects.filter(code__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("备件编码已存在")
        return value

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("备件名称不能为空")
        return value

    def validate_unit(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("计量单位不能为空")
        return value

    def validate_category(self, value):
        if not value.is_active and (self.instance is None or value.pk != self.instance.category_id):
            raise serializers.ValidationError("停用的备件类型不能用于新增或变更备件")
        return value

    def validate_manufacturer(self, value):
        if value and not value.is_active and (
            self.instance is None or value.pk != self.instance.manufacturer_id
        ):
            raise serializers.ValidationError("停用的厂商不能用于新增或变更备件")
        return value

    def validate_storage_location(self, value):
        return (value or "").strip()

    def validate(self, attrs):
        submitted_fields = set(self.initial_data)
        if self.instance and submitted_fields & self.INITIAL_STOCK_FIELDS:
            raise serializers.ValidationError({
                "initial_quantity": "编辑备件时不能修改初始库存，请通过库存流水调整",
            })
        if submitted_fields & self.DIRECT_STOCK_FIELDS:
            raise serializers.ValidationError({
                "quantity": "当前库存只能通过入库、出库、调拨或盘点调整改变",
            })

        initial_quantity = attrs.get("initial_quantity", 0)
        initial_data_center = attrs.get("initial_data_center")
        initial_server_room = attrs.get("initial_server_room")
        if self.instance is None and initial_quantity > 0 and not initial_data_center:
            raise serializers.ValidationError({"initial_data_center": "有初始库存时必须选择数据中心"})
        if initial_server_room and not initial_data_center:
            raise serializers.ValidationError({"initial_data_center": "选择初始库存机房前必须选择数据中心"})
        if initial_server_room and initial_server_room.data_center_id != initial_data_center.pk:
            raise serializers.ValidationError({"initial_server_room": "初始库存机房不属于所选数据中心"})

        if self.instance and "unit" in attrs and attrs["unit"] != self.instance.unit:
            if self.instance.transactions.exists():
                raise serializers.ValidationError({"unit": SPARE_UNIT_CHANGE_ERROR})
        return attrs

    def update(self, instance, validated_data):
        for field in self.INITIAL_STOCK_FIELDS:
            validated_data.pop(field, None)
        requested_unit = validated_data.get("unit")
        if requested_unit is not None and requested_unit != instance.unit:
            # The movement service locks the part before changing stock. Lock
            # the same row here so a concurrent first movement cannot race a
            # unit change after serializer validation has completed.
            with transaction.atomic():
                locked_instance = SparePart.objects.select_for_update().get(pk=instance.pk)
                if locked_instance.unit != requested_unit and locked_instance.transactions.exists():
                    raise serializers.ValidationError({"unit": SPARE_UNIT_CHANGE_ERROR})
                return super().update(locked_instance, validated_data)
        return super().update(instance, validated_data)

    class Meta:
        model = SparePart
        fields = [
            "id", "code", "name", "category", "category_name", "category_code", "manufacturer", "manufacturer_name", "model",
            "specification", "unit", "safety_stock", "storage_location", "notes", "total_quantity", "location_count", "has_stock_movements",
            "is_low_stock", "initial_quantity", "initial_data_center", "initial_server_room",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "category_name", "category_code", "manufacturer_name", "total_quantity", "location_count",
            "is_low_stock", "has_stock_movements", "created_at", "updated_at",
        ]


class SparePartOptionSerializer(serializers.ModelSerializer):
    """Small projection used by repair and stock location selectors."""

    manufacturer_name = serializers.CharField(source="manufacturer.name", read_only=True, allow_null=True)
    category_name = serializers.CharField(source="category.name", read_only=True, allow_null=True)

    class Meta:
        model = SparePart
        fields = [
            "id", "code", "name", "model", "manufacturer", "manufacturer_name",
            "category", "category_name", "storage_location", "unit",
        ]
        read_only_fields = fields


class SpareStockSerializer(serializers.ModelSerializer):
    part_code = serializers.CharField(source="part.code", read_only=True)
    part_name = serializers.CharField(source="part.name", read_only=True)
    category_name = serializers.CharField(source="part.category.name", read_only=True)
    data_center_name = serializers.CharField(source="data_center.name", read_only=True)
    server_room_name = serializers.CharField(source="server_room.name", read_only=True, allow_null=True)

    class Meta:
        model = SpareStock
        fields = [
            "id", "part", "part_code", "part_name", "category_name", "data_center", "data_center_name",
            "server_room", "server_room_name", "quantity", "updated_at",
        ]
        read_only_fields = fields


class SpareStockOptionSerializer(serializers.ModelSerializer):
    part_code = serializers.CharField(source="part.code", read_only=True)
    part_name = serializers.CharField(source="part.name", read_only=True)
    part_model = serializers.CharField(source="part.model", read_only=True, allow_blank=True)
    data_center_name = serializers.CharField(source="data_center.name", read_only=True)
    server_room_name = serializers.CharField(source="server_room.name", read_only=True, allow_null=True)

    class Meta:
        model = SpareStock
        fields = [
            "id", "part", "part_code", "part_name", "part_model", "data_center", "data_center_name",
            "server_room", "server_room_name", "quantity",
        ]
        read_only_fields = fields


class SpareStockTransactionSerializer(serializers.ModelSerializer):
    operation_type_label = serializers.SerializerMethodField()
    part_code = serializers.CharField(source="part.code", read_only=True)
    part_name = serializers.CharField(source="part.name", read_only=True)
    category_name = serializers.CharField(source="part.category.name", read_only=True)
    unit = serializers.CharField(source="part.unit", read_only=True)
    source_data_center_name = serializers.CharField(source="source_data_center.name", read_only=True, allow_null=True)
    source_server_room_name = serializers.CharField(source="source_server_room.name", read_only=True, allow_null=True)
    target_data_center_name = serializers.CharField(source="target_data_center.name", read_only=True, allow_null=True)
    target_server_room_name = serializers.CharField(source="target_server_room.name", read_only=True, allow_null=True)
    operator_name = serializers.SerializerMethodField()
    quantity_delta = serializers.IntegerField(read_only=True)
    adjustment_quantity = serializers.IntegerField(write_only=True, required=False)

    def get_operation_type_label(self, obj) -> str:
        return STOCK_OPERATION_TYPE_LABELS.get(obj.operation_type, obj.operation_type)

    def get_operator_name(self, obj) -> str:
        return (obj.operator.get_full_name() or obj.operator.username) if obj.operator else "已删除账号"

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["adjustment_quantity"] = (
            instance.after_quantity - instance.before_quantity
            if instance.operation_type == "adjustment"
            else None
        )
        return data

    def validate(self, attrs):
        from .stock import validate_stock_movement
        try:
            return validate_stock_movement(attrs, submitted_fields=self.initial_data)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc

    class Meta:
        model = SpareStockTransaction
        fields = [
            "id", "part", "part_code", "part_name", "category_name", "unit", "operation_type", "operation_type_label", "quantity",
            "source_data_center", "source_data_center_name", "source_server_room", "source_server_room_name",
            "target_data_center", "target_data_center_name", "target_server_room", "target_server_room_name",
            "quantity_delta", "before_quantity", "after_quantity", "operator", "operator_name", "reference", "notes", "created_at",
            "adjustment_quantity",
        ]
        read_only_fields = [
            "id", "part_code", "part_name", "unit", "operation_type_label", "source_data_center_name", "source_server_room_name",
            "target_data_center_name", "target_server_room_name", "quantity_delta", "before_quantity", "after_quantity", "operator",
            "operator_name", "created_at",
        ]


class SparePartDetailSerializer(SparePartSerializer):
    stock_locations = serializers.SerializerMethodField()
    recent_transactions = serializers.SerializerMethodField()

    def get_stock_locations(self, obj) -> list[dict[str, Any]]:
        stocks = obj.stocks.select_related("part", "part__category", "part__manufacturer", "data_center", "server_room").order_by(
            "data_center__name", "server_room__name", "id"
        )
        from .data_scope import scoped
        return SpareStockSerializer(scoped(stocks), many=True).data

    def get_recent_transactions(self, obj) -> list[dict[str, Any]]:
        transactions = obj.transactions.select_related(
            "part", "part__category", "part__manufacturer",
            "operator", "source_data_center", "source_server_room",
            "target_data_center", "target_server_room",
        ).order_by("-created_at", "-id")
        from .data_scope import scoped
        return SpareStockTransactionSerializer(scoped(transactions)[:20], many=True).data

    class Meta(SparePartSerializer.Meta):
        fields = SparePartSerializer.Meta.fields + ["stock_locations", "recent_transactions"]
        read_only_fields = SparePartSerializer.Meta.read_only_fields + [
            "stock_locations", "recent_transactions",
        ]


class SoftwareLicenseSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    manufacturer = ManufacturerReferenceSerializer(read_only=True)
    manufacturer_id = serializers.PrimaryKeyRelatedField(
        source="manufacturer",
        queryset=Manufacturer.objects.all(),
        required=False,
        allow_null=True,
        write_only=True,
    )
    utilization = serializers.SerializerMethodField()
    remaining_count = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    days_remaining = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._system_today = system_localdate()

    def _status(self, obj):
        return license_status_value(obj, today=self._system_today)

    def get_utilization(self, obj) -> float | None:
        if not obj.authorized_count:
            return None if obj.used_count else 0
        return round(obj.used_count / obj.authorized_count * 100, 1)

    def get_remaining_count(self, obj) -> int:
        return obj.authorized_count - obj.used_count

    def get_status(self, obj) -> str:
        return self._status(obj)

    def get_status_label(self, obj) -> str:
        return LICENSE_STATUS_LABELS[self._status(obj)]

    def get_days_remaining(self, obj) -> int | None:
        return (obj.expiry_date - self._system_today).days if obj.expiry_date else None

    def validate(self, attrs):
        from .reference_rules import validate_software_license
        return validate_software_license(attrs, instance=self.instance, initial_data=getattr(self, "initial_data", {}))

    class Meta:
        model = SoftwareLicense
        fields = [
            "id", "name", "manufacturer", "manufacturer_id", "license_type", "authorized_count", "used_count",
            "utilization", "remaining_count", "expiry_date", "status", "status_label",
            "days_remaining", "notes", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "utilization", "remaining_count", "status", "status_label", "days_remaining", "created_at", "updated_at"]


class DataCenterSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    assets_count = serializers.IntegerField(read_only=True)
    rooms_count = serializers.IntegerField(read_only=True)
    class Meta:
        model = DataCenter
        fields = ["id", "name", "address", "is_active", "assets_count", "rooms_count", "created_at", "updated_at"]
        read_only_fields = ["id", "assets_count", "rooms_count", "created_at", "updated_at"]

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("名称不能为空")
        queryset = DataCenter.objects.filter(name__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("数据中心名称已存在")
        return value


class DataCenterOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataCenter
        fields = ["id", "name", "address", "is_active"]
        read_only_fields = fields


class ServerRoomSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    data_center_name = serializers.CharField(source="data_center.name", read_only=True)
    racks_count = serializers.IntegerField(read_only=True)
    assets_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = ServerRoom
        fields = [
            "id", "data_center", "data_center_name", "name", "is_active",
            "owner_name", "contact_phone", "notes",
            "racks_count", "assets_count", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "data_center_name", "racks_count", "assets_count",
            "created_at", "updated_at",
        ]

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("机房名称不能为空")
        return value

    def validate(self, attrs):
        data_center = attrs.get(
            "data_center", self.instance.data_center if self.instance else None
        )
        name = attrs.get("name", self.instance.name if self.instance else "")
        queryset = ServerRoom.objects.filter(data_center=data_center, name__iexact=name)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError({"name": "该数据中心下已存在同名机房"})
        if data_center and not data_center.is_active and (
            self.instance is None or data_center.id != self.instance.data_center_id
        ):
            raise serializers.ValidationError({"data_center": "停用的数据中心不能新增或接收机房"})
        return attrs

    def update(self, instance, validated_data):
        data_center = validated_data.get("data_center")
        location_submitted = "data_center" in self.initial_data
        with transaction.atomic():
            if location_submitted and data_center is not None:
                try:
                    instance = update_server_room(
                        room_id=instance.pk,
                        changes=validated_data,
                    )
                except RoomReparentBlocked as exc:
                    conflict = APIException({"detail": str(exc), "code": "room_reparent_blocked"})
                    conflict.status_code = 409
                    raise conflict from exc
                except DjangoValidationError as exc:
                    detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
                    raise serializers.ValidationError(detail) from exc
            else:
                instance = super().update(instance, validated_data)
        return instance


class ServerRoomOptionSerializer(serializers.ModelSerializer):
    data_center_name = serializers.CharField(source="data_center.name", read_only=True)

    class Meta:
        model = ServerRoom
        fields = ["id", "data_center", "data_center_name", "name", "is_active"]
        read_only_fields = fields


class RackUnitAllocationSerializer(serializers.ModelSerializer):
    units = serializers.IntegerField(read_only=True)
    asset_revision = serializers.IntegerField(source="asset.revision", read_only=True)
    asset_no = serializers.CharField(source="asset.asset_no", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    manufacturer_name = serializers.CharField(source="asset.manufacturer.name", read_only=True, allow_null=True)
    model_name = serializers.CharField(source="asset.resolved_model_name", read_only=True)
    serial_number = serializers.CharField(source="asset.serial_number", read_only=True)
    status = serializers.CharField(source="asset.status", read_only=True)
    device_type_name = serializers.CharField(source="asset.device_type.name", read_only=True, allow_null=True)
    device_type_color = serializers.CharField(source="asset.device_type.color", read_only=True, allow_null=True)
    rack_code = serializers.CharField(source="rack.code", read_only=True)
    data_center = serializers.CharField(source="rack.room.data_center.name", read_only=True)
    data_center_id = serializers.IntegerField(source="rack.room.data_center_id", read_only=True)
    server_room = serializers.CharField(source="rack.room.name", read_only=True)

    class Meta:
        model = RackUnitAllocation
        fields = ["id", "asset", "asset_revision", "rack", "rack_code", "data_center", "data_center_id", "server_room", "start_u", "end_u", "units", "asset_no", "asset_name", "device_type_name", "device_type_color", "manufacturer_name", "model_name", "serial_number", "status"]


class RackUnitAllocationDetailSerializer(serializers.ModelSerializer):
    rack_code = serializers.CharField(source="rack.code", read_only=True)
    data_center = serializers.CharField(source="rack.room.data_center.name", read_only=True)
    data_center_id = serializers.IntegerField(source="rack.room.data_center_id", read_only=True)
    server_room = serializers.CharField(source="rack.room.name", read_only=True)
    server_room_id = serializers.IntegerField(source="rack.room_id", read_only=True)
    units = serializers.IntegerField(read_only=True)
    rack_total_u = serializers.IntegerField(source="rack.total_u", read_only=True)

    class Meta:
        model = RackUnitAllocation
        fields = ["id", "asset", "rack", "rack_code", "data_center", "data_center_id", "server_room", "server_room_id", "rack_total_u", "start_u", "end_u", "units"]


class ProcurementRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProcurementRecord
        fields = ["id", "asset", "purchase_date", "supplier", "order_no", "amount", "notes", "created_at", "updated_at"]


class MaintenanceContractSerializer(serializers.ModelSerializer):
    class Meta:
        model = MaintenanceContract
        fields = ["id", "asset", "provider", "contract_no", "start_date", "expiry_date", "notes", "created_at", "updated_at"]


def _raw_custom_value(value):
    field = value.field
    if field.field_type in {"text", "textarea", "select"}:
        return value.text_value
    if field.field_type == "number":
        return str(value.number_value) if value.number_value is not None else None
    if field.field_type == "date":
        return value.date_value.isoformat() if value.date_value else None
    if field.field_type == "boolean":
        return value.boolean_value
    return value.json_value


def _asset_custom_fields(obj):
    prefetched = getattr(obj, "_prefetched_objects_cache", {})
    custom_values = prefetched.get("custom_values")
    if custom_values is None:
        custom_values = obj.custom_values.select_related("field").prefetch_related("field__options").all()
    values_by_field = {
        item.field_id: _raw_custom_value(item)
        for item in custom_values
    }
    items = resolve_effective_field_items(
        asset=obj,
        include_inactive=True,
        include_inactive_options=True,
    )
    if not items:
        return []
    result = []
    for item in items:
        field = item.field
        try:
            validation_config = _normalize_validation_config(
                field.field_type,
                field.validation_config or {},
            )
        except ValueError:
            validation_config = {}
        result.append({
            "id": field.id,
            "key": field.key,
            "name": field.name,
            "field_type": field.field_type,
            "field_type_label": dict(CustomField.FIELD_TYPES).get(field.field_type, field.field_type),
            "required": item.required,
            "default_value": field.default_value,
            "sort_order": item.sort_order,
            "group": item.group,
            "help_text": field.help_text,
            "placeholder": field.placeholder,
            "form_visible": field.form_visible,
            "detail_visible": field.detail_visible,
            "list_visible": field.list_visible,
            "is_global": field.is_global,
            "validation_config": validation_config,
            "is_active": field.is_active,
            "value": values_by_field.get(field.id),
            "options": [
                {"id": option.id, "value": option.value, "label": option.label, "sort_order": option.sort_order, "is_active": option.is_active}
                for option in field.options.all()
            ],
        })
    return result


def _asset_custom_values(obj):
    return {field["key"]: field["value"] for field in _asset_custom_fields(obj) if field["value"] is not None}


def _redact_person(data, scope):
    if not data or scope is None or scope.contains_department(data.get("department")):
        return data
    return {**data, "name": "无权限", "display_name": "无权限", "employee_no": None,
            "department": None, "department_name": None, "email": "", "organization": "", "contact": "",
            "directory_restricted": True}


class PersonSummarySerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(source="name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, allow_null=True)

    def to_representation(self, instance):
        from .data_scope import serialization_scope
        request = self.context.get("request")
        own_profile = request is not None and instance.account_id == request.user.pk
        data = super().to_representation(instance)
        return data if own_profile else _redact_person(data, serialization_scope(self.context))

    class Meta:
        model = Person
        fields = [
            "id", "name", "display_name", "employee_no", "department", "department_name",
            "email", "organization", "contact", "is_active",
        ]
        read_only_fields = fields


class PersonOptionSerializer(serializers.ModelSerializer):
    """Small projection for people selectors and account-linking controls."""

    display_name = serializers.CharField(source="name", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, allow_null=True)
    account_email = serializers.CharField(source="account.email", read_only=True, allow_null=True)
    notification_email = serializers.SerializerMethodField()

    def get_notification_email(self, obj):
        return obj.notification_email() or None

    class Meta:
        model = Person
        fields = [
            "id", "name", "display_name", "employee_no", "department", "department_name",
            "email", "account_email", "notification_email", "is_active",
        ]
        read_only_fields = fields


class PersonSerializer(ResourceRevisionSerializerMixin, PersonSummarySerializer):
    account_username = serializers.CharField(source="account.username", read_only=True, allow_null=True)
    account_email = serializers.CharField(source="account.email", read_only=True, allow_null=True)
    asset_count = serializers.IntegerField(read_only=True, default=0)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def validate_name(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("姓名不能为空")
        return value

    def validate_email(self, value):
        return (value or "").strip().lower()

    def validate_employee_no(self, value):
        value = (value or "").strip()
        if not value:
            return None
        queryset = Person.objects.filter(employee_no__iexact=value)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise serializers.ValidationError("员工编号已存在")
        return value

    def validate_department(self, value):
        if value is not None and getattr(value, "is_active", True) is False:
            raise serializers.ValidationError("停用的部门不能作为人员所属部门")
        return value

    def validate(self, attrs):
        from .reference_rules import validate_person
        return validate_person(attrs, instance=self.instance, initial_data=getattr(self, "initial_data", {}))

    class Meta(PersonSummarySerializer.Meta):
        fields = PersonSummarySerializer.Meta.fields + [
            "account", "account_username", "account_email",
            "asset_count", "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "display_name", "department_name", "account", "account_username", "account_email",
            "asset_count", "created_at", "updated_at",
        ]


class AssetDisposalRequestSerializer(serializers.Serializer):
    """Write contract for the single irreversible asset disposal action."""

    disposed_on = serializers.DateField(required=True)
    reason = serializers.CharField(required=True, allow_blank=False, max_length=500)
    method = serializers.CharField(required=True, allow_blank=False, max_length=100)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        unknown = sorted(set(data) - set(self.fields))
        if unknown:
            raise serializers.ValidationError({key: "该报废操作字段不受支持" for key in unknown})
        return super().to_internal_value(data)

    def validate_disposed_on(self, value):
        if value > system_localdate():
            raise serializers.ValidationError("处置日期不能晚于今天")
        return value


class AssetDisposalSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssetDisposal
        fields = [
            "disposed_on",
            "reason",
            "method",
            "operator_name",
            "notes",
            "created_at",
        ]
        read_only_fields = fields


class AssetAssignmentTargetSerializer(PersonTargetScopeMixin, serializers.Serializer):
    REMOVED_FIELDS = frozenset({
        "target_subject", "target_user", "responsible_user", "responsible_user_id",
        "responsible_user_name", "responsibility_subject", "responsibility_subject_id",
        "assigned_to", "assignee",
    })
    target_person = serializers.PrimaryKeyRelatedField(queryset=Person.objects.all(), required=True)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        submitted = self.REMOVED_FIELDS.intersection(data)
        if submitted:
            field = sorted(submitted)[0]
            raise serializers.ValidationError({field: "该字段已移除，请使用 target_person"})
        return super().to_internal_value(data)

    def validate_target_person(self, value):
        if not value.is_active:
            raise serializers.ValidationError("停用人员不能被指定为使用人")
        return value


class AssetAssignmentReturnSerializer(serializers.Serializer):
    REMOVED_FIELDS = AssetAssignmentTargetSerializer.REMOVED_FIELDS
    reason = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        submitted = self.REMOVED_FIELDS.intersection(data)
        if submitted:
            field = sorted(submitted)[0]
            raise serializers.ValidationError({field: "该字段已移除，请使用使用人操作"})
        return super().to_internal_value(data)


class AssetAssignmentSerializer(AssetAssignmentTargetSerializer):
    action = serializers.ChoiceField(choices=("assign", "transfer", "return"), required=True)
    target_person = serializers.PrimaryKeyRelatedField(queryset=Person.objects.all(), required=False, allow_null=True)

    def validate(self, attrs):
        action = attrs["action"]
        target = attrs.get("target_person")
        if action in {"assign", "transfer"} and target is None:
            raise serializers.ValidationError({"target_person": "指定或转交必须选择使用人"})
        if action == "return" and target is not None:
            raise serializers.ValidationError({"target_person": "归还不能同时指定使用人"})
        if target is not None and not target.is_active:
            raise serializers.ValidationError({"target_person": "停用人员不能被指定为使用人"})
        return attrs


class AssetAssignmentEventSerializer(serializers.ModelSerializer):
    def to_representation(self, instance):
        from .data_scope import serialization_scope
        data = super().to_representation(instance)
        scope = serialization_scope(self.context)
        # Existing event department names are historical labels, not reliable IDs.
        if scope is not None and not scope.full_directory_access():
            for side in ("from_person", "to_person"):
                if data.get(side) is not None:
                    for suffix in ("employee_no", "department", "organization", "contact"):
                        data[f"{side}_{suffix}"] = ""
                    data[f"{side}_name"] = "无权限"
            data["person_details_restricted"] = True
        return data

    class Meta:
        model = AssetAssignmentEvent
        fields = [
            "id", "asset", "action",
            "from_person", "from_person_employee_no", "from_person_name", "from_person_department",
            "from_person_organization", "from_person_contact",
            "to_person", "to_person_employee_no", "to_person_name", "to_person_department",
            "to_person_organization", "to_person_contact",
            "operator", "operator_name", "reason", "created_at",
        ]
        read_only_fields = fields


def _asset_tags_for_serialization(obj):
    prefetched = getattr(obj, "_prefetched_objects_cache", {})
    if "asset_tags" in prefetched:
        return prefetched["asset_tags"]
    return obj.asset_tags.select_related("tag").all()


class ResolvedAssetMetadataMixin(serializers.Serializer):
    manufacturer = serializers.SerializerMethodField()
    manufacturer_name = serializers.SerializerMethodField()
    device_type = serializers.SerializerMethodField()
    device_type_name = serializers.SerializerMethodField()
    model_name = serializers.CharField(source="resolved_model_name", read_only=True)
    model_number = serializers.CharField(source="resolved_model_number", read_only=True)

    @extend_schema_field(OpenApiTypes.INT)
    def get_manufacturer(self, obj):
        return obj.manufacturer_id

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_manufacturer_name(self, obj):
        manufacturer = obj.resolved_manufacturer
        return manufacturer.name if manufacturer is not None else None

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_device_type(self, obj):
        return obj.device_type_id

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_device_type_name(self, obj):
        device_type = obj.resolved_device_type
        return device_type.name if device_type is not None else None


def _visible_inventory_items(asset_id, context):
    from .data_scope import serialization_scope, scoped
    items = InventoryItem.objects.filter(asset_id=asset_id)
    request = context.get("request")
    return scoped(items, user=request.user if request is not None else None) if serialization_scope(context) is not None else items


def _scope_asset_representation(data, context):
    from .data_scope import serialization_scope
    scope = serialization_scope(context)
    if "assigned_person" in data:
        data["assigned_person"] = _redact_person(data["assigned_person"], scope)
    if data.get("archive_snapshot"):
        snapshot = dict(data["archive_snapshot"])
        if "assigned_person" in snapshot:
            snapshot["assigned_person"] = _redact_person(snapshot["assigned_person"], scope)
        data["archive_snapshot"] = snapshot
        if scope is not None and not scope.global_read:
            items = _visible_inventory_items(data["id"], context)
            count = items.count()
            for projection in (data, snapshot):
                if "inventory_records_count" in projection:
                    projection["inventory_records_count"] = count
                latest = projection.get("latest_inventory_record")
                if latest and not items.filter(pk=latest.get("id")).exists():
                    projection["latest_inventory_record"] = None
    return data


def _archive_representation(instance, data, *, custom_columns=None):
    snapshot = instance.archive_snapshot if instance.archived_at else {}
    if not snapshot:
        return data
    for key in data.keys() & snapshot.keys():
        if key not in {"revision", "archived_at", "archive_snapshot"}:
            data[key] = snapshot[key]
    if "custom_values" in data and custom_columns is not None:
        data["custom_values"] = {key: value for key, value in snapshot.get("custom_values", {}).items() if key in custom_columns}
    if "allowed_statuses" in data:
        data["allowed_statuses"] = []
    networks = {item["role"]: item["address"] for item in snapshot.get("network_addresses", [])}
    location = snapshot.get("rack_allocation") or {}
    procurement = next(iter(snapshot.get("procurement_records", [])), {})
    maintenance = next(iter(snapshot.get("maintenance_contracts", [])), {})
    flat = {
        "tag_names": [item["name"] for item in snapshot.get("tags", [])],
        "business_ip": networks.get("business", ""), "management_ip": networks.get("management", ""),
        "oob_ip": networks.get("oob", ""),
        "data_center": location.get("data_center") or snapshot.get("asset_data_center_name") or "",
        "server_room": location.get("server_room") or "", "rack_code": location.get("rack_code") or "",
        "purchase_date": procurement.get("purchase_date"), "supplier": procurement.get("supplier", ""),
        "purchase_order_no": procurement.get("order_no", ""),
        "maintenance_provider": maintenance.get("provider", ""), "maintenance_expiry_date": maintenance.get("expiry_date"),
    }
    for key in data.keys() & flat.keys():
        data[key] = flat[key]
    return data


class AssetSerializer(ResolvedAssetMetadataMixin, serializers.ModelSerializer):
    revision = serializers.IntegerField(read_only=True)
    asset_data_center_name = serializers.CharField(source="asset_data_center.name", read_only=True, allow_null=True)
    owning_department_name = serializers.CharField(source="owning_department.name", read_only=True, allow_null=True)
    asset_model = AssetModelReferenceSerializer(read_only=True, allow_null=True)
    assigned_person = PersonSummarySerializer(read_only=True, allow_null=True)
    network_addresses = AssetNetworkAddressSerializer(many=True, read_only=True)
    rack_allocation = RackUnitAllocationSerializer(read_only=True)
    procurement_records = ProcurementRecordSerializer(many=True, read_only=True)
    maintenance_contracts = MaintenanceContractSerializer(many=True, read_only=True)
    tag_names = serializers.SerializerMethodField()

    def get_tag_names(self, obj) -> list[str]:
        return [item.tag.name for item in _asset_tags_for_serialization(obj)]

    def to_representation(self, instance):
        return _scope_asset_representation(_archive_representation(instance, super().to_representation(instance)), self.context)

    class Meta:
        model = Asset
        fields = [
            "id", "archived_at", "revision", "created_at", "updated_at", "asset_no", "name", "manufacturer", "manufacturer_name",
            "device_type", "device_type_name", "asset_data_center", "asset_data_center_name", "owning_department", "owning_department_name", "asset_model",
            "model_name", "model_number", "model_text", "warranty_months", "serial_number", "purpose", "status",
            "assigned_person", "notes", "depreciation_start_date", "depreciation_years", "residual_rate",
            "depreciation_method", "network_addresses", "rack_allocation", "procurement_records",
            "maintenance_contracts", "tag_names",
        ]


class DepreciationListResponseSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=["unconfigured", "not_started", "depreciating", "fully_depreciated"],
        read_only=True,
    )
    net_book_value = serializers.CharField(allow_null=True, read_only=True)
    accumulated_depreciation = serializers.CharField(allow_null=True, read_only=True)


class AssetListSerializer(ResolvedAssetMetadataMixin, serializers.ModelSerializer):
    """Small, flat representation used by the paged asset ledger.

    The detail endpoint intentionally keeps the full nested payload.  The
    list endpoint can opt into this representation with ``compact=1`` so a
    page of assets does not materialize every procurement, maintenance and IP
    column into a large nested JSON document.
    """

    asset_data_center_name = serializers.CharField(source="asset_data_center.name", read_only=True, allow_null=True)
    owning_department_name = serializers.CharField(source="owning_department.name", read_only=True, allow_null=True)
    assigned_person = PersonSummarySerializer(read_only=True, allow_null=True)
    business_ip = serializers.SerializerMethodField()
    management_ip = serializers.SerializerMethodField()
    oob_ip = serializers.SerializerMethodField()
    data_center = serializers.SerializerMethodField()
    server_room = serializers.SerializerMethodField()
    rack_code = serializers.SerializerMethodField()
    u_range = serializers.SerializerMethodField()
    purchase_date = serializers.SerializerMethodField()
    supplier = serializers.SerializerMethodField()
    purchase_order_no = serializers.SerializerMethodField()
    maintenance_provider = serializers.SerializerMethodField()
    maintenance_contract_no = serializers.SerializerMethodField()
    maintenance_start_date = serializers.SerializerMethodField()
    maintenance_expiry_date = serializers.SerializerMethodField()
    depreciation = serializers.SerializerMethodField()
    tag_names = serializers.SerializerMethodField()
    custom_values = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._depreciation_as_of_date = system_localdate()
        if not self.context.get("requested_custom_columns"):
            self.fields.pop("custom_values", None)

    def _network(self, obj, role):
        for address in obj.network_addresses.all():
            if address.role == role:
                return address.address
        return ""

    def _allocation(self, obj):
        return getattr(obj, "rack_allocation", None)

    def _procurement(self, obj):
        records = obj._prefetched_objects_cache.get("procurement_records") if hasattr(obj, "_prefetched_objects_cache") else None
        if records is not None:
            return records[0] if records else None
        return obj.procurement_records.order_by("-purchase_date", "-id").first()

    def _maintenance(self, obj):
        records = obj._prefetched_objects_cache.get("maintenance_contracts") if hasattr(obj, "_prefetched_objects_cache") else None
        if records is not None:
            return records[0] if records else None
        return obj.maintenance_contracts.order_by("-updated_at", "-id").first()

    def get_business_ip(self, obj) -> str:
        return self._network(obj, "business")

    def get_management_ip(self, obj) -> str:
        return self._network(obj, "management")

    def get_oob_ip(self, obj) -> str:
        return self._network(obj, "oob")

    def get_data_center(self, obj) -> str:
        allocation = self._allocation(obj)
        if allocation:
            return allocation.rack.room.data_center.name
        return obj.asset_data_center.name if obj.asset_data_center_id else ""

    def get_server_room(self, obj) -> str:
        allocation = self._allocation(obj)
        return allocation.rack.room.name if allocation else ""

    def get_rack_code(self, obj) -> str:
        allocation = self._allocation(obj)
        return allocation.rack.code if allocation else ""

    def get_u_range(self, obj) -> str:
        allocation = self._allocation(obj)
        return f"U{allocation.start_u}–U{allocation.end_u}" if allocation else ""

    def get_purchase_date(self, obj) -> date | None:
        record = self._procurement(obj)
        return record.purchase_date if record else None

    def get_supplier(self, obj) -> str:
        record = self._procurement(obj)
        return record.supplier if record else ""

    def get_purchase_order_no(self, obj) -> str:
        record = self._procurement(obj)
        return record.order_no if record else ""

    def get_maintenance_provider(self, obj) -> str:
        record = self._maintenance(obj)
        return record.provider if record else ""

    def get_maintenance_contract_no(self, obj) -> str:
        record = self._maintenance(obj)
        return record.contract_no if record else ""

    def get_maintenance_start_date(self, obj) -> date | None:
        record = self._maintenance(obj)
        return record.start_date if record else None

    def get_maintenance_expiry_date(self, obj) -> date | None:
        record = self._maintenance(obj)
        return record.expiry_date if record else None

    @extend_schema_field(DepreciationListResponseSerializer)
    def get_depreciation(self, obj) -> dict[str, object]:
        result = calculate_asset_depreciation(obj, as_of_date=self._depreciation_as_of_date)
        return {
            "status": result["status"],
            "net_book_value": result["net_book_value"],
            "accumulated_depreciation": result["accumulated_depreciation"],
        }

    def get_tag_names(self, obj) -> list[str]:
        return [item.tag.name for item in _asset_tags_for_serialization(obj)]

    def get_custom_values(self, obj) -> dict[str, object]:
        custom_values = getattr(obj, "list_custom_values", ())
        if not custom_values:
            return {}
        fieldset = obj.resolved_fieldset
        if fieldset is None:
            allowed_field_ids = set()
        else:
            prefetched_items = getattr(fieldset, "_prefetched_objects_cache", {}).get("items")
            allowed_field_ids = (
                {item.field_id for item in prefetched_items}
                if prefetched_items is not None
                else set(fieldset.items.values_list("field_id", flat=True))
            )
        values = {}
        for item in custom_values:
            field = item.field
            if not field.is_global and field.pk not in allowed_field_ids:
                continue
            values[field.key] = _raw_custom_value(item)
        return values

    def to_representation(self, instance):
        data = _archive_representation(
            instance, super().to_representation(instance),
            custom_columns=set(self.context.get("requested_custom_columns", ())),
        )
        return _scope_asset_representation(data, self.context)

    class Meta:
        model = Asset
        fields = [
            "id", "archived_at", "created_at", "updated_at", "asset_no", "name",
            "manufacturer", "manufacturer_name", "device_type",
            "device_type_name", "asset_data_center", "asset_data_center_name", "owning_department", "owning_department_name", "asset_model", "model_name", "model_number", "model_text",
            "serial_number", "purpose", "status", "assigned_person", "notes", "warranty_months",
            "business_ip", "management_ip", "oob_ip", "data_center", "server_room",
            "rack_code", "u_range", "purchase_date", "supplier", "purchase_order_no",
            "maintenance_provider", "maintenance_contract_no", "maintenance_start_date", "maintenance_expiry_date", "depreciation",
            "tag_names", "custom_values",
        ]


class DepreciationResponseSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=["straight_line"], allow_null=True, read_only=True)
    start_date = serializers.DateField(allow_null=True, read_only=True)
    years = serializers.IntegerField(allow_null=True, read_only=True)
    residual_rate = serializers.CharField(allow_null=True, read_only=True)
    original_value = serializers.CharField(allow_null=True, read_only=True)
    residual_value = serializers.CharField(allow_null=True, read_only=True)
    monthly_depreciation = serializers.CharField(allow_null=True, read_only=True)
    accumulated_depreciation = serializers.CharField(allow_null=True, read_only=True)
    net_book_value = serializers.CharField(allow_null=True, read_only=True)
    elapsed_months = serializers.IntegerField(allow_null=True, read_only=True)
    total_months = serializers.IntegerField(allow_null=True, read_only=True)
    progress = serializers.CharField(allow_null=True, read_only=True)
    status = serializers.ChoiceField(
        choices=["unconfigured", "not_started", "depreciating", "fully_depreciated"],
        read_only=True,
    )


class AssetDetailSerializer(ResolvedAssetMetadataMixin, serializers.ModelSerializer):
    revision = serializers.IntegerField(read_only=True)
    asset_data_center_name = serializers.CharField(source="asset_data_center.name", read_only=True, allow_null=True)
    owning_department_name = serializers.CharField(source="owning_department.name", read_only=True, allow_null=True)
    asset_model = AssetModelReferenceSerializer(read_only=True, allow_null=True)
    assigned_person = PersonSummarySerializer(read_only=True, allow_null=True)
    network_addresses = AssetNetworkAddressSerializer(many=True, read_only=True)
    rack_allocation = RackUnitAllocationDetailSerializer(read_only=True)
    procurement_records = ProcurementRecordSerializer(many=True, read_only=True)
    maintenance_contracts = MaintenanceContractSerializer(many=True, read_only=True)
    service_contracts = serializers.SerializerMethodField()
    inventory_records_count = serializers.SerializerMethodField()
    latest_inventory_record = serializers.SerializerMethodField()
    tags = serializers.SerializerMethodField()
    custom_fields = serializers.SerializerMethodField()
    custom_values = serializers.SerializerMethodField()
    depreciation = serializers.SerializerMethodField()
    allowed_statuses = serializers.SerializerMethodField()
    disposal = AssetDisposalSerializer(read_only=True, allow_null=True)
    disposal_status = serializers.SerializerMethodField()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._depreciation_as_of_date = system_localdate()

    def get_service_contracts(self, obj) -> list[dict[str, Any]]:
        today = self._depreciation_as_of_date
        links = (
            ServiceContractAsset.objects.filter(asset_id=obj.pk)
            .select_related("contract", "contract__supplier")
            .prefetch_related("contract__attachments")
            .order_by("contract__expiry_date", "contract__contract_no", "id")
        )
        items = []
        for link in links:
            sc = link.contract
            items.append({
                "id": sc.id,
                "contract_no": sc.contract_no,
                "name": sc.name,
                "resolved_provider_name": sc.resolved_provider_name,
                "sla_level": sc.sla_level,
                "status": sc.status,
                "status_label": sc.get_status_display(),
                "start_date": sc.start_date.isoformat() if sc.start_date else None,
                "expiry_date": sc.expiry_date.isoformat() if sc.expiry_date else None,
                "days_remaining": (sc.expiry_date - today).days if sc.expiry_date else None,
                "attachments": ServiceContractAttachmentSerializer(sc.attachments.all(), many=True).data,
            })
        return items

    def get_inventory_records_count(self, obj) -> int:
        return _visible_inventory_items(obj.pk, self.context).count()

    def get_latest_inventory_record(self, obj) -> dict[str, Any] | None:
        record = (
            _visible_inventory_items(obj.pk, self.context).filter(checked_at__isnull=False)
            .select_related(
                "asset",
                "asset__asset_model__device_type",
                "asset__standalone_device_type",
                "task",
                "task__data_center",
                "task__server_room",
                "checked_by",
                "resolved_by",
                "actual_rack__room__data_center",
            )
            .order_by("-checked_at", "-id")
            .first()
        )
        return InventoryItemSerializer(record).data if record else None

    def get_tags(self, obj) -> list[dict[str, Any]]:
        return [{"id": item.tag_id, "name": item.tag.name, "is_active": item.tag.is_active} for item in _asset_tags_for_serialization(obj)]

    def _cached_custom_fields(self, obj) -> list[dict[str, Any]]:
        cache = getattr(self, "_custom_fields_cache", None)
        if cache is None:
            cache = {}
            self._custom_fields_cache = cache
        if obj.pk not in cache:
            cache[obj.pk] = _asset_custom_fields(obj)
        return cache[obj.pk]

    def get_custom_fields(self, obj) -> list[dict[str, Any]]:
        return self._cached_custom_fields(obj)

    def get_custom_values(self, obj) -> dict[str, Any]:
        return {field["key"]: field["value"] for field in self._cached_custom_fields(obj) if field["value"] is not None}

    @extend_schema_field(DepreciationResponseSerializer)
    def get_depreciation(self, obj) -> dict[str, object]:
        return calculate_asset_depreciation(obj, as_of_date=self._depreciation_as_of_date)

    def get_allowed_statuses(self, obj) -> list[str]:
        return list(allowed_asset_status_values(obj))

    def get_disposal_status(self, obj) -> str:
        if obj.status != "retired":
            return "not_applicable"
        try:
            disposal = obj.disposal
        except AssetDisposal.DoesNotExist:
            return "legacy"
        return "recorded" if disposal is not None else "legacy"

    def to_representation(self, instance):
        return _scope_asset_representation(_archive_representation(instance, super().to_representation(instance)), self.context)

    class Meta:
        model = Asset
        fields = [
            "id", "archived_at", "archive_snapshot", "revision", "created_at", "updated_at", "asset_no", "name", "manufacturer", "manufacturer_name", "device_type", "device_type_name", "asset_data_center", "asset_data_center_name", "owning_department", "owning_department_name", "asset_model", "model_name", "model_number", "model_text",
            "serial_number", "purpose", "status", "assigned_person", "notes", "warranty_months", "depreciation_start_date", "depreciation_years", "residual_rate", "depreciation_method",
            "network_addresses", "rack_allocation", "procurement_records", "maintenance_contracts", "service_contracts", "inventory_records_count", "latest_inventory_record", "tags", "custom_fields", "custom_values", "allowed_statuses", "disposal", "disposal_status",
            "depreciation",
        ]


class AssetWriteSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    revision = serializers.IntegerField(read_only=True)
    asset_no = serializers.CharField(required=False, allow_blank=True, max_length=80)
    configuration = serializers.JSONField(write_only=True, required=False)
    assignment = AssetAssignmentSerializer(write_only=True, required=False)
    tags = serializers.PrimaryKeyRelatedField(many=True, queryset=Tag.objects.all(), required=False, write_only=True)
    custom_values = serializers.JSONField(required=False, write_only=True)
    discard_incompatible_custom_values = serializers.BooleanField(required=False, default=False, write_only=True)
    asset_model = serializers.PrimaryKeyRelatedField(
        queryset=AssetModel.objects.all(),
        required=False,
        allow_null=True,
    )
    manufacturer = serializers.PrimaryKeyRelatedField(
        source="standalone_manufacturer",
        queryset=Manufacturer.objects.all(),
        required=False,
        allow_null=True,
    )
    device_type = serializers.PrimaryKeyRelatedField(
        source="standalone_device_type",
        queryset=DeviceType.objects.all(),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = Asset
        fields = ["id", "revision", "created_at", "updated_at", "asset_no", "name", "manufacturer", "device_type", "asset_data_center", "owning_department", "asset_model", "model_text", "warranty_months", "serial_number", "purpose", "status", "notes", "depreciation_start_date", "depreciation_years", "residual_rate", "depreciation_method", "configuration", "assignment", "tags", "custom_values", "discard_incompatible_custom_values"]
        read_only_fields = ["id", "revision", "created_at", "updated_at"]

    def get_fields(self):
        fields = super().get_fields()
        # Identifiers remain reserved by archived assets.
        from rest_framework.validators import UniqueValidator
        for key in ("asset_no", "serial_number"):
            for validator in fields[key].validators:
                if isinstance(validator, UniqueValidator):
                    validator.queryset = Asset.all_objects.all()
        return fields

    def to_representation(self, instance):
        instance.refresh_from_db()
        return super().to_representation(instance)


    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)
        data = data.copy()
        for field in (
            "depreciation_start_date",
            "depreciation_years",
            "residual_rate",
            "depreciation_method",
        ):
            if data.get(field) == "":
                data[field] = None
        return super().to_internal_value(data)


    def validate_asset_no(self, value):
        cleaned = str(value or "").strip()
        if not cleaned:
            return ""
        qs = Asset.all_objects.filter(asset_no=cleaned)
        if self.instance is not None:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("资产编号已存在")
        return cleaned

    def validate(self, attrs):
        from .asset_write_rules import validate_asset_write
        return validate_asset_write(attrs, instance=self.instance, initial_data=self.initial_data)


    def create(self, validated_data):
        from .asset_writes import create_asset
        return create_asset(validated_data, request=self.context.get("request"),
            record_audit=self.context.get("asset_write_audit", False))

    def update(self, instance, validated_data):
        from .asset_writes import update_asset
        return update_asset(instance, validated_data, request=self.context.get("request"),
            record_audit=self.context.get("asset_write_audit", False))


class InventoryScopePreviewQuerySerializer(serializers.Serializer):
    """Validated query parameters for the read-only inventory scope preview."""

    scope = serializers.ChoiceField(choices=tuple(InventoryTask.SCOPE), required=False)
    data_center = serializers.PrimaryKeyRelatedField(
        queryset=DataCenter.objects.all(),
        required=False,
        allow_null=True,
    )
    server_room = serializers.PrimaryKeyRelatedField(
        queryset=ServerRoom.objects.select_related("data_center"),
        required=False,
        allow_null=True,
    )

    def validate(self, attrs):
        scope = attrs.get("scope")
        data_center = attrs.get("data_center")
        server_room = attrs.get("server_room")
        if scope is None:
            if data_center is None:
                raise serializers.ValidationError({"scope": "请选择盘点范围"})
            scope = "server_room" if server_room is not None else "data_center"
            attrs["scope"] = scope

        if scope == "all_assets":
            if data_center is not None or server_room is not None:
                raise serializers.ValidationError({"scope": "全部资产范围不能同时指定数据中心或机房"})
            return attrs

        if data_center is None:
            raise serializers.ValidationError({"data_center": "指定位置范围必须选择数据中心"})
        if not data_center.is_active:
            raise serializers.ValidationError({"data_center": "停用的数据中心不能创建盘点任务"})
        if server_room is not None:
            if server_room.data_center_id != data_center.id:
                raise serializers.ValidationError({"server_room": "机房不属于所选数据中心"})
            if not server_room.is_active:
                raise serializers.ValidationError({"server_room": "停用的机房不能创建盘点任务"})
        if scope == "data_center" and server_room is not None:
            raise serializers.ValidationError({"server_room": "数据中心范围不能同时指定机房"})
        if scope == "server_room" and server_room is None:
            raise serializers.ValidationError({"server_room": "机房范围必须选择机房"})
        return attrs


class InventoryScopeLocationSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()


class InventoryScopePreviewSerializer(serializers.Serializer):
    scope = serializers.ChoiceField(choices=tuple(InventoryTask.SCOPE))
    data_center = InventoryScopeLocationSerializer(allow_null=True)
    server_room = InventoryScopeLocationSerializer(allow_null=True)
    scope_label = serializers.CharField()
    total = serializers.IntegerField()
    max_assets = serializers.IntegerField()
    racked = serializers.IntegerField()
    unracked = serializers.IntegerField()
    retired = serializers.IntegerField()
    unassigned = serializers.IntegerField()
    inactive_location = serializers.IntegerField()
    includes_unracked = serializers.BooleanField()
    warnings = serializers.ListField(child=serializers.CharField())


class InventoryResolutionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=tuple(INVENTORY_RESOLUTION_ACTION_LABELS.items()))
    note = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)
    asset_revision = serializers.IntegerField(min_value=1, required=False, help_text="更新资产台账时必填：本次核对读取的 asset_revision。")

    def validate(self, attrs):
        validate_inventory_resolution_request(
            attrs.get("action"),
            attrs.get("note", ""),
        )
        return attrs


class InventoryBulkResolutionSerializer(serializers.Serializer):
    revisions = serializers.DictField(child=serializers.IntegerField(min_value=1), help_text="每个盘点项核对时的 revision，键为 item_id。")
    item_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )
    action = serializers.ChoiceField(choices=InventoryItem.RESOLUTION_ACTION)
    note = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)

    def validate_item_ids(self, value):
        unique_ids = list(dict.fromkeys(value))
        if len(unique_ids) > 100:
            raise serializers.ValidationError("一次最多处理 100 条盘点异常")
        return unique_ids

    def validate(self, attrs):
        if set(attrs["revisions"]) != {str(item_id) for item_id in attrs["item_ids"]}:
            raise serializers.ValidationError({"revisions": "必须提供每个所选盘点项的核对版本，不能包含其他记录"})
        validate_inventory_resolution_request(
            attrs.get("action"),
            attrs.get("note", ""),
            bulk=True,
        )
        return attrs


class InventoryBulkResolutionResultSerializer(serializers.Serializer):
    item_id = serializers.IntegerField()
    asset_no = serializers.CharField()
    success = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)


class InventoryBulkResolutionResponseSerializer(serializers.Serializer):
    requested = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    results = InventoryBulkResolutionResultSerializer(many=True)


class InventoryBulkNormalSerializer(serializers.Serializer):
    item_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        allow_empty=False,
    )

    def validate_item_ids(self, value):
        unique_ids = list(dict.fromkeys(value))
        if len(unique_ids) > 100:
            raise serializers.ValidationError("一次最多标记 100 条盘点项")
        return unique_ids


class InventoryBulkNormalResultSerializer(serializers.Serializer):
    item_id = serializers.IntegerField()
    asset_no = serializers.CharField()
    success = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)


class InventoryBulkNormalResponseSerializer(serializers.Serializer):
    requested = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    results = InventoryBulkNormalResultSerializer(many=True)


class InventoryCurrentLocationSerializer(serializers.Serializer):
    data_center = serializers.CharField(allow_blank=True)
    server_room = serializers.CharField(allow_blank=True)
    rack_code = serializers.CharField(allow_blank=True)
    start_u = serializers.IntegerField(allow_null=True)
    end_u = serializers.IntegerField(allow_null=True)
    changed = serializers.BooleanField()


class InventoryCurrentAssetSerializer(serializers.Serializer):
    asset_no = serializers.CharField()
    name = serializers.CharField()
    serial_number = serializers.CharField(allow_blank=True, allow_null=True)


class InventoryItemSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    asset_revision = serializers.IntegerField(source="asset.revision", read_only=True)
    current_asset = InventoryCurrentAssetSerializer(source="asset", read_only=True)
    current_location = serializers.SerializerMethodField()
    actual_data_center_id = serializers.PrimaryKeyRelatedField(source="actual_data_center_ref", queryset=DataCenter.objects.all(), required=False, allow_null=True)
    task_name = serializers.CharField(source="task.name", read_only=True)
    asset_no = serializers.SerializerMethodField()
    asset_name = serializers.SerializerMethodField()
    device_type_name = serializers.SerializerMethodField()
    serial_number = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    checked_by_name = serializers.SerializerMethodField()
    system_data_center = serializers.SerializerMethodField()
    system_data_center_id = serializers.SerializerMethodField()
    system_server_room = serializers.SerializerMethodField()
    system_rack_code = serializers.SerializerMethodField()
    system_start_u = serializers.SerializerMethodField()
    system_end_u = serializers.SerializerMethodField()
    actual_data_center = serializers.SerializerMethodField()
    actual_server_room = serializers.SerializerMethodField()
    actual_rack_code = serializers.SerializerMethodField()
    resolution_status_label = serializers.SerializerMethodField()
    resolution_action_label = serializers.SerializerMethodField()
    resolved_by_name = serializers.SerializerMethodField()

    @extend_schema_field(InventoryCurrentLocationSerializer)
    def get_current_location(self, obj):
        asset = obj.asset
        allocation = getattr(asset, "rack_allocation", None)
        rack = allocation.rack if allocation else None
        center = rack.room.data_center if rack else asset.asset_data_center
        snapshot = obj.system_snapshot or {}
        return {
            "data_center": center.name if center else "",
            "server_room": rack.room.name if rack else "",
            "rack_code": rack.code if rack else "",
            "start_u": allocation.start_u if allocation else None,
            "end_u": allocation.end_u if allocation else None,
            "changed": any(snapshot.get(key) != value for key, value in {
                "data_center_id": center.pk if center else None,
                "server_room_id": rack.room_id if rack else None,
                "rack_id": rack.pk if rack else None,
                "start_u": allocation.start_u if allocation else None,
                "end_u": allocation.end_u if allocation else None,
            }.items()),
        }

    def get_asset_no(self, obj) -> str:
        return self._snapshot(obj).get("asset_no", obj.asset.asset_no)

    def get_asset_name(self, obj) -> str:
        return self._snapshot(obj).get("name", obj.asset.name)

    def get_device_type_name(self, obj) -> str:
        return self._snapshot(obj).get("device_type_name", obj.asset.device_type.name if obj.asset.device_type else "")

    def get_serial_number(self, obj) -> str | None:
        return self._snapshot(obj).get("serial_number", obj.asset.serial_number)

    def get_actual_data_center(self, obj) -> str:
        return (obj.actual_location_snapshot or {}).get("data_center") or ""

    def get_actual_server_room(self, obj) -> str:
        return (obj.actual_location_snapshot or {}).get("server_room") or ""

    def get_actual_rack_code(self, obj) -> str:
        return (obj.actual_location_snapshot or {}).get("rack_code") or ""

    def get_status_label(self, obj) -> str:
        return INVENTORY_ITEM_STATUS_LABELS.get(obj.status, obj.status)

    def get_checked_by_name(self, obj) -> str:
        return (obj.checked_by.get_full_name() or obj.checked_by.username) if obj.checked_by else ""

    def get_resolution_status_label(self, obj) -> str:
        return INVENTORY_RESOLUTION_STATUS_LABELS.get(obj.resolution_status, obj.resolution_status)

    def get_resolution_action_label(self, obj) -> str:
        return INVENTORY_RESOLUTION_ACTION_LABELS.get(obj.resolution_action, "") if obj.resolution_action else ""

    def get_resolved_by_name(self, obj) -> str:
        return (obj.resolved_by.get_full_name() or obj.resolved_by.username) if obj.resolved_by else ""

    def _snapshot(self, obj):
        return obj.system_snapshot or {}

    def get_system_data_center(self, obj) -> str:
        return self._snapshot(obj).get("data_center", "")

    def get_system_data_center_id(self, obj) -> int | None:
        return self._snapshot(obj).get("data_center_id")

    def get_system_server_room(self, obj) -> str:
        return self._snapshot(obj).get("server_room", "")

    def get_system_rack_code(self, obj) -> str:
        return self._snapshot(obj).get("rack_code", "")

    def get_system_start_u(self, obj) -> int | None:
        return self._snapshot(obj).get("start_u")

    def get_system_end_u(self, obj) -> int | None:
        return self._snapshot(obj).get("end_u")

    def validate(self, attrs):
        from .inventory_writes import validate_inventory_observation
        request = self.context.get("request")
        return validate_inventory_observation(attrs, instance=self.instance, submitted_fields=self.initial_data,
            actor=getattr(request, "user", None), task=self.context.get("task"))

    class Meta:
        model = InventoryItem
        fields = [
            "id", "task", "task_name", "asset", "asset_no", "asset_name", "device_type_name", "serial_number", "current_location", "asset_revision", "current_asset",
            "system_data_center", "system_data_center_id", "system_server_room", "system_rack_code", "system_start_u", "system_end_u",
            "status", "status_label", "checked_at", "checked_by", "checked_by_name",
            "actual_rack", "actual_data_center", "actual_server_room", "actual_rack_code",
            "actual_start_u", "actual_end_u", "actual_placement", "actual_data_center_id", "actual_location_snapshot", "notes",
            "resolution_status", "resolution_status_label", "resolution_action", "resolution_action_label",
            "resolution_note", "resolved_by", "resolved_by_name", "resolved_at",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "task", "task_name", "asset", "asset_no", "asset_name", "device_type_name", "serial_number",
            "system_data_center", "system_server_room", "system_rack_code", "system_start_u", "system_end_u",
            "status_label", "checked_at", "checked_by", "checked_by_name", "actual_data_center",
            "actual_server_room", "actual_rack_code", "actual_location_snapshot", "resolution_status", "resolution_status_label",
            "resolution_action", "resolution_action_label", "resolution_note", "resolved_by",
            "resolved_by_name", "resolved_at", "created_at", "updated_at",
        ]


class InventoryItemPageSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True, required=False)
    previous = serializers.URLField(allow_null=True, required=False)
    results = InventoryItemSerializer(many=True)


class InventoryTaskSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    def create(self, validated_data):
        from .inventory_writes import create_inventory_task
        request = self.context.get("request")
        if request is None:
            raise serializers.ValidationError({"detail": "盘点任务必须通过已授权的领域入口创建"})
        return create_inventory_task(validated_data=validated_data, actor=request.user, request=request)

    start_at = SystemDateTimeInputField()
    end_at = SystemDateTimeInputField()
    inspector = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True), required=False)
    scope = serializers.ChoiceField(choices=tuple(InventoryTask.SCOPE), required=False)
    data_center_name = serializers.CharField(source="data_center.name", read_only=True, allow_null=True)
    server_room_name = serializers.CharField(source="server_room.name", read_only=True, allow_null=True)
    inspector_name = serializers.SerializerMethodField()
    summary = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    def get_inspector_name(self, obj) -> str:
        return obj.inspector.get_full_name() or obj.inspector.username

    def get_can_delete(self, obj) -> bool:
        if hasattr(obj, "summary_total"):
            return obj.status == "in_progress" and obj.summary_pending == obj.summary_total and not obj.has_inventory_resolution
        return inventory_task_can_delete(obj)

    def get_summary(self, obj) -> dict[str, Any]:
        if hasattr(obj, "summary_total"):
            total = obj.summary_total
            checked = total - obj.summary_pending
            return {
                "total": total,
                "checked": checked,
                "pending": obj.summary_pending,
                "normal": obj.summary_normal,
                "exceptions": checked - obj.summary_normal,
                "location_mismatch": obj.summary_location_mismatch,
                "not_found": obj.summary_not_found,
                "info_mismatch": obj.summary_info_mismatch,
                "other": obj.summary_other,
                "resolution_pending": obj.summary_resolution_pending,
                "resolution_resolved": obj.summary_resolution_resolved,
                "completion_rate": round(checked / total * 100, 1) if total else 0,
            }

        prefetched = getattr(obj, "_prefetched_objects_cache", {}).get("items")
        if prefetched is not None:
            counts = Counter(item.status for item in prefetched)
            resolution_counts = Counter(
                item.resolution_status
                for item in prefetched
                if item.status not in {"pending", "normal"}
            )
        else:
            rows = obj.items.values("status", "resolution_status").annotate(count=Count("id"))
            counts = Counter()
            resolution_counts = Counter()
            for row in rows:
                counts[row["status"]] += row["count"]
                if row["status"] not in {"pending", "normal"}:
                    resolution_counts[row["resolution_status"]] += row["count"]
        total = sum(counts.values())
        checked = total - counts.get("pending", 0)
        exceptions = total - counts.get("pending", 0) - counts.get("normal", 0)
        return {
            "total": total,
            "checked": checked,
            "pending": counts.get("pending", 0),
            "normal": counts.get("normal", 0),
            "exceptions": exceptions,
            "location_mismatch": counts.get("location_mismatch", 0),
            "not_found": counts.get("not_found", 0),
            "info_mismatch": counts.get("info_mismatch", 0),
            "other": counts.get("other", 0),
            "resolution_pending": resolution_counts.get("pending", 0),
            "resolution_resolved": resolution_counts.get("resolved", 0),
            "completion_rate": round(checked / total * 100, 1) if total else 0,
        }

    def validate(self, attrs):
        from .inventory_writes import validate_inventory_task
        return validate_inventory_task(attrs, instance=self.instance)

    class Meta:
        model = InventoryTask
        fields = [
            "id", "name", "scope", "data_center", "data_center_name", "server_room", "server_room_name",
            "inspector", "inspector_name", "start_at", "end_at", "status", "completed_at", "notes",
            "summary", "can_delete", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "data_center_name", "server_room_name", "inspector_name", "status", "completed_at", "summary", "can_delete", "created_at", "updated_at"]


class RackUnitReservationSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.username", read_only=True, allow_null=True)
    closed_by_name = serializers.CharField(source="closed_by.username", read_only=True, allow_null=True)
    units = serializers.IntegerField(read_only=True)

    class Meta:
        model = RackUnitReservation
        fields = ["id", "revision", "rack", "start_u", "end_u", "units", "purpose", "status", "created_by_name", "closed_by_name", "created_at", "closed_at"]
        read_only_fields = fields


class RackUnitReservationInputSerializer(serializers.Serializer):
    start_u = serializers.IntegerField(min_value=1, max_value=32767)
    end_u = serializers.IntegerField(min_value=1, max_value=32767)
    purpose = serializers.CharField(max_length=200, trim_whitespace=True)

    def validate(self, attrs):
        if attrs["end_u"] < attrs["start_u"]:
            raise serializers.ValidationError({"end_u": "结束 U 位不能小于起始 U 位"})
        return attrs


class RackSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    allocations = RackUnitAllocationSerializer(many=True, read_only=True)
    data_center_name = serializers.CharField(source="room.data_center.name", read_only=True)
    server_room_name = serializers.CharField(source="room.name", read_only=True)
    assets_count = serializers.SerializerMethodField()
    used_u = serializers.SerializerMethodField()
    free_u = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    reservations = serializers.SerializerMethodField()
    reserved_u = serializers.SerializerMethodField()

    @extend_schema_field(RackUnitReservationSerializer(many=True))
    def get_reservations(self, obj):
        from .physical_location import active_rack_reservations
        return RackUnitReservationSerializer(active_rack_reservations(obj), many=True).data

    def get_reserved_u(self, obj) -> int | None:
        from .physical_location import active_rack_reservations
        return sum(row.units for row in active_rack_reservations(obj))

    def to_representation(self, instance):
        from .data_scope import serialization_scope, scoped
        scope = serialization_scope(self.context)
        data = super().to_representation(instance)
        data["occupancy_restricted"] = scope is not None and not scope.full_department_access(center_id=instance.room.data_center_id)
        if data["occupancy_restricted"]:
            # Keep an authorized subset as business records, never as a complete U map.
            request = self.context.get("request")
            readable = set(scoped(Asset.all_objects.filter(pk__in=[row["asset"] for row in data["allocations"]]), user=request.user if request is not None else None).values_list("pk", flat=True))
            data["allocations"] = [row for row in data["allocations"] if row["asset"] in readable]
            data["reservations"] = []
            for key in ("assets_count", "used_u", "free_u", "reserved_u"):
                data[key] = None
        return data

    def get_assets_count(self, obj) -> int | None:
        return len(obj.allocations.all())

    def get_used_u(self, obj) -> int | None:
        from .physical_location import active_rack_reservations
        return rack_effective_used_u(obj.allocations.all(), obj.total_u or 0, reservations=active_rack_reservations(obj))

    def get_free_u(self, obj) -> int | None:
        return max((obj.total_u or 0) - self.get_used_u(obj), 0)

    def get_status_label(self, obj) -> str:
        return RACK_STATUS_LABELS.get(obj.status, obj.status)

    class Meta:
        model = Rack
        fields = [
            "id", "created_at", "updated_at", "room", "code", "name", "rack_type",
            "owner_name", "notes", "total_u", "is_active", "status", "status_label",
            "data_center_name", "server_room_name", "assets_count", "used_u", "free_u", "allocations", "reservations", "reserved_u",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "data_center_name", "server_room_name", "assets_count", "used_u", "free_u", "status_label", "allocations"]

    def validate_code(self, value):
        value = (value or "").strip()
        if not value:
            raise serializers.ValidationError("机柜编号不能为空")
        return value

    def validate(self, attrs):
        room = attrs.get("room", self.instance.room if self.instance else None)
        code = attrs.get("code", self.instance.code if self.instance else "")
        total_u = attrs.get("total_u", self.instance.total_u if self.instance else 45)
        queryset = Rack.objects.filter(room=room, code__iexact=code)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)
            highest_u = self.instance.allocations.order_by("-end_u").values_list("end_u", flat=True).first() or 0
            if total_u < highest_u:
                raise serializers.ValidationError({"total_u": f"机柜已有设备占用到 U{highest_u}，容量不能小于该位置"})
            reservation_end = self.instance.unit_reservations.filter(status="active").order_by("-end_u").values_list("end_u", flat=True).first() or 0
            if total_u < reservation_end:
                raise serializers.ValidationError({"total_u": f"机柜仍有 U{reservation_end} 的有效预留，请先释放预留"})
        if total_u < 1:
            raise serializers.ValidationError({"total_u": "机柜总 U 位数必须大于等于 1"})
        if queryset.exists():
            raise serializers.ValidationError({"code": "该机房下已存在同编号机柜"})
        if room and not room.is_active and (
            self.instance is None or room.id != self.instance.room_id
        ):
            raise serializers.ValidationError({"room": "停用的机房不能新增或接收机柜"})
        if room and not room.data_center.is_active and (
            self.instance is None or room.id != self.instance.room_id
        ):
            raise serializers.ValidationError({"room": "停用的数据中心不能新增或接收机柜"})
        status = attrs.get("status", self.instance.status if self.instance else "in_use")
        if "is_active" in attrs and "status" not in attrs:
            status = "in_use" if attrs["is_active"] else "disabled"
            attrs["status"] = status
        attrs["is_active"] = status != "disabled"
        if status not in RACK_STATUS_VALUES:
            raise serializers.ValidationError({"status": "机柜状态不正确"})
        return attrs

    def update(self, instance, validated_data):
        room = validated_data.get("room")
        location_submitted = "room" in self.initial_data
        with transaction.atomic():
            if location_submitted and room is not None:
                try:
                    instance = update_rack(
                        rack_id=instance.pk,
                        changes=validated_data,
                    )
                except DjangoValidationError as exc:
                    detail = exc.message_dict if hasattr(exc, "message_dict") else {"detail": exc.messages}
                    raise serializers.ValidationError(detail) from exc
            else:
                instance = super().update(instance, validated_data)
        return instance


class RackOptionSerializer(serializers.ModelSerializer):
    data_center_name = serializers.CharField(source="room.data_center.name", read_only=True)
    server_room_name = serializers.CharField(source="room.name", read_only=True)
    status_label = serializers.SerializerMethodField()

    def get_status_label(self, obj) -> str:
        return RACK_STATUS_LABELS.get(obj.status, obj.status)

    class Meta:
        model = Rack
        fields = [
            "id", "room", "code", "name", "total_u", "is_active", "status", "status_label",
            "data_center_name", "server_room_name",
        ]
        read_only_fields = fields


class AuditLogSerializer(serializers.ModelSerializer):
    actor_username = serializers.CharField(source="actor.username", read_only=True, allow_null=True)
    actor_display_name = serializers.SerializerMethodField()

    def get_actor_display_name(self, obj) -> str:
        return (obj.actor.get_full_name() or obj.actor.username) if obj.actor else "已删除账号"

    class Meta:
        model = AuditLog
        fields = [
            "id", "actor", "actor_username", "actor_display_name", "action",
            "resource_type", "resource_id", "payload", "created_at",
        ]
        read_only_fields = fields


class AssetTimelineActorSerializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True, read_only=True)
    username = serializers.CharField(allow_null=True, read_only=True)
    display_name = serializers.CharField(allow_null=True, read_only=True)


class AssetTimelineChangeSerializer(serializers.Serializer):
    field = serializers.CharField(read_only=True)
    label = serializers.CharField(allow_null=True, read_only=True)
    before = serializers.JSONField(allow_null=True, read_only=True)
    after = serializers.JSONField(allow_null=True, read_only=True)


class AssetTimelineSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    timestamp = serializers.DateTimeField(read_only=True)
    event_type = serializers.ChoiceField(
        choices=[
            "created",
            "updated",
            "lifecycle",
            "placement",
            "assignment",
            "maintenance",
            "inventory",
            "attachment",
            "other",
        ],
        read_only=True,
    )
    action = serializers.CharField(read_only=True)
    title = serializers.CharField(read_only=True)
    summary = serializers.CharField(read_only=True)
    actor = AssetTimelineActorSerializer(allow_null=True, read_only=True)
    changes = AssetTimelineChangeSerializer(many=True, read_only=True)
    metadata = serializers.JSONField(read_only=True)


class NotificationDeliverySerializer(serializers.ModelSerializer):
    delivery_type = serializers.SerializerMethodField()

    def get_delivery_type(self, obj) -> str:
        return "daily_digest"

    class Meta:
        model = NotificationDelivery
        fields = [
            "id", "delivery_type", "window_date", "status", "attempts",
            "attempted_at", "sent_at", "recipient_count", "error_code",
            "created_at", "updated_at",
        ]
        read_only_fields = fields


class FaultEventSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    repair_round_count = serializers.IntegerField(source="repairs.count", read_only=True)
    occurred_at = SystemDateTimeInputField()
    reported_at = SystemDateTimeInputField(required=False, allow_null=True)
    asset_no = serializers.CharField(source="asset.asset_no", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    repair = serializers.SerializerMethodField()

    def get_repair(self, obj) -> dict[str, Any] | None:
        repair = getattr(obj, "repair", None)
        return RepairRecordSerializer(repair).data if repair else None

    def validate(self, attrs):
        from .repair_writes import validate_fault_write
        return validate_fault_write(attrs, instance=self.instance, initial_data=self.initial_data)

    class Meta:
        model = FaultEvent
        fields = ["id", "created_at", "updated_at", "asset", "asset_no", "asset_name", "occurred_at", "reported_at", "resolved_at", "reason", "description", "is_closed", "repair", "repair_round_count"]
        read_only_fields = ["id", "created_at", "updated_at", "asset_no", "asset_name", "resolved_at", "is_closed", "repair"]


class RepairRecordSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    is_current = serializers.SerializerMethodField()

    @extend_schema_field(serializers.BooleanField())
    def get_is_current(self, obj):
        current = obj.fault.repair
        return bool(current and current.pk == obj.pk)

    started_at = SystemDateTimeInputField(required=False, allow_null=True)
    finished_at = SystemDateTimeInputField(required=False, allow_null=True)

    def validate(self, attrs):
        from .repair_writes import validate_repair_write
        return validate_repair_write(attrs, instance=self.instance)

    cost = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = RepairRecord
        # The round is server assigned under the fault lock. A preliminary POST
        # may fill a usage-started draft, so a create-time unique check is wrong.
        validators = []
        fields = ["id", "fault", "provider", "started_at", "finished_at", "cost", "notes", "created_at", "updated_at", "round_number", "previous_round", "origin", "opened_by", "opened_by_name", "completed_by", "completed_by_name", "is_current"]
        read_only_fields = ["id", "created_at", "updated_at", "round_number", "previous_round", "origin", "opened_by", "opened_by_name", "completed_by", "completed_by_name", "is_current"]


class RepairPartUsageSerializer(serializers.ModelSerializer):
    source_label = serializers.SerializerMethodField()
    unit = serializers.CharField(source="part_unit", read_only=True)
    unit_label = serializers.SerializerMethodField()
    stock_location = serializers.SerializerMethodField()

    def get_source_label(self, obj) -> str:
        return REPAIR_PART_USAGE_SOURCE_LABELS.get(obj.source, obj.source)

    def get_unit_label(self, obj) -> str:
        return SPARE_UNIT_LABELS.get(obj.part_unit, obj.part_unit)

    def get_stock_location(self, obj) -> str:
        if obj.source != RepairPartUsage.INTERNAL_STOCK:
            return ""
        names = [item for item in (obj.stock_data_center_name, obj.stock_server_room_name) if item]
        return " / ".join(names)

    class Meta:
        model = RepairPartUsage
        fields = [
            "id", "fault", "repair", "round_link", "source", "source_label", "spare_part", "part_code", "part_name",
            "part_model", "unit", "unit_label", "spare_stock", "stock_location",
            "stock_data_center_name", "stock_server_room_name", "vendor_name", "quantity", "notes",
            "operator", "operator_name", "created_at",
        ]
        read_only_fields = fields


class RepairPartUsageCreateSerializer(serializers.Serializer):
    repair_id = serializers.IntegerField(min_value=1, allow_null=True, required=False)
    source = serializers.ChoiceField(choices=REPAIR_PART_USAGE_SOURCE_VALUES)
    spare_part_id = serializers.PrimaryKeyRelatedField(
        source="spare_part",
        queryset=SparePart.objects.all(),
        required=False,
        allow_null=True,
    )
    spare_stock_id = serializers.PrimaryKeyRelatedField(
        source="spare_stock",
        queryset=SpareStock.objects.select_related("part", "data_center", "server_room"),
        required=False,
        allow_null=True,
    )
    part_code = serializers.CharField(required=False, allow_blank=True, max_length=80)
    part_name = serializers.CharField(required=False, allow_blank=True, max_length=160)
    part_model = serializers.CharField(required=False, allow_blank=True, max_length=160)
    vendor_name = serializers.CharField(required=False, allow_blank=True, max_length=160)
    quantity = serializers.IntegerField(min_value=1)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        from .stock import validate_repair_usage
        return validate_repair_usage(attrs)


class AssetPlacementSerializer(serializers.Serializer):
    rack_id = serializers.IntegerField(min_value=1, allow_null=True)
    start_u = serializers.IntegerField(min_value=1, required=False)
    end_u = serializers.IntegerField(min_value=1, required=False)
    note = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    reservation_id = serializers.IntegerField(min_value=1, required=False)

    def validate(self, attrs):
        if attrs["rack_id"] is None:
            if "start_u" in attrs or "end_u" in attrs or "reservation_id" in attrs:
                raise serializers.ValidationError({"rack_id": "下架不应携带 U 位"})
        elif "start_u" not in attrs or "end_u" not in attrs:
            raise serializers.ValidationError({"start_u": "上架必须指定完整的起止 U 位"})
        return attrs


class RackPlacementOptionsSerializer(serializers.Serializer):
    asset_id = serializers.IntegerField(min_value=1, required=False)
    reservation_id = serializers.IntegerField(min_value=1, required=False)


class RackCapacityPlanQuerySerializer(serializers.Serializer):
    rack_ids = serializers.CharField(max_length=80)
    height_u = serializers.IntegerField(min_value=1, max_value=32767)
    quantity = serializers.IntegerField(min_value=1, max_value=500)

    def validate_rack_ids(self, value):
        import re
        parts = value.split(",")
        if not 1 <= len(parts) <= 4 or any(not re.fullmatch(r"[1-9][0-9]*", part) for part in parts):
            raise serializers.ValidationError("请选择 1–4 个不同机柜")
        ids = [int(part) for part in parts]
        if len(set(ids)) != len(ids) or any(value > 9223372036854775807 for value in ids):
            raise serializers.ValidationError("机柜编号无效或重复")
        return ids


class AssetBatchCreateCommonSerializer(serializers.Serializer):
    name_prefix = serializers.CharField(required=False, allow_blank=True, max_length=120)
    asset_model = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    manufacturer = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    device_type = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    model_text = serializers.CharField(required=False, allow_blank=True, max_length=160)
    asset_data_center = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    owning_department = serializers.IntegerField(required=False, allow_null=True, min_value=1)
    warranty_months = serializers.IntegerField(required=False, allow_null=True, min_value=0)
    purpose = serializers.CharField(required=False, allow_blank=True, max_length=255)
    status = serializers.ChoiceField(choices=DEFAULT_ASSET_STATUS_CHOICES, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)
    tags = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        required=False,
        allow_empty=True,
    )
    custom_values = serializers.JSONField(required=False)
    configuration = serializers.DictField(required=False)


class AssetBatchCreateItemSerializer(serializers.Serializer):
    asset_no = serializers.CharField(required=False, allow_blank=True, max_length=80)
    name = serializers.CharField(required=False, allow_blank=True, max_length=160)
    serial_number = serializers.CharField(required=False, allow_blank=True, max_length=160)
    business_ip = serializers.CharField(required=False, allow_blank=True, max_length=64)
    management_ip = serializers.CharField(required=False, allow_blank=True, max_length=64)
    oob_ip = serializers.CharField(required=False, allow_blank=True, max_length=64)
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class AssetBatchCreateSerializer(serializers.Serializer):
    common = AssetBatchCreateCommonSerializer()
    items = serializers.ListField(
        child=AssetBatchCreateItemSerializer(),
        min_length=1,
        max_length=100,
    )


class SupplierSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    supplier_type_label = serializers.CharField(source="get_supplier_type_display", read_only=True)
    contracts_count = serializers.SerializerMethodField()

    def get_contracts_count(self, obj) -> int:
        annotated = getattr(obj, "contracts_count", None)
        if annotated is not None:
            return int(annotated)
        return obj.service_contracts.count()

    def validate_name(self, value):
        cleaned = str(value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("供应商名称不能为空")
        return cleaned

    def validate_code(self, value):
        return str(value or "").strip()

    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "code",
            "supplier_type",
            "supplier_type_label",
            "contact_name",
            "contact_phone",
            "contact_email",
            "address",
            "website",
            "is_active",
            "notes",
            "contracts_count",
            "revision",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "supplier_type_label", "contracts_count", "revision", "created_at", "updated_at"]


class ServiceContractAssetItemSerializer(serializers.ModelSerializer):
    asset_id = serializers.IntegerField(source="asset.id", read_only=True)
    asset_no = serializers.CharField(source="asset.asset_no", read_only=True)
    asset_name = serializers.CharField(source="asset.name", read_only=True)
    status = serializers.CharField(source="asset.status", read_only=True)
    serial_number = serializers.CharField(source="asset.serial_number", read_only=True)
    model_name = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()
    warranty_expiry = serializers.SerializerMethodField()

    def get_model_name(self, obj) -> str:
        asset = obj.asset
        if asset.asset_model_id and asset.asset_model:
            return asset.asset_model.name
        return asset.model_text or ""

    def get_location(self, obj) -> str:
        asset = obj.asset
        alloc = getattr(asset, "rack_allocation", None)
        if alloc and alloc.rack_id:
            rack = alloc.rack
            dc = rack.room.data_center.name if rack.room_id and rack.room.data_center_id else ""
            room = rack.room.name if rack.room_id else ""
            u_range = f"U{alloc.start_u}" if alloc.start_u == alloc.end_u else f"U{alloc.start_u}-U{alloc.end_u}"
            return " / ".join(part for part in (dc, room, rack.code, u_range) if part)
        if asset.asset_data_center_id and asset.asset_data_center:
            return asset.asset_data_center.name
        return ""

    def get_warranty_expiry(self, obj):
        mc = getattr(obj.asset, "maintenance", None)
        return mc.expiry_date.isoformat() if mc and mc.expiry_date else None

    class Meta:
        model = ServiceContractAsset
        fields = [
            "id",
            "asset_id",
            "asset_no",
            "asset_name",
            "status",
            "serial_number",
            "model_name",
            "location",
            "warranty_expiry",
            "created_at",
        ]


class ServiceContractAttachmentSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    def get_download_url(self, obj) -> str:
        return f"/service-contracts/{obj.contract_id}/attachments/{obj.pk}/download/"

    class Meta:
        model = ServiceContractAttachment
        fields = [
            "id",
            "contract",
            "original_filename",
            "content_type",
            "size_bytes",
            "note",
            "uploaded_by_name",
            "uploaded_at",
            "download_url",
        ]
        read_only_fields = fields


class ServiceContractSerializer(ResourceRevisionSerializerMixin, serializers.ModelSerializer):
    supplier_name = serializers.SerializerMethodField()
    resolved_provider_name = serializers.CharField(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    assets_count = serializers.SerializerMethodField()
    attachments_count = serializers.SerializerMethodField()
    days_remaining = serializers.SerializerMethodField()

    def get_supplier_name(self, obj) -> str:
        return obj.supplier.name if obj.supplier_id and obj.supplier else ""

    def get_assets_count(self, obj) -> int:
        annotated = getattr(obj, "assets_count", None)
        if annotated is not None:
            return int(annotated)
        return obj.contract_assets.count()

    def get_attachments_count(self, obj) -> int:
        annotated = getattr(obj, "attachments_count", None)
        if annotated is not None:
            return int(annotated)
        return obj.attachments.count()

    def get_days_remaining(self, obj):
        if not obj.expiry_date:
            return None
        return (obj.expiry_date - system_localdate()).days

    def validate_contract_no(self, value):
        cleaned = str(value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("合同编号不能为空")
        return cleaned

    def validate_name(self, value):
        cleaned = str(value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("合同名称不能为空")
        return cleaned

    def validate(self, attrs):
        start_date = attrs.get("start_date", getattr(self.instance, "start_date", None))
        expiry_date = attrs.get("expiry_date", getattr(self.instance, "expiry_date", None))
        if start_date and expiry_date and expiry_date < start_date:
            raise serializers.ValidationError({"expiry_date": "合同到期日不能早于开始日"})
        amount = attrs.get("amount", getattr(self.instance, "amount", None))
        if amount is not None and amount < 0:
            raise serializers.ValidationError({"amount": "合同金额不能为负数"})
        return attrs

    class Meta:
        model = ServiceContract
        fields = [
            "id",
            "contract_no",
            "name",
            "supplier",
            "supplier_name",
            "provider_name",
            "resolved_provider_name",
            "start_date",
            "expiry_date",
            "amount",
            "sla_level",
            "status",
            "status_label",
            "notes",
            "assets_count",
            "attachments_count",
            "days_remaining",
            "revision",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "supplier_name",
            "resolved_provider_name",
            "status_label",
            "assets_count",
            "attachments_count",
            "days_remaining",
            "revision",
            "created_at",
            "updated_at",
        ]


class ServiceContractDetailSerializer(ServiceContractSerializer):
    bound_assets = serializers.SerializerMethodField()
    attachments = ServiceContractAttachmentSerializer(many=True, read_only=True)

    def get_bound_assets(self, obj):
        request = self.context.get("request")
        qs = obj.contract_assets.select_related(
            "asset",
            "asset__asset_model",
            "asset__asset_data_center",
            "asset__maintenance",
            "asset__rack_allocation__rack__room__data_center",
        ).filter(asset__archived_at__isnull=True)
        if request is not None and getattr(request, "user", None) is not None:
            from .data_scope import scoped
            allowed_ids = scoped(Asset.objects.all(), user=request.user).values_list("pk", flat=True)
            qs = qs.filter(asset_id__in=allowed_ids)
        return ServiceContractAssetItemSerializer(qs, many=True).data

    class Meta(ServiceContractSerializer.Meta):
        fields = ServiceContractSerializer.Meta.fields + ["bound_assets", "attachments"]


class ServiceContractBindAssetsSerializer(serializers.Serializer):
    asset_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1),
        min_length=1,
        max_length=200,
    )
    sync_maintenance = serializers.BooleanField(required=False, default=True)


class ServiceContractRenewSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=["extend_months", "set_expiry_date"])
    extend_months = serializers.IntegerField(min_value=1, max_value=120, required=False, allow_null=True)
    new_expiry_date = serializers.DateField(required=False, allow_null=True)
    contract_no = serializers.CharField(max_length=100, required=False, allow_blank=True)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, allow_null=True, min_value=Decimal("0"))
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    sync_assets = serializers.BooleanField(required=False, default=True)

    def validate(self, attrs):
        if attrs["mode"] == "extend_months":
            if not attrs.get("extend_months"):
                raise serializers.ValidationError({"extend_months": "请填写续保月数"})
        else:
            if not attrs.get("new_expiry_date"):
                raise serializers.ValidationError({"new_expiry_date": "请选择新的合同到期日"})
        return attrs
