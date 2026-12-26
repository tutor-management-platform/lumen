from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from uuid6 import uuid7

from lumen.core.storage import FileStorage, ObjectInfo
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
    StorageUnavailableError,
)
from lumen.workspace.application.attachments import (
    AttachFileCommand,
    AttachLinkCommand,
    AttachMaterialToHomeworkUseCase,
    AttachToHomeworkUseCase,
    DetachFromHomeworkUseCase,
    GetHomeworkAttachmentDownloadUrlUseCase,
    GetHomeworkAttachmentsUseCase,
    ReserveHomeworkUploadUseCase,
    ReserveUploadCommand,
)
from lumen.workspace.application.homeworks import HomeworkAccess
from lumen.workspace.domain.attachment import (
    AttachmentKind,
    AttachmentSource,
    HomeworkAttachment,
    HomeworkMaterial,
)

FILE = ReserveUploadCommand(
    file_name="worksheet.pdf", mime_type="application/pdf", file_size_bytes=2_048
)
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


def own_key(homework, extension: str = ".pdf") -> str:
    return f"homeworks/{homework.id}/{uuid7()}{extension}"


class TestAttachCommands:
    @pytest.fixture
    def storage(self) -> AsyncMock:
        return AsyncMock(spec=FileStorage)

    class TestAttachFileCommand:
        # GIVEN a file uploaded for a homework
        # WHEN it is prepared as an attachment
        # THEN its size and type come from the storage
        async def test_takes_size_and_type_from_the_stored_object(self, storage, homework):
            key = own_key(homework)
            storage.get_object_info.return_value = ObjectInfo(
                key=key, size_bytes=2_048, content_type="application/pdf"
            )

            attachment = await AttachFileCommand(key=key, file_name="worksheet.pdf").prepare(
                homework.id, storage
            )

            storage.get_object_info.assert_awaited_once_with(key)
            assert attachment.kind is AttachmentKind.FILE
            assert attachment.homework_id == homework.id
            assert attachment.name == "worksheet.pdf"
            assert attachment.s3_object_key == key
            assert (attachment.mime_type, attachment.file_size_bytes) == ("application/pdf", 2_048)

        # GIVEN an uploaded file whose key has no extension
        # WHEN it is prepared as an attachment
        # THEN the key is accepted
        async def test_accepts_a_key_without_an_extension(self, storage, homework):
            key = own_key(homework, extension="")
            storage.get_object_info.return_value = ObjectInfo(
                key=key, size_bytes=1, content_type="application/octet-stream"
            )

            attachment = await AttachFileCommand(key=key, file_name="notes").prepare(
                homework.id, storage
            )

            assert attachment.s3_object_key == key

        # GIVEN a key that was not reserved for this homework
        # WHEN it is prepared as an attachment
        # THEN the key is refused, and the storage is not asked
        @pytest.mark.parametrize(
            "key",
            [
                f"{uuid7()}.pdf",
                f"homeworks/{uuid4()}/{uuid7()}.pdf",
                "materials/tutor/{uuid}.pdf",
                "homeworks/{homework}/submissions/{uuid}/{uuid}.pdf",
                "homeworks/{homework}/../{uuid}.pdf",
                "homeworks/{homework}/notes.pdf",
            ],
        )
        async def test_refuses_a_key_not_reserved_for_this_homework(self, storage, homework, key):
            key = key.format(homework=homework.id, uuid=uuid7())

            with pytest.raises(InvalidInputError):
                await AttachFileCommand(key=key, file_name="x.pdf").prepare(homework.id, storage)
            storage.get_object_info.assert_not_awaited()

        # GIVEN a reserved key without an uploaded file
        # WHEN it is prepared as an attachment
        # THEN the request is refused
        async def test_waits_for_the_upload_to_finish(self, storage, homework):
            key = own_key(homework)
            storage.get_object_info.side_effect = ResourceNotFoundError("Stored file", key)

            with pytest.raises(InvalidStateError):
                await AttachFileCommand(key=key, file_name="x.pdf").prepare(homework.id, storage)

        # GIVEN an uploaded file of zero bytes
        # WHEN it is prepared as an attachment
        # THEN the file is refused
        async def test_refuses_an_empty_upload(self, storage, homework):
            key = own_key(homework)
            storage.get_object_info.return_value = ObjectInfo(
                key=key, size_bytes=0, content_type="application/pdf"
            )

            with pytest.raises(InvalidInputError):
                await AttachFileCommand(key=key, file_name="x.pdf").prepare(homework.id, storage)

    class TestAttachLinkCommand:
        # GIVEN a link with a name
        # WHEN it is prepared as an attachment
        # THEN it has the address and the name, and the storage is not asked
        async def test_needs_nothing_from_storage(self, storage, homework):
            command = AttachLinkCommand(url="https://example.com/read", name="Reading")

            attachment = await command.prepare(homework.id, storage)

            storage.get_object_info.assert_not_awaited()
            assert attachment.kind is AttachmentKind.LINK
            assert (attachment.url, attachment.name) == ("https://example.com/read", "Reading")


