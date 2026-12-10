import io

import httpx
from PIL import Image

from app.icons.album_art import AlbumArtIcons, large_thumbnail_url, render_album_icon
from app.icons.catalog import IconCatalog
from app.icons.picker import IconChoice, IconPicker
from tests.icons.test_picker import DictSettings, FakeYoto

THUMB = "https://yt3.googleusercontent.com/abc=w120-h120-l90-rj"
THUMB_LARGE = "https://yt3.googleusercontent.com/abc=w544-h544-l90-rj"
OTHER_THUMB = "https://lh3.googleusercontent.com/xyz=w60-h60-l90-rj"


def jpeg(size: tuple[int, int] = (64, 64), color: tuple[int, int, int] = (200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="JPEG")
    return out.getvalue()


class FakeHttp:
    def __init__(self, images: dict[str, bytes]) -> None:
        self.images = images
        self.requests: list[str] = []

    async def get(self, url: str, *, follow_redirects: bool = False) -> httpx.Response:
        assert follow_redirects is False
        self.requests.append(url)
        if url in self.images:
            return httpx.Response(200, content=self.images[url])
        return httpx.Response(404)


def make(images: dict[str, bytes]) -> tuple[AlbumArtIcons, FakeHttp, FakeYoto]:
    http, yoto = FakeHttp(images), FakeYoto()
    return AlbumArtIcons(http, yoto, DictSettings()), http, yoto


def test_large_thumbnail_url_rewrites_size_suffix() -> None:
    assert large_thumbnail_url(THUMB) == THUMB_LARGE
    plain = "https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg"
    assert large_thumbnail_url(plain) == plain


def test_render_makes_a_16x16_png() -> None:
    png = render_album_icon(jpeg((300, 300)))
    with Image.open(io.BytesIO(png)) as icon:
        assert icon.format == "PNG"
        assert icon.size == (16, 16)


def test_render_keeps_the_centre_of_wide_thumbnails() -> None:
    wide = Image.new("RGB", (160, 90), (0, 0, 0))
    wide.paste((250, 250, 0), (35, 0, 125, 90))  # yellow centre square, black bars
    out = io.BytesIO()
    wide.save(out, format="PNG")
    with Image.open(io.BytesIO(render_album_icon(out.getvalue()))) as icon:
        r, g, b = icon.convert("RGB").getpixel((0, 8))
    assert r > 200 and g > 200 and b < 80  # edge pixel comes from the yellow, not a bar


async def test_uploads_icon_from_large_thumbnail() -> None:
    album, http, yoto = make({THUMB_LARGE: jpeg()})
    choice = await album.icon_for(THUMB)
    assert choice == IconChoice("up-1", f"https://i/{yoto.uploads[0]}")
    assert http.requests == [THUMB_LARGE]


async def test_falls_back_to_original_thumbnail_size() -> None:
    album, http, _ = make({THUMB: jpeg()})
    assert await album.icon_for(THUMB) is not None
    assert http.requests == [THUMB_LARGE, THUMB]


async def test_same_url_is_not_downloaded_twice() -> None:
    album, http, yoto = make({THUMB_LARGE: jpeg()})
    first = await album.icon_for(THUMB)
    second = await album.icon_for(THUMB)
    assert first == second
    assert len(http.requests) == 1
    assert len(yoto.uploads) == 1


async def test_identical_art_under_another_url_is_uploaded_once() -> None:
    other_large = large_thumbnail_url(OTHER_THUMB)
    album, _, yoto = make({THUMB_LARGE: jpeg(), other_large: jpeg()})
    assert await album.icon_for(THUMB) == await album.icon_for(OTHER_THUMB)
    assert len(yoto.uploads) == 1


async def test_rejects_hosts_outside_youtube() -> None:
    album, http, _ = make({})
    assert await album.icon_for("https://evil.example/cover.jpg") is None
    assert await album.icon_for("http://yt3.googleusercontent.com/abc") is None
    assert await album.icon_for(None) is None
    assert http.requests == []


async def test_missing_image_gives_none() -> None:
    album, _, yoto = make({})
    assert await album.icon_for(THUMB) is None
    assert yoto.uploads == []


async def test_picker_prefers_album_art_when_enabled() -> None:
    album, _, yoto = make({THUMB_LARGE: jpeg()})
    picker = IconPicker(IconCatalog(yoto), yoto, DictSettings(), album_art=album)
    choice = await picker.pick("The Lion Sleeps Tonight", "", "orange", THUMB)
    assert choice is not None
    assert choice.media_id == "up-1"


async def test_picker_falls_back_to_library_without_art() -> None:
    album, _, yoto = make({})
    picker = IconPicker(IconCatalog(yoto), yoto, DictSettings(), album_art=album)
    choice = await picker.pick("The Lion Sleeps Tonight", "", "orange", THUMB)
    assert choice == IconChoice("m-lion", "https://i/lion.png")


async def test_picker_falls_back_to_library_when_album_art_breaks() -> None:
    class BrokenAlbum:
        async def icon_for(self, thumbnail_url: str | None) -> IconChoice | None:
            raise OSError("cannot identify image file")

    yoto = FakeYoto()
    picker = IconPicker(IconCatalog(yoto), yoto, DictSettings(), album_art=BrokenAlbum())
    choice = await picker.pick("The Lion Sleeps Tonight", "", "orange", THUMB)
    assert choice == IconChoice("m-lion", "https://i/lion.png")


async def test_picker_ignores_thumbnail_when_album_art_disabled() -> None:
    yoto = FakeYoto()
    picker = IconPicker(IconCatalog(yoto), yoto, DictSettings())
    choice = await picker.pick("The Lion Sleeps Tonight", "", "orange", THUMB)
    assert choice == IconChoice("m-lion", "https://i/lion.png")
