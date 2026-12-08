"""Automatic asset number generation, pattern validation, and atomic allocation."""

from __future__ import annotations

import re
from datetime import date

from django.db import transaction

from .models import Asset, DataCenter, DeviceType, SystemSetting
from .runtime_clock import system_localdate
from .system_settings import ensure_system_settings, read_system_settings

ALLOWED_PLACEHOLDERS = frozenset({
    "PREFIX",
    "TYPE",
    "DC",
    "YYYY",
    "YY",
    "YYYYMM",
    "YYYYMMDD",
    "SEQ",
})
PLACEHOLDER_RE = re.compile(r"\{([A-Za-z0-9_]+)\}")
UNMATCHED_BRACE_RE = re.compile(r"[{}]")
CODE_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_-]+")
DEFAULT_ASSET_NO_PATTERN = "{PREFIX}-{YYYY}-{SEQ}"
MAX_ALLOCATION_SCAN = 5000


ASSET_NO_MAX_LENGTH = Asset._meta.get_field("asset_no").max_length
LOCATION_TOKEN_MAX_LENGTH = 12


def validate_asset_no_pattern(pattern: str, *, prefix: str = "AST") -> str | None:
    """Return a user-facing error message if the numbering pattern is invalid."""
    text = str(pattern or "").strip()
    if not text:
        return "编号模板不能为空"
    if len(text) > 80:
        return "编号模板不能超过 80 个字符"
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in text):
        return "编号模板不能包含空格或控制字符"
    tokens = PLACEHOLDER_RE.findall(text)
    unknown = [token for token in tokens if token not in ALLOWED_PLACEHOLDERS]
    if unknown:
        allowed = ", ".join(f"{{{item}}}" for item in sorted(ALLOWED_PLACEHOLDERS))
        return f"存在不支持的占位符：{'、'.join('{' + item + '}' for item in unknown)}；支持：{allowed}"
    stripped = PLACEHOLDER_RE.sub("", text)
    if UNMATCHED_BRACE_RE.search(stripped):
        return "编号模板中的大括号未正确配对"
    if "SEQ" not in tokens:
        return "编号模板必须包含 {SEQ} 流水号占位符"
    token_lengths = {
        "PREFIX": len(_sanitize_code(prefix, "AST", max_len=24)),
        "TYPE": LOCATION_TOKEN_MAX_LENGTH,
        "DC": LOCATION_TOKEN_MAX_LENGTH,
        "YYYY": 4,
        "YY": 2,
        "YYYYMM": 6,
        "YYYYMMDD": 8,
        "SEQ": 10,  # The sequence counter can grow beyond its configured padding.
    }
    if len(stripped) + sum(token_lengths[token] for token in tokens) > ASSET_NO_MAX_LENGTH:
        return f"编号模板展开后可能超过 {ASSET_NO_MAX_LENGTH} 个字符，请缩短模板或前缀"
    return None


def _sanitize_code(value: str | None, fallback: str, max_len: int = 12) -> str:
    raw = str(value or "").strip().upper()
    cleaned = CODE_SANITIZE_RE.sub("", raw).strip("-_")
    if cleaned:
        return cleaned[:max_len]
    return fallback


def _resolve_type_token(device_type: DeviceType | None) -> str:
    if device_type is None:
        return "GEN"
    return _sanitize_code(getattr(device_type, "code", "") or getattr(device_type, "name", ""), "GEN", max_len=LOCATION_TOKEN_MAX_LENGTH)


def _resolve_dc_token(data_center: DataCenter | None) -> str:
    if data_center is None:
        return "DC"
    return _sanitize_code(getattr(data_center, "name", ""), "DC", max_len=LOCATION_TOKEN_MAX_LENGTH)


def format_asset_no(
    *,
    pattern: str,
    prefix: str,
    seq: int,
    seq_digits: int,
    device_type: DeviceType | None = None,
    data_center: DataCenter | None = None,
    today: date | None = None,
) -> str:
    """Render a candidate asset number from the configured rule."""
    current_date = today or system_localdate()
    effective_pattern = str(pattern or "").strip() or DEFAULT_ASSET_NO_PATTERN
    digits = max(2, min(8, int(seq_digits or 4)))
    seq_value = max(1, int(seq or 1))
    replacements = {
        "PREFIX": _sanitize_code(prefix, "AST", max_len=24),
        "TYPE": _resolve_type_token(device_type),
        "DC": _resolve_dc_token(data_center),
        "YYYY": current_date.strftime("%Y"),
        "YY": current_date.strftime("%y"),
        "YYYYMM": current_date.strftime("%Y%m"),
        "YYYYMMDD": current_date.strftime("%Y%m%d"),
        "SEQ": str(seq_value).zfill(digits),
    }

    def _replace(match: re.Match[str]) -> str:
        token = match.group(1)
        return replacements.get(token, match.group(0))

    rendered = PLACEHOLDER_RE.sub(_replace, effective_pattern).strip()
    if len(rendered) > ASSET_NO_MAX_LENGTH:
        raise ValueError(f"生成的资产编号超过 {ASSET_NO_MAX_LENGTH} 个字符，请缩短编号模板或前缀")
    return rendered