class TestReserveHomeworkUpload:
    @pytest.fixture
    def use_case(self, storage, homework_repo) -> ReserveHomeworkUploadUseCase:
        return ReserveHomeworkUploadUseCase(storage, homework_repo)

    # GIVEN a homework of the tutor
    # WHEN the tutor reserves an upload for it
    # THEN the link is signed for a key in the folder of the homework
    async def test_signs_an_upload_under_the_homework(self, use_case, storage, homework, tutor_id):
        upload = await use_case(tutor_id, homework.id, FILE)

        storage.generate_presigned_upload_url.assert_awaited_once_with(
            f"homeworks/{homework.id}", "worksheet.pdf", "application/pdf", 2_048
        )
        assert upload.key.startswith(f"homeworks/{homework.id}/")

    # GIVEN a homework of another tutor
    # WHEN an upload is reserved for it
    # THEN the homework is not found, and nothing is signed
    @pytest.mark.usefixtures("foreign_homework")
    async def test_refuses_a_foreign_homework(
        self, use_case, storage, homework_repo, homework, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id, FILE)
        homework_repo.get_for_tutor.assert_awaited_once_with(tutor_id, homework.id)
        storage.generate_presigned_upload_url.assert_not_awaited()


class TestAttachToHomework:
    @pytest.fixture
    def use_case(
        self, uow, homework_attachment_repo, storage, homework_repo
    ) -> AttachToHomeworkUseCase:
        return AttachToHomeworkUseCase(uow, homework_attachment_repo, storage, homework_repo)

    @pytest.fixture
    def uploaded_key(self, storage, homework) -> str:
        key = f"homeworks/{homework.id}/{uuid7()}.pdf"
        storage.get_object_info.return_value = ObjectInfo(
            key=key, size_bytes=2_048, content_type="application/pdf"
        )
        return key

    # GIVEN a homework and a file uploaded for it
    # WHEN the tutor attaches the file
    # THEN the attachment is stored, committed and returned as an upload
    async def test_stores_a_file_once_it_is_uploaded(
        self, use_case, homework_attachment_repo, uow, uploaded_key, homework, tutor_id
    ):
        entry = await use_case(
            tutor_id, homework.id, AttachFileCommand(key=uploaded_key, file_name="worksheet.pdf")
        )

        [stored], _ = homework_attachment_repo.create.await_args
        assert stored.s3_object_key == uploaded_key
        assert entry.id == stored.id
        assert entry.kind is AttachmentKind.FILE
        assert entry.source is AttachmentSource.UPLOAD
        assert (entry.name, entry.file_size_bytes) == ("worksheet.pdf", 2_048)
        uow.commit.assert_awaited_once()

    # GIVEN a reserved key without an uploaded file
    # WHEN the tutor attaches it
    # THEN the request is refused, and nothing is stored
    async def test_stores_nothing_for_a_file_not_uploaded_yet(
        self, use_case, homework_attachment_repo, storage, uow, uploaded_key, homework, tutor_id
    ):
        storage.get_object_info.side_effect = ResourceNotFoundError("Stored file", uploaded_key)

        with pytest.raises(InvalidStateError):
            await use_case(
                tutor_id, homework.id, AttachFileCommand(key=uploaded_key, file_name="x.pdf")
            )
        homework_attachment_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a homework of the tutor
    # WHEN the tutor attaches a link
    # THEN the link is stored and returned
    async def test_stores_a_link_right_away(
        self, use_case, homework_attachment_repo, homework, tutor_id
    ):
        entry = await use_case(
            tutor_id, homework.id, AttachLinkCommand(url="https://example.com/read", name="Reading")
        )

        homework_attachment_repo.create.assert_awaited_once()
        assert entry.kind is AttachmentKind.LINK
        assert entry.url == "https://example.com/read"

    # GIVEN a homework of another tutor
    # WHEN a file is attached to it
    # THEN the homework is not found, and nothing is read from the storage or stored
    @pytest.mark.usefixtures("foreign_homework")
    async def test_refuses_a_foreign_homework(
        self,
        use_case,
        homework_repo,
        homework_attachment_repo,
        storage,
        uow,
        uploaded_key,
        homework,
        tutor_id,
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id, homework.id, AttachFileCommand(key=uploaded_key, file_name="x.pdf")
            )
        homework_repo.get_for_tutor.assert_awaited_once_with(tutor_id, homework.id)
        storage.get_object_info.assert_not_awaited()
        homework_attachment_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestAttachMaterialToHomework:
    @pytest.fixture
    def use_case(self, uow, homework_material_repo, homework_repo, get_material):
        return AttachMaterialToHomeworkUseCase(
            uow, homework_material_repo, homework_repo, get_material
        )

    # GIVEN a homework and a material of the tutor
    # WHEN the tutor attaches the material
    # THEN the link to the material is stored and returned as an item of the library
    async def test_links_a_library_material(
        self, use_case, homework_material_repo, get_material, uow, homework, material, tutor_id
    ):
        entry = await use_case(tutor_id, homework.id, material.id)

        get_material.assert_awaited_once_with(tutor_id, material.id)
        [link], _ = homework_material_repo.create.await_args
        assert (link.homework_id, link.material_id) == (homework.id, material.id)
        assert entry.id == material.id
        assert entry.kind is AttachmentKind.FILE
        assert entry.source is AttachmentSource.LIBRARY
        assert entry.name == material.title
        uow.commit.assert_awaited_once()

    # GIVEN a material of another tutor
    # WHEN it is attached to the homework
    # THEN the material is not found, and nothing is stored
    async def test_refuses_a_material_of_another_tutor(
        self, use_case, homework_material_repo, get_material, homework, material, tutor_id
    ):
        get_material.side_effect = ResourceNotFoundError("Material", material.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id, material.id)
        homework_material_repo.create.assert_not_awaited()

    # GIVEN a material that is already attached to the homework
    # WHEN the tutor attaches it again
    # THEN the request is refused, and nothing is stored
    async def test_refuses_the_same_material_twice(
        self, use_case, homework_material_repo, uow, homework, material, tutor_id
    ):
        homework_material_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, homework.id, material.id)
        homework_material_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a homework of another tutor
    # WHEN a material is attached to it
    # THEN the homework is not found, the material is not read, and nothing is stored
    @pytest.mark.usefixtures("foreign_homework")
    async def test_refuses_a_foreign_homework(
        self,
        use_case,
        homework_repo,
        homework_material_repo,
        get_material,
        homework,
        material,
        tutor_id,
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id, material.id)
        homework_repo.get_for_tutor.assert_awaited_once_with(tutor_id, homework.id)
        get_material.assert_not_awaited()
        homework_material_repo.create.assert_not_awaited()


