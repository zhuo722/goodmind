import hashlib
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.core.security import hash_password, needs_rehash, verify_password
from app.models.entities import AuthSession, UserAccount
from app.services.auth import AuthService, InvalidCredentials, LoginRateLimiter, TooManyAttempts, WrongAudience


class PasswordHashingTests(unittest.TestCase):
    def test_scrypt_hash_round_trips_and_uses_a_random_salt(self):
        first = hash_password("student123")
        second = hash_password("student123")

        self.assertTrue(first.startswith("scrypt$"))
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("student123", first))
        self.assertFalse(verify_password("student124", first))
        self.assertFalse(needs_rehash(first))

    def test_legacy_sha256_hash_still_verifies_but_is_marked_for_upgrade(self):
        legacy = hashlib.sha256(b"admin123").hexdigest()

        self.assertTrue(verify_password("admin123", legacy))
        self.assertTrue(needs_rehash(legacy))

    def test_malformed_hash_never_verifies(self):
        self.assertFalse(verify_password("x", "scrypt$broken"))


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class LoginRateLimiterTests(unittest.TestCase):
    def test_locks_after_max_failures_and_unlocks_after_window(self):
        clock = FakeClock()
        limiter = LoginRateLimiter(max_failures=3, window_seconds=60, clock=clock)
        for _ in range(3):
            limiter.check("student|1.2.3.4")
            limiter.record_failure("student|1.2.3.4")

        with self.assertRaises(TooManyAttempts) as raised:
            limiter.check("student|1.2.3.4")
        self.assertGreater(raised.exception.retry_after, 0)

        limiter.check("student|5.6.7.8")  # other clients are unaffected
        clock.now = 61
        limiter.check("student|1.2.3.4")

    def test_success_resets_the_counter(self):
        limiter = LoginRateLimiter(max_failures=2, window_seconds=60, clock=FakeClock())
        limiter.record_failure("k")
        limiter.reset("k")
        limiter.record_failure("k")
        limiter.check("k")


class AuthServiceTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        student = UserAccount(username="student", display_name="Demo Student", password_hash=hashlib.sha256(b"student123").hexdigest())
        student.roles = {"ROLE_USER"}
        admin = UserAccount(username="admin", display_name="Admin", password_hash=hash_password("admin123"))
        admin.roles = {"ROLE_ADMIN", "ROLE_USER"}
        self.db.add_all([student, admin])
        self.db.commit()
        settings = SimpleNamespace(auth_session_ttl_hours=12, auth_login_max_failures=5, auth_login_window_seconds=300)
        self.service = AuthService(self.db, settings, limiter=LoginRateLimiter(5, 300))

    def tearDown(self):
        self.db.close()

    def test_login_issues_session_stores_only_its_digest_and_upgrades_legacy_hash(self):
        user, token = self.service.login("student", "student123", "test")

        self.assertEqual(self.service.resolve(token).id, user.id)
        stored = self.db.query(AuthSession).one()
        self.assertNotEqual(stored.token_hash, token)
        self.assertEqual(stored.token_hash, hashlib.sha256(token.encode()).hexdigest())
        self.assertTrue(user.password_hash.startswith("scrypt$"))

    def test_revoked_and_expired_sessions_are_rejected(self):
        _, token = self.service.login("student", "student123", "test")
        self.service.revoke(token)
        self.assertIsNone(self.service.resolve(token))

        _, second = self.service.login("student", "student123", "test")
        record = self.db.query(AuthSession).filter(AuthSession.revoked_at.is_(None)).one()
        record.expires_at = datetime.utcnow() - timedelta(seconds=1)
        self.db.commit()
        self.assertIsNone(self.service.resolve(second))

    def test_wrong_password_and_unknown_user_look_the_same(self):
        with self.assertRaises(InvalidCredentials):
            self.service.login("student", "nope", "test")
        with self.assertRaises(InvalidCredentials):
            self.service.login("ghost", "nope", "test")

    def test_wrong_entrance_is_rejected_before_any_session_exists(self):
        with self.assertRaises(WrongAudience):
            self.service.login("admin", "admin123", "test", audience="student")
        with self.assertRaises(WrongAudience):
            self.service.login("student", "student123", "test", audience="staff")
        self.assertEqual(self.db.query(AuthSession).count(), 0)

    def test_repeated_failures_lock_the_account_for_that_client(self):
        for _ in range(5):
            with self.assertRaises(InvalidCredentials):
                self.service.login("student", "bad", "attacker")
        with self.assertRaises(TooManyAttempts):
            self.service.login("student", "student123", "attacker")


if __name__ == "__main__":
    unittest.main()
