"""Optional local AI generators: speech (Kokoro), pictures (FLUX.1 schnell, SD 3.5), video (Wan 2.2), music (ACE-Step) and Lottie files.
They are off until set up in the tools Python (resolve-studio-mcp-setup doctor lists them). The licence of every model is in
assets.MODELS; a model whose licence forbids the use is never started. Each runs in its own process."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from . import mediacheck, mediatools
from .config import Config
from .errors import ResolveError, need

ENGINES: dict[str, dict[str, Any]] = {
    "kokoro": {"kind": "speech", "module": "kokoro", "ext": ".wav", "setup": "pip install kokoro soundfile (in the tools Python)"},
    "flux-schnell": {
        "kind": "image",
        "module": "diffusers",
        "ext": ".png",
        "setup": "pip install diffusers transformers accelerate sentencepiece torch (in the tools Python); about 24 GB of weights",
    },
    "sd-3.5": {
        "kind": "image",
        "module": "diffusers",
        "ext": ".png",
        "setup": "pip install diffusers transformers accelerate torch; accept the licence on Hugging Face",
    },
    "wan-2.2": {
        "kind": "video",
        "module": "diffusers",
        "ext": ".mp4",
        "setup": "pip install 'diffusers>=0.35' transformers accelerate ftfy imageio-ffmpeg torch; a GPU with 24 GB",
    },
    "ace-step": {
        "kind": "music",
        "module": "acestep",
        "ext": ".wav",
        "setup": "pip install git+https://github.com/ace-step/ACE-Step (read the licence of the weights first)",
    },
    "lottie": {"kind": "motion", "program": "puppeteer-lottie", "ext": ".mov", "setup": "npm install -g puppeteer-lottie-cli, and ffmpeg"},
}

# Python run in the tools Python. a = the arguments; it prints one JSON line.
CODE: dict[str, str] = {
    "kokoro": """
import json, sys
import numpy as np, soundfile as sf
import kokoro
a = json.loads(sys.argv[1])
pipe = kokoro.KPipeline(lang_code=a.get("lang") or "a")
parts = [audio for _, _, audio in pipe(a["prompt"], voice=a.get("voice") or "af_heart")]
sf.write(a["out"], np.concatenate(parts), 24000)
print(json.dumps({"file": a["out"], "version": getattr(kokoro, "__version__", "")}))
""",
    "flux-schnell": """
import json, sys, torch, diffusers
from diffusers import FluxPipeline
a = json.loads(sys.argv[1])
pipe = FluxPipeline.from_pretrained("black-forest-labs/FLUX.1-schnell", torch_dtype=torch.bfloat16)
pipe.enable_model_cpu_offload()
img = pipe(a["prompt"], guidance_scale=0.0, num_inference_steps=4, max_sequence_length=256, width=a["width"], height=a["height"],
           generator=torch.Generator("cpu").manual_seed(a["seed"])).images[0]
img.save(a["out"])
print(json.dumps({"file": a["out"], "version": diffusers.__version__}))
""",
    "sd-3.5": """
import json, sys, torch, diffusers
from diffusers import StableDiffusion3Pipeline
a = json.loads(sys.argv[1])
pipe = StableDiffusion3Pipeline.from_pretrained("stabilityai/stable-diffusion-3.5-medium", torch_dtype=torch.bfloat16)
pipe.enable_model_cpu_offload()
img = pipe(a["prompt"], num_inference_steps=40, guidance_scale=4.5, width=a["width"], height=a["height"], generator=torch.Generator("cpu").manual_seed(a["seed"])).images[0]
img.save(a["out"])
print(json.dumps({"file": a["out"], "version": diffusers.__version__}))
""",
    "wan-2.2": """
import json, sys, torch, diffusers
from diffusers import AutoencoderKLWan, WanPipeline
from diffusers.utils import export_to_video
a = json.loads(sys.argv[1])
m = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"
vae = AutoencoderKLWan.from_pretrained(m, subfolder="vae", torch_dtype=torch.float32)
pipe = WanPipeline.from_pretrained(m, vae=vae, torch_dtype=torch.bfloat16)
pipe.enable_model_cpu_offload()
n = int(a["seconds"] * 24) // 4 * 4 + 1
frames = pipe(prompt=a["prompt"], height=704, width=1280, num_frames=n, guidance_scale=5.0, num_inference_steps=50,
              generator=torch.Generator("cpu").manual_seed(a["seed"])).frames[0]
