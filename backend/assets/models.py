from ipaddress import ip_address as parse_ip_address
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db import models, transaction
from django.core.exceptions import ValidationError
from django.db.models import Value
from django.db.models.functions import Coalesce, NullIf
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.utils import timezone


def normalize_network_address(value, *, allow_blank=False):
    """Return the canonical textual form used for an asset IP address."""
    text = "" if value is None else str(value).strip()
    if not text:
        if allow_blank:
            return None
        raise ValidationError("网络地址不能为空")
    try:
        return parse_ip_address(text).compressed
    except ValueError as exc:
        raise ValidationError("IP 地址格式不正确") from exc


class Timestamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class RevisionQuerySet(models.QuerySet):
    def update(self, **kwargs):
        kwargs.setdefault("revision", models.F("revision") + 1)
        return super().update(**kwargs)


class RevisionedModel(models.Model):
    revision = models.PositiveBigIntegerField(default=1, editable=False)
    objects = RevisionQuerySet.as_manager()

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if not self._state.adding and (update_fields is None or update_fields):
            self.revision = models.F("revision") + 1
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"revision"}
        super().save(*args, **kwargs)
        self.refresh_from_db(fields=["revision"])

    class Meta:
        abstract = True


class RevisionedTimestamped(RevisionedModel, Timestamped):
    class Meta:
        abstract = True


class Department(RevisionedTimestamped):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=50, unique=True)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT)

    def __str__(self):
        return self.name


class DataCenter(RevisionedTimestamped):
    name = models.CharField(max_length=120, unique=True)
    address = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class ServerRoom(RevisionedTimestamped):
    data_center = models.ForeignKey(DataCenter, on_delete=models.PROTECT, related_name="rooms")
    name = models.CharField(max_length=120)
    is_active = models.BooleanField(default=True)
    owner_name = models.CharField(max_length=120, blank=True)
    contact_phone = models.CharField(max_length=50, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["data_center", "name"], name="uniq_room_per_dc")]

    def __str__(self):
        return f"{self.data_center} / {self.name}"


class Rack(RevisionedTimestamped):
    room = models.ForeignKey(ServerRoom, on_delete=models.PROTECT, related_name="racks")
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=120, blank=True)
    rack_type = models.CharField(max_length=80, default="标准机柜", blank=True)
    owner_name = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)
    total_u = models.PositiveSmallIntegerField(default=45)
    is_active = models.BooleanField(default=True)
    STATUS = [("in_use", "使用中"), ("reserved", "预留"), ("disabled", "停用")]
    status = models.CharField(max_length=20, choices=STATUS, default="in_use")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["room", "code"], name="uniq_rack_per_room")]

    def __str__(self):
        return self.code


class RackUnitReservation(RevisionedTimestamped):
    rack = models.ForeignKey(Rack, on_delete=models.CASCADE, related_name="unit_reservations")
    start_u = models.PositiveSmallIntegerField()
    end_u = models.PositiveSmallIntegerField()
    purpose = models.CharField(max_length=200)
    status = models.CharField(max_length=16, choices=[("active", "预留中"), ("released", "已释放"), ("consumed", "已使用")], default="active")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="rack_reservations")
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="closed_rack_reservations")
    closed_at = models.DateTimeField(null=True, blank=True)
    consumed_asset = models.ForeignKey("Asset", null=True, blank=True, on_delete=models.SET_NULL, related_name="consumed_rack_reservations")

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["rack", "status"], name="assets_rack_res_status_idx")]
        constraints = [models.CheckConstraint(condition=models.Q(start_u__gte=1, end_u__gte=models.F("start_u")), name="rack_res_valid_u_range")]

    @property
    def units(self):
        return self.end_u - self.start_u + 1


class Manufacturer(RevisionedTimestamped):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=80, unique=True, null=True, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class DeviceType(RevisionedTimestamped):
    name = models.CharField(max_length=80, unique=True)
    color = models.CharField(max_length=7, default="#1677EF")
    is_active = models.BooleanField(default=True)
    default_fieldset = models.ForeignKey(
        "CustomFieldSet",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="default_for_device_types",
    )

    def __str__(self):
        return self.name


class AssetModel(RevisionedTimestamped):
    """Canonical model metadata shared by every linked asset."""

    name = models.CharField(max_length=160)
    manufacturer = models.ForeignKey(
        Manufacturer,
        on_delete=models.PROTECT,
        related_name="asset_models",
    )
    device_type = models.ForeignKey(
        DeviceType,
        on_delete=models.PROTECT,
        related_name="asset_models",
    )
    fieldset = models.ForeignKey(
        "CustomFieldSet",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="asset_models",
    )
    model_number = models.CharField(max_length=160, blank=True)
    model_number_key = models.GeneratedField(
        expression=NullIf("model_number", Value("")),
        output_field=models.CharField(max_length=160, null=True),
        db_persist=True,
    )
    default_warranty_months = models.PositiveIntegerField(null=True, blank=True)
    expected_life_months = models.PositiveIntegerField(null=True, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "manufacturer__name", "id"]
        constraints = [
            models.UniqueConstraint(fields=["manufacturer", "name"], name="uniq_asset_model_name_per_manufacturer"),
            models.UniqueConstraint(
                fields=["manufacturer", "model_number_key"],
                name="uniq_asset_model_number_key_per_manufacturer",
            ),
        ]

    def __str__(self):
        return self.name


class CustomField(RevisionedTimestamped):
    FIELD_TYPES = [
        ("text", "单行文本"),
        ("textarea", "多行文本"),
        ("number", "数字"),
        ("date", "日期"),
        ("select", "下拉单选"),
        ("multiselect", "多选"),
        ("boolean", "是/否"),
    ]

    key = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    field_type = models.CharField(max_length=20, choices=FIELD_TYPES)
    default_value = models.CharField(max_length=255, blank=True)
    is_active = models.BooleanField(default=True)
    help_text = models.TextField(max_length=1000, blank=True, default="")
    placeholder = models.CharField(max_length=255, blank=True, default="")
    form_visible = models.BooleanField(default=True)
    detail_visible = models.BooleanField(default=True)
    list_visible = models.BooleanField(default=False)
    filterable = models.BooleanField(default=False)
    is_global = models.BooleanField(default=False)
    global_required = models.BooleanField(default=False)
    global_group = models.CharField(max_length=80, blank=True, default="")
    global_sort_order = models.PositiveIntegerField(default=0)
    validation_config = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class CustomFieldSet(RevisionedTimestamped):
    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class CustomFieldSetItem(Timestamped):
    fieldset = models.ForeignKey(CustomFieldSet, on_delete=models.CASCADE, related_name="items")
    field = models.ForeignKey(CustomField, on_delete=models.PROTECT, related_name="fieldset_items")
    required = models.BooleanField(default=False)
    group = models.CharField(max_length=80, blank=True, default="")
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["fieldset", "field"], name="uniq_custom_fieldset_field"),
        ]


