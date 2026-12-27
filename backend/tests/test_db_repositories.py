from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.core.errors import DueAPIError
from app.db import (
    auth_tokens,
    compliance,
    profiles,
    recipients,
    transfers,
    virtual_accounts,
    wallets,
)
from app.db.models import (
    ComplianceSubmission,
    Endorsement,
    InformationRequest,
    PasswordResetToken,
    Profile,
    Recipient,
    RefreshToken,
    Transfer,
    VirtualAccount,
    Wallet,
)
from app.db.session import session_scope
from tests.conftest import TestEnv

# ---------------------------------------------------------------------------
# 1. profiles repository
# ---------------------------------------------------------------------------


async def test_profiles_create_get_canonical_email_and_conflict(env: TestEnv) -> None:
    created = await profiles.create_profile(
        email="Alice@Example.com",
        canonical_email="alice@example.com",
        password_hash="argon2$hash",
        full_name="Alice Smith",
        must_reset_password=True,
        app_fee_bps=125,
        app_fee_amount=Decimal("1.50"),
    )
    assert isinstance(created, Profile)
    assert isinstance(created.id, UUID)
    assert created.email == "Alice@Example.com"
    assert created.canonical_email == "alice@example.com"
    assert created.password_hash == "argon2$hash"
    assert created.full_name == "Alice Smith"
    assert created.must_reset_password is True
    assert created.app_fee_bps == 125
    assert created.app_fee_amount == Decimal("1.50")

    fetched = await profiles.get_profile(created.id)
    assert fetched is not None
    assert fetched.id == created.id
    assert fetched.email == "Alice@Example.com"

    by_email = await profiles.get_profile_by_canonical_email("alice@example.com")
    assert by_email is not None
    assert by_email.id == created.id

    assert await profiles.get_profile(uuid4()) is None
    assert await profiles.get_profile_by_canonical_email("missing@example.com") is None

    # Duplicate canonical_email translates IntegrityError -> DueAPIError(409, "db_conflict")
    with pytest.raises(DueAPIError) as exc_info:
        await profiles.create_profile(
            email="alice+tag@example.com",
            canonical_email="alice@example.com",
            password_hash=None,
        )
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "db_conflict"


async def test_profiles_update_valid_unknown_and_missing(env: TestEnv) -> None:
    created = await profiles.create_profile(
        email="bob@example.com",
        canonical_email="bob@example.com",
        password_hash=None,
        full_name="Bob",
    )
    original_updated_at = created.updated_at

    updated = await profiles.update_profile(
        created.id,
        full_name="Robert",
        due_account_id="acct_bob_1",
        kyc_status="approved",
        tos_status="accepted",
        app_fee_bps=100,
    )
    assert updated is not None
    assert updated.full_name == "Robert"
    assert updated.due_account_id == "acct_bob_1"
    assert updated.kyc_status == "approved"
    assert updated.tos_status == "accepted"
    assert updated.app_fee_bps == 100
    assert updated.updated_at >= original_updated_at

    # Missing user returns None
    assert await profiles.update_profile(uuid4(), full_name="Ghost") is None

    # Unknown column raises ValueError
    with pytest.raises(ValueError, match="nonexistent_col"):
        await profiles.update_profile(created.id, nonexistent_col="boom")

    # Invalid check-constraint value translates to DueAPIError(409, "db_conflict")
    with pytest.raises(DueAPIError) as exc_info:
        await profiles.update_profile(created.id, status="invalid_status")
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "db_conflict"


