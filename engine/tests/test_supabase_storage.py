import pytest

from app.supabase_storage import object_key


def test_object_key_is_namespaced_by_owner_and_project():
    assert object_key("user-123", "project-456", "renders/final.mp4") == (
        "user-123/project-456/renders/final.mp4"
    )


@pytest.mark.parametrize(
    "owner,project,filename",
    [
        ("../other-user", "project", "file.png"),
        ("user", "../../other-project", "file.png"),
        ("user", "project", "../secret.txt"),
        ("user", "project", "/absolute/path.txt"),
        ("user", "project", "folder\\\\escape.txt"),
    ],
)
def test_object_key_rejects_path_traversal(owner, project, filename):
    with pytest.raises(ValueError):
        object_key(owner, project, filename)