class CustomFieldOption(RevisionedTimestamped):
    field = models.ForeignKey(CustomField, on_delete=models.CASCADE, related_name="options")
    value = models.CharField(max_length=120)
    label = models.CharField(max_length=120)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["field", "value"], name="uniq_custom_field_option_value"),
        ]


class Tag(RevisionedTimestamped):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class SparePartCategory(RevisionedTimestamped):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class SparePart(RevisionedTimestamped):
    class Unit(models.TextChoices):
        PIECE = "piece", "个"
        BLOCK = "block", "块"
        STICK = "stick", "条"
        ROOT = "root", "根"
        SET = "set", "套"
        PAIR = "pair", "对"
        BOX = "box", "盒"

    code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    category = models.ForeignKey(
        SparePartCategory,
        on_delete=models.PROTECT,
        related_name="spare_parts",
    )
    manufacturer = models.ForeignKey(
        Manufacturer,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spare_parts",
    )
    model = models.CharField(max_length=160, blank=True)
    specification = models.CharField(max_length=255, blank=True)
    unit = models.CharField(max_length=20, choices=Unit.choices, default=Unit.PIECE)
    safety_stock = models.PositiveIntegerField(default=0)
    storage_location = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name", "category__name", "id"]

    def __str__(self):
        return self.name


class SpareStock(Timestamped):
    part = models.ForeignKey(SparePart, on_delete=models.PROTECT, related_name="stocks")
    data_center = models.ForeignKey(DataCenter, on_delete=models.PROTECT, related_name="spare_stocks")
    server_room = models.ForeignKey(
        ServerRoom,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="spare_stocks",
    )
    quantity = models.PositiveIntegerField(default=0)
    # SQL UNIQUE constraints treat NULL values as distinct. A persisted,
    # database-generated sentinel makes the central bucket participate in the
    # same key without relying on application callers to normalize it.
    normalized_server_room_id = models.GeneratedField(
        expression=Coalesce("server_room_id", models.Value(0), output_field=models.BigIntegerField()),
        output_field=models.BigIntegerField(),
        db_persist=True,
    )

    class Meta:
        ordering = ["part__name", "data_center__name", "server_room__name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["part", "data_center", "normalized_server_room_id"],
                name="uniq_spare_stock_location_key",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gte=0),
                name="spare_stock_quantity_nonnegative",
            ),
        ]


class SpareStockTransaction(Timestamped):
    OPERATION_TYPES = [
        ("initial", "初始库存"),
        ("inbound", "入库"),
        ("outbound", "出库"),
        ("transfer", "调拨"),
        ("adjustment", "调整"),
        ("scrap", "报废"),
    ]

    part = models.ForeignKey(SparePart, on_delete=models.PROTECT, related_name="transactions")
    operation_type = models.CharField(max_length=20, choices=OPERATION_TYPES)
    quantity = models.PositiveIntegerField(default=0)
    quantity_delta = models.IntegerField()
    source_data_center = models.ForeignKey(
        DataCenter,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="spare_source_transactions",
    )
    source_server_room = models.ForeignKey(
        ServerRoom,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="spare_source_transactions",
    )
    target_data_center = models.ForeignKey(
        DataCenter,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="spare_target_transactions",
    )
    target_server_room = models.ForeignKey(
        ServerRoom,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="spare_target_transactions",
    )
    before_quantity = models.PositiveIntegerField(default=0)
    after_quantity = models.PositiveIntegerField(default=0)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spare_stock_transactions",
    )
    reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["part", "-created_at", "-id"], name="assets_stock_tx_part_idx"),
            models.Index(fields=["-created_at", "-id"], name="assets_stock_tx_recent_idx"),
        ]


class SoftwareLicense(RevisionedTimestamped):
    name = models.CharField(max_length=160)
    manufacturer = models.ForeignKey(
        Manufacturer,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="software_licenses",
    )
    license_type = models.CharField(max_length=80, blank=True)
    authorized_count = models.PositiveIntegerField(default=0)
    used_count = models.PositiveIntegerField(default=0)
    expiry_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["expiry_date", "name", "id"]
        indexes = [
            models.Index(fields=["expiry_date", "name", "id"], name="assets_license_expiry_idx"),
        ]

    def __str__(self):
        return self.name


class Person(RevisionedTimestamped):
    """A person who may use an asset, with an optional login account."""

    account = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="person",
    )
    name = models.CharField(max_length=160)
    employee_no = models.CharField(max_length=80, unique=True, null=True, blank=True)
    department = models.ForeignKey(
        Department,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="people",
    )
    email = models.EmailField(max_length=254, blank=True, default="")
    organization = models.CharField(max_length=160, blank=True)
    contact = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "employee_no", "id"]

    def display_name(self):
        return self.name

    def notification_email(self):
        """Return the current address used for operational email delivery."""

        direct_email = (self.email or "").strip().lower()
        if direct_email:
            return direct_email
        account = self.account if self.account_id else None
        return (getattr(account, "email", "") or "").strip().lower()

    def __str__(self):
        return self.display_name() or f"人员 #{self.pk}"


class AssetQuerySet(RevisionQuerySet):
    pass


class ActiveAssetManager(models.Manager.from_queryset(AssetQuerySet)):
    def get_queryset(self):
        return super().get_queryset().filter(archived_at__isnull=True)


