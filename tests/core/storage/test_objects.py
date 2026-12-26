from uuid import UUID

import pytest

from lumen.core.storage.objects import build_key, content_disposition

OWNER = UUID("019273a4-0000-7000-8000-000000000001")
PREFIX = f"materials/{OWNER}"


class TestBuildKey:
    # GIVEN a prefix and a file name
    # WHEN a key is built
    # THEN it is the prefix and a UUID of version 7 with the extension of the file
    def test_lays_out_prefix_then_a_unique_part(self):
        key = build_key(PREFIX, "notes.pdf")

        grouping, owner, name = key.split("/")

        assert grouping == "materials"
        assert owner == str(OWNER)
        assert UUID(name.removesuffix(".pdf")).version == 7

    # GIVEN a file name with an extension in upper case
    # WHEN a key is built
    # THEN the extension is in lower case
    def test_lowercases_the_extension(self):
        assert build_key(PREFIX, "REPORT.PDF").endswith(".pdf")

    # GIVEN a file name without an extension
    # WHEN a key is built
    # THEN the key has no extension
    def test_omits_the_extension_when_the_filename_has_none(self):
        assert build_key(PREFIX, "README").split("/")[-1].count(".") == 0

    # GIVEN a file name with two extensions
    # WHEN a key is built
    # THEN the key has only the last one
    def test_keeps_only_the_last_extension(self):
        assert build_key(PREFIX, "archive.tar.gz").endswith(".gz")

    # GIVEN an extension that is empty, too long or not made of Latin letters and digits
    # WHEN a key is built
    # THEN the key has no extension
    @pytest.mark.parametrize(
        "filename",
        ["weird.тест", "spaced.p df", "long." + "x" * 20, "trailing.", "quote.pd'f"],
    )
    def test_drops_an_extension_that_is_not_plainly_alphanumeric(self, filename):
        assert build_key(PREFIX, filename).split("/")[-1].count(".") == 0

    # GIVEN a file name with a path that leads out of the folder
    # WHEN a key is built
    # THEN the key stays under the prefix and has no parts of this path
    def test_ignores_directory_parts_of_the_filename(self):
        key = build_key(PREFIX, "../../etc/passwd.pdf")

        assert ".." not in key
        assert key.startswith(f"{PREFIX}/")

    # GIVEN a prefix with slashes at both ends
    # WHEN a key is built
    # THEN the key starts without a slash and has one slash after the prefix
    def test_tolerates_a_prefix_with_stray_slashes(self):
        assert build_key("/materials/x/", "a.pdf").startswith("materials/x/")


class TestContentDisposition:
    # GIVEN a file name in Latin letters
    # WHEN the download header is built
    # THEN it has the plain name for old clients and the encoded one for new clients
    def test_carries_the_name_twice_for_old_and_new_clients(self):
        assert (
            content_disposition("notes.pdf")
            == "attachment; filename=\"notes.pdf\"; filename*=UTF-8''notes.pdf"
        )

    # GIVEN an image that the browser has to show
    # WHEN the header is built as inline
    # THEN it says inline instead of attachment
    def test_marks_an_inline_disposition_for_display_in_the_browser(self):
        assert content_disposition("me.png", inline=True).startswith('inline; filename="me.png"')

    # GIVEN a file name in Cyrillic
    # WHEN the download header is built
    # THEN the encoded name is percent-encoded UTF-8
    def test_percent_encodes_a_cyrillic_name(self):
        assert "filename*=UTF-8''%D0%BE%D1%82%D1%87" in content_disposition("отчёт.pdf")

    # GIVEN a file name with a space
    # WHEN the download header is built
    # THEN the space is percent-encoded in the encoded name
    def test_percent_encodes_spaces_rather_than_leaving_them_bare(self):
        header = content_disposition("grammar notes.pdf")

        assert "%20" in header.split("filename*=")[1]

    # GIVEN a file name with a double quote
    # WHEN the download header is built
    # THEN the quote is replaced in the plain name, so the header stays valid
    def test_neutralises_a_quote_that_would_break_the_header(self):
        header = content_disposition('a"b.pdf')

        assert header.split(";")[1].strip() == 'filename="a_b.pdf"'

    # GIVEN a file name in Cyrillic
    # WHEN the download header is built
    # THEN each letter is a question mark in the plain name
    def test_replaces_what_ascii_cannot_hold_in_the_plain_name(self):
        assert content_disposition("отчёт").split(";")[1].strip() == 'filename="?????"'

    # GIVEN an empty file name
    # WHEN the download header is built
    # THEN the file is named "download"
    def test_names_a_file_without_a_name_download(self):
        assert content_disposition("").split(";")[1].strip() == 'filename="download"'
