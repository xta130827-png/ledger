from django.contrib.admin.sites import site
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from core.testing import Base
from masterdata import choices
from masterdata.models import Product, Restaurant, School


class ChoicesTests(TestCase):
    def setUp(self):
        self.base = Base()

    def test_entry_lists_only_active(self):
        closed = School.objects.create(name="二中", active=False)
        Restaurant.objects.create(school=closed, name="一楼")
        self.assertEqual(list(choices.active_restaurants()), [self.base.restaurant])
        self.base.product.active = False
        self.base.product.save()
        self.assertEqual(list(choices.products_of(self.base.supplier.pk)), [])
        self.assertEqual(list(choices.products_of("abc")), [])

    def test_grouped_choices_mark_inactive(self):
        self.base.product.active = False
        self.base.product.save()
        (group, items), = choices.product_choices()
        self.assertEqual(group, "供应商A")
        self.assertEqual(items, [(self.base.product.pk, "大米/斤（已停用）")])


class ProductAdminTests(TestCase):
    def test_referenced_product_fields_locked(self):
        base = Base()
        product_admin = site._registry[Product]
        request = RequestFactory().get("/")
        request.user = User.objects.create_superuser("admin", password="x")
        self.assertEqual(product_admin.get_readonly_fields(request, base.product), [])
        base.sale("1", "1").delete()  # 已删除的记录也算引用
        self.assertEqual(product_admin.get_readonly_fields(request, base.product),
                         ["supplier", "name", "spec", "unit"])