class Asset(Timestamped):
    objects = ActiveAssetManager()
    all_objects = AssetQuerySet.as_manager()
    revision = models.PositiveBigIntegerField(default=1, editable=False)
    archived_at = models.DateTimeField(null=True, blank=True, db_index=True, editable=False)
    archive_snapshot = models.JSONField(default=dict, editable=False)
    STATUS = [("in_stock", "在库"), ("in_use", "在用"), ("idle", "闲置"), ("repair", "维修中"), ("retired", "已报废")]
    asset_no = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    serial_number = models.CharField(max_length=160, blank=True, unique=True, null=True)
    purpose = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="in_stock")
    status_before_repair = models.CharField(
        max_length=20,
        choices=STATUS,
        null=True,
        blank=True,
        default=None,
        editable=False,
        help_text="由故障维修生命周期维护的维修前资产状态快照",
    )
    depreciation_start_date = models.DateField(null=True, blank=True)
    depreciation_years = models.PositiveSmallIntegerField(null=True, blank=True)
    residual_rate = models.DecimalField(
        max_digits=5,
        decimal_places=4,
        null=True,
        blank=True,
    )
    DEPRECIATION_METHODS = [("straight_line", "直线法")]
    depreciation_method = models.CharField(
        max_length=20,
        choices=DEPRECIATION_METHODS,
        null=True,
        blank=True,
        default=None,
    )
    asset_data_center = models.ForeignKey(
        DataCenter,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="unmounted_assets",
        help_text="未上架资产的所属数据中心；已上架资产以机柜归属为准",
    )
    owning_department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.PROTECT,
        related_name="owned_assets",
        help_text="资产归属部门，独立于使用人的所属部门；空值表示待确认归属",
    )
    asset_model = models.ForeignKey(
        AssetModel,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assets",
        help_text="结构化资产型号；关联后实时使用型号的厂商、设备类型和字段集",
    )
    model_text = models.CharField(max_length=160, blank=True)
    standalone_manufacturer = models.ForeignKey(
        Manufacturer,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="standalone_assets",
    )
    standalone_device_type = models.ForeignKey(
        DeviceType,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="standalone_assets",
    )
    warranty_months = models.PositiveIntegerField(null=True, blank=True)
    assigned_person = models.ForeignKey(
        "Person",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assigned_assets",
        help_text="当前使用人；指定、归还和转交通过使用人操作维护",
    )
    notes = models.TextField(blank=True)

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if not self._state.adding and (update_fields is None or update_fields):
            self.revision = models.F("revision") + 1
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"revision"}
        super().save(*args, **kwargs)
        self.refresh_from_db(fields=["revision"])

    class Meta:
        base_manager_name = "all_objects"
        default_manager_name = "objects"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        asset_model__isnull=False,
                        standalone_manufacturer__isnull=True,
                        standalone_device_type__isnull=True,
                        model_text="",
                    )
                    | models.Q(asset_model__isnull=True, standalone_device_type__isnull=False)
                ),
                name="asset_model_or_standalone_metadata",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "asset_no", "id"], name="assets_asset_status_no_idx"),
        ]

    @property
    def resolved_manufacturer(self):
        return self.asset_model.manufacturer if self.asset_model_id else self.standalone_manufacturer

    @property
    def manufacturer(self):
        return self.resolved_manufacturer

    @property
    def manufacturer_id(self):
        manufacturer = self.resolved_manufacturer
        return manufacturer.pk if manufacturer is not None else None

    @property
    def resolved_device_type(self):
        return self.asset_model.device_type if self.asset_model_id else self.standalone_device_type

    @property
    def device_type(self):
        return self.resolved_device_type

    @property
    def device_type_id(self):
        device_type = self.resolved_device_type
        return device_type.pk if device_type is not None else None

    @property
    def resolved_fieldset(self):
        if self.asset_model_id:
            return self.asset_model.fieldset or self.asset_model.device_type.default_fieldset
        if self.standalone_device_type_id:
            return self.standalone_device_type.default_fieldset
        return None

    @property
    def resolved_model_name(self):
        return self.asset_model.name if self.asset_model_id else self.model_text

    @property
    def resolved_model_number(self):
        return self.asset_model.model_number if self.asset_model_id else ""

    def __str__(self):
        return f"{self.asset_no} {self.name}"


class AssetDisposal(models.Model):
    """The immutable business fact that caused an asset to become retired."""

    asset = models.OneToOneField(
        Asset,
        on_delete=models.PROTECT,
        related_name="disposal",
    )
    disposed_on = models.DateField()
    reason = models.CharField(max_length=500)
    method = models.CharField(max_length=100)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="asset_disposals",
    )
    operator_name = models.CharField(max_length=150)
    notes = models.TextField(max_length=2000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["disposed_on", "-created_at", "-id"], name="assets_disposal_date_idx"),
        ]

    def clean(self):
        super().clean()
        from .runtime_clock import system_localdate

        if self.disposed_on and self.disposed_on > system_localdate():
            raise ValidationError({"disposed_on": "处置日期不能晚于今天"})
        if not (self.reason or "").strip():
            raise ValidationError({"reason": "报废原因不能为空"})
        if not (self.method or "").strip():
            raise ValidationError({"method": "处置方式不能为空"})
        if not (self.operator_name or "").strip():
            raise ValidationError({"operator_name": "操作人快照不能为空"})

    def __str__(self):
        return f"{self.asset_id} / {self.disposed_on}"


class AssetAssignmentEvent(models.Model):
    ACTIONS = [
        ("assign", "领用"),
        ("return", "归还"),
        ("transfer", "调拨"),
    ]

    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name="assignment_events",
    )
    action = models.CharField(max_length=20, choices=ACTIONS)
    from_person = models.ForeignKey(
        "Person",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignment_from_events",
    )
    from_person_employee_no = models.CharField(max_length=80, blank=True)
    from_person_name = models.CharField(max_length=160, blank=True)
    from_person_department = models.CharField(max_length=120, blank=True)
    from_person_organization = models.CharField(max_length=160, blank=True)
    from_person_contact = models.CharField(max_length=160, blank=True)
    to_person = models.ForeignKey(
        "Person",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignment_to_events",
    )
    to_person_employee_no = models.CharField(max_length=80, blank=True)
    to_person_name = models.CharField(max_length=160, blank=True)
    to_person_department = models.CharField(max_length=120, blank=True)
    to_person_organization = models.CharField(max_length=160, blank=True)
    to_person_contact = models.CharField(max_length=160, blank=True)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="asset_assignment_events",
    )
    operator_name = models.CharField(max_length=150, blank=True)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["asset", "-created_at", "-id"])]


DEFAULT_ASSET_STATUS_CHOICES = tuple(
    choice for choice in Asset.STATUS if choice[0] not in {"repair", "retired"}
)


SYSTEM_LOCALE_CHOICES = (
    ("zh-CN", "简体中文"),
    ("en-US", "English"),
)
SYSTEM_DATE_FORMAT_CHOICES = (
    ("YYYY-MM-DD", "YYYY-MM-DD"),
    ("DD/MM/YYYY", "DD/MM/YYYY"),
    ("MM/DD/YYYY", "MM/DD/YYYY"),
)
SYSTEM_CURRENCY_CHOICES = (
    ("CNY", "CNY (¥)"),
    ("USD", "USD ($)"),
    ("EUR", "EUR (€)"),
    ("GBP", "GBP (£)"),
    ("JPY", "JPY (¥)"),
    ("HKD", "HKD (HK$)"),
)
SMTP_SECURITY_MODE_CHOICES = (
    ("none", "None"),
    ("starttls", "STARTTLS"),
    ("ssl", "SSL/TLS"),
)
WEBHOOK_PROVIDER_CHOICES = (
    ("wecom", "企业微信"),
    ("dingtalk", "钉钉"),
    ("feishu", "飞书"),
    ("generic", "通用 Webhook"),
)
ASSET_NO_RESET_POLICY_CHOICES = (
    ("never", "永不重置"),
    ("yearly", "按年重置"),
    ("monthly", "按月重置"),
)
TWO_FACTOR_POLICY_CHOICES = (
    ("optional", "不强制"),
    ("admins", "仅管理员强制"),
    ("all_local", "全部本地账号强制"),
)
WEBHOOK_ALERT_KIND_VALUES = ("maintenance", "license", "fault", "inventory", "spare")


