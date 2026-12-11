import logging

import httpx
import pytest
import respx

from tests.api.conftest import PREVIEW_STREAM_URL
from tests.sync.fakes import SOURCE_URL


def test_search(client) -> None:
    assert client.get("/api/search?q=lion").json()[0]["title"] == "lion song"


def test_preview_youtube_playlist(client) -> None:
    data = client.get("/api/youtube/playlist", params={"url": SOURCE_URL}).json()
    assert data["title"] == "Kids"
    assert [t["video_id"] for t in data["tracks"]] == ["a", "b"]


def test_preview_unknown_playlist_is_404(client) -> None:
    response = client.get("/api/youtube/playlist", params={"url": "PLdoesnotexist000"})
    assert (response.status_code, response.json()["code"]) == (404, "playlist_not_found")


def test_icons_search(client) -> None:
    assert client.get("/api/icons?q=lion").json() == {
        "icons": [{"media_id": "m-lion", "title": "Lion", "url": "https://i/lion.png"}],
        "matched": True,
    }


def test_icons_search_without_match_lists_the_catalogue(client) -> None:
    body = client.get("/api/icons?q=georgian disco").json()
    assert body["matched"] is False
    assert [icon["title"] for icon in body["icons"]] == ["Lion"]


def test_auth_status_login_callback_and_logout(client, services) -> None:
    assert client.get("/api/auth/status").json() == {"configured": True, "connected": True}

    login = client.get("/api/auth/login", follow_redirects=False)
    assert login.status_code == 307
    assert login.headers["location"].startswith("https://login.yotoplay.com/authorize")

    callback = client.get("/auth/callback?code=c1&state=s1", follow_redirects=False)
    assert callback.headers["location"] == "/#/settings?auth=ok"
    assert services.auth.callbacks == [("c1", "s1")]

    denied = client.get("/auth/callback?error=access_denied", follow_redirects=False)
    assert denied.headers["location"] == "/#/settings?auth=error"

    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/status").json()["connected"] is False


def test_settings_roundtrip(client) -> None:
    initial = client.get("/api/settings").json()
    assert initial["language"] is None
    assert initial["sync_cron"] == "0 3 * * *"
    assert client.patch("/api/settings", json={"language": "ru"}).json()["language"] == "ru"
    assert client.patch("/api/settings", json={"language": "de"}).status_code == 422


@respx.mock
def test_preview_audio_streams_the_song(client) -> None:
    respx.get(PREVIEW_STREAM_URL).respond(
        206, content=b"abc", headers={"Content-Range": "bytes 0-2/10", "Content-Length": "3"}
    )
    response = client.get("/api/preview/dQw4w9WgXcQ", headers={"Range": "bytes=0-2"})
    assert response.status_code == 206
    assert response.content == b"abc"
    assert response.headers["content-type"] == "audio/mp4"
    assert response.headers["content-range"] == "bytes 0-2/10"


def test_preview_audio_rejects_invalid_video_ids(client) -> None:
    assert client.get("/api/preview/not-a-valid-id!").status_code == 422


@pytest.mark.parametrize(
    "error", [httpx.ConnectError("boom"), KeyError("access_token"), ValueError("bad json")]
)
def test_callback_failures_of_any_kind_redirect_to_the_error_page(
    client, services, caplog, error
) -> None:
    async def fail(code: str, state: str) -> None:
        raise error

    services.auth.handle_callback = fail
    with caplog.at_level(logging.WARNING):
        response = client.get("/auth/callback?code=secret-c1&state=s1", follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (303, "/#/settings?auth=error")
    assert "secret-c1" not in caplog.text
    assert "Yoto login failed" in caplog.text


def test_yoto_http_errors_are_a_502(client, services) -> None:
    async def fail() -> list:
        request = httpx.Request("POST", "https://login.yotoplay.com/oauth/token")
        raise httpx.HTTPStatusError(
            "500", request=request, response=httpx.Response(500, request=request)
        )

    services.yoto.list_public_icons = fail
    response = client.get("/api/icons?q=lion")
    assert (response.status_code, response.json()["code"]) == (502, "yoto_error")


def test_complete_login_from_pasted_address(client, services) -> None:
    pasted = "http://localhost:8080/auth/callback?code=c2&state=s2"
    assert client.post("/api/auth/complete", json={"url": pasted}).status_code == 204
    assert services.auth.callbacks == [("c2", "s2")]


def test_complete_login_rejects_address_without_code(client, services) -> None:
    response = client.post("/api/auth/complete", json={"url": "http://localhost:8080/"})
    assert response.status_code == 400
    assert response.json()["code"] == "login_no_code"
    assert services.auth.callbacks == []


def test_settings_report_the_callback_url(client) -> None:
    url = client.get("/api/settings").json()["yoto_callback_url"]
    assert url == "http://localhost:8080/auth/callback"


def test_redirect_uri_setting_overrides_public_url(tmp_path) -> None:
    from app.config import Settings

    settings = Settings(
        data_dir=tmp_path,
        public_url="http://192.168.1.5:8080",
        yoto_redirect_uri="http://localhost:8080/auth/callback",
    )
    assert settings.redirect_uri == "http://localhost:8080/auth/callback"
    assert Settings(data_dir=tmp_path, public_url="http://nas:8080/").redirect_uri == (
        "http://nas:8080/auth/callback"
    )
