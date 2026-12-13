from dataclasses import dataclass

from fastapi import Header, HTTPException

from . import config
from . import supabase_gateway


@dataclass(frozen=True)
class Principal:
    user_id: str
    access_token: str | None


async def current_principal(authorization: str | None = Header(default=None)) -> Principal:
    error = config.configuration_error()
    if error:
        raise HTTPException(status_code=503, detail=error)
    if config.STORAGE_MODE == "local-development":
        return Principal(user_id="local-development-user", access_token=None)
    if not authorization:
        raise HTTPException(status_code=401, detail="Sign in to access this case.")
    scheme, separator, token = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="A valid Supabase bearer token is required.")
    user = await supabase_gateway.verify_access_token(token.strip())
    return Principal(user_id=user["id"], access_token=token.strip())
