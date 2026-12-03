from django.urls import path
from rest_framework.routers import SimpleRouter

from apps.bookings.apis import (
    BookingDetailApi,
    BookingListApi,
    CategoryCreateApi,
    CategoryDeleteApi,
    CategoryDetailApi,
    CategoryListApi,
    CategoryUpdateApi,
)
from apps.bookings.views import AdminListingListApi, BookingViewSet
from apps.common.apis import api_methods

router = SimpleRouter()
router.register("bookings", BookingViewSet, basename="booking")

urlpatterns = [
    path("admin/bookings/", BookingListApi.as_view(), name="admin-booking-list"),
    path(
        "admin/bookings/<str:booking_id>/",
        BookingDetailApi.as_view(),
        name="admin-booking-detail",
    ),
    path("admin/listings/", AdminListingListApi.as_view(), name="admin-listing-list"),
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
]
