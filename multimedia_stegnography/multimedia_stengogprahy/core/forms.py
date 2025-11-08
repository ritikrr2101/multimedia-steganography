from django import forms
from .models import CustomUser

class RegisterForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ["username", "email", "phone"]
        widgets = {
            "username": forms.TextInput(attrs={
                "class": "form-control border rounded-md px-3 py-2 w-full focus:ring-2 focus:ring-blue-500",
                "placeholder": "Enter username"
            }),
            "email": forms.EmailInput(attrs={
                "class": "form-control border rounded-md px-3 py-2 w-full focus:ring-2 focus:ring-blue-500",
                "placeholder": "Enter email"
            }),
            "phone": forms.TextInput(attrs={
                "class": "form-control border rounded-md px-3 py-2 w-full focus:ring-2 focus:ring-blue-500",
                "placeholder": "Enter phone number"
            }),
        }

class LoginForm(forms.Form):
    username = forms.CharField(max_length=100, widget=forms.TextInput(attrs={
        "class": "form-control border rounded-md px-3 py-2 w-full focus:ring-2 focus:ring-blue-500",
        "placeholder": "Enter username"
    }))