async def test_profiles_list_ordering_search_and_pagination(env: TestEnv) -> None:
    t0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    p1 = await env.seed_profile(
        email="alpha@example.com",
        full_name="Alpha Freight",
        due_account_id="acct_alpha_01",
    )
    p2 = await env.seed_profile(
        email="beta@example.com",
        full_name="Beta Logistics",
        due_account_id="acct_beta_02",
    )
    p3 = await env.seed_profile(
        email="gamma@example.com",
        full_name="Gamma Cargo",
        due_account_id=None,
    )
    # Set deterministic created_at timestamps so DESC ordering is exact
    async with session_scope() as session:
        for profile, ts in (
            (p1, t0),
            (p2, t0 + timedelta(minutes=1)),
            (p3, t0 + timedelta(minutes=2)),
        ):
            db_p = await session.get(Profile, profile.id)
            assert db_p is not None
            db_p.created_at = ts
        await session.commit()

    all_rows = await profiles.list_profiles()
    assert [p.id for p in all_rows] == [p3.id, p2.id, p1.id]

    # Whitespace-only search returns all
    assert [p.id for p in await profiles.list_profiles(search="   ")] == [p3.id, p2.id, p1.id]

    # Limit + offset pagination
    page = await profiles.list_profiles(limit=1, offset=1)
    assert [p.id for p in page] == [p2.id]

    # Case-insensitive search across email, full_name, due_account_id, and UUID
    assert [p.id for p in await profiles.list_profiles(search="ALPHA@EXAMPLE")] == [p1.id]
    assert [p.id for p in await profiles.list_profiles(search="logistics")] == [p2.id]
    assert [p.id for p in await profiles.list_profiles(search="ACCT_BETA")] == [p2.id]
    assert [p.id for p in await profiles.list_profiles(search=str(p3.id))] == [p3.id]
    assert [p.id for p in await profiles.list_profiles(search=str(p3.id)[:8])] == [p3.id]
    assert await profiles.list_profiles(search="no-such-match") == []


# ---------------------------------------------------------------------------
# 2. auth_tokens repository
# ---------------------------------------------------------------------------


async def test_refresh_token_create_get_rotate_and_race_error(env: TestEnv) -> None:
    user = await env.seed_profile(email="rt@example.com")
    family_id = uuid4()
    exp1 = datetime.now(UTC) + timedelta(days=30)
    exp2 = datetime.now(UTC) + timedelta(days=31)

    rt1 = await auth_tokens.create_refresh_token(
        user_id=user.id,
        token_hash="hash_rt_1",
        family_id=family_id,
        expires_at=exp1,
    )
    assert isinstance(rt1, RefreshToken)
    assert rt1.revoked_at is None
    assert rt1.family_id == family_id

    fetched = await auth_tokens.get_refresh_token_by_hash("hash_rt_1")
    assert fetched is not None
    assert fetched.id == rt1.id
    assert await auth_tokens.get_refresh_token_by_hash("missing_hash") is None

    # Atomic rotate revokes old token and creates new token in same family
    rt2 = await auth_tokens.rotate_refresh_token(
        rt1.id,
        user_id=user.id,
        family_id=family_id,
        new_token_hash="hash_rt_2",
        expires_at=exp2,
    )
    assert isinstance(rt2, RefreshToken)
    assert rt2.id != rt1.id
    assert rt2.family_id == family_id
    assert rt2.revoked_at is None

    old_after = await auth_tokens.get_refresh_token_by_hash("hash_rt_1")
    assert old_after is not None
    assert old_after.revoked_at is not None

    # Rotating an already-revoked token raises ValueError("refresh_token_already_revoked")
    # and does NOT insert the candidate new token
    with pytest.raises(ValueError, match="refresh_token_already_revoked"):
        await auth_tokens.rotate_refresh_token(
            rt1.id,
            user_id=user.id,
            family_id=family_id,
            new_token_hash="hash_rt_3",
            expires_at=exp2,
        )
    assert await auth_tokens.get_refresh_token_by_hash("hash_rt_3") is None


