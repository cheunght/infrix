"""Asset batches: independent per-record transactions and safe result projections."""
import calendar
from datetime import date
from uuid import uuid4

from django.core.exceptions import ObjectDoesNotExist, ValidationError as DjangoValidationError
from django.db import DatabaseError, transaction
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError as DRFValidationError

from .asset_writes import _require_manager, archive_asset, assign_asset, return_asset, transfer_asset
from .audit import asset_audit_snapshot, model_snapshot, write_audit_log
from .data_scope import require_object, scoped
from .models import Asset, AssetTag, DataCenter, MaintenanceContract, Person, Rack, ServerRoom, Tag
from .organization_access import can
from .physical_location import clear_asset_placement, lock_asset_location, place_asset
from .runtime_clock import system_localdate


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


def _apply_bulk_edit(request, instance, changes, batch_operation_id):
    """Apply the explicitly selected asset fields inside one asset transaction."""
    from .serializers import AssetWriteSerializer
    before = asset_audit_snapshot(instance.pk)
    write_data = {}
    changed_fields = []

    status_change = changes.get("status", {})
    if status_change.get("enabled"):
        changed_fields.append("status")
        write_data["status"] = status_change["value"]

    model_change = changes.get("model", {})
    if model_change.get("enabled"):
        changed_fields.append("model")
        if model_change["mode"] == "set":
            write_data["asset_model"] = model_change["asset_model"]
        else:
            write_data.update({
                "asset_model": None,
                "device_type": model_change["device_type"],
                "manufacturer": model_change.get("manufacturer"),
                "model_text": model_change.get("model_text", ""),
            })

    purpose_change = changes.get("purpose", {})
    if purpose_change.get("enabled"):
        changed_fields.append("purpose")
        write_data["purpose"] = "" if purpose_change["action"] == "clear" else purpose_change.get("value", "")

    tag_change = changes.get("tags", {})
    if tag_change.get("enabled"):
        changed_fields.append("tags")
        requested_tag_ids = set(tag_change.get("values", []))
        requested_tags = list(Tag.objects.filter(pk__in=requested_tag_ids))
        if len(requested_tags) != len(requested_tag_ids):
            raise DRFValidationError({"tags": "存在不存在的标签"})
        existing_tag_ids = set(AssetTag.objects.filter(asset_id=instance.pk).values_list("tag_id", flat=True))
        if tag_change["mode"] != "remove" and any(
            not tag.is_active and tag.pk not in existing_tag_ids for tag in requested_tags
        ):
            raise DRFValidationError({"tags": "停用的标签不能用于资产"})
        requested_by_id = {tag.pk: tag for tag in requested_tags}
        if tag_change["mode"] == "add":
            final_ids = list(dict.fromkeys([*existing_tag_ids, *requested_by_id]))
        elif tag_change["mode"] == "remove":
            remove_ids = set(requested_by_id)
            final_ids = [tag_id for tag_id in existing_tag_ids if tag_id not in remove_ids]
        else:
            final_ids = list(dict.fromkeys(requested_by_id))
        write_data["tags"] = final_ids

    if write_data:
        serializer = AssetWriteSerializer(
            instance=instance,
            data=write_data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        instance = serializer.save()

    location_change = changes.get("location", {})
    if location_change.get("enabled"):
        changed_fields.append("location")
        if location_change["action"] == "clear":
            clear_asset_placement(asset_id=instance.pk)
        else:
            data_center = DataCenter.objects.filter(pk=location_change["data_center"]).first()
            room = ServerRoom.objects.select_related("data_center").filter(
                pk=location_change["server_room"],
                data_center_id=location_change["data_center"],
            ).first()
            rack = Rack.objects.select_related("room__data_center").filter(
                pk=location_change["rack"],
                room_id=location_change["server_room"],
            ).first()
            if not data_center:
                raise DRFValidationError({"location.data_center": "数据中心不存在"})
            if not room:
                raise DRFValidationError({"location.server_room": "机房不属于所选数据中心"})
            if not rack:
                raise DRFValidationError({"location.rack": "机柜不属于所选机房"})
            place_asset(
                asset_id=instance.pk,
                rack_id=rack.pk,
                start_u=location_change["start_u"],
                end_u=location_change["end_u"],
            )

    after = asset_audit_snapshot(instance.pk)
    write_audit_log(
        request,
        action="bulk_update",
        resource_type="asset",
        resource_id=instance.pk,
        before=before,
        after=after,
        extra={
            "source": "asset_bulk_edit",
            "batch_operation_id": str(batch_operation_id),
            "changed_fields": changed_fields,
        },
    )
    return instance

def batch_archive_assets(request, asset_ids):
    _require_manager(request.user)
    batch_operation_id = uuid4()
    results = []
    succeeded = 0
    for asset_id in asset_ids:
        asset_no = f"ID {asset_id}"
        try:
            with transaction.atomic():
                if not scoped(Asset.objects.filter(pk=asset_id), user=request.user, write=True).exists():
                    raise Asset.DoesNotExist
                lock_asset_location(asset_id=asset_id)
                instance = Asset.objects.select_for_update().get(pk=asset_id)
                asset_no = instance.asset_no
                archive_asset(
                    asset_id=instance.pk,
                    request=request,
                    batch_operation_id=batch_operation_id,
                )
        except (Asset.DoesNotExist, PermissionDenied):
            results.append({
                "id": asset_id,
                "asset_no": f"ID {asset_id}",
                "success": False,
                "code": "NOT_FOUND",
                "reason": "资产不存在、已归档或不在写入范围内",
            })
        except DRFValidationError as exc:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "code": "PROTECTED",
                "reason": _batch_error_message(exc, "资产当前不能归档"),
            })
        except DatabaseError:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "code": "CONFLICT",
                "reason": "资产当前存在关联数据，未归档",
            })
        else:
            succeeded += 1
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": True,
                "code": "",
                "reason": "",
            })
    response_data = {
        "requested": len(asset_ids),
        "succeeded": succeeded,
        "failed": len(asset_ids) - succeeded,
        "results": results,
    }
    return response_data

