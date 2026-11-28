import pytest

from database.urls import describe, to_sqlalchemy_url


@pytest.mark.parametrize(
    "raw",
    ["postgresql://u:p@h/d", "postgres://u:p@h/d", "postgresql+psycopg://u:p@h/d", "postgresql+psycopg2://u:p@h/d"],
)
def test_normalized_to_psycopg3(raw):
    assert to_sqlalchemy_url(raw).drivername == "postgresql+psycopg"


def test_other_driver_rejected():
    with pytest.raises(ValueError):
        to_sqlalchemy_url("mysql://u:p@h/d")


def test_describe_never_leaks_password_or_host():
    label = describe(to_sqlalchemy_url("postgresql://role:s3cret@db.example:5432/base"))
    assert label == "role@base"
    assert "s3cret" not in label and "db.example" not in label