async def test_refresh_token_revocation_helpers(env: TestEnv) -> None:
    user1 = await env.seed_profile(email="rev1@example.com")
    user2 = await env.seed_profile(email="rev2@example.com")
    exp = datetime.now(UTC) + timedelta(days=7)

    fam_a = uuid4()
    fam_b = uuid4()
    fam_u2 = uuid4()

    await auth_tokens.create_refresh_token(
        user_id=user1.id, token_hash="h_a1", family_id=fam_a, expires_at=exp
    )
    await auth_tokens.create_refresh_token(
        user_id=user1.id, token_hash="h_a2", family_id=fam_a, expires_at=exp
    )
    await auth_tokens.create_refresh_token(
        user_id=user1.id, token_hash="h_b1", family_id=fam_b, expires_at=exp
    )
    await auth_tokens.create_refresh_token(
        user_id=user1.id, token_hash="h_b2", family_id=fam_b, expires_at=exp
    )
    await auth_tokens.create_refresh_token(
        user_id=user2.id, token_hash="h_u2", family_id=fam_u2, expires_at=exp
    )

    # Single token revoke by hash returns True once, then False
    assert await auth_tokens.revoke_refresh_token_by_hash("h_a1") is True
    assert await auth_tokens.revoke_refresh_token_by_hash("h_a1") is False
    assert await auth_tokens.revoke_refresh_token_by_hash("no_such_hash") is False

    # Revoke family only revokes remaining unrevoked tokens in fam_a (h_a2)
    assert await auth_tokens.revoke_refresh_family(fam_a) == 1
    assert await auth_tokens.revoke_refresh_family(fam_a) == 0

    # Revoke all user1 tokens revokes fam_b tokens (h_b1, h_b2) and leaves user2 untouched
    assert await auth_tokens.revoke_all_user_refresh_tokens(user1.id) == 2
    assert await auth_tokens.revoke_all_user_refresh_tokens(user1.id) == 0

    u2_token = await auth_tokens.get_refresh_token_by_hash("h_u2")
    assert u2_token is not None
    assert u2_token.revoked_at is None


async def test_password_reset_token_atomic_consume_and_rejections(env: TestEnv) -> None:
    user = await env.seed_profile(
        email="reset@example.com",
        password_hash="old_hash",
        must_reset_password=True,
    )
    other = await env.seed_profile(email="other_reset@example.com", password_hash="keep_hash")
    now = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)

    # Seed active refresh tokens for both users
    await auth_tokens.create_refresh_token(
        user_id=user.id,
        token_hash="rt_user_active",
        family_id=uuid4(),
        expires_at=now + timedelta(days=7),
    )
    await auth_tokens.create_refresh_token(
        user_id=other.id,
        token_hash="rt_other_active",
        family_id=uuid4(),
        expires_at=now + timedelta(days=7),
    )

    # Expired token is rejected
    expired = await auth_tokens.create_password_reset_token(
        user_id=user.id,
        token_hash="prt_expired",
        expires_at=now - timedelta(seconds=1),
    )
    assert isinstance(expired, PasswordResetToken)
    assert (
        await auth_tokens.consume_password_reset_and_set_password(
            "prt_expired", new_password_hash="new_hash", now=now
        )
        is None
    )

    # Missing token returns None
    assert (
        await auth_tokens.consume_password_reset_and_set_password(
            "prt_missing", new_password_hash="new_hash", now=now
        )
        is None
    )

    # Valid token atomically updates password, clears must_reset_password, marks used,
    # and revokes all user refresh tokens while leaving other users untouched
    valid = await auth_tokens.create_password_reset_token(
        user_id=user.id,
        token_hash="prt_valid",
        expires_at=now + timedelta(hours=1),
    )
    consumed_profile = await auth_tokens.consume_password_reset_and_set_password(
        "prt_valid",
        new_password_hash="argon2$new_password",
        now=now,
    )
    assert consumed_profile is not None
    assert consumed_profile.id == user.id
    assert consumed_profile.password_hash == "argon2$new_password"
    assert consumed_profile.must_reset_password is False

    # Token marked used_at
    async with session_scope() as session:
        db_prt = await session.get(PasswordResetToken, valid.id)
        assert db_prt is not None
        assert db_prt.used_at is not None

    # User's refresh tokens revoked, other user's untouched
    rt_user = await auth_tokens.get_refresh_token_by_hash("rt_user_active")
    rt_other = await auth_tokens.get_refresh_token_by_hash("rt_other_active")
    assert rt_user is not None and rt_user.revoked_at is not None
    assert rt_other is not None and rt_other.revoked_at is None

    # Reusing an already-consumed reset token returns None and does not overwrite password
    assert (
        await auth_tokens.consume_password_reset_and_set_password(
            "prt_valid", new_password_hash="attacker_hash", now=now
        )
        is None
    )
    reloaded = await profiles.get_profile(user.id)
    assert reloaded is not None
    assert reloaded.password_hash == "argon2$new_password"