export_to_video(frames, a["out"], fps=24)
print(json.dumps({"file": a["out"], "version": diffusers.__version__, "fps": 24}))
""",
    "ace-step": """
import json, sys
from acestep.pipeline_ace_step import ACEStepPipeline
a = json.loads(sys.argv[1])
pipe = ACEStepPipeline()
pipe(audio_duration=a["seconds"], prompt=a["prompt"], lyrics=a.get("lyrics") or "[instrumental]", save_path=a["out"], manual_seeds=[a["seed"]])
print(json.dumps({"file": a["out"], "version": "ace-step"}))
""",
}


def available(config: Config, engine: str) -> bool:
    e = ENGINES[engine]
    if "program" in e:
        return bool(shutil.which(e["program"])) and bool(shutil.which("ffmpeg"))
    try:
        python = mediatools.tools_python(config)
    except ResolveError:
        return False
    res = subprocess.run([str(python), "-c", f"import importlib.util, sys; sys.exit(0 if importlib.util.find_spec({e['module']!r}) else 1)"],
                         capture_output=True, stdin=subprocess.DEVNULL, check=False, timeout=60)  # fmt: skip
    return res.returncode == 0


def run(config: Config, engine: str, args: dict[str, Any]) -> dict[str, Any]:
    """Run one engine. Lottie: frames with transparency from puppeteer-lottie, then ProRes 4444 with ffmpeg."""
    need(available(config, engine), "DEPENDENCY_MISSING", f"{engine} is not set up.", "Set it up: " + ENGINES[engine]["setup"] + ".")
    if engine == "lottie":
        frames = Path(args["out"]).with_suffix("")
        frames.mkdir(parents=True, exist_ok=True)
        res = subprocess.run([shutil.which("puppeteer-lottie") or "puppeteer-lottie", "-i", args["source"], "-o", str(frames / "frame-%05d.png")],
                             capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=1800)  # fmt: skip
        need(res.returncode == 0, "CALL_FAILED", f"puppeteer-lottie failed: {res.stderr[-300:]}", "Check the Lottie file.")
        fps = float(json.loads(Path(args["source"]).read_text(encoding="utf-8")).get("fr") or 30)
        res = subprocess.run([mediacheck.program("ffmpeg"), "-y", "-v", "error", "-framerate", str(fps), "-i", str(frames / "frame-%05d.png"), "-c:v", "prores_ks",
                              "-profile:v", "4444", "-pix_fmt", "yuva444p10le", args["out"]], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=1800)  # fmt: skip
        need(res.returncode == 0, "CALL_FAILED", f"ffmpeg failed: {res.stderr[-300:]}", "Check the frames.")
        return {"file": args["out"], "fps": fps, "alpha": True, "version": "puppeteer-lottie"}
    python = mediatools.tools_python(config)
    res = subprocess.run(
        [str(python), "-c", CODE[engine], json.dumps(args)], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False, timeout=3600
    )
    if res.returncode != 0:
        raise ResolveError(
            "CALL_FAILED", f"{engine} failed: {(res.stderr or res.stdout)[-400:]}", "Check the model setup with resolve-studio-mcp-setup doctor."
        )
    return mediatools.json_in(res.stdout)


def chunks(text: str, most: int = 350) -> list[str]:
    """Text in parts of at most `most` characters, cut at the end of sentences (then at commas, then at spaces)."""
    import re

    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?…])\s+", " ".join(text.split())):
        while len(sentence) > most:
            cut = max(sentence.rfind(", ", 0, most), sentence.rfind("; ", 0, most))
            cut = cut + 1 if cut > most // 3 else sentence.rfind(" ", 0, most)
            cut = cut if cut > 0 else most
            out.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        if out and len(out[-1]) + 1 + len(sentence) <= most:
            out[-1] = f"{out[-1]} {sentence}"
        elif sentence:
            out.append(sentence)
    return out


__all__ = ["CODE", "ENGINES", "available", "chunks", "run"]
