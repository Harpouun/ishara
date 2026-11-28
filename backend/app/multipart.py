"""In-memory multipart/form-data parsing for /asr.

Starlette's form parser spools file parts above 1 MB to a temporary file. Audio must never touch
disk, so the body (already capped by BodyLimitMiddleware) is parsed here entirely in memory.
"""

from __future__ import annotations

from python_multipart.multipart import MultipartParser, parse_options_header

from app.errors import ApiError, ErrorCode

MAX_PARTS = 4
MULTIPART_TYPE = b"multipart/form-data"


def parse_form(content_type: str, body: bytes) -> dict[str, bytes]:
    """Return {field name: raw bytes}. Rejects malformed bodies and repeated fields."""
    media_type, options = parse_options_header(content_type)
    boundary = options.get(b"boundary")
    if media_type != MULTIPART_TYPE or not boundary:
        raise ApiError(
            ErrorCode.VALIDATION_ERROR, "Send the audio as multipart/form-data.", reason="not_form"
        )

    fields: dict[str, bytes] = {}
    current_name: list[bytes] = []
    current_data: list[bytes] = []
    header_field: list[bytes] = []
    header_value: list[bytes] = []
    headers: dict[bytes, bytes] = {}

    def on_part_begin() -> None:
        current_name.clear()
        current_data.clear()
        headers.clear()

    def on_header_field(data: bytes, start: int, end: int) -> None:
        header_field.append(data[start:end])

    def on_header_value(data: bytes, start: int, end: int) -> None:
        header_value.append(data[start:end])

    def on_header_end() -> None:
        headers[b"".join(header_field).lower()] = b"".join(header_value)
        header_field.clear()
        header_value.clear()

    def on_headers_finished() -> None:
        _, disposition = parse_options_header(headers.get(b"content-disposition", b""))
        name = disposition.get(b"name")
        if name:
            current_name.append(name)

    def on_part_data(data: bytes, start: int, end: int) -> None:
        current_data.append(data[start:end])

    def on_part_end() -> None:
        if not current_name:
            raise ApiError(ErrorCode.VALIDATION_ERROR, reason="unnamed_part")
        name = current_name[0].decode("utf-8", errors="replace")
        if name in fields or len(fields) >= MAX_PARTS:
            raise ApiError(ErrorCode.VALIDATION_ERROR, reason="repeated_part")
        fields[name] = b"".join(current_data)

    parser = MultipartParser(
        boundary,
        {
            "on_part_begin": on_part_begin,
            "on_header_field": on_header_field,
            "on_header_value": on_header_value,
            "on_header_end": on_header_end,
            "on_headers_finished": on_headers_finished,
            "on_part_data": on_part_data,
            "on_part_end": on_part_end,
        },
    )
    try:
        parser.write(body)
        parser.finalize()
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError(
            ErrorCode.VALIDATION_ERROR, "The form data is malformed.", reason="bad_multipart"
        ) from exc
    return fields
