import asyncio
from collections.abc import Generator

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from backend.db.base import Base, get_session, make_engine
from backend.main import create_app


@pytest.fixture
def db_session() -> Generator[Session]:
    engine = make_engine("sqlite://")
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    with testing_session() as session:
        yield session
    Base.metadata.drop_all(bind=engine)


class ApiClient:
    def __init__(self, application):
        self.application = application

    async def _request(self, method: str, url: str, **kwargs):
        transport = httpx.ASGITransport(app=self.application)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            return await client.request(method, url, **kwargs)

    def get(self, url: str, **kwargs):
        return asyncio.run(self._request("GET", url, **kwargs))

    def post(self, url: str, **kwargs):
        return asyncio.run(self._request("POST", url, **kwargs))


@pytest.fixture
def client(db_session: Session) -> Generator[ApiClient]:
    application = create_app()

    async def override_session():
        yield db_session

    application.dependency_overrides[get_session] = override_session
    yield ApiClient(application)
    application.dependency_overrides.clear()
