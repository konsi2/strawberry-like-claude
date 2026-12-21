"""Optional local Blender backend for the Fruit Studio website.

Run:
    pip install -r server/requirements.txt
    uvicorn server.main:app --host 127.0.0.1 --port 8787

The static WebGL site detects this service on http://127.0.0.1:8787 and
enables the "Cycles render" button. It is never required for the website.
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDER_SCRIPT = os.path.join(ROOT, 'server', 'render_blender.py')

app = FastAPI(title='Fruit Studio Local Blender Backend', version='1.0.0')
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=False,
    allow_methods=['*'],
    allow_headers=['*'],
)


class RenderRequest(BaseModel):
    params: dict
    quality: str = 'preview'


@app.get('/health')
def health():
    return {'ok': True, 'service': 'fruit-studio-blender', 'blender': _blender_version()}


@app.post('/render')
def render(req: RenderRequest):
    if not _has_blender():
        raise HTTPException(status_code=503, detail='Blender executable not found in PATH')
    job = uuid.uuid4().hex
    work = tempfile.mkdtemp(prefix='fruit-studio-')
    params_path = os.path.join(work, 'params.json')
    out_path = os.path.join(work, 'render.png')
    with open(params_path, 'w', encoding='utf-8') as f:
        json.dump({'params': req.params, 'quality': req.quality}, f, ensure_ascii=False)
    try:
        proc = subprocess.run(
            ['blender', '-b', '--factory-startup', '-P', RENDER_SCRIPT, '--', params_path, out_path],
            capture_output=True,
            text=True,
            timeout=300,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail='Blender render timed out')
    if proc.returncode != 0 or not os.path.exists(out_path):
        raise HTTPException(status_code=500, detail=(proc.stderr or proc.stdout)[-2000:])
    with open(out_path, 'rb') as f:
        b64 = base64.b64encode(f.read()).decode('ascii')
    return {'ok': True, 'job': job, 'image_base64': b64, 'filename': f'fruit-{job}.png'}


def _has_blender() -> bool:
    import shutil

    return shutil.which('blender') is not None


def _blender_version() -> str | None:
    import shutil

    if not shutil.which('blender'):
        return None
    try:
        out = subprocess.run(['blender', '--version'], capture_output=True, text=True, timeout=10)
        return (out.stdout or '').splitlines()[0]
    except Exception:
        return None


if __name__ == '__main__':
    import uvicorn

    uvicorn.run(app, host='127.0.0.1', port=8787)
