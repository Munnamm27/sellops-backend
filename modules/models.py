"""Every table, imported in one place so Alembic and tests see them all."""

from modules.auth.models import RefreshToken
from modules.bot_prompt.models import BotPrompt
from modules.category.models import Category, Subcategory
from modules.conversation.models import Conversation, ConversationMessage
from modules.facebook_page.models import FacebookPage
from modules.faq.models import Faq
from modules.handoff.models import Handoff
from modules.order.models import DeliveryCharge, Order, OrderItem
from modules.organization.models import Organization
from modules.payment.models import Payment, PaymentMethod
from modules.product.models import Product, ProductImageEmbedding, ProductVariant
from modules.role.models import Permission, Role, RolePermission
from modules.stock.models import StockMovement
from modules.user.models import User
