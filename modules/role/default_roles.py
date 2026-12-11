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
        "payment_method.create",
        "payment_method.update",
        "payment_method.delete",
        "payment.create",
        "payment.delete",
        "payment.approve",
        "payment.reject",
        "payment.edit",
        "facebook_page.view",
        "handoff.view",
        "handoff.resolve",
        "conversation.view",
        "faq.view",
        "faq.create",
        "faq.update",
        "faq.delete",
    ],
    "Staff": [
        "organization.view",
        "category.view",
        "product.view",
        "stock.view",
        "order.view",
        "order.create",
        "payment.create",
        "handoff.view",
        "handoff.resolve",
        "faq.view",
    ],
    "Delivery Man": [],
}

# the AI agent's role, made when an organization connects its first Facebook page
BOT_ROLE = "Page Bot"
# what the agent needs: read the catalogue and orders, take orders, hand chats to a person, log chats, read its prompts and the FAQ.
# Never approve money. Bot roles always hold at least these (see sync_permissions).
BOT_PERMISSIONS = {
    "organization.view",
    "category.view",
    "product.view",
    "stock.view",
    "order.view",
    "order.create",
    "handoff.view",
    "handoff.create",
    "conversation.create",
    "bot_prompt.view",
    "faq.view",
}
