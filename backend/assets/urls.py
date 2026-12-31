from rest_framework.routers import DefaultRouter
from django.urls import path
from .notification_views import notification_digest_status, notification_digest_send
from .web_maintenance import operation_status
from .branding import public_branding, branding_image, branding_configuration
from .views import AssetModelViewSet, AuditLogViewSet, AssetViewSet, AttachmentViewSet, CustomFieldOptionViewSet, CustomFieldSetViewSet, CustomFieldViewSet, DataCenterViewSet, DepartmentViewSet, DeviceTypeViewSet, FaultEventViewSet, GroupViewSet, InventoryItemViewSet, InventoryTaskViewSet, ManufacturerViewSet, NotificationDeliveryViewSet, PersonViewSet, RackViewSet, RepairRecordViewSet, ServerRoomViewSet, ServiceContractViewSet, SoftwareLicenseViewSet, SparePartCategoryViewSet, SparePartViewSet, SpareStockViewSet, SpareStockTransactionViewSet, SupplierViewSet, TagViewSet, UserViewSet, alerts_overview, asset_inventory_records, asset_model_export, asset_model_import, asset_model_import_preview, asset_model_import_template, dashboard_overview, facilities_summary, inventory_inspectors, license_export, license_summary, repair_record_export, rack_layout_export, spare_part_export, spare_transaction_export, auth_login, auth_me, auth_logout, auth_csrf, auth_change_password, auth_2fa_status, auth_2fa_setup, auth_2fa_confirm, auth_2fa_disable, auth_2fa_verify, auth_api_tokens, auth_api_token_revoke, auth_ldap_status, auth_ldap_config, auth_ldap_diagnostics, operational_status, smtp_test_email, webhook_test_message, system_reset, system_settings, system_backups, system_backup_download, system_backup_delete, system_backup_restore, asset_import, asset_import_preview, asset_import_template, asset_export, asset_export_columns, department_import, department_import_preview, department_import_template, people_import, people_import_preview, people_import_template

router = DefaultRouter()
router.register("assets", AssetViewSet)
router.register("attachments", AttachmentViewSet, basename="attachment")
router.register("people", PersonViewSet, basename="person")
router.register("racks", RackViewSet)
router.register("server-rooms", ServerRoomViewSet, basename="server-room")
router.register("data-centers", DataCenterViewSet, basename="data-center")
router.register("departments", DepartmentViewSet, basename="department")
router.register("manufacturers", ManufacturerViewSet, basename="manufacturer")
router.register("device-types", DeviceTypeViewSet, basename="device-type")
router.register("asset-models", AssetModelViewSet, basename="asset-model")
router.register("spare-part-categories", SparePartCategoryViewSet, basename="spare-part-category")
router.register("custom-fields", CustomFieldViewSet, basename="custom-field")
router.register("custom-fieldsets", CustomFieldSetViewSet, basename="custom-fieldset")
router.register("custom-field-options", CustomFieldOptionViewSet, basename="custom-field-option")
router.register("tags", TagViewSet, basename="tag")
router.register("users", UserViewSet, basename="user")
router.register("roles", GroupViewSet, basename="role")
router.register("fault-events", FaultEventViewSet)
router.register("repair-records", RepairRecordViewSet)
router.register("licenses", SoftwareLicenseViewSet)
router.register("spare-parts", SparePartViewSet, basename="spare-part")
router.register("spare-stocks", SpareStockViewSet, basename="spare-stock")
router.register("spare-transactions", SpareStockTransactionViewSet, basename="spare-transaction")
router.register("audit-logs", AuditLogViewSet, basename="audit-log")
router.register("notification-deliveries", NotificationDeliveryViewSet, basename="notification-delivery")
router.register("inventory-tasks", InventoryTaskViewSet, basename="inventory-task")
router.register("inventory-items", InventoryItemViewSet, basename="inventory-item")
router.register("suppliers", SupplierViewSet, basename="supplier")
router.register("service-contracts", ServiceContractViewSet, basename="service-contract")

urlpatterns = [
    path("system/notification-digest/status/", notification_digest_status),
    path("system/notification-digest/send/", notification_digest_send),
    path("system/backups/operations/<uuid:operation_id>/", operation_status),
    path("system/operations/", operational_status),
    path("branding/", public_branding),
    path("branding/images/<str:kind>/", branding_image),
    path("system/settings/branding/", branding_configuration),
    path("auth/login/", auth_login),
    path("auth/csrf/", auth_csrf),
    path("auth/me/", auth_me),
    path("auth/logout/", auth_logout),
    path("auth/change-password/", auth_change_password),
    path("auth/2fa/status/", auth_2fa_status),
    path("auth/2fa/setup/", auth_2fa_setup),
    path("auth/2fa/confirm/", auth_2fa_confirm),
    path("auth/2fa/disable/", auth_2fa_disable),
    path("auth/2fa/verify/", auth_2fa_verify),
    path("auth/api-tokens/", auth_api_tokens),
    path("auth/api-tokens/<int:token_id>/", auth_api_token_revoke),
    path("auth/ldap/status/", auth_ldap_status),
    path("auth/ldap/config/", auth_ldap_config),
    path("auth/ldap/diagnostics/", auth_ldap_diagnostics),
    path("system/reset/", system_reset),
    path("system/backups/", system_backups),
    path("system/backups/<str:backup_id>/download/", system_backup_download),
    path("system/backups/<str:backup_id>/restore/", system_backup_restore),
    path("system/backups/<str:backup_id>/", system_backup_delete),
    path("system/settings/", system_settings),
    path("system/settings/smtp/test/", smtp_test_email),
    path("system/settings/webhook/test/", webhook_test_message),
    path("assets/import/template/", asset_import_template),
    path("assets/import/preview/", asset_import_preview, name="asset_import_preview"),
    path("assets/import/", asset_import),
    path("asset-models/import/template/", asset_model_import_template),
    path("asset-models/import/preview/", asset_model_import_preview),
    path("asset-models/import/", asset_model_import),
    path("departments/import/template/", department_import_template),
    path("departments/import/preview/", department_import_preview),
    path("departments/import/", department_import),
    path("people/import/template/", people_import_template),
    path("people/import/preview/", people_import_preview),
    path("people/import/", people_import),
    path("reports/asset-models/export/", asset_model_export),
    path("reports/assets/columns/", asset_export_columns),
    path("reports/assets/export/", asset_export),
    path("reports/repairs/export/", repair_record_export),
    path("reports/licenses/export/", license_export),
    path("reports/spare-parts/export/", spare_part_export),
    path("reports/spare-transactions/export/", spare_transaction_export),
    path("licenses/summary/", license_summary),
    path("reports/dashboard/", dashboard_overview),
    path("reports/alerts/", alerts_overview),
    path("facilities/summary/", facilities_summary),
    path("reports/racks/export/", rack_layout_export),
    path("inventory-inspectors/", inventory_inspectors),
    path("assets/<int:pk>/inventory-records/", asset_inventory_records),
] + router.urls
