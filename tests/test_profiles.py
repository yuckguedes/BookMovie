"""Resenhas, data de conclusão, perfil público e retrospectiva do ano."""

from datetime import UTC, datetime

import pytest

from bookmovie.extensions import db
from bookmovie.models import UserWork


def put_entry(client, work_id, **body):
    return client.put(f"/api/me/works/{work_id}", json=body)


@pytest.fixture
def movie(make_work):
    return make_work().get_json()


@pytest.fixture
def book(make_work):
    return make_work(
        kind="book", title="Dom Casmurro", creator="Machado de Assis", genre="Romance", pages=256
    ).get_json()


def set_completed_at(app, work_id, when):
    with app.app_context():
        entry = db.session.execute(db.select(UserWork).filter_by(work_id=work_id)).scalar_one()
        entry.completed_at = when
        db.session.commit()


# ---------- resenhas ----------


def test_review_is_saved_trimmed_and_marks_as_done(client, movie):
    res = put_entry(client, movie["id"], review="  Uma obra-prima.  ")
    assert res.status_code == 200
    data = res.get_json()
    assert (data["my_review"], data["my_status"]) == ("Uma obra-prima.", "done")


def test_empty_review_removes_it(client, movie):
    put_entry(client, movie["id"], status="want", review="Quero muito ver")
    data = put_entry(client, movie["id"], review="   ").get_json()
    assert data["my_review"] is None
    assert data["my_status"] == "want"  # o status não muda
    assert client.get(f"/api/works/{movie['id']}/reviews").get_json()["total"] == 0


@pytest.mark.parametrize(
    ("review", "message"),
    [(123, "'review' deve ser um texto."), ("x" * 5001, "A resenha pode ter até 5000 caracteres.")],
)
def test_review_validation(client, movie, review, message):
    res = put_entry(client, movie["id"], review=review)
    assert res.status_code == 400
    assert res.get_json()["message"] == message


def test_work_reviews_are_public_and_newest_first(client, register, movie):
    put_entry(client, movie["id"], rating=9, review="Primeira resenha")
    client.post("/api/auth/logout")
    register("bia")
    put_entry(client, movie["id"], rating=7, review="Segunda resenha")
    client.post("/api/auth/logout")

    data = client.get(f"/api/works/{movie['id']}/reviews").get_json()  # sem login
    assert data["total"] == 2
    assert [(r["username"], r["rating"], r["review"]) for r in data["items"]] == [
        ("bia", 7.0, "Segunda resenha"),
        ("ana", 9.0, "Primeira resenha"),
    ]
    page = client.get(f"/api/works/{movie['id']}/reviews?page=2&per_page=1").get_json()
    assert [r["username"] for r in page["items"]] == ["ana"]


def test_reviews_of_missing_work(client):
    assert client.get("/api/works/999/reviews").status_code == 404


def test_removing_from_list_removes_the_review(client, movie):
    put_entry(client, movie["id"], review="Some junto")
    client.delete(f"/api/me/works/{movie['id']}")
    assert client.get(f"/api/works/{movie['id']}/reviews").get_json()["total"] == 0


# ---------- data de conclusão ----------


def test_completed_at_follows_the_status(app, client, movie):
    def completed_at():
        with app.app_context():
            return db.session.execute(db.select(UserWork.completed_at)).scalar_one()

    put_entry(client, movie["id"], status="want")
    assert completed_at() is None
    put_entry(client, movie["id"], status="done")
    first = completed_at()
    assert first is not None
    put_entry(client, movie["id"], rating=8)  # dar nota depois não muda a data
    assert completed_at() == first
    put_entry(client, movie["id"], status="in_progress")  # recomeçou: deixa de contar como concluído
    assert completed_at() is None


# ---------- perfil ----------


def test_profile_is_public_and_case_insensitive(client, movie, book):
    put_entry(client, movie["id"], rating=9, review="Excelente")
    put_entry(client, book["id"], status="want")
    client.post("/api/auth/logout")

    res = client.get("/api/users/ANA")
    assert res.status_code == 200
    data = res.get_json()
    assert data["user"]["username"] == "ana"
    assert data["stats"]["by_kind"]["movie"]["done"] == 1
    assert data["stats"]["by_kind"]["book"]["want"] == 1
    assert data["stats"]["reviews"] == 1
    assert [i["work"]["title"] for i in data["favorites"]] == ["Matrix"]
    assert [i["work"]["title"] for i in data["recent"]] == ["Matrix"]
    assert data["reviews"][0]["review"] == "Excelente"
    assert len(data["years"]) == 1  # o ano em que concluiu (horário de Brasília)
    # A obra vem com a média da comunidade, sem dados de quem está olhando
    assert data["favorites"][0]["work"]["avg_rating"] == 9.0
    assert "password_hash" not in str(data)


def test_profile_of_missing_user(client):
    res = client.get("/api/users/ninguem")
    assert res.status_code == 404
    assert res.get_json()["message"] == "Usuário não encontrado."


def test_profile_page(client, logged_in):
    res = client.get("/perfil/ana")
    assert res.status_code == 200
    assert "Perfil de ana · BookMovie" in res.get_data(as_text=True)
    assert client.get("/perfil/ninguem").status_code == 404


# ---------- retrospectiva do ano ----------


def test_year_review(app, client, make_work, movie, book):
    other = make_work(title="Duna", genre="Sci-Fi").get_json()
    old = make_work(title="Antigo").get_json()
    put_entry(client, movie["id"], rating=9, review="Ótimo")
    put_entry(client, other["id"], status="done")
    put_entry(client, book["id"], rating=7)
    put_entry(client, old["id"], status="done")
    set_completed_at(app, movie["id"], datetime(2025, 3, 10, 15, tzinfo=UTC))
    set_completed_at(app, other["id"], datetime(2025, 3, 20, 15, tzinfo=UTC))
    set_completed_at(app, book["id"], datetime(2025, 12, 1, 15, tzinfo=UTC))
    set_completed_at(app, old["id"], datetime(2024, 6, 1, 15, tzinfo=UTC))

    data = client.get("/api/users/ana/years/2025").get_json()
    assert data["years"] == [2025, 2024]
    assert data["total"] == 3
    assert data["by_kind"] == {"movie": 2, "book": 1}
    assert data["pages_read"] == 256
    assert (data["rated"], data["average_rating"], data["reviews"]) == (2, 8.0, 1)
    assert data["months"]["movie"][2] == 2  # março
    assert data["months"]["book"][11] == 1  # dezembro
    assert data["top_genres"][0] == {"genre": "Sci-Fi", "count": 2}
    assert [i["work"]["title"] for i in data["best"]] == ["Matrix", "Dom Casmurro"]
    assert [i["work"]["title"] for i in data["works"]] == ["Dom Casmurro", "Duna", "Matrix"]  # mais recente primeiro


def test_year_review_uses_brasilia_time(app, client, movie):
    put_entry(client, movie["id"], status="done")
    # 1º de janeiro, 1h em UTC = ainda 31 de dezembro em Brasília
    set_completed_at(app, movie["id"], datetime(2026, 1, 1, 1, tzinfo=UTC))
    assert client.get("/api/users/ana/years/2025").get_json()["total"] == 1
    assert client.get("/api/users/ana/years/2026").get_json()["total"] == 0


def test_year_review_empty_and_invalid(client, logged_in):
    data = client.get("/api/users/ana/years/2025").get_json()
    assert (data["total"], data["average_rating"], data["works"]) == (0, None, [])
    assert client.get("/api/users/ana/years/3000").status_code == 404
