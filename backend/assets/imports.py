"""Server-side asset import parsing, validation and commit orchestration.

The existing asset write serializer remains the source of truth for the actual
asset graph.  This module only normalizes workbook rows, resolves the
human-readable dictionary values used by the standard template, and coordinates
the preview/confirm transaction around that serializer.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO, StringIO
from xml.etree.ElementTree import ParseError, iterparse
from zipfile import BadZipFile, ZipFile
import csv
import re
import time

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import DecimalValidator
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import Q
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import coordinate_to_tuple, get_column_letter
from openpyxl.xml.constants import SHEET_MAIN_NS
from rest_framework.exceptions import ValidationError as DRFValidationError

from .asset_configuration import (
    configuration_rack, supporting_configuration, validate_asset_custom_values,
    validated_network_configuration,
)
from .audit import asset_audit_snapshot, write_audit_log
from .custom_fields import validate_custom_field_value
from .data_scope import require_asset_boundary, require_center, require_department, scoped
from .enum_contracts import ASSET_STATUS_LABELS
from .lifecycle import validate_asset_status_transition
from .models import Asset, AssetModel, CustomField, CustomFieldSetItem, DataCenter, Department, DeviceType, Manufacturer, Person, Rack, RackUnitAllocation, ServerRoom, Tag
from .physical_location import active_rack_reservations, validate_rack_placement
from .serializers import AssetWriteSerializer
from .system_settings import get_runtime_preferences


IMPORT_MAX_FILE_SIZE = 10 * 1024 * 1024
IMPORT_MAX_ROWS = 10000
IMPORT_MAX_COLUMNS = 200
IMPORT_MAX_XLSX_EXPANDED_BYTES = 64 * 1024 * 1024
IMPORT_TEMPLATE_FORMAT = "infrix-asset-import"

IMPORT_COLUMNS = (
    ("asset_no", "资产编号", True, "资产唯一编号；文件内不能重复，系统中已存在的编号不能再次导入。"),
    ("name", "资产名称", True, "资产显示名称。"),
    ("asset_model", "标准型号名称或编号", False, "按已维护且启用的资产型号名称或编号匹配；不会自动创建型号。"),
    ("device_type", "设备类型", False, "未填写标准型号时必填；填写启用中的设备类型名称。"),
    ("manufacturer", "厂商", False, "未填写标准型号时可选；填写启用中的厂商名称或编码。"),
    ("model_text", "历史型号文本", False, "未填写标准型号时可选；用于无法匹配型号目录的历史资产。"),
    ("serial_number", "序列号", False, "留空表示没有序列号；序列号不能与其他资产重复。"),
    ("purpose", "用途", False, "资产用途。"),
    ("status", "状态", False, "可填 in_stock、in_use、idle，或对应显示值在库、在用、闲置；已报废必须通过资产报废操作，维修中由故障流程维护。"),
    ("assigned_person_employee_no", "使用人员工编号", False, "优先按员工编号匹配启用人员；不能自动创建人员。"),
    ("assigned_person_name", "使用人姓名", False, "没有员工编号时必填，并结合使用人所属部门匹配；没有部门时姓名必须唯一。"),
    ("assigned_person_department", "使用人部门", False, "用于匹配人员资料，不代表资产归属部门；填写时必须与人员所属部门一致。"),
    ("assignment_reason", "使用人变更原因", False, "导入指定使用人的操作原因。"),
    ("warranty_months", "实际保修月数", False, "非负整数；留空时使用所选资产型号的默认值。"),
    ("notes", "备注", False, "资产备注。"),
    ("asset_data_center", "未上架所属数据中心", False, "未上架资产的所属数据中心；填写启用中的数据中心名称。"),
    ("data_center", "机柜所属数据中心", False, "上架时与机房、机柜、起止 U 一起填写；使用真实层级名称。"),
    ("server_room", "机房", False, "上架时填写所选数据中心下的机房名称。"),
    ("rack_code", "机柜编号", False, "上架时填写所选机房下的机柜编号。"),
    ("rack_start_u", "起始 U", False, "上架时填写大于等于 1 的整数。"),
    ("rack_end_u", "结束 U", False, "上架时填写不小于起始 U 且不超过机柜容量的整数。"),
    ("business_ip", "业务 IP", False, "合法 IPv4 或 IPv6 地址。"),
    ("management_ip", "管理 IP", False, "合法 IPv4 或 IPv6 地址。"),
    ("oob_ip", "带外 IP", False, "合法 IPv4 或 IPv6 地址。"),
    ("purchase_date", "采购日期", False, "Excel 日期单元格或 YYYY-MM-DD。填写采购信息时必填。"),
    ("supplier", "供应商", False, "供应商名称。"),
    ("purchase_order_no", "采购单号", False, "采购单号。"),
    ("purchase_amount", "采购金额", False, "非负金额；服务端使用 Decimal 校验。"),
    ("depreciation_start_date", "折旧起算日", False, "填写 YYYY-MM-DD；配置折旧时必须显式填写，不能自动使用采购日期。"),
    ("depreciation_years", "折旧年限", False, "填写大于等于 1 的整数，单位为年。"),
    ("residual_rate", "残值率", False, "填写 0~100 的百分数，例如 5 或 5% 表示 5%；不要填写 0.05。"),
    ("maintenance_provider", "维保厂商", False, "维保厂商名称。"),
    ("maintenance_contract_no", "维保合同号", False, "维保合同号。"),
    ("maintenance_start_date", "维保开始日", False, "Excel 日期单元格或 YYYY-MM-DD。"),
    ("maintenance_expiry_date", "维保到期日", False, "Excel 日期单元格或 YYYY-MM-DD，不能早于开始日。"),
    ("tags", "标签", False, "多个标签用英文分号、中文分号或逗号分隔；不会自动创建标签。"),
    ("owning_department", "资产归属部门", False, "填写授权范围内启用部门的名称或编码；不从使用人推断。留空需要待确认归属写入授权。"),
)

IMPORT_FIELD_LABELS = {key: label for key, label, _required, _description in IMPORT_COLUMNS}
IMPORT_FIELD_LABELS.update({"configuration": "机柜位置", "custom_values": "自定义字段"})
IMPORT_BASE_HEADERS = {key for key, _label, _required, _description in IMPORT_COLUMNS}
IMPORT_REQUIRED_HEADERS = {key for key, _label, required, _description in IMPORT_COLUMNS if required}
IMPORT_CUSTOM_HEADER_RE = re.compile(r"custom__[a-z][a-z0-9_]*$")
ASSET_STATUS_IMPORT_ALIASES = {
    **{value: value for value in ASSET_STATUS_LABELS},
    **{label: value for value, label in ASSET_STATUS_LABELS.items()},
}
class ImportFileError(ValueError):
    """A structural or parsing error that should be shown inside the dialog."""


class ImportValidationError(Exception):
    """Raised when preview or confirm validation finds invalid rows."""

    def __init__(self, preview, *, concurrent=False):
        self.preview = preview
        self.concurrent = concurrent
        super().__init__("导入文件校验未通过" if not concurrent else "确认导入前数据已发生变化")


@dataclass(frozen=True)
class ParsedImport:
    filename: str
    headers: tuple[str, ...]
    rows: tuple[tuple[int, dict[str, str]], ...]


def _error_items(detail):
    """Normalize nested Django/DRF errors into one predictable row shape."""

    result = []

    def visit(value, field="row"):
        if isinstance(value, dict):
            for key, nested in value.items():
                visit(nested, str(key))
            return
        if isinstance(value, (list, tuple)):
            for nested in value:
                visit(nested, field)
            return
        result.append({
            "field": field,
            "label": IMPORT_FIELD_LABELS.get(field, field),
            "message": str(value or "数据格式不正确"),
        })

    visit(detail)
    return result or [{"field": "row", "label": "整行", "message": "数据格式不正确"}]


def _cell_text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, Decimal)):
        return str(value)
    if isinstance(value, float):
        try:
            decimal_value = Decimal(str(value))
            return format(decimal_value, "f").rstrip("0").rstrip(".") or "0"
        except InvalidOperation:
            return str(value)
    return str(value).strip()


def _is_blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _normalize_headers(values):
    headers = [_cell_text(value).lstrip("\ufeff").strip() for value in values]
    while headers and not headers[-1]:
        headers.pop()
    if not headers or any(not header for header in headers):
        raise ImportFileError("导入文件第一行必须包含完整的字段名")
    if len(headers) != len(set(headers)):
        raise ImportFileError("导入文件包含重复字段名，请保留每个字段一列")
    unknown = [
        header for header in headers
        if header not in IMPORT_BASE_HEADERS and not IMPORT_CUSTOM_HEADER_RE.fullmatch(header)
    ]
    if unknown:
        raise ImportFileError(f"导入文件包含未知字段：{'、'.join(unknown)}")
    missing = sorted(IMPORT_REQUIRED_HEADERS.difference(headers))
    if missing:
        labels = "、".join(IMPORT_FIELD_LABELS.get(key, key) for key in missing)
        raise ImportFileError(f"导入文件缺少必填列：{labels}")
    return tuple(headers)


def _rows_from_csv(content):
    reader = csv.reader(StringIO(content, newline=""), strict=True)
    rows = []
    try:
        header_values = next(reader, None)
        headers = _normalize_headers(header_values or [])
        while True:
            line = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                break
            if all(_is_blank(value) for value in values):
                continue
            if any(not _is_blank(value) for value in values[len(headers):]):
                raise ImportFileError(f"第 {line} 行包含多余列")
            values = values[:len(headers)] + [""] * max(0, len(headers) - len(values))
            rows.append((line, {header: _cell_text(value) for header, value in zip(headers, values)}))
            if len(rows) > IMPORT_MAX_ROWS:
                raise ImportFileError(f"单次导入最多支持 {IMPORT_MAX_ROWS} 条资产")
    except csv.Error as exc:
        raise ImportFileError("CSV 文件结构无法解析") from exc
    return headers, rows


def load_import_workbook(source):
    try:
        with ZipFile(source) as archive:
            entries = archive.infolist()
            if len(entries) > 256 or sum(entry.file_size for entry in entries) > IMPORT_MAX_XLSX_EXPANDED_BYTES:
                raise ImportFileError("Excel 文件解压后过大，请拆分文件后重试")
        source.seek(0)
        return load_workbook(source, read_only=True, data_only=False, keep_links=False)
    except ImportFileError:
        raise
    except Exception as exc:  # openpyxl exposes several parser-specific exceptions
        raise ImportFileError("Excel 文件无法解析，请确认文件为有效的 .xlsx 工作簿") from exc


def iter_import_worksheet_rows(sheet, *, max_rows=IMPORT_MAX_ROWS, template_padding=0):
    # Dimensions are optional and may be inaccurate. Validate the worksheet
    # coordinates before openpyxl pads gaps into empty rows or columns.
    row_limit = max_rows + template_padding + 1
    max_row, max_col = 0, 0
    row_number, column = 0, 0
    row_count, cell_count = 0, 0
    row_tag, cell_tag = f"{{{SHEET_MAIN_NS}}}row", f"{{{SHEET_MAIN_NS}}}c"
    parents = []
    try:
        with sheet._get_source() as source:
            for event, element in iterparse(source, events=("start", "end")):
                if event == "end":
                    parents.pop()
                    if parents:
                        parents[-1].remove(element)
                    element.clear()
                    continue
                parents.append(element)
                if element.tag == row_tag:
                    row_count += 1
                    cell_count = 0
                    row_number = int(element.get("r") or row_number + 1)
                    column = 0
                    max_row = max(max_row, row_number)
                elif element.tag == cell_tag:
                    cell_count += 1
                    coordinate = element.get("r")
                    cell_row, column = coordinate_to_tuple(coordinate) if coordinate else (row_number, column + 1)
                    max_row, max_col = max(max_row, cell_row), max(max_col, column)
                if max(row_count, max_row) > row_limit:
                    raise ImportFileError(
                        f"单次导入最多支持 {max_rows} 条数据，工作表最多支持 {row_limit} 行（含表头），请缩小范围后重试"
                    )
                if max(cell_count, max_col) > IMPORT_MAX_COLUMNS:
                    raise ImportFileError(f"Excel 工作表最多支持 {IMPORT_MAX_COLUMNS} 列，请缩小范围后重试")
        if max_row and max_col:
            yield from sheet.iter_rows(max_row=max_row, max_col=max_col)
    except (ParseError, BadZipFile, EOFError, ValueError, IndexError) as exc:
        if isinstance(exc, ImportFileError):
            raise
        raise ImportFileError("Excel 文件无法解析，请确认文件为有效的 .xlsx 工作簿") from exc


def _rows_from_xlsx(content):
    workbook = load_import_workbook(BytesIO(content))
    try:
        if not workbook.worksheets:
            raise ImportFileError("Excel 文件没有可读取的工作表")
        sheet = workbook.worksheets[0]
        iterator = iter_import_worksheet_rows(sheet)
        header_cells = next(iterator, None)
        if not header_cells:
            raise ImportFileError("Excel 文件第一行必须包含字段名")
        headers = _normalize_headers([cell.value for cell in header_cells])
        rows = []
        for line, cells in enumerate(iterator, start=2):
            if not any(not _is_blank(cell.value) for cell in cells):
                continue
            for cell in cells:
                if cell.data_type == "f":
                    raise ImportFileError(f"第 {line} 行包含公式，请将公式结果复制为值后再导入")
            if len(cells) > len(headers) and any(not _is_blank(cell.value) for cell in cells[len(headers):]):
                raise ImportFileError(f"第 {line} 行包含多余列")
            values = [cell.value for cell in cells[:len(headers)]]
            values += [""] * max(0, len(headers) - len(values))
            rows.append((line, {header: _cell_text(value) for header, value in zip(headers, values)}))
            if len(rows) > IMPORT_MAX_ROWS:
                raise ImportFileError(f"单次导入最多支持 {IMPORT_MAX_ROWS} 条资产")
        return headers, rows
    finally:
        workbook.close()


def _parse_upload(upload):
    if not upload:
        raise ImportFileError("请上传 .xlsx 或 .csv 文件")
    if upload.size > IMPORT_MAX_FILE_SIZE:
        raise ImportFileError("导入文件不能超过 10 MB")
    filename = str(getattr(upload, "name", "") or "asset-import.xlsx")
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in {"xlsx", "csv"}:
        raise ImportFileError("仅支持 .xlsx 或 .csv 文件")
    content = upload.read()
    if suffix == "csv":
        try:
            headers, rows = _rows_from_csv(content.decode("utf-8-sig"))
        except UnicodeDecodeError as exc:
            raise ImportFileError("CSV 文件必须使用 UTF-8 编码") from exc
    else:
        headers, rows = _rows_from_xlsx(content)
    if not rows:
        raise ImportFileError("导入文件中没有资产数据")
    return ParsedImport(filename=filename, headers=tuple(headers), rows=tuple(rows))


def _named_active(queryset, value, field, label, *, allow_code=False):
    value = (value or "").strip()
    if not value:
        return None
    if allow_code:
        matches = list(queryset.filter(Q(name__iexact=value) | Q(code__iexact=value)))
    else:
        matches = list(queryset.filter(name__iexact=value))
    if not matches:
        raise DjangoValidationError({field: f"未找到启用的{label}“{value}”"})
    if len(matches) > 1:
        raise DjangoValidationError({field: f"{label}“{value}”匹配到多个结果，请使用唯一名称"})
    item = matches[0]
    if not getattr(item, "is_active", True):
        raise DjangoValidationError({field: f"停用的{label}不能用于新资产"})
    return item


def _named_location(queryset, value, field, label, *, lookup_field="name"):
    value = (value or "").strip()
    if not value:
        raise DjangoValidationError({field: f"{label}不能为空"})
    matches = list(queryset.filter(**{f"{lookup_field}__iexact": value}))
    if not matches:
        raise DjangoValidationError({field: f"未找到指定{label}“{value}”"})
    if len(matches) > 1:
        raise DjangoValidationError({field: f"{label}“{value}”定位不唯一，请补充正确的层级"})
    item = matches[0]
    if not item.is_active:
        raise DjangoValidationError({field: f"停用的{label}不能用于资产"})
    return item


def _split_values(value):
    return [item.strip() for item in re.split(r"[;,，；]", value or "") if item.strip()]


def _normalize_custom_option_value(field, value, header):
    """Accept an exact, unambiguous active option label as an import alias."""
    options = list(field.options.all())
    if value in {option.value for option in options}:
        return value
    label_matches = [option for option in options if option.label == value]
    active_matches = [option for option in label_matches if option.is_active]
    if len(label_matches) == 1 and len(active_matches) == 1:
        return active_matches[0].value
    if len(label_matches) > 1:
        raise DjangoValidationError({header: f"自定义字段选项标签“{value}”匹配到多个选项，必须填写唯一选项值"})
    return value


def _decimal_text(value, field, label, *, non_negative=False, max_decimal_places=None, max_digits=None):
    if not value:
        return ""
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise DjangoValidationError({field: f"{label}格式不正确"}) from exc
    if not parsed.is_finite():
        raise DjangoValidationError({field: f"{label}必须是有限数字"})
    if non_negative and parsed < 0:
        raise DjangoValidationError({field: f"{label}不能小于 0"})
    if max_decimal_places is not None and max(0, -parsed.as_tuple().exponent) > max_decimal_places:
        raise DjangoValidationError({field: f"{label}最多支持 {max_decimal_places} 位小数"})
    if max_digits is not None:
        try:
            DecimalValidator(max_digits=max_digits, decimal_places=max_decimal_places or 0)(parsed)
        except DjangoValidationError as exc:
            raise DjangoValidationError({field: f"{label}超出数值范围"}) from exc
    text = format(parsed, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _percentage_rate(value, field, label):
    value = (value or "").strip()
    if value.endswith("%"):
        value = value[:-1].strip()
    if not value:
        return ""
    try:
        percentage = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise DjangoValidationError({field: f"{label}格式不正确"}) from exc
    if not percentage.is_finite():
        raise DjangoValidationError({field: f"{label}必须是有限数字"})
    if percentage < 0 or percentage > 100:
        raise DjangoValidationError({field: f"{label}必须在 0 和 100 之间"})
    rate = percentage / Decimal("100")
    if max(0, -rate.normalize().as_tuple().exponent) > 4:
        raise DjangoValidationError({field: f"{label}最多支持 2 位小数"})
    return format(rate, "f").rstrip("0").rstrip(".") or "0"


def _iso_date(value, field, label):
    value = (value or "").strip()
    if not value:
        return ""
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as exc:
        raise DjangoValidationError({field: f"{label}格式应为 YYYY-MM-DD"}) from exc


def _positive_integer(value, field, label):
    value = (value or "").strip()
    if not re.fullmatch(r"\d+", value):
        raise DjangoValidationError({field: f"{label}必须是整数"})
    parsed = int(value)
    if parsed < 1:
        raise DjangoValidationError({field: f"{label}必须大于等于 1"})
    return str(parsed)


def _nonnegative_integer(value, field, label):
    value = (value or "").strip()
    if not re.fullmatch(r"\d+", value):
        raise DjangoValidationError({field: f"{label}必须是非负整数"})
    return int(value)


def _named_asset_model(value):
    value = (value or "").strip()
    if not value:
        return None
    matches = list(
        AssetModel.objects.filter(Q(name__iexact=value) | Q(model_number__iexact=value))
        .select_related("manufacturer", "device_type")
    )
    if not matches:
        raise DjangoValidationError({"asset_model": f"未找到启用的资产型号“{value}”"})
    if len(matches) > 1:
        raise DjangoValidationError({"asset_model": f"资产型号“{value}”匹配到多个结果，请使用唯一型号编号"})
    model = matches[0]
    if not model.is_active:
        raise DjangoValidationError({"asset_model": "停用的资产型号不能用于新资产"})
    return model


def _location_text(row):
    values = [row.get(key, "").strip() for key in ("data_center", "server_room", "rack_code")]
    units = [row.get(key, "").strip() for key in ("rack_start_u", "rack_end_u")]
    if not any(values + units):
        return "未上架"
    location = " / ".join(item for item in values if item) or "位置未完整"
    if any(units):
        location = f"{location} · U{'-'.join(item for item in units if item)}"
    return location


def _depreciation_preview_text(row):
    start_date = row.get("depreciation_start_date", "").strip()
    years = row.get("depreciation_years", "").strip()
    residual_rate = row.get("residual_rate", "").strip()
    if not any((start_date, years, residual_rate)):
        return ""
    return f"{years or '—'} 年 · 残值率 {residual_rate or '—'}% · {start_date or '—'} 起"


def _selection(queryset, request, *, write=False):
    return scoped(queryset, user=request.user, write=write) if request is not None else queryset


def _resolve_assigned_person(row, request=None):
    employee_no = row.get("assigned_person_employee_no", "").strip()
    name = row.get("assigned_person_name", "").strip()
    department_name = row.get("assigned_person_department", "").strip()
    reason = row.get("assignment_reason", "").strip()
    if not any((employee_no, name, department_name, reason)):
        return None
    if reason and not (employee_no or name):
        raise DjangoValidationError({"assignment_reason": "填写使用人变更原因时必须同时指定使用人"})

    department = None
    if department_name:
        department = _named_active(
            _selection(Department.objects.all(), request),
            department_name,
            "assigned_person_department",
            "使用人部门",
            allow_code=True,
        )

    if employee_no:
        matches = list(_selection(Person.objects.all(), request).filter(employee_no__iexact=employee_no).select_related("department"))
        if not matches:
            raise DjangoValidationError({"assigned_person_employee_no": "未找到对应的人员"})
        person = matches[0]
        if name and person.name.casefold() != name.casefold():
            raise DjangoValidationError({"assigned_person_name": "姓名与员工编号对应的人员不一致"})
        if department is not None and person.department_id != department.pk:
            raise DjangoValidationError({"assigned_person_department": "部门与员工编号对应的人员不一致"})
    else:
        if not name:
            raise DjangoValidationError({"assigned_person_name": "没有员工编号时必须填写使用人姓名"})
        query = _selection(Person.objects.all(), request).filter(name__iexact=name).select_related("department")
        if department is not None:
            query = query.filter(department_id=department.pk)
        matches = list(query)
        if not matches:
            raise DjangoValidationError({"assigned_person_name": "未找到对应的人员"})
        if len(matches) > 1:
            raise DjangoValidationError({"assigned_person_name": "姓名匹配到多名人员，请填写员工编号或所属部门"})
        person = matches[0]

    if not person.is_active:
        raise DjangoValidationError({"assigned_person_name": "停用人员不能作为使用人导入"})
    return {"action": "assign", "target_person": person.pk, "reason": reason}


def _prepare_payload(row, headers, request=None, *, preview=None):
    def resolve(key, loader):
        return preview.resolve(key, loader) if preview is not None else loader()

    asset_no = row.get("asset_no", "").strip()
    asset_name = row.get("name", "").strip()
    if not asset_no:
        raise DjangoValidationError({"asset_no": "资产编号不能为空"})
    if not asset_name:
        raise DjangoValidationError({"name": "资产名称不能为空"})

    owner_name = row.get("owning_department")
    owner = resolve(("department", owner_name), lambda: _named_active(
        _selection(Department.objects.all(), request, write=True), owner_name,
        "owning_department", "资产归属部门", allow_code=True,
    ))
    model_name = row.get("asset_model")
    asset_model = resolve(("model", model_name), lambda: _named_asset_model(model_name))
    manufacturer_name = row.get("manufacturer", "").strip()
    manufacturer = resolve(("manufacturer", manufacturer_name), lambda: _named_active(
        Manufacturer.objects, manufacturer_name, "manufacturer", "厂商", allow_code=True,
    ))
    device_type_name = row.get("device_type", "").strip()
    device_type = resolve(("device_type", device_type_name), lambda: _named_active(
        DeviceType.objects, device_type_name, "device_type", "设备类型",
    ))
    if asset_model:
        if device_type and asset_model.device_type_id != device_type.pk:
            raise DjangoValidationError({"device_type": "设备类型与标准型号不一致"})
        if manufacturer and asset_model.manufacturer_id != manufacturer.pk:
            raise DjangoValidationError({"manufacturer": "厂商与标准型号不一致"})
        effective_device_type = asset_model.device_type
        effective_fieldset = asset_model.fieldset or asset_model.device_type.default_fieldset
    else:
        if not device_type:
            raise DjangoValidationError({"device_type": "未填写标准型号时设备类型不能为空"})
        effective_device_type = device_type
        effective_fieldset = device_type.default_fieldset
    warranty_text = row.get("warranty_months", "").strip()
    warranty_months = _nonnegative_integer(warranty_text, "warranty_months", "实际保修月数") if warranty_text else None

    asset_data_center_name = row.get("asset_data_center", "").strip()
    asset_data_center = resolve(("data_center", asset_data_center_name), lambda: _named_active(
        _selection(DataCenter.objects.all(), request, write=True), asset_data_center_name, "asset_data_center", "数据中心",
    ))

    status = row.get("status", "").strip() or resolve(
        ("default_status",), lambda: get_runtime_preferences().default_asset_status,
    )
    status = ASSET_STATUS_IMPORT_ALIASES.get(status, status)
    validate_asset_status_transition(None, status)

    configuration = dict(row)
    location_values = [row.get(key, "").strip() for key in ("data_center", "server_room", "rack_code", "rack_start_u", "rack_end_u")]
    if any(location_values):
        if not all(location_values):
            missing = [
                label for key, label in (
                    ("data_center", "数据中心"),
                    ("server_room", "机房"),
                    ("rack_code", "机柜编号"),
                    ("rack_start_u", "起始 U"),
                    ("rack_end_u", "结束 U"),
                ) if not row.get(key, "").strip()
            ]
            raise DjangoValidationError({"configuration": f"机柜位置未填写完整，请补充：{'、'.join(missing)}"})
        data_center = _named_location(_selection(DataCenter.objects.all(), request, write=True), row["data_center"], "data_center", "数据中心")
        room = _named_location(_selection(ServerRoom.objects.filter(data_center=data_center), request, write=True), row["server_room"], "server_room", "机房")
        rack = _named_location(_selection(Rack.objects.filter(room=room), request, write=True), row["rack_code"], "rack_code", "机柜", lookup_field="code")
        configuration.update({
            "data_center": str(data_center.pk),
            "server_room_id": str(room.pk),
            "rack_id": str(rack.pk),
            "rack_start_u": _positive_integer(row["rack_start_u"], "rack_start_u", "起始 U"),
            "rack_end_u": _positive_integer(row["rack_end_u"], "rack_end_u", "结束 U"),
        })

    configuration["purchase_date"] = _iso_date(row.get("purchase_date"), "purchase_date", "采购日期")
    configuration["maintenance_start_date"] = _iso_date(row.get("maintenance_start_date"), "maintenance_start_date", "维保开始日")
    configuration["maintenance_expiry_date"] = _iso_date(row.get("maintenance_expiry_date"), "maintenance_expiry_date", "维保到期日")
    configuration["purchase_amount"] = _decimal_text(
        row.get("purchase_amount", ""),
        "purchase_amount",
        "采购金额",
        non_negative=True,
        max_decimal_places=2,
        max_digits=14,
    )

    depreciation_values = {
        "depreciation_start_date": row.get("depreciation_start_date", "").strip(),
        "depreciation_years": row.get("depreciation_years", "").strip(),
        "residual_rate": row.get("residual_rate", "").strip(),
    }
    if any(depreciation_values.values()):
        incomplete = {
            field: "折旧配置不完整"
            for field, value in depreciation_values.items()
            if not value
        }
        if incomplete:
            raise DjangoValidationError(incomplete)
        depreciation_start_date = _iso_date(
            depreciation_values["depreciation_start_date"],
            "depreciation_start_date",
            "折旧起算日",
        )
        depreciation_years = _positive_integer(
            depreciation_values["depreciation_years"],
            "depreciation_years",
            "折旧年限",
        )
        residual_rate = _percentage_rate(
            depreciation_values["residual_rate"],
            "residual_rate",
            "残值率",
        )
        depreciation_method = "straight_line"
    else:
        depreciation_start_date = None
        depreciation_years = None
        residual_rate = None
        depreciation_method = None

    custom_values = {}
    custom_headers = [header for header in headers if header.startswith("custom__")]
    fields_by_key = resolve(("custom_fields",), lambda: {
        field.key: field
        for field in CustomField.objects.filter(key__in=[header[8:] for header in custom_headers]).prefetch_related("options")
    })
    global_field_ids = resolve(
        ("global_custom_fields",),
        lambda: set(CustomField.objects.filter(is_global=True).values_list("id", flat=True)),
    )
    allowed_field_ids = (
        resolve(
            ("fieldset", effective_fieldset.pk),
            lambda: set(effective_fieldset.items.values_list("field_id", flat=True)),
        )
        if effective_fieldset
        else set()
    ) | global_field_ids
    for header in custom_headers:
        field_key = header[8:]
        field = fields_by_key.get(field_key)
        if not field:
            raise DjangoValidationError({header: f"未知自定义字段编码“{field_key}”"})
        if not field.is_active:
            raise DjangoValidationError({header: "该自定义字段已停用，不能导入"})
        if field.pk not in allowed_field_ids:
            raise DjangoValidationError({header: f"该字段不属于资产最终解析出的字段集（设备类型：{effective_device_type.name}）"})
        raw = row.get(header, "").strip()
        if not raw:
            continue
        if field.field_type == "boolean":
            if raw.lower() in {"true", "1", "yes", "是"}:
                custom_values[field_key] = True
            elif raw.lower() in {"false", "0", "no", "否"}:
                custom_values[field_key] = False
            else:
                raise DjangoValidationError({header: "布尔值只能填写 true/false、是/否"})
        elif field.field_type == "multiselect":
            custom_values[field_key] = [
                _normalize_custom_option_value(field, value, header)
                for value in _split_values(raw)
            ]
        elif field.field_type == "select":
            custom_values[field_key] = _normalize_custom_option_value(field, raw, header)
        else:
            custom_values[field_key] = raw
        try:
            custom_values[field_key] = validate_custom_field_value(field, custom_values[field_key])
        except ValueError as exc:
            raise DjangoValidationError({header: str(exc)}) from exc

    tag_values = []
    for tag_name in _split_values(row.get("tags", "")):
        matches = list(Tag.objects.filter(name__iexact=tag_name))
        if not matches:
            raise DjangoValidationError({"tags": f"未找到标签“{tag_name}”"})
        if len(matches) > 1:
            raise DjangoValidationError({"tags": f"标签“{tag_name}”匹配到多个结果"})
        tag = matches[0]
        if not tag.is_active:
            raise DjangoValidationError({"tags": f"停用的标签“{tag_name}”不能用于新资产"})
        if tag.pk in tag_values:
            raise DjangoValidationError({"tags": "文件中同一资产不能重复指定相同标签"})
        tag_values.append(tag.pk)

    assignment = _resolve_assigned_person(row, request)
    payload = {
        "asset_no": asset_no,
        "name": asset_name,
        "owning_department": owner.pk if owner else None,
        "manufacturer": manufacturer.pk if manufacturer and not asset_model else None,
        "device_type": device_type.pk if device_type and not asset_model else None,
        "asset_model": asset_model.pk if asset_model else None,
        "asset_data_center": asset_data_center.pk if asset_data_center else None,
        "model_text": row.get("model_text", "").strip() if not asset_model else "",
        "serial_number": row.get("serial_number", "").strip() or None,
        "purpose": row.get("purpose", "").strip(),
        "status": status,
        "notes": row.get("notes", "").strip(),
        "depreciation_start_date": depreciation_start_date,
        "depreciation_years": depreciation_years,
        "residual_rate": residual_rate,
        "depreciation_method": depreciation_method,
        "configuration": configuration,
        "tags": tag_values,
        "custom_values": custom_values,
        "warranty_months": warranty_months,
    }
    if assignment is not None:
        payload["assignment"] = assignment
    return payload


def _transient_database_error(exc):
    return bool(exc.args and exc.args[0] in {1205, 1213})


def _preview_identity_keys(parsed):
    """Use the same string equality as the database's asset unique indexes."""
    keys = {
        field: dict.fromkeys(
            value for _, row in parsed.rows
            if (value := row.get(field, "").strip()) and len(value) <= max_length
        )
        for field, max_length in (
            ("asset_no", Asset._meta.get_field("asset_no").max_length),
            ("serial_number", Asset._meta.get_field("serial_number").max_length),
        )
    }
    if connection.vendor != "mysql":
        return {field: {value: value for value in values} for field, values in keys.items()}

    table = connection.ops.quote_name(Asset._meta.db_table)
    with connection.cursor() as cursor:
        cursor.execute(f"SHOW FULL COLUMNS FROM {table} WHERE Field IN ('asset_no', 'serial_number')")
        collations = {row[0]: row[2] for row in cursor.fetchall()}
        result = {}
        for field, values in keys.items():
            collation = collations[field]
            if not re.fullmatch(r"[a-zA-Z0-9]+_[a-zA-Z0-9_]+", collation):
                raise ImportFileError("无法读取资产唯一字段的排序规则")
            charset = collation.split("_", 1)[0]
            expr = f"WEIGHT_STRING(CAST(%s AS CHAR CHARACTER SET {charset}) COLLATE {collation})"
            values = list(values)
            normalized = {}
            for start in range(0, len(values), 250):
                batch = values[start:start + 250]
                cursor.execute("SELECT " + ", ".join([expr] * len(batch)), batch)
                normalized.update(zip(batch, cursor.fetchone()))
            result[field] = normalized
    return result


