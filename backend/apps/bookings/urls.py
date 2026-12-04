from django.urls import path
from rest_framework.routers import SimpleRouter

from apps.bookings.apis import (
    BookingDetailApi,
    BookingListApi,
    CatalogListingListApi,
    CategoryCreateApi,
    CategoryDeleteApi,
    CategoryDetailApi,
    CategoryListApi,
    CategoryUpdateApi,
    ListingListApi,
    ProviderListingListApi,
    ReferenceCreateApi,
    ReferenceDeleteApi,
    ReferenceListApi,
    ReferenceUpdateApi,
)
from apps.bookings.views import BookingViewSet
from apps.common.apis import api_methods

router = SimpleRouter()
router.register("bookings", BookingViewSet, basename="booking")

urlpatterns = [
    path(
        "admin/references/",
        api_methods(methods={"GET": ReferenceListApi, "POST": ReferenceCreateApi}),
        name="admin-reference-list",
    ),
    path(
        "admin/references/<str:reference_id>/",
        api_methods(methods={"PATCH": ReferenceUpdateApi, "DELETE": ReferenceDeleteApi}),
        name="admin-reference-detail",
    ),
    path("admin/bookings/", BookingListApi.as_view(), name="admin-booking-list"),
    path(
        "admin/bookings/<str:booking_id>/",
        BookingDetailApi.as_view(),
        name="admin-booking-detail",
    ),
    path("admin/listings/", ListingListApi.as_view(), name="admin-listing-list"),
    path(
        "admin/categories/",
        api_methods(methods={"GET": CategoryListApi, "POST": CategoryCreateApi}),
        name="admin-category-list",
    ),
    path(
        "admin/categories/<str:category_id>/",
        api_methods(
            methods={
                "GET": CategoryDetailApi,
                "PATCH": CategoryUpdateApi,
                "DELETE": CategoryDeleteApi,
            }
        ),
        name="admin-category-detail",
    ),
    *router.urls,
    path("listings/", CatalogListingListApi.as_view(), name="catalog-listing-list"),
    path("provider/listings/", ProviderListingListApi.as_view(), name="provider-listing-list"),
]
