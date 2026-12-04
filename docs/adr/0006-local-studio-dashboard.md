# ADR 0006 — Local Studio Dashboard and API origin

**Status** Approved on 2026-12-04

The dashboard is a separate React and TypeScript frontend. The existing local FastAPI adapter remains the application boundary. Development uses a loopback Vite server that proxies API requests. The local build is served by the existing loopback launcher from an explicitly configured static distribution directory. Both setups allow the browser to address the API through the same origin.

The API exposes scoped project and inventory summaries. It uses the existing creative, registry and asset readers as the authority for returned records. The browser retains the current job ID for navigation and reload. The server retains progress and recovery evidence.

The design adds one frontend lockfile and no backend runtime dependency beyond the approved API extra.
