"""Track icons made from album art: the song's thumbnail, colour-boosted and shrunk to 16x16."""

import hashlib
import io
import logging
import re
from typing import Protocol

import httpx
from PIL import Image, ImageEnhance

from app.icons.picker import IconChoice, IconUploader, SettingsStore
from app.youtube.urls import is_allowed_image_url

log = logging.getLogger(__name__)

ICON_SIZE = 16
# Small pixel art reads better with punchier colours and a short palette.
CONTRAST = 1.4
SATURATION = 1.6
PALETTE_COLORS = 12
MAX_IMAGE_BYTES = 5 * 1024 * 1024
LARGE_SIZE_SUFFIX = "=w544-h544-l90-rj"
_SIZE_SUFFIX_RE = re.compile(r"=w\d+-h\d+[^/]*$")


def large_thumbnail_url(url: str) -> str:
    """Ask Google's image server for a bigger copy (YouTube Music lists 60-120 px thumbnails)."""
    return _SIZE_SUFFIX_RE.sub(LARGE_SIZE_SUFFIX, url)


def render_album_icon(image_bytes: bytes) -> bytes:
    """Turn album art into a 16x16 PNG: square it, boost contrast and colour, cut the palette."""
    with Image.open(io.BytesIO(image_bytes)) as source:
        image = source.convert("RGB")
    width, height = image.size
    if width != height:  # video thumbnails are 16:9: keep the centre square
        side = min(width, height)
        left, top = (width - side) // 2, (height - side) // 2
        image = image.crop((left, top, left + side, top + side))
    image = ImageEnhance.Contrast(image).enhance(CONTRAST)
    image = ImageEnhance.Color(image).enhance(SATURATION)
    small = image.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
    small = small.quantize(colors=PALETTE_COLORS, method=Image.Quantize.MEDIANCUT).convert("RGB")
    out = io.BytesIO()
    small.save(out, format="PNG")
    return out.getvalue()


class ImageFetcher(Protocol):
    async def get(self, url: str, *, follow_redirects: bool = ...) -> httpx.Response: ...


class AlbumArtIcons:
    """Uploads one Yoto icon per distinct album cover and remembers it."""

    def __init__(self, http: ImageFetcher, uploader: IconUploader, settings: SettingsStore) -> None:
        self._http = http
        self._uploader = uploader
        self._settings = settings

    async def icon_for(self, thumbnail_url: str | None) -> IconChoice | None:
        if not thumbnail_url or not is_allowed_image_url(thumbnail_url):
            return None
        url_key = f"album_icon_url:{_digest(thumbnail_url.encode())}"
        if cached := self._load(url_key):
            return cached

        image = await self._download(thumbnail_url)
        if image is None:
            return None
        png = render_album_icon(image)
        # Songs from one album share a cover, often under different URLs: upload it once.
        png_key = f"album_icon_png:{_digest(png)}"
        choice = self._load(png_key)
        if choice is None:
            icon = await self._uploader.upload_icon(png, f"yotube-album-{_digest(png)[:12]}.png")
            choice = IconChoice(icon.media_id, icon.url)
            self._save(png_key, choice)
        self._save(url_key, choice)
        return choice

    async def _download(self, thumbnail_url: str) -> bytes | None:
        for url in dict.fromkeys((large_thumbnail_url(thumbnail_url), thumbnail_url)):
            if not is_allowed_image_url(url):
                continue
            response = await self._http.get(url, follow_redirects=False)
            if response.is_success and 0 < len(response.content) <= MAX_IMAGE_BYTES:
                return response.content
            log.info("Album art not available at %s (HTTP %s)", url, response.status_code)
        return None

    def _load(self, key: str) -> IconChoice | None:
        if stored := self._settings.get(key):
            media_id, url = stored.split("|", 1)
            return IconChoice(media_id, url)
        return None

    def _save(self, key: str, choice: IconChoice) -> None:
        self._settings.set(key, f"{choice.media_id}|{choice.url}")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:32]
