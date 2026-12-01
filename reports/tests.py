import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import DataConnection, Report, ReportFolder, Role, UserRole
from .sql_runner import ReportQueryError, run_report_query


class ReportExecutionTests(unittest.TestCase):
	def setUp(self):
		temporary_database = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
		self.addCleanup(os.unlink, temporary_database.name)
		temporary_database.close()
		self.connection_path = temporary_database.name
		connection = sqlite3.connect(self.connection_path)
		try:
			connection.execute("CREATE TABLE customers (name TEXT, region TEXT)")
			connection.execute("INSERT INTO customers VALUES ('Ava', 'north'), ('Noor', 'south')")
			connection.commit()
		finally:
			connection.close()
		self.data_connection = DataConnection(
			pk=999,
			name="Test database",
			engine=DataConnection.SQLITE,
			database=self.connection_path,
		)

	def test_select_query_uses_bound_parameters(self):
		columns, rows, truncated = run_report_query(
			self.data_connection,
			"SELECT name FROM customers WHERE region = %(region)s",
			{"region": "north"},
		)

		self.assertEqual(columns, ["name"])
		self.assertEqual(rows, [("Ava",)])
		self.assertFalse(truncated)

	def test_rejects_non_select_and_multiple_statements(self):
		with self.assertRaises(ReportQueryError):
			run_report_query(self.data_connection, "DELETE FROM customers", {})
		with self.assertRaises(ReportQueryError):
			run_report_query(self.data_connection, "SELECT 1; SELECT 2", {})

	def test_missing_parameter_is_rejected(self):
		with self.assertRaises(ReportQueryError):
			run_report_query(self.data_connection, "SELECT %(missing)s", {})

	def test_placeholder_text_in_literals_and_comments_is_not_a_parameter(self):
		columns, rows, truncated = run_report_query(
			self.data_connection,
			"SELECT '%(literal)s' AS value -- %(comment)s\n",
			{},
		)

		self.assertEqual(columns, ["value"])
		self.assertEqual(rows, [("%(literal)s",)])
		self.assertFalse(truncated)


class ReportAccessTests(TestCase):
	def setUp(self):
		User = get_user_model()
		self.user = User.objects.create_user(username="consumer", password="test-pass-12345")
		self.folder = ReportFolder.objects.create(name="Sales")
		self.data_connection = DataConnection.objects.create(
			name="Local data",
			engine=DataConnection.SQLITE,
			database=":memory:",
		)
		self.report = Report.objects.create(
			folder=self.folder,
			connection=self.data_connection,
			name="Sales summary",
			sql_query="SELECT 1 AS total",
		)
		self.role = Role.objects.create(name="Analyst")
		self.role.reports.add(self.report)

	def test_report_is_hidden_without_assigned_role(self):
		self.client.force_login(self.user)

		response = self.client.get(reverse("reports:run_report", args=[self.report.pk]))

		self.assertEqual(response.status_code, 404)

	def test_assigned_user_can_open_report_and_home_lists_it(self):
		UserRole.objects.create(user=self.user, role=self.role)
		self.client.force_login(self.user)

		home_response = self.client.get(reverse("reports:consumer_home"))
		report_response = self.client.get(reverse("reports:run_report", args=[self.report.pk]))

		self.assertContains(home_response, "Sales summary")
		self.assertEqual(report_response.status_code, 200)
		self.assertContains(report_response, "اجرا")

	def test_assigned_user_can_run_report(self):
		UserRole.objects.create(user=self.user, role=self.role)
		self.client.force_login(self.user)

		with patch("reports.views.run_report_query", return_value=(["total"], [(1,)], False)):
			response = self.client.post(reverse("reports:run_report", args=[self.report.pk]))

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "نتیجه گزارش")
		self.assertContains(response, "1")

	def test_connection_password_is_encrypted_at_rest(self):
		self.data_connection.set_password("not-plaintext")
		self.data_connection.save()
		self.data_connection.refresh_from_db()

		self.assertNotIn("not-plaintext", self.data_connection.password_ciphertext)
		self.assertEqual(self.data_connection.get_password(), "not-plaintext")

	def test_staff_can_open_management_dashboard(self):
		self.user.is_staff = True
		self.user.is_superuser = True
		self.user.save(update_fields=["is_staff", "is_superuser"])
		self.client.force_login(self.user)

		response = self.client.get(reverse("reports:admin_home"))
		report_admin_response = self.client.get(reverse("admin:reports_report_add"))
		connection_admin_response = self.client.get(reverse("admin:reports_dataconnection_add"))

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "مدیریت منابع")
		self.assertContains(response, "اتصال دیتابیس")
		self.assertEqual(report_admin_response.status_code, 200)
		self.assertEqual(connection_admin_response.status_code, 200)
