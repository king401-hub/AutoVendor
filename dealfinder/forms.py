import io
import re
import zipfile

from django import forms

from .engine.preferences import ValidationError as CriteriaError
from .models import Search
from .services import criteria_for

MAX_UPLOAD = 5 * 1024 * 1024
MAX_CHAT = 10 * 1024 * 1024


class SearchForm(forms.ModelForm):
    class Meta:
        model = Search
        fields = ["name", "models_wanted", "year_min", "year_max", "budget_min", "budget_max", "locations", "transmission"]
        labels = {
            "models_wanted": "Models (separate with commas)", "budget_min": "Lowest price (₦)",
            "budget_max": "Highest price (₦)", "locations": "Locations (separate with commas)",
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Family car"}),
            "models_wanted": forms.TextInput(attrs={"placeholder": "Camry, Corolla"}),
            "transmission": forms.Select(choices=[("", "Any"), ("automatic", "Automatic"), ("manual", "Manual")]),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs["class"] = css

    def clean(self):
        data = super().clean()
        if not self.errors:
            try:
                criteria_for(Search(**{k: ("" if v is None and k in ("locations", "models_wanted") else v)
                                       for k, v in data.items()})).validate()
            except CriteriaError as error:
                raise forms.ValidationError(str(error).capitalize())
        return data


class AdvertForm(forms.Form):
    text = forms.CharField(
        required=False, max_length=200000, label="Paste an advert",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 5,
                                     "placeholder": "2014 Toyota Camry, tokunbo, ₦8.9m, Lekki…"}),
    )
    chat = forms.FileField(required=False, label="Or upload an exported WhatsApp chat (.txt or .zip)",
                           widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".txt,.zip"}))

    def clean(self):
        data = super().clean()
        upload = data.get("chat")
        if upload:
            data["group"], data["chat_text"] = self._read(upload)
        elif not data.get("text", "").strip():
            raise forms.ValidationError("Paste an advert or choose a chat file.")
        return data

    def _read(self, upload):
        if upload.size > MAX_UPLOAD:
            raise forms.ValidationError("That file is over 5 MB. Export the chat without media.")
        raw = upload.read()
        name = upload.name
        if name.lower().endswith(".zip"):
            try:
                with zipfile.ZipFile(io.BytesIO(raw)) as z:
                    info = next((i for i in z.infolist() if i.filename.lower().endswith(".txt")), None)
                    if info is None:
                        raise forms.ValidationError("No chat text was found in that ZIP.")
                    with z.open(info) as member:  # read with a cap: the stated size is not trusted
                        raw = member.read(MAX_CHAT + 1)
            except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
                raise forms.ValidationError("That ZIP could not be opened.")
        elif not name.lower().endswith(".txt"):
            raise forms.ValidationError("Choose a .txt or .zip chat export.")
        if len(raw) > MAX_CHAT:
            raise forms.ValidationError("That chat is too large. Export it without media.")
        group = re.sub(r"^WhatsApp Chat with\s+|\.(txt|zip)$", "", name, flags=re.I).strip()[:120] or "WhatsApp chat"
        return group, raw.decode("utf-8-sig", errors="replace")
