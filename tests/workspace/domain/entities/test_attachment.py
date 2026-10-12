import pytest
from pydantic import ValidationError

from lumen.workspace.domain.entities import Attachment
from lumen.workspace.domain.enums import AttachmentKind

FILE = {
    "kind": AttachmentKind.FILE,
    "name": "worksheet.pdf",
    "s3_object_key": "homeworks/h/1.pdf",
    "mime_type": "application/pdf",
    "file_size_bytes": 2_048,
}
LINK = {"kind": AttachmentKind.LINK, "url": "https://example.com/reading"}


class TestFile:
    def test_accepts_a_complete_file(self):
        assert Attachment(**FILE).name == "worksheet.pdf"

    @pytest.mark.parametrize("missing", ["name", "s3_object_key", "mime_type", "file_size_bytes"])
    def test_needs_every_file_column(self, missing):
        with pytest.raises(ValidationError, match="A file needs"):
            Attachment(**(FILE | {missing: None}))

    def test_carries_no_url(self):
        with pytest.raises(ValidationError, match="A file needs"):
            Attachment(**(FILE | {"url": "https://example.com"}))

    def test_rejects_an_empty_file(self):
        with pytest.raises(ValidationError):
            Attachment(**(FILE | {"file_size_bytes": 0}))


class TestLink:
    def test_accepts_a_link_without_a_label(self):
        link = Attachment(**LINK)

        assert link.url == "https://example.com/reading"
        assert link.name is None

    def test_keeps_an_optional_label(self):
        assert Attachment(**(LINK | {"name": "Reading"})).name == "Reading"

    def test_needs_a_url(self):
        with pytest.raises(ValidationError, match="A link needs a url"):
            Attachment(kind=AttachmentKind.LINK)

    @pytest.mark.parametrize("column", ["s3_object_key", "mime_type", "file_size_bytes"])
    def test_carries_no_file_details(self, column):
        with pytest.raises(ValidationError, match="A link needs a url and no file details"):
            Attachment(**(LINK | {column: FILE[column]}))

    @pytest.mark.parametrize(
        "url", ["ftp://example.com/a", "javascript:alert(1)", "example.com", "https://"]
    )
    def test_accepts_only_http_and_https(self, url):
        with pytest.raises(ValidationError, match="http or https"):
            Attachment(**(LINK | {"url": url}))

    def test_limits_the_url_length(self):
        with pytest.raises(ValidationError):
            Attachment(**(LINK | {"url": "https://example.com/" + "a" * 2048}))
