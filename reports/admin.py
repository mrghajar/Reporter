from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import DataConnection, Report, ReportColumn, ReportFolder, ReportInput, Role, UserRole


class DataConnectionAdminForm(forms.ModelForm):
	password = forms.CharField(label="گذرواژه", required=False, widget=forms.PasswordInput(render_value=False))

	class Meta:
		model = DataConnection
		fields = ["name", "engine", "database", "host", "port", "username", "options"]

	def save(self, commit=True):
		instance = super().save(commit=False)
		password = self.cleaned_data.get("password")
		if password:
			instance.set_password(password)
		if commit:
			instance.save()
		return instance


class ReportInputInline(admin.TabularInline):
	model = ReportInput
	extra = 1


class ReportColumnInline(admin.TabularInline):
	model = ReportColumn
	extra = 1


class UserRoleInline(admin.TabularInline):
	model = UserRole
	extra = 0


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
	list_display = ["name", "folder", "connection", "is_active", "updated_at"]
	list_filter = ["folder", "connection", "is_active"]
	search_fields = ["name", "description"]
	inlines = [ReportInputInline, ReportColumnInline]


@admin.register(DataConnection)
class DataConnectionAdmin(admin.ModelAdmin):
	form = DataConnectionAdminForm
	list_display = ["name", "engine", "database", "host"]
	search_fields = ["name", "database", "host"]


@admin.register(ReportFolder)
class ReportFolderAdmin(admin.ModelAdmin):
	list_display = ["name", "position"]
	search_fields = ["name"]


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
	list_display = ["name"]
	search_fields = ["name"]
	filter_horizontal = ["reports"]


User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
	inlines = [UserRoleInline]
