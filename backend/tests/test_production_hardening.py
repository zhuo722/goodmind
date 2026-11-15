import unittest

from app.core.bootstrap import seed_passwords, validate_for_startup
from app.core.config import Settings
from app.services.auth import TooManyAttempts
from app.services.rate_limit import UsageLimiter


def production(**overrides) -> Settings:
    values = dict(
        app_env="production",
        auth_cookie_secure=True,
        ai_provider="openai",
        database_url="mysql+pymysql://goodmind:a-long-random-secret@mysql:3306/goodmind",
        seed_admin_password="correct-horse-battery",
        seed_student_password="demo-student-2026",
    )
    values.update(overrides)
    return Settings(**values)


class SeedPasswordTests(unittest.TestCase):
    def test_development_keeps_the_demo_defaults(self):
        settings = Settings(app_env="development", seed_admin_password="", seed_student_password="")
        self.assertEqual(seed_passwords(settings), ("admin123", "student123"))

    def test_production_requires_explicit_passwords(self):
        with self.assertRaises(RuntimeError):
            seed_passwords(production(seed_admin_password=""))
        with self.assertRaises(RuntimeError):
            seed_passwords(production(seed_student_password=""))

    def test_production_rejects_demo_and_short_admin_passwords(self):
        with self.assertRaises(RuntimeError):
            seed_passwords(production(seed_admin_password="admin123"))
        with self.assertRaises(RuntimeError):
            seed_passwords(production(seed_admin_password="short-pass"))

    def test_production_accepts_strong_passwords(self):
        self.assertEqual(seed_passwords(production()), ("correct-horse-battery", "demo-student-2026"))


class StartupValidationTests(unittest.TestCase):
    def test_development_never_blocks_startup(self):
        validate_for_startup(Settings(app_env="development", auth_cookie_secure=False, ai_provider="mock"))

    def test_production_refuses_insecure_settings(self):
        for overrides in (
            {"auth_cookie_secure": False},
            {"ai_provider": "mock"},
            {"database_url": "mysql+pymysql://goodmind:goodmind@mysql:3306/goodmind"},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(RuntimeError):
                validate_for_startup(production(**overrides))

    def test_safe_production_settings_start(self):
        validate_for_startup(production())


class UsageLimiterTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.limiter = UsageLimiter([(3, 60), (5, 86400)], clock=lambda: self.now)

    def test_per_minute_limit_blocks_then_recovers(self):
        for _ in range(3):
            self.limiter.hit("user:1")
        with self.assertRaises(TooManyAttempts) as caught:
            self.limiter.hit("user:1")
        self.assertGreater(caught.exception.retry_after, 0)

        self.now = 61.0
        self.limiter.hit("user:1")  # the minute window has passed

    def test_daily_limit_applies_across_minutes(self):
        for minute in range(5):
            self.now = minute * 61.0
            self.limiter.hit("user:1")
        self.now = 5 * 61.0
        with self.assertRaises(TooManyAttempts):
            self.limiter.hit("user:1")

    def test_users_are_counted_separately(self):
        for _ in range(3):
            self.limiter.hit("user:1")
        self.limiter.hit("user:2")

    def test_zero_disables_a_limit(self):
        limiter = UsageLimiter([(0, 60), (0, 86400)])
        for _ in range(100):
            limiter.hit("user:1")



class DatabaseUrlTests(unittest.TestCase):
    def test_hosted_postgres_urls_use_the_psycopg_driver(self):
        for raw in ("postgres://u:p@host:5432/db", "postgresql://u:p@host:5432/db"):
            self.assertEqual(Settings(database_url=raw).database_url, "postgresql+psycopg://u:p@host:5432/db")

    def test_other_urls_are_unchanged(self):
        url = "mysql+pymysql://u:p@host/db"
        self.assertEqual(Settings(database_url=url).database_url, url)


class GuestAccessTests(unittest.TestCase):
    def setUp(self):
        import app.services.auth as auth_module
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from app.core.database import Base

        auth_module._guest_limiter = None  # each test gets fresh limits
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.auth_module = auth_module

    def tearDown(self):
        self.auth_module._guest_limiter = None
        self.db.close()

    def service(self, **overrides):
        from app.services.auth import AuthService

        values = dict(guest_access_enabled=True, guest_sessions_per_hour_per_client=3, guest_sessions_per_hour_total=5)
        values.update(overrides)
        return AuthService(self.db, Settings(**values))

    def test_each_guest_gets_a_separate_student_account_and_a_working_session(self):
        from app.services.auth import is_guest

        service = self.service()
        first, first_token = service.start_guest("1.1.1.1")
        second, _ = service.start_guest("2.2.2.2")

        self.assertNotEqual(first.id, second.id)
        self.assertTrue(is_guest(first))
        self.assertEqual(first.roles, ["ROLE_USER"])
        self.assertEqual(service.resolve(first_token).id, first.id)

    def test_guest_creation_is_limited_per_client_and_in_total(self):
        service = self.service()
        for _ in range(3):
            service.start_guest("1.1.1.1")
        with self.assertRaises(TooManyAttempts):
            service.start_guest("1.1.1.1")

        service.start_guest("2.2.2.2")
        service.start_guest("3.3.3.3")  # total is now 5
        with self.assertRaises(TooManyAttempts):
            service.start_guest("4.4.4.4")

    def test_guest_access_can_be_turned_off(self):
        from app.services.auth import GuestAccessDisabled

        with self.assertRaises(GuestAccessDisabled):
            self.service(guest_access_enabled=False).start_guest("1.1.1.1")


class GlobalChatCapTests(unittest.TestCase):
    def test_the_site_wide_daily_cap_applies_across_users(self):
        from app.services.rate_limit import ChatLimiter

        limiter = ChatLimiter(Settings(chat_rate_limit_per_minute=100, chat_rate_limit_per_day=100, chat_rate_limit_global_per_day=3))
        for user in range(3):
            limiter.hit(f"user:{user}")
        with self.assertRaises(TooManyAttempts):
            limiter.hit("user:99")


if __name__ == "__main__":
    unittest.main()
