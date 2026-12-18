"""Leitura de parâmetros e do corpo JSON das requisições da API."""

from flask import request

from ..errors import ValidationError
from ..models import KINDS

TRUE_VALUES = ("1", "true", "sim")


def json_body():
    data = request.get_json(silent=True)
    if data is None:
        raise ValidationError("Corpo JSON ausente ou inválido.")
    return data


def kind_arg():
    kind = request.args.get("kind") or None
    if kind is not None and kind not in KINDS:
        raise ValidationError("'kind' deve ser 'movie' ou 'book'.")
    return kind


def flag(name):
    return request.args.get(name, "").lower() in TRUE_VALUES


def force_flag():
    """`{"force": true}` no corpo pede atualização mesmo que a lista esteja recente."""
    data = request.get_json(silent=True) or {}
    return isinstance(data, dict) and data.get("force") is True
