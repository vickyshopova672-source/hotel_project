from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import SimpleRouter

from apps.accounts.api.management_views import RoleViewSet, UserViewSet
from apps.audit.api.views import AuditEventViewSet
from apps.booking.api.views import (
    BookingPageViewSet,
    PublicHotelView,
    PublicOffersView,
    PublicRequestView,
)
from apps.catalog.api.views import (
    HotelServiceViewSet,
    ServiceCategoryViewSet,
    ServicePriceViewSet,
    ServiceViewSet,
)
from apps.core.api.views import HealthView
from apps.esti.api.views import EstiFileViewSet, EstiHotelViewSet
from apps.invoicing.api.views import InvoiceViewSet, TouristTaxRateViewSet
from apps.nomenclatures.api.views import (
    AgeGroupViewSet,
    AmenityCategoryViewSet,
    AmenityViewSet,
    CountryViewSet,
    CurrencyViewSet,
    IdentityDocumentTypeViewSet,
    MealPlanViewSet,
    PaymentMethodViewSet,
    VatCategoryViewSet,
    VatRateViewSet,
)
from apps.organizations.api.views import (
    BankAccountViewSet,
    BuildingViewSet,
    CompanyViewSet,
    InvoiceBookViewSet,
    OutletViewSet,
    PropertyOperatorViewSet,
    PropertyViewSet,
    UserAccessView,
)
from apps.parties.api.views import (
    ClientViewSet,
    SupplierBankAccountViewSet,
    SupplierCategoryViewSet,
    SupplierContactViewSet,
    SupplierViewSet,
)
from apps.pricing.api.views import (
    ChildDiscountViewSet,
    ExtraPersonChargeViewSet,
    OccupancyDiscountViewSet,
    PaymentPolicyViewSet,
    PriceQuoteViewSet,
    RateChangeViewSet,
    RatePlanViewSet,
)
from apps.reports.api.views import ReportViewSet
from apps.reservations.api.views import (
    ChargeViewSet,
    GuestViewSet,
    PaymentViewSet,
    ReservationViewSet,
    ReservedRoomViewSet,
    RoomChartViewSet,
    RoomOfferViewSet,
)
from apps.rooms.api.views import RoomOutageViewSet, RoomTypeViewSet, RoomViewSet

router = SimpleRouter()
router.register("users", UserViewSet, basename="user")
router.register("roles", RoleViewSet, basename="role")
router.register("audit-events", AuditEventViewSet, basename="audit-event")
router.register("companies", CompanyViewSet, basename="company")
router.register("bank-accounts", BankAccountViewSet, basename="bank-account")
router.register("invoice-books", InvoiceBookViewSet, basename="invoice-book")
router.register("properties", PropertyViewSet, basename="property")
router.register("property-operators", PropertyOperatorViewSet, basename="property-operator")
router.register("buildings", BuildingViewSet, basename="building")
router.register("outlets", OutletViewSet, basename="outlet")
router.register("countries", CountryViewSet, basename="country")
router.register("currencies", CurrencyViewSet, basename="currency")
router.register("vat-categories", VatCategoryViewSet, basename="vat-category")
router.register("vat-rates", VatRateViewSet, basename="vat-rate")
router.register("payment-methods", PaymentMethodViewSet, basename="payment-method")
router.register("identity-document-types", IdentityDocumentTypeViewSet, basename="identity-document-type")
router.register("meal-plans", MealPlanViewSet, basename="meal-plan")
router.register("age-groups", AgeGroupViewSet, basename="age-group")
router.register("amenity-categories", AmenityCategoryViewSet, basename="amenity-category")
router.register("amenities", AmenityViewSet, basename="amenity")
router.register("room-types", RoomTypeViewSet, basename="room-type")
router.register("rooms", RoomViewSet, basename="room")
router.register("room-outages", RoomOutageViewSet, basename="room-outage")
router.register("service-categories", ServiceCategoryViewSet, basename="service-category")
router.register("services", ServiceViewSet, basename="service")
router.register("hotel-services", HotelServiceViewSet, basename="hotel-service")
router.register("service-prices", ServicePriceViewSet, basename="service-price")
router.register("payment-policies", PaymentPolicyViewSet, basename="payment-policy")
router.register("rate-plans", RatePlanViewSet, basename="rate-plan")
router.register("rate-changes", RateChangeViewSet, basename="rate-change")
router.register("occupancy-discounts", OccupancyDiscountViewSet, basename="occupancy-discount")
router.register("extra-person-charges", ExtraPersonChargeViewSet, basename="extra-person-charge")
router.register("child-discounts", ChildDiscountViewSet, basename="child-discount")
router.register("price-quotes", PriceQuoteViewSet, basename="price-quote")
router.register("reservations", ReservationViewSet, basename="reservation")
router.register("reserved-rooms", ReservedRoomViewSet, basename="reserved-room")
router.register("room-chart", RoomChartViewSet, basename="room-chart")
router.register("payments", PaymentViewSet, basename="payment")
router.register("charges", ChargeViewSet, basename="charge")
router.register("guests", GuestViewSet, basename="guest")
router.register("booking-pages", BookingPageViewSet, basename="booking-page")
router.register("esti/hotels", EstiHotelViewSet, basename="esti-hotel")
router.register("esti/files", EstiFileViewSet, basename="esti-file")
router.register("room-offers", RoomOfferViewSet, basename="room-offer")
router.register("invoices", InvoiceViewSet, basename="invoice")
router.register("tourist-tax-rates", TouristTaxRateViewSet, basename="tourist-tax-rate")
router.register("reports", ReportViewSet, basename="report")
router.register("clients", ClientViewSet, basename="client")
router.register("supplier-categories", SupplierCategoryViewSet, basename="supplier-category")
router.register("suppliers", SupplierViewSet, basename="supplier")
router.register("supplier-contacts", SupplierContactViewSet, basename="supplier-contact")
router.register("supplier-bank-accounts", SupplierBankAccountViewSet, basename="supplier-bank-account")

api_v1 = [
    path("health/", HealthView.as_view(), name="health"),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("auth/", include("apps.accounts.api.urls")),
    path("user-access/<uuid:public_id>/", UserAccessView.as_view(), name="user-access"),
    # Without login: apps.booking
    path("public/hotels/<slug:slug>/", PublicHotelView.as_view(), name="public-hotel"),
    path("public/hotels/<slug:slug>/offers/", PublicOffersView.as_view(), name="public-offers"),
    path("public/hotels/<slug:slug>/requests/", PublicRequestView.as_view(), name="public-requests"),
    *router.urls,
]

urlpatterns = [
    # The technical admin has no login of its own: that one would skip the lockout and the second step.
    path("admin/login/", RedirectView.as_view(url="/login")),
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
]

if settings.DEBUG:
    urlpatterns += [
        path("api/v1/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="api-docs"),
    ]
