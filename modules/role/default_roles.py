"""Roles every new organization starts with."""

from modules.role.catalogue import ALL_PERMISSIONS

OWNER = "Owner"

DEFAULT_ROLES = {
    OWNER: list(ALL_PERMISSIONS),
    "Manager": [
        "organization.view",
        "user.view",
        "user.create",
        "user.update",
        "role.view",
        "category.view",
        "category.create",
        "category.update",
        "product.view",
        "product.create",
        "product.update",
        "stock.view",
        "stock.adjust",
    ],
    "Staff": ["organization.view", "category.view", "product.view", "stock.view"],
    "Delivery Man": [],
}