def _next_available_candidates(
    *,
    pattern: str,
    prefix: str,
    seq_digits: int,
    start_seq: int,
    count: int,
    device_type: DeviceType | None = None,
    data_center: DataCenter | None = None,
    today: date | None = None,
    exclude: set[str] | None = None,
) -> tuple[list[str], int]:
    """Return up to ``count`` unused asset numbers and the next sequence value."""
    target_count = max(1, min(100, int(count or 1)))
    seq = max(1, int(start_seq or 1))
    reserved = set(exclude or ())
    results: list[str] = []
    scanned = 0
    batch_size = min(max(target_count * 2, 16), 200)

    while len(results) < target_count and scanned < MAX_ALLOCATION_SCAN:
        batch_seqs = list(range(seq, seq + batch_size))
        candidates = [
            (
                item_seq,
                format_asset_no(
                    pattern=pattern,
                    prefix=prefix,
                    seq=item_seq,
                    seq_digits=seq_digits,
                    device_type=device_type,
                    data_center=data_center,
                    today=today,
                ),
            )
            for item_seq in batch_seqs
        ]
        existing = set(
            Asset.all_objects.filter(asset_no__in=[code for _, code in candidates]).values_list(
                "asset_no", flat=True
            )
        )
        for item_seq, code in candidates:
            scanned += 1
            seq = item_seq + 1
            if not code or code in existing or code in reserved:
                continue
            reserved.add(code)
            results.append(code)
            if len(results) >= target_count:
                break
        if len(results) >= target_count:
            break

    if len(results) < target_count:
        raise ValueError("未能找到可用的自动资产编号，请检查编号规则或起始流水号")
    return results, seq


def _current_reset_period(policy: str, today: date) -> str:
    if policy == "yearly":
        return today.strftime("%Y")
    if policy == "monthly":
        return today.strftime("%Y-%m")
    return ""


def _effective_start_seq(setting, today: date) -> tuple[int, str]:
    policy = str(getattr(setting, "asset_no_reset_policy", "never") or "never")
    period = _current_reset_period(policy, today)
    last_period = str(getattr(setting, "asset_no_last_reset_period", "") or "")
    base_seq = max(1, int(getattr(setting, "asset_no_next_seq", 1) or 1))
    if period and last_period and period != last_period:
        return 1, period
    return base_seq, period


def preview_asset_numbers(
    *,
    count: int = 1,
    device_type: DeviceType | None = None,
    data_center: DataCenter | None = None,
    setting=None,
) -> dict:
    """Read-only preview of upcoming asset numbers without advancing the sequence."""
    current = setting or read_system_settings()
    today = system_localdate()
    pattern = current.asset_no_pattern or DEFAULT_ASSET_NO_PATTERN
    prefix = current.asset_no_prefix or "AST"
    seq_digits = int(current.asset_no_seq_digits or 4)
    next_seq, _period = _effective_start_seq(current, today)
    previews, _next = _next_available_candidates(
        pattern=pattern,
        prefix=prefix,
        seq_digits=seq_digits,
        start_seq=next_seq,
        count=count,
        device_type=device_type,
        data_center=data_center,
        today=today,
    )
    return {
        "enabled": bool(current.asset_no_auto_enabled),
        "prefix": prefix,
        "pattern": pattern,
        "seq_digits": seq_digits,
        "next_seq": next_seq,
        "reset_policy": str(getattr(current, "asset_no_reset_policy", "never") or "never"),
        "previews": previews,
    }


def allocate_asset_number(
    *,
    device_type: DeviceType | None = None,
    data_center: DataCenter | None = None,
    require_enabled: bool = True,
) -> str:
    """Atomically allocate one unique asset number and persist the next sequence."""
    with transaction.atomic():
        ensure_system_settings()
        setting = SystemSetting.objects.select_for_update().get(pk=SystemSetting.SINGLETON_ID)
        if require_enabled and not setting.asset_no_auto_enabled:
            raise ValueError("系统尚未启用资产自动编号")
        today = system_localdate()
        start_seq, period = _effective_start_seq(setting, today)
        allocated, next_seq = _next_available_candidates(
            pattern=setting.asset_no_pattern or DEFAULT_ASSET_NO_PATTERN,
            prefix=setting.asset_no_prefix or "AST",
            seq_digits=int(setting.asset_no_seq_digits or 4),
            start_seq=start_seq,
            count=1,
            device_type=device_type,
            data_center=data_center,
            today=today,
        )
        update_values = {
            "asset_no_next_seq": next_seq,
            "revision": setting.revision,
        }
        if period:
            update_values["asset_no_last_reset_period"] = period
        # Avoid bumping SystemSetting.revision for routine asset number allocations.
        SystemSetting.objects.filter(pk=setting.pk).update(**update_values)
        return allocated[0]