class ImportPreview:
    """Project successful rows into the current snapshot in workbook order."""

    def __init__(self, parsed, request):
        self.keys = _preview_identity_keys(parsed)
        self.asset_numbers = set()
        self.serial_numbers = set()
        self.addresses = set()
        self.racks = {}
        self.lookups = {}
        self.serializer = AssetWriteSerializer(context={"request": request} if request is not None else {})

    def resolve(self, key, loader):
        if key not in self.lookups:
            self.lookups[key] = loader()
        return self.lookups[key]

    def validate(self, payload):
        self.serializer.initial_data = payload
        return self.serializer.run_validation(payload)

    def asset_key(self, asset_no):
        return self.keys["asset_no"].get(asset_no, asset_no)

    def accept(self, data):
        data = dict(data)
        configuration = data.pop("configuration", {})
        assignment = data.pop("assignment", None)
        tags = data.pop("tags", [])
        custom_values = data.pop("custom_values", {})
        data.pop("discard_incompatible_custom_values", None)
        asset = Asset(**data)

        serial_key = self.keys["serial_number"][asset.serial_number] if asset.serial_number else None
        if serial_key is not None and serial_key in self.serial_numbers:
            raise DjangoValidationError({"serial_number": "文件内重复的序列号"})

        require_department(asset.owning_department_id)
        entries = validated_network_configuration(configuration, claimed_ips=self.addresses)
        placement = configuration_rack(configuration)
        if placement is None:
            require_asset_boundary(asset.asset_data_center_id, asset.owning_department_id)
        else:
            rack, start_u, end_u = placement
            require_center(rack.room.data_center_id)
            require_asset_boundary(rack.room.data_center_id, asset.owning_department_id)
            if rack.pk not in self.racks:
                self.racks[rack.pk] = (
                    list(rack.allocations.select_related("asset").only(
                        "start_u", "end_u", "asset", "asset__asset_no",
                    ).order_by("start_u", "id")),
                    active_rack_reservations(rack),
                )
            allocations, holds = self.racks[rack.pk]
            validate_rack_placement(rack, start_u, end_u, allocations=allocations, holds=holds)

        supporting_configuration(configuration)
        validate_asset_custom_values(asset, custom_values)
        if len(tags) != len({tag.pk for tag in tags}):
            raise DjangoValidationError({"tags": "文件中同一资产不能重复指定相同标签"})
        if assignment is not None:
            require_department(assignment["target_person"].department_id, write=False)

        self.asset_numbers.add(self.asset_key(asset.asset_no))
        if serial_key is not None:
            self.serial_numbers.add(serial_key)
        self.addresses.update(address for _, _, address in entries)
        if placement is not None:
            allocations.append(RackUnitAllocation(asset=asset, rack=rack, start_u=start_u, end_u=end_u))
            allocations.sort(key=lambda row: row.start_u)


