from uuid import UUID

import pytest

from lumen.core.storage.objects import build_key, content_disposition

OWNER = UUID("019273a4-0000-7000-8000-000000000001")
PREFIX = f"materials/{OWNER}"


class TestBuildKey:
    def test_lays_out_prefix_then_a_unique_part(self):
        key = build_key(PREFIX, "notes.pdf")

        grouping, owner, name = key.split("/")

        assert grouping == "materials"
        assert owner == str(OWNER)
        assert UUID(name.removesuffix(".pdf")).version == 7

    def test_lowercases_the_extension(self):
        assert build_key(PREFIX, "REPORT.PDF").endswith(".pdf")

    def test_omits_the_extension_when_the_filename_has_none(self):
        assert build_key(PREFIX, "README").split("/")[-1].count(".") == 0

    def test_keeps_only_the_last_extension(self):
        assert build_key(PREFIX, "archive.tar.gz").endswith(".gz")

    @pytest.mark.parametrize(
        "filename",
        ["weird.тест", "spaced.p df", "long." + "x" * 20, "trailing.", "quote.pd'f"],
    )
    def test_drops_an_extension_that_is_not_plainly_alphanumeric(self, filename):
        assert build_key(PREFIX, filename).split("/")[-1].count(".") == 0

    def test_ignores_directory_parts_of_the_filename(self):
        key = build_key(PREFIX, "../../etc/passwd.pdf")

        assert ".." not in key
        assert key.startswith(f"{PREFIX}/")

    def test_tolerates_a_prefix_with_stray_slashes(self):
        assert build_key("/materials/x/", "a.pdf").startswith("materials/x/")


class TestContentDisposition:
    def test_carries_the_name_twice_for_old_and_new_clients(self):
        assert (
            content_disposition("notes.pdf")
            == "attachment; filename=\"notes.pdf\"; filename*=UTF-8''notes.pdf"
        )

    def test_marks_an_inline_disposition_for_display_in_the_browser(self):
        assert content_disposition("me.png", inline=True).startswith('inline; filename="me.png"')

    def test_percent_encodes_a_cyrillic_name(self):
        assert "filename*=UTF-8''%D0%BE%D1%82%D1%87" in content_disposition("отчёт.pdf")

    def test_percent_encodes_spaces_rather_than_leaving_them_bare(self):
        header = content_disposition("grammar notes.pdf")

        assert "%20" in header.split("filename*=")[1]

    def test_neutralises_a_quote_that_would_break_the_header(self):
        header = content_disposition('a"b.pdf')

        assert header.split(";")[1].strip() == 'filename="a_b.pdf"'

    def test_replaces_what_ascii_cannot_hold_in_the_plain_name(self):
        assert content_disposition("отчёт").split(";")[1].strip() == 'filename="?????"'

    def test_names_a_file_without_a_name_download(self):
        assert content_disposition("").split(";")[1].strip() == 'filename="download"'
