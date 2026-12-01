import base64
import hashlib

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import models


class ReportFolder(models.Model):
	name = models.CharField(max_length=120, unique=True)
	description = models.TextField(blank=True)
	position = models.PositiveIntegerField(default=0)

	class Meta:
		ordering = ["position", "name"]
		verbose_name = "پوشه گزارش"
		verbose_name_plural = "پوشه‌های گزارش"

	def __str__(self):
		return self.name


class DataConnection(models.Model):
	SQLITE = "sqlite"
	POSTGRESQL = "postgresql"
	MYSQL = "mysql"
	ENGINE_CHOICES = [
		(SQLITE, "SQLite"),
		(POSTGRESQL, "PostgreSQL"),
		(MYSQL, "MySQL"),
	]
	ENGINE_MAP = {
		SQLITE: "django.db.backends.sqlite3",
		POSTGRESQL: "django.db.backends.postgresql",
		MYSQL: "django.db.backends.mysql",
	}

	name = models.CharField(max_length=120, unique=True)
	engine = models.CharField(max_length=20, choices=ENGINE_CHOICES, default=SQLITE)
	database = models.CharField(max_length=255, help_text="نام دیتابیس یا مسیر فایل SQLite")
	host = models.CharField(max_length=255, blank=True)
	port = models.PositiveIntegerField(null=True, blank=True)
	username = models.CharField(max_length=255, blank=True)
	password_ciphertext = models.TextField(blank=True, editable=False)
	options = models.JSONField(default=dict, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["name"]
		verbose_name = "اتصال دیتابیس گزارش"
		verbose_name_plural = "اتصال‌های دیتابیس گزارش"

	def __str__(self):
		return self.name

	@staticmethod
	def _fernet():
		key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
		return Fernet(key)

	def set_password(self, raw_password):
		self.password_ciphertext = self._fernet().encrypt(raw_password.encode()).decode() if raw_password else ""

	def get_password(self):
		if not self.password_ciphertext:
			return ""
		return self._fernet().decrypt(self.password_ciphertext.encode()).decode()


class Report(models.Model):
	folder = models.ForeignKey(ReportFolder, on_delete=models.PROTECT, related_name="reports")
	connection = models.ForeignKey(DataConnection, on_delete=models.PROTECT, related_name="reports")
	name = models.CharField(max_length=180)
	description = models.TextField(blank=True)
	sql_query = models.TextField(help_text="فقط SELECT مجاز است؛ پارامترها را با %(نام)s مشخص کنید.")
	is_active = models.BooleanField(default=True)
	created_at = models.DateTimeField(auto_now_add=True)
	updated_at = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ["folder__position", "folder__name", "name"]
		verbose_name = "گزارش"
		verbose_name_plural = "گزارش‌ها"

	def __str__(self):
		return self.name


class Role(models.Model):
	name = models.CharField(max_length=100, unique=True)
	description = models.TextField(blank=True)
	reports = models.ManyToManyField(Report, blank=True, related_name="allowed_roles")

	class Meta:
		ordering = ["name"]
		verbose_name = "نقش"
		verbose_name_plural = "نقش‌ها"

	def __str__(self):
		return self.name


class UserRole(models.Model):
	user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="report_roles")
	role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="memberships")

	class Meta:
		constraints = [models.UniqueConstraint(fields=["user", "role"], name="unique_user_report_role")]
		verbose_name = "نقش کاربر"
		verbose_name_plural = "نقش‌های کاربران"

	def __str__(self):
		return f"{self.user} - {self.role}"


class ReportInput(models.Model):
	DATE = "date"
	DATE_RANGE = "date_range"
	COMBO = "combo"
	TEXT = "text"
	RADIO = "radio"
	TYPE_CHOICES = [
		(DATE, "تاریخ"),
		(DATE_RANGE, "بازه زمانی"),
		(COMBO, "فهرست انتخاب"),
		(TEXT, "متن"),
		(RADIO, "رادیویی"),
	]

	report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="inputs")
	name = models.SlugField(max_length=80, help_text="برای بازه زمانی، نام‌های name_start و name_end به SQL می‌رسند.")
	label = models.CharField(max_length=120)
	input_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
	required = models.BooleanField(default=True)
	choices = models.JSONField(default=list, blank=True, help_text='برای combo/radio مانند ["روزانه", "ماهانه"]')
	default_value = models.CharField(max_length=255, blank=True)
	position = models.PositiveIntegerField(default=0)

	class Meta:
		ordering = ["position", "id"]
		constraints = [models.UniqueConstraint(fields=["report", "name"], name="unique_report_input_name")]
		verbose_name = "ورودی گزارش"
		verbose_name_plural = "ورودی‌های گزارش"

	def __str__(self):
		return f"{self.report}: {self.label}"


class ReportColumn(models.Model):
	report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="columns")
	field_key = models.SlugField(max_length=100, help_text="نام ستون خروجی در نتیجه SQL")
	label = models.CharField(max_length=120)
	position = models.PositiveIntegerField(default=0)

	class Meta:
		ordering = ["position", "id"]
		constraints = [models.UniqueConstraint(fields=["report", "field_key"], name="unique_report_output_key")]
		verbose_name = "ستون خروجی گزارش"
		verbose_name_plural = "ستون‌های خروجی گزارش"

	def __str__(self):
		return f"{self.report}: {self.label}"
