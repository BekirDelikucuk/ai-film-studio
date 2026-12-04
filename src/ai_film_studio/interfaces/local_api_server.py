"""Start the optional API on IPv4 loopback."""

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--dashboard-dir", type=Path)
    parser.add_argument("--timeline-image-profile")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    try:
        import uvicorn

        from ai_film_studio.interfaces.local_api import create_app
    except ModuleNotFoundError as error:
        if error.name in {"fastapi", "uvicorn"}:
            parser.error("Install the approved optional 'api' extra before serving.")
        raise
    uvicorn.run(
        create_app(
            args.project_root,
            dashboard_dir=args.dashboard_dir,
            timeline_image_profile=args.timeline_image_profile,
        ),
        host="127.0.0.1",
        port=args.port,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
