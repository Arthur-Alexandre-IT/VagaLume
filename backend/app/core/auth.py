"""Autenticação da API por token estático (v1 single-user).

Com API_TOKEN definido no ambiente, as rotas protegidas exigem o header
"Authorization: Bearer <token>". Sem API_TOKEN a API fica aberta — aceitável
só em localhost; o startup loga um aviso nesse caso.
"""

import secrets

from fastapi import Header, HTTPException, status

from app.core.config import get_settings


def auth_enabled() -> bool:
    return bool(get_settings().api_token.strip())


async def require_token(authorization: str | None = Header(default=None)) -> None:
    expected = get_settings().api_token.strip()
    if not expected:
        return
    scheme, _, provided = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(provided.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de acesso inválido ou ausente",
            headers={"WWW-Authenticate": "Bearer"},
        )