def batch_assign_assets(request, validated, *, expected_from_person_id=None, batch_operation_id=None):
    _require_manager(request.user)
    asset_ids = validated["ids"]
    action = validated["action"]
    target_person = validated.get("target_person")
    target_person_id = target_person.pk if target_person is not None else None
    reason = validated.get("reason", "")
    batch_operation_id = batch_operation_id or uuid4()
    results = []
    succeeded = 0
    actor = request.user if request.user.is_authenticated else None

    for asset_id in asset_ids:
        asset_no = f"ID {asset_id}"
        try:
            with transaction.atomic():
                if not scoped(Asset.objects.filter(pk=asset_id), user=request.user, write=True).exists():
                    raise Asset.DoesNotExist
                lock_asset_location(asset_id=asset_id)
                instance = Asset.objects.select_for_update().get(pk=asset_id)
                asset_no = instance.asset_no
                if expected_from_person_id is not None and instance.assigned_person_id != expected_from_person_id:
                    raise DRFValidationError({"code": "ASSIGNEE_CHANGED", "detail": "该资产已不再当前人员名下"})
                if action == "assign":
                    assign_asset(
                        asset_id=asset_id,
                        target_person_id=target_person_id,
                        actor=actor,
                        request=request,
                        reason=reason,
                        batch_operation_id=batch_operation_id,
                    )
                elif action == "return":
                    return_asset(
                        asset_id=asset_id,
                        actor=actor,
                        request=request,
                        reason=reason,
                        batch_operation_id=batch_operation_id,
                    )
                else:
                    transfer_asset(
                        asset_id=asset_id,
                        target_person_id=target_person_id,
                        actor=actor,
                        request=request,
                        reason=reason,
                        batch_operation_id=batch_operation_id,
                    )
        except (Asset.DoesNotExist, PermissionDenied):
            results.append({
                "id": asset_id,
                "asset_no": f"ID {asset_id}",
                "success": False,
                "code": "NOT_FOUND",
                "reason": "资产不存在、已归档或不在写入范围内",
            })
        except DRFValidationError as exc:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "code": _batch_error_code(exc, "ASSIGNMENT_REJECTED"),
                "reason": _batch_error_message(exc, "资产当前不能执行使用人操作"),
            })
        except DatabaseError:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "code": "CONFLICT",
                "reason": "资产当前存在并发变更，未执行使用人操作",
            })
        else:
            succeeded += 1
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": True,
                "code": "",
                "reason": "",
            })

    response_data = {
        "requested": len(asset_ids),
        "succeeded": succeeded,
        "failed": len(asset_ids) - succeeded,
        "results": results,
    }
    return response_data