def _import_row(line, row, headers, duplicate_counts, trial_assets, *, preview=None, commit_filename=None, request=None):
    asset_no = row.get("asset_no", "").strip()
    base = {
        "line": line,
        "asset_no": asset_no,
        "name": row.get("name", "").strip(),
        "device_type": row.get("device_type", "").strip(),
        "location": _location_text(row),
        "depreciation": _depreciation_preview_text(row),
        "valid": False,
        "action": "error",
        "changes": [],
        "errors": [],
    }
    if asset_no:
        duplicate = duplicate_counts[asset_no] > 1 or (
            preview is not None and preview.asset_key(asset_no) in preview.asset_numbers
        )
        existing_id = None if duplicate else Asset.all_objects.filter(asset_no=asset_no).values_list("pk", flat=True).first()
        if duplicate or existing_id is not None:
            base["action"] = "conflict"
            message = ("文件内重复的资产编号" if duplicate or existing_id in trial_assets
                       else "资产编号已存在，资产导入仅支持新增")
            base["errors"] = [{"field": "asset_no", "label": "资产编号", "message": message}]
            return base
    try:
        payload = _prepare_payload(row, headers, request, preview=preview)
        if preview is not None:
            preview.accept(preview.validate(payload))
        else:
            serializer = AssetWriteSerializer(data=payload, context={"request": request} if request is not None else {})
            serializer.is_valid(raise_exception=True)
            with transaction.atomic():
                try:
                    asset = serializer.save()
                except (DjangoValidationError, DRFValidationError) as exc:
                    # The asset writer wraps database constraint failures for interactive edits.
                    cause = exc.__cause__
                    while cause is not None and not isinstance(cause, IntegrityError):
                        cause = cause.__cause__
                    if cause is not None:
                        raise cause
                    raise
                write_audit_log(
                    request, action="create", resource_type="asset", resource_id=asset.pk,
                    after=asset_audit_snapshot(asset.pk),
                    extra={"source": "asset_import", "filename": commit_filename, "line": line},
                )
            trial_assets.add(asset.pk)
    except (OperationalError, IntegrityError):
        raise
    except Exception as exc:
        detail = getattr(exc, "detail", None) or getattr(exc, "message_dict", None) or str(exc)
        base["errors"] = _error_items(detail)
        return base
    base["valid"] = True
    base["action"] = "create"
    return base


