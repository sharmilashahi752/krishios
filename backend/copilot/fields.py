"""A vector column that is a real pgvector `vector(n)` on PostgreSQL with the
extension enabled, and a plain text column elsewhere (SQLite in development).
Values are Python lists of floats either way."""
import json

from django.conf import settings
from django.db import models


def pgvector_enabled(connection):
    return connection.vendor == "postgresql" and getattr(settings, "USE_PGVECTOR", False)


class EmbeddingField(models.Field):
    description = "Embedding vector"

    def __init__(self, *args, dimensions=768, **kwargs):
        self.dimensions = dimensions
        kwargs.setdefault("null", True)
        kwargs.setdefault("blank", True)
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs["dimensions"] = self.dimensions
        return name, path, args, kwargs

    def db_type(self, connection):
        if pgvector_enabled(connection):
            return f"vector({self.dimensions})"
        return "text"

    def get_db_prep_value(self, value, connection, prepared=False):
        if value is None:
            return None
        # pgvector accepts the text form "[1,2,3]", which is also valid JSON.
        return "[" + ",".join(f"{float(x):.7g}" for x in value) + "]"

    def from_db_value(self, value, expression, connection):
        if value is None or isinstance(value, list):
            return value
        if hasattr(value, "tolist"):
            return value.tolist()
        return json.loads(value)

    def to_python(self, value):
        if value is None or isinstance(value, list):
            return value
        return json.loads(value)
