from lumen.shared.domain.mixins import utcnow
from lumen.workspace.domain.entities import WorkspaceMaterial


class TestCreate:
    def test_records_the_pairing(self, workspace, material):
        attachment = WorkspaceMaterial(workspace_id=workspace.id, material_id=material.id)

        assert attachment.workspace_id == workspace.id
        assert attachment.material_id == material.id

    def test_stamps_the_attach_time(self, workspace, material):
        before = utcnow()

        attachment = WorkspaceMaterial(workspace_id=workspace.id, material_id=material.id)

        assert before <= attachment.attached_at <= utcnow()
