import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import render


class RenderAudioInputTests(unittest.TestCase):
    def test_audio_inputs_are_enumerated_and_rendered(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            resolved = []

            def resolve(_url, _owner, _work, name):
                resolved.append(name)
                return root / (name + ".media")

            def run_ffmpeg(args, **_kwargs):
                Path(args[-1]).write_bytes(b"x" * 2048)
                return SimpleNamespace(returncode=0, stderr="")

            job_updates = []
            with patch.object(render, "JOBS_ROOT", root / "renders"), \
                 patch.object(render, "_read_job", return_value={"owner_id": "owner-1"}), \
                 patch.object(render, "_write_job", side_effect=job_updates.append), \
                 patch.object(render, "_resolve_source", side_effect=resolve), \
                 patch.object(render.shutil, "which", return_value="/usr/bin/ffmpeg"), \
                 patch.object(render.subprocess, "run", side_effect=run_ffmpeg) as ffmpeg:
                render._run_render(
                    "job-1",
                    {"clips": [
                        {"kind": "video", "track": "V1", "url": "/media/shot.mp4", "duration": 2},
                        {"kind": "voice", "track": "A1", "url": "/media/dialogue.mp3",
                         "duration": 2, "start": 0, "audio_role": "dialogue"},
                    ]},
                    "Test Film", 1280, 720, 24,
                )

            self.assertEqual(resolved, ["source-0", "audio-0"])
            self.assertEqual(job_updates[-1]["status"], "succeeded")
            args = ffmpeg.call_args.args[0]
            self.assertIn("[1:a]", args[args.index("-filter_complex") + 1])


if __name__ == "__main__":
    unittest.main()
