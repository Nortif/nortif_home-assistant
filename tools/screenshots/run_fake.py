"""Serve the repository's fake Control (tests/fake_control.py) on 127.0.0.1:8765 for screenshots, with moving rotators.

Placeholder data only: station Home (N0CALL), Drive Tower, the fake token. Commands move the fake rotators at 4 deg/s.
POST /_sim {"pos": {"1": deg, "2": deg}, "target": {"1": deg|null}, "freeze": bool} sets them directly (no token).
Usage: python3 run_fake.py <folder of fake_control.py>
"""

import asyncio
import sys
from http import HTTPStatus

from aiohttp import web

sys.path.insert(0, sys.argv[1])

import fake_control as fc

SPEED = 4.0  # deg/s
STEP_S = 0.25
sim = {"pos": {1: 100.0, 2: 20.0}, "target": {1: None, 2: None}, "freeze": False}


def telemetry(_self=None):
    """Telemetry of both rotators from the simulation."""
    rotators = []
    for ch in (1, 2):
        pos, target = sim["pos"][ch], sim["target"][ch]
        state = "idle" if target is None else ("moving_cw" if target > pos else "moving_ccw")
        rotators.append({"ch": ch, "state": state, "position_deg": round(pos, 1), "target_deg": target})
    return {"v": 2, "rotators": rotators}


fc.FakeState.telemetry = telemetry
fake = fc.FakeControl()
PRESETS = {p["id"]: p for p in fc.config()["presets"]}


def apply(body):
    """Point the simulation at what a command asks."""
    name, args = body.get("name"), body.get("args") or {}
    if name == "rotate":
        for t in args.get("targets") or [args]:
            ch = int(t["ch"])
            sim["target"][ch] = float(t["deg"]) % 360 if ch == 1 else float(t["deg"])
    elif name == "goto_preset" and args.get("preset") in PRESETS:
        for t in PRESETS[args["preset"]]["targets"]:
            sim["target"][int(t["ch"])] = float(t["deg"])
    elif name == "stop":
        sim["target"] = {1: None, 2: None}


async def push():
    """Send the telemetry on every live stream; forget the streams that closed."""
    data = {"type": "state", "device_id": fc.DRIVE, "state": telemetry()}
    for resp in list(fake._live):
        try:
            await fake._write(resp, "state", data)
        except ConnectionError, RuntimeError:
            fake._live.discard(resp)


async def handle(request: web.Request) -> web.StreamResponse:
    """Answer as the fake does, and move the simulation on an accepted command."""
    body = None
    if request.method == "POST" and request.path.endswith("/commands"):
        body = await request.json()

        async def again():
            return body

        request.json = again  # the fake reads the body once more
    resp = await fake._handle(request)
    if body is not None and resp.status == HTTPStatus.ACCEPTED:
        apply(body)
        await push()
    return resp


async def set_sim(request: web.Request) -> web.Response:
    """Set positions and targets directly, and hold or release the motion."""
    data = await request.json()
    for ch, deg in (data.get("pos") or {}).items():
        sim["pos"][int(ch)] = float(deg)
    for ch, deg in (data.get("target") or {}).items():
        sim["target"][int(ch)] = None if deg is None else float(deg)
    sim["freeze"] = bool(data.get("freeze", sim["freeze"]))
    await push()
    return web.json_response(telemetry())


async def mover():
    """Turn the rotators towards their targets."""
    while True:
        await asyncio.sleep(STEP_S)
        if sim["freeze"]:
            continue
        changed = False
        for ch in (1, 2):
            target = sim["target"][ch]
            if target is None:
                continue
            step = SPEED * STEP_S
            if abs(target - sim["pos"][ch]) <= step:
                sim["pos"][ch], sim["target"][ch] = target, None
            else:
                sim["pos"][ch] += step if target > sim["pos"][ch] else -step
            changed = True
        if changed:
            await push()


async def main():
    """Listen on 127.0.0.1:8765 and run the simulation."""
    app = web.Application()
    app.router.add_post("/_sim", set_sim)
    app.router.add_route("*", "/{tail:.*}", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 8765).start()
    print("fake Control on http://127.0.0.1:8765", flush=True)
    await mover()


asyncio.run(main())
