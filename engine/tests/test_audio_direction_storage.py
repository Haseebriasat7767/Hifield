from unittest.mock import patch

from app import audio_platform


def test_audio_direction_is_saved_to_supabase_artifact_store():
    jobs = [{"payload": {"plan_id": "plan-1", "shot": {"shot_id": "shot-1", "duration_seconds": 8}}}]
    direction = {"cues": [{"shot_id": "shot-1", "start_offset_seconds": 1.0}]}
    user = {"id": "user-1"}
    with patch.object(audio_platform, "_account_plan_jobs", return_value=jobs), \
         patch.object(audio_platform, "build_audio_direction", return_value=direction), \
         patch.object(audio_platform, "_supabase_platform_data_enabled", return_value=True), \
         patch.object(audio_platform, "_save_plan_record") as save:
        result = audio_platform.create_audio_direction("plan-1", user)
    save.assert_called_once()
    args = save.call_args.args
    assert args[:3] == ("user-1", "plan-1", "audio_direction")
    assert args[4]["cues"][0]["timeline_start_seconds"] == 1.0
    assert result["cues"][0]["timeline_start_seconds"] == 1.0


def test_audio_direction_is_read_from_supabase_artifact_store():
    saved = {"id": "record-1", "kind": "audio_direction", "cues": []}
    records = [{"id": "record-1", "payload": saved, "status": "saved"}]
    user = {"id": "user-1"}
    with patch.object(audio_platform, "_account_plan_jobs", return_value=[{"payload": {"plan_id": "plan-1"}}]), \
         patch.object(audio_platform, "_supabase_platform_data_enabled", return_value=True), \
         patch.object(audio_platform, "_list_plan_records", return_value=records) as listing:
        result = audio_platform.get_audio_direction("plan-1", user)
    listing.assert_called_once_with("user-1", "plan-1", "audio_direction")
    assert result["direction"] == saved
