from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Prefetch, Q, QuerySet
from rest_framework.exceptions import APIException, ValidationError as DRFValidationError

from .custom_fields import custom_field_value_is_empty
from .models import Asset, AssetCustomValue, AssetModel, CustomField, CustomFieldOption, CustomFieldSet, CustomFieldSetItem, DeviceType


@dataclass(frozen=True)
class EffectiveFieldItem:
    field: CustomField
    required: bool
    group: str
    sort_order: int
    is_global_inherited: bool = False

    @property
    def field_id(self) -> int:
        return self.field.pk


class FieldsetConflictAPIException(APIException):
    status_code = 409
    default_code = "custom_field_conflict"

    def __init__(self, *, detail, assets_count, incompatible_fields=None, missing_required_fields=None):
        super().__init__({
            "code": "custom_field_conflict",
            "detail": detail,
            "assets_count": assets_count,
            "incompatible_fields": list(incompatible_fields or []),
            "missing_required_fields": list(missing_required_fields or []),
            "fields": list(dict.fromkeys([
                *(incompatible_fields or []),
                *(missing_required_fields or []),
            ])),
        })


def resolve_fieldset(
    *,
    asset: Asset | None = None,
    asset_model: AssetModel | None = None,
    device_type: DeviceType | None = None,
) -> CustomFieldSet | None:
    """Resolve the single effective fieldset for an asset input scope."""
    supplied = sum(value is not None for value in (asset, asset_model, device_type))
    if supplied != 1:
        raise ValueError("exactly one fieldset scope is required")
    if asset is not None:
        return asset.resolved_fieldset
    if asset_model is not None:
        return asset_model.fieldset or asset_model.device_type.default_fieldset
    return device_type.default_fieldset


def fieldset_items_queryset(*, include_inactive_options: bool = False) -> QuerySet[CustomFieldSetItem]:
    options = CustomFieldOption.objects.order_by("sort_order", "id")
    if not include_inactive_options:
        options = options.filter(is_active=True)
    return CustomFieldSetItem.objects.select_related("field", "fieldset").prefetch_related(
        Prefetch("field__options", queryset=options)
    ).order_by("sort_order", "id")


def global_fields_queryset(
    *,
    include_inactive: bool = False,
    include_inactive_options: bool = False,
) -> QuerySet[CustomField]:
    options = CustomFieldOption.objects.order_by("sort_order", "id")
    if not include_inactive_options:
        options = options.filter(is_active=True)
    queryset = CustomField.objects.filter(is_global=True).prefetch_related(
        Prefetch("options", queryset=options)
    ).order_by("global_sort_order", "name", "id")
    if not include_inactive:
        queryset = queryset.filter(is_active=True)
    return queryset


def resolve_effective_field_items(
    *,
    asset: Asset | None = None,
    asset_model: AssetModel | None = None,
    device_type: DeviceType | None = None,
    fieldset: CustomFieldSet | None = None,
    include_inactive: bool = False,
    include_inactive_options: bool = False,
) -> list[EffectiveFieldItem]:
    """Return merged global fields + resolved fieldset items (fieldset overrides global)."""
    resolved = fieldset
    if resolved is None and any(value is not None for value in (asset, asset_model, device_type)):
        resolved = resolve_fieldset(asset=asset, asset_model=asset_model, device_type=device_type)

    fieldset_entries: list[EffectiveFieldItem] = []
    fieldset_field_ids: set[int] = set()
    if resolved is not None:
        prefetched_items = getattr(resolved, "_prefetched_objects_cache", {}).get("items")
        if prefetched_items is not None and include_inactive_options:
            raw_items = list(prefetched_items)
        else:
            raw_items = list(
                fieldset_items_queryset(include_inactive_options=include_inactive_options).filter(fieldset=resolved)
            )
        for item in raw_items:
            if not include_inactive and not item.field.is_active:
                continue
            fieldset_field_ids.add(item.field_id)
            fieldset_entries.append(
                EffectiveFieldItem(
                    field=item.field,
                    required=item.required,
                    group=item.group,
                    sort_order=item.sort_order,
                    is_global_inherited=False,
                )
            )

    global_entries: list[EffectiveFieldItem] = []
    for field in global_fields_queryset(
        include_inactive=include_inactive,
        include_inactive_options=include_inactive_options,
    ):
        if field.pk in fieldset_field_ids:
            continue
        global_entries.append(
            EffectiveFieldItem(
                field=field,
                required=field.global_required,
                group=field.global_group,
                sort_order=field.global_sort_order,
                is_global_inherited=True,
            )
        )
    return [*global_entries, *fieldset_entries]


