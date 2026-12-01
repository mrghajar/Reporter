from django import forms

from .models import ReportInput


class ReportParametersForm(forms.Form):
    def __init__(self, report, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.report = report
        for item in report.inputs.all():
            field_kwargs = {
                "label": item.label,
                "required": item.required,
                "initial": item.default_value or None,
            }
            if item.input_type == ReportInput.DATE:
                self.fields[item.name] = forms.DateField(
                    widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
                    **field_kwargs,
                )
            elif item.input_type == ReportInput.DATE_RANGE:
                self.fields[f"{item.name}_start"] = forms.DateField(
                    label=f"{item.label} از",
                    widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
                    required=item.required,
                    initial=None,
                )
                self.fields[f"{item.name}_end"] = forms.DateField(
                    label=f"{item.label} تا",
                    widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
                    required=item.required,
                    initial=None,
                )
            elif item.input_type in (ReportInput.COMBO, ReportInput.RADIO):
                choices = [(str(value), str(value)) for value in item.choices]
                if not item.required:
                    choices.insert(0, ("", "انتخاب کنید"))
                self.fields[item.name] = forms.ChoiceField(
                    choices=choices,
                    widget=(
                        forms.RadioSelect(attrs={"class": "form-check-input"})
                        if item.input_type == ReportInput.RADIO
                        else forms.Select(attrs={"class": "form-select"})
                    ),
                    **field_kwargs,
                )
            else:
                self.fields[item.name] = forms.CharField(
                    widget=forms.TextInput(attrs={"class": "form-control"}),
                    **field_kwargs,
                )

    def sql_parameters(self):
        parameters = {}
        for item in self.report.inputs.all():
            if item.input_type == ReportInput.DATE_RANGE:
                for suffix in ("start", "end"):
                    value = self.cleaned_data.get(f"{item.name}_{suffix}")
                    parameters[f"{item.name}_{suffix}"] = value.isoformat() if value else None
            else:
                value = self.cleaned_data.get(item.name)
                parameters[item.name] = value.isoformat() if hasattr(value, "isoformat") else value
        return parameters
