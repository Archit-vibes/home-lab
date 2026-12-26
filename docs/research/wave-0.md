# Wave 0 research

All pages checked on 2026-12-26. Desk research only: nothing was installed, no model was loaded, no account was used.
"Not confirmed" means official sources did not settle it. "Inference" means it is our reasoning, not a quoted source.

## 1. Gmail metadata scope (R-204, D-020): yes, it can list unread inbox mail

Sources:
- List: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list
- Get: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/get
- Format: https://developers.google.com/workspace/gmail/api/reference/rest/v1/Format
- Label count: https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.labels/get and .../users.labels
- Scopes: https://developers.google.com/workspace/gmail/api/auth/scopes

`messages.list` accepts `gmail.metadata`. Of `q`: "Parameter cannot be used when accessing the api using the gmail.metadata scope."
`labelIds[]` carries no such limit: "Only return messages with labels that match all of the specified label IDs."
`INBOX` and `UNREAD` are system label names. `format=full` and `format=raw` are refused under this scope.

Requests (base `https://gmail.googleapis.com`):

| Need | Method and path | Params | Read from the reply |
| --- | --- | --- | --- |
| Total unread in inbox | `GET /gmail/v1/users/me/labels/INBOX` | none | `messagesUnread` ("The number of unread messages with the label.") |
| Newest 5 unread | `GET /gmail/v1/users/me/messages` | `labelIds=INBOX&labelIds=UNREAD&maxResults=5` (repeat the key) | `messages[].id` |
| Sender and subject | `GET /gmail/v1/users/me/messages/{id}` | `format=metadata&metadataHeaders=From&metadataHeaders=Subject` | `payload.headers[]` (`name`, `value`) |

- Do not use `resultSizeEstimate` for the total: it is only an "Estimated total number of results."
- Newest-first ordering of `messages.list` is not confirmed (the page does not state it). Sort the 5 results by `internalDate`.
- Not run against real Gmail. A mock should reject `q` and `format=full`.

