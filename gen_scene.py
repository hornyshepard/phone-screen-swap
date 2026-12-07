# Generate a scene with a phone whose screen is already key green, with nano-banana-pro on Cloudflare (about 0.15 USD).
# A real photo of a place can be given, so the person stands in a real place. The result goes to green/ and library.json.
# Usage: .venv/bin/python gen_scene.py ID "what happens" [--place PHOTO] [--aspect 9:16] [--dry]
import argparse, base64, hashlib, io, json, os, re, sys, time, urllib.request
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.environ.get("PHONE_SWAP_ENV", os.path.join(ROOT, ".env"))  # keys, never in git
DIR = os.path.dirname(os.path.abspath(__file__))
MODEL = "google/nano-banana-pro"

RULES = """The phone's display is one flat, solid, pure chroma-key green (#00FF00), evenly lit, filling the whole display glass right to its edges, with no reflections, no glare, no icons, no text. The display faces the camera, fully inside the frame, upright (portrait), never cut by the edge of the picture. A real, ordinary photo taken with a phone camera: natural light, natural skin, slight softness, no studio look. No text, captions, logos or watermark anywhere."""

ap = argparse.ArgumentParser()
ap.add_argument("id"); ap.add_argument("scene")
ap.add_argument("--place"); ap.add_argument("--aspect", default="9:16"); ap.add_argument("--dry", action="store_true")
a = ap.parse_args()

def uri(img):
    buf = io.BytesIO(); img.convert("RGB").save(buf, "JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

prompt = a.scene.strip() + "\n\n" + RULES
images = []
if a.place:
    prompt = "Use the photo as the real place: keep its street, buildings, light and colours as they are.\n\n" + prompt
    images = [uri(Image.open(a.place))]
print("estimate about 0.15 USD")
if a.dry:
    sys.exit()

vals = {l.split("=", 1)[0]: l.split("=", 1)[1].strip() for l in open(ENV_FILE) if re.match(r"^[A-Z_]+=", l)}
inp = {"prompt": prompt, "aspect_ratio": a.aspect, "image_size": "2K", "output_format": "jpg"}
if images:
    inp["image_input"] = images
req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{vals['CLOUDFLARE_ACCOUNT_ID']}/ai/run",
                             data=json.dumps({"model": MODEL, "input": inp}).encode(),
                             headers={"authorization": f"Bearer {vals['CLOUDFLARE_API_TOKEN']}", "content-type": "application/json"})
t0 = time.time()
body = json.load(urllib.request.urlopen(req, timeout=600))
def urls(o):
    if isinstance(o, str) and o.startswith("https://"): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from urls(v)
    elif isinstance(o, list):
        for v in o: yield from urls(v)
url = next(urls(body.get("result", body)), None)
if not url:
    sys.exit(f"FAILED: {json.dumps(body)[:400]}")
data = urllib.request.urlopen(url, timeout=300).read()
os.makedirs(f"{DIR}/green", exist_ok=True)
file = f"green/{a.id}.jpg"
open(f"{DIR}/{file}", "wb").write(data)
lib = json.load(open(f"{DIR}/library.json"))
lib["items"] = [i for i in lib["items"] if i["id"] != a.id] + [{
    "id": a.id, "file": file, "description": a.scene.strip().split("\n")[0][:200], "source": "generated", "place": a.place,
    "license": "AI-generated", "green": {"file": file, "provider": "cloudflare-workers-ai", "model": MODEL,
    "prompt": prompt, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(), "output_sha256": hashlib.sha256(data).hexdigest(),
    "seconds": round(time.time() - t0), "is_ai": True}}]
json.dump(lib, open(f"{DIR}/library.json", "w"), indent=2)
print(file, round(time.time() - t0), "s")