def default_webhook_alert_kinds():
    return list(WEBHOOK_ALERT_KIND_VALUES)


class SystemSetting(RevisionedTimestamped):
    """The singleton row for runtime-adjustable application defaults.

    This is deliberately a typed model rather than an arbitrary key/value
    store.  Deployment credentials and infrastructure configuration remain in
    Django settings/environment variables and never cross this boundary.
    """

    SINGLETON_ID = 1
    PAGE_SIZE_CHOICES = ((20, "20"), (50, "50"), (100, "100"))

    id = models.PositiveSmallIntegerField(
        primary_key=True,
        default=SINGLETON_ID,
        editable=False,
    )
    default_page_size = models.PositiveSmallIntegerField(
        choices=PAGE_SIZE_CHOICES,
        default=50,
    )
    default_asset_status = models.CharField(
        max_length=20,
        choices=DEFAULT_ASSET_STATUS_CHOICES,
        default="in_stock",
    )
    default_locale = models.CharField(
        max_length=10,
        choices=SYSTEM_LOCALE_CHOICES,
        default="zh-CN",
    )
    date_format = models.CharField(
        max_length=20,
        choices=SYSTEM_DATE_FORMAT_CHOICES,
        default="YYYY-MM-DD",
    )
    currency = models.CharField(
        max_length=3,
        choices=SYSTEM_CURRENCY_CHOICES,
        default="CNY",
    )
    password_min_length = models.PositiveSmallIntegerField(default=8)
    password_expiry_days = models.PositiveIntegerField(default=0)
    login_max_attempts = models.PositiveSmallIntegerField(default=5)
    login_window_seconds = models.PositiveIntegerField(default=900)
    login_lock_seconds = models.PositiveIntegerField(default=900)
    smtp_enabled = models.BooleanField(default=False)
    smtp_host = models.CharField(max_length=255, blank=True, default="")
    smtp_port = models.PositiveIntegerField(default=587)
    smtp_security_mode = models.CharField(
        max_length=10,
        choices=SMTP_SECURITY_MODE_CHOICES,
        default="starttls",
    )
    smtp_username = models.CharField(max_length=255, blank=True, default="")
    smtp_password_encrypted = models.TextField(blank=True, default="")
    smtp_from_email = models.EmailField(max_length=254, blank=True, default="")
    smtp_from_name = models.CharField(max_length=150, blank=True, default="")
    smtp_timeout = models.PositiveSmallIntegerField(default=10)
    notify_maintenance = models.BooleanField(default=True)
    maintenance_expiry_days = models.PositiveSmallIntegerField(default=30)
    notify_license_expiry = models.BooleanField(default=True)
    license_expiry_days = models.PositiveSmallIntegerField(default=30)
    notify_open_faults = models.BooleanField(default=True)
    notify_overdue_inventory = models.BooleanField(default=True)
    notify_low_spare_stock = models.BooleanField(default=True)
    branding_display_name = models.CharField(max_length=80, default="infrix")
    branding_logo = models.BinaryField(default=bytes, blank=True)
    branding_compact_logo = models.BinaryField(default=bytes, blank=True)
    branding_favicon = models.BinaryField(default=bytes, blank=True)
    email_digest_enabled = models.BooleanField(default=False)
    email_digest_people = models.JSONField(default=list, blank=True)
    email_digest_recipients = models.JSONField(default=list, blank=True)
    application_url = models.URLField(max_length=500, blank=True, default="")
    asset_no_auto_enabled = models.BooleanField(default=False)
    asset_no_prefix = models.CharField(max_length=24, blank=True, default="AST")
    asset_no_pattern = models.CharField(max_length=80, blank=True, default="{PREFIX}-{YYYY}-{SEQ}")
    asset_no_seq_digits = models.PositiveSmallIntegerField(default=4)
    asset_no_next_seq = models.PositiveIntegerField(default=1)
    asset_no_reset_policy = models.CharField(
        max_length=16,
        choices=ASSET_NO_RESET_POLICY_CHOICES,
        default="never",
    )
    asset_no_last_reset_period = models.CharField(max_length=16, blank=True, default="")
    default_depreciation_years = models.PositiveSmallIntegerField(default=5)
    default_residual_rate = models.PositiveSmallIntegerField(default=5)
    default_rack_total_u = models.PositiveSmallIntegerField(default=45)
    password_require_complexity = models.BooleanField(default=False)
    two_factor_policy = models.CharField(
        max_length=16,
        choices=TWO_FACTOR_POLICY_CHOICES,
        default="optional",
    )
    session_idle_timeout_minutes = models.PositiveIntegerField(default=0)
    smtp_allow_insecure_tls = models.BooleanField(default=False)
    webhook_enabled = models.BooleanField(default=False)
    webhook_provider = models.CharField(
        max_length=20,
        choices=WEBHOOK_PROVIDER_CHOICES,
        default="wecom",
    )
    webhook_url_encrypted = models.TextField(blank=True, default="")
    webhook_secret_encrypted = models.TextField(blank=True, default="")
    webhook_timeout = models.PositiveSmallIntegerField(default=10)
    webhook_realtime_fault = models.BooleanField(default=False)
    webhook_alert_kinds = models.JSONField(default=default_webhook_alert_kinds, blank=True)

    def __str__(self):
        return "系统设置"


class NotificationDelivery(Timestamped):
    window_date = models.DateField()
    recipient_key = models.CharField(max_length=64)
    status = models.CharField(max_length=16, default="pending")
    attempts = models.PositiveSmallIntegerField(default=0)
    attempted_at = models.DateTimeField(null=True)
    sent_at = models.DateTimeField(null=True)
    recipient_count = models.PositiveSmallIntegerField(default=1)
    error_code = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["window_date", "recipient_key"], name="unique_digest_recipient_day")]
        indexes = [
            models.Index(fields=["window_date", "status", "-attempted_at", "-id"], name="assets_delivery_filter_idx"),
            models.Index(fields=["-attempted_at", "-id"], name="assets_delivery_recent_idx"),
        ]