# ---------------------------------------------------------------------------
# 3. wallets repository
# ---------------------------------------------------------------------------


async def test_wallets_save_make_primary_and_queries(env: TestEnv) -> None:
    user = await env.seed_profile(email="w@example.com")
    other = await env.seed_profile(email="w_other@example.com")

    w1 = await wallets.save_wallet(
        user_id=user.id,
        kind="due_vault",
        due_wallet_id="dw_1",
        due_vault_key_id="vk_1",
        address="0xaaa1",
        network_family="evm",
        make_primary=True,
    )
    assert isinstance(w1, Wallet)
    assert w1.is_primary is True
    assert w1.kind == "due_vault"

    # Saving a second wallet with make_primary=True atomically clears w1 without unique violation
    w2 = await wallets.save_wallet(
        user_id=user.id,
        kind="external",
        due_wallet_id="dw_2",
        due_vault_key_id=None,
        address="0xbbb2",
        network_family="evm",
        make_primary=True,
    )
    assert w2.is_primary is True

    w1_reloaded = await wallets.get_user_wallet(user.id, w1.id)
    assert w1_reloaded is not None
    assert w1_reloaded.is_primary is False

    # Upsert on due_wallet_id updates existing wallet and preserves primary when make_primary=False
    w2_updated = await wallets.save_wallet(
        user_id=user.id,
        kind="external",
        due_wallet_id="dw_2",
        due_vault_key_id=None,
        address="0xbbb2",
        network_family="starknet",
        make_primary=False,
    )
    assert w2_updated.id == w2.id
    assert w2_updated.network_family == "starknet"
    assert w2_updated.is_primary is True

    # Upsert on (user_id, address) when due_wallet_id is None
    w3 = await wallets.save_wallet(
        user_id=user.id,
        kind="external",
        due_wallet_id=None,
        due_vault_key_id=None,
        address="0xccc3",
        network_family="evm",
        make_primary=False,
    )
    w3_again = await wallets.save_wallet(
        user_id=user.id,
        kind="external",
        due_wallet_id=None,
        due_vault_key_id=None,
        address="0xccc3",
        network_family="starknet",
        make_primary=False,
    )
    assert w3_again.id == w3.id
    assert w3_again.network_family == "starknet"

    # Lookup methods + tenant isolation
    listed = await wallets.list_user_wallets(user.id)
    assert [w.id for w in listed] == [w1.id, w2.id, w3.id]
    assert (await wallets.get_user_vault_wallet(user.id)) is not None
    assert (await wallets.get_user_vault_wallet(user.id)).id == w1.id  # type: ignore[union-attr]
    assert (await wallets.get_user_wallet_by_address(user.id, "0xbbb2")) is not None
    assert (await wallets.get_user_wallet_by_due_id(user.id, "dw_1")) is not None
    assert await wallets.get_user_wallet(other.id, w1.id) is None
    assert await wallets.get_user_vault_wallet(other.id) is None

    # Duplicate due_vault for same user translates IntegrityError -> DueAPIError(409, "db_conflict")
    with pytest.raises(DueAPIError) as exc_info:
        await wallets.save_wallet(
            user_id=user.id,
            kind="due_vault",
            due_wallet_id="dw_vault_dup",
            due_vault_key_id="vk_dup",
            address="0xddd4",
            make_primary=False,
        )
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "db_conflict"


