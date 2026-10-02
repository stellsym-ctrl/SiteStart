from datetime import date

import sqlalchemy as sa

from sitestart.core.database import transaction
from sitestart.core.models import lists
from sitestart.customers import repository as customers
from sitestart.customers.repository import CustomerRecord
from sitestart.lists import repository as list_store
from sitestart.scheduler import mark_sent

WEEK = date(2026, 9, 20)


def setup(engine, monkeypatch):
    monkeypatch.setattr(mark_sent, "transaction", lambda: transaction(engine))
    with engine.begin() as conn:
        for name, email in (("A", "a@example.test"), ("B", "b@example.test")):
            customer_id = customers.save_customer(conn, CustomerRecord(name, [email]))
            list_store.save_draft(conn, customer_id, WEEK, [])


def statuses(engine):
    with engine.connect() as conn:
        return sorted(conn.execute(sa.select(lists.c.status)).scalars())


def test_marks_every_list_of_the_week_sent(committing_engine, monkeypatch, capsys):
    setup(committing_engine, monkeypatch)
    assert mark_sent.main(["--week", "2026-09-20"]) == 0
    assert statuses(committing_engine) == ["Sent", "Sent"]
    assert "Marked 2 lists sent" in capsys.readouterr().out


def test_marks_one_customers_list_sent(committing_engine, monkeypatch):
    setup(committing_engine, monkeypatch)
    assert mark_sent.main(["--week", "2026-09-20", "--customer", "B@example.test"]) == 0
    assert statuses(committing_engine) == ["Draft", "Sent"]


def test_an_unknown_customer_is_an_error(committing_engine, monkeypatch, capsys):
    setup(committing_engine, monkeypatch)
    assert mark_sent.main(["--week", "2026-09-20", "--customer", "nobody@example.test"]) == 1
    assert "No customer" in capsys.readouterr().err