def handoff_person_assets(request, person, validated):
    _require_manager(request.user)
    disable_person = bool(validated.get("disable_person"))
    if disable_person and not (can(request.user, "settings.manage") or can(request.user, "organization.manage")):
        raise PermissionDenied("当前角色没有停用人员的权限")

    explicit_ids = validated.get("asset_ids")
    if explicit_ids is not None:
        asset_ids = list(explicit_ids)
    else:
        asset_ids = list(
            scoped(
                Asset.objects.filter(assigned_person_id=person.pk).order_by("asset_no", "id"),
                user=request.user,
                write=True,
            ).values_list("id", flat=True)[:100]
        )

    batch_operation_id = uuid4()
    if asset_ids:
        batch_result = batch_assign_assets(
            request,
            {
                "ids": asset_ids,
                "action": validated["action"],
                "target_person": validated.get("target_person"),
                "reason": validated.get("reason", ""),
            },
            expected_from_person_id=person.pk,
            batch_operation_id=batch_operation_id,
        )
    else:
        batch_result = {"requested": 0, "succeeded": 0, "failed": 0, "results": []}

    person_disabled = False
    disable_blocked_reason = ""
    with transaction.atomic():
        locked_person = Person.objects.select_for_update().get(pk=person.pk)
        remaining_asset_count = Asset.objects.filter(assigned_person_id=locked_person.pk).count()
        if disable_person:
            if not locked_person.is_active:
                person_disabled = True
            elif remaining_asset_count > 0:
                disable_blocked_reason = f"该人员名下仍有 {remaining_asset_count} 项未处理资产，暂未停用"
            else:
                before = model_snapshot(locked_person)
                locked_person.is_active = False
                locked_person.save(update_fields=["is_active", "updated_at", "revision"])
                write_audit_log(
                    request,
                    action="update",
                    resource_type="person",
                    resource_id=locked_person.pk,
                    before=before,
                    after=model_snapshot(locked_person),
                    extra={
                        "source": "person_handoff",
                        "batch_operation_id": str(batch_operation_id),
                        "reason": str(validated.get("reason", "") or "").strip(),
                    },
                )
                person_disabled = True

    return {
        **batch_result,
        "remaining_asset_count": remaining_asset_count,
        "person_disabled": person_disabled,
        "disable_blocked_reason": disable_blocked_reason,
    }

def bulk_edit_assets(request, validated):
    _require_manager(request.user)
    batch_operation_id = uuid4()
    results = []
    succeeded = 0
    for asset_id in validated["ids"]:
        asset_no = f"ID {asset_id}"
        try:
            with transaction.atomic():
                if not scoped(Asset.objects.filter(pk=asset_id), user=request.user, write=True).exists():
                    raise Asset.DoesNotExist
                location_change = validated["changes"].get("location", {})
                if location_change.get("enabled"):
                    if location_change.get("action") == "clear":
                        lock_asset_location(asset_id=asset_id)
                    else:
                        lock_asset_location(
                            asset_id=asset_id,
                            target_rack_id=location_change.get("rack"),
                        )
                else:
                    lock_asset_location(asset_id=asset_id)
                instance = Asset.objects.select_for_update().get(pk=asset_id)
                asset_no = instance.asset_no
                _apply_bulk_edit(request, instance, validated["changes"], batch_operation_id)
        except (ObjectDoesNotExist, PermissionDenied):
            results.append({
                "id": asset_id,
                "asset_no": f"ID {asset_id}",
                "success": False,
                "code": "NOT_FOUND",
                "reason": "资产不存在、已归档或操作涉及未授权范围",
            })
        except (DRFValidationError, APIException) as exc:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "code": _batch_error_code(exc, "BULK_EDIT_REJECTED"),
                "reason": _batch_error_message(exc, "资产当前不能执行批量编辑"),
            })
        except DjangoValidationError as exc:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "code": "BULK_EDIT_REJECTED",
                "reason": _batch_error_message(exc, "资产当前不能执行批量编辑"),
            })
        except DatabaseError:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "code": "CONFLICT",
                "reason": "资产当前存在并发变更，未执行批量编辑",
            })
        else:
            succeeded += 1
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": True,
                "code": "",
                "reason": "",
            })
    response_data = {
        "requested": len(validated["ids"]),
        "succeeded": succeeded,
        "failed": len(validated["ids"]) - succeeded,
        "results": results,
    }
    return response_data