class DirectoryServiceConfiguration(RevisionedTimestamped):
    """The singleton runtime configuration for the enterprise directory.

    The bind secret is deliberately stored only as an authenticated-encryption
    token.  The encryption key is deployment-owned and never crosses the API
    boundary.
    """

    SINGLETON_ID = 1
    DIRECTORY_TYPE_CHOICES = [
        ("active_directory", "Microsoft Active Directory"),
        ("generic_ldap", "Generic LDAP"),
    ]
    SECURITY_MODE_CHOICES = [
        ("ldaps", "LDAPS"),
        ("starttls", "StartTLS"),
        ("none", "None"),
    ]

    id = models.PositiveSmallIntegerField(
        primary_key=True,
        default=SINGLETON_ID,
        editable=False,
    )
    enabled = models.BooleanField(default=False)
    directory_type = models.CharField(
        max_length=30,
        choices=DIRECTORY_TYPE_CHOICES,
        default="generic_ldap",
    )
    primary_host = models.CharField(max_length=255, blank=True, default="")
    primary_port = models.PositiveIntegerField(null=True, blank=True)
    secondary_host = models.CharField(max_length=255, blank=True, default="")
    secondary_port = models.PositiveIntegerField(null=True, blank=True)
    base_dn = models.CharField(max_length=255, blank=True, default="")
    bind_dn = models.CharField(max_length=255, blank=True, default="")
    bind_password_encrypted = models.TextField(blank=True, default="")
    security_mode = models.CharField(
        max_length=20,
        choices=SECURITY_MODE_CHOICES,
        default="ldaps",
    )
    tls_server_name = models.CharField(max_length=255, blank=True, default="")
    ca_cert_file = models.CharField(max_length=500, blank=True, default="")
    user_search_base = models.CharField(max_length=255, blank=True, default="")
    user_login_attribute = models.CharField(max_length=80, default="uid")
    user_filter = models.CharField(
        max_length=500,
        default="(&(objectClass=inetOrgPerson)(uid={username}))",
    )
    external_id_attribute = models.CharField(max_length=80, default="entryUUID")
    email_attribute = models.CharField(max_length=80, default="mail")
    first_name_attribute = models.CharField(max_length=80, default="givenName")
    last_name_attribute = models.CharField(max_length=80, default="sn")
    account_control_attribute = models.CharField(
        max_length=80,
        blank=True,
        default="",
    )
    connect_timeout = models.PositiveIntegerField(default=5)
    operation_timeout = models.PositiveIntegerField(default=5)

    def __str__(self):
        return "LDAP / Active Directory 配置"


class AssetCustomValue(Timestamped):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="custom_values")
    field = models.ForeignKey(CustomField, on_delete=models.PROTECT, related_name="asset_values")
    text_value = models.TextField(blank=True)
    number_value = models.DecimalField(max_digits=20, decimal_places=6, null=True, blank=True)
    date_value = models.DateField(null=True, blank=True)
    boolean_value = models.BooleanField(null=True, blank=True)
    json_value = models.JSONField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["asset", "field"], name="uniq_asset_custom_value"),
            models.CheckConstraint(
                condition=(
                    (models.Q(text_value="") | models.Q(number_value__isnull=True))
                    & (models.Q(text_value="") | models.Q(date_value__isnull=True))
                    & (models.Q(text_value="") | models.Q(boolean_value__isnull=True))
                    & (models.Q(text_value="") | models.Q(json_value__isnull=True))
                    & (models.Q(number_value__isnull=True) | models.Q(date_value__isnull=True))
                    & (models.Q(number_value__isnull=True) | models.Q(boolean_value__isnull=True))
                    & (models.Q(number_value__isnull=True) | models.Q(json_value__isnull=True))
                    & (models.Q(date_value__isnull=True) | models.Q(boolean_value__isnull=True))
                    & (models.Q(date_value__isnull=True) | models.Q(json_value__isnull=True))
                    & (models.Q(boolean_value__isnull=True) | models.Q(json_value__isnull=True))
                ),
                name="asset_custom_value_one_storage",
            ),
        ]
        indexes = [
            models.Index(fields=["field", "asset"], name="assets_custom_field_asset_idx"),
        ]


class AssetTag(Timestamped):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="asset_tags")
    tag = models.ForeignKey(Tag, on_delete=models.PROTECT, related_name="asset_tags")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["asset", "tag"], name="uniq_asset_tag"),
        ]
        indexes = [
            models.Index(fields=["tag", "asset"], name="assets_assettag_tag_asset_idx"),
        ]


class AssetNetworkAddress(Timestamped):
    ROLE = [("business", "业务 IP"), ("management", "管理 IP"), ("oob", "带外 IP")]
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="network_addresses")
    address = models.GenericIPAddressField()
    role = models.CharField(max_length=20, choices=ROLE)
    is_primary = models.BooleanField(default=False)
    status = models.CharField(max_length=20, default="active")
    notes = models.CharField(max_length=255, blank=True)

    def clean(self):
        super().clean()
        self.address = normalize_network_address(self.address)

    def save(self, *args, **kwargs):
        self.address = normalize_network_address(self.address)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = set(update_fields) | {"address"}
        return super().save(*args, **kwargs)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["address"], name="uniq_network_address"),
            models.UniqueConstraint(fields=["asset", "role"], name="uniq_asset_network_role"),
        ]


class RackUnitAllocation(Timestamped):
    asset = models.OneToOneField(Asset, on_delete=models.CASCADE, related_name="rack_allocation")
    rack = models.ForeignKey(Rack, on_delete=models.PROTECT, related_name="allocations")
    start_u = models.PositiveSmallIntegerField()
    end_u = models.PositiveSmallIntegerField()

    class Meta:
        indexes = [
            models.Index(fields=["rack", "start_u", "end_u"], name="assets_rack_u_range_idx"),
        ]

    @property
    def units(self):
        return abs(self.end_u - self.start_u) + 1

    def clean(self):
        if self.start_u > self.end_u:
            raise ValidationError("起始 U 位不能大于结束 U 位")
        if self.rack_id and self.end_u > self.rack.total_u:
            raise ValidationError("结束 U 位超过机柜容量")
        overlap = RackUnitAllocation.objects.filter(rack=self.rack, start_u__lte=self.end_u, end_u__gte=self.start_u).exclude(pk=self.pk)
        if overlap.exists():
            raise ValidationError("机柜 U 位与现有设备重叠")


class ProcurementRecord(Timestamped):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="procurement_records")
    purchase_date = models.DateField()
    supplier = models.CharField(max_length=160, blank=True)
    order_no = models.CharField(max_length=100, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-purchase_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["asset"], name="uniq_current_procurement_per_asset")]


class MaintenanceContract(Timestamped):
    asset = models.ForeignKey(Asset, on_delete=models.CASCADE, related_name="maintenance_contracts")
    provider = models.CharField(max_length=160, blank=True)
    contract_no = models.CharField(max_length=100, blank=True)
    start_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-updated_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["asset"], name="uniq_current_maintenance_per_asset")]
        indexes = [
            models.Index(fields=["expiry_date", "asset"], name="assets_maint_expiry_asset_idx"),
        ]


SUPPLIER_TYPE_CHOICES = [
    ("vendor", "供货商"),
    ("maintenance", "维保服务商"),
    ("both", "供货与维保"),
]

