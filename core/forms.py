from django import forms
from django.contrib.auth.models import User
from .models import PLAN_RULES, MenuItem, Payment, Place
from .validators import validate_image_size


class SignupForm(forms.ModelForm):
    password = forms.CharField(
        min_length=8, label="Password",
        widget=forms.PasswordInput(attrs={"placeholder": "At least 8 characters", "autocomplete": "new-password"}),
    )
    agree = forms.BooleanField(label="I agree to the Terms and Privacy policy")

    class Meta:
        model = User
        fields = ("username", "email")
        labels = {"username": "Choose a username", "email": "Email"}
        help_texts = {"username": ""}
        widgets = {
            "username": forms.TextInput(attrs={"placeholder": "e.g. abebe_cafe (no spaces)", "autofocus": True}),
            "email": forms.EmailInput(attrs={"placeholder": "you@example.com"}),
        }

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["email"].required = True

    def clean(self):
        data = super().clean()
        if self.data.get("website"):  # honeypot: real people never see/fill this field
            raise forms.ValidationError("Could not create account.")
        email = (data.get("email") or "").lower()
        if email and User.objects.filter(email__iexact=email).exists():
            self.add_error("email", "This email already has an account. Try logging in.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user


class PlaceCreateForm(forms.ModelForm):
    class Meta:
        model = Place
        fields = ["name", "place_type", "area", "phone"]
        labels = {"name": "Name of your place", "place_type": "What is it?", "area": "Area / neighborhood", "phone": "Phone number (we may call to verify your place)"}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Abebe Café", "autofocus": True}),
            "area": forms.TextInput(attrs={"placeholder": "e.g. Bole"}),
            "phone": forms.TextInput(attrs={"placeholder": "09..."}),
        }

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["phone"].required = True


class PlaceForm(forms.ModelForm):
    class Meta:
        model = Place
        fields = ["name", "place_type", "description", "promo_text", "area", "address", "phone",
                  "opening_hours", "latitude", "longitude", "cover"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        if not self.instance.can_photos:
            self.fields.pop("cover", None)
        if not self.instance.can_promo:
            self.fields.pop("promo_text", None)


class ItemForm(forms.ModelForm):
    class Meta:
        model = MenuItem
        fields = ["name", "category", "price", "description", "photo", "is_available"]

    def __init__(self, *a, allow_photo=True, **kw):
        super().__init__(*a, **kw)
        if not allow_photo:
            self.fields.pop("photo", None)


class UpgradeForm(forms.Form):
    plan = forms.ChoiceField(choices=[(k, r["label"]) for k, r in PLAN_RULES.items() if k != "free"])
    months = forms.ChoiceField(choices=[("1", "1 month"), ("3", "3 months"), ("12", "12 months")], initial="1")
    method = forms.ChoiceField(choices=Payment.METHODS)
    proof_ref = forms.CharField(required=False, max_length=60)
    proof_image = forms.ImageField(required=False, validators=[validate_image_size])

    def clean(self):
        d = super().clean()
        if d.get("method") == "manual":
            ref = (d.get("proof_ref") or "").strip()
            if len(ref) < 6:
                self.add_error("proof_ref", "Enter the transaction ID from your Telebirr / bank receipt.")
            elif Payment.objects.filter(proof_ref__iexact=ref).exists():
                self.add_error("proof_ref", "This transaction ID was already submitted.")
        return d
