import unittest
from unittest.mock import Mock

from repository import DuplicateEmail, UserRepository
from service import EmailInUse, UserNotFound, UserService, ValidationError


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.repo = Mock(spec_set=UserRepository)
        self.service = UserService(self.repo)
        self.user = {"name": "  Anna  ", "email": "ANNA@example.com", "age": 18}

    def test_create_normalizes_and_calls_repository(self):
        expected = {"name": "Anna", "email": "anna@example.com", "age": 18}
        self.repo.create.return_value = {"id": 1, **expected}
        self.assertEqual(self.service.create(self.user), {"id": 1, **expected})
        self.repo.create.assert_called_once_with(expected)

    def test_upper_boundary(self):
        self.service.create({**self.user, "age": 120})
        self.assertEqual(self.repo.create.call_args.args[0]["age"], 120)

    def test_invalid_ages_never_reach_repository(self):
        for value in (17, 121, True, 18.5, "18"):
            with self.subTest(age=value), self.assertRaises(ValidationError) as error:
                self.service.create({**self.user, "age": value})
            self.assertIn("age", error.exception.fields)
        self.repo.create.assert_not_called()

    def test_invalid_shape_and_unknown_fields(self):
        for value in ([], {"email": "bad", "extra": 1}, {**self.user, "name": "Bad\nname"}):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.service.create(value)
        self.repo.create.assert_not_called()

    def test_duplicate_email_on_create_and_update(self):
        self.repo.create.side_effect = DuplicateEmail
        self.repo.update.side_effect = DuplicateEmail
        with self.assertRaises(EmailInUse):
            self.service.create(self.user)
        with self.assertRaises(EmailInUse):
            self.service.update(1, self.user)

    def test_missing_user(self):
        self.repo.get.return_value = self.repo.update.return_value = None
        self.repo.delete.return_value = False
        with self.assertRaises(UserNotFound):
            self.service.get(9)
        with self.assertRaises(UserNotFound):
            self.service.update(9, self.user)
        with self.assertRaises(UserNotFound):
            self.service.delete(9)