def _add_months(base_date, months):
    total_months = (base_date.year * 12 + (base_date.month - 1)) + months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    day = min(base_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def batch_renew_maintenance(request, validated):
    _require_manager(request.user)
    batch_operation_id = uuid4()
    today = system_localdate()
    mode = validated["mode"]
    extend_months = validated.get("extend_months")
    fixed_expiry = validated.get("expiry_date")
    explicit_start = validated.get("start_date")
    explicit_provider = (validated.get("provider") or "").strip()
    explicit_contract_no = (validated.get("contract_no") or "").strip()
    explicit_notes = (validated.get("notes") or "").strip()

    results = []
    succeeded = 0
    for asset_id in validated["ids"]:
        asset_no = f"ID {asset_id}"
        new_expiry = None
        try:
            with transaction.atomic():
                if not scoped(Asset.objects.filter(pk=asset_id), user=request.user, write=True).exists():
                    raise Asset.DoesNotExist
                instance = Asset.objects.select_for_update().get(pk=asset_id)
                require_object(instance, user=request.user)
                asset_no = instance.asset_no
                if instance.status == "retired":
                    raise DRFValidationError({"detail": "报废资产不支持续保", "code": "RETIRED_ASSET"})
                before = asset_audit_snapshot(instance.pk)
                existing = MaintenanceContract.objects.select_for_update().filter(asset=instance).first()

                if mode == "fixed_date":
                    new_expiry = fixed_expiry
                else:
                    if existing and existing.expiry_date and existing.expiry_date >= today:
                        base_date = existing.expiry_date
                    else:
                        base_date = explicit_start or today
                    try:
                        new_expiry = _add_months(base_date, extend_months)
                    except ValueError as exc:
                        raise DRFValidationError({"expiry_date": "续保后的到期日超出支持范围"}) from exc

                if explicit_start is not None:
                    new_start = explicit_start
                elif existing and existing.start_date:
                    new_start = existing.start_date
                else:
                    new_start = today

                if new_start and new_expiry and new_expiry < new_start:
                    raise DRFValidationError({"expiry_date": "续保后的到期日不能早于维保开始日"})

                provider = explicit_provider if explicit_provider else (existing.provider if existing else "")
                contract_no = explicit_contract_no if explicit_contract_no else (existing.contract_no if existing else "")
                notes = explicit_notes if explicit_notes else (existing.notes if existing else "")

                MaintenanceContract.objects.update_or_create(
                    asset=instance,
                    defaults={
                        "provider": provider,
                        "contract_no": contract_no,
                        "start_date": new_start,
                        "expiry_date": new_expiry,
                        "notes": notes,
                    },
                )
                after = asset_audit_snapshot(instance.pk)
                write_audit_log(
                    request,
                    action="maintenance_renew",
                    resource_type="asset",
                    resource_id=instance.pk,
                    before=before,
                    after=after,
                    extra={
                        "source": "batch_maintenance_renew",
                        "batch_operation_id": str(batch_operation_id),
                        "mode": mode,
                        "extend_months": extend_months,
                        "expiry_date": new_expiry.isoformat() if new_expiry else None,
                    },
                )
        except (ObjectDoesNotExist, PermissionDenied):
            results.append({
                "id": asset_id,
                "asset_no": f"ID {asset_id}",
                "success": False,
                "expiry_date": None,
                "code": "NOT_FOUND",
                "reason": "资产不存在、已归档或不在写入范围内",
            })
        except (DRFValidationError, APIException) as exc:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "expiry_date": None,
                "code": _batch_error_code(exc, "RENEW_REJECTED"),
                "reason": _batch_error_message(exc, "当前资产无法执行续保"),
            })
        except DjangoValidationError as exc:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "expiry_date": None,
                "code": "RENEW_REJECTED",
                "reason": _batch_error_message(exc, "当前资产无法执行续保"),
            })
        except DatabaseError:
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": False,
                "expiry_date": None,
                "code": "CONFLICT",
                "reason": "资产当前存在并发变更，未执行续保",
            })
        else:
            succeeded += 1
            results.append({
                "id": asset_id,
                "asset_no": asset_no,
                "success": True,
                "expiry_date": new_expiry,
                "code": "",
                "reason": "",
            })

    return {
        "requested": len(validated["ids"]),
        "succeeded": succeeded,
        "failed": len(validated["ids"]) - succeeded,
        "results": results,
    }


