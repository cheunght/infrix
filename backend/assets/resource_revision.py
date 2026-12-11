"""Conditional master-data writes under their existing business lock order."""
from collections.abc import Mapping

from django.db import transaction
from drf_spectacular.utils import extend_schema, OpenApiParameter, OpenApiTypes
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.response import Response

from .models import RevisionedModel, Rack, ServerRoom, FaultEvent, RepairRecord, InventoryTask, InventoryItem, Attachment
from .physical_location import lock_rack_location, lock_server_room_location


def check_resource_revision(instance, request):
    check_revision(instance.revision, request.headers.get("If-Match"))


def check_revision(current_revision, raw, *, allow_zero=False):
    if not raw:
        raise ResourceRevisionRequired()
    token = str(raw).strip()
    if token.startswith('"') and token.endswith('"'):
        token = token[1:-1]
    if len(token) > 20 or not token.isascii() or not token.isdecimal() or int(token) < (0 if allow_zero else 1):
        raise ValidationError({"code": "resource_revision_invalid", "detail": "If-Match 必须是读取记录时返回的修订号"})
    if int(token) != current_revision:
        raise ResourceRevisionConflict({"code": "resource_revision_conflict", "current_revision": current_revision,
            "detail": "记录已被其他操作更新，当前修改未保存；请重新读取并确认差异后提交"})


class ResourceRevisionRequired(APIException):
    status_code = 428
    default_detail = {"code": "resource_revision_required", "detail": "请重新读取记录，并携带 If-Match 修订号后提交修改"}


class ResourceRevisionConflict(APIException):
    status_code = 409


class ResourceRevisionViewSetMixin:
    @extend_schema(parameters=[OpenApiParameter("If-Match", OpenApiTypes.STR, location=OpenApiParameter.HEADER,
        description="可编辑记录的 revision；受保护记录必填，缺少 428，过期 409。")])
    @transaction.atomic
    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if not isinstance(instance, RevisionedModel):
            return super().update(request, *args, **kwargs)
        if isinstance(instance, (FaultEvent, RepairRecord, InventoryTask, InventoryItem, Attachment)):
            # Business views compare under their domain's existing lock order.
            check_resource_revision(instance, request)
            return super().update(request, *args, **kwargs)
        partial = kwargs.pop("partial", False)
        # Facilities must retain center -> room -> rack -> asset order.
        model = type(instance)
        payload = request.data if isinstance(request.data, Mapping) else {}
        try:
            if isinstance(instance, Rack):
                instance = lock_rack_location(rack_id=instance.pk, target_room_id=payload.get("room"))
            elif isinstance(instance, ServerRoom):
                instance = lock_server_room_location(room_id=instance.pk, target_data_center_id=payload.get("data_center"))
            else:
                instance = model.objects.select_for_update().get(pk=instance.pk)
        except model.DoesNotExist as exc:
            raise NotFound("记录已被删除，请刷新后再操作") from exc
        from .data_scope import require_object, require_queryset, location_assets
        require_object(instance)
        affected = location_assets(instance)
        if affected is not None:
            require_queryset(affected)
        check_resource_revision(instance, request)
        # Preserve the normal response's annotations and related projections.
        instance = self.get_queryset().get(pk=instance.pk)
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        serializer.instance.refresh_from_db(fields=["revision"])
        serializer.instance._prefetched_objects_cache = {}
        return Response(serializer.data)


class ResourceRevisionSerializerMixin:
    def to_representation(self, instance):
        data = super().to_representation(instance)
        from .data_scope import scope_for
        request = self.context.get("request")
        if request is not None:
            scope = scope_for(request.user)
            if not scope.global_stock_metrics and instance.__class__.__name__ == "SparePart":
                for key in ("total_quantity", "location_count", "has_stock_movements", "is_low_stock"):
                    if key in data:
                        data[key] = None
                data["global_stock_metrics_visible"] = False
            elif instance.__class__.__name__ == "SparePart":
                data["global_stock_metrics_visible"] = True
            model_name = instance.__class__.__name__
            center_id = instance.pk if model_name == "DataCenter" else getattr(instance, "data_center_id", None)
            if (not scope.global_read and model_name not in {"DataCenter", "ServerRoom", "Rack"}) or (model_name in {"DataCenter", "ServerRoom"} and not scope.full_department_access(center_id=center_id)):
                for key in ("assets_count", "asset_count", "assigned_assets_count"):
                    if key in data:
                        data[key] = None
        return data

    def get_fields(self):
        from rest_framework import serializers
        fields = super().get_fields()
        fields["revision"] = serializers.IntegerField(read_only=True)
        for key in ("assets_count", "asset_count", "assigned_assets_count"):
            if key in fields:
                fields[key].allow_null = True
        return fields
