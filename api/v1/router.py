from fastapi import APIRouter

from api.v1.auth.route import auth_router
from api.v1.bot_prompt.route import bot_prompt_router
from api.v1.category.route import category_router, subcategory_router
from api.v1.checkout.route import checkout_router
from api.v1.conversation.route import conversation_router
from api.v1.facebook_page.route import facebook_page_router
from api.v1.faq.route import faq_router
from api.v1.order.route import delivery_charge_router, order_router
from api.v1.organization.route import organization_router
from api.v1.payment.route import payment_method_router, payment_router
from api.v1.product.route import product_router
from api.v1.role.route import permission_router, role_router
from api.v1.stock.route import stock_router
from api.v1.user.route import user_router

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(auth_router)
v1_router.include_router(organization_router)
v1_router.include_router(user_router)
v1_router.include_router(role_router)
v1_router.include_router(permission_router)
v1_router.include_router(category_router)
v1_router.include_router(subcategory_router)
v1_router.include_router(product_router)
v1_router.include_router(stock_router)
v1_router.include_router(order_router)
v1_router.include_router(delivery_charge_router)
v1_router.include_router(payment_method_router)
v1_router.include_router(payment_router)
v1_router.include_router(facebook_page_router)
v1_router.include_router(conversation_router)
v1_router.include_router(bot_prompt_router)
v1_router.include_router(faq_router)
v1_router.include_router(checkout_router)
