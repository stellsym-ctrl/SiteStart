import pytest
import sqlalchemy as sa

from sitestart.core.database import normalize_url, transaction


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql://u:p@host:5432/db", "postgresql+psycopg://u:p@host:5432/db"),
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql+psycopg://host/db", "postgresql+psycopg://host/db"),
    ],
)
def test_normalize_url_selects_psycopg(url, expected):
    assert normalize_url(url) == expected


@pytest.fixture
def scratch_table(engine):
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE scratch (x int)"))
    yield
    with engine.begin() as conn:
        conn.execute(sa.text("DROP TABLE scratch"))


@pytest.mark.usefixtures("scratch_table")
def test_transaction_commits_on_success_and_rolls_back_on_error(engine):
    with transaction(engine) as conn:
        conn.execute(sa.text("INSERT INTO scratch VALUES (1)"))

    with pytest.raises(RuntimeError), transaction(engine) as conn:
        conn.execute(sa.text("INSERT INTO scratch VALUES (2)"))
        raise RuntimeError("program failed halfway")

    with engine.connect() as conn:
        assert conn.execute(sa.text("SELECT x FROM scratch")).scalars().all() == [1]
