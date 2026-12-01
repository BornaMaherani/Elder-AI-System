from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest import TestCase
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import (
    Base,
    CareCenter,
    Caregiver,
    CareRecipient,
    CareTask,
    CenterManager,
    Role,
    ServiceRequest,
    TaskStatusEvent,
    User,
)
from app.db.session import build_engine


class DatabaseSchemaTest(TestCase):
    @classmethod
    def setUpClass(cls):
        with NamedTemporaryFile(suffix=".db", delete=False) as handle:
            path = Path(handle.name)
        cls.addClassCleanup(path.unlink, missing_ok=True)
        cls.url = f"sqlite:///{path.as_posix()}"
        cls.config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with patch.dict("os.environ", {"DATABASE_URL": cls.url}):
            command.upgrade(cls.config, "head")
        cls.engine = build_engine(cls.url)
        cls.addClassCleanup(cls.engine.dispose)

    def setUp(self):
        self.connection = self.enterContext(self.engine.connect())
        self.transaction = self.connection.begin()
        self.addCleanup(self.transaction.rollback)
        self.session = self.enterContext(Session(bind=self.connection))
        family = self.user("family", "family")
        other_family = self.user("other-family", "family")
        caregiver_account = self.user("caregiver", "caregiver")
        center = CareCenter(name="Example Center")
        self.session.add(center)
        self.session.flush()
        self.center_id = center.id
        self.family_id = family.id
        self.other_family_id = other_family.id

        self.caregiver = Caregiver(
            user_id=caregiver_account.id, center_id=center.id,
            full_name="Test Caregiver", approximate_area="Example District",
        )
        self.recipient = CareRecipient(owner_user_id=family.id, full_name="Test Recipient")
        self.session.add_all([self.caregiver, self.recipient])
        self.session.flush()
        self.starts = datetime(2026, 12, 4, 9, tzinfo=UTC)
        self.ends = self.starts + timedelta(hours=2)

    def user(self, username, role_code):
        user = self.user_fixture(username, role_code)
        self.session.add(user)
        return user

    def assert_rejected(self, record):
        with self.assertRaises(IntegrityError), self.session.begin_nested():
            self.session.add(record)
            self.session.flush()

    def request(self, **overrides):
        fields = {
            "care_recipient_id": self.recipient.id,
            "requester_user_id": self.family_id,
            "caregiver_id": self.caregiver.id,
            "need_description": "Synthetic care request",
            "starts_at": self.starts,
            "ends_at": self.ends,
        }
        return ServiceRequest(**(fields | overrides))

    def test_tables_and_seed_roles_match_models(self):
        tables = set(inspect(self.connection).get_table_names())
        self.assertEqual(tables - {"alembic_version"}, set(Base.metadata.tables))
        self.assertEqual(
            set(self.session.scalars(select(Role.code))),
            {"family", "caregiver", "center_manager"},
        )
        with patch.dict("os.environ", {"DATABASE_URL": self.url}):
            command.check(self.config)

    def test_role_and_owner_constraints(self):
        self.assert_rejected(self.user_fixture("family", "family"))
        self.assert_rejected(self.user_fixture("unknown", "unknown"))
        self.assert_rejected(CenterManager(user_id=self.family_id, center_id=self.center_id))
        self.assert_rejected(
            CareRecipient(owner_user_id=self.caregiver.user_id, full_name="Invalid Owner")
        )
        self.assert_rejected(
            Caregiver(
                user_id=self.family_id, center_id=self.center_id,
                full_name="Invalid Account", approximate_area="Example District",
            )
        )
        self.assert_rejected(self.request(requester_user_id=self.other_family_id))

    @staticmethod
    def user_fixture(username, role_code):
        return User(
            username=username, role_code=role_code,
            password_hash="fixture-only", full_name="Test User",
        )

    def test_calendar_rejects_overlaps_and_allows_adjacent_slots(self):
        booked = self.request()
        competing = self.request()
        self.session.add_all([booked, competing])
        self.session.flush()
        self.assertEqual(booked.status, "submitted")
        booked.status = "confirmed"
        self.session.flush()

        self.assert_rejected(self.request(status="confirmed"))
        with self.assertRaises(IntegrityError), self.session.begin_nested():
            competing.status = "confirmed"
            self.session.flush()
        self.assert_rejected(self.request(ends_at=self.starts))

        next_slot = self.request(
            status="confirmed", starts_at=self.ends, ends_at=self.ends + timedelta(hours=1),
        )
        self.session.add(next_slot)
        self.session.flush()
        booked.status = "cancelled"
        self.session.flush()
        competing.status = "confirmed"
        self.session.flush()

    def test_task_status_uses_ordered_history_and_tracks_actor(self):
        task = CareTask(
            care_recipient_id=self.recipient.id, responsible_user_id=self.family_id,
            created_by_user_id=self.family_id, title="Walk", kind="walk",
            scheduled_at=self.starts.astimezone(timezone(timedelta(hours=3, minutes=30))),
        )
        self.session.add(task)
        self.session.flush()
        self.session.refresh(task)
        self.assertEqual(task.scheduled_at.tzinfo, UTC)
        self.assertEqual(task.scheduled_at, self.starts)
        query = text(
            "SELECT status, changed_by_user_id FROM care_task_current_status "
            "WHERE task_id = :task_id"
        )
        params = {"task_id": task.id}
        self.assertEqual(self.session.execute(query, params).one(), ("pending", None))
        self.assert_rejected(TaskStatusEvent(task_id=task.id, status="completed"))
        self.session.add(
            TaskStatusEvent(task_id=task.id, status="needs_follow_up", source="system",
                            changed_at=self.ends)
        )
        self.session.flush()
        self.session.add(
            TaskStatusEvent(task_id=task.id, status="completed",
                            changed_by_user_id=self.family_id, changed_at=self.ends)
        )
        self.session.flush()
        self.assertEqual(
            self.session.execute(query, params).one(), ("completed", self.family_id)
        )
