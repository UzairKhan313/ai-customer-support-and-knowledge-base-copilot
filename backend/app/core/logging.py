import logging


def configure_logging(level: int = logging.INFO) -> None:
    """Print log messages from our own code (loggers named "app.*") to the terminal."""
    app_logger = logging.getLogger("app")
    if app_logger.handlers:  # already configured (e.g. called twice)
        return
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    app_logger.addHandler(handler)
    app_logger.setLevel(level)
