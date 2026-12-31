"""Encrypt newsletter subscriber addresses and index by keyed digest."""

import hashlib
import hmac
import os

from alembic import op
import sqlalchemy as sa
from cryptography.fernet import Fernet


revision = "0019_newsletter_encrypt_email"
down_revision = "0018_newsletter_optin"
branch_labels = None
depends_on = None


def _fernet():
    key = os.getenv("NEWSLETTER_PII_ENCRYPTION_KEY", "")
    if not key:
        raise RuntimeError(
            "NEWSLETTER_PII_ENCRYPTION_KEY is required to migrate newsletter subscriber addresses"
        )
    return Fernet(key.encode("utf-8"))


def _digest(key: str, email: str) -> str:
    return hmac.new(
        key.encode("utf-8"),
        email.strip().lower().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column(
        "newsletter_subscriptions",
        sa.Column("email_digest", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "newsletter_subscriptions",
        sa.Column("email_ciphertext", sa.Text(), nullable=True),
    )

    rows = bind.execute(
        sa.text("SELECT id, email FROM newsletter_subscriptions")
    ).mappings().all()
    if rows:
        key = os.getenv("NEWSLETTER_PII_ENCRYPTION_KEY", "")
        if not key:
            raise RuntimeError(
                "NEWSLETTER_PII_ENCRYPTION_KEY is required because newsletter records already exist"
            )
        cipher = Fernet(key.encode("utf-8"))
        for row in rows:
            normalized = row["email"].strip().lower()
            bind.execute(
                sa.text(
                    "UPDATE newsletter_subscriptions "
                    "SET email_digest = :digest, email_ciphertext = :ciphertext WHERE id = :id"
                ),
                {
                    "digest": _digest(key, normalized),
                    "ciphertext": cipher.encrypt(normalized.encode("utf-8")).decode("ascii"),
                    "id": row["id"],
                },
            )

    with op.batch_alter_table("newsletter_subscriptions") as batch_op:
        batch_op.drop_constraint("uq_newsletter_subscription_email", type_="unique")
        batch_op.drop_column("email")
        batch_op.alter_column("email_digest", existing_type=sa.String(length=64), nullable=False)
        batch_op.alter_column("email_ciphertext", existing_type=sa.Text(), nullable=False)
        batch_op.create_unique_constraint(
            "uq_newsletter_subscription_email_digest",
            ["email_digest"],
        )


def downgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, email_ciphertext FROM newsletter_subscriptions")
    ).mappings().all()
    cipher = None
    if rows:
        cipher = _fernet()

    with op.batch_alter_table("newsletter_subscriptions") as batch_op:
        batch_op.drop_constraint("uq_newsletter_subscription_email_digest", type_="unique")
        batch_op.add_column(sa.Column("email", sa.String(length=320), nullable=True))

    if rows and cipher is not None:
        for row in rows:
            email = cipher.decrypt(row["email_ciphertext"].encode("ascii")).decode("utf-8")
            bind.execute(
                sa.text("UPDATE newsletter_subscriptions SET email = :email WHERE id = :id"),
                {"email": email, "id": row["id"]},
            )

    with op.batch_alter_table("newsletter_subscriptions") as batch_op:
        batch_op.drop_column("email_ciphertext")
        batch_op.drop_column("email_digest")
        batch_op.alter_column("email", existing_type=sa.String(length=320), nullable=False)
        batch_op.create_unique_constraint("uq_newsletter_subscription_email", ["email"])
