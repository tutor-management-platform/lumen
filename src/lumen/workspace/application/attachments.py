import logging
import re
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
    StorageUnavailableError,
)
from lumen.core.storage import FileStorage, ObjectInfo, PresignedUpload
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.material.application.materials import GetMaterialsByIdsUseCase, GetMaterialUseCase
from lumen.material.domain.material import Material
from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId, UserId
from lumen.workspace.application.homeworks import (
    GetOwnedHomeworkUseCase,
    GetReadableHomeworkUseCase,
)
from lumen.workspace.domain.attachment import (
    AttachmentKind,
    AttachmentSource,
    HomeworkAttachment,
    HomeworkMaterial,
)
from lumen.workspace.domain.ports import HomeworkAttachmentRepository, HomeworkMaterialRepository

log = logging.getLogger(__name__)

_OWN_UPLOAD = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}(\.[a-z0-9]{1,10})?")


class ReserveUploadCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)


def upload_prefix(homework_id: HomeworkId) -> str:
    return f"homeworks/{homework_id}"


async def uploaded_object(key: str, expected_prefix: str, storage: FileStorage) -> ObjectInfo:
    prefix, _, name = key.rpartition("/")
    if prefix != expected_prefix or not _OWN_UPLOAD.fullmatch(name):
        raise InvalidInputError("The key is not an upload reserved for this homework")
    try:
        stored = await storage.get_object_info(key)
    except ResourceNotFoundError as error:
        raise InvalidStateError("The file has not been uploaded yet") from error
    if stored.size_bytes == 0:
        raise InvalidInputError("The uploaded file is empty")
    return stored


class AttachFileCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.FILE] = AttachmentKind.FILE
    key: str = Field(min_length=1, max_length=512)
    file_name: str = Field(min_length=1, max_length=255)

    async def prepare(self, homework_id: HomeworkId, storage: FileStorage) -> HomeworkAttachment:
        stored = await uploaded_object(self.key, upload_prefix(homework_id), storage)
        return HomeworkAttachment(
            homework_id=homework_id,
            kind=self.kind,
            name=self.file_name,
            s3_object_key=self.key,
            mime_type=stored.content_type,
            file_size_bytes=stored.size_bytes,
        )


class AttachLinkCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    kind: Literal[AttachmentKind.LINK] = AttachmentKind.LINK
    url: str
    name: str | None = None

    async def prepare(self, homework_id: HomeworkId, storage: FileStorage) -> HomeworkAttachment:
        return HomeworkAttachment(
            homework_id=homework_id, kind=self.kind, url=self.url, name=self.name
        )


type AttachToHomeworkCommand = AttachFileCommand | AttachLinkCommand


class HomeworkAttachmentEntry(BaseModel):
    id: UUID
    kind: AttachmentKind
    source: AttachmentSource
    name: str | None
    attached_at: AwareDatetime
    mime_type: str | None = None
    file_size_bytes: int | None = None
    url: str | None = None

    @classmethod
    def of_upload(cls, attachment: HomeworkAttachment) -> Self:
        return cls(
            id=attachment.id,
            kind=attachment.kind,
            source=AttachmentSource.UPLOAD,
            name=attachment.name,
            attached_at=attachment.created_at,
            mime_type=attachment.mime_type,
            file_size_bytes=attachment.file_size_bytes,
            url=attachment.url,
        )

    @classmethod
    def of_material(cls, material: Material, attached_at: AwareDatetime) -> Self:
        return cls(
            id=material.id,
            kind=AttachmentKind.FILE,
            source=AttachmentSource.LIBRARY,
            name=material.title,
            attached_at=attached_at,
            mime_type=material.mime_type,
            file_size_bytes=material.file_size_bytes,
        )


class AttachToHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        attachment_repo: HomeworkAttachmentRepository,
        storage: FileStorage,
        get_owned_homework: GetOwnedHomeworkUseCase,
    ) -> None:
        self.uow = uow
        self.attachment_repo = attachment_repo
        self.storage = storage
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: AttachToHomeworkCommand
    ) -> HomeworkAttachmentEntry:
        await self.get_owned_homework(tutor_id, homework_id)

        attachment = await command.prepare(homework_id, self.storage)

        await self.attachment_repo.create(attachment)
        await self.uow.commit()

        return HomeworkAttachmentEntry.of_upload(attachment)


class ReserveHomeworkUploadUseCase:
    def __init__(self, storage: FileStorage, get_owned_homework: GetOwnedHomeworkUseCase) -> None:
        self.storage = storage
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: ReserveUploadCommand
    ) -> PresignedUpload:
        await self.get_owned_homework(tutor_id, homework_id)
        return await self.storage.generate_presigned_upload_url(
            upload_prefix(homework_id),
            command.file_name,
            command.mime_type,
            command.file_size_bytes,
        )


class AttachMaterialToHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        homework_material_repo: HomeworkMaterialRepository,
        get_owned_homework: GetOwnedHomeworkUseCase,
        get_material: GetMaterialUseCase,
    ) -> None:
        self.uow = uow
        self.homework_material_repo = homework_material_repo
        self.get_owned_homework = get_owned_homework
        self.get_material = get_material

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, material_id: MaterialId
    ) -> HomeworkAttachmentEntry:
        await self.get_owned_homework(tutor_id, homework_id)
        material = await self.get_material(tutor_id, material_id)

        if await self.homework_material_repo.exists(homework_id, material_id):
            raise ResourceAlreadyExistsError("Homework material", material_id)

        link = HomeworkMaterial(homework_id=homework_id, material_id=material_id)
        await self.homework_material_repo.create(link)
        await self.uow.commit()

        return HomeworkAttachmentEntry.of_material(material, link.attached_at)


class GetHomeworkAttachmentsUseCase:
    def __init__(
        self,
        attachment_repo: HomeworkAttachmentRepository,
        homework_material_repo: HomeworkMaterialRepository,
        get_readable_homework: GetReadableHomeworkUseCase,
        get_materials_by_ids: GetMaterialsByIdsUseCase,
    ) -> None:
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.get_readable_homework = get_readable_homework
        self.get_materials_by_ids = get_materials_by_ids

    async def __call__(
        self, claims: AccessClaims, homework_id: HomeworkId
    ) -> list[HomeworkAttachmentEntry]:
        access = await self.get_readable_homework(claims, homework_id)

        uploads = await self.attachment_repo.list_by_homework(homework_id)
        links = await self.homework_material_repo.list_by_homework(homework_id)
        materials = await self.get_materials_by_ids(
            access.tutor_id, [link.material_id for link in links]
        )
        attached_at = {link.material_id: link.attached_at for link in links}

        entries = [HomeworkAttachmentEntry.of_upload(upload) for upload in uploads] + [
            HomeworkAttachmentEntry.of_material(material, attached_at[material.id])
            for material in materials
        ]
        return sorted(entries, key=lambda entry: entry.attached_at)


class GetHomeworkAttachmentDownloadUrlUseCase:
    def __init__(
        self,
        attachment_repo: HomeworkAttachmentRepository,
        homework_material_repo: HomeworkMaterialRepository,
        storage: FileStorage,
        get_readable_homework: GetReadableHomeworkUseCase,
        get_materials_by_ids: GetMaterialsByIdsUseCase,
    ) -> None:
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.storage = storage
        self.get_readable_homework = get_readable_homework
        self.get_materials_by_ids = get_materials_by_ids

    async def __call__(
        self, claims: AccessClaims, homework_id: HomeworkId, attachment_id: UUID
    ) -> str:
        access = await self.get_readable_homework(claims, homework_id)

        upload = await self.attachment_repo.get(homework_id, HomeworkAttachmentId(attachment_id))
        if upload is not None:
            if upload.kind is not AttachmentKind.FILE or upload.s3_object_key is None:
                raise InvalidInputError("A link has nothing to download")
            return await self.storage.generate_presigned_download_url(
                upload.s3_object_key, upload.name or "download"
            )

        material_id = MaterialId(attachment_id)
        materials = (
            await self.get_materials_by_ids(access.tutor_id, [material_id])
            if await self.homework_material_repo.exists(homework_id, material_id)
            else []
        )
        if not materials:
            raise ResourceNotFoundError("Homework attachment", attachment_id)
        return await self.storage.generate_presigned_download_url(
            materials[0].s3_object_key, materials[0].file_name
        )


class DetachFromHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        attachment_repo: HomeworkAttachmentRepository,
        homework_material_repo: HomeworkMaterialRepository,
        storage: FileStorage,
        get_owned_homework: GetOwnedHomeworkUseCase,
    ) -> None:
        self.uow = uow
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.storage = storage
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, attachment_id: UUID
    ) -> None:
        await self.get_owned_homework(tutor_id, homework_id)

        upload = await self.attachment_repo.get(homework_id, HomeworkAttachmentId(attachment_id))
        if upload is None:
            await self.homework_material_repo.delete(homework_id, MaterialId(attachment_id))
            await self.uow.commit()
            return

        await self.attachment_repo.delete(upload.id)
        await self.uow.commit()
        if upload.s3_object_key is not None:
            try:
                await self.storage.delete_object(upload.s3_object_key)
            except StorageUnavailableError:
                log.warning("Left a detached homework file in storage: %s", upload.s3_object_key)
