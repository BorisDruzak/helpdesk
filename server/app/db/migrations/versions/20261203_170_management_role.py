"""Allow the management role in web user accounts."""

from alembic import op


revision = "170"
down_revision = "169"
branch_labels = None
depends_on = None

ROLE_CONSTRAINT = "ck_ui_users_actor_role"


def upgrade() -> None:
    op.drop_constraint(ROLE_CONSTRAINT, "ui_users", type_="check")
    op.create_check_constraint(
        ROLE_CONSTRAINT, "ui_users",
        "actor_role IN ('admin', 'support', 'auditor', 'user', 'manager')",
    )


def downgrade() -> None:
    # PostgreSQL rejects the rollback while any accounts still use manager.
    op.drop_constraint(ROLE_CONSTRAINT, "ui_users", type_="check")
    op.create_check_constraint(
        ROLE_CONSTRAINT, "ui_users",
        "actor_role IN ('admin', 'support', 'auditor', 'user')",
    )
