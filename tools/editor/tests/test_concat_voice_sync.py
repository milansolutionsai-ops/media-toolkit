"""The voice must stay on the picture through every cut. Each piece's AAC track is a little longer than its picture
(encoder priming + padding), and joining the pieces used to play those slivers one after another: ~18 ms per cut,
half a second late after 30 cuts (found 2026-12-28)."""
import array
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("video_use_render", Path(__file__).parents[1] / "helpers" / "render.py")
render = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(render)
CUTS, RATE = 24, 48000


def ff(*args):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True, capture_output=True).stdout


class ConcatVoiceSync(unittest.TestCase):
    def test_every_piece_keeps_its_sound_on_its_first_frames(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            # a click 0.2 s into every second of the source
            ff("-f", "lavfi", "-i", "testsrc2=s=128x72:r=30", "-f", "lavfi", "-i",
               "aevalsrc='0.8*sin(2*PI*1000*t)*between(mod(t,1),0.2,0.23)':s=48000", "-t", CUTS + 1,
               "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", d / "src.mov")
            pieces = []
            for i in range(CUTS):
                p = d / f"seg_{i:02d}.mp4"
                render.extract_segment(d / "src.mov", i, 0.71, "", p, draft=True, rate="30/1")
                pieces.append(p)
            render.concat_segments(pieces, d / "base.mp4", d)
            pcm = array.array("h", ff("-i", d / "base.mp4", "-vn", "-ac", "1", "-ar", RATE, "-f", "s16le", "-"))
            frames = [render.segment_seconds(p) for p in pieces]
            t, late = 0.0, []
            for n in frames:
                a, b = int((t + 0.05) * RATE), int((t + 0.65) * RATE)
                hit = next((k for k in range(a, min(b, len(pcm))) if abs(pcm[k]) > 6000), None)
                self.assertIsNotNone(hit, f"no click in the piece at {t:.2f}s")
                late.append(hit / RATE - t - 0.2)
                t += n
            self.assertLess(max(map(abs, late)), 0.02, f"voice drifts: {[round(x * 1000) for x in late]} ms")
            self.assertAlmostEqual(len(pcm) / RATE, sum(frames), delta=0.05)


if __name__ == "__main__":
    unittest.main()