async def test_wallets_promote_primary_atomic_and_missing(env: TestEnv) -> None:
    user = await env.seed_profile(email="prom@example.com")
    other = await env.seed_profile(email="prom_other@example.com")
    w1 = await env.seed_wallet(user.id, address="0x1111", is_primary=True)
    w2 = await env.seed_wallet(user.id, address="0x2222", is_primary=False)

    promoted = await wallets.promote_wallet_primary(user.id, w2.id)
    assert promoted is not None
    assert promoted.id == w2.id
    assert promoted.is_primary is True

    w1_after = await wallets.get_user_wallet(user.id, w1.id)
    assert w1_after is not None
    assert w1_after.is_primary is False

    # Re-promoting already-primary wallet succeeds cleanly
    promoted_again = await wallets.promote_wallet_primary(user.id, w2.id)
    assert promoted_again is not None
    assert promoted_again.is_primary is True

    # Missing or unowned wallet returns None (never raises 404)
    assert await wallets.promote_wallet_primary(user.id, uuid4()) is None
    assert await wallets.promote_wallet_primary(other.id, w2.id) is None


# ---------------------------------------------------------------------------
# 4. compliance repository
# ---------------------------------------------------------------------------


async def test_compliance_submissions_rfis_and_endorsements(env: TestEnv) -> None:
    user = await env.seed_profile(email="comp_repo@example.com")
    other = await env.seed_profile(email="comp_other@example.com")

    # Submissions: upsert preserves existing due_rfi_id when passed as None
    s1 = await compliance.save_submission(
        user_id=user.id,
        due_submission_id="sub_1",
        status="open",
        preset_code="kyc_basic",
        subject_kind="individual",
        is_video_id=False,
        due_rfi_id="rfi_1",
    )
    assert isinstance(s1, ComplianceSubmission)
    assert s1.due_rfi_id == "rfi_1"

    s1_updated = await compliance.save_submission(
        user_id=user.id,
        due_submission_id="sub_1",
        status="processing",
        preset_code="kyc_basic",
        subject_kind="individual",
        is_video_id=True,
        due_rfi_id=None,
    )
    assert s1_updated.id == s1.id
    assert s1_updated.status == "processing"
    assert s1_updated.is_video_id is True
    assert s1_updated.due_rfi_id == "rfi_1"

    s2 = await compliance.save_submission(
        user_id=user.id,
        due_submission_id="sub_2",
        status="open",
    )
    open_subs = await compliance.list_user_open_submissions(user.id)
    assert [s.due_submission_id for s in open_subs] == [s2.due_submission_id]

    assert (await compliance.get_user_submission(user.id, "sub_1")) is not None
    assert await compliance.get_user_submission(other.id, "sub_1") is None

    # RFIs: upsert + get + list
    r1 = await compliance.save_rfi(
        user_id=user.id,
        due_rfi_id="rfi_1",
        kind="due_diligence",
        status="requested",
        preset_code="edd_v1",
        subject_kind="individual",
        subject_id="subj_1",
        active_submission_id="sub_1",
        attempt_count=1,
    )
    assert isinstance(r1, InformationRequest)
    r1_updated = await compliance.save_rfi(
        user_id=user.id,
        due_rfi_id="rfi_1",
        kind="due_diligence",
        status="completed",
        preset_code="edd_v1",
        subject_kind="individual",
        subject_id="subj_1",
        active_submission_id="sub_2",
        attempt_count=2,
    )
    assert r1_updated.id == r1.id
    assert r1_updated.status == "completed"
    assert r1_updated.attempt_count == 2
    assert r1_updated.active_submission_id == "sub_2"

    assert (await compliance.get_user_rfi(user.id, "rfi_1")) is not None
    assert await compliance.get_user_rfi(other.id, "rfi_1") is None
    assert len(await compliance.list_user_rfis(user.id)) == 1

    # Endorsements: upsert + optional codes filter
    e1 = await compliance.save_endorsement(user_id=user.id, code="usd_ach", status="requested")
    assert isinstance(e1, Endorsement)
    e1_upd = await compliance.save_endorsement(user_id=user.id, code="usd_ach", status="approved")
    assert e1_upd.id == e1.id
    assert e1_upd.status == "approved"

    await compliance.save_endorsement(user_id=user.id, code="eur_sepa", status="processing")

    all_ends = await compliance.list_user_endorsements(user.id)
    assert {e.code for e in all_ends} == {"usd_ach", "eur_sepa"}

    filtered = await compliance.list_user_endorsements(user.id, codes=["eur_sepa"])
    assert [e.code for e in filtered] == ["eur_sepa"]
    assert await compliance.list_user_endorsements(user.id, codes=[]) == []
    assert await compliance.list_user_endorsements(other.id) == []