SERVICE_CONTRACT_STATUS_CHOICES = [
    ("active", "生效中"),
    ("expired", "已过期"),
    ("terminated", "已终止"),
]


class Supplier(RevisionedTimestamped):
    name = models.CharField(max_length=160, unique=True)
    code = models.CharField(max_length=40, blank=True, default="")
    supplier_type = models.CharField(max_length=20, choices=SUPPLIER_TYPE_CHOICES, default="both")
    contact_name = models.CharField(max_length=80, blank=True, default="")
    contact_phone = models.CharField(max_length=60, blank=True, default="")
    contact_email = models.EmailField(max_length=254, blank=True, default="")
    address = models.CharField(max_length=255, blank=True, default="")
    website = models.URLField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class ServiceContract(RevisionedTimestamped):
    contract_no = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=180)
    supplier = models.ForeignKey(
        Supplier,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="service_contracts",
    )
    provider_name = models.CharField(max_length=160, blank=True, default="")
    start_date = models.DateField(null=True, blank=True)
    expiry_date = models.DateField(null=True, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    sla_level = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(
        max_length=20,
        choices=SERVICE_CONTRACT_STATUS_CHOICES,
        default="active",
    )
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["expiry_date", "contract_no", "id"]
        indexes = [
            models.Index(fields=["status", "expiry_date"], name="assets_svccontract_status_idx"),
        ]

    @property
    def resolved_provider_name(self):
        if self.supplier_id and self.supplier:
            return self.supplier.name
        return self.provider_name or ""

    def __str__(self):
        return f"{self.contract_no} {self.name}"


class ServiceContractAsset(Timestamped):
    contract = models.ForeignKey(
        ServiceContract,
        on_delete=models.CASCADE,
        related_name="contract_assets",
    )
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="service_contract_links",
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["contract", "asset"],
                name="uniq_service_contract_asset",
            ),
        ]


def contract_attachment_upload_to(instance, filename):
    suffix = Path(str(filename or "")).suffix.lower()
    return f"contract_attachments/{timezone.now():%Y/%m}/{uuid4().hex}{suffix}"


class ServiceContractAttachment(models.Model):
    contract = models.ForeignKey(
        ServiceContract,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    file = models.FileField(upload_to=contract_attachment_upload_to, max_length=255)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True, default="")
    size_bytes = models.PositiveBigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, default="")
    note = models.CharField(max_length=255, blank=True, default="")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_contract_attachments",
    )
    uploaded_by_name = models.CharField(max_length=150, blank=True, default="")
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at", "-id"]


@receiver(post_delete, sender=ServiceContractAttachment)
def delete_contract_attachment_file_on_delete(sender, instance, **kwargs):
    if instance.file and instance.file.name:
        storage = instance.file.storage
        name = instance.file.name
        transaction.on_commit(lambda: storage.delete(name))


class FaultEvent(RevisionedTimestamped):
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="fault_events")
    occurred_at = models.DateTimeField()
    reported_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    is_closed = models.BooleanField(default=False)

    @property
    def repair(self):
        """Compatibility projection: the latest retained round is current."""
        cached = getattr(self, "_prefetched_objects_cache", {}).get("repairs")
        if cached is not None:
            return max(cached, key=lambda row: row.round_number, default=None)
        return self.repairs.order_by("-round_number").first()

    class Meta:
        indexes = [
            models.Index(fields=["is_closed", "-occurred_at", "-id"], name="assets_fault_state_time_idx"),
        ]


class RepairRecord(RevisionedTimestamped):
    fault = models.ForeignKey(FaultEvent, on_delete=models.PROTECT, related_name="repairs")
    round_number = models.PositiveIntegerField(default=1)
    previous_round = models.ForeignKey("self", null=True, blank=True, on_delete=models.RESTRICT, related_name="successor_rounds")
    origin = models.CharField(max_length=24, default="recorded", choices=[("recorded", "记录"), ("usage_started", "用件建轮"), ("legacy", "历史记录")])
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="opened_repair_rounds")
    opened_by_name = models.CharField(max_length=150, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="completed_repair_rounds")
    completed_by_name = models.CharField(max_length=150, blank=True)
    provider = models.CharField(max_length=160, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    cost = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["fault", "round_number"], name="uniq_fault_repair_round"), models.CheckConstraint(condition=models.Q(round_number__gt=0), name="repair_round_number_positive")]


class RepairPartUsage(Timestamped):
    INTERNAL_STOCK = "internal_stock"
    VENDOR_PROVIDED = "vendor_provided"
    SOURCE_CHOICES = [
        (INTERNAL_STOCK, "内部库存"),
        (VENDOR_PROVIDED, "厂商提供"),
    ]

    fault = models.ForeignKey(
        FaultEvent,
        on_delete=models.PROTECT,
        related_name="part_usages",
    )
    repair = models.ForeignKey(RepairRecord, null=True, blank=True, on_delete=models.PROTECT, related_name="part_usages")
    round_link = models.CharField(max_length=24, default="legacy_unassigned", choices=[("linked", "明确轮次"), ("legacy_unassigned", "历史轮次未确认")])
    source = models.CharField(max_length=30, choices=SOURCE_CHOICES)
    spare_part = models.ForeignKey(
        SparePart,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="repair_part_usages",
    )
    spare_stock = models.ForeignKey(
        SpareStock,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="repair_part_usages",
    )
    part_code = models.CharField(max_length=80, blank=True)
    part_name = models.CharField(max_length=160)
    part_model = models.CharField(max_length=160, blank=True)
    part_unit = models.CharField(max_length=20, blank=True)
    vendor_name = models.CharField(max_length=160, blank=True)
    stock_data_center_name = models.CharField(max_length=120, blank=True)
    stock_server_room_name = models.CharField(max_length=120, blank=True)
    quantity = models.PositiveIntegerField()
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="repair_part_usages",
    )
    operator_name = models.CharField(max_length=150, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["fault", "-created_at", "-id"])]
        constraints = [
            models.CheckConstraint(condition=models.Q(round_link="legacy_unassigned", repair__isnull=True) | models.Q(round_link="linked", repair__isnull=False), name="repair_usage_round_consistent"),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="repair_part_usage_quantity_positive",
            ),
            models.CheckConstraint(
                condition=(
                    (
                        models.Q(source="internal_stock")
                        & models.Q(spare_part__isnull=False)
                        & models.Q(spare_stock__isnull=False)
                        & models.Q(vendor_name="")
                    )
                    | (
                        models.Q(source="vendor_provided")
                        & models.Q(spare_stock__isnull=True)
                    )
                ),
                name="repair_part_usage_source_consistent",
            ),
        ]


