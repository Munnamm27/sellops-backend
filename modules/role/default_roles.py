"""Roles every new organization starts with."""

from modules.role.catalogue import ALL_PERMISSIONS

OWNER = "Owner"

DEFAULT_ROLES = {
    OWNER: list(ALL_PERMISSIONS),
    "Manager": ["organization.view", "user.view", "user.create", "user.update", "role.view"],
    "Staff": ["organization.view"],
    "Delivery Man": [],
}