Scope strings:
- `https://www.googleapis.com/auth/gmail.metadata`: listed under **Restricted** scopes.
- `https://www.googleapis.com/auth/calendar.events`: "View and edit events on all your calendars." (https://developers.google.com/workspace/calendar/api/auth). Its sensitive/restricted class is not shown there: not confirmed.

Effect of "restricted" on a personal unverified app: verification is required for a public app, and storing or sending restricted data on a
server brings a security assessment. Personal-use apps are excepted (section 2). External apps that are unverified show a warning screen and
have a 100 new-user cap; Personal mode has neither.

## 2. Google sign-in lifetime and flow (G-25)

Sources:
- Audience, user types, publishing status: https://support.google.com/cloud/answer/15549945
- Personal mode setup: https://support.google.com/cloud/answer/15544987#personal-mode-onboarding
- When verification is not needed: https://support.google.com/cloud/answer/13464323
- Token expiry: https://developers.google.com/identity/protocols/oauth2
- Desktop flow: https://developers.google.com/identity/protocols/oauth2/native-app
- Web flow: https://developers.google.com/identity/protocols/oauth2/web-server
- Device flow: https://developers.google.com/identity/protocols/oauth2/limited-input-device

**New since the design was written: "Personal mode".** "Personal mode apps do not require OAuth app verification, are not subject to the OAuth
user cap or 7-day test user token expiration, and do not display the unverified app screen." It is limited to "the single Google Account that
created the application". It is chosen when the project is made and "cannot be changed"; an existing project cannot be switched to it.
It offers Desktop and Web clients. No page says restricted scopes are excluded; not tried with a real account.

| Project setting | Refresh token | Screen and cap |
| --- | --- | --- |
| Personal mode | No 7-day expiry | No warning, one account only |
| External, Testing | "Authorizations by a test user will expire seven days from the time of consent." | Warning; up to 100 listed test users |
| External, In production, unverified | The 7-day rule is stated for Testing only; no other fixed lifetime is stated | Warning screen; 100 new users over the project's life |

- A token can still stop working in any mode: revoked by the user, unused for six months, or "The user changed passwords and the refresh token
  contains Gmail scopes." The app must handle `invalid_grant` by asking for a new sign-in.
- Publishing means pressing "Publish app" on the Audience page. Google says production apps "should complete the verification process" if they
  meet its criteria, but apps for personal use (fewer than 100 users) may continue unverified by clicking through the warning.
  Whether Publish demands a home page or privacy policy for an unverified app: not confirmed (both are required for verification).

Flow for a headless server on a private network:
- **Device flow: not possible.** It is "supported only for" OpenID/sign-in, two Drive and two YouTube scopes; no Gmail or Calendar.
- **Recommended: Desktop app client, loopback redirect `http://127.0.0.1:<port>`, PKCE.** The copy-and-paste (OOB) method "is no longer
  supported". Inference: the browser runs on the laptop and the listener on the server, so forward the port first
  (`ssh -L <port>:127.0.0.1:<port>`), and publish the container port on 127.0.0.1 with the listener bound inside the container. Not tested.
- Alternative: Web client with an HTTPS redirect on the Tailscale name. Rules: HTTPS except localhost, no raw IPs, domain on the public
  suffix list (`ts.net` is on it). Acceptance of a `ts.net` redirect is not confirmed.

## 3. InsightFace licence (D-035, R-206): personal use is NOT clearly allowed

Sources: https://github.com/deepinsight/insightface (License), its `python-package/README.md` and `python-package/docs/model_zoo.md`,
https://github.com/deepinsight/insightface/releases

- Code: "released under the MIT License ... both academic and commercial usage."
- Models: "The pretrained models provided with this library are for non-commercial research only, whether downloaded automatically or manually."
- A home unlock is non-commercial but is not research. No official sentence allows personal use. The repo asks for contact
  by email for buffalo_l licensing. Under D-035 this goes back up.

| Pack | Download (zip) | Size in model zoo | Licence |
| --- | --- | --- | --- |
| buffalo_l (default) | 275 MB | 326 MB | non-commercial research only |
| buffalo_s | 122 MB | 159 MB | non-commercial research only |

RAM use of either pack: not confirmed (no official figure).

Openly licensed alternative, OpenCV Zoo (https://github.com/opencv/opencv_zoo, run with OpenCV's `FaceDetectorYN` and `FaceRecognizerSF`):
- YuNet `face_detection_yunet_2023mar.onnx`, 232,589 bytes, MIT ("All files in this directory are licensed under MIT License.").
- SFace `face_recognition_sface_2021dec.onnx`, 38,696,353 bytes, Apache-2.0. Reported accuracy 0.9940 (the README's own evaluation).
- What data SFace was trained on is not stated on the model page. A newer YuNet file (2026may) also exists.

Other notes: insightface 2.2 depends on `opencv-python` (not headless), which on a slim Debian image is likely to need system GL libraries
(inference). It sets `ORT_DISABLE_TELEMETRY=1` itself; set that variable in our image whatever model is used.

## 4. WiZ and Home Assistant on a bridge network (D-033, R-205)

Sources: https://www.home-assistant.io/integrations/wiz/ (says nothing about ports or Docker), HA source at tag 2026.12.3
(https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/wiz), pywizlight 0.6.7 (the version HA pins,
https://github.com/sbidy/pywizlight), https://www.home-assistant.io/installation/linux

Ports:

| Traffic | Direction | UDP port |
| --- | --- | --- |
| getSystemConfig, getPilot, setPilot, registration | HA to device; reply to HA's sending port | device 38899 |
| Push `syncPilot`, `firstBeat` | device to HA | HA 38900 |
| Discovery broadcast | HA to broadcast address | 38899 |

- **Manual IP setup works:** the config flow's user step takes `host`, which must be an IP address. Unique ID is the MAC.
- HA's official compose example uses `network_mode: host`. A bridge network is not the documented setup.
- Discovery broadcasts and DHCP discovery will not reach the home LAN from a bridge (inference).
- Push: HA sends `registration` every 20 s with `phoneIp` = the address it uses to reach the device, then listens on 38900. On a bridge that is
  the container's own IP. A simulator on the same Docker network can reach it, so push works there. A real device on the LAN cannot (inference;
  where the firmware sends the push is not officially documented). **A passing simulator trial with push does not prove the real device works
  with push, so test with push switched off too.** Do not publish 38900 (it would need a non-127.0.0.1 address and `phoneIp` would still be wrong).
- Without push HA polls every **15 s** (`update_interval=timedelta(seconds=15)`), and refreshes about 0.35 s after its own commands.
  After a push, polling is skipped for 33 s, so a simulator that pushes must push on every change.
- **Real-device risk (R-125):** pywizlight says "Newer firmware rejects unsigned setPilot requests" without a per-home key from the WiZ app.
  HA 2026.12.3 does not pass a key. Its issue tracker reports affected firmware 1.34.1 and 1.39.x. Whether Archit's future device is affected:
  unknown until bought.

What the simulator must answer. Each reply must echo `method`, or it is ignored. Unsigned, no `env` field.

| Request | Reply |
| --- | --- |
| `getSystemConfig` | `result`: `mac` (12 hex), `moduleName`, `fwVersion`. The second `_` part of `moduleName` picks the type: light `ESP01_SHTW1C_31` (`TW` = tunable white), plug `ESP25_SOCKET_01` |
| `getModelConfig` | `result` with `cctRange: [2200,2700,6500,6500]` (optional `minDimLevel`), or `error: {"code": -32601}` to make it fall back |
| `getUserConfig` | `result` with `extRange: [2200,6500]` (needed for a tunable-white light if `getModelConfig` is refused) |
| `getPilot` | light: `mac`, `rssi`, `state`, `sceneId: 0`, `temp`, `dimming`; plug: `mac`, `rssi`, `state` |
| `setPilot` (`state`, `dimming`, `temp`, colour optional) | `result: {"success": true}` |
| `getPower` (plug) | `error: {"code": -32601}` for no power sensor, or `result: {"power": <mW>}` |
| `registration` | `result: {"mac": ..., "success": true}` |
| push (optional) | send `{"method":"syncPilot","params":{mac,state,...}}` to `phoneIp:38900` |

The plug appears as a `switch` entity, the light as a `light` entity.

Non-interactive setup in a test container (endpoints read from source; only the auth API is documented at
https://contributors.home-assistant.io/core/internals/auth-api/):
1. `POST /api/onboarding/users` with `name`, `username`, `password`, `client_id` (a URL), `language` gives `auth_code`.
2. `POST /auth/token` (form: `grant_type=authorization_code`, `code`, `client_id`) gives an access token.
3. WebSocket `/api/websocket`: authenticate, then `{"id":1,"type":"auth/long_lived_access_token","client_name":"jarvis","lifespan":365}`.
4. Finish onboarding: `/api/onboarding/core_config`, `/analytics`, `/integration`.
5. Add each device: `POST /api/config/config_entries/flow` `{"handler":"wiz"}`, then `POST .../flow/{flow_id}` `{"host":"<ip>"}`.

Image: `ghcr.io/home-assistant/home-assistant:2026.12.3` (latest release, 2026-12-19). The tag was seen on Docker Hub, not checked on ghcr.
The image is large (one Docker Hub manifest size reported about 692 MB compressed).

## 5. Python and package versions

Source for each: `https://pypi.org/project/<name>/` (JSON API). Metadata allows **3.11 to 3.14**; recommend **3.13**
(`python:3.13-slim-trixie`, Debian 13's own version, tag exists). Fallback 3.12. No install was run, so the set is not tested together.

| Package | Latest (Requires-Python) | Pin | Linux x86_64 |
| --- | --- | --- | --- |
| fastapi | 0.168.5 (>=3.11), released 2026-12-25 | 0.168.5 | pure |
| uvicorn | 0.58.0 (>=3.11) | 0.58.0 | pure; plain install has no WebSocket library, add `websockets` 17.4 (>=3.11) |
| rapidfuzz | 4.0.1 (>=3.11) | 4.0.1 | wheel |
| APScheduler | 3.11.4 (>=3.8) | 3.11.4 | pure |
| faster-whisper | 1.2.1 (>=3.9) | 1.2.1 | pure |
| ctranslate2 | 4.9.5 (>=3.9) | 4.9.5 | wheel |
| onnxruntime | 1.32.0 (>=3.11) | 1.32.0 | wheel |
| piper-tts | 1.9.2 (>=3.9) | 1.9.2 | abi3 wheel (classifiers list up to 3.13) |
| kokoro-onnx | 0.7.0 (>=3.10,<3.15), released 2026-12-26 | 0.6.1 (>=3.10,<3.14) | pure |
| resemblyzer | 0.1.4 (>=3.5), 2023 | 0.1.4 | pure |
| torch | 2.16.0 (>=3.11) | 2.16.0+cpu | `+cpu` wheels for 3.11-3.15 |
| webrtcvad | 2.0.10 (not stated), 2017 | do not use | **source only, needs a C compiler** |
| webrtcvad-wheels | 2.0.14.post1 (>=3.10) | 2.0.14.post1 | wheel up to 3.14 |
| insightface | 2.2 (>=3.10) | only if D-035 keeps it | pure wheel, no build needed |

- `webrtcvad` also does `import pkg_resources`, which setuptools 82 removed (https://setuptools.pypa.io/en/latest/history.html), so it would
  fail at import even if built. `webrtcvad-wheels` provides the same `webrtcvad` module without it. Resemblyzer's metadata names `webrtcvad`,
  so install resemblyzer with `--no-deps` and list its dependencies ourselves (or use a resolver override).
- Old-code risks, not tested: Resemblyzer calls `torch.load` without `weights_only` (the default changed in torch 2.6) and imports the
  deprecated `scipy.ndimage.morphology`. It also lists the obsolete `typing` package.
- librosa 1.1.0 needs Python >=3.13; on 3.12 an older librosa is chosen. numpy 2.5 and scipy 1.18 need >=3.12. Lock all transitive packages.

CPU-only torch (the default PyPI wheel on Linux pulls NVIDIA CUDA packages). Install before anything that depends on it:
`pip install torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu` (https://pytorch.org/get-started/locally/).

Web, latest on npm (https://registry.npmjs.org/<name>/latest): react 19.3.1, vite 8.4.6, typescript 7.1.2, vitest 5.1.2.
Vite needs Node `^20.19 || >=22.12`; vitest needs `^22.12 || ^24 || >=26`, so use Node 22.12+ or 24. TypeScript 7 is a recent major; whether our
lint tooling supports it is not confirmed.

## 6. Model and speech package licences

| Item | Licence | Licence source | Downloaded from |
| --- | --- | --- | --- |
| Whisper base (OpenAI) | MIT, "code and model weights" | https://github.com/openai/whisper | not used directly |
| Systran/faster-whisper-base (CTranslate2, float16) | MIT on the model card | https://huggingface.co/Systran/faster-whisper-base | same page; `model.bin` 145,217,532 bytes |
| Resemblyzer code | Apache-2.0 | https://github.com/resemble-ai/Resemblyzer | PyPI |
| Resemblyzer `pretrained.pt` | No separate statement; ships in the Apache-2.0 repo and wheel. Training data terms: not confirmed | same | inside the PyPI wheel, 17,090,379 bytes |
| piper-tts package (OHF-Voice/piper1-gpl) | **GPL-3.0-or-later**, embeds espeak-ng | https://github.com/OHF-Voice/piper1-gpl, `docs/LICENSING.md` | PyPI |
| Piper `en_US-amy-medium` voice | **Not confirmed.** Card: dataset "mimic3-voices", "License: See URL"; fine-tuned from hifi_tts_92 (Hi-Fi TTS, CC BY 4.0) | https://huggingface.co/rhasspy/piper-voices (repo tagged MIT), its `en/en_US/amy/medium/MODEL_CARD`, https://www.openslr.org/109/ | that Hugging Face folder; `.onnx` 63,221,984 bytes plus `.onnx.json` |
| Kokoro-82M weights and voices | Apache-2.0 | https://huggingface.co/hexgrad/Kokoro-82M | converted files below |
| kokoro-onnx package | MIT | https://github.com/thewh1teagle/kokoro-onnx | PyPI |
| Kokoro ONNX model files | Apache-2.0 (per kokoro-onnx README) | same | releases tag `model-files-v1.1`: `kokoro-v1.0.onnx` 325,505,369 bytes, `voices-v1.0.bin` 28,214,398 bytes |
| espeak-ng, phonemizer | GPL-3.0 | https://github.com/espeak-ng/espeak-ng, https://pypi.org/project/phonemizer/ | PyPI (`espeakng-loader`, whose own repo is MIT and bundles espeak-ng) |

- Amy: the mimic3-voices repo is CC BY-SA 4.0 (https://github.com/MycroftAI/mimic3-voices), but its `voices/en_US` folder lists no "amy" voice,
  so the licence of Amy's own recordings is not established. Piper's licensing page: a card's licence line covers "that voice's own dataset only",
  and the project "makes no license grant of its own over voice models". Personal local use without redistribution is low risk (inference).
- GPL parts (piper-tts, espeak-ng, phonemizer) are fine to run. Publishing a built image would bring GPL duties (inference, not legal advice).
  Do not publish images or commit model files.

## Effect on contracts and decisions

1. D-020 stands: `gmail.metadata` works. Mail contract: total from `labels/INBOX.messagesUnread`, list by `labelIds`, never `q`.
2. G-25: use a new Google Cloud project in **Personal mode** with a Desktop client; no 7-day expiry. Needs Archit's own personal account. The app
   still needs a "sign in again" path. Guide (R-116) should say the project cannot be converted later.
3. D-035 must go back up (Archit): InsightFace models are "non-commercial research only". Recommend YuNet + SFace (OpenCV, headless package);
   it also removes insightface and its GL dependency. The face module's contract should not depend on the embedding size or one library
   (SFace and buffalo embeddings differ; switching means enrolling again).
4. D-033 stands for the simulator. Add: the trial also runs with push off; state changes may take up to 15 s. R-125 may fail on new WiZ
   firmware (signed requests): tell Archit before buying.
5. Docker image: Python 3.13; torch from the CPU index; `webrtcvad-wheels` with resemblyzer `--no-deps`; `websockets` added;
   `ORT_DISABLE_TELEMETRY=1`. Simulator tests use pywizlight 0.6.7 to match HA.

Proposed rows for "Model licences" (columns: Model | Licence | Source | Checked on):

| Model | Licence | Source | Checked on |
| --- | --- | --- | --- |
| faster-whisper `base` (Systran conversion of OpenAI Whisper base) | MIT | https://huggingface.co/Systran/faster-whisper-base | 2026-12-26 |
| Resemblyzer `pretrained.pt` | Apache-2.0 (repo); no separate weights statement | https://github.com/resemble-ai/Resemblyzer | 2026-12-26 |
| Piper `en_US-amy-medium` | Not confirmed (card: "See URL"; base voice data CC BY 4.0). Personal use, not redistributed | https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/amy/medium | 2026-12-26 |
| Kokoro-82M v1.0 ONNX and voices | Apache-2.0 | https://huggingface.co/hexgrad/Kokoro-82M ; https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1 | 2026-12-26 |
| Face, proposed: YuNet 2023mar | MIT | https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet | 2026-12-26 |
| Face, proposed: SFace 2021dec | Apache-2.0 | https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface | 2026-12-26 |
| InsightFace buffalo_l / buffalo_s (only if approved) | Non-commercial research only | https://github.com/deepinsight/insightface | 2026-12-26 |
