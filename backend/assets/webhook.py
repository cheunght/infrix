"""Enterprise chat robot and generic webhook delivery (WeCom / DingTalk / Feishu / Generic)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import socket
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, getproxies

from .configuration_secrets import ConfigurationSecretError, decrypt_secret
from .runtime_clock import system_localtime, system_now
from .system_settings import read_system_settings

logger = logging.getLogger(__name__)

WEBHOOK_LABELS = {
    "zh-CN": {
        "maintenance": "维保到期",
        "license": "软件许可",
        "fault": "未关闭故障",
        "inventory": "逾期盘点",
        "spare": "备件低库存",
    },
    "en-US": {
        "maintenance": "Maintenance expiry",
        "license": "Software licenses",
        "fault": "Unresolved faults",
        "inventory": "Overdue inventory",
        "spare": "Low spare stock",
    },
}
WEBHOOK_PATHS = {
    "maintenance": "/repairs?tab=warranty",
    "license": "/licenses",
    "fault": "/repairs",
    "inventory": "/inventory",
    "spare": "/spares",
}


class WebhookConfigurationError(Exception):
    """Safe, structured error for webhook configuration and delivery failures."""

    def __init__(self, code: str, detail: str, *, retry_safe: bool = True):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.retry_safe = retry_safe


def _is_blocked_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ip]
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        candidates.append(ip.ipv4_mapped)
    return any(
        addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast
        for addr in candidates
    )


def _is_noncanonical_ipv4_host(host: str) -> bool:
    """Reject numeric/octal/hex/shortened IPv4 notations accepted by getaddrinfo."""
    parts = host.rstrip(".").split(".")
    if not parts or len(parts) > 4:
        return False
    for part in parts:
        if not part:
            return False
        if part.startswith(("0x", "0X")):
            try:
                int(part, 16)
            except ValueError:
                return False
        elif part.isascii() and part.isdigit():
            continue
        else:
            return False
    return True


def validate_webhook_url(value: str) -> str | None:
    """Validate a webhook URL and return a safe error message if invalid."""
    raw = str(value or "").strip()
    if not raw:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in raw):
        return "Webhook 地址不能包含空格或换行符"
    if len(raw) > 1000:
        return "Webhook 地址不能超过 1000 个字符"
    try:
        parsed = urlsplit(raw)
        port = parsed.port
    except ValueError:
        return "请输入有效的 HTTPS Webhook 地址"
    if parsed.scheme != "https" or not parsed.hostname or port == 0:
        return "请输入有效的 HTTPS Webhook 地址"
    if parsed.username or parsed.password:
        return "Webhook 地址不能包含账号或密码"
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        return "Webhook 地址不能指向本机地址"
    try:
        ip = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        ip = None
    if ip is not None:
        if _is_blocked_ip(ip):
            return "Webhook 地址不能指向环回、链路本地或保留地址"
        return None
    if _is_noncanonical_ipv4_host(host):
        return "Webhook 地址不能使用非标准 IP 写法"
    return None


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise WebhookConfigurationError(
            "webhook_redirect_blocked",
            "Webhook 地址不允许 HTTP 重定向",
            retry_safe=False,
        )


def _validate_resolved_target(url: str) -> None:
    error = validate_webhook_url(url)
    if error:
        raise WebhookConfigurationError("webhook_invalid_url", error, retry_safe=False)
    parsed = urlsplit(url)
    host = (parsed.hostname or "").strip()
    port = parsed.port or 443
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        if getproxies().get("https"):
            return
        raise WebhookConfigurationError(
            "webhook_network_error",
            "无法连接 Webhook 服务端，请检查网络连通性、DNS 或代理配置",
            retry_safe=True,
        ) from exc
    for info in infos:
        raw_ip = str(info[4][0]).split("%", 1)[0]
        try:
            resolved_ip = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        if _is_blocked_ip(resolved_ip):
            raise WebhookConfigurationError(
                "webhook_blocked_target",
                "Webhook 地址解析到环回、链路本地或保留地址",
                retry_safe=False,
            )


def _open_webhook_request(request: Request, *, timeout: int):
    opener = build_opener(_NoRedirectHandler())
    return opener.open(request, timeout=timeout)


def _safe_title(value: str) -> str:
    return "".join(" " if ord(ch) < 32 or ord(ch) == 127 else ch for ch in str(value or "")).strip()


def _format_alert_item(item: dict) -> str:
    parts = [
        str(item[key])
        for key in ("asset_no", "asset_name", "code", "name", "reference", "due_date", "due_at")
        if item.get(key)
    ]
    return " · ".join(parts)


def _build_digest_sections(setting, payload: dict) -> tuple[str, list[dict]]:
    locale = getattr(setting, "default_locale", "zh-CN") or "zh-CN"
    labels = WEBHOOK_LABELS.get(locale, WEBHOOK_LABELS["zh-CN"])
    is_zh = locale == "zh-CN"
    display_name = _safe_title(getattr(setting, "branding_display_name", "") or "infrix") or "infrix"
    title_suffix = "每日业务提醒" if is_zh else "Daily operational digest"
    title = f"{display_name} · {title_suffix} ({system_now().date()})"
    app_url = str(getattr(setting, "application_url", "") or "").rstrip("/")
    sections = []
    for kind, label in labels.items():
        items = [item for item in payload.get("alerts", []) if item.get("kind") == kind]
        if not items:
            continue
        target_path = WEBHOOK_PATHS[kind]
        if kind == "maintenance" and all(
            str(item.get("id", "")).startswith("service-contract:") and not item.get("asset_id")
            for item in items
        ):
            target_path = "/repairs?tab=contracts"
        sections.append({
            "kind": kind,
            "label": label,
            "count": len(items),
            "lines": [_format_alert_item(item) for item in items[:8]],
            "more": max(0, len(items) - 8),
            "url": f"{app_url}{target_path}" if app_url else "",
        })
    return title, sections


def _build_markdown_text(title: str, sections: list[dict], *, total: int, shown: int, is_zh: bool, app_url: str) -> str:
    lines = [f"### {title}", ""]
    if sections:
        summary_parts = [f"**{section['label']}** {section['count']}" for section in sections]
        lines.append(("汇总：" if is_zh else "Summary: ") + " | ".join(summary_parts))
        lines.append("")
        for section in sections:
            lines.append(f"**{section['label']} ({section['count']})**")
            for entry in section["lines"]:
                lines.append(f"- {entry}")
            if section["more"] > 0:
                lines.append(
                    f"- …另有 {section['more']} 项" if is_zh else f"- …and {section['more']} more"
                )
            if section["url"]:
                lines.append(f"[{'前往查看' if is_zh else 'Open in system'}]({section['url']})")
            lines.append("")
    total_label = "提醒总数：" if is_zh else "Total alerts: "
    lines.append(f"> {total_label}{total}")
    if total > shown:
        lines.append(
            "> 仅展示前 100 项汇总，请登录系统查看完整列表。"
            if is_zh
            else "> First 100 alerts summarized; open the system for the full list."
        )
    elif app_url and not sections:
        lines.append(f"[{'打开系统' if is_zh else 'Open system'}]({app_url})")
    # Keep well under WeCom (4096 bytes) / DingTalk limits.
    content = "\n".join(lines).strip()
    encoded = content.encode("utf-8")
    if len(encoded) > 3600:
        truncated = encoded[:3500].decode("utf-8", errors="ignore").rstrip()
        suffix = "\n\n> 内容过长已截断，请登录系统查看全部。" if is_zh else "\n\n> Truncated; open the system for all alerts."
        content = truncated + suffix
    return content


def _build_provider_request(
    *,
    provider: str,
    url: str,
    secret: str,
    title: str,
    markdown_text: str,
    sections: list[dict],
    event: str,
    payload: dict | None = None,
    is_zh: bool = True,
    app_url: str = "",
) -> tuple[str, dict, dict[str, str]]:
    headers = {"Content-Type": "application/json; charset=utf-8"}
    target_url = url

    if provider == "wecom":
        body: dict = {
            "msgtype": "markdown",
            "markdown": {"content": markdown_text},
        }
        return target_url, body, headers

    if provider == "dingtalk":
        if secret:
            timestamp = str(int(time.time() * 1000))
            string_to_sign = f"{timestamp}\n{secret}"
            digest = hmac.new(
                secret.encode("utf-8"),
                string_to_sign.encode("utf-8"),
                digestmod=hashlib.sha256,
            ).digest()
            sign = base64.b64encode(digest).decode("ascii")
            parts = urlsplit(target_url)
            query_items = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in {"timestamp", "sign"}]
            query_items.extend([("timestamp", timestamp), ("sign", sign)])
            target_url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query_items), parts.fragment))
        body = {
            "msgtype": "markdown",
            "markdown": {
                "title": title,
                "text": markdown_text,
            },
        }
        return target_url, body, headers

    if provider == "feishu":
        elements: list[dict] = [
            {"tag": "markdown", "content": markdown_text},
        ]
        if app_url:
            elements.append({
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "打开系统查看" if is_zh else "Open Infrix"},
                        "type": "primary",
                        "url": app_url,
                    }
                ],
            })
        body = {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {
                    "title": {"tag": "plain_text", "content": title},
                    "template": "orange" if sections else "blue",
                },
                "elements": elements,
            },
        }
        if secret:
            timestamp = str(int(time.time()))
            string_to_sign = f"{timestamp}\n{secret}"
            digest = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
            body["timestamp"] = timestamp
            body["sign"] = base64.b64encode(digest).decode("utf-8")
        return target_url, body, headers

    # generic JSON webhook
    body = {
        "event": event,
        "title": title,
        "generated_at": system_now().isoformat(),
        "application_url": app_url,
        "summary": (payload or {}).get("summary", {"total": 0}),
        "sections": sections,
        "text": markdown_text,
    }
    return target_url, body, headers


def _post_json(
    *,
    provider: str,
    url: str,
    body: dict,
    headers: dict[str, str],
    secret: str,
    timeout: int,
) -> None:
    raw_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req_headers = dict(headers)
    if provider == "generic" and secret:
        signature = hmac.new(secret.encode("utf-8"), raw_bytes, digestmod=hashlib.sha256).hexdigest()
        req_headers["X-Infrix-Signature-256"] = f"sha256={signature}"

    _validate_resolved_target(url)
    request = Request(url, data=raw_bytes, headers=req_headers, method="POST")
    try:
        with _open_webhook_request(request, timeout=max(3, min(30, int(timeout or 10)))) as response:
            status = getattr(response, "status", 200)
            resp_body = response.read(8192).decode("utf-8", errors="replace")
    except HTTPError as exc:
        raise WebhookConfigurationError(
            "webhook_http_error",
            f"Webhook 返回 HTTP {exc.code}，请检查机器人地址或安全策略",
            retry_safe=exc.code >= 500 or exc.code == 429,
        ) from exc
    except URLError as exc:
        raise WebhookConfigurationError(
            "webhook_network_error",
            "无法连接 Webhook 服务端，请检查网络连通性、DNS 或代理配置",
            retry_safe=True,
        ) from exc
    except TimeoutError as exc:
        raise WebhookConfigurationError(
            "webhook_timeout",
            "Webhook 请求超时，请检查网络连接或适当调大超时时间",
            retry_safe=True,
        ) from exc
    except OSError as exc:
        raise WebhookConfigurationError(
            "webhook_network_error",
            "发送 Webhook 失败，请检查网络连接",
            retry_safe=True,
        ) from exc

    if status < 200 or status >= 300:
        raise WebhookConfigurationError(
            "webhook_http_error",
            f"Webhook 返回非成功状态码 ({status})",
            retry_safe=status >= 500,
        )

    if provider in {"wecom", "dingtalk", "feishu"} and resp_body.strip():
        try:
            data = json.loads(resp_body)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            if provider in {"wecom", "dingtalk"}:
                errcode = data.get("errcode")
                if errcode not in (None, 0):
                    errmsg = str(data.get("errmsg") or "").strip()
                    raise WebhookConfigurationError(
                        "webhook_provider_rejected",
                        f"机器人平台拒绝消息 (errcode={errcode}{': ' + errmsg if errmsg else ''})",
                        retry_safe=False,
                    )
            elif provider == "feishu":
                code = data.get("code", data.get("StatusCode"))
                if code not in (None, 0):
                    msg = str(data.get("msg") or data.get("StatusMessage") or "").strip()
                    raise WebhookConfigurationError(
                        "webhook_provider_rejected",
                        f"飞书机器人拒绝消息 (code={code}{': ' + msg if msg else ''})",
                        retry_safe=False,
                    )


def _resolve_webhook_credentials(setting):
    if not getattr(setting, "webhook_enabled", False):
        raise WebhookConfigurationError("webhook_disabled", "群机器人 Webhook 推送未启用")
    encrypted_url = getattr(setting, "webhook_url_encrypted", "") or ""
    if not encrypted_url:
        raise WebhookConfigurationError("webhook_unconfigured", "请先配置并保存 Webhook 地址")
    try:
        url = decrypt_secret(encrypted_url)
    except ConfigurationSecretError as exc:
        raise WebhookConfigurationError("secret_unavailable", "Webhook 地址解密失败，请重新保存配置") from exc
    url_error = validate_webhook_url(url)
    if url_error:
        raise WebhookConfigurationError("webhook_invalid_url", url_error)
    secret = ""
    encrypted_secret = getattr(setting, "webhook_secret_encrypted", "") or ""
    if encrypted_secret:
        try:
            secret = decrypt_secret(encrypted_secret)
        except ConfigurationSecretError as exc:
            raise WebhookConfigurationError("secret_unavailable", "Webhook 签名密钥解密失败，请重新保存配置") from exc
    provider = str(getattr(setting, "webhook_provider", "wecom") or "wecom")
    timeout = int(getattr(setting, "webhook_timeout", 10) or 10)
    return provider, url, secret, timeout


def send_webhook_test_message() -> None:
    """Send a test notification message using the saved webhook settings."""
    setting = read_system_settings()
    provider, url, secret, timeout = _resolve_webhook_credentials(setting)
    locale = setting.default_locale or "zh-CN"
    is_zh = locale == "zh-CN"
    display_name = _safe_title(setting.branding_display_name or "infrix") or "infrix"
    now_str = system_now().strftime("%Y-%m-%d %H:%M:%S")
    app_url = str(setting.application_url or "").rstrip("/")
    title = f"{display_name} · {'群机器人告警通道测试' if is_zh else 'Webhook channel test'}"
    if is_zh:
        markdown_text = "\n".join(
            line
            for line in [
                f"### {title}",
                "",
                "这是一条来自资产管理平台的连通性测试消息。收到此消息说明群机器人 Webhook 与加签校验配置正常。",
                "",
                f"- 发送时间：`{now_str}`",
                f"- 通道类型：`{provider}`",
                f"- 系统地址：{app_url}" if app_url else "",
            ]
            if line != ""
        )
    else:
        markdown_text = "\n".join(
            line
            for line in [
                f"### {title}",
                "",
                "This is a connectivity test message from Infrix. Receiving this confirms your webhook URL and signing secret are working.",
                "",
                f"- Sent at: `{now_str}`",
                f"- Provider: `{provider}`",
                f"- Application URL: {app_url}" if app_url else "",
            ]
            if line != ""
        )
    target_url, body, headers = _build_provider_request(
        provider=provider,
        url=url,
        secret=secret,
        title=title,
        markdown_text=markdown_text,
        sections=[],
        event="webhook.test",
        payload={"summary": {"total": 0}},
        is_zh=is_zh,
        app_url=app_url,
    )
    _post_json(
        provider=provider,
        url=target_url,
        body=body,
        headers=headers,
        secret=secret,
        timeout=timeout,
    )


def send_webhook_digest(setting, payload: dict) -> None:
    """Push the daily operational alerts summary to the configured chat webhook."""
    provider, url, secret, timeout = _resolve_webhook_credentials(setting)
    locale = getattr(setting, "default_locale", "zh-CN") or "zh-CN"
    is_zh = locale == "zh-CN"
    app_url = str(getattr(setting, "application_url", "") or "").rstrip("/")
    title, sections = _build_digest_sections(setting, payload)
    markdown_text = _build_markdown_text(
        title,
        sections,
        total=int(payload.get("summary", {}).get("total", len(payload.get("alerts", [])))),
        shown=len(payload.get("alerts", [])),
        is_zh=is_zh,
        app_url=app_url,
    )
    target_url, body, headers = _build_provider_request(
        provider=provider,
        url=url,
        secret=secret,
        title=title,
        markdown_text=markdown_text,
        sections=sections,
        event="alerts.daily_digest",
        payload=payload,
        is_zh=is_zh,
        app_url=app_url,
    )
    _post_json(
        provider=provider,
        url=target_url,
        body=body,
        headers=headers,
        secret=secret,
        timeout=timeout,
    )


def send_webhook_fault_alert(fault_id: int) -> None:
    """Immediately push a newly registered asset fault to the configured chat robot."""
    from .models import FaultEvent

    setting = read_system_settings()
    if not setting.webhook_enabled or not setting.webhook_realtime_fault or not setting.webhook_url_encrypted:
        return
    provider, url, secret, timeout = _resolve_webhook_credentials(setting)
    fault = (
        FaultEvent.objects.select_related(
            "asset",
            "asset__asset_data_center",
            "asset__rack_allocation__rack__room__data_center",
        )
        .filter(pk=fault_id)
        .first()
    )
    if fault is None:
        return
    asset = fault.asset
    locale = setting.default_locale or "zh-CN"
    is_zh = locale == "zh-CN"
    display_name = _safe_title(setting.branding_display_name or "infrix") or "infrix"
    app_url = str(setting.application_url or "").rstrip("/")
    repairs_url = f"{app_url}/repairs" if app_url else ""

    rack_alloc = getattr(asset, "rack_allocation", None)
    if rack_alloc is not None:
        loc = " · ".join(
            part
            for part in (
                rack_alloc.rack.room.data_center.name,
                rack_alloc.rack.room.name,
                rack_alloc.rack.code,
                f"U{rack_alloc.start_u}-U{rack_alloc.end_u}",
            )
            if part
        )
    elif asset.asset_data_center_id:
        loc = asset.asset_data_center.name
    else:
        loc = "未上架" if is_zh else "Unmounted"

    occurred_text = system_localtime(fault.occurred_at).strftime("%Y-%m-%d %H:%M") if fault.occurred_at else "—"
    reason_text = (fault.reason or "").strip() or ("未填写原因" if is_zh else "Not specified")
    desc_text = (fault.description or "").strip()
    title = f"{display_name} · {'新故障报修提醒' if is_zh else 'New asset fault alert'}"

    if is_zh:
        lines = [
            f"### {title}",
            "",
            f"- 资产：`{asset.asset_no}` {asset.name}",
            f"- 位置：{loc}",
            f"- 故障原因：{reason_text}",
            f"- 发生时间：`{occurred_text}`",
        ]
        if desc_text:
            lines.append(f"- 故障说明：{desc_text[:300]}")
        if repairs_url:
            lines.extend(["", f"[前往故障维修页查看]({repairs_url})"])
    else:
        lines = [
            f"### {title}",
            "",
            f"- Asset: `{asset.asset_no}` {asset.name}",
            f"- Location: {loc}",
            f"- Reason: {reason_text}",
            f"- Occurred at: `{occurred_text}`",
        ]
        if desc_text:
            lines.append(f"- Details: {desc_text[:300]}")
        if repairs_url:
            lines.extend(["", f"[Open Repairs in Infrix]({repairs_url})"])

    markdown_text = "\n".join(lines)
    target_url, body, headers = _build_provider_request(
        provider=provider,
        url=url,
        secret=secret,
        title=title,
        markdown_text=markdown_text,
        sections=[{"kind": "fault", "label": "故障报修" if is_zh else "Fault", "count": 1, "lines": [f"{asset.asset_no} · {asset.name} · {reason_text}"], "more": 0, "url": repairs_url}],
        event="fault.created",
        payload={"summary": {"total": 1}, "fault_id": fault.pk, "asset_no": asset.asset_no},
        is_zh=is_zh,
        app_url=repairs_url or app_url,
    )
    _post_json(
        provider=provider,
        url=target_url,
        body=body,
        headers=headers,
        secret=secret,
        timeout=timeout,
    )


def dispatch_fault_webhook_async(fault_id: int) -> None:
    """Fire-and-forget daemon worker so webhook latency never blocks fault registration."""
    def _runner():
        from django.db import connections
        try:
            send_webhook_fault_alert(fault_id)
        except Exception:
            logger.warning("Realtime fault webhook delivery failed for fault_id=%s", fault_id, exc_info=True)
        finally:
            connections.close_all()

    thread = threading.Thread(target=_runner, name=f"infrix-fault-webhook-{fault_id}", daemon=True)
    thread.start()
