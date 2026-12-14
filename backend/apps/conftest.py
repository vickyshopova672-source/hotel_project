import pytest
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.accounts.models import Role
from apps.organizations.models import Company, Property, UserAccess
from conftest import STRONG_PASSWORD

ALL_CODES = [
    "companies.manage",
    "companies.view",
    "properties.manage",
    "properties.view",
    "users.manage",
    "users.view",
]


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_login(user)
    return client


@pytest.fixture
def superadmin():
    return account_services.create_superadmin(
        email="boss@example.com", first_name="Boss", last_name="Hotel", password=STRONG_PASSWORD
    )


@pytest.fixture
def boss(superadmin):
    return client_for(superadmin)


# Numbers with a valid check digit, not of real companies we work with.
@pytest.fixture
def alpha():
    return Company.objects.create(name="Alpha", eik="123456786")


@pytest.fixture
def beta():
    return Company.objects.create(name="Beta", eik="100000001")


@pytest.fixture
def hotel():
    return Property.objects.create(name="Hotel Rila")


@pytest.fixture
def other_hotel():
    return Property.objects.create(name="Hotel Pirin")


@pytest.fixture
def make_manager(make_user):
    """A user with every right, but only for the given companies and hotels."""

    def _make(email="manager@example.com", *, companies=(), properties=(), codes=ALL_CODES, **access):
        user = make_user(email)
        role, _ = Role.objects.get_or_create(name=f"Role {email}", defaults={"permissions": codes})
        user.roles.add(role)
        record = UserAccess.objects.create(user=user, **access)
        record.companies.set(companies)
        record.properties.set(properties)
        return user

    return _make
