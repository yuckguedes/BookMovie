"""Exceções da aplicação e tratamento de erros.

Rotas da API (/api/...) sempre respondem JSON no formato {"error": ..., "message": ...};
as páginas mostram uma página de erro em HTML.
"""

from flask import current_app, jsonify, render_template, request
from werkzeug.exceptions import BadGateway, BadRequest, HTTPException, InternalServerError, ServiceUnavailable

from .extensions import db


class ValidationError(BadRequest):
    """Os dados enviados não passaram na validação (400)."""


class ExternalServiceError(BadGateway):
    """Uma fonte externa (TMDB ou Open Library) não respondeu como esperado (502)."""


class IntegrationDisabled(ServiceUnavailable):
    """A integração precisa de configuração que não foi feita, como o token do TMDB (503)."""


# Mensagens padrão do Werkzeug (em inglês) trocadas por textos em português
DEFAULT_MESSAGES = {
    400: "Requisição inválida.",
    401: "Entre na sua conta para continuar.",
    403: "Você não tem permissão para fazer isso.",
    404: "Não encontrado.",
    405: "Método não permitido para esta rota.",
    413: "Conteúdo grande demais.",
    415: "Tipo de conteúdo não suportado.",
    429: "Muitas requisições. Tente de novo em instantes.",
    500: "Erro interno do servidor.",
}

PAGE_MESSAGES = {
    404: ("Página não encontrada", "O endereço pode estar errado, ou a obra foi removida do catálogo."),
    500: ("Algo deu errado", "Tivemos um problema ao abrir esta página. Tente de novo em instantes."),
}


def wants_json():
    return request.path.startswith("/api/")


def _message(err):
    if err.description == type(err).description:  # descrição padrão, sem texto nosso
        return DEFAULT_MESSAGES.get(err.code, err.description)
    return err.description


def _error_page(err):
    title, text = PAGE_MESSAGES.get(err.code, (err.name, _message(err)))
    page = render_template("errors/error.html", code=err.code, title=title, text=text)
    return page, err.code


def init_app(app):
    @app.errorhandler(HTTPException)
    def handle_http_error(err):
        if wants_json():
            response = jsonify(error=err.name, message=_message(err))
            response.status_code = err.code
            for name, value in err.get_headers():  # ex.: Retry-After (429), Allow (405)
                if name.lower() != "content-type":
                    response.headers[name] = value
            return response
        return _error_page(err)

    @app.errorhandler(Exception)
    def handle_unexpected(err):
        db.session.rollback()
        current_app.logger.exception("Erro inesperado")
        if wants_json():
            return jsonify(error="Internal Server Error", message=DEFAULT_MESSAGES[500]), 500
        return _error_page(InternalServerError())
