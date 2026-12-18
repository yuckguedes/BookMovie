"""Lista pessoal e notas de cada usuário (/api/me)."""

import pytest


def test_entries_require_login(client):
    assert client.put("/api/me/works/1", json={"status": "done"}).status_code == 401
    assert client.get("/api/me/stats").status_code == 401
    assert client.get("/api/works?mine=1").status_code == 401
    assert client.get("/api/works?status=done").status_code == 401


def test_set_status_and_rating(client, make_work):
    wid = make_work().get_json()["id"]

    body = client.put(f"/api/me/works/{wid}", json={"status": "want"}).get_json()
    assert (body["my_status"], body["my_rating"]) == ("want", None)

    body = client.put(f"/api/me/works/{wid}", json={"status": "done", "rating": 8.5}).get_json()
    assert (body["my_status"], body["my_rating"], body["avg_rating"]) == ("done", 8.5, 8.5)

    body = client.put(f"/api/me/works/{wid}", json={"rating": None}).get_json()
    assert body["my_rating"] is None
    assert body["my_status"] == "done"

    assert client.delete(f"/api/me/works/{wid}").get_json()["my_status"] is None


def test_rating_without_status_marks_done(client, make_work):
    wid = make_work().get_json()["id"]
    assert client.put(f"/api/me/works/{wid}", json={"rating": 7}).get_json()["my_status"] == "done"


@pytest.mark.parametrize("payload", [{}, {"status": "watched"}, {"rating": 11}, {"rating": "dez"}, {"rating": True}])
def test_entry_validation(client, make_work, payload):
    wid = make_work().get_json()["id"]
    assert client.put(f"/api/me/works/{wid}", json=payload).status_code == 400


def test_entries_are_per_user(client, make_work, register):
    wid = make_work().get_json()["id"]
    client.put(f"/api/me/works/{wid}", json={"rating": 10})
    client.post("/api/auth/logout")

    register("outro")
    body = client.get(f"/api/works/{wid}").get_json()
    assert body["my_rating"] is None
    assert body["avg_rating"] == 10.0
    client.put(f"/api/me/works/{wid}", json={"rating": 6})
    body = client.get(f"/api/works/{wid}").get_json()
    assert (body["my_rating"], body["avg_rating"], body["ratings_count"]) == (6.0, 8.0, 2)