# ---------------------------------------------------------------------------
# 5. virtual_accounts repository
# ---------------------------------------------------------------------------


async def test_virtual_accounts_upsert_preserve_wallet_and_active_lookup(env: TestEnv) -> None:
    user = await env.seed_profile(email="va_repo@example.com")
    other = await env.seed_profile(email="va_other@example.com")
    wallet = await env.seed_wallet(user.id, address="0xva1", is_primary=True)

    va1 = await virtual_accounts.save_virtual_account(
        user_id=user.id,
        due_va_key="va_key_1",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="pending",
        is_named=False,
        wallet_id=wallet.id,
        due_va_id="va_due_1",
        bank_name="Lead Bank",
        details={"routing": "021000021"},
    )
    assert isinstance(va1, VirtualAccount)
    assert va1.wallet_id == wallet.id

    # Upsert with wallet_id=None preserves existing wallet_id
    va1_updated = await virtual_accounts.save_virtual_account(
        user_id=user.id,
        due_va_key="va_key_1",
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="active",
        is_named=True,
        wallet_id=None,
        due_va_id="va_due_1",
        routing_number="021000021",
        account_number="123456789",
        bank_name="Lead Bank",
        beneficiary_name="Jane Doe",
        details={"routing": "021000021", "account": "123456789"},
    )
    assert va1_updated.id == va1.id
    assert va1_updated.status == "active"
    assert va1_updated.is_named is True
    assert va1_updated.wallet_id == wallet.id
    assert va1_updated.account_number == "123456789"

    # Deactivated VA is ignored by get_active_virtual_account
    va_inactive = await virtual_accounts.save_virtual_account(
        user_id=user.id,
        due_va_key="va_key_inactive",
        schema_in="bank_sepa",
        currency_in="EUR",
        rail_out="base-sepolia",
        currency_out="USDC",
        status="deactivated",
        wallet_id=wallet.id,
    )
    assert (
        await virtual_accounts.get_active_virtual_account(
            user.id,
            wallet_id=wallet.id,
            schema_in="bank_sepa",
            currency_in="EUR",
            rail_out="base-sepolia",
            currency_out="USDC",
        )
        is None
    )

    active = await virtual_accounts.get_active_virtual_account(
        user.id,
        wallet_id=wallet.id,
        schema_in="bank_us",
        currency_in="USD",
        rail_out="base-sepolia",
        currency_out="USDC",
    )
    assert active is not None
    assert active.id == va1.id

    listed = await virtual_accounts.list_user_virtual_accounts(user.id)
    assert [v.id for v in listed] == [va1.id, va_inactive.id]
    assert (await virtual_accounts.get_user_virtual_account(user.id, va1.id)) is not None
    assert await virtual_accounts.get_user_virtual_account(other.id, va1.id) is None


# ---------------------------------------------------------------------------
# 6. recipients repository
# ---------------------------------------------------------------------------