class TestDetachFromHomework:
    @pytest.fixture
    def use_case(
        self, uow, homework_attachment_repo, homework_material_repo, storage, homework_repo
    ):
        return DetachFromHomeworkUseCase(
            uow, homework_attachment_repo, homework_material_repo, storage, homework_repo
        )

    @pytest.fixture
    def stored_file(self, homework_attachment_repo, homework) -> HomeworkAttachment:
        attachment = HomeworkAttachment(
            homework_id=homework.id,
            kind=AttachmentKind.FILE,
            name="worksheet.pdf",
            s3_object_key="homeworks/h/1.pdf",
            mime_type="application/pdf",
            file_size_bytes=2_048,
        )
        homework_attachment_repo.get.return_value = attachment
        return attachment

    # GIVEN a homework with an uploaded file
    # WHEN the tutor detaches the file
    # THEN the attachment is deleted, and then its file in the storage
    async def test_removes_a_one_off_file_and_its_object(
        self,
        use_case,
        homework_attachment_repo,
        homework_material_repo,
        storage,
        uow,
        stored_file,
        homework,
        tutor_id,
    ):
        await use_case(tutor_id, homework.id, stored_file.id)

        homework_attachment_repo.delete.assert_awaited_once_with(stored_file.id)
        uow.commit.assert_awaited_once()
        storage.delete_object.assert_awaited_once_with("homeworks/h/1.pdf")
        homework_material_repo.delete.assert_not_awaited()

    # GIVEN a homework with an uploaded file and a storage that is down
    # WHEN the tutor detaches the file
    # THEN the attachment is still deleted, and no error is raised
    async def test_keeps_the_detach_when_storage_is_down(
        self, use_case, homework_attachment_repo, storage, uow, stored_file, homework, tutor_id
    ):
        storage.delete_object.side_effect = StorageUnavailableError("down")

        await use_case(tutor_id, homework.id, stored_file.id)

        uow.commit.assert_awaited_once()

    # GIVEN a homework with an attached link
    # WHEN the tutor detaches it
    # THEN the link is deleted, and the storage is not touched
    async def test_removes_a_link_without_touching_storage(
        self, use_case, homework_attachment_repo, storage, homework, tutor_id
    ):
        link = HomeworkAttachment(
            homework_id=homework.id, kind=AttachmentKind.LINK, url="https://a.io"
        )
        homework_attachment_repo.get.return_value = link

        await use_case(tutor_id, homework.id, link.id)

        homework_attachment_repo.delete.assert_awaited_once_with(link.id)
        storage.delete_object.assert_not_awaited()

    # GIVEN a homework with an attached material
    # WHEN the tutor detaches it
    # THEN only the link to the material is deleted, and its file stays
    async def test_unlinks_a_library_material_and_keeps_it(
        self, use_case, homework_material_repo, storage, uow, homework, material, tutor_id
    ):
        await use_case(tutor_id, homework.id, material.id)

        homework_material_repo.delete.assert_awaited_once_with(homework.id, material.id)
        uow.commit.assert_awaited_once()
        storage.delete_object.assert_not_awaited()

    # GIVEN an id that is not attached to the homework
    # WHEN the tutor detaches it
    # THEN no error is raised, and no file is deleted
    async def test_is_idempotent_for_an_unknown_id(self, use_case, storage, homework, tutor_id):
        await use_case(tutor_id, homework.id, uuid4())

        storage.delete_object.assert_not_awaited()

    # GIVEN a homework of another tutor
    # WHEN something is detached from it
    # THEN the homework is not found, and nothing is deleted
    @pytest.mark.usefixtures("foreign_homework")
    async def test_refuses_a_foreign_homework(
        self,
        use_case,
        homework_repo,
        homework_attachment_repo,
        homework_material_repo,
        homework,
        tutor_id,
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, homework.id, uuid4())
        homework_repo.get_for_tutor.assert_awaited_once_with(tutor_id, homework.id)
        homework_attachment_repo.delete.assert_not_awaited()
        homework_material_repo.delete.assert_not_awaited()


