# Kling V3 Omni on Replicate, two uses for the library (standard 720p, at most about 0.168 USD a second):
#   animate   a green still becomes a clip:          kling.py animate GREEN_PHOTO OUT.mp4 "what moves" [--seconds 5]
#   green     the screen of a stock video goes green: kling.py green STOCK_VIDEO OUT.mp4   (3-10 s, edited in place)
#   polish    the last pass (Floris): a finished composite re-filmed as one real shot, 1080p: kling.py polish CLIP.mp4 OUT.mp4
# Add --dry to see the estimate only.
import base64, json, os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.environ.get("PHONE_SWAP_ENV", os.path.join(ROOT, ".env"))  # keys, never in git
RATE = 0.168
UA = "vetto-phone-library/1.0"  # Cloudflare in front of Replicate refuses the default Python agent (error 1010)
KEEP_GREEN = ("The phone's display stays one flat, solid, pure chroma-key green (#00FF00) in every frame: nothing appears on it, "
              "no reflections, no glare. The phone never turns or flips and stays upright, facing the camera, fully inside the frame.")
POLISH = ("Keep <<<video_1>>> exactly as it is: the same person, the same hands and fingers, the same phone, the same movement, "
          "the same framing and camera, and exactly the same picture on the phone screen (the pink web shop with the yellow and pink "
          "products and its text), which must not be redrawn, replaced or changed. Make it look like one real, continuous video filmed "
          "with a phone camera: the screen is a real lit phone display seen through a camera, with its natural glow, faint reflections "
          "on the glass and slight camera softness; the fingertips really touch the glass; one consistent warm room light and grain.")
GREEN_EDIT = ("Edit <<<video_1>>>: replace only what is shown on the phone's display with one flat, solid, pure chroma-key green (#00FF00) "
              "in every frame, following the display's exact shape as it moves. Fingers over the display stay in front of the green. "
              "Everything else stays exactly as in the video: the person, the hands, the movement, the camera, the place, the light.")

def key():
    for l in open(ENV_FILE):
        if l.startswith("REPLICATE_API_KEY="):
            return l.split("=", 1)[1].strip()

def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(open(path, "rb").read()).decode()

def run(inp):
    req = urllib.request.Request("https://api.replicate.com/v1/models/kwaivgi/kling-v3-omni-video/predictions",
                                 data=json.dumps({"input": inp}).encode(),
                                 headers={"Authorization": f"Bearer {key()}", "Content-Type": "application/json", "User-Agent": UA})
    # With little credit Replicate takes one new prediction at a time: wait and retry on 429 (nothing is billed).
    for attempt in range(12):
        try:
            p = json.load(urllib.request.urlopen(req, timeout=300)); break
        except urllib.error.HTTPError as err:
            if err.code != 429 or attempt == 11:
                sys.exit(f"FAILED HTTP {err.code}: {err.read().decode()[:300]}")
            time.sleep(15)
    while p["status"] not in ("succeeded", "failed", "canceled"):
        time.sleep(8)
        p = json.load(urllib.request.urlopen(urllib.request.Request(p["urls"]["get"], headers={"Authorization": f"Bearer {key()}", "User-Agent": UA}), timeout=60))
    if p["status"] != "succeeded":
        sys.exit(f"FAILED: {p.get('error')}")
    out = p["output"]
    return (out[0] if isinstance(out, list) else out), p.get("metrics", {})

args = [a for a in sys.argv[1:] if not a.startswith("--")]
seconds = int(sys.argv[sys.argv.index("--seconds") + 1]) if "--seconds" in sys.argv else 5
if "--seconds" in sys.argv:
    args.remove(str(seconds))
mode, src, out = args[0], args[1], args[2]
if mode == "animate":
    inp = {"mode": "standard", "prompt": f"{args[3]} {KEEP_GREEN}", "start_image": data_uri(src, "image/jpeg"), "duration": seconds, "generate_audio": False}
elif mode == "green":
    import subprocess
    seconds = round(float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src])))
    inp = {"mode": "standard", "prompt": GREEN_EDIT, "reference_video": data_uri(src, "video/mp4"), "video_reference_type": "base", "keep_original_sound": False}
elif mode == "polish":
    import subprocess
    seconds = round(float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src])))
    inp = {"mode": "pro", "prompt": POLISH, "reference_video": data_uri(src, "video/mp4"), "video_reference_type": "base", "keep_original_sound": False}
else:
    sys.exit("mode is animate, green or polish")
print(f"{mode}: {seconds} s, estimate at most {seconds * RATE:.2f} USD")
if "--dry" in sys.argv:
    sys.exit()
t0 = time.time()
url, metrics = run(inp)
open(out, "wb").write(urllib.request.urlopen(url, timeout=300).read())
print(out, round(time.time() - t0), "s", metrics)