async def test_recipients_upsert_list_get_and_deactivate(env: TestEnv) -> None:
    user = await env.seed_profile(email="rcp_repo@example.com")
    other = await env.seed_profile(email="rcp_other@example.com")
    t0 = datetime(2026, 2, 1, 10, 0, tzinfo=UTC)

    r1 = await recipients.save_recipient(
        user_id=user.id,
        due_recipient_id="due_rcp_1",
        label="Supplier A",
        schema="bank_us",
        is_external=True,
        is_active=True,
        details={"account": "111"},
    )
    r2 = await recipients.save_recipient(
        user_id=user.id,
        due_recipient_id="due_rcp_2",
        label="Supplier B",
        schema="bank_sepa",
        is_external=False,
        is_active=True,
        details={"iban": "DE89"},
    )
    assert isinstance(r1, Recipient)

    # Set deterministic created_at for DESC check
    async with session_scope() as session:
        for rcp, ts in ((r1, t0), (r2, t0 + timedelta(minutes=1))):
            db_r = await session.get(Recipient, rcp.id)
            assert db_r is not None
            db_r.created_at = ts
        await session.commit()

    # Upsert updates existing row
    r1_upd = await recipients.save_recipient(
        user_id=user.id,
        due_recipient_id="due_rcp_1",
        label="Supplier A Updated",
        schema="bank_us",
        is_external=True,
        is_active=True,
        details={"account": "222"},
    )
    assert r1_upd.id == r1.id
    assert r1_upd.label == "Supplier A Updated"
    assert r1_upd.details == {"account": "222"}

    active = await recipients.list_user_active_recipients(user.id)
    assert [r.id for r in active] == [r2.id, r1.id]

    # Deactivate only works for owner
    assert await recipients.deactivate_user_recipient(other.id, r1.id) is None
    assert await recipients.deactivate_user_recipient(user.id, uuid4()) is None

    deactivated = await recipients.deactivate_user_recipient(user.id, r1.id)
    assert deactivated is not None
    assert deactivated.is_active is False

    assert [r.id for r in await recipients.list_user_active_recipients(user.id)] == [r2.id]
    assert await recipients.get_user_recipient(user.id, r1.id, active_only=False) is not None
    assert await recipients.get_user_recipient(user.id, r1.id, active_only=True) is None
    assert await recipients.get_user_recipient(other.id, r2.id) is None


# ---------------------------------------------------------------------------
# 7. transfers repository
# ---------------------------------------------------------------------------


