"""Cabeçalhos de segurança e proteção contra requisições de outros sites."""

from urllib.parse import urlsplit

from flask import abort, request

# O que a página pode carregar. Imagens vêm de vários sites (TMDB, Open Library,
# capas informadas à mão), por isso qualquer endereço; vídeos só do YouTube sem cookies.
# Estilos dinâmicos são aplicados pelo JavaScript (CSSOM), o que dispensa 'unsafe-inline'.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "img-src 'self' data: https: http:",
        "frame-src https://www.youtube-nocookie.com",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def init_app(app):
    @app.before_request
    def reject_cross_site_writes():
        """Bloqueia escritas vindas de outros sites (defesa extra contra CSRF, além do SameSite)."""
        if request.method in SAFE_METHODS:
            return
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.host:
            abort(403, description="Requisição de outra origem não permitida.")

    @app.after_request
    def set_security_headers(response):
        headers = response.headers
        headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if request.is_secure:  # em HTTPS, o navegador passa a recusar a versão sem criptografia
            headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response