def effective_field_ids(asset: Asset) -> set[int]:
    return {
        item.field_id
        for item in resolve_effective_field_items(asset=asset, include_inactive=True)
    }


def assets_using_fieldset(fieldset: CustomFieldSet) -> QuerySet[Asset]:
    return Asset.objects.filter(
        Q(asset_model__fieldset=fieldset)
        | Q(asset_model__fieldset__isnull=True, asset_model__device_type__default_fieldset=fieldset)
        | Q(asset_model__isnull=True, standalone_device_type__default_fieldset=fieldset)
    ).distinct()


def _custom_value_is_empty(value: AssetCustomValue) -> bool:
    if value.field.field_type in {"text", "textarea", "select"}:
        raw = value.text_value
    elif value.field.field_type == "date":
        raw = value.date_value
    elif value.field.field_type == "number":
        raw = value.number_value
    elif value.field.field_type == "boolean":
        raw = value.boolean_value
    else:
        raw = value.json_value
    return custom_field_value_is_empty(raw, value.field.field_type)


def fieldset_asset_conflicts(assets: QuerySet[Asset], items) -> dict[str, object]:
    """Return values that would be invalid under a prospective fieldset."""
    field_by_id = {item["field"].pk: item for item in items}
    global_fields = list(CustomField.objects.filter(is_global=True))
    global_by_id = {field.pk: field for field in global_fields}
    allowed_ids = set(field_by_id) | set(global_by_id)
    asset_ids = list(assets.values_list("id", flat=True))
    if not asset_ids:
        return {"assets_count": 0, "incompatible_fields": [], "missing_required_fields": []}

    values = AssetCustomValue.objects.filter(asset_id__in=asset_ids).select_related("field")
    incompatible_fields = sorted({value.field.name for value in values if value.field_id not in allowed_ids})
    required_ids = {
        field_id
        for field_id, item in field_by_id.items()
        if item.get("required") and item["field"].is_active
    }
    for field_id, field in global_by_id.items():
        if field_id not in field_by_id and field.is_active and field.global_required:
            required_ids.add(field_id)
    present = {
        (value.asset_id, value.field_id)
        for value in values
        if value.field_id in required_ids and not _custom_value_is_empty(value)
    }
    missing_required_fields = sorted({
        (field_by_id[field_id]["field"].name if field_id in field_by_id else global_by_id[field_id].name)
        for asset_id in asset_ids
        for field_id in required_ids
        if (asset_id, field_id) not in present
    })
    return {
        "assets_count": len(set(asset_ids)),
        "incompatible_fields": incompatible_fields,
        "missing_required_fields": missing_required_fields,
    }


