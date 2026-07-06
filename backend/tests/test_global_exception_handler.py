import logging

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app import global_exception_handler


def test_global_exception_handler_logs_stack_trace_and_keeps_generic_response(caplog, monkeypatch):
    monkeypatch.delenv("DEBUG", raising=False)

    app = FastAPI()
    app.add_exception_handler(Exception, global_exception_handler)

    @app.get("/boom")
    async def boom():
        raise RuntimeError("operator-only failure detail")

    caplog.set_level(logging.ERROR, logger="aa.startup")
    response = TestClient(app, raise_server_exceptions=False).get("/boom")

    assert response.status_code == 500
    assert response.json() == {
        "error": "Internal server error",
        "detail": "An error occurred",
    }

    records = [
        record
        for record in caplog.records
        if record.name == "aa.startup"
        and "Unhandled backend exception method=GET path=/boom" in record.getMessage()
    ]
    assert records
    assert records[0].exc_info is not None
    assert records[0].exc_info[0] is RuntimeError
    assert "operator-only failure detail" in caplog.text
