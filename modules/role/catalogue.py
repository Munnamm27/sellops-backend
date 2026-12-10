"""All permission codes. A new module adds its PERMISSIONS here."""

from modules.organization.permissions import PERMISSIONS as ORGANIZATION
from modules.role.permissions import PERMISSIONS as ROLE
from modules.user.permissions import PERMISSIONS as USER

ALL_PERMISSIONS = {**ORGANIZATION, **USER, **ROLE}
