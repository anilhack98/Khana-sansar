from decimal import Decimal

from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from accounts.models import User, UserProfile
from marketplace.models import Cart, Tax
from menu.models import Category, FoodItem
from orders.models import Order
from vendor.models import Vendor


def make_test_image(name='test.png'):
    # Minimal 1x1 PNG bytes
    png_bytes = (
        b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
        b'\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00'
        b'\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82'
    )
    return SimpleUploadedFile(name, png_bytes, content_type='image/png')


class KhanaSansarEndToEndTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            first_name='Asha',
            last_name='Thapa',
            username='asha',
            email='asha@example.com',
            password='StrongPassword123!',
        )
        self.customer.role = User.CUSTOMER
        self.customer.is_active = True
        self.customer.save()

        self.other_customer = User.objects.create_user(
            first_name='Bikash',
            last_name='Rai',
            username='bikash',
            email='bikash@example.com',
            password='StrongPassword123!',
        )
        self.other_customer.role = User.CUSTOMER
        self.other_customer.is_active = True
        self.other_customer.save()

        self.vendor_user_a = User.objects.create_user(
            first_name='Ram',
            last_name='Shrestha',
            username='ram_vendor',
            email='ram@example.com',
            password='StrongPassword123!',
        )
        self.vendor_user_a.role = User.VENDOR
        self.vendor_user_a.is_active = True
        self.vendor_user_a.save()
        self.vendor_a = Vendor.objects.create(
            user=self.vendor_user_a,
            user_profile=self.vendor_user_a.profile,
            vendor_name='Momo House',
            vendor_slug=f'momo-house-{self.vendor_user_a.id}',
            vendor_license=make_test_image('lic_a.png'),
            is_approved=True,
        )

        self.vendor_user_b = User.objects.create_user(
            first_name='Sita',
            last_name='Karki',
            username='sita_vendor',
            email='sita@example.com',
            password='StrongPassword123!',
        )
        self.vendor_user_b.role = User.VENDOR
        self.vendor_user_b.is_active = True
        self.vendor_user_b.save()
        self.vendor_b = Vendor.objects.create(
            user=self.vendor_user_b,
            user_profile=self.vendor_user_b.profile,
            vendor_name='Thakali Kitchen',
            vendor_slug=f'thakali-kitchen-{self.vendor_user_b.id}',
            vendor_license=make_test_image('lic_b.png'),
            is_approved=True,
        )

        self.cat_a = Category.objects.create(
            vendor=self.vendor_a,
            category_name='Momo',
            slug=f'momo-{self.vendor_a.id}',
        )
        self.cat_b = Category.objects.create(
            vendor=self.vendor_b,
            category_name='Momo',
            slug=f'momo-{self.vendor_b.id}',
        )
        self.food_a = FoodItem.objects.create(
            vendor=self.vendor_a,
            category=self.cat_a,
            food_title='Buff Momo',
            slug=f'buff-momo-{self.vendor_a.id}',
            price=Decimal('200.00'),
            image=make_test_image('food_a.png'),
        )
        self.food_b = FoodItem.objects.create(
            vendor=self.vendor_b,
            category=self.cat_b,
            food_title='Buff Momo',
            slug=f'buff-momo-{self.vendor_b.id}',
            price=Decimal('300.00'),
            image=make_test_image('food_b.png'),
        )
        self.tax = Tax.objects.create(tax_type='VAT', tax_percentage=Decimal('13.00'), is_active=True)

    def test_signal_creates_user_profile(self):
        self.assertTrue(UserProfile.objects.filter(user=self.customer).exists())

    def test_customer_registration_and_activation_email(self):
        resp = self.client.post(
            reverse('registerUser'),
            {
                'first_name': 'Nima',
                'last_name': 'Sherpa',
                'username': 'nima',
                'email': 'nima@example.com',
                'phone_number': '9800000000',
                'address': 'Kathmandu',
                'password': 'StrongPassword123!',
                'confirm_password': 'StrongPassword123!',
            },
        )
        self.assertEqual(resp.status_code, 302)
        user = User.objects.get(email='nima@example.com')
        self.assertFalse(user.is_active)
        self.assertEqual(len(mail.outbox), 1)

        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        activate_resp = self.client.get(reverse('activate', args=[uid, token]))
        self.assertEqual(activate_resp.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.is_active)

    def test_vendor_idor_protection_on_category(self):
        self.client.force_login(self.vendor_user_a)
        resp = self.client.post(reverse('delete_category', args=[self.cat_b.id]))
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(Category.objects.filter(id=self.cat_b.id).exists())

    def test_cart_requires_post_and_computes_decimal_tax(self):
        self.client.force_login(self.customer)
        get_resp = self.client.get(reverse('add_to_cart', args=[self.food_a.id]))
        self.assertEqual(get_resp.status_code, 405)

        resp = self.client.post(reverse('add_to_cart', args=[self.food_a.id]))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['cart_counter'], 1)
        self.assertEqual(data['cart_amount']['subtotal'], '200.00')
        self.assertEqual(data['cart_amount']['grand_total'], '226.00')

    def test_multi_vendor_cod_order_and_vendor_isolation(self):
        self.client.force_login(self.customer)
        Cart.objects.create(user=self.customer, fooditem=self.food_a, quantity=2)  # 400
        Cart.objects.create(user=self.customer, fooditem=self.food_b, quantity=1)  # 300

        place_resp = self.client.post(
            reverse('place_order'),
            {
                'first_name': 'Asha',
                'last_name': 'Thapa',
                'phone': '9811111111',
                'email': 'asha@example.com',
                'address': 'Patan',
                'country': 'Nepal',
                'state': 'Bagmati',
                'city': 'Lalitpur',
                'pin_code': '44700',
                'payment_method': 'COD',
            },
        )
        self.assertEqual(place_resp.status_code, 200)
        order = Order.objects.get(user=self.customer)
        self.assertEqual(order.total, Decimal('791.00'))  # 700 + 13% VAT (91)

        cod_resp = self.client.post(reverse('confirm_cod', args=[order.order_number]))
        self.assertEqual(cod_resp.status_code, 302)
        order.refresh_from_db()
        self.assertTrue(order.is_ordered)
        self.assertEqual(Cart.objects.filter(user=self.customer).count(), 0)

        # Vendor slices calculated cleanly without any global request_object
        slice_a = order.get_total_by_vendor(self.vendor_a)
        slice_b = order.get_total_by_vendor(self.vendor_b)
        self.assertEqual(slice_a['subtotal'], Decimal('400.00'))
        self.assertEqual(slice_a['grand_total'], Decimal('452.00'))
        self.assertEqual(slice_b['subtotal'], Decimal('300.00'))
        self.assertEqual(slice_b['grand_total'], Decimal('339.00'))

        # Another customer cannot read Asha's order (IDOR blocked)
        self.client.force_login(self.other_customer)
        idor_resp = self.client.get(reverse('order_detail', args=[order.order_number]))
        self.assertEqual(idor_resp.status_code, 404)

    def test_statement_renders_and_exports_csv(self):
        self.client.force_login(self.vendor_user_a)
        resp = self.client.get(reverse('vendor_statement'))
        self.assertEqual(resp.status_code, 200)
        csv_resp = self.client.get(reverse('vendor_statement') + '?export=csv')
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp['Content-Type'], 'text/csv')
