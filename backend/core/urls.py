"""
URL configuration for core project.
"""

from django.contrib import admin
from django.urls import path, include

from django.conf import settings
from django.conf.urls.static import static

from rest_framework.routers import DefaultRouter

# =====================================================
# PRODUCTION
# =====================================================

from production.views import (
    ProductionViewSet,
    ProductionRequestViewSet,
    ProductionBatchViewSet,
    BatchStageViewSet,
)

# =====================================================
# PACKING / INSPECTION
# =====================================================

from packing.views import (
    InspectionViewSet,
    InspectionPrefillView,
    PacketViewSet,
    ScrapLogViewSet,
)

# =====================================================
# FINISHED STOCK
# =====================================================

from finished_stock.views import (
    FinishedStockPacketViewSet,
    FinishedStockMovementViewSet,
    StockReworkOperationViewSet,
)

# =====================================================
# DISPATCH
# =====================================================

from dispatch.views import (
    DispatchViewSet,
)

# =====================================================
# SALES
# =====================================================

from sales.views import (
    PendingSalesOrderLineViewSet,
    SalesOrderLineViewSet,
    SalesOrderViewSet,
)

# =====================================================
# INVOICING
# =====================================================

from invoicing.views import (
    SalesInvoiceViewSet,
    PaymentViewSet,
)

# =====================================================
# RAW MATERIALS
# =====================================================

from raw_materials.views import (
    RawMaterialViewSet,
)

# =====================================================
# RECIPES
# =====================================================

from recipes.views import (
    RecipeViewSet,
)

# =====================================================
# SAMPLING
# =====================================================

from sampling.views import (
    DevelopmentSampleViewSet,
)
from activity_log.views import (
    ActivityLogViewSet,
)
from company.views import CompanyProfileChangeViewSet, CompanyProfileView, SetupStatusView
from users.views import UserViewSet
from alerts.views import AlertViewSet


router = DefaultRouter()
router.register(r"company-profile/changes", CompanyProfileChangeViewSet, basename="company-profile-change")
router.register(r"users", UserViewSet, basename="user")
router.register(
    r"alerts",
    AlertViewSet,
    basename="alert",
)
router.register(
    r"activity-logs",
    ActivityLogViewSet,
    basename="activity-log",
)

# =====================================================
# PRODUCTION
# =====================================================

router.register(
    r"production-requests",
    ProductionRequestViewSet,
    basename="production-request",
)

router.register(
    r"production",
    ProductionViewSet,
    basename="production",
)

router.register(
    r"production-batches",
    ProductionBatchViewSet,
    basename="production-batch",
)

router.register(
    r"batch-stages",
    BatchStageViewSet,
    basename="batch-stage",
)


# =====================================================
# INSPECTION / PACKING
# =====================================================

router.register(
    r"inspections",
    InspectionViewSet,
    basename="inspection",
)

router.register(
    r"packets",
    PacketViewSet,
    basename="packet",
)

router.register(
    r"scrap-logs",
    ScrapLogViewSet,
    basename="scrap-log",
)

router.register(
    r"scraps",
    ScrapLogViewSet,
    basename="scrap",
)

# =====================================================
# FINISHED STOCK
# =====================================================

router.register(
    r"stock",
    FinishedStockPacketViewSet,
    basename="stock",
)

router.register(
    r"stock-movements",
    FinishedStockMovementViewSet,
    basename="stock-movement",
)

router.register(
    r"stock-rework",
    StockReworkOperationViewSet,
    basename="stock-rework",
)

# =====================================================
# DISPATCH
# =====================================================

router.register(
    r"dispatch",
    DispatchViewSet,
    basename="dispatch",
)

# =====================================================
# SALES
# =====================================================

router.register(
    r"sales-orders",
    SalesOrderViewSet,
    basename="sales-order",
)

router.register(
    r"sales-order-lines",
    SalesOrderLineViewSet,
    basename="sales-order-line",
)

router.register(
    r"pending-sales-order-lines",
    PendingSalesOrderLineViewSet,
    basename="pending-sales-order-lines",
)
    
# =====================================================
# INVOICING
# =====================================================

router.register(
    r"invoices",
    SalesInvoiceViewSet,
    basename="invoice",
)

router.register(
    r"payments",
    PaymentViewSet,
    basename="payment",
)

# =====================================================
# RAW MATERIALS
# =====================================================

router.register(
    r"raw-materials",
    RawMaterialViewSet,
)

# =====================================================
# RECIPES
# =====================================================

router.register(
    r"recipes",
    RecipeViewSet,
)

# =====================================================
# DEVELOPMENT SAMPLES
# =====================================================

router.register(
    r"development-samples",
    DevelopmentSampleViewSet,
)


# =====================================================
# URL PATTERNS
# =====================================================

urlpatterns = [
    path("api/company-profile/", CompanyProfileView.as_view(), name="company-profile"),
    path("api/setup-status/", SetupStatusView.as_view(), name="setup-status"),

    path(
        "admin/",
        admin.site.urls
    ),

    path(
        "api/",
        include(router.urls)
    ),

    path(
        "api/dashboard/",
        include("dashboard.urls"),
    ),

    path(
        "api/auth/",
        include("authentication.urls"),
    ),

    path(
        "api/",
        include("customers.urls"),
    ),

    path(
        "api/",
        include("product_master.urls"),
    ),

    path(
        "api/",
        include("inventory.urls"),
    ),

    path(
        "api/",
        include("grn.urls"),
    ),

    path(
        "api/",
        include("vendors.urls"),
    ),

    path(
        "api/",
        include("raw_materials.urls"),
    ),

    path(
        "api/",
        include("purchases.urls"),
    ),
    path(
        "api/",
        include("packing.urls"),
    ),

]

urlpatterns += static(
    settings.MEDIA_URL,
    document_root=settings.MEDIA_ROOT,
)

