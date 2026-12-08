import argparse
import uvicorn


def main():
    """
        Run the REDCap DET webhook using Uvicorn.     
    """
    parser = argparse.ArgumentParser(
        description="Run REDCap DET webhook"
    )
    parser.add_argument(
        "--host", 
        default="127.0.0.1",
        help="Bind host (default: 127.0.0.1; the HTTPS proxy connects locally)" 
    )
    parser.add_argument(
        "--port",
        default=8000,
        type=int,
        help="Bind port (default: 8000)"
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable auto-reload (default: False)"
    )
    args = parser.parse_args()

    uvicorn.run(
        "integracao_impact.webhook:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        access_log=False,  # o access log gravaria o ?token= da URL
    )


if __name__ == "__main__":
    """
        Run the REDCap DET webhook using Uvicorn.
    """
    main()