def attachment_upload_to(instance, filename):
    """Store attachments outside the user-provided filename namespace."""
    suffix = Path(str(filename or "")).suffix.lower()
    return f"attachments/{timezone.now():%Y/%m}/{uuid4().hex}{suffix}"


class Attachment(RevisionedModel):
    """A private document or image attached to an asset or repair record."""

    PHOTO = "photo"
    INVOICE = "invoice"
    CONTRACT = "contract"
    WARRANTY = "warranty"
    MAINTENANCE_REPORT = "maintenance_report"
    OTHER = "other"
    CATEGORY_CHOICES = [
        (PHOTO, "照片"),
        (INVOICE, "发票"),
        (CONTRACT, "合同"),
        (WARRANTY, "保修凭证"),
        (MAINTENANCE_REPORT, "维修报告"),
        (OTHER, "其他"),
    ]
    REPAIR_CATEGORIES = {PHOTO, MAINTENANCE_REPORT, OTHER}

    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    repair = models.ForeignKey(
        RepairRecord,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="attachments",
    )
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES, default=OTHER)
    file = models.FileField(upload_to=attachment_upload_to)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=120, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    note = models.TextField(blank=True, max_length=2000)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_attachments",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at", "-id"]
        indexes = [
            models.Index(fields=["asset", "-uploaded_at", "-id"]),
            models.Index(fields=["repair", "-uploaded_at", "-id"]),
        ]

    def clean(self):
        super().clean()
        if self.category == self.MAINTENANCE_REPORT and not self.repair_id:
            raise ValidationError({"repair": "维修报告必须关联维修记录"})
        if self.repair_id and self.repair and self.repair.fault.asset_id != self.asset_id:
            raise ValidationError({"repair": "维修记录不属于所选资产"})
        if self.repair_id and self.category not in self.REPAIR_CATEGORIES:
            raise ValidationError({"category": "维修附件只能使用照片、维修报告或其他分类"})


@receiver(post_delete, sender=Attachment)
def delete_attachment_file(sender, instance, **kwargs):
    """Delete private storage only after a successful database transaction."""
    if not instance.file:
        return
    storage = instance.file.storage
    name = instance.file.name
    transaction.on_commit(lambda: storage.delete(name))


class InventoryTask(RevisionedTimestamped):
    STATUS = [("in_progress", "进行中"), ("completed", "已完成")]
    SCOPE = [
        ("all_assets", "全部资产"),
        ("data_center", "数据中心"),
        ("server_room", "机房"),
    ]

    name = models.CharField(max_length=160)
    scope = models.CharField(max_length=20, choices=SCOPE, default="data_center")
    data_center = models.ForeignKey(
        DataCenter,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="inventory_tasks",
    )
    server_room = models.ForeignKey(
        ServerRoom,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="inventory_tasks",
    )
    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="inventory_tasks",
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    status = models.CharField(max_length=20, choices=STATUS, default="in_progress")
    completed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(scope="all_assets", data_center__isnull=True, server_room__isnull=True)
                    | models.Q(scope="data_center", data_center__isnull=False, server_room__isnull=True)
                    | models.Q(scope="server_room", data_center__isnull=False, server_room__isnull=False)
                ),
                name="inventory_task_scope_locations_consistent",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "end_at", "id"], name="assets_inv_task_due_idx"),
            models.Index(fields=["data_center", "server_room", "-created_at", "-id"], name="assets_inv_task_scope_idx"),
        ]


class InventoryItem(RevisionedTimestamped):
    STATUS = [
        ("pending", "未盘点"),
        ("normal", "正常"),
        ("location_mismatch", "位置不符"),
        ("not_found", "未找到"),
        ("info_mismatch", "设备信息不符"),
        ("other", "其他异常"),
    ]
    RESOLUTION_STATUS = [
        ("not_required", "无需处理"),
        ("pending", "待处理"),
        ("resolved", "已处理"),
    ]
    RESOLUTION_ACTION = [
        ("update_asset", "更新资产台账"),
        ("keep_asset", "保持资产台账"),
        ("confirm_missing", "确认设备缺失"),
        ("ignore", "忽略/误报"),
    ]

    task = models.ForeignKey(InventoryTask, on_delete=models.CASCADE, related_name="items")
    asset = models.ForeignKey(Asset, on_delete=models.PROTECT, related_name="inventory_items")
    system_snapshot = models.JSONField(default=dict)
    status = models.CharField(max_length=30, choices=STATUS, default="pending")
    checked_at = models.DateTimeField(null=True, blank=True)
    checked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="checked_inventory_items",
    )
    actual_rack = models.ForeignKey(
        Rack,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="inventory_items",
    )
    actual_start_u = models.PositiveSmallIntegerField(null=True, blank=True)
    actual_end_u = models.PositiveSmallIntegerField(null=True, blank=True)
    actual_placement = models.CharField(max_length=20, blank=True, default="", choices=[
        ("", "未明确位置"), ("mounted", "已上架"), ("data_center", "仅归属数据中心"), ("unlocated", "位置未指定"),
    ])
    actual_data_center_ref = models.ForeignKey(DataCenter, null=True, blank=True, on_delete=models.PROTECT, related_name="observed_inventory_items")
    actual_location_snapshot = models.JSONField(default=dict, editable=False)
    notes = models.TextField(blank=True)
    resolution_status = models.CharField(
        max_length=20,
        choices=RESOLUTION_STATUS,
        default="not_required",
    )
    resolution_action = models.CharField(
        max_length=30,
        choices=RESOLUTION_ACTION,
        null=True,
        blank=True,
    )
    resolution_note = models.TextField(blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="resolved_inventory_items",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    def save(self, *args, **kwargs):
        fields = ("status", "actual_rack_id", "actual_start_u", "actual_end_u", "actual_placement", "actual_data_center_ref_id")
        previous = type(self).objects.filter(pk=self.pk).values(*fields).first() if self.pk else None
        changed = previous is None or any(previous[field] != getattr(self, field) for field in fields)
        if changed:
            if self.status == "pending":
                self.actual_location_snapshot = {}
            elif self.status == "normal":
                self.actual_location_snapshot = {
                    key: (self.system_snapshot or {}).get(key)
                    for key in ("data_center_id", "data_center", "server_room_id", "server_room", "rack_id", "rack_code", "start_u", "end_u")
                }
                self.actual_location_snapshot["source"] = "task_snapshot"
                self.actual_location_snapshot["placement"] = self.actual_placement
            else:
                rack = self.actual_rack if self.actual_rack_id else None
                self.actual_location_snapshot = {
                    "source": "recorded", "rack_id": self.actual_rack_id,
                    "rack_code": rack.code if rack else "",
                    "server_room_id": rack.room_id if rack else None,
                    "server_room": rack.room.name if rack else "",
                    "data_center_id": rack.room.data_center_id if rack else self.actual_data_center_ref_id,
                    "data_center": rack.room.data_center.name if rack else (self.actual_data_center_ref.name if self.actual_data_center_ref_id else ""),
                    "placement": self.actual_placement,
                    "start_u": self.actual_start_u, "end_u": self.actual_end_u,
                }
            if self.actual_placement:
                # Freeze ownership at the observation, independently of the
                # task's original owner and later changes to the live asset.
                self.actual_location_snapshot["owning_department_id"] = Asset.all_objects.values_list(
                    "owning_department_id", flat=True).get(pk=self.asset_id)
            if kwargs.get("update_fields"):
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"actual_location_snapshot"}
        super().save(*args, **kwargs)

    class Meta:
        ordering = ["asset__asset_no", "id"]
        constraints = [
            models.UniqueConstraint(fields=["task", "asset"], name="uniq_inventory_item_task_asset"),
        ]
        indexes = [
            models.Index(fields=["task", "status", "resolution_status", "id"], name="assets_inv_item_filter_idx"),
        ]


