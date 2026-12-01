from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ReportParametersForm
from .models import Report, ReportFolder, Role
from .sql_runner import ReportQueryError, run_report_query


class ReporterLoginView(LoginView):
	template_name = "reports/login.html"
	redirect_authenticated_user = True


def home(request):
	if request.user.is_authenticated:
		return redirect("reports:admin_home" if request.user.is_staff else "reports:consumer_home")
	return redirect("login")


@login_required
def consumer_home(request):
	if request.user.is_staff:
		return redirect("reports:admin_home")
	reports = Report.objects.filter(
		is_active=True,
		allowed_roles__memberships__user=request.user,
	).select_related("folder").distinct()
	folders = ReportFolder.objects.filter(reports__in=reports).distinct()
	return render(request, "reports/consumer_home.html", {"folders": folders, "reports": reports})


@login_required
def run_report(request, report_id):
	report = get_object_or_404(
		Report.objects.filter(
			is_active=True,
			allowed_roles__memberships__user=request.user,
		).select_related("connection", "folder").distinct(),
		pk=report_id,
	)
	form = ReportParametersForm(report, request.POST if request.method == "POST" else None)
	results = None
	output_columns = []
	truncated = False

	if request.method == "POST" and form.is_valid():
		try:
			column_names, rows, truncated = run_report_query(
				report.connection,
				report.sql_query,
				form.sql_parameters(),
			)
			configured = {column.field_key: column.label for column in report.columns.all()}
			output_columns = [
				{"key": key, "label": configured.get(key, key)}
				for key in column_names
				if not configured or key in configured
			]
			visible_indexes = [index for index, key in enumerate(column_names) if key in {column["key"] for column in output_columns}]
			results = [
				[row[index] for index in visible_indexes]
				for row in rows
			]
		except ReportQueryError as exc:
			messages.error(request, str(exc))

	return render(request, "reports/report_run.html", {
		"report": report,
		"form": form,
		"results": results,
		"output_columns": output_columns,
		"truncated": truncated,
	})


@staff_member_required
def admin_home(request):
	counts = {
		"users": get_user_model().objects.count(),
		"reports": Report.objects.count(),
		"folders": ReportFolder.objects.count(),
		"roles": Role.objects.count(),
	}
	return render(request, "reports/admin_home.html", {"counts": counts})
