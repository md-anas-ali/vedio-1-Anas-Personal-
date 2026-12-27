"""Images -> code -> video, no AI. The code keeps the exact pixels.

pip install pillow   (ffmpeg needed)
python image2code.py frame1.png frame2.png   -> scene_code.py
python scene_code.py                         -> scene.mp4
"""
import base64, sys
from pathlib import Path

PLAYER = '''
import base64, subprocess, tempfile
from pathlib import Path

SECONDS, FADE, ZOOM, FPS = 3, 0.4, 0.06, 30   # edit these

tmp = Path(tempfile.mkdtemp())
args, graph, n = [], [], round(SECONDS * FPS)
for i, data in enumerate(IMAGES):
    path = tmp / f"{i}.img"
    path.write_bytes(base64.b64decode(data))
    args += ["-i", str(path)]
    graph.append(f"[{i}:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
                 f"zoompan=z='1+{ZOOM}*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:"
                 f"s=1080x1920:fps={FPS},format=yuv420p,setsar=1,settb=AVTB[v{i}]")
last = "v0"
for i in range(1, len(IMAGES)):
    graph.append(f"[{last}][v{i}]xfade=duration={FADE}:offset={i * (SECONDS - FADE)}[x{i}]")
    last = f"x{i}"
subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", ";".join(graph),
                "-map", f"[{last}]", "-c:v", "libx264", "-crf", "17", "scene.mp4"], check=True)
print("scene.mp4")
'''

if len(sys.argv) < 2:
    sys.exit(__doc__)
data = [base64.b64encode(Path(p).read_bytes()).decode() for p in sys.argv[1:]]
Path("scene_code.py").write_text(f"IMAGES = {data!r}\n{PLAYER}", encoding="utf-8")
print("scene_code.py")
