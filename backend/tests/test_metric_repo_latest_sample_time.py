"""``get_latest_sample_time`` returns the newest sample inside its bounds (#539)."""

from __future__ import annotations

from datetime import datetime, timedelta

import postgres_db
import pytest
from repositories import metric_repo
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

NOW = datetime(2026, 6, 1, 12, 0, 0)


@pytest.fixture
def add_sample(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    metric_repo.MetricValue.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(postgres_db, "SessionLocal", factory)

    def add(age_seconds, node_id="a", metric_id="ifInOctets"):
        with factory() as session:
            session.add(
                metric_repo.MetricValue(
                    time=NOW - timedelta(seconds=age_seconds),
                    node_id=node_id,
                    metric_id=metric_id,
                    value=1.0,
                )
            )
            session.commit()

    return add


def test_returns_the_newest_sample_inside_inclusive_bounds(add_sample):
    for age in (0, 100, 200, 300, 400):
        add_sample(age)
    start, end = NOW - timedelta(seconds=300), NOW - timedelta(seconds=100)

    assert metric_repo.get_latest_sample_time("a", "ifInOctets", start, end) == end


def test_ignores_older_samples_and_other_series(add_sample):
    add_sample(301)
    add_sample(10, node_id="b")
    add_sample(10, metric_id="ifOutOctets")

    start = NOW - timedelta(seconds=300)
    assert metric_repo.get_latest_sample_time("a", "ifInOctets", start, NOW) is None
