"""Who may do what: Core organisation roles plus Tavan's two product roles.

Role labels of the spec (§3, §6): ``org:admin`` (Core owner/admin), ``org:recruiter`` (Core
recruiter; admins are recruiters too), ``org:hiring_manager`` (reads results when the
organisation's ``results_visible_to`` lists the role), ``org:author`` and ``org:reviewer``
(Tavan's product roles that the admin gives to members; admins hold both) and ``ops`` (Tavan's own
staff: the ``tavan.ops`` scope, which Core only issues to staff).
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tavan_api.deps import PlatformDep, TenantDB
from tavan_api.errors import Problem
from tavan_api.models.hiring import OrgMemberRole, OrgSettings
from tavan_api.security import CurrentPrincipal, Principal, acts_as_person

CORE_ROLES = ("owner", "admin", "recruiter", "hiring_manager", "interviewer", "viewer", "member")
OPS_SCOPE = "tavan.ops"


@dataclass(frozen=True, slots=True)
class Access:
    principal: Principal
    roles: frozenset[str]  # Core relations on the active organisation
    product_roles: frozenset[str]  # author | reviewer
    results_visible_to: frozenset[str]

    @property
    def user_id(self) -> str:
        return self.principal.sub

    @property
    def tenant_id(self) -> str:
        return self.principal.org_id or ""

    @property
    def is_admin(self) -> bool:
        return bool({"owner", "admin"} & self.roles)

    @property
    def is_service(self) -> bool:
        """An ATS, Kadr, Niroo or Fori acting for the organisation with a service token."""
        return self.principal.kind == "service"

    @property
    def is_ops(self) -> bool:
        return OPS_SCOPE in self.principal.scopes

    def can(self, label: str) -> bool:
        if self.is_service:
            return label in {"recruiter", "hiring_manager", "results"}
        admin = self.is_admin
        match label:
            case "admin":
                return admin
            case "recruiter":
                return admin or "recruiter" in self.roles
            case "results":
                return (
                    admin or "recruiter" in self.roles or bool(self.roles & self.results_visible_to)
                )
            case "hiring_manager":
                return admin or bool({"recruiter", "hiring_manager"} & self.roles)
            case "author":
                return admin or "author" in self.product_roles
            case "reviewer":
                return admin or "reviewer" in self.product_roles
            case "member":
                return "member" in self.roles or admin
            case _:
                return False

    def require(self, label: str) -> None:
        if not self.can(label):
            raise Problem(403, "forbidden", "Not allowed", required_role=f"org:{label}")


async def core_roles(platform: PlatformDep, principal: Principal) -> set[str]:
    if principal.org_id is None:
        raise Problem(400, "org-required", "Organization header required")
    held: set[str] = set()
    for role in CORE_ROLES:
        if await platform.authz_check(
            subject=principal.subject, relation=role, object=f"org:{principal.org_id}"
        ):
            held.add(role)
    return held


async def load_access(session: AsyncSession, principal: Principal, roles: set[str]) -> Access:
    rows = (
        await session.scalars(
            select(OrgMemberRole.role).where(OrgMemberRole.user_id == principal.sub)
        )
    ).all()
    settings = await session.get(OrgSettings, principal.org_id)
    visible = frozenset(
        settings.results_visible_to if settings else ["recruiter", "hiring_manager"]
    )
    return Access(principal, frozenset(roles), frozenset(rows), visible)


def access(
    scope: str,
    label: str = "member",
    *,
    human: bool = False,
    service: bool = False,
    any_label: tuple[str, ...] = (),
) -> Callable[..., Awaitable[Access]]:
    """Dependency: the token has ``scope`` and the caller holds ``label`` (or one of ``any_label``)
    in the active organisation; ``human`` refuses agents; ``service`` also admits service tokens
    (an ATS with the organisation's API key, Kadr, Niroo, Fori) for that one endpoint."""

    async def dependency(
        request: Request, principal: CurrentPrincipal, platform: PlatformDep, session: TenantDB
    ) -> Access:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if human and not acts_as_person(principal):
            raise Problem(
                403, "human-action-required", "A person must do this", requires_human=True
            )
        if principal.org_id is None:
            raise Problem(400, "org-required", "Organization header required")
        if principal.kind == "service":
            if not service:
                raise Problem(403, "forbidden", "Not allowed for service tokens")
            if scope == "tavan.sandbox:write":
                if (
                    principal.client_id != "sohbat-api"
                    or principal.sub != "sohbat-api"
                    or principal.product != "sohbat"
                    or not await platform.partner_installed(principal.org_id, "sohbat")
                ):
                    raise Problem(403, "forbidden", "A connected Sohbat room is required")
            elif not await platform.authz_check(
                subject=principal.subject, relation="member", object=f"org:{principal.org_id}"
            ):
                raise Problem(403, "forbidden", "Not allowed")
            result = Access(principal, frozenset({"service"}), frozenset(), frozenset())
        else:
            roles = await core_roles(platform, principal)
            result = await load_access(session, principal, roles)
            labels = any_label or (label,)
            if not any(result.can(item) for item in labels):
                raise Problem(
                    403,
                    "forbidden",
                    "Not allowed",
                    required_role=[f"org:{item}" for item in labels],
                )
        request.state.access = result
        return result

    return dependency
