# Wave 1 summary

## Build

- Done and merged, not pushed: typed commands on a plain page (notes, time, date), skill loader, matcher, confirmations,
  personalities, HTTP and WebSocket, auth stub limited to this machine, and the wave 0 build findings.
  Details in [build-orchestrator.md](build-orchestrator.md).
- Checked on merged `main`: 597 pytest and 61 web tests, 0 failed; lint, types, web build; Docker image built and healthy;
  secrets check passed on all history; notes typed and read back in a browser against the container.
- Face models are now YuNet and SFace (D-051); contract and dependencies are ready, no face code yet.
- Open: BS-07 wording against R-108, and R-193 and R-206 still naming InsightFace.
- Not tested: iPhone, ProBook, native Linux Docker, voice and face models, README on a clean machine.

## Quality
