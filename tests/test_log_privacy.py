import httpx
import pytest

from ontology.service import OntologyService

MARKER = "fake-secret-for-output-check"


@pytest.mark.parametrize("problem", ["network", "status", "payload"])
async def test_queue_error_privacy(queue, monkeypatch, capsys, problem):
    async def failed(*args):
        if problem == "network":
            raise httpx.ConnectError(MARKER)
        if problem == "status":
            raise httpx.HTTPStatusError(
                MARKER, request=httpx.Request("POST", "https://example.invalid"),
                response=httpx.Response(503),
            )
        return {"status": "unknown", "details": MARKER}

    monkeypatch.setattr("ingestion.post", failed)
    queue.record("111111", "100")
    await queue.flush()
    captured = capsys.readouterr()
    assert "retry" in captured.out
    assert MARKER not in captured.out + captured.err
    assert queue.get_queue_statistics()["total_unsubmitted_messages"] == 1


async def test_sync_log_privacy(tmp_path, monkeypatch, caplog):
    service = OntologyService(db_path=tmp_path / "test.db", interval=1)

    def fail():
        raise RuntimeError(MARKER)

    monkeypatch.setattr(service.synchronizer, "synchronize", fail)
    with pytest.raises(RuntimeError):
        await service.synchronize()
    assert "synchronization failed" in caplog.text.lower()
    assert MARKER not in caplog.text
    assert MARKER not in str(service.get_status())


def test_body_validation_privacy(api_client, ingestion_headers):
    response = api_client.post(
        "/events", headers=ingestion_headers,
        json={"source": MARKER, "event_type": "server_population", "value": 1},
    )
    assert response.status_code == 422
    assert MARKER not in response.text


def test_query_validation_privacy(api_client, local_headers):
    response = api_client.get(
        "/discord/activity/111111", params={"period": MARKER}, headers=local_headers
    )
    assert response.status_code == 422
    assert MARKER not in response.text
