import asyncio

import pytest

from ontology.service import OntologyService


@pytest.mark.asyncio
async def test_lifespan_creates_service(
    test_db,
    monkeypatch
):

    import api

    monkeypatch.setattr(
        api,
        "DB_PATH",
        test_db
    )

    async def idle_maintenance():

        await asyncio.Event().wait()

    monkeypatch.setattr(
        api,
        "maintenance_loop",
        idle_maintenance
    )

    async with api.lifespan(api.app):

        service = api.app.state.ontology_service

        assert isinstance(
            service,
            OntologyService
        )

        assert service.db_path == test_db


@pytest.mark.asyncio
async def test_lifespan_starts_synchronization(
    test_db,
    monkeypatch
):

    import api

    monkeypatch.setattr(
        api,
        "DB_PATH",
        test_db
    )

    started = asyncio.Event()

    async def fake_run(self):

        started.set()

        await asyncio.Event().wait()

    async def idle_maintenance():

        await asyncio.Event().wait()

    monkeypatch.setattr(
        OntologyService,
        "run",
        fake_run
    )

    monkeypatch.setattr(
        api,
        "maintenance_loop",
        idle_maintenance
    )

    async with api.lifespan(api.app):

        await asyncio.wait_for(
            started.wait(),
            timeout=2
        )

        assert started.is_set()


@pytest.mark.asyncio
async def test_lifespan_stops_synchronization(
    test_db,
    monkeypatch
):

    import api

    monkeypatch.setattr(
        api,
        "DB_PATH",
        test_db
    )

    started = asyncio.Event()
    stopped = asyncio.Event()

    async def fake_run(self):

        started.set()

        try:

            await asyncio.Event().wait()

        finally:

            stopped.set()

    async def idle_maintenance():

        await asyncio.Event().wait()

    monkeypatch.setattr(
        OntologyService,
        "run",
        fake_run
    )

    monkeypatch.setattr(
        api,
        "maintenance_loop",
        idle_maintenance
    )

    async with api.lifespan(api.app):

        await asyncio.wait_for(
            started.wait(),
            timeout=2
        )

    assert stopped.is_set()


@pytest.mark.asyncio
async def test_lifespan_preserves_maintenance(
    test_db,
    monkeypatch
):

    import api

    monkeypatch.setattr(
        api,
        "DB_PATH",
        test_db
    )

    started = asyncio.Event()

    async def fake_maintenance():

        started.set()

        await asyncio.Event().wait()

    async def idle_synchronization(self):

        await asyncio.Event().wait()

    monkeypatch.setattr(
        api,
        "maintenance_loop",
        fake_maintenance
    )

    monkeypatch.setattr(
        OntologyService,
        "run",
        idle_synchronization
    )

    async with api.lifespan(api.app):

        await asyncio.wait_for(
            started.wait(),
            timeout=2
        )

        assert started.is_set()

@pytest.mark.asyncio
async def test_lifespan_creates_query_engine(
    test_db,
    monkeypatch
):

    import asyncio
    import api

    from ontology.query import OntologyQueryEngine

    async def idle_maintenance():

        await asyncio.Event().wait()

    async def idle_synchronization(self):

        await asyncio.Event().wait()

    monkeypatch.setattr(
        api,
        "DB_PATH",
        test_db
    )

    monkeypatch.setattr(
        api,
        "maintenance_loop",
        idle_maintenance
    )

    monkeypatch.setattr(
        api.OntologyService,
        "run",
        idle_synchronization
    )

    async with api.lifespan(api.app):

        engine = api.app.state.ontology_query_engine

        assert isinstance(
            engine,
            OntologyQueryEngine
        )

        assert engine.db_path == test_db
