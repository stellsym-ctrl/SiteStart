import pytest

from sitestart.core import settings_store


def test_unsaved_setting_reads_as_its_default(conn):
    assert settings_store.get(conn, settings_store.DEFAULT_MINIMUM_VALUE) == 25000


def test_saved_value_round_trips_as_json(conn):
    categories = ["Kitchen", "Bathroom", "Roofing"]
    settings_store.save(conn, settings_store.CATEGORIES, categories)
    assert settings_store.get(conn, settings_store.CATEGORIES) == categories


def test_saving_again_replaces_the_value(conn):
    settings_store.save(conn, settings_store.DEFAULT_MINIMUM_VALUE, 30000)
    settings_store.save(conn, settings_store.DEFAULT_MINIMUM_VALUE, 50000)
    assert settings_store.get(conn, settings_store.DEFAULT_MINIMUM_VALUE) == 50000


def test_get_all_merges_saved_values_over_defaults(conn):
    settings_store.save(conn, settings_store.ALERT_EMAIL, "me@example.com")
    everything = settings_store.get_all(conn)
    assert everything[settings_store.ALERT_EMAIL] == "me@example.com"
    assert everything[settings_store.DEFAULT_MINIMUM_VALUE] == 25000
    assert set(everything) == set(settings_store.DEFAULTS)


def test_unknown_names_are_rejected(conn):
    with pytest.raises(KeyError, match="minimum_valu"):
        settings_store.get(conn, "minimum_valu")
    with pytest.raises(KeyError):
        settings_store.save(conn, "minimum_valu", 1)