class TestGetHomeworkAttachments:
    @pytest.fixture
    def get_materials_by_ids(self, material) -> AsyncMock:
        return AsyncMock(return_value=[material])

    @pytest.fixture
    def use_case(
        self,
        homework_attachment_repo,
        homework_material_repo,
        get_readable_homework,
        get_materials_by_ids,
    ):
        return GetHomeworkAttachmentsUseCase(
            homework_attachment_repo,
            homework_material_repo,
            get_readable_homework,
            get_materials_by_ids,
        )

    # GIVEN a homework with two uploads and a material attached between them
    # WHEN the tutor opens the attachments
    # THEN all three are returned in the order they were attached, with their source
    async def test_merges_uploads_and_library_items_by_attach_time(
        self,
        use_case,
        homework_attachment_repo,
        homework_material_repo,
        get_materials_by_ids,
        homework,
        material,
        tutor_id,
        tutor_claims,
    ):
        first = HomeworkAttachment(
            homework_id=homework.id, kind=AttachmentKind.LINK, url="https://a.io", created_at=START
        )
        last = HomeworkAttachment(
            homework_id=homework.id,
            kind=AttachmentKind.FILE,
            name="notes.pdf",
            s3_object_key="homeworks/h/notes.pdf",
            mime_type="application/pdf",
            file_size_bytes=10,
            created_at=START + timedelta(hours=2),
        )
        homework_attachment_repo.list_by_homework.return_value = [first, last]
        homework_material_repo.list_by_homework.return_value = [
            HomeworkMaterial(
                homework_id=homework.id,
                material_id=material.id,
                attached_at=START + timedelta(hours=1),
            )
        ]

        entries = await use_case(tutor_claims, homework.id)

        assert [entry.id for entry in entries] == [first.id, material.id, last.id]
        assert [entry.source for entry in entries] == [
            AttachmentSource.UPLOAD,
            AttachmentSource.LIBRARY,
            AttachmentSource.UPLOAD,
        ]
        assert entries[1].name == material.title
        assert entries[1].mime_type == material.mime_type
        get_materials_by_ids.assert_awaited_once_with(tutor_id, [material.id])

    # GIVEN an attached material that no longer exists
    # WHEN the tutor opens the attachments
    # THEN the material is left out
    async def test_skips_a_material_that_is_gone(
        self,
        use_case,
        homework_material_repo,
        get_materials_by_ids,
        homework,
        material,
        tutor_claims,
    ):
        homework_material_repo.list_by_homework.return_value = [
            HomeworkMaterial(homework_id=homework.id, material_id=material.id)
        ]
        get_materials_by_ids.return_value = []

        assert await use_case(tutor_claims, homework.id) == []

    # GIVEN a student and a homework with an attached material
    # WHEN the student opens the attachments
    # THEN the material is read as the tutor of the class
    async def test_reads_library_items_as_the_workspace_tutor_for_a_student(
        self,
        use_case,
        homework_material_repo,
        get_readable_homework,
        get_materials_by_ids,
        homework,
        material,
    ):
        owner = UserId(uuid4())
        get_readable_homework.return_value = HomeworkAccess(homework=homework, tutor_id=owner)
        homework_material_repo.list_by_homework.return_value = [
            HomeworkMaterial(homework_id=homework.id, material_id=material.id)
        ]
        claims = AccessClaims(user_id=UserId(uuid4()), role=Role.STUDENT)

        entries = await use_case(claims, homework.id)

        assert [entry.id for entry in entries] == [material.id]
        get_materials_by_ids.assert_awaited_once_with(owner, [material.id])

    # GIVEN a homework that the user may not read
    # WHEN the user opens the attachments
    # THEN the homework is not found, and no attachment is read
    @pytest.mark.usefixtures("foreign_homework")
    async def test_refuses_a_foreign_homework(
        self, use_case, homework_attachment_repo, homework, tutor_claims
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_claims, homework.id)
        homework_attachment_repo.list_by_homework.assert_not_awaited()