def _import_rows(parsed, request, *, commit=False):
    duplicate_counts = Counter(row.get("asset_no", "").strip() for _, row in parsed.rows if row.get("asset_no", "").strip())
    trial_assets = set()
    preview = None if commit else ImportPreview(parsed, request)
    return [
        _import_row(
            line, row, parsed.headers, duplicate_counts, trial_assets,
            preview=preview, commit_filename=parsed.filename if commit else None, request=request,
        )
        for line, row in parsed.rows
    ]


def _preview_parsed(parsed, *, request=None):
    for attempt in range(4):
        try:
            if connection.vendor == "mysql" and not connection.in_atomic_block:
                with connection.cursor() as cursor:
                    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            with transaction.atomic():
                rows = _import_rows(parsed, request)
            return _import_review(parsed, rows)
        except OperationalError as exc:
            if not _transient_database_error(exc):
                raise
            if connection.in_atomic_block or attempt == 3:
                raise ImportFileError("数据正在被并发操作，请稍后重新预览") from exc
            time.sleep(0.02 * (attempt + 1))


def _import_review(parsed, rows):
    valid = sum(1 for row in rows if row["valid"])
    invalid = len(rows) - valid
    conflicts = sum(1 for row in rows if row["action"] == "conflict")
    return {
        "filename": parsed.filename,
        "total": len(rows),
        "valid": valid,
        "invalid": invalid,
        "summary": {"ready": valid, "conflicts": conflicts, "errors": invalid - conflicts},
        "rows": rows,
    }


