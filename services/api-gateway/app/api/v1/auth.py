"""Authentication endpoints (v1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status
from identity_service.application.service import (
    to_organization_read,
    to_user_read,
    to_workspace_read,
)
from nexus_common.responses import ApiResponse
from nexus_contracts.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutRequest,
    MeResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    TokenPair,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import (
    ClientMeta,
    get_client_meta,
    get_container,
    get_optional_tenant,
    get_tenant,
)
from app.core.errors import envelope

router = APIRouter(prefix="/auth", tags=["identity"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[RegisterResponse],
    summary="Create an account, an organization and a default workspace",
)
async def register(
    payload: RegisterRequest,
    client: ClientMeta = Depends(get_client_meta),
    container: Container = Depends(get_container),
) -> dict:
    session = await container.identity.register(
        payload, user_agent=client.user_agent, ip_address=client.ip_address
    )
    return envelope(
        RegisterResponse(
            user=to_user_read(session.user),
            organization=to_organization_read(session.organization),
            workspace=to_workspace_read(session.workspace) if session.workspace else None,
            tokens=session.tokens,
        )
    )


@router.post(
    "/login",
    response_model=ApiResponse[TokenPair],
    summary="Exchange credentials for an access and refresh token",
)
async def login(
    payload: LoginRequest,
    client: ClientMeta = Depends(get_client_meta),
    container: Container = Depends(get_container),
) -> dict:
    session = await container.identity.login(
        payload, user_agent=client.user_agent, ip_address=client.ip_address
    )
    return envelope(session.tokens)


@router.post(
    "/refresh",
    response_model=ApiResponse[TokenPair],
    summary="Rotate a refresh token into a new token pair",
)
async def refresh(
    payload: RefreshRequest,
    client: ClientMeta = Depends(get_client_meta),
    container: Container = Depends(get_container),
) -> dict:
    tokens = await container.identity.refresh(
        payload.refresh_token, user_agent=client.user_agent, ip_address=client.ip_address
    )
    return envelope(tokens)


@router.post(
    "/logout",
    response_model=ApiResponse[dict],
    summary="Revoke a refresh token (or every session of the caller)",
)
async def logout(
    payload: LogoutRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext | None = Depends(get_optional_tenant),
) -> dict:
    revoked = await container.identity.logout(
        refresh_token=payload.refresh_token, tenant=tenant
    )
    return envelope({"revoked_tokens": revoked})


@router.get(
    "/me",
    response_model=ApiResponse[MeResponse],
    summary="Current user, organization, workspace, role and permissions",
)
async def me(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.identity.me(tenant))


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change the password and revoke all sessions",
)
async def change_password(
    payload: ChangePasswordRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> Response:
    await container.identity.change_password(
        tenant,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/logout-all",
    response_model=ApiResponse[dict],
    summary="Revoke every session of the caller",
)
async def logout_all(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    revoked = await container.identity.logout_all(tenant)
    return envelope({"revoked_tokens": revoked})


@router.post(
    "/forgot-password",
    response_model=ApiResponse[ForgotPasswordResponse],
    summary="Request a password reset token",
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    client: ClientMeta = Depends(get_client_meta),
    container: Container = Depends(get_container),
) -> dict:
    reset_token = await container.identity.forgot_password(
        payload.email, user_agent=client.user_agent, ip_address=client.ip_address
    )
    return envelope(
        ForgotPasswordResponse(
            message="If an account exists for this email, a reset token has been issued.",
            reset_token=reset_token,
            token=reset_token,
            expires_in=30 * 60 if reset_token else None,
        )
    )


@router.post(
    "/reset-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Reset a password using a reset token",
)
async def reset_password(
    payload: ResetPasswordRequest,
    container: Container = Depends(get_container),
) -> Response:
    reset_token = payload.token or payload.reset_token
    if reset_token is None:
        raise ValueError("A reset token is required.")
    await container.identity.reset_password(reset_token, payload.new_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
