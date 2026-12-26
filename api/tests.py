"""
Tests automatisés pour l'API Bibliothèque
Usage : python manage.py test api
"""
from rest_framework.test import APITestCase
from rest_framework import status
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from io import StringIO
from unittest import mock
from .models import Auteur, Tag, Livre, Emprunt
from .services import LivreIndisponible, emprunter_livre
import datetime


class AuteurTests(APITestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('admin', 'admin@test.com', 'Admin1234!')
        self.user = User.objects.create_user('user', 'user@test.com', 'User1234!')
        self.auteur = Auteur.objects.create(nom='Victor Hugo', nationalite='Française')

    def test_list_auteurs_anonymous(self):
        """Lecture libre pour les anonymes"""
        response = self.client.get('/api/auteurs/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_create_auteur_authenticated(self):
        """Création nécessite une authentification"""
        self.client.force_authenticate(user=self.user)
        data = {'nom': 'Albert Camus', 'nationalite': 'Française'}
        response = self.client.post('/api/auteurs/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_auteur_anonymous_fails(self):
        """Création refusée sans authentification"""
        data = {'nom': 'Molière', 'nationalite': 'Française'}
        response = self.client.post('/api/auteurs/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_stats_endpoint(self):
        """Endpoint stats accessible"""
        response = self.client.get('/api/auteurs/stats/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('total_auteurs', response.data)


class LivreTests(APITestCase):

    def setUp(self):
        self.admin = User.objects.create_superuser('admin', 'admin@test.com', 'Admin1234!')
        self.user = User.objects.create_user('user', 'user@test.com', 'User1234!')
        self.auteur = Auteur.objects.create(nom='Albert Camus', nationalite='Française', biographie='Écrivain.')
        self.livre = Livre.objects.create(
            titre="L'Étranger", isbn='9782070360024',
            annee_publication=1942, categorie='roman',
            auteur=self.auteur, cree_par=self.admin
        )

    def test_list_livres(self):
        response = self.client.get('/api/livres/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_create_livre_authenticated(self):
        self.client.force_authenticate(user=self.user)
        data = {
            'titre': 'La Peste', 'isbn': '9782070360178',
            'annee_publication': 1947, 'categorie': 'roman',
            'auteur_id': self.auteur.id
        }
        response = self.client.post('/api/livres/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_isbn_validation(self):
        self.client.force_authenticate(user=self.user)
        data = {
            'titre': 'Mauvais ISBN', 'isbn': 'INVALID',
            'annee_publication': 2000, 'categorie': 'roman',
            'auteur_id': self.auteur.id
        }
        response = self.client.post('/api/livres/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_emprunter_livre(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(f'/api/livres/{self.livre.id}/emprunter/')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.livre.refresh_from_db()
        self.assertFalse(self.livre.disponible)

    def test_emprunter_livre_indisponible(self):
        self.livre.disponible = False
        self.livre.save()
        self.client.force_authenticate(user=self.user)
        response = self.client.post(f'/api/livres/{self.livre.id}/emprunter/')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_filtres_categorie(self):
        response = self.client.get('/api/livres/?categorie=roman')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_search(self):
        response = self.client.get('/api/livres/?search=Camus')
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class AuthTests(APITestCase):

    def setUp(self):
        cache.clear()  # compteurs de limitation de débit

    def test_register(self):
        data = {
            'username': 'nouveau', 'email': 'nouveau@test.com',
            'password': 'Baobab-Teranga-42', 'password_confirm': 'Baobab-Teranga-42'
        }
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_obtain_token(self):
        User.objects.create_user('testuser', password='Test1234!')
        data = {'username': 'testuser', 'password': 'Test1234!'}
        response = self.client.post('/api/auth/token/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_me_authenticated(self):
        user = User.objects.create_user('meuser', password='Me1234!')
        self.client.force_authenticate(user=user)
        response = self.client.get('/api/auth/me/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'meuser')

    def test_register_refuse_mot_de_passe_faible(self):
        data = {'username': 'faible', 'password': 'password', 'password_confirm': 'password'}
        response = self.client.post('/api/auth/register/', data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(User.objects.filter(username='faible').exists())

    def test_connexion_limitee_en_debit(self):
        data = {'username': 'inconnu', 'password': 'faux'}
        codes = [
            self.client.post('/api/auth/token/', data, format='json').status_code
            for _ in range(11)
        ]
        self.assertEqual(codes[:10], [status.HTTP_401_UNAUTHORIZED] * 10)
        self.assertEqual(codes[10], status.HTTP_429_TOO_MANY_REQUESTS)


class EmpruntTests(APITestCase):

    def setUp(self):
        self.alice = User.objects.create_user('alice', password='Alice1234!')
        self.bob = User.objects.create_user('bob', password='Bob1234!')
        self.auteur = Auteur.objects.create(nom='Mariama Bâ')
        self.livre = Livre.objects.create(
            titre='Une si longue lettre', isbn='9782708704176',
            annee_publication=1979, auteur=self.auteur, cree_par=self.alice,
        )
        self.url = f'/api/livres/{self.livre.id}'
        self.demain = datetime.date.today() + datetime.timedelta(days=2)

    def test_date_invalide_renvoie_400(self):
        self.client.force_authenticate(self.alice)
        for date in ('pas-une-date', '2000-01-01'):
            response = self.client.post(
                f'{self.url}/emprunter/', {'date_retour_prevue': date}, format='json')
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.livre.refresh_from_db()
        self.assertTrue(self.livre.disponible)

    def test_emprunt_concurrent_refuse(self):
        """Les deux requêtes ont lu « disponible=True » avant d'écrire."""
        copie_perimee = Livre.objects.get(pk=self.livre.pk)
        emprunter_livre(self.alice, self.livre, self.demain)
        self.assertTrue(copie_perimee.disponible)
        with self.assertRaises(LivreIndisponible):
            emprunter_livre(self.bob, copie_perimee, self.demain)
        self.assertEqual(Emprunt.objects.filter(rendu=False).count(), 1)

    def test_cycle_emprunt_restitution(self):
        self.client.force_authenticate(self.alice)
        self.client.post(f'{self.url}/emprunter/')
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.post(f'{self.url}/rendre/').status_code, 400)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.post(f'{self.url}/rendre/').status_code, 200)
        self.livre.refresh_from_db()
        self.assertTrue(self.livre.disponible)
        self.assertIsNotNone(Emprunt.objects.get().date_retour_effective)

    def test_creation_directe_reserve_le_livre(self):
        self.client.force_authenticate(self.alice)
        data = {'livre': self.livre.id, 'date_retour_prevue': str(self.demain)}
        self.assertEqual(self.client.post('/api/emprunts/', data, format='json').status_code, 201)
        self.livre.refresh_from_db()
        self.assertFalse(self.livre.disponible)
        self.assertEqual(self.client.post('/api/emprunts/', data, format='json').status_code, 400)

    def test_emprunt_ni_modifiable_ni_supprimable(self):
        emprunt = emprunter_livre(self.alice, self.livre, self.demain)
        self.client.force_authenticate(self.alice)
        url = f'/api/emprunts/{emprunt.id}/'
        self.assertEqual(self.client.patch(url, {'rendu': True}, format='json').status_code, 405)
        self.assertEqual(self.client.delete(url).status_code, 405)

    def test_emprunts_isoles_par_utilisateur(self):
        emprunt = emprunter_livre(self.alice, self.livre, self.demain)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.get('/api/emprunts/').data['count'], 0)
        self.assertEqual(self.client.get(f'/api/emprunts/{emprunt.id}/').status_code, 404)


class DroitsEtValidationTests(APITestCase):

    def setUp(self):
        self.alice = User.objects.create_user('alice', password='Alice1234!')
        self.bob = User.objects.create_user('bob', password='Bob1234!')
        self.auteur = Auteur.objects.create(nom='Sans biographie')
        self.livre = Livre.objects.create(
            titre='Roman', isbn='9782070360024', annee_publication=1942,
            auteur=self.auteur, cree_par=self.alice,
        )
        self.url = f'/api/livres/{self.livre.id}/'

    def test_seul_le_proprietaire_modifie(self):
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.patch(self.url, {'titre': 'X'}, format='json').status_code, 403)
        self.client.force_authenticate(self.alice)
        self.assertEqual(self.client.patch(self.url, {'titre': 'X'}, format='json').status_code, 200)

    def test_createur_peut_modifier_son_auteur(self):
        self.client.force_authenticate(self.alice)
        cree = self.client.post('/api/auteurs/', {'nom': 'Nouveau'}, format='json').data
        url = f"/api/auteurs/{cree['id']}/"
        self.assertEqual(self.client.patch(url, {'nom': 'Corrigé'}, format='json').status_code, 200)
        self.client.force_authenticate(self.bob)
        self.assertEqual(self.client.patch(url, {'nom': 'Pirate'}, format='json').status_code, 403)

    def test_disponible_en_lecture_seule(self):
        self.client.force_authenticate(self.alice)
        self.client.patch(self.url, {'disponible': False}, format='json')
        self.livre.refresh_from_db()
        self.assertTrue(self.livre.disponible)

    def test_isbn_avec_tirets_detecte_comme_doublon(self):
        self.client.force_authenticate(self.alice)
        data = {'titre': 'Copie', 'isbn': '978-2-07-036002-4', 'annee_publication': 1942,
                'auteur_id': self.auteur.id}
        response = self.client.post('/api/livres/', data, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('isbn', response.data)

    def test_annee_courante_acceptee_annee_future_refusee(self):
        self.client.force_authenticate(self.alice)
        annee = datetime.date.today().year
        for valeur, attendu in ((annee, 200), (annee + 2, 400)):
            response = self.client.patch(self.url, {'annee_publication': valeur}, format='json')
            self.assertEqual(response.status_code, attendu)

    def test_passage_en_essai_exige_une_biographie(self):
        self.client.force_authenticate(self.alice)
        response = self.client.patch(self.url, {'categorie': 'essai'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_filtre_tag_sans_doublon(self):
        self.livre.tags.set([Tag.objects.create(nom='Prix Nobel'), Tag.objects.create(nom='Prix Goncourt')])
        self.assertEqual(self.client.get('/api/livres/?tag=prix').data['count'], 1)

    def test_favoris(self):
        self.client.force_authenticate(self.alice)
        url = f'/api/profil/favoris/{self.livre.id}/'
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(len(self.client.get('/api/profil/').data['livres_favoris']), 1)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get('/api/profil/').data['livres_favoris'], [])

    def test_schema_openapi_genere(self):
        self.assertEqual(self.client.get('/api/schema/').status_code, 200)


class SeedDataTests(APITestCase):

    @override_settings(DEBUG=False)
    def test_aucun_mot_de_passe_public_hors_developpement(self):
        with mock.patch.dict('os.environ', clear=False) as env:
            env.pop('DEMO_ADMIN_PASSWORD', None)
            call_command('seed_data', stdout=StringIO())
        self.assertFalse(User.objects.get(username='admin').has_usable_password())

    def test_idempotent(self):
        call_command('seed_data', stdout=StringIO())
        call_command('seed_data', stdout=StringIO())
        self.assertEqual(Livre.objects.count(), 10)
        self.assertEqual(Emprunt.objects.count(), 1)