class AssetImportService:
    """Coordinate parse → normalize → preview → atomic commit for new assets."""

    @classmethod
    def parse(cls, upload):
        return _parse_upload(upload)

    @classmethod
    def preview(cls, upload, request=None):
        return _preview_parsed(cls.parse(upload), request=request)

    @classmethod
    def commit(cls, upload, request):
        parsed = cls.parse(upload)
        try:
            with transaction.atomic():
                review = _import_review(parsed, _import_rows(parsed, request, commit=True))
                if review["invalid"]:
                    raise ImportValidationError(review)
                return {"created": review["valid"], "total": review["total"], "errors": []}
        except ImportValidationError:
            raise
        except (IntegrityError, OperationalError) as exc:
            if isinstance(exc, OperationalError) and not _transient_database_error(exc):
                raise
            latest = _preview_parsed(parsed, request=request)
            raise ImportValidationError(latest, concurrent=True)


def build_import_template():
    """Build the current standard template from the same field definitions used by the importer."""

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "资产导入"
    global_field_ids = list(
        CustomField.objects.filter(is_global=True, is_active=True)
        .order_by("global_sort_order", "name", "id")
        .values_list("id", flat=True)
    )
    fieldset_field_ids = list(
        CustomFieldSetItem.objects.filter(field__is_active=True)
        .order_by("fieldset__name", "sort_order", "id")
        .values_list("field_id", flat=True)
    )
    ordered_field_ids = list(dict.fromkeys([*global_field_ids, *fieldset_field_ids]))
    fields_by_id = {
        field.pk: field
        for field in CustomField.objects.filter(pk__in=ordered_field_ids, is_active=True)
    }
    active_fields = [fields_by_id[field_id] for field_id in ordered_field_ids if field_id in fields_by_id]
    headers = [key for key, _label, _required, _description in IMPORT_COLUMNS]
    headers.extend(f"custom__{field.key}" for field in active_fields)
    sheet.append(headers)
    sheet.freeze_panes = "A2"
    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in sheet[1]:
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for index, header in enumerate(headers, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(max(len(header) + 4, 14), 28)

    guide = workbook.create_sheet("填写说明")
    guide.append(["模板格式", IMPORT_TEMPLATE_FORMAT])
    guide.append(["说明", "标准字段名位于资产导入 sheet 第一行；不要修改字段名。空单元格按当前资产表单语义处理。"])
    guide.append([])
    guide.append(["字段", "显示名称", "必填", "填写说明"])
    for key, label, required, description in IMPORT_COLUMNS:
        guide.append([key, label, "是" if required else "否", description])
    for field in active_fields:
        memberships = list(field.fieldset_items.select_related("fieldset").order_by("fieldset__name", "sort_order"))
        scope = "、".join(item.fieldset.name for item in memberships) or "尚未加入字段集"
        required_scope = "、".join(item.fieldset.name for item in memberships if item.required)
        fieldset_ids = [item.fieldset_id for item in memberships]
        model_scope = list(
            AssetModel.objects.filter(is_active=True).filter(
                Q(fieldset_id__in=fieldset_ids)
                | Q(fieldset__isnull=True, device_type__default_fieldset_id__in=fieldset_ids)
            ).select_related("manufacturer").order_by("manufacturer__name", "name")[:21]
        ) if fieldset_ids else []
        model_scope_text = "、".join(
            f"{item.manufacturer.name} / {item.name}" for item in model_scope[:20]
        ) or "无启用标准型号"
        if len(model_scope) > 20:
            model_scope_text += " 等"
        standalone_scope = list(
            DeviceType.objects.filter(is_active=True, default_fieldset_id__in=fieldset_ids)
            .order_by("name").values_list("name", flat=True)
        ) if fieldset_ids else []
        standalone_scope_text = "、".join(standalone_scope) or "无"
        if field.is_global:
            scope_detail = f"全局生效（所有资产）" + (f"；字段集覆盖：{scope}" if memberships else "")
            required_column = "是（全局必填）" if field.global_required else ("按字段集" if required_scope else "否")
            custom_description = (
                f"适用范围：{scope_detail} · 类型：{field.field_type}。"
                f"{field.help_text or '按当前自定义字段选项填写。'}"
            )
        else:
            required_column = "按字段集"
            custom_description = (
                f"字段集：{scope} · 启用标准型号范围：{model_scope_text} · "
                f"无标准型号时的设备类型范围：{standalone_scope_text} · 类型：{field.field_type}。"
                f"{field.help_text or '按当前自定义字段选项填写。'}"
            )
        if field.field_type in {"select", "multiselect"}:
            custom_description += " 单选/多选可填写启用选项的 value 或唯一显示名称；多选用英文分号、中文分号或逗号分隔，重复或停用选项不接受。"
        if required_scope:
            custom_description += f" 在以下字段集中必填：{required_scope}。"
        guide.append([f"custom__{field.key}", field.name, required_column, custom_description])
    guide.append([])
    guide.append(["状态合法值", "可填 in_stock、in_use、idle，或对应显示值：在库、在用、闲置；已报废必须通过资产报废操作，维修中仍只能由故障流程设置。"])
    guide.append(["日期格式", "Excel 日期单元格或 YYYY-MM-DD；不接受模糊日期。"])
    guide.append(["机柜位置", "数据中心 + 机房 + 机柜编号 + 起始 U + 结束 U 必须同时填写；位置按真实层级匹配并复用现有 U 位冲突校验。"])
    guide.append(["标签", "多个标签用英文分号、中文分号或逗号分隔；不存在或停用标签会阻止整批导入。"])
    guide.append(["资产台账导出", "导出文件是阅读型台账，不能直接上传；请使用本模板的标准字段名。引用导出值时，已上架资产的数据中心填入 data_center，未上架资产填入 asset_data_center；资产编号、序列号和网络地址仍需使用新的唯一值。"])
    guide.append(["导入策略", "只新增资产；已存在资产编号、文件内重复编号或任意校验错误都会阻止确认。"])
    guide.freeze_panes = "A5"
    guide.column_dimensions["A"].width = 24
    guide.column_dimensions["B"].width = 24
    guide.column_dimensions["C"].width = 12
    guide.column_dimensions["D"].width = 100
    for cell in guide[4]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="D9EAF7")
    return workbook