def upload(homework, **overrides) -> HomeworkAttachment:
    defaults = {
        "homework_id": homework.id,
        "kind": AttachmentKind.FILE,
        "name": "worksheet.pdf",
        "s3_object_key": "homeworks/h/1.pdf",
        "mime_type": "application/pdf",
        "file_size_bytes": 2_048,
    }
    return HomeworkAttachment(**(defaults | overrides))


class TestGetHomeworkAttachmentDownloadUrl:
    @pytest.fixture
    def get_materials_by_ids(self, material) -> AsyncMock:
        return AsyncMock(return_value=[material])

    @pytest.fixture
    def use_case(
        self,
        homework_attachment_repo,
        homework_material_repo,
        storage,
        get_readable_homework,
        get_materials_by_ids,
    ):
        return GetHomeworkAttachmentDownloadUrlUseCase(
            homework_attachment_repo,
            homework_material_repo,
            storage,
            get_readable_homework,
            get_materials_by_ids,
        )

    # GIVEN a homework with an uploaded file
    # WHEN the tutor downloads it
    # THEN the link is signed with the name of the file
    async def test_signs_a_one_off_file_under_its_name(
        self, use_case, homework_attachment_repo, storage, homework, tutor_claims
    ):
        attachment = upload(homework)
        homework_attachment_repo.get.return_value = attachment

        assert (
            await use_case(tutor_claims, homework.id, attachment.id)
            == "https://storage.test/download"
        )
        storage.generate_presigned_download_url.assert_awaited_once_with(
            "homeworks/h/1.pdf", "worksheet.pdf"
        )

    # GIVEN a homework with an attached material
    # WHEN the tutor downloads it
    # THEN the link is signed with the file name of the material
    async def test_signs_a_library_material_under_its_file_name(
        self,
        use_case,
        homework_material_repo,
        get_materials_by_ids,
        storage,
        homework,
        material,
        tutor_id,
        tutor_claims,
    ):
        homework_material_repo.exists.return_value = True

        assert (
            await use_case(tutor_claims, homework.id, material.id)
            == "https://storage.test/download"
        )
        get_materials_by_ids.assert_awaited_once_with(tutor_id, [material.id])
        storage.generate_presigned_download_url.assert_awaited_once_with(
            material.s3_object_key, material.file_name
        )

    # GIVEN a material that is not attached to the homework
    # WHEN the tutor downloads it through this homework
    # THEN it is not found, and nothing is signed
    async def test_skips_a_material_that_is_not_attached(
        self, use_case, get_materials_by_ids, storage, homework, material, tutor_claims
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_claims, homework.id, material.id)
        get_materials_by_ids.assert_not_awaited()
        storage.generate_presigned_download_url.assert_not_awaited()

    # GIVEN an attached material that no longer exists
    # WHEN the tutor downloads it
    # THEN it is not found
    async def test_reports_an_attached_material_that_is_gone(
        self,
        use_case,
        homework_material_repo,
        get_materials_by_ids,
        homework,
        material,
        tutor_claims,
    ):
        homework_material_repo.exists.return_value = True
        get_materials_by_ids.return_value = []

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_claims, homework.id, material.id)

    # GIVEN a homework with an attached link
    # WHEN the tutor downloads it
    # THEN the request is refused, because a link has no file
    async def test_has_nothing_to_download_for_a_link(
        self, use_case, homework_attachment_repo, homework, tutor_claims
    ):
        link = HomeworkAttachment(
            homework_id=homework.id, kind=AttachmentKind.LINK, url="https://a.io"
        )
        homework_attachment_repo.get.return_value = link

        with pytest.raises(InvalidInputError):
            await use_case(tutor_claims, homework.id, link.id)

    # GIVEN an id that is not attached to the homework
    # WHEN the tutor downloads it
    # THEN it is not found
    async def test_reports_an_unknown_attachment(self, use_case, homework, tutor_claims):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_claims, homework.id, uuid4())

    # GIVEN a homework that the user may not read
    # WHEN the user downloads an attachment
    # THEN the homework is not found, and no attachment is read
    @pytest.mark.usefixtures("foreign_homework")
    async def test_refuses_a_foreign_homework(
        self, use_case, homework_attachment_repo, homework, tutor_claims
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_claims, homework.id, uuid4())
        homework_attachment_repo.get.assert_not_awaited()