def batch_create_assets(request, validated):
    """Create a batch of similar assets with sequential auto-numbering and per-row atomicity."""
    from .models import AssetModel
    from .serializers import AssetSerializer, AssetWriteSerializer

    _require_manager(request.user)
    common = dict(validated.get("common") or {})
    items = list(validated.get("items") or [])
    name_prefix = str(common.pop("name_prefix", "") or "").strip()
    common_config = dict(common.pop("configuration", None) or {})
    default_model_label = ""
    if common.get("asset_model"):
        model_obj = AssetModel.objects.filter(pk=common["asset_model"]).only("name").first()
        if model_obj:
            default_model_label = model_obj.name
    batch_operation_id = uuid4()

    created_ids: list[int] = []
    results = []
    succeeded = 0

    for index, raw_item in enumerate(items, start=1):
        item = dict(raw_item)
        asset_no_input = str(item.get("asset_no") or "").strip()
        serial_number = str(item.get("serial_number") or "").strip()
        item_name = str(item.get("name") or "").strip()
        if not item_name:
            if name_prefix:
                item_name = f"{name_prefix}{index:02d}"
            elif default_model_label:
                item_name = f"{default_model_label}-{index:02d}"
            elif common.get("model_text"):
                item_name = f"{common['model_text']}-{index:02d}"
            else:
                item_name = f"资产-{index:02d}"

        payload = {
            **common,
            "asset_no": asset_no_input,
            "name": item_name,
        }
        if serial_number:
            payload["serial_number"] = serial_number
        else:
            payload["serial_number"] = None
        if str(item.get("notes") or "").strip():
            payload["notes"] = str(item["notes"]).strip()

        row_config = dict(common_config)
        for ip_key in ("business_ip", "management_ip", "oob_ip"):
            ip_val = str(item.get(ip_key) or "").strip()
            if ip_val:
                row_config[ip_key] = ip_val
        if row_config:
            payload["configuration"] = row_config

        try:
            with transaction.atomic():
                serializer = AssetWriteSerializer(
                    data=payload,
                    context={"request": request, "asset_write_audit": False},
                )
                serializer.is_valid(raise_exception=True)
                asset = serializer.save()
                after = asset_audit_snapshot(asset.pk)
                write_audit_log(
                    request,
                    action="create",
                    resource_type="asset",
                    resource_id=asset.pk,
                    before=None,
                    after=after,
                    extra={
                        "source": "asset_batch_create",
                        "batch_operation_id": str(batch_operation_id),
                        "row_index": index,
                    },
                )
        except (DRFValidationError, APIException) as exc:
            results.append({
                "index": index,
                "id": None,
                "asset_no": asset_no_input,
                "name": item_name,
                "serial_number": serial_number,
                "success": False,
                "code": _batch_error_code(exc, "CREATE_REJECTED"),
                "reason": _batch_error_message(exc, "该行资产校验失败，未创建"),
            })
        except DjangoValidationError as exc:
            results.append({
                "index": index,
                "id": None,
                "asset_no": asset_no_input,
                "name": item_name,
                "serial_number": serial_number,
                "success": False,
                "code": "CREATE_REJECTED",
                "reason": _batch_error_message(exc, "该行资产校验失败，未创建"),
            })
        except DatabaseError:
            results.append({
                "index": index,
                "id": None,
                "asset_no": asset_no_input,
                "name": item_name,
                "serial_number": serial_number,
                "success": False,
                "code": "CONFLICT",
                "reason": "资产编号、序列号或 IP 与现有资产冲突",
            })
        else:
            succeeded += 1
            created_ids.append(asset.pk)
            results.append({
                "index": index,
                "id": asset.pk,
                "asset_no": asset.asset_no,
                "name": asset.name,
                "serial_number": asset.serial_number or "",
                "success": True,
                "code": "",
                "reason": "",
            })

    created_assets = []
    if created_ids:
        queryset = (
            Asset.objects.select_related(
                "asset_model__manufacturer",
                "asset_model__device_type",
                "standalone_manufacturer",
                "standalone_device_type",
                "asset_data_center",
                "owning_department",
                "assigned_person__department",
                "rack_allocation__rack__room__data_center",
            )
            .prefetch_related("network_addresses", "asset_tags__tag", "procurement_records", "maintenance_contracts")
            .filter(pk__in=created_ids)
        )
        by_id = {asset.pk: asset for asset in queryset}
        ordered = [by_id[pk] for pk in created_ids if pk in by_id]
        created_assets = AssetSerializer(ordered, many=True, context={"request": request}).data

    return {
        "requested": len(items),
        "succeeded": succeeded,
        "failed": len(items) - succeeded,
        "results": results,
        "created_assets": created_assets,
    }

