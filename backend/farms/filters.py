"""List filters such as ?farm=5 that give nothing away about other businesses."""
from copy import deepcopy

from django.db.models import ForeignKey
from django_filters.rest_framework import DjangoFilterBackend, FilterSet, NumberFilter


class TenantFilterSet(FilterSet):
    """The standard filter answers "not a valid choice" for a farm number that does not
    exist and an empty list for one in another business, which tells them apart.
    Here both give an empty list."""

    FILTER_DEFAULTS = {**deepcopy(FilterSet.FILTER_DEFAULTS), ForeignKey: {"filter_class": NumberFilter}}


class TenantFilterBackend(DjangoFilterBackend):
    filterset_base = TenantFilterSet