async def test_transfers_upsert_preserves_metadata_and_queries(env: TestEnv) -> None:
    user = await env.seed_profile(email="tx_repo@example.com")
    other = await env.seed_profile(email="tx_other@example.com")
    wallet = await env.seed_wallet(user.id, address="0xtx1")
    recipient = await env.seed_recipient(user.id)
    expires = datetime(2026, 12, 31, 23, 59, tzinfo=UTC)

    tx1 = await transfers.save_transfer(
        user_id=user.id,
        due_transfer_id="due_tx_1",
        direction="out",
        amount=Decimal("250.123456"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("0.50"),
        app_fee=Decimal("2.50"),
        description="Invoice #100",
        counterparty="Acme Corp",
        rail="base-sepolia",
        source_currency="USDC",
        destination_currency="USD",
        fx_rate=Decimal("1.0000"),
        expires_at=expires,
        wallet_id=wallet.id,
        recipient_id=recipient.id,
        external_id="ext_100",
        usd_equivalent=Decimal("250.123456"),
        category="supplier_payout",
    )
    assert isinstance(tx1, Transfer)
    assert tx1.category == "supplier_payout"
    assert tx1.wallet_id == wallet.id
    assert tx1.recipient_id == recipient.id
    assert tx1.external_id == "ext_100"
    assert tx1.usd_equivalent == Decimal("250.123456")

    # Sync upsert with unset optional metadata preserves wallet_id, recipient_id,
    # external_id, usd_equivalent, and category
    tx1_synced = await transfers.save_transfer(
        user_id=user.id,
        due_transfer_id="due_tx_1",
        direction="out",
        amount=Decimal("250.123456"),
        currency="USDC",
        status="completed",
        fee=Decimal("0.50"),
        app_fee=Decimal("2.50"),
        description="Invoice #100",
        counterparty="Acme Corp",
        rail="base-sepolia",
        source_currency="USDC",
        destination_currency="USD",
        fx_rate=Decimal("1.0000"),
        expires_at=expires,
        wallet_id=None,
        recipient_id=None,
        external_id=None,
        usd_equivalent=None,
        category=None,
    )
    assert tx1_synced.id == tx1.id
    assert tx1_synced.status == "completed"
    assert tx1_synced.wallet_id == wallet.id
    assert tx1_synced.recipient_id == recipient.id
    assert tx1_synced.external_id == "ext_100"
    assert tx1_synced.usd_equivalent == Decimal("250.123456")
    assert tx1_synced.category == "supplier_payout"

    # Lookup by id and external_id with tenant isolation
    assert (await transfers.get_user_transfer(user.id, tx1.id)) is not None
    assert await transfers.get_user_transfer(other.id, tx1.id) is None
    by_ext = await transfers.get_user_transfer_by_external_id(user.id, "ext_100")
    assert by_ext is not None and by_ext.id == tx1.id
    assert await transfers.get_user_transfer_by_external_id(other.id, "ext_100") is None


async def test_transfers_list_and_outbound_since_with_exclude(env: TestEnv) -> None:
    user = await env.seed_profile(email="tx_list@example.com")
    base_time = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)

    tx_old = await transfers.save_transfer(
        user_id=user.id,
        due_transfer_id="due_old",
        direction="out",
        amount=Decimal("100"),
        currency="USDC",
        status="completed",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        usd_equivalent=Decimal("100"),
    )
    tx_recent_1 = await transfers.save_transfer(
        user_id=user.id,
        due_transfer_id="due_recent_1",
        direction="out",
        amount=Decimal("200"),
        currency="USDC",
        status="completed",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        usd_equivalent=Decimal("200"),
    )
    tx_recent_2 = await transfers.save_transfer(
        user_id=user.id,
        due_transfer_id="due_recent_2",
        direction="out",
        amount=Decimal("300"),
        currency="USDC",
        status="awaiting_funds",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        usd_equivalent=Decimal("300"),
    )
    tx_inbound = await transfers.save_transfer(
        user_id=user.id,
        due_transfer_id="due_in",
        direction="in",
        amount=Decimal("500"),
        currency="USD",
        status="completed",
        fee=Decimal("0"),
        app_fee=Decimal("0"),
        usd_equivalent=Decimal("500"),
    )
    assert tx_inbound.category == ""

    async with session_scope() as session:
        timestamps = (
            (tx_old.id, base_time - timedelta(hours=30)),
            (tx_recent_1.id, base_time - timedelta(hours=10)),
            (tx_recent_2.id, base_time - timedelta(hours=2)),
            (tx_inbound.id, base_time - timedelta(hours=1)),
        )
        for tx_id, ts in timestamps:
            row = await session.scalar(select(Transfer).where(Transfer.id == tx_id))
            assert row is not None
            row.created_at = ts
        await session.commit()

    # list_user_transfers orders newest first and respects limit
    listed = await transfers.list_user_transfers(user.id, limit=2)
    assert [t.id for t in listed] == [tx_inbound.id, tx_recent_2.id]

    # list_user_outbound_transfers_since filters direction == 'out' and created_at >= since
    since = base_time - timedelta(hours=24)
    recent_out = await transfers.list_user_outbound_transfers_since(user.id, since)
    assert {t.id for t in recent_out} == {tx_recent_1.id, tx_recent_2.id}

    # exclude_transfer_id excludes the specified transfer
    excluded = await transfers.list_user_outbound_transfers_since(
        user.id, since, exclude_transfer_id=tx_recent_2.id
    )
    assert [t.id for t in excluded] == [tx_recent_1.id]