def check_global_field_conflicts(
    field: CustomField,
    *,
    prospective_is_global: bool,
    prospective_global_required: bool,
    prospective_is_active: bool,
) -> None:
    """Prevent disabling global scope when orphaned values exist, or requiring empty assets."""
    fieldset_ids_with_field = set(
        CustomFieldSetItem.objects.filter(field_id=field.pk).values_list("fieldset_id", flat=True)
    )
    covered_by_fieldset = (
        Q(asset_model__fieldset_id__in=fieldset_ids_with_field)
        | Q(asset_model__fieldset__isnull=True, asset_model__device_type__default_fieldset_id__in=fieldset_ids_with_field)
        | Q(asset_model__isnull=True, standalone_device_type__default_fieldset_id__in=fieldset_ids_with_field)
    ) if fieldset_ids_with_field else Q(pk__in=[])

    if field.is_global and not prospective_is_global:
        orphaned_count = (
            AssetCustomValue.objects.filter(field_id=field.pk, asset__archived_at__isnull=True)
            .exclude(asset__in=Asset.objects.filter(covered_by_fieldset))
            .values("asset_id")
            .distinct()
            .count()
        )
        if orphaned_count:
            raise DRFValidationError({
                "is_global": f"有 {orphaned_count} 台资产已填写该字段且未通过字段集引用，请先将该字段加入对应字段集或停用该字段",
            })

    becoming_global_required = (
        prospective_is_global
        and prospective_is_active
        and prospective_global_required
        and not (field.is_global and field.is_active and field.global_required)
    )
    if becoming_global_required:
        uncovered_assets = Asset.objects.filter(archived_at__isnull=True).exclude(covered_by_fieldset)
        uncovered_count = uncovered_assets.count()
        if uncovered_count:
            present_ids = {
                value.asset_id
                for value in AssetCustomValue.objects.filter(
                    field_id=field.pk,
                    asset__in=uncovered_assets,
                ).select_related("field")
                if not _custom_value_is_empty(value)
            }
            missing_count = uncovered_count - len(present_ids)
            if missing_count:
                raise DRFValidationError({
                    "global_required": f"当前有 {missing_count} 台在库/在用资产尚未填写该字段，不能直接设为全局必填",
                })


def raise_if_fieldset_conflicts(assets: QuerySet[Asset], items, *, detail: str) -> None:
    conflicts = fieldset_asset_conflicts(assets, items)
    if conflicts["incompatible_fields"] or conflicts["missing_required_fields"]:
        raise FieldsetConflictAPIException(detail=detail, **conflicts)


def validate_fieldset_items(items) -> None:
    field_ids = [item["field"].pk for item in items]
    if len(field_ids) != len(set(field_ids)):
        raise DRFValidationError("同一字段不能在字段集中重复出现")
    for item in items:
        if item["required"] and not item["field"].form_visible:
            raise DRFValidationError(f"必填字段“{item['field'].name}”必须在资产表单中显示")


@transaction.atomic
def replace_fieldset_items(fieldset: CustomFieldSet, items):
    """Validate and replace members while preserving existing asset values."""
    fieldset = CustomFieldSet.objects.select_for_update().get(pk=fieldset.pk)
    existing_ids = set(fieldset.items.values_list("field_id", flat=True))
    field_ids = existing_ids | {item["field"].pk for item in items}
    current_fields = {field.pk: field for field in CustomField.objects.select_for_update().filter(pk__in=field_ids).order_by("pk")}
    if any(item["field"].pk not in current_fields for item in items):
        raise DRFValidationError({"items": "字段已被删除，请重新选择"})
    items = [{**item, "field": current_fields[item["field"].pk]} for item in items]
    validate_fieldset_items(items)
    inactive = [
        item["field"].name
        for item in items
        if not item["field"].is_active and item["field"].pk not in existing_ids
    ]
    if inactive:
        raise DRFValidationError({"items": f"停用字段不能新增到字段集：{'、'.join(inactive)}"})

    raise_if_fieldset_conflicts(
        assets_using_fieldset(fieldset),
        items,
        detail="修改字段集会使现有资产值失去归属或缺少必填字段",
    )
    fieldset.items.all().delete()
    CustomFieldSetItem.objects.bulk_create([
        CustomFieldSetItem(fieldset=fieldset, **item) for item in items
    ])
    fieldset.save(update_fields=["updated_at"])
    return fieldset
