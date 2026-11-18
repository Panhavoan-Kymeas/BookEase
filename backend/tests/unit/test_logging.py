import json
import logging
import sys

from app.core.logging import JsonFormatter, request_id_ctx


def _record(msg: str = "something.happened", **extra: object) -> logging.LogRecord:
    record = logging.makeLogRecord({"name": "test", "levelname": "INFO", "msg": msg})
    record.__dict__.update(extra)
    return record


def test_formats_as_json_with_extra_fields():
    output = json.loads(JsonFormatter().format(_record(appointment_id="abc", status=201)))
    assert output["message"] == "something.happened"
    assert output["level"] == "INFO"
    assert output["appointment_id"] == "abc"
    assert output["status"] == 201
    assert "timestamp" in output


def test_includes_request_id_from_context():
    token = request_id_ctx.set("req-123")
    try:
        output = json.loads(JsonFormatter().format(_record()))
    finally:
        request_id_ctx.reset(token)
    assert output["request_id"] == "req-123"


def test_includes_exception_traceback():
    try:
        raise ValueError("boom")
    except ValueError:
        record = _record()
        record.exc_info = sys.exc_info()
    output = json.loads(JsonFormatter().format(record))
    assert "ValueError: boom" in output["exception"]
