from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.requests import HTTPConnection

from app.api.hub import RunHub
from app.core.config import Settings, get_settings
from app.engine.browser import BrowserManager
from app.engine.healer import Healer


def get_hub(conn: HTTPConnection) -> RunHub:
    return conn.app.state.hub


def get_browser(conn: HTTPConnection) -> BrowserManager:
    return conn.app.state.browser


def get_healer(conn: HTTPConnection) -> Healer:
    return conn.app.state.healer


def get_session_factory(conn: HTTPConnection) -> async_sessionmaker[AsyncSession]:
    return conn.app.state.session_factory


async def get_db(conn: HTTPConnection) -> AsyncIterator[AsyncSession]:
    async with conn.app.state.session_factory() as session:
        yield session


HubDep = Annotated[RunHub, Depends(get_hub)]
BrowserDep = Annotated[BrowserManager, Depends(get_browser)]
HealerDep = Annotated[Healer, Depends(get_healer)]
FactoryDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
DbDep = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
