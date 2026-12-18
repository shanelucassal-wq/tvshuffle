import uuid

from app.ids import uuid7


def test_uuid7_version_and_order():
    ids = [uuid7() for _ in range(50)]
    assert all(uuid.UUID(i).version == 7 for i in ids)
    assert len(set(ids)) == 50
    assert ids[0][:8] <= ids[-1][:8]
