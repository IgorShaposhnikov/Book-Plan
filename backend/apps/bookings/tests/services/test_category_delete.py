import time
from concurrent.futures import ThreadPoolExecutor
from queue import Queue

import pytest
from django.db import connection, connections, transaction

from apps.bookings.exceptions import CategoryInUse
from apps.bookings.models import Category, Resource, ResourceKind, ResourceStatus
from apps.bookings.services import category_delete


@pytest.mark.django_db(transaction=True)
def test_category_delete_waits_for_concurrent_unarchiving() -> None:
    """Функция, проверяющая запрет удаления при параллельной разархивации объявления"""

    category = Category.objects.create(name="Rooms", slug="rooms")
    resource = Resource.objects.create(
        name="Room",
        kind=ResourceKind.HOTEL_ROOM,
        capacity=2,
        category=category,
        status=ResourceStatus.ARCHIVED,
    )
    worker_pids = Queue()

    def delete_category() -> None:
        """Функция, запускающая удаление категории в отдельном соединении"""

        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                worker_pids.put(cursor.fetchone()[0])
            category_delete(category_id=category.pk)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as executor:
        with transaction.atomic():
            Resource.objects.filter(pk=resource.pk).update(status=ResourceStatus.ACTIVE)
            future = executor.submit(delete_category)
            worker_pid = worker_pids.get(timeout=10)
            deadline = time.monotonic() + 10
            while True:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))", [worker_pid]
                    )
                    if cursor.fetchone()[0]:
                        break
                assert (
                    time.monotonic() < deadline
                ), "Category deletion did not wait for the resource"
                time.sleep(0.01)
        with pytest.raises(CategoryInUse):
            future.result(timeout=10)

    assert Category.objects.filter(pk=category.pk).exists()
    resource.refresh_from_db()
    assert resource.status == ResourceStatus.ACTIVE
    assert resource.category_id == category.pk
