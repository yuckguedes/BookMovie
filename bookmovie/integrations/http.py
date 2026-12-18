"""Acesso HTTP mínimo (só biblioteca padrão), com nova tentativa em falhas passageiras."""

import json
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "BookMovie/0.5 (projeto pessoal)"
RETRY_STATUSES = (429,)  # além dos erros 5xx


class ExternalAPIError(Exception):
    """Falha ao falar com uma fonte externa. `status` é o código HTTP, quando houver."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def get_json(url, *, params=None, headers=None, timeout=15, attempts=2, error=ExternalAPIError):
    """GET que devolve o JSON da resposta; levanta `error` (subclasse de ExternalAPIError) se falhar."""
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})}
    )
    last_error = None
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code < 500 and exc.code not in RETRY_STATUSES:
                # Erro do pedido (ex.: 404, token inválido): repetir não adianta
                raise error(f"respondeu {exc.code}", status=exc.code) from exc
            last_error = exc
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = exc
    raise error(str(last_error), status=getattr(last_error, "code", None)) from last_error
