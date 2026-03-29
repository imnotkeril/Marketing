from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.core.config import get_settings


async def optional_api_key(x_api_key: str | None = Header(None, alias="X-API-Key")) -> None:
    settings = get_settings()
    if settings.apex_api_key and x_api_key != settings.apex_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")


ApiKeyDep = Annotated[None, Depends(optional_api_key)]
