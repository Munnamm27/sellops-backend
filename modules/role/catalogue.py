"""All permission codes. A new module adds its PERMISSIONS here."""

from modules.bot_prompt.permissions import PERMISSIONS as BOT_PROMPT
from modules.category.permissions import PERMISSIONS as CATEGORY
from modules.conversation.permissions import PERMISSIONS as CONVERSATION
from modules.facebook_page.permissions import PERMISSIONS as FACEBOOK_PAGE
from modules.faq.permissions import PERMISSIONS as FAQ
from modules.handoff.permissions import PERMISSIONS as HANDOFF
from modules.order.permissions import PERMISSIONS as ORDER
from modules.organization.permissions import PERMISSIONS as ORGANIZATION
from modules.payment.permissions import PERMISSIONS as PAYMENT
from modules.product.permissions import PERMISSIONS as PRODUCT
from modules.role.permissions import PERMISSIONS as ROLE
from modules.stock.permissions import PERMISSIONS as STOCK
from modules.user.permissions import PERMISSIONS as USER

ALL_PERMISSIONS = {**ORGANIZATION, **USER, **ROLE, **CATEGORY, **PRODUCT, **STOCK, **ORDER, **PAYMENT, **FACEBOOK_PAGE, **HANDOFF, **CONVERSATION, **BOT_PROMPT, **FAQ}
