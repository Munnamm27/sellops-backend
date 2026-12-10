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
        "order.view",
        "order.create",
        "order.confirm",
        "order.send_to_delivery",
        "order.deliver",
        "order.cancel",
        "delivery_charge.update",
    ],
    "Staff": [
        "organization.view",
        "category.view",
        "product.view",
        "stock.view",
        "order.view",
        "order.create",
    ],
    "Delivery Man": [],
}