class AuditLog(Timestamped):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    resource_type = models.CharField(max_length=80)
    resource_id = models.CharField(max_length=80)
    payload = models.JSONField(default=dict, blank=True)
    timeline_asset_id = models.PositiveBigIntegerField(null=True, editable=False)

    def save(self, *args, **kwargs):
        if self._state.adding:
            from django.apps import apps
            from .audit_identity import LEGACY_ASSET_RELATIONS, audit_resource_pk, recorded_asset_id

            self.timeline_asset_id = recorded_asset_id(self.resource_type, self.resource_id, self.payload)
            relation = LEGACY_ASSET_RELATIONS.get(self.resource_type)
            if self.timeline_asset_id is None and relation:
                pk = audit_resource_pk(self.resource_id)
                if pk is not None:
                    model, path = relation
                    self.timeline_asset_id = apps.get_model("assets", model).objects.filter(pk=pk).values_list(path, flat=True).first()
        super().save(*args, **kwargs)

    class Meta:
        indexes = [
            models.Index(fields=["-created_at", "-id"], name="assets_audit_recent_idx"),
            models.Index(fields=["resource_type", "resource_id", "-created_at", "-id"], name="assets_audit_resource_idx"),
            models.Index(fields=["timeline_asset_id", "-created_at", "-id"], name="assets_audit_timeline_idx"),
        ]


class IdempotentMutation(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    scope = models.CharField(max_length=160)
    key_hash = models.CharField(max_length=64)
    payload_hash = models.CharField(max_length=64)
    response = models.JSONField()
    status_code = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["actor", "scope", "key_hash"], name="unique_idempotent_mutation")]


class UserDataScope(Timestamped):
    """Explicit grants; absence of a row grants no business data access."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="data_scope")
    read_data_centers = models.ManyToManyField(DataCenter, related_name="read_scope_grants", blank=True)
    write_data_centers = models.ManyToManyField(DataCenter, related_name="write_scope_grants", blank=True)
    global_read = models.BooleanField(default=False)
    global_write = models.BooleanField(default=False)
    unlocated_read = models.BooleanField(default=False)
    unlocated_write = models.BooleanField(default=False)
    global_stock_metrics = models.BooleanField(default=False)
    read_departments = models.ManyToManyField(Department, related_name="read_scope_grants", blank=True)
    write_departments = models.ManyToManyField(Department, related_name="write_scope_grants", blank=True)
    all_departments_read = models.BooleanField(default=False)
    all_departments_write = models.BooleanField(default=False)
    unowned_read = models.BooleanField(default=False)
    unowned_write = models.BooleanField(default=False)
    revision = models.PositiveBigIntegerField(default=1, editable=False)


class UserDataScopeRule(models.Model):
    """Additional center/department intersections, unioned with the base rule."""
    grant = models.ForeignKey(UserDataScope, on_delete=models.CASCADE, related_name="rules")
    name = models.CharField(max_length=80, blank=True, default="")
    position = models.PositiveSmallIntegerField(default=0)
    read_data_centers = models.ManyToManyField(DataCenter, related_name="read_scope_rules", blank=True)
    write_data_centers = models.ManyToManyField(DataCenter, related_name="write_scope_rules", blank=True)
    read_departments = models.ManyToManyField(Department, related_name="read_scope_rules", blank=True)
    write_departments = models.ManyToManyField(Department, related_name="write_scope_rules", blank=True)
    unlocated_read = models.BooleanField(default=False)
    unlocated_write = models.BooleanField(default=False)
    all_departments_read = models.BooleanField(default=False)
    all_departments_write = models.BooleanField(default=False)
    unowned_read = models.BooleanField(default=False)
    unowned_write = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "pk"]


class UserSecurityProfile(Timestamped):
    administration_revision = models.PositiveBigIntegerField(default=1, editable=False)
    LOCALE_CHOICES = [
        ("zh-CN", "简体中文"),
        ("en-US", "English"),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="security_profile",
    )
    must_change_password = models.BooleanField(default=False)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    locale = models.CharField(max_length=10, choices=LOCALE_CHOICES, default="zh-CN")
    two_factor_enabled = models.BooleanField(default=False)
    two_factor_secret_encrypted = models.TextField(blank=True, default="")
    two_factor_confirmed_at = models.DateTimeField(null=True, blank=True)
    two_factor_last_used_step = models.PositiveBigIntegerField(null=True, blank=True)

    def __str__(self):
        return f"{self.user} security profile"


class PersonalAccessToken(Timestamped):
    """A revocable, hash-only token for integrations and API clients."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="personal_access_tokens",
    )
    name = models.CharField(max_length=80)
    token_prefix = models.CharField(max_length=12)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    two_factor_enrollment_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user", "revoked_at", "created_at"], name="assets_pat_user_state_idx"),
        ]

    def __str__(self):
        return f"{self.user} · {self.name}"


class DirectoryIdentity(Timestamped):
    """Stable identity link for the single configured enterprise directory."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="directory_identity",
    )
    provider = models.CharField(max_length=50, default="ldap")
    external_id = models.CharField(max_length=255)
    current_login_identifier = models.CharField(max_length=150)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "external_id"],
                name="uniq_directory_identity_provider_external_id",
            ),
        ]

    def __str__(self):
        return f"{self.provider}:{self.external_id}"


class AuthThrottleState(Timestamped):
    SCOPE_CHOICES = [("account", "账号"), ("ip", "IP")]

    scope = models.CharField(max_length=16, choices=SCOPE_CHOICES)
    key = models.CharField(max_length=255)
    failure_count = models.PositiveIntegerField(default=0)
    first_failed_at = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["scope", "key"], name="uniq_auth_throttle_scope_key"),
        ]

    def __str__(self):
        return f"{self.scope}:{self.key}"
