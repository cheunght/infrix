"""Domain operations for independent maintenance service contracts and asset synchronization."""

from __future__ import annotations

import calendar
from datetime import date

from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError

from .audit import asset_audit_snapshot, model_snapshot, write_audit_log
from .data_scope import scoped
from .models import (
    Asset,
    MaintenanceContract,
    ServiceContract,
    ServiceContractAsset,
)
from .organization_access import can
from .runtime_clock import system_localdate


def _add_months(base: date, months: int) -> date:
    month_index = base.month - 1 + months
    year = base.year + month_index // 12
    month = month_index % 12 + 1
    day = min(base.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _sync_single_asset_maintenance(contract: ServiceContract, asset: Asset, *, request=None, source: str):
    before = asset_audit_snapshot(asset.pk)
    provider = contract.resolved_provider_name
    defaults = {
        "provider": provider,
        "contract_no": contract.contract_no,
        "start_date": contract.start_date,
        "expiry_date": contract.expiry_date,
    }
    mc, created = MaintenanceContract.objects.get_or_create(asset=asset, defaults=defaults)
    if not created:
        changed = []
        for field, value in defaults.items():
            if getattr(mc, field) != value:
                setattr(mc, field, value)
                changed.append(field)
        if changed:
            mc.save(update_fields=[*changed, "updated_at"])
    after = asset_audit_snapshot(asset.pk)
    if request is not None and (created or before != after):
        write_audit_log(
            request,
            action="update",
            resource_type="asset",
            resource_id=asset.pk,
            before=before,
            after=after,
            extra={"source": source, "service_contract_id": contract.pk, "contract_no": contract.contract_no},
        )


def bind_contract_assets(
    request,
    contract: ServiceContract,
    asset_ids: list[int],
    *,
    sync_maintenance: bool = True,
) -> dict:
    if not can(request.user, "assets.manage"):
        raise PermissionDenied("绑定合同资产需要 assets.manage 权限")
    unique_ids = list(dict.fromkeys(int(item) for item in asset_ids if int(item) > 0))
    if not unique_ids:
        raise DRFValidationError({"asset_ids": "请至少选择一台资产"})
    if len(unique_ids) > 200:
        raise DRFValidationError({"asset_ids": "单次最多绑定 200 台资产"})

    writable_assets = {
        asset.pk: asset
        for asset in scoped(Asset.objects.filter(pk__in=unique_ids), user=request.user, write=True)
    }
    bound = 0
    already_bound = 0
    synced = 0
    skipped = []

    with transaction.atomic():
        locked_contract = ServiceContract.objects.select_related("supplier").select_for_update().get(pk=contract.pk)
        existing_asset_ids = set(
            ServiceContractAsset.objects.filter(
                contract=locked_contract,
                asset_id__in=list(writable_assets.keys()),
            ).values_list("asset_id", flat=True)
        )
        for asset_id in unique_ids:
            asset = writable_assets.get(asset_id)
            if asset is None:
                skipped.append({"id": asset_id, "reason": "资产不存在、已归档或不在当前写入范围内"})
                continue
            if asset_id in existing_asset_ids:
                already_bound += 1
            else:
                ServiceContractAsset.objects.create(contract=locked_contract, asset=asset)
                bound += 1
            if sync_maintenance:
                _sync_single_asset_maintenance(
                    locked_contract,
                    asset,
                    request=request,
                    source="service_contract_bind",
                )
                synced += 1
        write_audit_log(
            request,
            action="bind_assets",
            resource_type="service_contract",
            resource_id=locked_contract.pk,
            after=model_snapshot(locked_contract),
            extra={
                "bound": bound,
                "already_bound": already_bound,
                "synced": synced,
                "skipped_count": len(skipped),
            },
        )
    return {
        "requested": len(unique_ids),
        "bound": bound,
        "already_bound": already_bound,
        "synced": synced,
        "skipped": skipped,
    }


def unbind_contract_asset(request, contract: ServiceContract, asset_id: int) -> None:
    if not can(request.user, "assets.manage"):
        raise PermissionDenied("解绑合同资产需要 assets.manage 权限")
    with transaction.atomic():
        deleted, _ = ServiceContractAsset.objects.filter(contract=contract, asset_id=asset_id).delete()
        if not deleted:
            raise DRFValidationError({"detail": "该资产未关联此维保合同"})
        write_audit_log(
            request,
            action="unbind_asset",
            resource_type="service_contract",
            resource_id=contract.pk,
            extra={"asset_id": asset_id},
        )


def renew_service_contract(request, contract: ServiceContract, validated: dict) -> dict:
    if not can(request.user, "assets.manage"):
        raise PermissionDenied("续签维保合同需要 assets.manage 权限")
    mode = validated["mode"]
    sync_assets = bool(validated.get("sync_assets", True))
    today = system_localdate()

    with transaction.atomic():
        locked = ServiceContract.objects.select_related("supplier").select_for_update().get(pk=contract.pk)
        before = model_snapshot(locked)
        if mode == "extend_months":
            months = int(validated["extend_months"])
            base_date = locked.expiry_date if locked.expiry_date and locked.expiry_date >= today else today
            new_expiry = _add_months(base_date, months)
        else:
            new_expiry = validated["new_expiry_date"]

        locked.expiry_date = new_expiry
        if locked.status == "expired" and new_expiry >= today:
            locked.status = "active"
        if validated.get("contract_no"):
            new_no = str(validated["contract_no"]).strip()
            if new_no and new_no != locked.contract_no:
                if ServiceContract.objects.filter(contract_no=new_no).exclude(pk=locked.pk).exists():
                    raise DRFValidationError({"contract_no": "合同编号已存在"})
                locked.contract_no = new_no
        if "amount" in validated and validated["amount"] is not None:
            locked.amount = validated["amount"]
        if validated.get("notes"):
            extra_note = str(validated["notes"]).strip()
            locked.notes = f"{locked.notes}\n{extra_note}".strip() if locked.notes else extra_note
        locked.save()

        synced_assets = 0
        if sync_assets:
            linked_ids = list(
                ServiceContractAsset.objects.filter(contract=locked).values_list("asset_id", flat=True)
            )
            if linked_ids:
                writable_assets = scoped(Asset.objects.filter(pk__in=linked_ids), user=request.user, write=True)
                for asset in writable_assets:
                    _sync_single_asset_maintenance(
                        locked,
                        asset,
                        request=request,
                        source="service_contract_renew",
                    )
                    synced_assets += 1

        write_audit_log(
            request,
            action="renew",
            resource_type="service_contract",
            resource_id=locked.pk,
            before=before,
            after=model_snapshot(locked),
            extra={"new_expiry_date": new_expiry.isoformat(), "synced_assets": synced_assets},
        )
    return {
        "contract_id": locked.pk,
        "contract_no": locked.contract_no,
        "expiry_date": locked.expiry_date,
        "status": locked.status,
        "synced_assets": synced_assets,
    }
