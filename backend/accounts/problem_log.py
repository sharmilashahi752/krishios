import logging


class ProblemLog(logging.Handler):
    """Named in settings.LOGGING, which Django reads before models can be imported."""

    def emit(self, entry):
        if entry.exc_info and entry.exc_info[0]:
            try:
                from .problems import from_log

                from_log(entry)
            except Exception:  # the database may be what is broken; the console log has the error anyway
                pass
