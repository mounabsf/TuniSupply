from rest_framework import status
from rest_framework.test import APITestCase

from django.contrib.auth import get_user_model

from comptes.models import Profil, Role

from .models import Product, StockMovement


class InventoryApiTests(APITestCase):
    def setUp(self):
        user = self.create_user('inventory-admin', Role.ADMIN)
        self.client.force_authenticate(user=user)
        self.admin = get_user_model().objects.create_superuser(
            username='inventory-admin',
            password='test-pass',
        )
        self.client.force_authenticate(self.admin)
        self.product = Product.objects.create(
            sku='UNI-001',
            name='Cahier A4',
            category='Papeterie',
            unit_price='2.50',
            quantity=8,
            minimum_stock=5,
        )

    def create_user(self, username, role):
        user = get_user_model().objects.create_user(username=username, password='test-pass')
        profile, _ = Profil.objects.get_or_create(user=user)
        profile.role = role
        profile.save(update_fields=['role'])
        return get_user_model().objects.get(pk=user.pk)
    def test_internal_inventory_api_is_admin_only(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get('/api/stock/products/').status_code, status.HTTP_401_UNAUTHORIZED)

        merchant = get_user_model().objects.create_user(username='inventory-merchant')
        Profil.objects.update_or_create(
            user=merchant,
            defaults={"role": Role.COMMERCANT},
        )
        self.client.force_authenticate(merchant)
        self.assertEqual(self.client.get('/api/stock/products/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/stock/dashboard/').status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get('/api/stock/products/').status_code, status.HTTP_200_OK)

    def test_create_product_records_initial_stock(self):
        response = self.client.post(
            '/api/stock/products/',
            {
                'sku': 'UNI-002',
                'name': 'Stylo bleu',
                'category': 'Papeterie',
                'unit_price': '1.20',
                'minimum_stock': 4,
                'initial_quantity': 10,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product = Product.objects.get(sku='UNI-002')
        movement = StockMovement.objects.get(product=product)
        self.assertEqual(product.quantity, 10)
        self.assertEqual(movement.stock_before, 0)
        self.assertEqual(movement.stock_after, 10)

    def test_product_update_does_not_change_tracked_quantity(self):
        response = self.client.patch(
            f'/api/stock/products/{self.product.pk}/',
            {'name': 'Cahier quadrille', 'quantity': 99},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.product.refresh_from_db()
        self.assertEqual(self.product.name, 'Cahier quadrille')
        self.assertEqual(self.product.quantity, 8)

    def test_stock_movements_update_quantity_and_prevent_negative_stock(self):
        response = self.client.post(
            '/api/stock/movements/',
            {
                'product': self.product.pk,
                'movement_type': 'out',
                'quantity': 3,
                'reason': 'Vente',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 5)
        self.assertEqual(response.data['stock_before'], 8)
        self.assertEqual(response.data['stock_after'], 5)

        response = self.client.post(
            '/api/stock/movements/',
            {
                'product': self.product.pk,
                'movement_type': 'out',
                'quantity': 6,
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 5)

    def test_adjustment_can_correct_stock_in_both_directions(self):
        response = self.client.post(
            '/api/stock/movements/',
            {
                'product': self.product.pk,
                'movement_type': 'adjustment',
                'quantity': -2,
                'reason': 'Comptage physique',
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 6)

    def test_search_low_stock_and_dashboard_statistics(self):
        self.client.post(
            '/api/stock/movements/',
            {
                'product': self.product.pk,
                'movement_type': 'out',
                'quantity': 4,
            },
            format='json',
        )

        products = self.client.get('/api/stock/products/?search=cahier&stock_status=low')
        self.assertEqual(products.status_code, status.HTTP_200_OK)
        self.assertEqual(len(products.data), 1)
        self.assertTrue(products.data[0]['is_low_stock'])

        dashboard = self.client.get('/api/stock/dashboard/')
        self.assertEqual(dashboard.status_code, status.HTTP_200_OK)
        self.assertEqual(dashboard.data['total_products'], 1)
        self.assertEqual(dashboard.data['total_units'], 4)
        self.assertEqual(dashboard.data['low_stock_products'], 1)
        self.assertEqual(len(dashboard.data['recent_movements']), 1)

    def test_delete_archives_product_and_preserves_history(self):
        StockMovement.objects.create(
            product=self.product,
            movement_type=StockMovement.MovementType.IN,
            quantity=8,
            stock_before=0,
            stock_after=8,
        )
        response = self.client.delete(f'/api/stock/products/{self.product.pk}/')

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())
        self.product.refresh_from_db()
        self.assertFalse(self.product.is_active)
        self.assertEqual(self.client.get('/api/stock/products/').data, [])
        self.assertEqual(
            len(self.client.get(f'/api/stock/movements/?product={self.product.pk}').data), 1
        )

        response = self.client.post(
            '/api/stock/movements/',
            {
                'product': self.product.pk,
                'movement_type': 'in',
                'quantity': 2,
            },
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_inventory_is_read_only_for_merchants_and_requires_authentication(self):
        self.client.force_authenticate(user=None)
        response = self.client.get('/api/stock/products/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

        merchant = self.create_user('inventory-merchant', Role.COMMERCANT)
        self.client.force_authenticate(user=merchant)
        response = self.client.get('/api/stock/products/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.post(
            '/api/stock/products/',
            {'sku': 'DENIED-01', 'name': 'Produit interdit'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_wholesaler_can_manage_inventory(self):
        wholesaler = self.create_user('inventory-wholesaler', Role.GROSSISTE)
        self.client.force_authenticate(user=wholesaler)
        response = self.client.post(
            '/api/stock/products/',
            {'sku': 'GROSS-01', 'name': 'Produit grossiste', 'initial_quantity': 3},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Product.objects.get(sku='GROSS-01').quantity, 3)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
