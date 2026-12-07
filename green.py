# Turn the phone screen of a stock photo into a flat key green with nano-banana-pro on Cloudflare (about 0.15 USD
# a photo), keeping everything else as it is. The result goes to green/ and its entry in library.json gets "green".
# Usage: .venv/bin/python green.py ID [ID ...] [--dry]     (ID as in library.json, e.g. pixabay-2941142)
import base64, hashlib, io, json, os, re, sys, time, urllib.request
from PIL import Image

ROOT = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.environ.get("PHONE_SWAP_ENV", os.path.join(ROOT, ".env"))  # keys, never in git
DIR = os.path.dirname(os.path.abspath(__file__))
MODEL = "google/nano-banana-pro"
PRICE = 0.15

PROMPT = """Edit this photo. Replace ONLY what is shown on the phone's display with one flat, solid, pure chroma-key green (#00FF00), evenly lit, with no texture, no reflections, no glare, no icons, no text and no gradient. The green fills the whole display area right up to the edges of the display glass, following its exact shape and perspective, including rounded display corners. Fingers or thumbs that cover part of the display stay in front of the green, exactly as they are.

Everything else stays pixel for pixel as it is: the phone body, its frame, bezels, camera, buttons and home button, the hand, the fingers, the nails, the person, the background, the light, the colours, the framing and the crop. Do not move, resize or rotate the phone. Do not add anything.

AVOID: green on the phone body or bezel, green spill on the hand, a glowing screen, any picture or UI left on the display, changes to the hand or the background, a wider or tighter crop, text, watermark."""

def env():
    vals = {}
    for line in open(ENV_FILE):
        if re.match(r"^[A-Z_]+=", line):
            k, v = line.split("=", 1); vals[k] = v.strip()
    return vals

def uri(img):
    buf = io.BytesIO(); img.convert("RGB").save(buf, "JPEG", quality=95)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

def urls(o):
    if isinstance(o, str):
        if o.startswith("https://"): yield o
    elif isinstance(o, dict):
        for v in o.values(): yield from urls(v)
    elif isinstance(o, list):
        for v in o: yield from urls(v)

def aspect(w, h):
    r = w / h
    return min(["9:16", "2:3", "3:4", "4:5", "1:1"], key=lambda a: abs(eval(a.replace(":", "/")) - r))

ids = [a for a in sys.argv[1:] if not a.startswith("--")]
lib_file = f"{DIR}/library.json"
lib = json.load(open(lib_file))
items = {i["id"]: i for i in lib["items"]}
missing = [i for i in ids if i not in items]
if missing:
    sys.exit(f"not in library.json: {missing}")
print(f"{len(ids)} photos, estimate about {len(ids) * PRICE:.2f} USD")
if "--dry" in sys.argv:
    sys.exit()

e = env()
os.makedirs(f"{DIR}/green", exist_ok=True)
for id in ids:
    it = items[id]
    src = Image.open(f"{DIR}/{it['file']}")
    inp = {"prompt": PROMPT, "aspect_ratio": aspect(*src.size), "image_size": "2K", "output_format": "jpg", "image_input": [uri(src)]}
    req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{e['CLOUDFLARE_ACCOUNT_ID']}/ai/run",
                                 data=json.dumps({"model": MODEL, "input": inp}).encode(),
                                 headers={"authorization": f"Bearer {e['CLOUDFLARE_API_TOKEN']}", "content-type": "application/json"})
    t0 = time.time()
    try:
        body = json.load(urllib.request.urlopen(req, timeout=600))
    except urllib.error.HTTPError as err:
        print(id, f"FAILED HTTP {err.code}: {err.read().decode()[:300]}"); continue
    url = next(urls(body.get("result", body)), None)
    if body.get("success") is False or not url:
        print(id, f"FAILED: {json.dumps(body)[:300]}"); continue
    data = urllib.request.urlopen(url, timeout=300).read()
    # Back to the source size, so the green photo lines up with the original.
    out = Image.open(io.BytesIO(data)).convert("RGB").resize(src.size, Image.LANCZOS)
    file = f"green/{id}.jpg"
    out.save(f"{DIR}/{file}", quality=95)
    it["green"] = {"file": file, "provider": "cloudflare-workers-ai", "model": MODEL, "prompt_sha256": hashlib.sha256(PROMPT.encode()).hexdigest(),
                   "output_sha256": hashlib.sha256(data).hexdigest(), "seconds": round(time.time() - t0), "is_ai": True}
    json.dump(lib, open(lib_file, "w"), indent=2)
    print(id, file, it["green"]["seconds"], "s")
