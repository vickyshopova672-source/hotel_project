from django.db import models

from apps.core.models import BaseModel, unique_alive


class Category(BaseModel):
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [unique_alive("code", name="testapp_category_code_unique_alive")]


class Item(BaseModel):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="items")
    name = models.CharField(max_length=100)
