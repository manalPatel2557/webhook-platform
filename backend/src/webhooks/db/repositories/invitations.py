"""Invitations and member management (FR-AUTH-04). Tokens are stored as SHA-256 hashes only."""

import builtins
from datetime import datetime
from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from webhooks.domain.accounts import Invitation, Member


class SqlInvitationRepository:
    def __init__(self, conn: AsyncConnection) -> None:
        self._conn = conn

    async def add(self, invitation: Invitation, token_hash: bytes, invited_by: str) -> None:
        await self._conn.execute(
            text(
                "INSERT INTO invitations (tenant_id, id, email, role, token_hash, invited_by,"
                " expires_at) VALUES (current_setting('app.tenant_id'), :id, :email, :role,"
                " :hash, :by, :expires)"
            ),
            {
                "id": invitation.id,
                "email": invitation.email,
                "role": invitation.role,
                "hash": token_hash,
                "by": invited_by,
                "expires": invitation.expires_at,
            },
        )

    async def list_open(self, now: datetime) -> builtins.list[Invitation]:
        result = await self._conn.execute(
            text(
                "SELECT tenant_id, id, email, role, expires_at, accepted_at, revoked_at"
                " FROM invitations WHERE accepted_at IS NULL AND revoked_at IS NULL"
                " AND expires_at > :now ORDER BY created_at DESC, id DESC LIMIT 100"
            ),
            {"now": now},
        )
        return [_invitation(row) for row in result]

    async def lookup(self, token_hash: bytes) -> Invitation | None:
        row = (
            await self._conn.execute(
                text(
                    "SELECT tenant_id, id, email, role, expires_at, accepted_at, revoked_at"
                    " FROM lookup.lookup_invitation(:h)"
                ),
                {"h": token_hash},
            )
        ).first()
        return _invitation(row) if row else None

    async def accept(self, invitation_id: str) -> bool:
        """Single use: only an invitation not yet accepted or revoked is taken."""
        result = await self._conn.execute(
            text(
                "UPDATE invitations SET accepted_at = now() WHERE id = :id"
                " AND accepted_at IS NULL AND revoked_at IS NULL AND expires_at > now()"
            ),
            {"id": invitation_id},
        )
        return result.rowcount == 1

    async def revoke(self, invitation_id: str) -> bool:
        result = await self._conn.execute(
            text(
                "UPDATE invitations SET revoked_at = now() WHERE id = :id"
                " AND accepted_at IS NULL AND revoked_at IS NULL"
            ),
            {"id": invitation_id},
        )
        return result.rowcount == 1

    async def members(self) -> builtins.list[Member]:
        result = await self._conn.execute(
            text(
                "SELECT m.user_id, u.email, m.role FROM memberships m"
                " JOIN users u ON u.id = m.user_id"
                " WHERE m.tenant_id = current_setting('app.tenant_id')"  # not own_memberships
                " ORDER BY m.created_at, m.user_id"
            )
        )
        return [Member(row.user_id, row.email, row.role) for row in result]

    async def lock_members(self) -> dict[str, str]:
        """Every member's role, locked, so two changes cannot both remove the last owner."""
        result = await self._conn.execute(
            text(
                "SELECT user_id, role FROM memberships"
                " WHERE tenant_id = current_setting('app.tenant_id') FOR UPDATE"
            )
        )
        return {row.user_id: row.role for row in result}

    async def set_role(self, user_id: str, role: str) -> None:
        await self._conn.execute(
            text(
                "UPDATE memberships SET role = :role"
                " WHERE tenant_id = current_setting('app.tenant_id') AND user_id = :u"
            ),
            {"u": user_id, "role": role},
        )

    async def remove(self, user_id: str) -> None:
        await self._conn.execute(
            text(
                "DELETE FROM memberships"
                " WHERE tenant_id = current_setting('app.tenant_id') AND user_id = :u"
            ),
            {"u": user_id},
        )


def _invitation(row: Row[Any]) -> Invitation:
    return Invitation(
        row.tenant_id, row.id, row.email, row.role, row.expires_at, row.accepted_at, row.revoked_at
    )
