import pytest
from pydantic import ValidationError

from app.schemas.organization import OrganizationCreate


def test_org_name_is_stripped():
    assert OrganizationCreate(name="  TechStore  ").name == "TechStore"


def test_org_name_whitespace_only_is_rejected():
    with pytest.raises(ValidationError):
        OrganizationCreate(name="   ")
