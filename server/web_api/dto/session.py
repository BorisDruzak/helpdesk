from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class WebSessionCapabilities(BaseModel):
    model_config = ConfigDict(extra="forbid")

    self_registration_enabled: bool
    sso_enabled: bool = False
    inventory_invitation_enabled: bool | None = None
    vk_teams_enabled: bool | None = None
    mail_recovery_enabled: bool | None = None
    ticket_email_login_consent_required: bool | None = None


class WebSessionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_login: str
    actor_role: str
    auth_type: str
    login_method: Literal["password", "oidc", "vk_teams"] = "password"
    worktime_portal_url: str | None = None
    worktime_handoff_enabled: bool = False
    vk_teams_enabled: bool = False
    default_workspace: str | None = None
    available_workspaces: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    permissions_version: str = ""


class WebSessionLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    login: str
    password: str
    expected_role: str | None = None
    ticket_email_consent: bool = Field(default=False, strict=True)


class WebSessionRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    login: str
    password: str
    password_repeat: str
    request_id: UUID | None = None
    email: str | None = Field(default=None, max_length=254)
    email_code: str | None = Field(default=None, max_length=32)


class WebSessionRegisterPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_login: str
    actor_role: str
    next_path: str


class WebRequesterRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    inventory_invite_code: str | None = Field(default=None, min_length=43, max_length=43)
    inventory_employee_selected: bool = Field(default=False, strict=True)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    patronymic: str = Field(default="", max_length=100)
    department_id: str = Field(min_length=1, max_length=80)
    phone: str = Field(default="", max_length=80)
    internal_extension: str = Field(default="", max_length=80)
    position: str = Field(default="", max_length=160)
    workplace_label: str = Field(default="", max_length=160)
    preferred_contact_method: str = Field(default="", max_length=80)
    email: str | None = Field(default=None, max_length=254)
    email_code: str | None = Field(default=None, max_length=32)
    email_notifications: bool = False
    custom_fields: dict[str, str | bool | int | float | None] = Field(default_factory=dict, max_length=50)
    password: str = Field(max_length=1024)
    password_repeat: str = Field(max_length=1024)


class WebSessionLogoutPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cleared: bool
