"""Typed, database-backed system administration settings.

The singleton model is the source of truth for values editable by a system
administrator. Deployment-owned credentials and the encryption key remain
environment configuration and never cross the API boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Mapping

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone as django_timezone

from .audit import write_audit_log
from .configuration_secrets import ConfigurationSecretError, encrypt_secret
from .models import (
    ASSET_NO_RESET_POLICY_CHOICES,
    DEFAULT_ASSET_STATUS_CHOICES,
    DirectoryIdentity,
    SystemSetting,
    TWO_FACTOR_POLICY_CHOICES,
    UserSecurityProfile,
    WEBHOOK_ALERT_KIND_VALUES,
)
from .runtime_clock import system_timezone_name


SETTING_METADATA = {
    "email_digest_enabled": {"label": "启用每日邮件摘要", "type": "boolean", "section": "notifications", "help_text": "显式启用后，通过定时任务发送当前已启用的业务提醒。"},
    "email_digest_people": {"label": "摘要人员", "type": "people", "section": "notifications", "help_text": "从人员目录中选择最多 20 名启用且已配置邮箱的人员。"},
    "email_digest_recipients": {"label": "其他收件邮箱", "type": "emails", "section": "notifications", "help_text": "可填写公共邮箱等非人员地址；与摘要人员合计最多 20 个收件地址。"},
    "application_url": {"label": "应用访问地址", "type": "string", "section": "notifications", "help_text": "邮件中的链接使用此 HTTPS 地址。"},
    "default_page_size": {
        "label": "默认每页条数",
        "type": "integer",
        "section": "general",
        "help_text": "作为未指定分页大小的列表默认值；用户已选择的页面大小不受影响。",
    },
    "default_asset_status": {
        "label": "新资产默认状态",
        "type": "enum",
        "section": "general",
        "help_text": "仅影响以后新建或导入且未填写状态的资产，不修改历史资产。",
    },
    "default_locale": {
        "label": "默认界面语言",
        "type": "enum",
        "section": "general",
        "help_text": "新用户和未设置个人语言偏好的会话使用此语言；用户个人设置优先。",
    },
    "date_format": {
        "label": "日期格式",
        "type": "enum",
        "section": "general",
        "help_text": "影响日期和日期时间在界面中的展示格式。",
    },
    "currency": {
        "label": "默认币种",
        "type": "enum",
        "section": "general",
        "help_text": "影响金额输入和资产折旧金额的货币符号展示，不会换算已保存金额。",
    },
    "asset_no_auto_enabled": {
        "label": "启用资产自动编号",
        "type": "boolean",
        "section": "general",
        "help_text": "启用后，新建、克隆或批量入库资产时可留空由系统按规则自动分配唯一资产编号。",
    },
    "asset_no_prefix": {
        "label": "默认编号前缀",
        "type": "string",
        "section": "general",
        "help_text": "替换模板中的 {PREFIX} 占位符，例如 AST、SRV 或企业简称。",
    },
    "asset_no_pattern": {
        "label": "资产编号模板",
        "type": "string",
        "section": "general",
        "help_text": "支持占位符：{PREFIX}、{TYPE}、{DC}、{YYYY}、{YY}、{YYYYMM}、{YYYYMMDD}、{SEQ}（必选）。",
    },
    "asset_no_seq_digits": {
        "label": "流水号位数",
        "type": "integer",
        "section": "general",
        "help_text": "流水号左侧补零位数，例如 4 位显示为 0001。",
    },
    "asset_no_next_seq": {
        "label": "下一流水号",
        "type": "integer",
        "section": "general",
        "help_text": "下次自动生成资产编号时尝试使用的起始序号；若编号已存在会自动顺延。",
    },
    "asset_no_reset_policy": {
        "label": "流水号重置周期",
        "type": "enum",
        "section": "general",
        "help_text": "跨年或跨月时自动将流水号归 1（建议与 {YYYY} / {YYYYMM} 占位符配合使用）。",
    },
    "default_depreciation_years": {
        "label": "默认折旧年限（年）",
        "type": "integer",
        "section": "general",
        "help_text": "在资产表单开启折旧计算时的默认折旧年限，仅作用于新建或新启用折旧的资产。",
    },
    "default_residual_rate": {
        "label": "默认残值率（%）",
        "type": "integer",
        "section": "general",
        "help_text": "在资产表单开启折旧计算时的默认残值百分比（0–50%）。",
    },
    "default_rack_total_u": {
        "label": "新建机柜默认总 U 数",
        "type": "integer",
        "section": "general",
        "help_text": "新建机柜时默认填充的总 U 位高度，机房常见为 42U、45U 或 47U。",
    },
    "password_min_length": {
        "label": "本地账号密码最小长度",
        "type": "integer",
        "section": "security",
        "help_text": "只约束本地账号；LDAP / AD 账号仍由目录服务的密码策略约束。",
    },
    "password_expiry_days": {
        "label": "本地账号密码有效期（天）",
        "type": "integer",
        "section": "security",
        "help_text": "设置为 0 表示不强制过期；过期后本地账号需先修改密码。",
    },
    "login_max_attempts": {
        "label": "登录失败次数上限",
        "type": "integer",
        "section": "security",
        "help_text": "账号和来源 IP 在窗口内达到上限后会暂时锁定。",
    },
    "login_window_seconds": {
        "label": "失败计数窗口（秒）",
        "type": "integer",
        "section": "security",
        "help_text": "登录失败次数在此时间窗口内累计。",
    },
    "login_lock_seconds": {
        "label": "临时锁定时长（秒）",
        "type": "integer",
        "section": "security",
        "help_text": "达到失败次数上限后，账号和来源 IP 暂停登录的时间。",
    },
    "password_require_complexity": {
        "label": "强制密码复杂度",
        "type": "boolean",
        "section": "security",
        "help_text": "开启后，本地账号新密码必须同时包含大写字母、小写字母和数字。",
    },
    "two_factor_policy": {
        "label": "两步验证（2FA）策略",
        "type": "enum",
        "section": "security",
        "help_text": "控制是否要求管理员或全部本地账号绑定两步验证。",
    },
    "session_idle_timeout_minutes": {
        "label": "会话空闲超时（分钟）",
        "type": "integer",
        "section": "security",
        "help_text": "设置为 0 表示不启用额外空闲登出；设为 5–1440 分钟时，无操作超时将自动登出。",
    },
    "smtp_enabled": {
        "label": "启用 SMTP",
        "type": "boolean",
        "section": "smtp",
        "help_text": "启用后可以发送测试邮件；现有业务提醒仍通过站内通知中心展示。",
    },
    "smtp_host": {
        "label": "SMTP 服务端",
        "type": "string",
        "section": "smtp",
        "help_text": "填写主机名或 IP，不要包含协议前缀。",
    },
    "smtp_port": {
        "label": "SMTP 端口",
        "type": "integer",
        "section": "smtp",
        "help_text": "常见端口：STARTTLS 使用 587，SSL/TLS 使用 465。",
    },
    "smtp_security_mode": {
        "label": "SMTP 安全模式",
        "type": "enum",
        "section": "smtp",
        "help_text": "请根据邮件服务端要求选择连接安全模式。",
    },
    "smtp_username": {
        "label": "SMTP 用户名",
        "type": "string",
        "section": "smtp",
        "help_text": "需要认证时填写；密码只接受输入，不会回显。",
    },
    "smtp_from_email": {
        "label": "发件人邮箱",
        "type": "email",
        "section": "smtp",
        "help_text": "测试邮件和系统邮件使用的发件人地址。",
    },
    "smtp_from_name": {
        "label": "发件人名称",
        "type": "string",
        "section": "smtp",
        "help_text": "可选；用于邮件客户端显示的发件人名称。",
    },
    "smtp_timeout": {
        "label": "SMTP 超时（秒）",
        "type": "integer",
        "section": "smtp",
        "help_text": "连接邮件服务端的最大等待时间。",
    },
    "smtp_allow_insecure_tls": {
        "label": "允许自签名 TLS 证书",
        "type": "boolean",
        "section": "smtp",
        "help_text": "仅适用于企业内网自建邮件服务器的自签名证书，公网环境请保持关闭。",
    },
    "notify_maintenance": {
        "label": "维保到期提醒",
        "type": "boolean",
        "section": "notifications",
        "help_text": "在站内提醒中显示已过期或即将到期的维保合同。",
    },
    "maintenance_expiry_days": {
        "label": "维保到期提醒提前天数",
        "type": "integer",
        "section": "notifications",
        "help_text": "包含未来指定天数内到期的维保合同。",
    },
    "notify_license_expiry": {
        "label": "软件许可到期提醒",
        "type": "boolean",
        "section": "notifications",
        "help_text": "在站内提醒中显示已过期或即将到期的软件许可。",
    },
    "license_expiry_days": {
        "label": "许可到期提醒提前天数",
        "type": "integer",
        "section": "notifications",
        "help_text": "包含未来指定天数内到期的软件许可；超额使用提醒不受此项影响。",
    },
    "notify_open_faults": {
        "label": "未关闭故障提醒",
        "type": "boolean",
        "section": "notifications",
        "help_text": "在站内提醒中显示当前仍未关闭的故障。",
    },
    "notify_overdue_inventory": {
        "label": "逾期盘点提醒",
        "type": "boolean",
        "section": "notifications",
        "help_text": "在站内提醒中显示超过结束时间且仍在进行中的盘点任务。",
    },
    "notify_low_spare_stock": {
        "label": "备件低库存提醒",
        "type": "boolean",
        "section": "notifications",
        "help_text": "在站内提醒中显示低于安全库存的备件。",
    },
    "webhook_enabled": {
        "label": "启用群机器人 Webhook 推送",
        "type": "boolean",
        "section": "notifications",
        "help_text": "启用后，可将每日业务提醒摘要直接推送至企业微信、钉钉、飞书群或通用 Webhook。",
    },
    "webhook_provider": {
        "label": "群机器人平台",
        "type": "enum",
        "section": "notifications",
        "help_text": "选择目标群机器人协议，自动适配 Markdown / 卡片消息与签名方式。",
    },
    "webhook_timeout": {
        "label": "Webhook 超时（秒）",
        "type": "integer",
        "section": "notifications",
        "help_text": "调用群机器人 Webhook 接口的最大等待时间。",
    },
    "webhook_realtime_fault": {
        "label": "故障报修即时推送",
        "type": "boolean",
        "section": "notifications",
        "help_text": "开启后，新登记资产故障将立即推送至群机器人，无需等待每日汇总。",
    },
    "webhook_alert_kinds": {
        "label": "每日汇总推送告警类型",
        "type": "emails",
        "section": "notifications",
        "help_text": "仅将已勾选的业务提醒类型推送至群机器人。",
    },
}

PUBLIC_SETTING_KEYS = tuple(SETTING_METADATA)
RESET_SETTING_KEYS = (
    *PUBLIC_SETTING_KEYS,
    "asset_no_last_reset_period",
    "smtp_password_encrypted",
    "webhook_url_encrypted",
    "webhook_secret_encrypted",
)

GENERAL_SETTING_KEYS = (
    "default_page_size",
    "default_asset_status",
    "default_locale",
    "date_format",
    "currency",
    "asset_no_auto_enabled",
    "asset_no_prefix",
    "asset_no_pattern",
    "asset_no_seq_digits",
    "asset_no_next_seq",
    "asset_no_reset_policy",
    "default_depreciation_years",
    "default_residual_rate",
    "default_rack_total_u",
)
SECURITY_SETTING_KEYS = (
    "password_min_length",
    "password_expiry_days",
    "login_max_attempts",
    "login_window_seconds",
    "login_lock_seconds",
    "password_require_complexity",
    "two_factor_policy",
    "session_idle_timeout_minutes",
)
SMTP_SETTING_KEYS = (
    "smtp_enabled",
    "smtp_host",
    "smtp_port",
    "smtp_security_mode",
    "smtp_username",
    "smtp_from_email",
    "smtp_from_name",
    "smtp_timeout",
    "smtp_allow_insecure_tls",
)
SMTP_PATCH_TO_MODEL = {
    "enabled": "smtp_enabled",
    "host": "smtp_host",
    "port": "smtp_port",
    "security_mode": "smtp_security_mode",
    "username": "smtp_username",
    "from_email": "smtp_from_email",
    "from_name": "smtp_from_name",
    "timeout": "smtp_timeout",
    "allow_insecure_tls": "smtp_allow_insecure_tls",
}
IN_APP_NOTIFICATION_KEYS = (
    "notify_maintenance",
    "maintenance_expiry_days",
    "notify_license_expiry",
    "license_expiry_days",
    "notify_open_faults",
    "notify_overdue_inventory",
    "notify_low_spare_stock",
)
EMAIL_DIGEST_KEYS = (
    "email_digest_enabled",
    "email_digest_people",
    "email_digest_recipients",
    "application_url",
)
WEBHOOK_SETTING_KEYS = (
    "webhook_enabled",
    "webhook_provider",
    "webhook_timeout",
    "webhook_realtime_fault",
    "webhook_alert_kinds",
)
WEBHOOK_PATCH_TO_MODEL = {
    "enabled": "webhook_enabled",
    "provider": "webhook_provider",
    "timeout": "webhook_timeout",
    "realtime_fault": "webhook_realtime_fault",
    "alert_kinds": "webhook_alert_kinds",
}
SETTING_GROUP_KEYS = {
    "general": GENERAL_SETTING_KEYS,
    "security": SECURITY_SETTING_KEYS,
    "smtp": SMTP_SETTING_KEYS,
    "notifications.in_app": IN_APP_NOTIFICATION_KEYS,
    "notifications.email_digest": EMAIL_DIGEST_KEYS,
    "notifications.webhook": WEBHOOK_SETTING_KEYS,
}


@dataclass(frozen=True)
class RuntimePreferences:
    default_page_size: int
    default_asset_status: str
    default_locale: str
    date_format: str
    currency: str
    asset_no_auto_enabled: bool = False
    asset_no_prefix: str = "AST"
    asset_no_pattern: str = "{PREFIX}-{YYYY}-{SEQ}"
    asset_no_seq_digits: int = 4
    asset_no_next_seq: int = 1
    asset_no_reset_policy: str = "never"
    default_depreciation_years: int = 5
    default_residual_rate: int = 5
    default_rack_total_u: int = 45


@dataclass(frozen=True)
class SystemSettingsData:
    """Immutable read model exposed outside the settings persistence module."""

    revision: int
    default_page_size: int
    default_asset_status: str
    default_locale: str
    date_format: str
    currency: str
    asset_no_auto_enabled: bool
    asset_no_prefix: str
    asset_no_pattern: str
    asset_no_seq_digits: int
    asset_no_next_seq: int
    asset_no_reset_policy: str
    asset_no_last_reset_period: str
    default_depreciation_years: int
    default_residual_rate: int
    default_rack_total_u: int
    password_min_length: int
    password_expiry_days: int
    login_max_attempts: int
    login_window_seconds: int
    login_lock_seconds: int
    password_require_complexity: bool
    two_factor_policy: str
    session_idle_timeout_minutes: int
    smtp_enabled: bool
    smtp_host: str
    smtp_port: int
    smtp_security_mode: str
    smtp_username: str
    smtp_password_encrypted: str
    smtp_from_email: str
    smtp_from_name: str
    smtp_timeout: int
    smtp_allow_insecure_tls: bool
    notify_maintenance: bool
    maintenance_expiry_days: int
    notify_license_expiry: bool
    license_expiry_days: int
    notify_open_faults: bool
    notify_overdue_inventory: bool
    notify_low_spare_stock: bool
    branding_display_name: str
    branding_logo: bytes
    branding_compact_logo: bytes
    branding_favicon: bytes
    email_digest_enabled: bool
    email_digest_people: tuple[int, ...]
    email_digest_recipients: tuple[str, ...]
    application_url: str
    webhook_enabled: bool
    webhook_provider: str
    webhook_url_encrypted: str
    webhook_secret_encrypted: str
    webhook_timeout: int
    webhook_realtime_fault: bool
    webhook_alert_kinds: tuple[str, ...]


@dataclass(frozen=True)
class LocalAuthPolicy:
    password_min_length: int
    password_expiry_days: int
    login_max_attempts: int
    login_window_seconds: int
    login_lock_seconds: int
    password_require_complexity: bool = False
    two_factor_policy: str = "optional"
    session_idle_timeout_minutes: int = 0


@dataclass(frozen=True)
class NotificationPolicy:
    notify_maintenance: bool
    maintenance_expiry_days: int
    notify_license_expiry: bool
    license_expiry_days: int
    notify_open_faults: bool
    notify_overdue_inventory: bool
    notify_low_spare_stock: bool
    email_digest_enabled: bool
    email_digest_people: tuple[int, ...]
    email_digest_recipients: tuple[str, ...]
    application_url: str
    default_locale: str
    branding_display_name: str
    webhook_enabled: bool = False
    webhook_provider: str = "wecom"
    webhook_url_encrypted: str = ""
    webhook_secret_encrypted: str = ""
    webhook_timeout: int = 10
    webhook_realtime_fault: bool = False
    webhook_alert_kinds: tuple[str, ...] = WEBHOOK_ALERT_KIND_VALUES


class SystemSettingsValidationError(Exception):
    """Safe nested field errors raised by the settings write interface."""

    def __init__(self, detail: Mapping[str, Any]):
        super().__init__("system settings validation failed")
        self.detail = detail


def _deployment_defaults() -> dict[str, object]:
    language_code = str(getattr(settings, "LANGUAGE_CODE", "zh-hans") or "zh-hans").lower()
    return {
        "default_locale": "en-US" if language_code.startswith("en") else "zh-CN",
        "login_max_attempts": max(1, int(getattr(settings, "AUTH_LOGIN_MAX_ATTEMPTS", 5))),
        "login_window_seconds": max(1, int(getattr(settings, "AUTH_LOGIN_WINDOW_SECONDS", 900))),
        "login_lock_seconds": max(1, int(getattr(settings, "AUTH_LOGIN_LOCK_SECONDS", 900))),
    }


def ensure_system_settings() -> SystemSetting:
    """Create the singleton explicitly when application bootstrap needs it."""

    return SystemSetting.objects.get_or_create(
        pk=SystemSetting.SINGLETON_ID,
        defaults=_deployment_defaults(),
    )[0]


_READ_MODEL_FIELDS = (
    "revision",
    *GENERAL_SETTING_KEYS,
    "asset_no_last_reset_period",
    *SECURITY_SETTING_KEYS,
    *SMTP_SETTING_KEYS,
    "smtp_password_encrypted",
    "branding_display_name",
    "branding_logo",
    "branding_compact_logo",
    "branding_favicon",
    *IN_APP_NOTIFICATION_KEYS,
    *EMAIL_DIGEST_KEYS,
    *WEBHOOK_SETTING_KEYS,
    "webhook_url_encrypted",
    "webhook_secret_encrypted",
)


def _read_model_from_row(setting: SystemSetting) -> SystemSettingsData:
    values = {key: getattr(setting, key) for key in _READ_MODEL_FIELDS}
    values["email_digest_people"] = tuple(values["email_digest_people"] or [])
    values["email_digest_recipients"] = tuple(values["email_digest_recipients"] or [])
    raw_kinds = values.get("webhook_alert_kinds")
    if isinstance(raw_kinds, (list, tuple)):
        cleaned = [item for item in raw_kinds if item in WEBHOOK_ALERT_KIND_VALUES]
        values["webhook_alert_kinds"] = tuple(dict.fromkeys(cleaned))
    else:
        values["webhook_alert_kinds"] = WEBHOOK_ALERT_KIND_VALUES
    values["branding_logo"] = bytes(values["branding_logo"] or b"")
    values["branding_compact_logo"] = bytes(values["branding_compact_logo"] or b"")
    values["branding_favicon"] = bytes(values["branding_favicon"] or b"")
    return SystemSettingsData(**values)


def read_system_settings() -> SystemSettingsData:
    """Read the singleton without creating database state as a side effect.

    A transient default instance keeps pre-bootstrap read paths usable while
    leaving creation to ``ensure_system_settings``.
    """

    try:
        setting = SystemSetting.objects.get(pk=SystemSetting.SINGLETON_ID)
    except SystemSetting.DoesNotExist:
        setting = SystemSetting(pk=SystemSetting.SINGLETON_ID)
        for key, value in _deployment_defaults().items():
            setattr(setting, key, value)
    return _read_model_from_row(setting)


def _values(setting, keys: tuple[str, ...]) -> dict[str, Any]:
    return {key: getattr(setting, key) for key in keys}


def get_runtime_preferences(setting: SystemSettingsData | SystemSetting | None = None) -> RuntimePreferences:
    setting = setting or read_system_settings()
    values = _values(setting, GENERAL_SETTING_KEYS)
    # ``retired`` was historically a selectable default.  Keep the stored
    # value visible to administrators so it is not silently rewritten, but do
    # not let it create a new asset through a legacy runtime setting.
    allowed_default_statuses = {value for value, _label in DEFAULT_ASSET_STATUS_CHOICES}
    if values["default_asset_status"] not in allowed_default_statuses:
        values["default_asset_status"] = "in_stock"
    return RuntimePreferences(**values)


def get_local_auth_policy(setting: SystemSettingsData | SystemSetting | None = None) -> LocalAuthPolicy:
    setting = setting or read_system_settings()
    values = _values(setting, SECURITY_SETTING_KEYS)
    policy_value = str(values.get("two_factor_policy") or "optional")
    allowed_2fa = {item[0] for item in TWO_FACTOR_POLICY_CHOICES}
    if policy_value not in allowed_2fa:
        policy_value = "optional"
    return LocalAuthPolicy(
        password_min_length=int(values["password_min_length"]),
        password_expiry_days=int(values["password_expiry_days"]),
        login_max_attempts=int(values["login_max_attempts"]),
        login_window_seconds=int(values["login_window_seconds"]),
        login_lock_seconds=int(values["login_lock_seconds"]),
        password_require_complexity=bool(values["password_require_complexity"]),
        two_factor_policy=policy_value,
        session_idle_timeout_minutes=max(0, int(values["session_idle_timeout_minutes"] or 0)),
    )


def get_notification_policy(setting: SystemSettingsData | SystemSetting | None = None) -> NotificationPolicy:
    setting = setting or read_system_settings()
    values = _values(setting, IN_APP_NOTIFICATION_KEYS + EMAIL_DIGEST_KEYS + WEBHOOK_SETTING_KEYS)
    raw_kinds = values.get("webhook_alert_kinds")
    if isinstance(raw_kinds, (list, tuple)):
        alert_kinds = tuple(dict.fromkeys(item for item in raw_kinds if item in WEBHOOK_ALERT_KIND_VALUES))
    else:
        alert_kinds = WEBHOOK_ALERT_KIND_VALUES
    return NotificationPolicy(
        **{key: values[key] for key in IN_APP_NOTIFICATION_KEYS},
        email_digest_enabled=bool(values["email_digest_enabled"]),
        email_digest_people=tuple(int(value) for value in (values["email_digest_people"] or [])),
        email_digest_recipients=tuple(str(value) for value in (values["email_digest_recipients"] or [])),
        application_url=str(values["application_url"] or ""),
        default_locale=str(getattr(setting, "default_locale", "zh-CN") or "zh-CN"),
        branding_display_name=str(getattr(setting, "branding_display_name", "infrix") or "infrix"),
        webhook_enabled=bool(values["webhook_enabled"]),
        webhook_provider=str(values["webhook_provider"] or "wecom"),
        webhook_url_encrypted=str(getattr(setting, "webhook_url_encrypted", "") or ""),
        webhook_secret_encrypted=str(getattr(setting, "webhook_secret_encrypted", "") or ""),
        webhook_timeout=int(values["webhook_timeout"] or 10),
        webhook_realtime_fault=bool(values["webhook_realtime_fault"]),
        webhook_alert_kinds=alert_kinds,
    )


def system_settings_snapshot(setting: SystemSettingsData | SystemSetting | None = None) -> dict[str, Any]:
    """Return a flat audit-safe snapshot for changed-field comparisons."""

    setting = setting or read_system_settings()
    return {
        key: getattr(setting, key)
        for key in PUBLIC_SETTING_KEYS
    } | {
        "smtp_password_configured": bool(setting.smtp_password_encrypted),
        "webhook_url_configured": bool(setting.webhook_url_encrypted),
        "webhook_secret_configured": bool(setting.webhook_secret_encrypted),
    }


def get_system_settings_snapshot(setting: SystemSettingsData | SystemSetting | None = None) -> dict[str, Any]:
    """Return the grouped, secret-safe HTTP snapshot."""

    setting = setting or read_system_settings()
    return {
        "schema_version": 2,
        "revision": setting.revision,
        "general": _values(setting, GENERAL_SETTING_KEYS),
        "security": _values(setting, SECURITY_SETTING_KEYS),
        "smtp": {
            "enabled": setting.smtp_enabled,
            "host": setting.smtp_host,
            "port": setting.smtp_port,
            "security_mode": setting.smtp_security_mode,
            "username": setting.smtp_username,
            "from_email": setting.smtp_from_email,
            "from_name": setting.smtp_from_name,
            "timeout": setting.smtp_timeout,
            "allow_insecure_tls": setting.smtp_allow_insecure_tls,
            "password_configured": bool(setting.smtp_password_encrypted),
        },
        "notifications": {
            "in_app": _values(setting, IN_APP_NOTIFICATION_KEYS),
            "email_digest": _values(setting, EMAIL_DIGEST_KEYS),
            "webhook": {
                "enabled": setting.webhook_enabled,
                "provider": setting.webhook_provider,
                "timeout": setting.webhook_timeout,
                "realtime_fault": setting.webhook_realtime_fault,
                "alert_kinds": list(setting.webhook_alert_kinds),
                "url_configured": bool(setting.webhook_url_encrypted),
                "secret_configured": bool(setting.webhook_secret_encrypted),
            },
        },
        "runtime": {"timezone": system_timezone_name()},
        "definitions": system_setting_definitions(),
    }


def _flatten_system_settings_patch(patch: Mapping[str, Any]) -> tuple[dict[str, Any], str, dict[str, Any]]:
    values: dict[str, Any] = {}
    for group, fields in (("general", patch.get("general")), ("security", patch.get("security"))):
        if fields:
            values.update(fields)
    smtp = patch.get("smtp") or {}
    for key, value in smtp.items():
        if key == "password":
            continue
        values[SMTP_PATCH_TO_MODEL[key]] = value
    notifications = patch.get("notifications") or {}
    values.update(notifications.get("in_app") or {})
    values.update(notifications.get("email_digest") or {})
    webhook = notifications.get("webhook") or {}
    for key, value in webhook.items():
        if key in {"url", "secret", "clear_url", "clear_secret"}:
            continue
        values[WEBHOOK_PATCH_TO_MODEL[key]] = value
    webhook_secrets = {
        "url": str(webhook.get("url") or "").strip(),
        "secret": str(webhook.get("secret") or ""),
        "clear_url": bool(webhook.get("clear_url")),
        "clear_secret": bool(webhook.get("clear_secret")),
    }
    return values, str(smtp.get("password") or ""), webhook_secrets


def _validate_candidate_values(
    values: Mapping[str, Any],
    *,
    smtp_password: str,
    webhook_secrets: Mapping[str, Any],
    current: SystemSetting,
    submitted: Mapping[str, Any] | None = None,
    clear_smtp_password: bool = False,
) -> None:
    if submitted and "two_factor_policy" in submitted and values["two_factor_policy"] != "optional":
        try:
            encrypt_secret("two-factor enrollment")
        except ConfigurationSecretError as exc:
            raise SystemSettingsValidationError({
                "security": {"two_factor_policy": ["启用强制双重验证前请配置有效的系统加密密钥"]},
            }) from exc
    if submitted and "default_asset_status" in submitted:
        allowed_default_statuses = {value for value, _label in DEFAULT_ASSET_STATUS_CHOICES}
        if submitted["default_asset_status"] not in allowed_default_statuses:
            raise SystemSettingsValidationError({
                "general": {
                    "default_asset_status": ["新资产默认状态不能设置为已报废"],
                },
            })
    numbering_keys = {"asset_no_auto_enabled", "asset_no_pattern", "asset_no_prefix"}
    if submitted and numbering_keys.intersection(submitted) and (
        values.get("asset_no_auto_enabled") or {"asset_no_pattern", "asset_no_prefix"}.intersection(submitted)
    ):
        from .asset_numbering import validate_asset_no_pattern
        pattern_error = validate_asset_no_pattern(
            str(values.get("asset_no_pattern") or ""), prefix=str(values.get("asset_no_prefix") or "AST"),
        )
        if pattern_error:
            raise SystemSettingsValidationError({
                "general": {"asset_no_pattern": [pattern_error]},
            })
    people = values.get("email_digest_people") or []
    recipients = values.get("email_digest_recipients") or []
    if len(people) + len(recipients) > 20:
        raise SystemSettingsValidationError({"notifications": {"email_digest": {"email_digest_people": ["摘要人员和其他收件邮箱合计不能超过 20 个"]}}})
    if values.get("email_digest_enabled"):
        errors = {}
        if not people and not recipients:
            errors["email_digest_recipients"] = "启用邮件摘要前必须配置收件人"
        application_url = str(values.get("application_url") or "")
        if not application_url:
            errors["application_url"] = "启用邮件摘要前必须配置应用访问地址"
        else:
            from urllib.parse import urlsplit

            parsed = urlsplit(application_url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
            ):
                errors["application_url"] = "请输入不含账号、查询参数或片段的 HTTPS 应用地址"
        if errors:
            raise SystemSettingsValidationError({"notifications": {"email_digest": {key: [value] for key, value in errors.items()}}})
    webhook_url = str(webhook_secrets.get("url") or "").strip()
    clear_webhook_url = bool(webhook_secrets.get("clear_url"))
    if webhook_url:
        from .webhook import validate_webhook_url
        url_error = validate_webhook_url(webhook_url)
        if url_error:
            raise SystemSettingsValidationError({"notifications": {"webhook": {"url": [url_error]}}})
    webhook_url_configured = bool(webhook_url) or (bool(current.webhook_url_encrypted) and not clear_webhook_url)
    if values.get("webhook_enabled") and not webhook_url_configured:
        raise SystemSettingsValidationError({
            "notifications": {"webhook": {"url": ["启用群机器人 Webhook 推送前必须配置 Webhook 地址"]}},
        })
    if current.smtp_password_encrypted and not smtp_password and not clear_smtp_password and any(
        values[field] != getattr(current, field)
        for field in ("smtp_host", "smtp_port", "smtp_username", "smtp_security_mode", "smtp_allow_insecure_tls")
    ):
        raise SystemSettingsValidationError({
            "smtp": {"password": ["修改 SMTP 服务端、用户名或传输安全设置时，请重新输入密码"]},
        })
    password_configured = bool(smtp_password) or (bool(current.smtp_password_encrypted) and not clear_smtp_password)
    if values.get("smtp_enabled"):
        errors = {}
        if not str(values.get("smtp_host") or "").strip():
            errors["host"] = "启用 SMTP 前必须填写服务端"
        if not str(values.get("smtp_from_email") or "").strip():
            errors["from_email"] = "启用 SMTP 前必须填写发件人邮箱"
        username_configured = bool(str(values.get("smtp_username") or "").strip())
        if username_configured and not password_configured:
            errors["password"] = "已填写 SMTP 用户名，请配置密码"
        if password_configured and not username_configured:
            errors["username"] = "配置 SMTP 密码前必须填写用户名"
        if errors:
            raise SystemSettingsValidationError({"smtp": {key: [value] for key, value in errors.items()}})


def apply_system_settings_patch(
    patch: Mapping[str, Any],
    *,
    actor=None,
    request=None,
) -> dict[str, Any]:
    """Apply one or more settings groups atomically and return a full snapshot."""

    with transaction.atomic():
        try:
            setting = SystemSetting.objects.select_for_update().get(pk=SystemSetting.SINGLETON_ID)
        except SystemSetting.DoesNotExist as exc:
            raise SystemSettingsValidationError({"detail": ["系统参数尚未初始化"]}) from exc
        if request is not None:
            from .resource_revision import check_resource_revision
            check_resource_revision(setting, request)
        before = system_settings_snapshot(setting)
        values, smtp_password, webhook_secrets = _flatten_system_settings_patch(patch)
        clear_smtp_password = values.get("smtp_username") == "" and not smtp_password
        candidate = {key: getattr(setting, key) for key in PUBLIC_SETTING_KEYS}
        candidate.update(values)
        _validate_candidate_values(
            candidate,
            smtp_password=smtp_password,
            webhook_secrets=webhook_secrets,
            current=setting,
            submitted=values,
            clear_smtp_password=clear_smtp_password,
        )
        changed_fields = [
            key for key in values
            if getattr(setting, key) != values[key]
        ]
        storage_fields = list(changed_fields)
        if values:
            for key, value in values.items():
                setattr(setting, key, value)
        if smtp_password or clear_smtp_password:
            encrypted = encrypt_secret(smtp_password, field_name="SMTP 密码") if smtp_password else ""
            if encrypted != setting.smtp_password_encrypted:
                setting.smtp_password_encrypted = encrypted
                changed_fields.append("smtp_password")
                storage_fields.append("smtp_password_encrypted")
        webhook_url = webhook_secrets.get("url") or ""
        if webhook_url or webhook_secrets.get("clear_url"):
            encrypted_url = encrypt_secret(webhook_url, field_name="Webhook 地址") if webhook_url else ""
            if encrypted_url != setting.webhook_url_encrypted:
                setting.webhook_url_encrypted = encrypted_url
                changed_fields.append("webhook_url")
                storage_fields.append("webhook_url_encrypted")
        webhook_secret = webhook_secrets.get("secret") or ""
        if webhook_secret or webhook_secrets.get("clear_secret"):
            encrypted_secret = encrypt_secret(webhook_secret, field_name="Webhook 签名密钥") if webhook_secret else ""
            if encrypted_secret != setting.webhook_secret_encrypted:
                setting.webhook_secret_encrypted = encrypted_secret
                changed_fields.append("webhook_secret")
                storage_fields.append("webhook_secret_encrypted")
        if changed_fields:
            setting.save(update_fields=[*sorted(set(storage_fields)), "updated_at"])
            after = system_settings_snapshot(setting)
            write_audit_log(
                request,
                actor=actor,
                action="update",
                resource_type="system_settings",
                resource_id="system",
                before=before,
                after=after,
                extra={"changed_fields": sorted(set(changed_fields))},
            )
    return get_system_settings_snapshot(setting)


def _branding_audit_snapshot(setting: SystemSetting) -> dict[str, Any]:
    """Return a safe branding snapshot without retaining image bytes in audit."""

    import hashlib

    images = {}
    for kind in ("logo", "compact_logo", "favicon"):
        value = bytes(getattr(setting, f"branding_{kind}") or b"")
        images[kind] = {
            "configured": bool(value),
            "sha256": hashlib.sha256(value).hexdigest() if value else None,
        }
    return {
        "display_name": setting.branding_display_name,
        "images": images,
    }


def apply_branding_patch(
    values: Mapping[str, Any],
    *,
    reset: bool = False,
    audit: bool = True,
    actor=None,
    request=None,
    conditional=True,
) -> SystemSettingsData:
    """Persist branding through the settings module without exposing its ORM row."""

    allowed = {"display_name", "logo", "compact_logo", "favicon"}
    unknown = set(values) - allowed
    if unknown:
        raise SystemSettingsValidationError({key: ["不支持的品牌设置字段"] for key in sorted(unknown)})

    with transaction.atomic():
        setting = SystemSetting.objects.select_for_update().get(pk=SystemSetting.SINGLETON_ID)
        if request is not None and conditional:
            from .resource_revision import check_resource_revision
            check_resource_revision(setting, request)
        before = _branding_audit_snapshot(setting)
        fields: list[str] = []
        if reset:
            setting.branding_display_name = "infrix"
            fields.append("branding_display_name")
            for kind in ("logo", "compact_logo", "favicon"):
                setattr(setting, f"branding_{kind}", b"")
                fields.append(f"branding_{kind}")
        else:
            for key in ("display_name", "logo", "compact_logo", "favicon"):
                if key in values:
                    setattr(setting, f"branding_{key}", values[key])
                    fields.append(f"branding_{key}")
        if fields:
            setting.save(update_fields=[*fields, "updated_at"])
            if audit:
                write_audit_log(
                    request,
                    actor=actor,
                    action="branding_reset" if reset else "branding_updated",
                    resource_type="system_settings",
                    resource_id="branding",
                    before=before,
                    after=_branding_audit_snapshot(setting),
                )
        return _read_model_from_row(setting)


def reset_system_settings():
    """Restore grouped system-setting defaults and remove the stored SMTP secret."""

    setting = ensure_system_settings()
    defaults = {
        field.name: field.default() if callable(field.default) else field.default
        for field in setting._meta.fields
        if field.name in RESET_SETTING_KEYS
    }
    changed_fields = [
        field_name
        for field_name, default in defaults.items()
        if getattr(setting, field_name) != default
    ]
    if changed_fields:
        for field_name, default in defaults.items():
            setattr(setting, field_name, default)
        setting.save(update_fields=[*changed_fields, "updated_at"])
    return read_system_settings()


def system_setting_definitions():
    """Build form metadata from model fields, not a second value registry."""

    definitions = []
    for key, metadata in SETTING_METADATA.items():
        field = SystemSetting._meta.get_field(key)
        choices = metadata.get("options")
        if choices is None:
            choices = [
                {"value": value, "label": label}
                for value, label in (field.choices or [])
            ]
        default = field.default() if callable(field.default) else field.default
        definitions.append(
            {
                "key": key,
                "label": metadata["label"],
                "type": metadata["type"],
                "section": metadata["section"],
                "default": default,
                "options": choices,
                "help_text": metadata["help_text"],
            }
        )
    return definitions


def validate_local_password(password: str, *, user=None) -> None:
    """Apply the configured local-account policy plus Django validators."""

    policy = get_local_auth_policy()
    if len(password) < policy.password_min_length:
        raise DjangoValidationError(
            f"密码至少需要 {policy.password_min_length} 位"
        )
    if policy.password_require_complexity:
        has_upper = any(ch.isupper() for ch in password)
        has_lower = any(ch.islower() for ch in password)
        has_digit = any(ch.isdigit() for ch in password)
        if not (has_upper and has_lower and has_digit):
            raise DjangoValidationError("密码必须同时包含大写字母、小写字母和数字")
    validate_password(password, user=user)


def local_password_expired(user, *, profile=None, setting=None, now=None) -> bool:
    """Return whether a local account must rotate an expired password.

    Directory identities are intentionally excluded: their directory service
    remains authoritative for password lifetime and complexity.
    """

    if not user or not getattr(user, "pk", None):
        return False
    if DirectoryIdentity.objects.filter(user_id=user.pk).exists():
        return False
    policy = get_local_auth_policy(setting)
    expiry_days = policy.password_expiry_days
    if expiry_days <= 0:
        return False
    profile = profile or UserSecurityProfile.objects.filter(user_id=user.pk).first()
    if profile is None:
        return False
    if profile.password_changed_at is None:
        return True
    current_time = now or django_timezone.now()
    return profile.password_changed_at + timedelta(days=expiry_days) <= current_time
