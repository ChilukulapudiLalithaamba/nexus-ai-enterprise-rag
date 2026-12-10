"""Password hashing, JWT validation and RBAC unit tests."""

from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

import jwt as pyjwt
import pytest
from nexus_common.enums import Permission, Role
from nexus_common.exceptions import AuthenticationError, ConfigurationError, PermissionDeniedError
from nexus_common.ids import new_uuid
from nexus_security.jwt import JwtService
from nexus_security.passwords import (
    PasswordHasher,
    hash_password,
    password_needs_rehash,
    validate_password_strength,
    verify_password,
)
from nexus_security.permissions import has_permission, permissions_for, require_permission

SECRET = "unit-test-secret-key-at-least-32-characters-long"


def test_password_hash_is_salted_and_never_plaintext() -> None:
    first = hash_password("NexusTestPass1")
    second = hash_password("NexusTestPass1")
    assert "NexusTestPass1" not in first
    assert first != second, "each hash must use a fresh salt"
    assert first.startswith("$argon2id$")


def test_password_verification() -> None:
    stored = hash_password("NexusTestPass1")
    assert verify_password("NexusTestPass1", stored) is True
    assert verify_password("WrongPassword1", stored) is False
    assert verify_password("", stored) is False
    assert verify_password("NexusTestPass1", "not-a-hash") is False


def test_fresh_hash_does_not_need_rehash_and_custom_cost_is_respected() -> None:
    stored = PasswordHasher(time_cost=1, memory_cost=8 * 1024).hash("NexusTestPass1")
    assert password_needs_rehash(hash_password("NexusTestPass1")) is False
    assert password_needs_rehash(stored) is True, "cheaper parameters must be upgraded"


@pytest.mark.parametrize(
    ("password", "expected_fragment"),
    [
        ("short1A", "at least 12 characters"),
        ("alllowercase123", "uppercase letter"),
        ("ALLUPPERCASE123", "lowercase letter"),
        ("NoDigitsHereAtAll", "digit"),
        ("password", "at least 12 characters"),
        ("Password12345", "commonly used password"),
    ],
)
def test_password_policy_rejections(password: str, expected_fragment: str) -> None:
    with pytest.raises(Exception) as error:
        validate_password_strength(password)
    assert expected_fragment in " ".join(error.value.details["problems"]), error.value.details


def test_password_policy_rejects_email_local_part() -> None:
    with pytest.raises(Exception) as error:
        validate_password_strength("LalithaNexus1", email="lalithanexus1@nexuslabs.io")
    assert any("email" in problem for problem in error.value.details["problems"])


def test_jwt_round_trip_carries_tenant_claims() -> None:
    service = JwtService(SECRET)
    user_id, org_id, workspace_id = new_uuid(), new_uuid(), new_uuid()
    issued = service.create_access_token(
        subject=user_id,
        organization_id=org_id,
        workspace_id=workspace_id,
        role=Role.MEMBER.value,
        scopes=(Permission.DOCUMENT_READ.value,),
    )
    payload = service.decode_access_token(issued.token)
    assert payload.subject == user_id
    assert payload.organization_id == org_id
    assert payload.workspace_id == workspace_id
    assert payload.role == "member"
    assert Permission.DOCUMENT_READ.value in payload.scopes
    assert issued.expires_in == 15 * 60


def test_refresh_token_cannot_be_used_as_access_token() -> None:
    service = JwtService(SECRET)
    refresh = service.create_refresh_token(subject=uuid4())
    with pytest.raises(AuthenticationError) as error:
        service.decode_access_token(refresh.token)
    assert error.value.code == "token_type_mismatch"


def test_expired_token_is_rejected() -> None:
    service = JwtService(SECRET, access_ttl_minutes=1)
    issued = service.create_access_token(subject=uuid4(), ttl=timedelta(seconds=-10))
    with pytest.raises(AuthenticationError) as error:
        service.decode_access_token(issued.token)
    assert error.value.code == "token_expired"


def test_tampered_and_unsigned_tokens_are_rejected() -> None:
    service = JwtService(SECRET)
    issued = service.create_access_token(subject=uuid4())
    tampered = issued.token[:-3] + "abc"
    with pytest.raises(AuthenticationError):
        service.decode_access_token(tampered)

    unsigned = pyjwt.encode({"sub": str(uuid4()), "typ": "access"}, key="", algorithm="none")
    with pytest.raises(AuthenticationError):
        service.decode_access_token(unsigned)


def test_wrong_audience_is_rejected() -> None:
    issuer = JwtService(SECRET, audience="audience-a")
    verifier = JwtService(SECRET, audience="audience-b")
    token = issuer.create_access_token(subject=uuid4()).token
    with pytest.raises(AuthenticationError) as error:
        verifier.decode_access_token(token)
    assert error.value.code == "token_invalid"


def test_short_secret_and_bad_algorithm_are_configuration_errors() -> None:
    with pytest.raises(ConfigurationError):
        JwtService("too-short")
    with pytest.raises(ConfigurationError):
        JwtService(SECRET, algorithm="none")


def test_role_permission_matrix() -> None:
    assert has_permission(Role.SUPER_ADMIN, Permission.SYSTEM_ADMIN)
    assert has_permission(Role.ORG_ADMIN, Permission.ORG_MANAGE_MEMBERS)
    assert not has_permission(Role.ORG_ADMIN, Permission.SYSTEM_ADMIN)
    assert has_permission(Role.WORKSPACE_ADMIN, Permission.DOCUMENT_DELETE)
    assert has_permission(Role.MEMBER, Permission.DOCUMENT_CREATE)
    assert not has_permission(Role.MEMBER, Permission.DOCUMENT_DELETE)
    assert has_permission(Role.VIEWER, Permission.DOCUMENT_READ)
    assert not has_permission(Role.VIEWER, Permission.DOCUMENT_CREATE)
    # A viewer can ask questions, so the conversation they just created must be
    # readable. Checked against the chat API contract (list/read conversations).
    assert has_permission(Role.VIEWER, Permission.CHAT_READ)
    assert permissions_for(Role.SUPER_ADMIN) == frozenset(Permission)


def test_require_permission_raises_with_details() -> None:
    with pytest.raises(PermissionDeniedError) as error:
        require_permission(Role.VIEWER, Permission.DOCUMENT_DELETE)
    assert error.value.status_code == 403
    assert error.value.details["required_permission"] == "document:delete"


def test_role_rank_is_ordered() -> None:
    ranks = [role.rank for role in Role]
    assert ranks == sorted(ranks, reverse=True)
